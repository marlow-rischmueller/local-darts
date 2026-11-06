"""Additional PK-10a controls; consumes pk10_analyse outputs, never writes inputs.

Historical reference fits, motion-aware replay, edge-definition sensitivity,
single-plane intrinsic ambiguity, detector sensitivity, and CPU timing.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace, asdict
import json
from pathlib import Path
import time

import cv2
import numpy as np

from pk10_analyse import (CAMERAS, Model, arrays, extract, optimize, residual, pixel_residual,
                          project, save, stats, register)
from localdarts_vision.calibration import CameraCalibration
from localdarts_vision.calibration.board import SEGMENT_ORDER
from localdarts_vision.detection import observe_camera, fuse
from localdarts_vision.detection.config import DetectionConfig
from localdarts_vision.detection.observe import _foreground
from localdarts_vision.detection.fuse import _intersect, _axis_dist


def restore(entry):
    return Model(np.array(entry['base_homography']),entry['kind'],entry['params'])


def midlines(rows,h):
    """Pair colour edges on the same ray; removes ring-width mismatch as nuisance.

    Still apparent surface edges, not physical metrology of raised wire centres.
    """
    new=[r.copy() for r in rows if r['ring']==-1]
    for r in rows:
        if r['ring'] not in (0,2):continue
        other=next((o for o in rows if o['ring']==r['ring']+1 and o['sector']==r['sector'] and o['angle']==r['angle'] and o['image']==r['image']),None)
        if other is None:continue
        item=r.copy()
        midpoint=project(np.linalg.inv(h),[r['px'],other['px']]).mean(axis=0)
        item['px']=project(h,[midpoint])[0].tolist()
        # Use projective midpoint in the initial board chart (not pixel midpoint).
        item['radius']=(r['radius']+other['radius'])/2
        new.append(item)
    return new


def intrinsic_family(h):
    """Exact family of zero-skew K and poses for one plane, using H constraints.

    cx,cy chosen; inverse squared focal lengths follow from r1.r2=0 and
    ||r1||=||r2||. Several positive solutions imply no unique K from this plane.
    """
    solutions=[]
    for cx in (540.,560.,600.,640.,680.,720.,740.):
        for cy in (160.,260.,360.,460.,560.):
            a=h[:,0].copy();b=h[:,1].copy()
            a[:2]-=np.array([cx,cy])*a[2];b[:2]-=np.array([cx,cy])*b[2]
            mat=np.array([[a[0]*b[0],a[1]*b[1]],[a[0]**2-b[0]**2,a[1]**2-b[1]**2]])
            z=np.linalg.solve(mat,[-a[2]*b[2],-a[2]**2+b[2]**2])
            if np.any(z<=0):continue
            fx,fy=1/np.sqrt(z)
            k=np.array([[fx,0,cx],[0,fy,cy],[0,0,1.]])
            v=np.linalg.inv(k)@h
            v/=np.linalg.norm(v[:,0])
            r=np.column_stack((v[:,0],v[:,1],np.cross(v[:,0],v[:,1])))
            rv=cv2.Rodrigues(r)[0].ravel()
            solutions.append({'K':k.tolist(),'rvec':rv.tolist(),'tvec':v[:,2].tolist(),
                              'orthogonality_error':float(np.linalg.norm(r.T@r-np.eye(3)))})
    return solutions


class FullModel:
    """Zero skew, free fx/fy/cx/cy, pose and k1/k2; no tangential terms.

    Deliberately attempted from several exact single-plane initializations.
    Parameter convergence alone is not evidence of intrinsic identifiability.
    """
    def __init__(self,entry):
        k=np.array(entry['K'])
        self.p=np.r_[np.log(k[0,0]/640),np.log(k[1,1]/640),k[:2,2]/640,
                     entry['rvec'],np.array(entry['tvec'])/500,0.,0.]

    def parts(self):
        p=self.p
        k=np.array([[640*np.exp(p[0]),0,640*p[2]],[0,640*np.exp(p[1]),640*p[3]],[0,0,1.]])
        r=cv2.Rodrigues(p[4:7])[0];t=500*p[7:10]
        return k,r,t,np.r_[p[10:12],0.,0.,0.]

    def to_board(self,px):
        k,r,t,d=self.parts()
        q=cv2.undistortPointsIter(np.asarray(px,float).reshape(-1,1,2),k,d,None,None,
                                 (cv2.TERM_CRITERIA_COUNT|cv2.TERM_CRITERIA_EPS,30,1e-10)).reshape(-1,2)
        return project(np.linalg.inv(np.column_stack((r[:,:2],t))),q)

    def to_image(self,b):
        k,r,t,d=self.parts()
        pts=np.column_stack((b,np.zeros(len(b))))
        return cv2.projectPoints(pts,cv2.Rodrigues(r)[0],t,k,d)[0].reshape(-1,2)

    def serial(self):
        k,r,t,d=self.parts()
        return {'K':k.tolist(),'rvec':cv2.Rodrigues(r)[0].ravel().tolist(),'tvec':t.tolist(),'distortion':d.tolist(),'params':self.p.tolist()}


def full_models(h,rows):
    family=intrinsic_family(h)
    sectors=np.array([r['sector'] for r in rows]);data=arrays(rows)
    output=[]
    # Three different principal-point initializations, same data and CV folds.
    for entry in family[::max(1,len(family)//3)][:3]:
        model=optimize(FullModel(entry),data,90)
        rr=residual(model,data)
        p=model.p.copy();jac=[]
        for j in range(len(p)):
            model.p=p.copy();model.p[j]+=1e-5
            jac.append((residual(model,data)-rr)/1e-5)
        model.p=p
        sv=np.linalg.svd(np.array(jac).T,compute_uv=False)
        cv=[]
        for fold in range(5):
            mask=sectors//4==fold
            fitted=optimize(FullModel(entry),tuple(a[~mask] for a in data),70)
            cv.extend(residual(fitted,tuple(a[mask] for a in data)))
        output.append({'fit':model.serial(),'train_mm':stats(rr),'cv_mm':stats(cv),'jacobian_singular_values':sv.tolist()})
    return {'exact_zero_distortion_family':family,'fitted':output}


def remap_observation(o,cal,model,correction=None):
    if not o.found:return o
    points=np.array([o.tip_px,*o.axis_px,*cal.to_image([o.end_a_mm,o.end_b_mm])])
    if correction is not None:points=project(correction,points)
    b=model.to_board(points)
    return replace(o,tip_mm=tuple(b[0]),axis_mm=(tuple(b[1]),tuple(b[2])),end_a_mm=tuple(b[3]),end_b_mm=tuple(b[4]))


class MappedCalibration:
    def __init__(self,cid,model,correction):
        self.camera_id=cid;self.model=model;self.correction=correction

    def to_board(self,points):
        return self.model.to_board(project(self.correction,points))


def measures(obs):
    res=fuse(obs);found=[o for o in obs if o.found]
    pairs=[];nearest=[]
    for j,a in enumerate(found):
        for b in found[j+1:]:
            pairs.append(float(np.linalg.norm(np.array(a.tip_mm)-b.tip_mm)))
            nearest.append(min(float(np.linalg.norm(np.array(x)-y)) for x in (a.end_a_mm,a.end_b_mm) for y in (b.end_a_mm,b.end_b_mm)))
    x=_intersect(found,DetectionConfig()) if len(found)>=2 else None
    along=[];normal=[]
    if x is not None:
        for o in found:
            p=min((np.array(o.end_a_mm),np.array(o.end_b_mm)),key=lambda p:np.linalg.norm(p-x))
            d=np.array(o.axis_mm[1])-o.axis_mm[0];d/=np.linalg.norm(d)
            along.append(float(abs((p-x)@d)));normal.append(_axis_dist(o,x))
    return {'quality':res.quality.name,'reason':res.reason,'found':len(found),'pair_mm':pairs,'nearest_end_pair_mm':nearest,
            'axis_normal_mm':normal,'endpoint_along_mm':along,'spread_mm':res.spread_mm,
            'intersection':x.tolist() if x is not None else None}


def run(args):
    root=args.data.resolve();out=args.out.resolve()
    if Path(__file__).resolve().parents[2]/'.local' not in out.parents:raise ValueError('Output outside worktree .local')
    cv2.setNumThreads(1);cv2.setRNGSeed(10)
    geometry=json.loads((out/'geometry.json').read_text(encoding='utf8'))
    previous=json.loads((out/'models.json').read_text(encoding='utf8'))
    obsrows=json.loads((out/'observations.json').read_text(encoding='utf8'))
    motion=json.loads((out/'recording_motion.json').read_text(encoding='utf8'))
    models={};hs={};diagnostics={'status':'REPLAY','reference':{},'midlines':{},'full_camera':{}}
    if args.replay_only:
        diagnostics=json.loads((out/'diagnostics.json').read_text(encoding='utf8'))
        stored=json.loads((out/'reference_models.json').read_text(encoding='utf8'))
    for cid in CAMERAS:
        print('controls',cid,flush=True)
        entry=previous[cid]['H'];h=np.array(entry['base_homography']);hs[cid]=h
        if args.replay_only:
            for kind,entry in stored[cid].items():models[cid,kind]=restore(entry)
            continue
        rows=json.loads((out/f'{cid}_reference_edges.json').read_text(encoding='utf8'))
        data=arrays(rows);sec=np.array([r['sector'] for r in rows]);ref={}
        for kind in ('H','R1','R2'):
            fit=optimize(Model(h,kind),data);models[cid,kind]=fit
            cv=[]
            for fold in range(5):
                test=sec//4==fold
                m=optimize(Model(h,kind),tuple(a[~test] for a in data))
                cv.extend(residual(m,tuple(a[test] for a in data)))
            ref[kind]={'model':fit.serial(),'train_mm':stats(residual(fit,data)),'cv_mm':stats(cv)}
        diagnostics['reference'][cid]=ref
        # Midline fits also on the historical reference, to isolate edge-definition bias.
        mdref=arrays(midlines(rows,h))
        for kind in ('H','R1'):
            models[cid,'mid_'+kind]=optimize(Model(h,kind),mdref)
        empty=json.loads((out/f'{cid}_edges.json').read_text(encoding='utf8'))
        empty=[r for r in empty if r['image']==geometry['cameras'][cid]['files'][0]]
        mid=midlines(empty,h);md=arrays(mid);ms=np.array([r['sector'] for r in mid]);mr={}
        for kind in ('H','R1','R2'):
            fit=optimize(Model(h,kind),md)
            cv=[]
            for fold in range(5):
                test=ms//4==fold
                m=optimize(Model(h,kind),tuple(a[~test] for a in md))
                cv.extend(residual(m,tuple(a[test] for a in md)))
            mr[kind]={'model':fit.serial(),'train_mm':stats(residual(fit,md)),'cv_mm':stats(cv)}
        diagnostics['midlines'][cid]=mr
        diagnostics['full_camera'][cid]=full_models(h,empty)
        save(out/'diagnostics.json',diagnostics)
    records=[];sensitivity=[];timings=[];validations=[];location_shift=[];frame_timing=[]
    calroot=root/'oss_sandbox/dartscore_home/data/calibration'
    recroot=root/'oss_sandbox/dartscore_home/data/recordings'
    recs=sorted(recroot.glob('*/*/meta.json'))
    for i,mp in enumerate(recs):
        name=str(mp.parent.relative_to(recroot)).replace('\\','/')
        print('historical replay',i+1,flush=True)
        raw=json.loads(mp.read_text(encoding='utf8'));base=[];cals={};ims={};trans={}
        for cid,e in sorted(raw['calibrations'].items()):
            b=cv2.imread(str(mp.parent/f'{cid}_before.jpg'));a=cv2.imread(str(mp.parent/f'{cid}_after.jpg'))
            if b is None or a is None:continue
            cal=CameraCalibration(cid,np.array(e['homography']),(1280,720),e.get('created_at',''),None,'meta');cals[cid]=cal
            t=time.perf_counter();o=observe_camera(b,a,cal);timings.append((time.perf_counter()-t)*1000)
            base.append(o);ims[cid]=(b,a)
            mo=next(m for m in motion if m['record'].replace('\\','/')==name and m['camera']==cid)
            if not mo['valid']:raise ValueError(f'Invalid registration: {name} {cid}')
            ref_to_record=np.array(mo['correction']);trans[cid]=np.linalg.inv(ref_to_record)
            empty_name=geometry['cameras'][cid]['files'][0]
            ref_to_empty=np.array(geometry['cameras'][cid]['motion'][empty_name]['correction'])
            # Explicitly compare November models transported into the October frame.
            for kind in ('H','R1'):
                mm=restore(previous[cid][kind])
                rows=extract(b,np.array(e['homography']),f'{name}/{cid}')
                dat=arrays(rows);px,ring,radius,angle=dat
                from pk10_analyse import residual as res
                adapted=mm.to_board(project(ref_to_empty@trans[cid],px))
                errors=np.where(ring>=0,np.linalg.norm(adapted,axis=1)-radius,adapted[:,0]*np.cos(angle)-adapted[:,1]*np.sin(angle))
                validations.append({'record':name,'camera':cid,'model':kind,'mm':stats(errors)})
            if o.found:
                old=np.array(o.tip_mm);new=models[cid,'R1'].to_board(project(trans[cid],[o.tip_px]))[0]
                location_shift.append(float(np.linalg.norm(old-new)))
            for threshold,kernel in ((15,5),(35,5),(25,1),(25,3)):
                alt=observe_camera(b,a,cal,replace(DetectionConfig(),diff_threshold=threshold,close_kernel_px=kernel))
                change=None
                if o.found and alt.found:
                    # Nearest ends: do not conflate a sign flip with endpoint localisation.
                    x=np.array([o.end_a_mm,o.end_b_mm]);y=np.array([alt.end_a_mm,alt.end_b_mm])
                    change=float(max(np.min(np.linalg.norm(x[:,None,:]-y[None,:,:],axis=2),axis=1)))
                sensitivity.append({'record':name,'camera':cid,'threshold':threshold,'kernel':kernel,'baseline_found':o.found,
                                    'found':alt.found,'end_change_mm':change,'reason':alt.reason,
                                    'tip_change_mm':float(np.linalg.norm(np.array(o.tip_mm)-alt.tip_mm)) if o.found and alt.found else None})
        for kind in ('old','H','R1','R2','mid_H','mid_R1','empty_H_transferred','empty_R1_transferred','empty_mid_R1_transferred','R1_redetected','mid_R1_redetected'):
            frame_start=time.perf_counter()
            obs=[]
            for o in base:
                cid=o.camera_id
                if kind=='old':obs.append(o)
                elif kind.endswith('_redetected'):
                    k=kind.removesuffix('_redetected')
                    obs.append(observe_camera(*ims[cid],MappedCalibration(cid,models[cid,k],trans[cid])))
                elif kind=='empty_mid_R1_transferred':
                    m=restore(diagnostics['midlines'][cid]['R1']['model']);empty_name=geometry['cameras'][cid]['files'][0]
                    ce=np.array(geometry['cameras'][cid]['motion'][empty_name]['correction'])
                    obs.append(remap_observation(o,cals[cid],m,ce@trans[cid]))
                elif kind.startswith('empty_'):
                    k=kind.split('_')[1];m=restore(previous[cid][k]);empty_name=geometry['cameras'][cid]['files'][0]
                    ce=np.array(geometry['cameras'][cid]['motion'][empty_name]['correction'])
                    obs.append(remap_observation(o,cals[cid],m,ce@trans[cid]))
                else:obs.append(remap_observation(o,cals[cid],models[cid,kind],trans[cid]))
            row={'record':name,'model':kind,**measures(obs)};records.append(row)
            if kind.endswith('_redetected'):frame_timing.append({'record':name,'model':kind,'three_cameras_ms':1000*(time.perf_counter()-frame_start)})
            if kind=='R1' and i in (0,1,2,10,20,30):
                # Visual audit sample: endpoint circles + axis + three-axis intersection.
                mosaic=[]
                for o in obs:
                    im=ims[o.camera_id][1].copy()
                    if o.found:
                        p,q=np.int32(o.axis_px)
                        cv2.line(im,tuple(p),tuple(q),(255,255,0),2)
                        cv2.circle(im,tuple(np.int32(o.tip_px)),7,(0,0,255),2)
                        cv2.circle(im,tuple(p),4,(0,255,255),2);cv2.circle(im,tuple(q),4,(0,255,255),2)
                        if row['intersection'] is not None:
                            px=models[o.camera_id,'R1'].to_image([row['intersection']]);px=project(np.linalg.inv(trans[o.camera_id]),px)[0]
                            cv2.drawMarker(im,tuple(np.int32(px)),(255,0,255),cv2.MARKER_CROSS,18,2)
                    cv2.putText(im,f'{o.camera_id}: {o.reason}, {row["reason"]}',(20,35),cv2.FONT_HERSHEY_SIMPLEX,.8,(0,0,255),2)
                    mosaic.append(im)
                cv2.imwrite(str(out/f'audit_{i:02d}.jpg'),np.concatenate(mosaic,axis=0))
    diagnostics['replay']={}
    for kind in sorted({r['model'] for r in records}):
        rr=[r for r in records if r['model']==kind]
        diagnostics['replay'][kind]={'quality':dict(Counter(r['quality'] for r in rr)),'reasons':dict(Counter(r['reason'] for r in rr)),
                                     **{k:stats([v for r in rr for v in r[k]]) for k in ('pair_mm','nearest_end_pair_mm','axis_normal_mm','endpoint_along_mm')}}
    diagnostics['detector_sensitivity']={}
    for t,k in ((15,5),(35,5),(25,1),(25,3)):
        rr=[r for r in sensitivity if r['threshold']==t and r['kernel']==k]
        diagnostics['detector_sensitivity'][f'{t}/{k}']={'changed_found':sum(r['found']!=r['baseline_found'] for r in rr),
                                                       'end_change_mm':stats([r['end_change_mm'] for r in rr if r['end_change_mm'] is not None]),
                                                       'tip_change_mm':stats([r['tip_change_mm'] for r in rr if r['tip_change_mm'] is not None])}
    diagnostics['geometry_tip_shift_mm']=stats(location_shift)
    diagnostics['observe_ms']=stats(timings)
    diagnostics['frame_timing']={kind:stats([r['three_cameras_ms'] for r in frame_timing if r['model']==kind]) for kind in ('R1_redetected','mid_R1_redetected')}
    save(out/'replay_registered.json',records);save(out/'detector_sensitivity.json',sensitivity);save(out/'recording_edges_validation.json',validations)
    save(out/'reference_models.json',{cid:{k:models[cid,k].serial() for k in ('H','R1','R2','mid_H','mid_R1')} for cid in CAMERAS})
    save(out/'diagnostics.json',diagnostics)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True,help='Existing pk10_analyse output')
    ap.add_argument('--replay-only',action='store_true',help='Reuse existing fitted controls')
    run(ap.parse_args())
