"""Decode the delivered film, check its frame sheet and make a local review page."""
import array
from fractions import Fraction
import html
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote
from studio import call, inside, need, write, digest
from post import probe

def loudness(src):
    cmd=['ffmpeg','-nostdin','-hide_banner','-nostats','-protocol_whitelist','file,pipe','-i',src,
         '-map','0:a:0','-af','ebur128=peak=true','-f','null','-']
    p=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    need(not p.returncode,'无法分析响度，检查 FFmpeg 是否含 ebur128')
    final=p.stderr.decode(errors='replace').rsplit('Summary:',1)[-1]
    def val(pattern):
        m=re.search(pattern+r'\s*(-?(?:\d+(?:\.\d+)?|inf))',final)
        need(m is not None,'响度报告格式异常')
        v=float(m.group(1))
        return round(v,2) if math.isfinite(v) else None
    return {'LUFS':val(r'\bI:'),'true_peak_dBTP':val('Peak:'),'LRA':val('LRA:')}

def level_near_cues(src,cfg):
    # This checks level only. It cannot identify sounds or prove synchrony.
    events=[e for e in cfg.get('cues',[]) if e.get('sync')]
    if not events:return []
    ch=2
    raw=call(['ffmpeg','-v','error','-xerror','-nostdin','-protocol_whitelist','file,pipe','-i',src,
                 '-map','0:a:0','-ac',ch,'-ar',48000,'-f','s16le','-'])
    x=array.array('h',raw)
    if sys.byteorder=='big':x.byteswap()
    def idx(k):return max(0,round(k*48000/cfg['fps'])*ch)
    out=[]
    for e in events:
        k=e['frame']
        v=x[idx(k-1):idx(k+2)]
        peak=max(map(abs,v),default=0)
        out.append({'frame':k,'event':e['event'],'window_sample_peak_dBFS':round(20*math.log10(peak/32768),1) if peak else None})
    return out

