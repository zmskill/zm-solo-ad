"""Screening aid. Are almost all tracked details moving as one picture?
A global fit is a warning, not an aesthetic judgement or proof of a production method.
"""
import json
from pathlib import Path
from subprocess import check_output
import sys
sys.dont_write_bytecode=True

def pair(a,b,cv,np):
    pts=cv.goodFeaturesToTrack(a,maxCorners=220,qualityLevel=.007,minDistance=6,blockSize=5)
    if pts is None or len(pts)<14:return None
    kwargs=dict(winSize=(17,17),maxLevel=3,minEigThreshold=.0001)
    f,ok,_=cv.calcOpticalFlowPyrLK(a,b,pts,None,**kwargs)
    back,valid,_=cv.calcOpticalFlowPyrLK(b,a,f,None,**kwargs)
    keep=(ok[:,0]>0)&(valid[:,0]>0)&(np.linalg.norm(back-pts,axis=2).ravel()<1.25)
    if keep.sum()<max(12,.36*len(pts)):return None
    x=pts[keep].reshape((-1,2));y=f[keep].reshape((-1,2))
    m,mask=cv.estimateAffinePartial2D(x,y,method=cv.RANSAC,ransacReprojThreshold=.95,maxIters=300)
    if m is None:return None
    err=np.linalg.norm(x@m[:,:2].T+m[:,2]-y,axis=1)
    # Captions and a fixed background can produce a second, static population.
    # Treat this as ambiguous, never as proof that the foreground is a pasted still.
    residual=np.minimum(err,np.linalg.norm(y-x,axis=1))
    return {'tracks':int(len(x)), 'fit_or_fixed':round(float((residual<1.15).mean()),3), 'fit':round(float((err<1.15).mean()),3),
            'moved':int((err>=1.75).sum()),'p90':round(float(np.percentile(err,90)),2)}

def scan(movie,fps,n,at=()):
    # This module is never required inside Blender or on machines without OpenCV.
    try:
        import cv2 as cv
        import numpy as np
    except (ImportError,RuntimeError,OSError):
        return {'status':'manual','reason':'当前解释器无可用的 OpenCV 和 NumPy。须按原速和停镜试拍对照。'}
    cv.setNumThreads(1);cv.setRNGSeed(0)
    step=max(1,round(fps/4),(n+178)//179)
    points=sorted({*range(0,n,step),n-1,*at})
    if not 0<len(points)<=200 or points[0]<0 or points[-1]>=n:raise ValueError('抽样帧号越界')
    h,w=320,320
    sel='+'.join('eq(n\\,%d)'%k for k in points)
    data=check_output(['ffmpeg','-v','error','-xerror','-threads','2','-nostdin','-protocol_whitelist','file,pipe','-i',str(movie),
          '-map','0:V:0','-an','-sn','-dn','-vf','select='+sel+',scale=320:320:force_original_aspect_ratio=decrease:flags=area,pad=320:320:(ow-iw)/2:(oh-ih)/2,format=gray',
          '-fps_mode','passthrough','-frames:v',str(len(points)),'-f','rawvideo','-'])
    if len(data)!=h*w*len(points):raise ValueError('没有解码出指定的抽样帧')
    frames=np.frombuffer(data,np.uint8).reshape((-1,h,w))
    tests=[]
    for j in range(1,len(points)):
        if points[j]-points[j-1]<max(1,step//2):continue
        d=pair(frames[j-1],frames[j],cv,np)
        tests.append({'frames':[points[j-1],points[j]],'analysis':d})
    valid=[t for t in tests if t['analysis']]
    flat=[t for t in valid if t['analysis']['fit_or_fixed']>=.91 and t['analysis']['fit']>=.68]
    spans=[]
    for t in flat:
        p,q=t['frames']
        if spans and spans[-1][-1]==p:spans[-1][-1]=q
        else:spans.append([p,q])
    region=[t for t in valid if at and t['frames'][0]>=at[0] and t['frames'][1]<=at[-1]]
    score=len(flat)/max(1,len(valid))
    hero=sum(t in flat for t in region)/len(region) if region else None
    if len(valid)<max(3,.3*len(tests)):status='uncertain'
    elif score>=.80 or (len(region)>=2 and hero>=.80):status='check-plane'
    else:status='inspect'
    return {'status':status,'pairs':len(tests),'tracked':len(valid),'map_or_stationary':len(flat),
            'hero_pairs':len(region),'hero_fraction':None if hero is None else round(hero,3),
            'spans':[s for s in spans if s[1]-s[0]>=fps*.65],'sample_step':step,'details':tests}

def main():
    from fractions import Fraction
    import argparse
    p=argparse.ArgumentParser(description='只读排查整图运动。任何读数都需要看片，不能自动确认购买欲或制作工具。')
    p.add_argument('film',type=Path)
    p.add_argument('--at',type=int,nargs=3,metavar=('BEFORE','TURN','AFTER'))
    a=p.parse_args();f=a.film.expanduser().resolve(strict=True)
    v=json.loads(check_output(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-select_streams','V:0',
       '-count_frames','-show_entries','stream=avg_frame_rate,nb_read_frames,width,height','-of','json',str(f)]))['streams'][0]
    n=int(v['nb_read_frames']);fps=float(Fraction(v['avg_frame_rate']))
    if a.at and sorted(set(a.at))!=a.at:raise ValueError('帧号从小到大')
    result=scan(f,fps,n,a.at or ())
    # Short ad diagnostics. Use the same primary stream as the probe; very
    # long videos retain the original sparse-only inspection.
    if fps>0 and n<=fps*60:
        from check_ad import visual
        stats=visual(f,dict(width=int(v['width']),height=int(v['height']),fps=fps),'0:V:0')
        if stats['decoded_frames']==n:
            result['follow_frames_inclusive']=stats['follow_frames_inclusive']
            if result['follow_frames_inclusive']:
                result['follow_note']='按帧号从 0 起连看，沿主物追快慢与受力。明暗和运镜也会入选，不表示有错。'
    if 'details' in result:result['details']=result.pop('details')
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    main()
