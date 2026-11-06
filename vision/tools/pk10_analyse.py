"""PK-10a: read-only image metrology, model CV, replay and timing.

Only the explicit --out directory is written. No cameras, foreign code or labels.
Run with PYTHONPATH=vision/src and the project's existing Python environment.
Pixel radial convention: d=c+(u-c)*(1+k1*r2+k2*r2**2), r=|u-c|/640.
All fits use normal distances to curves, never pretend that a ray sample is a
known 2-D correspondence. CV holds out whole contiguous four-sector blocks.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, replace
import hashlib
import json
import math
from pathlib import Path
import platform
import time

import cv2
import numpy as np

from localdarts_vision.calibration import CameraCalibration
from localdarts_vision.calibration.board import SEGMENT_ORDER
from localdarts_vision.calibration.geometry import measure_geometry
from localdarts_vision.detection import observe_camera, fuse
from localdarts_vision.detection.config import DetectionConfig
from localdarts_vision.detection.fuse import _intersect, _axis_dist

CAMERAS = {"S16": 0, "S20": 1, "S15": 2}
RADII = np.array([99.4, 107.4, 162., 170.])


def project(h, points):
    p = np.asarray(points, float).reshape(-1, 2)
    v = np.column_stack((p, np.ones(len(p)))) @ np.asarray(h).T
    return v[:, :2] / v[:, 2:]


class Model:
    def __init__(self, h, kind="H", params=None):
        self.kind = kind
        # Board units /170, image units /640: well-scaled numerical derivatives.
        self.base = np.diag([1/640, 1/640, 1]) @ h @ np.diag([170., 170., 1])
        self.base /= self.base[2, 2]
        n = {"H": 8, "R1": 9, "R2": 10, "RC": 12, "P3": 28}[kind]
        self.p = np.zeros(n) if params is None else np.array(params, float)

    def h(self):
        m = self.base.copy()
        m.flat[:8] += self.p[:8]
        return np.diag([640., 640., 1]) @ m @ np.diag([1/170, 1/170, 1])

    def radial(self):
        k1 = self.p[8] if self.kind in ("R1", "R2", "RC") else 0.
        k2 = self.p[9] if self.kind in ("R2", "RC") else 0.
        c = np.array([640., 360.])
        if self.kind == "RC":
            c += 640 * self.p[10:12]
        return k1, k2, c

    def to_image(self, points):
        q = project(self.h(), points)
        if self.kind in ("R1", "R2", "RC"):
            k1, k2, c = self.radial()
            d = q-c
            r2 = np.sum((d/640)**2, axis=1)
            q = c+d*(1+k1*r2+k2*r2*r2)[:, None]
        if self.kind == "P3":
            x, y = (q/640).T
            basis = np.array([x**a*y**b for a in range(4) for b in range(4-a)]).T
            q += 640*basis @ self.p[8:].reshape(10, 2)
        return q

    def to_board(self, pixels):
        q = np.array(pixels, float).reshape(-1, 2)
        if self.kind in ("R1", "R2", "RC"):
            k1, k2, c = self.radial()
            d = q-c
            rd = np.linalg.norm(d, axis=1)/640
            r = rd.copy()
            for _ in range(12):
                f = r*(1+k1*r*r+k2*r**4)-rd
                df = 1+3*k1*r*r+5*k2*r**4
                r -= np.clip(f/np.maximum(df, .1), -.1, .1)
            q = c+d*np.divide(r, rd, out=np.ones_like(r), where=rd>1e-12)[:, None]
        if self.kind == "P3":
            target, q = q.copy(), q.copy()
            for _ in range(12):
                x, y = (q/640).T
                basis = np.array([x**a*y**b for a in range(4) for b in range(4-a)]).T
                q = target-640*basis @ self.p[8:].reshape(10, 2)
        return project(np.linalg.inv(self.h()), q)

    def serial(self):
        return {"kind": self.kind, "base_homography": (np.diag([640.,640.,1]) @ self.base @ np.diag([1/170,1/170,1])).tolist(),
                "params": self.p.tolist(), "homography": self.h().tolist(),
                "radial": [self.radial()[0], self.radial()[1]], "center_px": self.radial()[2].tolist(), "scale_px": 640}


def sample(signal, pts):
    p = np.asarray(pts, np.float32)
    return cv2.remap(signal, p[:, 0].reshape(1,-1), p[:, 1].reshape(1,-1), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=float("nan")).ravel()


def crossing(x, y, i, level):
    return float(x[i]+(x[i+1]-x[i])*(level-y[i])/(y[i+1]-y[i]))


def extract(frame, h, name):
    """Half-height colour edges and half-height black/cream sector transitions.

    Subpixel interpolation is resolution, not a claim of subpixel accuracy.
    Wires sit above the sisal; these are *apparent* boundaries, retained as such.
    """
    img = cv2.GaussianBlur(frame.astype(np.float32), (0,0), .65)
    rg = img[:,:,2]-img[:,:,1]
    gray = img.mean(axis=2)
    rows = []
    for s in range(20):
        for ring in range(2):
            lo, hi = RADII[2*ring:2*ring+2]
            rr = np.arange(lo-12, hi+12, .08)
            for off in (-6., -3., 0., 3., 6.):
                a = np.deg2rad(18*s+off)
                pts = project(h, np.column_stack((rr*np.sin(a), rr*np.cos(a))))
                y = sample(rg, pts)*(1 if s%2==0 else -1)
                if not np.all(np.isfinite(y)):
                    continue
                base = float(np.median(np.r_[y[:25],y[-25:]]))
                peak = float(np.quantile(y, .90))
                if peak-base < 18:
                    continue
                level = (base+peak)/2
                inside = y>level
                starts = np.flatnonzero(~inside[:-1] & inside[1:])
                ends = np.flatnonzero(inside[:-1] & ~inside[1:])
                candidates = [(i,j) for i in starts for j in ends if j>i and 3<rr[j]-rr[i]<17]
                if not candidates:
                    continue
                i,j = min(candidates,key=lambda ij:abs((rr[ij[0]]+rr[ij[1]])/2-(lo+hi)/2))
                for edge,k in enumerate((i,j)):
                    r = crossing(rr,y,k,level)
                    px = project(h, [[r*np.sin(a),r*np.cos(a)]])[0]
                    rows.append(dict(image=name, sector=s, number=SEGMENT_ORDER[s], kind="ring", ring=2*ring+edge,
                                     radius=float(RADII[2*ring+edge]), angle=float(a), px=px.tolist(), contrast=peak-base))
        for r in (40., 65., 85., 125., 145., 155.):
            offsets = np.arange(-7.,7.001,.04)
            aa = np.deg2rad(18*s+9+offsets)
            pts = project(h, np.column_stack((r*np.sin(aa),r*np.cos(aa))))
            y = sample(gray, pts)
            left,right = float(np.median(y[:60])),float(np.median(y[-60:]))
            if not np.all(np.isfinite(y)) or abs(right-left)<35:
                continue
            yy = (y-left)/(right-left)
            # Reject additional large transitions, as in product's geometry check.
            state, transitions = 0,0
            for v in yy:
                if state==0 and v>.75: state,transitions=1,transitions+1
                elif state==1 and v<.25: state,transitions=0,transitions+1
            if transitions!=1 or state!=1: continue
            ks = np.flatnonzero((yy[:-1]<=.5)&(yy[1:]>.5))
            if not len(ks): continue
            k = min(ks,key=lambda k:abs(offsets[k]))
            angle = np.deg2rad(18*s+9+crossing(offsets,yy,k,.5))
            px = project(h,[[r*np.sin(angle),r*np.cos(angle)]])[0]
            rows.append(dict(image=name, sector=s, number=SEGMENT_ORDER[s], kind="wire", ring=-1,
                             radius=r,angle=float(np.deg2rad(18*s+9)),px=px.tolist(),contrast=abs(right-left)))
    return rows


def arrays(rows):
    return (np.array([r['px'] for r in rows]), np.array([r['ring'] for r in rows]),
            np.array([r['radius'] for r in rows]),np.array([r['angle'] for r in rows]))


def residual(model, data):
    px, ring, radius, angle = data
    b = model.to_board(px)
    # signed normal board distances; tangential coordinate on a ring is unknown.
    return np.where(ring>=0,np.linalg.norm(b,axis=1)-radius,b[:,0]*np.cos(angle)-b[:,1]*np.sin(angle))


def optimize(model, data, iterations=55):
    p = model.p.copy()
    damping = .003
    for it in range(iterations):
        model.p = p
        r = residual(model,data)
        if not np.all(np.isfinite(r)): break
        w = 1/np.maximum(1,abs(r)/1.5)  # Huber, 1.5 mm
        jac = []
        for j in range(len(p)):
            pp = p.copy(); pp[j] += 1e-5
            model.p = pp
            jac.append((residual(model,data)-r)/1e-5)
        model.p = p
        a = np.array(jac).T
        normal = a.T @ (w[:,None]*a)
        step = np.linalg.solve(normal+damping*np.diag(np.maximum(np.diag(normal),1)),a.T@(w*r))
        trial = p-step
        model.p = trial
        rr = residual(model,data)
        loss = lambda z: np.sum(np.where(abs(z)<=1.5,z*z,3*abs(z)-2.25))
        if np.all(np.isfinite(rr)) and loss(rr)<loss(r):
            p = trial; damping=max(1e-8,damping/3)
            if np.linalg.norm(step)<1e-7: break
        else:
            damping *= 8
            if damping>1e12: break
    model.p = p
    return model


def stats(values):
    v = np.asarray(values,float)
    v = v[np.isfinite(v)]
    return {"n":len(v),"rms":float(np.sqrt(np.mean(v*v))) if len(v) else None,
            "median_abs":float(np.median(abs(v))) if len(v) else None,
            "p90_abs":float(np.quantile(abs(v),.9)) if len(v) else None,
            "max_abs":float(np.max(abs(v))) if len(v) else None,
            "mean":float(np.mean(v)) if len(v) else None}


def pixel_residual(model,data):
    px,ring,radius,angle = data
    b = model.to_board(px)
    n = np.column_stack((np.cos(angle),-np.sin(angle)))
    m = ring>=0
    n[m] = b[m]/np.maximum(np.linalg.norm(b[m],axis=1)[:,None],1e-8)
    # Distance in px to projected curve: board normal gradient in image.
    jac = []
    for d in ((.05,0),(0,.05)):
        jac.append((model.to_board(px+d)-b)/.05)
    grad = np.column_stack([np.sum(n*j,axis=1) for j in jac])
    return residual(model,data)/np.linalg.norm(grad,axis=1)


def register(ref, current, h):
    """Independent SIFT registration; no inference from file dates alone."""
    gray = lambda im:cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    aa = np.linspace(0,2*np.pi,120,endpoint=False)
    support = np.column_stack((160*np.sin(aa),160*np.cos(aa)))
    mask = np.zeros(ref.shape[:2],np.uint8)
    cv2.fillPoly(mask,[np.int32(project(h,support))],255)
    sift = cv2.SIFT_create(contrastThreshold=.025)
    k1,d1 = sift.detectAndCompute(gray(ref),mask)
    k2,d2 = sift.detectAndCompute(gray(current),mask)
    if d1 is None or d2 is None: return {"valid":False}
    pairs = cv2.BFMatcher().knnMatch(d1,d2,k=2)
    matches = [m for pair in pairs if len(pair)==2 for m,n in [pair] if m.distance<.75*n.distance]
    if len(matches)<12:return {"valid":False,"matches":len(matches)}
    src=np.float32([k1[m.queryIdx].pt for m in matches]);dst=np.float32([k2[m.trainIdx].pt for m in matches])
    corr,flag = cv2.findHomography(src,dst,cv2.RANSAC,1.5)
    if corr is None:return {"valid":False}
    good=flag.ravel().astype(bool)
    displacement = np.linalg.norm(project(corr,project(h,support))-project(h,support),axis=1)
    return {"valid":int(good.sum())>=24,"matches":len(matches),"inliers":int(good.sum()),
            "fit_px":stats(np.linalg.norm(project(corr,src[good])-dst[good],axis=1)),
            "raw_match_px":stats(np.linalg.norm(src[good]-dst[good],axis=1)),
            "board_displacement_px":stats(displacement),"correction":corr.tolist()}


def save(path, obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args):
    out=args.out.resolve()
    root=args.data.resolve()
    workspace = Path(__file__).resolve().parents[2]
    if workspace/'.local' not in out.parents:
        raise ValueError('Output must be below this worktree .local directory')
    out.mkdir(parents=True,exist_ok=True)
    cv2.setNumThreads(1);cv2.setRNGSeed(10)
    calroot=root/'oss_sandbox/dartscore_home/data/calibration'
    recs=sorted((root/'oss_sandbox/dartscore_home/data/recordings').glob('*/*/meta.json'))
    manifest=[];result={"status":"REPLAY", "environment":{"python":platform.python_version(),"opencv":cv2.__version__,"numpy":np.__version__,"cpu":platform.processor(),"opencv_threads":1},"cameras":{}}
    models={};hs={};references={}
    for cid,device in CAMERAS.items():
        print('geometry',cid,flush=True)
        cp=calroot/cid/'board.json';raw=json.loads(cp.read_text(encoding='utf-8'));h=np.array(raw['homography']);hs[cid]=h
        refs=cv2.imread(str(calroot/cid/'board_reference.png'));references[cid]=refs
        images=sorted((root/'start_2026-11-05/leerbilder').glob(f'd{device}_*.jpg'))
        manifest.extend([{"path":str(p.relative_to(root)),"sha256":sha(p)} for p in [cp,calroot/cid/'board_reference.png',*images]])
        # Three spaced images for full edge extraction; all images used for motion check below.
        chosen=[images[0],images[len(images)//2],images[-1]]
        rows=[]
        for p in chosen:rows.extend(extract(cv2.imread(str(p)),h,p.name))
        refrows=extract(refs,h,'board_reference.png')
        save(out/f'{cid}_edges.json',rows);save(out/f'{cid}_reference_edges.json',refrows)
        first=[r for r in rows if r['image']==chosen[0].name]
        data=arrays(first)
        old=Model(h)
        cal=CameraCalibration(cid,h,(1280,720),raw['created_at'],raw.get('rms_px'),str(cp))
        gm=measure_geometry(cal,cv2.imread(str(chosen[0])))
        per=np.where(np.isfinite(gm.per_sector),gm.per_sector,0).tolist()
        cr={"files":[p.name for p in chosen],"created_at":raw['created_at'],"points":len(raw.get('points',{})),
            "legacy_geometry":{"p90_mm":gm.geometry_error_mm,"sectors":gm.sectors_used,"per_sector":per},
            "old_mm":stats(residual(old,data)),"old_px":stats(pixel_residual(old,data)),"models":{},"motion":{}}
        sectors=np.array([r['sector'] for r in first])
        for kind in ('H','R1','R2','RC','P3'):
            print(' fit',kind,flush=True)
            fit=optimize(Model(h,kind),data)
            models[cid,kind]=fit
            cv=[];folds=[]
            for fold in range(5):
                test=sectors//4==fold
                fitted=optimize(Model(h,kind),tuple(a[~test] for a in data))
                e=residual(fitted,tuple(a[test] for a in data));cv.extend(e)
                folds.append({"fold":fold,"test_mm":stats(e),"model":fitted.serial()})
            other=[r for r in rows if r['image']!=chosen[0].name]
            temporal=residual(fit,arrays(other))
            repeat=[]
            for p in chosen[1:]:
                fitted=optimize(Model(h,kind),arrays([r for r in rows if r['image']==p.name]))
                aa=np.linspace(0,2*np.pi,100,endpoint=False)
                grid=np.concatenate([np.column_stack((r*np.sin(aa),r*np.cos(aa))) for r in (50,103.4,166)])
                repeat.append({"image":p.name,"model":fitted.serial(),"map_change_mm":stats(np.linalg.norm(fitted.to_board(fit.to_image(grid))-grid,axis=1))})
            cr['models'][kind]={"train_mm":stats(residual(fit,data)),"train_px":stats(pixel_residual(fit,data)),"cv_mm":stats(cv),"temporal_mm":stats(temporal),"folds":folds,"repeat":repeat,"model":fit.serial()}
        for p in (chosen[0],chosen[-1]):
            cr['motion'][p.name]=register(refs,cv2.imread(str(p)),h)
        # Frame-to-frame jitter on all 19 files, with feature registration.
        firstimg=cv2.imread(str(images[0]))
        cr['empty_jitter']=[{"image":p.name,**register(firstimg,cv2.imread(str(p)),h)} for p in images[1:]]
        # Full per ring/sector signed residuals for all alternatives.
        table=[]
        for kind,model in [('old',old)]+[(k,models[cid,k]) for k in ('H','R1','R2','RC','P3')]:
            mm=residual(model,data);px=pixel_residual(model,data)
            for s in range(20):
                for r in (-1,0,1,2,3):
                    m=(sectors==s)&(data[1]==r)
                    table.append({"model":kind,"sector":SEGMENT_ORDER[s],"ring":r,"mm":stats(mm[m]),"px":stats(px[m])})
        save(out/f'{cid}_per_sector.json',table)
        result['cameras'][cid]=cr
        save(out/'geometry.json',result)
    save(out/'manifest.json',manifest)
    save(out/'models.json',{cid:{k:models[cid,k].serial() for k in ('H','R1','R2','RC','P3')} for cid in CAMERAS})
    replay(args,root,out,recs,models,hs,references,result)
    save(out/'summary.json',result)


def replay(args,root,out,recs,models,hs,references,result):
    records=[];observations=[];motions=[]
    for i,path in enumerate(recs):
        print('replay',i+1,len(recs),flush=True)
        raw=json.loads(path.read_text(encoding='utf-8'));rec=path.parent
        cameras={};baseline=[]
        for cid,entry in sorted(raw['calibrations'].items()):
            b=cv2.imread(str(rec/f'{cid}_before.jpg'));a=cv2.imread(str(rec/f'{cid}_after.jpg'))
            if b is None or a is None:continue
            h=np.array(entry['homography'])
            cal=CameraCalibration(cid,h,(a.shape[1],a.shape[0]),entry.get('created_at',''),None,'meta')
            o=observe_camera(b,a,cal);baseline.append(o);cameras[cid]=(b,a,cal)
            observations.append({"record":str(rec.relative_to(recs[0].parents[2])),**asdict(o)})
            motions.append({"record":str(rec.relative_to(recs[0].parents[2])),"camera":cid,"same_h":bool(np.allclose(h,hs[cid],atol=1e-10,rtol=0)),**register(references[cid],b,h)})
        name=str(rec.relative_to(recs[0].parents[2]))
        for kind in ('old','H','R1','R2','RC','P3'):
            obs=[]
            for o in baseline:
                if kind=='old' or not o.found:obs.append(o);continue
                m=models[o.camera_id,kind]
                px=np.array([o.tip_px,*o.axis_px])
                mm=m.to_board(px)
                # Preserve detector's selected pixels; only change geometry.
                ends=m.to_board(cameras[o.camera_id][2].to_image([o.end_a_mm,o.end_b_mm]))
                obs.append(replace(o,tip_mm=tuple(mm[0]),axis_mm=(tuple(mm[1]),tuple(mm[2])),end_a_mm=tuple(ends[0]),end_b_mm=tuple(ends[1])))
            res=fuse(obs)
            found=[o for o in obs if o.found]
            pair=[];nearest=[]
            for j,a in enumerate(found):
                for b in found[j+1:]:
                    pair.append(float(np.linalg.norm(np.array(a.tip_mm)-b.tip_mm)))
                    nearest.append(min(float(np.linalg.norm(np.array(x)-y)) for x in (a.end_a_mm,a.end_b_mm) for y in (b.end_a_mm,b.end_b_mm)))
            x=_intersect(found,DetectionConfig()) if len(found)>=2 else None
            normal=[_axis_dist(o,x) for o in found] if x is not None else []
            along=[]
            if x is not None:
                for o in found:
                    p=min((np.array(o.end_a_mm),np.array(o.end_b_mm)),key=lambda p:np.linalg.norm(p-x))
                    d=np.array(o.axis_mm[1])-o.axis_mm[0];d/=np.linalg.norm(d)
                    along.append(float(abs((p-x)@d)))
            records.append({"record":name,"model":kind,"quality":res.quality.name,"reason":res.reason,"found":len(found),
                            "flags":dict(Counter(flag for o in found for flag in ('ambiguous','tip_ambiguous','texture_unknown') if getattr(o,flag))),
                            "pair_mm":pair,"nearest_end_pair_mm":nearest,"axis_normal_mm":normal,"endpoint_along_mm":along,
                            "spread_mm":res.spread_mm,"position_mm":[res.x_mm,res.y_mm],"axis_intersection_mm":x.tolist() if x is not None else None})
    save(out/'observations.json',observations);save(out/'replay.json',records);save(out/'recording_motion.json',motions)
    result['replay']={}
    for kind in ('old','H','R1','R2','RC','P3'):
        rows=[r for r in records if r['model']==kind]
        result['replay'][kind]={"n":len(rows),"quality":dict(Counter(r['quality'] for r in rows)),"reasons":dict(Counter(r['reason'] for r in rows)),
                                **{key:stats([v for r in rows for v in r[key]]) for key in ('pair_mm','nearest_end_pair_mm','axis_normal_mm','endpoint_along_mm')}}
    # Geometry-only local camera displacement at all detector endpoints.
    result['geometry_effect_mm']={}
    for kind in ('H','R1','R2','RC','P3'):
        shifts=[]
        for o in observations:
            if o['found']:
                px=np.array(o['axis_px']);cid=o['camera_id']
                shifts.extend(np.linalg.norm(models[cid,kind].to_board(px)-project(np.linalg.inv(hs[cid]),px),axis=1))
        result['geometry_effect_mm'][kind]=stats(shifts)
    timing={}
    for kind in ('H','R1','R2','RC','P3'):
        m=models['S16',kind]
        aa=np.linspace(0,6.28,200);board=np.column_stack((150*np.sin(aa),150*np.cos(aa)));px=m.to_image(board)
        def bench(fn,n):
            fn();times=[]
            for _ in range(7):
                t=time.perf_counter()
                for _ in range(n):fn()
                times.append((time.perf_counter()-t)/n)
            return {"median_us":float(np.median(times)*1e6),"min_us":float(np.min(times)*1e6)}
        timing[kind]={"to_image_1":bench(lambda:m.to_image(board[:1]),300),"to_board_1":bench(lambda:m.to_board(px[:1]),300),
                      "to_image_200":bench(lambda:m.to_image(board),150),"to_board_200":bench(lambda:m.to_board(px),150)}
        timing[kind]['roundtrip_mm']=stats(np.linalg.norm(m.to_board(px)-board,axis=1))
    result['timing']=timing


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,required=True,help='Read-only main .local data root')
    ap.add_argument('--out',type=Path,required=True,help='New analysis output in worktree .local')
    run(ap.parse_args())