# Count transitions into clipping on just part of the image while the rest
# stays substantially stable. A cut, intentional occlusion or lighting cue
# can qualify. Keep these as inspection markers, never label a render bad.
_CLIP=bytes(1 if y<5 else 2 if y>250 else 0 for y in range(256))
def clip_edges(previous,current,width,i):
    a=previous.translate(_CLIP);b=current.translate(_CLIP)
    n=len(b);found=[]
    for val,name in ((1,'black'),(2,'white')):
        step=b.count(val)-a.count(val)
        if not .018*n<=abs(step)<=.38*n:continue
        old,new=(a,b) if step>0 else (b,a)
        ix=[j for j,y in enumerate(new) if y==val and old[j]!=val]
        if len(ix)>2*abs(step):continue
        total=sum(abs(x-y) for x,y in zip(previous,current))
        jump=sum(abs(previous[j]-current[j]) for j in ix)
        outside=(total-jump)/max(1,n-len(ix))
        if jump/len(ix)<26 or outside>6:continue
        # Give the operator one point actually in the region, in image coordinates.
        j=ix[len(ix)//2]
        found.append(dict(frame=i,level=name,edge='enter' if step>0 else 'leave',
            net_percent=round(step*100/n,2),sample_xy_percent=[round(100*(j%width+.5)/width,1),
             round(100*(j//width+.5)/(n//width),1)]))
    return found

def change_box(delta,width):
    # Bounds of contrast that moved OR changed. Not an object track.
    active=[i for i,x in enumerate(delta) if x>=42]
    if len(active)<7:active=[i for i,x in enumerate(delta) if x>=21]
    if not 7<=len(active)<=len(delta)/3:return None
    trim=len(active)//50
    cols=sorted(i%width for i in active)
    return (cols[trim],active[trim]//width,cols[-1-trim],active[-1-trim]//width)

def follow_windows(boxes,fps):
    # One low-cost pass over the existing 45-pixel short edge. Rank sustained
    # movement across several pairs; ignore single-step cuts and full flashes.
    # boxes[i] describes frames i and i+1. Result endpoints are inclusive.
    size=max(5,min(10,round(fps*.2)))
    picks=[];out=[]
    for i in range(len(boxes)-size+1):
        win=boxes[i:i+size]
        if None in win:continue
        if any(max(a[j],b[j])>min(a[j+2],b[j+2])+1
               for a,b in zip(win,win[1:]) for j in (0,1)):continue
        for xs in zip(*win):
            span=abs(xs[0]-xs[-1])
            if span<10:continue
            steps=[abs(b-a) for a,b in zip(xs,xs[1:])]
            if sum(steps)>span+2 or max(steps)>.55*span or sum(v>0 for v in steps)<3:continue
            picks.append((span-max(steps),i))
    for _,i in sorted(picks,reverse=True):
        a,b=max(0,i-2),i+size
        if all(max(a,l)-min(b,r)>=max(size,round(.28*fps)) for l,r in out):
            out.append([a,b])
            if len(out)==3:break
    return sorted(out)

def visual(src,cfg,stream="0:v:0"):
    width,height=(45,80) if cfg['height']>=cfg['width'] else (80,45)
    count=width*height
    proc=subprocess.Popen(['ffmpeg','-v','error','-xerror','-nostdin','-protocol_whitelist','file,pipe','-i',src,
          '-map',stream,'-vf',f'scale={width}:{height}:flags=area,format=gray','-fps_mode','passthrough',
          '-f','rawvideo','-'],stdout=subprocess.PIPE)
    i=0
    low=[];high=[];still=[];cuts=[];isolated=[];edges=[]
    prev=None;two_back=None;prior_jump=0;boxes=[]
    start=None
    while True:
        buf=proc.stdout.read(count)
        if not buf:break
        need(len(buf)==count,'解码末帧不完整')
        luma=sum(buf)/count
        if luma<4:low.append(i)
        if luma>251:high.append(i)
        if prev is not None:
            delta=[abs(a-b) for a,b in zip(prev,buf)]
            change=sum(delta)/count
            boxes.append(change_box(delta,width))
            # A sampled contact sheet missed a single frame from the next shot.
            edges.extend(clip_edges(prev,buf,width,i))
            # An A -> B -> A shape merits a look. A deliberate flash can also fit.
            jump=min(prior_jump,change)
            if two_back is not None and jump>=12:
                recovery=sum(abs(a-b) for a,b in zip(two_back,buf))/count
                if recovery<=max(3,.28*jump):
                    isolated.append({'frame':i-1,'in':round(prior_jump,2),
                                     'out':round(change,2),'across':round(recovery,2)})
            prior_jump=change
            if change>32:cuts.append(i)
            if change<.32:
                if start is None:start=i-1
            elif start is not None:
                if i-start>=max(3,cfg['fps']*.25):still.append([start,i-1])
                start=None
        two_back,prev=prev,buf
        i+=1
    proc.stdout.close()
    need(not proc.wait(),'视频流解码有误')
    if start is not None and i-start>=max(3,cfg['fps']*.25):still.append([start,i-1])
    return {'decoded_frames':i,'dark':low,'bright':high,'low_motion_inclusive':still,'strong_changes':cuts,'isolated_changes':isolated,'local_clipping':edges,
            'follow_frames_inclusive':follow_windows(boxes,cfg['fps'])}

def pace_hint(stats,fps,first=0):
    # Find the actual intervals in this cut. A held pose may be essential.
    spans=stats['low_motion_inclusive']
    flashes=[v['frame'] for v in stats['isolated_changes']]
    hints=[]
    if spans:
        runs=sorted(sorted(spans,key=lambda p:p[0]-p[1])[:5])
        times='、'.join(f'{(a+first)/fps:.2f}–{(b+first+1)/fps:.2f}' for a,b in runs)
        hints.append('工程时间 '+times+' 秒变化很小。连前后声音一起看，停下时还有什么可等？定版和有意的停顿可保留。')
    if flashes:
        hints.append('工程帧 '+str([f+first for f in flashes[:8]])+' 前后出现瞬变，分辨有意闪切或误入单帧。')
    travel=stats.get('follow_frames_inclusive',[])
    if travel:
        points='、'.join(f'{a+first}–{b+first}' for a,b in travel)
        hints.append('连看第 '+points+' 帧，跟主物走一遍，快慢与受力或表演相符吗？只是缩图的变化位置，运镜和光线也会入选。')
    return ' '.join(hints)

def contact(src,root,cfg):
    shots=cfg['shots']
    indices=sorted(set([min(e['end']-1, int(e['start']+(e['end']-e['start'])*.58)) for e in shots]+[0,cfg['frames']-1]))
    if len(indices)>28:indices=[indices[round(k*(len(indices)-1)/27)] for k in range(28)]
    cols=min(4,len(indices))
    rows=math.ceil(len(indices)/cols)
    picks='+'.join('eq(n\\,'+str(k)+')' for k in indices)
    vf=f'select={picks},scale=300:420:force_original_aspect_ratio=decrease:force_divisible_by=2,tile={cols}x{rows}:padding=3:margin=3:color=0x16161a'
    call(['ffmpeg','-v','error','-nostdin','-n','-protocol_whitelist','file,pipe','-i',src,
          '-vf',vf,'-fps_mode','vfr','-frames:v',1,'-q:v',2,'-update',1,root/'proof.jpg'])
    return indices

def cue_images(src,root,cfg,extra=(),follow=()):
    # Inspect the frames that prove a product action, independently of sound.
    # A silent product test exposed that mid-shot contact sheets can miss both drops.
    total=cfg['frames'];radius=max(2,round(cfg['fps']*.10))
    targets=sorted({e['frame'] for e in cfg.get('cues',[])}.union(extra))
    track={str(t):[k for k in (t-radius,t-1,t,t+1,t+radius) if 0<=k<total] for t in targets}
    for a,b in follow:
        t=str((a+b)//2)
        track[t]=sorted(set(track.get(t,())).union(range(a,b+1)))
    if not track:return {}
    gather=sorted({a for ks in track.values() for a in ks})
    folder=root/'motion';folder.mkdir()
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        w=Path(tmp)
        for i in range(0,len(gather),160):
            group=gather[i:i+160]
            sel='+'.join(f'eq(n\\,{k})' for k in group)
            vf=f'select={sel},scale=246:340:flags=lanczos:force_original_aspect_ratio=decrease:force_divisible_by=2'
            call(['ffmpeg','-v','error','-xerror','-nostdin','-n','-protocol_whitelist','file,pipe','-i',src,
                  '-map','0:V:0','-vf',vf,'-fps_mode','passthrough','-q:v',2,'-start_number','0','%06d.jpg'],at=w)
            files=sorted(w.glob('*.jpg'))
            need(len(files)==len(group),'关键动作抽帧数不符。请核对实际画面和视频时间戳')
            for path,k in zip(files,group):path.rename(folder/(str(k)+'.jpg'))
    return track

def compare_audio(src,master,cfg):
    """Check that a local AAC export carries the intended mix at zero lag.
    Ignore very quiet blocks. A lossy codec cannot be tested as a file hash."""
    n=cfg['frames'];fps=cfg['fps'];duration=n/fps;sr=12000
    count=round(duration*sr)*2
    def track(file):
        a=array.array('h')
        data=call(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file,pipe',
                   '-i',file,'-map','0:a:0','-t',format(duration+.1,'.9f'),'-vn','-ar',sr,'-ac','2',
                   '-f','s16le','pipe:1'])
        a.frombytes(data)
        if sys.byteorder!='little':a.byteswap()
        return a
    src_info=probe(master)
    need(master.is_file() and src_info['streams'] and all(x['codec_type']=='audio' for x in src_info['streams'])
         and len(src_info['streams'])==1,'指定混音只允许单音轨文件')
    need(abs(float(src_info['format'].get('duration',0))-duration)<.5/fps,'指定混音与帧表相差至少半帧')
    x,y=track(master),track(src)
    need(min(len(x),len(y))>=count-6,'音频可解码时长不足')
    count=min(count,len(x),len(y))
    window=sr//2
    checks=[];refsum=0;diffsum=0
    def snr(ref,err):return round(10*math.log10((ref+1)/(err+1)),2)
    for start in range(0,count,window):
        bound=min(start+window,count)
        left=x[start:bound];right=y[start:bound]
        ref=sum(a*a for a in left);diff=sum((a-b)**2 for a,b in zip(left,right))
        refsum+=ref;diffsum+=diff
        if max(ref,diff)<(bound-start)*32**2:continue
        checks.append({'frame':round(fps*start/(2*sr)),'snr_db':snr(ref,diff)})
    weak=[z['frame'] for z in checks if z['snr_db']<8]
    return {'master':master.name,'master_sha256':digest(master),'at_zero_lag_snr_db':snr(refsum,diffsum),
            'window_ms':250,'rate':sr,'active_windows':len(checks),
            'weak_windows_starting_near_frames':weak,'worst_windows':sorted(checks,key=lambda t:t['snr_db'])[:5]}

def timing_sheet(r):
    c=r['target'];fps=c['fps'];n=c['frames']
    lines=[c['product'],r['file']+' · '+str(n)+' 帧 · '+str(fps)+' fps · '+format(n/fps,'.3f')+' 秒',
           '画面与声音  ·  从第 0 帧计，止帧不含。实际听看以成片为准。','']
    for s in c['shots']:
        a,b=s['start'],s['end']
        lines.extend([f"{a:04d}–{b:04d}   {a/fps:.3f}–{b/fps:.3f} s",s['action'],s['camera'],s['sound'],''])
    if c.get('cues'):
        silent=c.get('silent',False)
        lines.append('帧号　秒　'+('' if silent else '采样点＠48kHz　')+'计划事件')
        for cue in c['cues']:
            k=cue['frame']
            lines.append(f"{k:04d}　{k/fps:.3f}　"+('' if silent else f"{round(k*48000/fps)}　")+cue['event'])
    lines.extend(['','影片 SHA256  '+r['sha256'],'时间表 SHA256  '+r['plan_sha256']])
    if r.get('master_sha256'): lines.append('比对混音 SHA256  '+r['master_sha256'])
    return '\n'.join(lines)+'\n'

def audit(a,cfg):
    src=inside(a.root,a.movie)
    dest=inside(a.root,a.report)
    need(not dest.exists(),'用未占用的报告目录，保留前次审片记录')
    dest.parent.mkdir(exist_ok=True,parents=True)
    p=probe(src)
    errors=[];notes=[]
    def require(ok,text):
        if not ok:errors.append(text)
    v=[s for s in p['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic')]
    au=[s for s in p['streams'] if s['codec_type']=='audio']
    need(v,'没有视频流')
    require(len(v)==1,'核查多视频流')
    require(len(au)==(0 if cfg.get('silent') else 1),'音轨数与计划不符')
    fps=cfg['fps'];n=cfg['frames'];d=n/fps
    vs=v[0]
    require(vs['width']==cfg['width'] and vs['height']==cfg['height'],'画幅不符')
    require(vs.get('codec_name')=='h264' and vs.get('pix_fmt')=='yuv420p','检查 H.264 / 4:2:0 兼容性')
    require(Fraction(vs['avg_frame_rate'])==fps and Fraction(vs['r_frame_rate'])==fps,'帧率不符')
    require(abs(float(p['format']['duration'])-d)<0.5/fps+.001,'容器总时长不符')
    require(abs(float(vs.get('duration',0))-d)<0.5/fps+.001,'视频时长不符')
    require(abs(float(vs.get('start_time',0)))<.5/fps,'画面起始偏移')
    if any(vs.get(x)!='bt709' for x in ('color_space','color_primaries','color_transfer')):
        notes.append('色彩标记未完整声明 BT.709，核对实际色彩。')
    if vs.get('sample_aspect_ratio','1:1')!='1:1':notes.append('检查非方形像素。')
    if any(d.get('rotation',0) for d in vs.get('side_data_list',[])):notes.append('视频含显示旋转，检查手机播放。')
    vstats=visual(src,cfg)
    require(vstats['decoded_frames']==n,'实际解码帧数不符')
    flags=[x['frame'] for x in vstats['isolated_changes']]
    if flags:
        notes.append('发现 '+str(len(flags))+' 处可能只闪一帧的画面。帧号从 0 起，先查 '+str(flags[:12])+'。请核对是否有意安排。')
    edges=sorted(set(x['frame'] for x in vstats['local_clipping']))
    if edges:
        notes.append('第 '+str(edges[:12])+' 帧附近局部突然变黑、变白或恢复。核对有意遮挡、闪光、材质与渲染分段。')
    pace=pace_hint(vstats,fps)
    if pace:notes.append(pace)
    if vstats['dark'] or vstats['bright']:notes.append('有近黑或近白画面，核对曝光或黑场。')
    l={};levels=[]
    if au:
        s=au[0]
        require(abs(float(s.get('duration',0))-d)<max(.5/fps,.024),'音频时长不符')
        require(abs(float(s.get('start_time',0)))<.5/fps,'声音起始偏移')
        require(s.get('channels')==2 and s.get('sample_rate')=='48000' and s.get('codec_name')=='aac','检查双声道 48 kHz AAC')
        l=loudness(src)
        levels=level_near_cues(src,cfg)
        require(l['true_peak_dBTP'] is not None and l['LUFS'] is not None and l['LUFS']>-69.9,'有声片音轨无有效信号')
        if (l['true_peak_dBTP'] or 0)>-1:notes.append('真峰值余量不足 1 dB，复听后调整。')
        if l['LUFS'] is not None and not -16<=l['LUFS']<=-13:notes.append('响度在常用试听起点之外，核对设计。')
        for q in levels:
            peak=q['window_sample_peak_dBFS']
            if peak is None or peak<-50:notes.append(f"第 {q['frame']} 帧附近很轻，复听动作起音。")
    match=None
    if getattr(a,'master',None):
        need(au and not cfg.get('silent'),'静音片不能核对有声混音')
        match=compare_audio(src,inside(a.root,a.master),cfg)
        weak=match['weak_windows_starting_near_frames']
        if match['active_windows']:
            require(match['at_zero_lag_snr_db']>=8 and not weak,'与指定混音不一致，请核对版本和起始位置')
            if weak:notes.append('混音波形偏差较大的区间从这些帧附近开始 '+str(weak[:10]))
        else:notes.append('混音太轻，无法可靠判断音轨版本。')
    result={'file':src.name,'sha256':digest(src),'target':cfg,'measured':{'width':vs['width'],'height':vs['height'],
            'duration':float(p['format']['duration']),'rate':vs['avg_frame_rate'],'audio_streams':len(au),
            'video':vstats,'audio':l,'comparison':match,'window_levels':levels},'errors':errors,'review':notes}
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        td=Path(tmp)
        if vstats['decoded_frames']==n:
            result['proof_frames']=contact(src,td,cfg)
            result['event_frames']=cue_images(src,td,cfg,flags[:12]+edges[:12],vstats.get('follow_frames_inclusive',()))
        result['plan_sha256']=digest(inside(a.root,'plan.json'))
        if getattr(a,'master',None):result['master_sha256']=digest(inside(a.root,a.master))
        (td/'timeline.txt').write_text(timing_sheet(result),encoding='utf8')
        write(td/'report.json',result)
        (td/'index.html').write_text(page(result,quote(os.path.relpath(src,dest))),encoding='utf8')
        need(not dest.exists(),'报告目录已被占用')
        td.rename(dest)
    print('视频',vstats['decoded_frames'],'帧 /',p['format']['duration'],'秒，音频',l or '无')
    print('报告',dest/'index.html')
    print('人工回看',notes or '另查物理、产品、意图、起音。')
    need(not errors,'技术问题 '+' / '.join(errors))

def page(res,url):
    c=res['target'];m=res['measured'];f=c['fps'];n=c['frames'];esc=html.escape
    stats=f"{m['width']} × {m['height']}　{m['video']['decoded_frames']} 帧　{m['duration']:.3f} 秒"
    if m['audio']:stats+=f"　{m['audio']['LUFS']} LUFS　{m['audio']['true_peak_dBTP']} dBTP"
    else:stats+='　无音轨'
    def jump(k,txt):return f'<button data-k="{k}">{esc(txt)}</button>'
    rows=''.join(f'<tr id="r{i}"><td>{jump(s["start"],str(s["start"]).zfill(3))}<small>{s["start"]/f:.2f}s</small></td><td><b>{esc(s["action"])}</b><small>{esc(s["camera"])}</small></td><td>{esc(s["sound"])}</td></tr>' for i,s in enumerate(c['shots']))
    evidence=res.get('event_frames',{})
    cues=''.join('<button class="event" data-k="'+str(q['frame'])+'">'+esc(f"{q['frame']} · {q['event']}")+'</button>' for q in c.get('cues',[]))
    if evidence:
        spans=m['video'].get('follow_frames_inclusive',[])
        if spans:
            cues+='<h3>沿主体看快慢</h3>'+''.join(f'<button class="event" data-k="{(a+b)//2}">连看 {a}–{b} 帧</button>' for a,b in spans)
        suspect=[q['frame'] for q in m['video'].get('isolated_changes',[]) if str(q['frame']) in evidence]
        if suspect:
            cues+='<h3>有意闪光，还是接错了一帧？</h3>'+''.join(f'<button class="event isolated" data-k="{j}">回看第 {j} 帧</button>' for j in suspect[:12])
        edges=sorted(set(q['frame'] for q in m['video'].get('local_clipping',[]) if str(q['frame']) in evidence))
        if edges:
            cues+='<h3>局部明暗突变</h3>'+''.join(f'<button class="event isolated" data-k="{j}">前后对照 {j} 帧</button>' for j in edges[:12])
        cues='<h2>关键动作</h2><p>点击查看成片解码的前后帧。高亮为本次回看的位置。</p>'+cues+'<h3 id="which"></h3><div id="strip"></div>'
    hint='无声片。对照动作前后，核对实际落点。' if c.get('silent') else '动作前后一帧的电平仅供定位复听，音量无法证明同步或动作成立。'
    notes=''.join('<li>'+esc(x)+'</li>' for x in res['errors']+res['review'])
    proof='<img src="proof.jpg" alt="各段缩图"><p>抽帧顺序 '+', '.join(map(str,res['proof_frames']))+'</p>' if res.get('proof_frames') else ''
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>本地审片</title><style>*{box-sizing:border-box}body{margin:0;background:#101619;color:#f4f6f3;font:15px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}main{max-width:1250px;margin:auto;padding:4vw;display:grid;grid-template-columns:minmax(280px,.82fr) minmax(400px,1.5fr);gap:4vw}aside{position:sticky;top:4vh;align-self:start}video,img{width:100%;max-height:72vh;object-fit:contain;border-radius:9px;background:#080d0f}img{max-height:none}button{background:#233136;color:#d2efcd;border:1px solid #344447;padding:7px 11px;cursor:pointer;border-radius:7px;font:inherit;margin:3px;line-height:1.45}button:hover,tr.on{background:#304440}h1{font-size:clamp(23px,2.6vw,36px);letter-spacing:-.025em;margin:10px 0 8px}h2{margin:28px 0 8px;font-size:18px}p,small,li,td:last-child{color:#adbdc2}small{display:block}table{width:100%;border-collapse:collapse;font-size:14px}td{padding:11px 7px;border-block-end:1px solid #344042}td:first-child{width:68px;text-align:center}td:last-child{width:33%}a,label{color:#bcf2d9}output{font-variant-numeric:tabular-nums;color:#daebaa}label{letter-spacing:.16em;font-size:12px}.ctrl{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:5px}ul{padding-left:18px}#strip{display:flex;gap:5px;align-items:flex-start}#strip button{display:block;flex:1;min-width:0;padding:2px;margin:0;font-size:12px;font-variant-numeric:tabular-nums}#strip img{display:block;aspect-ratio:auto;border-radius:4px;margin-bottom:2px}#strip button.on,button.event.on{background:#d6f5c8;color:#182321;border-color:#cdfaad}h3{font-size:15px;font-weight:500;color:#cef6dc}table{overflow-wrap:anywhere}button{overflow-wrap:anywhere;max-width:100%}#where{font-size:13px;margin:6px 0;padding:5px 10px}#spot{width:100%;border:1px solid #3d6251;border-radius:8px;background:#172626;color:#d1ecd8;font-size:13px;line-height:1.4;padding:6px;resize:vertical;overflow-wrap:anywhere}#copied{color:#cef6dc;font-size:13px}aside:has(#spot:not([hidden])) video{max-height:50vh}@media(max-width:800px){main{display:block}aside{top:0;background:#101619;padding:9px 0;z-index:2}video{height:36vh}section{padding-top:14px}td{padding:9px 4px}}</style>
<main><aside><video id="v" controls playsinline preload="metadata" src="'''+url+'''"></video><div class="ctrl"><button id="prev">上一帧</button><output id="time">000</output><button id="next">下一帧</button><button id="mute">静音</button></div><small>点帧号定位，左右键逐帧近似查看。精确判帧以解码图为准。</small><button id="where" data-clip="'''+esc(res['file'])+'''" title="暂停并复制当前帧、版本和试听状态，不发送任何内容">复制这一秒的位置</button><small id="copied" role="status"></small><textarea hidden readonly id="spot" rows="3" aria-label="这次复看的位置"></textarea></aside><section><label>一个人的广告公司　/　本地审片</label>
<h1>'''+esc(c['product'])+'''</h1><p>'''+esc(stats)+'''</p><b>'''+('技术检查有异常' if res['errors'] else '文件参数通过，创意与声画须审看')+'''</b><ul>'''+notes+'''</ul><p>'''+hint+'''</p>'''+cues+'''<h2>画面与声音</h2><table>'''+rows+'''</table><h2>镜头连读</h2>'''+proof+'''<a href="timeline.txt">本次声画时间表</a>　<a href="report.json">查看完整检测数据</a></section></main>
<script>const fps='''+str(f)+''', n='''+str(n)+''', list='''+json.dumps([s['start'] for s in c['shots']])+''';
const $=id=>document.getElementById(id),v=$('v'),k=()=>Math.min(n-1,Math.floor(v.currentTime*fps+.00001));
function show(){let a=k();$('time').value=String(a).padStart(3,'0')+' / '+(n-1);list.forEach((t,i)=>$('r'+i).classList.toggle('on',a>=t&&(list[i+1]===undefined||a<list[i+1])));}
function go(a){v.pause();v.currentTime=(Math.max(0,Math.min(n-1,a))+.3)/fps;show()}
$('prev').onclick=()=>go(k()-1);$('next').onclick=()=>go(k()+1);$('mute').onclick=()=>{v.muted=!v.muted};v.onvolumechange=()=>{$('mute').textContent=v.muted?'开声':'静音'};
const moments='''+json.dumps(evidence)+''';
const events=[...document.querySelectorAll('button.event')];
function strip(b){const span=moments[b.dataset.k];if(!span)return;
$('which').textContent=b.textContent;events.forEach(x=>x.classList.toggle('on',x===b));
$('strip').replaceChildren(...span.map(z=>{let m=document.createElement('button'),img=document.createElement('img');img.src='motion/'+z+'.jpg';img.alt='第 '+z+' 帧';m.append(img,String(z));m.classList.toggle('on',z===Number(b.dataset.k));m.onclick=()=>go(z);return m}))}
document.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>{go(Number(b.dataset.k));if(b.classList.contains('event'))strip(b)});
if(events.length)strip(events[0]);
const hasSound='''+json.dumps(bool(m.get('audio_streams')))+''';
const cutId='''+json.dumps(res['sha256'][:12])+''';
const clip=$('where').dataset.clip;
$('where').onclick=async()=>{
 v.pause();const f0=k(), t=(f0/fps).toFixed(2),sound=hasSound?(v.muted||v.volume===0?'静音看':'开声看'):'原片无声轨';
 const s='$zm-solo-ad 请替我复看「'+clip+'」约 '+t+' 秒这一处（从 0 计第 '+f0+' 帧，'+fps+' fps，'+sound+'，版本 '+cutId+'）。看前后动作和节奏，判断这里哪里值得改。';
 const field=$('spot');field.value=s;field.hidden=true;
 let ok=false;try{await navigator.clipboard.writeText(s);ok=true}catch{}
 if(!ok){field.hidden=false;field.focus();field.select();try{ok=document.execCommand('copy')}catch{}}
 $('copied').textContent=ok?'已复制 '+t+' 秒的位置，可粘贴到对话里。':'已选中，请手动复制到对话里。';
};
if(!hasSound)$('mute').hidden=true;
function clearNote(){$('spot').hidden=true;$('copied').textContent=''}
v.addEventListener('play',clearNote);v.addEventListener('seeking',clearNote);v.addEventListener('volumechange',clearNote);
v.ontimeupdate=show;v.onseeked=show;document.onkeydown=e=>{if(e.target===$('spot')||e.ctrlKey||e.metaKey||e.altKey)return;if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();go(k()+(e.key==='ArrowLeft'?-1:1))}};show();</script></html>'''


def inspect_exposure():
    import argparse
    from studio import playback_info
    p=argparse.ArgumentParser(description='小样局部明暗检查。只读，不判断是否为有意布光。')
    p.add_argument('clip',type=Path);p.add_argument('--first',type=int,default=0,help='第一帧对应的零起工程帧号')
    a=p.parse_args()
    need(a.first>=0,'first 请用非负帧号')
    file=a.clip.expanduser().resolve(strict=True)
    info=playback_info(file)
    result=visual(file,dict(width=info['w'],height=info['h'],fps=float(Fraction(info['fps']))))
    need(result['decoded_frames']==info['n'],'试片解码帧数不一致')
    for event in result['local_clipping']:event['project_frame']=event['frame']+a.first
    print(json.dumps(dict(sha256=digest(file),frames=info['n'],first=a.first,
        local_clipping=result['local_clipping'],dark=result['dark'],bright=result['bright'],
        hint='见 local_clipping 的前后帧，enter 进入、leave 恢复。画面坐标从左上起，单位百分比。仍需看原速。'),
        ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:inspect_exposure()
    except (OSError,ValueError,KeyError,RuntimeError) as exc:sys.exit('明暗未核对。'+str(exc))
