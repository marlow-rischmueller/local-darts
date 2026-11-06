"""Export PK-10 analysis tables, source fingerprints and numerical controls.

Run after pk10_analyse.py and pk10_diagnostics.py, with identical --data/--out.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from pk10_analyse import CAMERAS, Model, arrays, optimize, project, residual, pixel_residual, save, sha, stats
from pk10_diagnostics import restore, midlines


def csvfile(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter=';')
        writer.writeheader();writer.writerows(rows)


def run(args):
    root=args.data.resolve();out=args.out.resolve()
    if Path(__file__).resolve().parents[2]/'.local' not in out.parents:raise ValueError('Output outside worktree .local')
    load=lambda name:json.loads((out/name).read_text(encoding='utf8'))
    geometry=load('geometry.json');models=load('models.json');diag=load('diagnostics.json')
    recs=sorted((root/'oss_sandbox/dartscore_home/data/recordings').glob('*/*/meta.json'))
    manifest=load('manifest.json')
    files=[p for mp in recs for p in [mp,*sorted(mp.parent.glob('*.jpg'))]]
    manifest.extend({'path':str(p.relative_to(root)),'sha256':sha(p)} for p in files)
    history=[p for p in (root/'oss_sandbox/dartscore_home/data/calibration').glob('*/history/**/*') if p.is_file()]
    manifest.extend({'path':str(p.relative_to(root)),'sha256':sha(p)} for p in history)
    save(out/'manifest_all.json',manifest)
    allrows=[];groups=[];summary={'status':'REPLAY','cameras':{}}
    for cid,dev in CAMERAS.items():
        rows=load(f'{cid}_edges.json');first=geometry['cameras'][cid]['files'][0]
        chosen=[r for r in rows if r['image']==first];data=arrays(chosen)
        h=np.array(models[cid]['H']['base_homography'])
        variants={'old':Model(h),**{k:restore(v) for k,v in models[cid].items()},'mid_R1':restore(diag['midlines'][cid]['R1']['model'])}
        # Review-only candidate schema: legacy homography is deliberately preserved.
        source=root/f'oss_sandbox/dartscore_home/data/calibration/{cid}/board.json'
        candidate=json.loads(source.read_text(encoding='utf8'))
        model=variants['mid_R1']
        candidate['schema_version']=2
        candidate['projection']={'model':'homography_radial_v1','homography_undistorted':model.h().tolist(),
                                  'center_px':[640.,360.],'scale_px':640.,'k1':float(model.p[8]),'k2':0.}
        encoded=json.dumps(candidate['projection'],sort_keys=True,separators=(',',':')).encode('utf8')
        candidate['projection_sha256']=hashlib.sha256(encoded).hexdigest()
        candidate['pk10_analysis']={'status':'REPLAY','candidate_only':True,'fit':'ring_midlines_and_sector_transitions',
                                   'frame':f'start_2026-11-05/leerbilder/{first}',
                                   'frame_sha256':sha(root/f'start_2026-11-05/leerbilder/{first}'),
                                   'cv_normal_rms_mm':diag['midlines'][cid]['R1']['cv_mm']['rms']}
        target=out/'candidates'/cid;target.mkdir(parents=True,exist_ok=True)
        save(target/'board.pk10.json',candidate)
        for kind,model in variants.items():
            rr=residual(model,data);pp=pixel_residual(model,data)
            for r,mm,px in zip(chosen,rr,pp):
                allrows.append({'camera':cid,'image':r['image'],'model':kind,'sector':r['number'],'ring':r['ring'],
                                'x_px':r['px'][0],'y_px':r['px'][1],'normal_mm':float(mm),'normal_px':float(px)})
            for ring in (-1,0,1,2,3):
                mask=data[1]==ring
                groups.append({'camera':cid,'model':kind,'ring':ring,'count':int(mask.sum()),
                               **{'mm_'+k:v for k,v in stats(rr[mask]).items() if k!='n'},
                               **{'px_'+k:v for k,v in stats(pp[mask]).items() if k!='n'}})
        # Apparent ring widths in the fitted midline chart.
        mr=variants['mid_R1'];widths={}
        for edge in (0,2):
            ww=[]
            for r in chosen:
                if r['ring']!=edge:continue
                other=next(o for o in chosen if o['ring']==edge+1 and o['sector']==r['sector'] and o['angle']==r['angle'])
                q=mr.to_board([r['px'],other['px']]);ww.append(float(np.linalg.norm(q[1])-np.linalg.norm(q[0])))
            widths['triple' if edge==0 else 'double']=stats(ww)
        mo=geometry['cameras'][cid]['motion'][first];corr=np.array(mo['correction'])
        aa=np.linspace(0,2*np.pi,120,endpoint=False);board=np.column_stack((160*np.sin(aa),160*np.cos(aa)))
        old=Model(h);movement=old.to_board(project(corr,old.to_image(board)))-board
        refdata=arrays(load(f'{cid}_reference_edges.json'))
        motion_model=Model(corr@h)
        per=geometry['cameras'][cid]['legacy_geometry']['per_sector']
        summary['cameras'][cid]={'ring_width_mm':widths,'reference_empty_motion_mm':stats(np.linalg.norm(movement,axis=1)),
                                  'old_on_reference_mm':stats(residual(old,refdata)),
                                  'old_motion_corrected_empty_mm':stats(residual(motion_model,data)),
                                  'legacy_per_sector_mm':{str(n):v for n,v in zip((20,1,18,4,13,6,10,15,2,17,3,19,7,16,8,11,14,9,12,5),per)}}
        # Verify inversion and monotonic radial response over observed image domain.
        p=variants['R1'];pixels=p.to_image(board)
        errors=np.linalg.norm(p.to_board(pixels)-board,axis=1)
        k1,k2,c=p.radial();rmax=np.linalg.norm(np.array([[0,0],[1280,0],[0,720],[1280,720]])-c,axis=1).max()/640
        dr=1+3*k1*np.linspace(0,rmax,200)**2+5*k2*np.linspace(0,rmax,200)**4
        assert errors.max()<1e-7 and dr.min()>0
        summary['cameras'][cid]['numeric_control']={'roundtrip_max_mm':float(errors.max()),'radial_derivative_min':float(dr.min())}
        # Synthetic known-distortion recovery, independent of image edge noise.
        synthetic=[]
        truth=Model(h,'R1');truth.p[8]=.08
        for s in range(20):
            for rad in (99.4,107.4,162.,170.):
                for off in (-5.,0.,5.):
                    a=np.deg2rad(18*s+off);point=[rad*np.sin(a),rad*np.cos(a)]
                    synthetic.append({'px':truth.to_image([point])[0].tolist(),'ring':0,'radius':rad,'angle':a})
            for rad in (40.,85.,145.):
                a=np.deg2rad(18*s+9);point=[rad*np.sin(a),rad*np.cos(a)]
                synthetic.append({'px':truth.to_image([point])[0].tolist(),'ring':-1,'radius':rad,'angle':a})
        fit=optimize(Model(h,'R1'),arrays(synthetic))
        error=stats(residual(fit,arrays(synthetic)))
        assert error['rms']<1e-5 and abs(fit.p[8]-.08)<1e-5
        summary['cameras'][cid]['synthetic_control']={'known_k1':.08,'recovered_k1':float(fit.p[8]),'residual_mm':error}
    csvfile(out/'edges.csv',allrows);csvfile(out/'rings.csv',groups)
    by_sector=defaultdict(list)
    for row in allrows:
        by_sector[(row['camera'],row['model'],row['sector'],row['ring'])].append(row)
    sector_rows=[]
    for (cid,kind,sector,ring),values in by_sector.items():
        sector_rows.append({'camera':cid,'model':kind,'sector':sector,'ring':ring,'count':len(values),
                            **{'mm_'+k:v for k,v in stats([r['normal_mm'] for r in values]).items() if k!='n'},
                            **{'px_'+k:v for k,v in stats([r['normal_px'] for r in values]).items() if k!='n'}})
    csvfile(out/'sectors.csv',sector_rows)
    obs=load('observations.json');rep=load('replay_registered.json');motion=load('recording_motion.json')
    summary['inventory']={'recordings':len(recs),'recording_dates':dict(Counter(p.parent.parent.name for p in recs)),
                          'image_sizes':dict(Counter(str(cv2.imread(str(p)).shape) for p in files if p.suffix=='.jpg')),
                          'manifest_sources':len(manifest),'history_files':[str(p.relative_to(root)) for p in history]}
    summary['observations']={'total':len(obs),'found':sum(o['found'] for o in obs),'failures':dict(Counter(o['reason'] for o in obs if not o['found'])),
                             'flags':{k:sum(o[k] for o in obs) for k in ('ambiguous','tip_ambiguous','texture_unknown')}}
    summary['motion']={cid:{'same_h':all(r['same_h'] for r in motion if r['camera']==cid),'all_valid':all(r['valid'] for r in motion if r['camera']==cid),
                            'p90_displacement_min':min(r['board_displacement_px']['p90_abs'] for r in motion if r['camera']==cid),
                            'p90_displacement_max':max(r['board_displacement_px']['p90_abs'] for r in motion if r['camera']==cid)} for cid in CAMERAS}
    eventrows=[]
    for r in rep:
        eventrows.append({'record':r['record'],'model':r['model'],'quality':r['quality'],'reason':r['reason'],'found':r['found'],
                          'tip_pair_median_mm':float(np.median(r['pair_mm'])) if r['pair_mm'] else '',
                          'tip_pair_max_mm':max(r['pair_mm']) if r['pair_mm'] else '',
                          'min_endpoint_gap_mm':min(r['nearest_end_pair_mm']) if r['nearest_end_pair_mm'] else '',
                          'axis_normal_rms_mm':stats(r['axis_normal_mm'])['rms'],'spread_mm':r['spread_mm']})
    csvfile(out/'replay.csv',eventrows)
    # Avoid letting two-axis intersections (zero residual by construction) masquerade as agreement evidence.
    summary['three_camera_only']={}
    for kind in ('old','R1','mid_R1','empty_mid_R1_transferred'):
        rr=[r for r in rep if r['model']==kind and r['found']==3]
        summary['three_camera_only'][kind]={'n_events':len(rr),**{k:stats([v for r in rr for v in r[k]]) for k in ('pair_mm','nearest_end_pair_mm','axis_normal_mm','endpoint_along_mm')}}
    # Endpoints matched to the axis-intersection candidate: excludes simply choosing a flight as tip.
    # Still no independent truth: report as consistency diagnostic only.
    summary['intrinsic_summary']={}
    for cid,values in diag['full_camera'].items():
        fits=values['fitted'];summary['intrinsic_summary'][cid]=[{'fx':v['fit']['K'][0][0],'fy':v['fit']['K'][1][1],
                    'cx':v['fit']['K'][0][2],'cy':v['fit']['K'][1][2],'cv_rms_mm':v['cv_mm']['rms'],
                    'condition':v['jacobian_singular_values'][0]/v['jacobian_singular_values'][-1]} for v in fits]
    save(out/'tables_summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    run(ap.parse_args())
