"""FFmpeg frame-locked local mixer and safe master export."""
from pathlib import Path
from fractions import Fraction
import json
import math
import shutil
import struct
import os
from types import SimpleNamespace
import tempfile
from studio import inside, need, call, read, digest

RATE=48000
def snd(x):
    return round(x*RATE)

def probe(src):
    need(src.is_file(),f'找不到文件 {src.name}')
    return json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_streams',
                   '-show_format','-of','json',src],True))

def num(v,lo,hi,key):
    need(type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi, f'{key} 范围 {lo} 到 {hi}')
    return v

def fresh(root,name,suffix):
    out=inside(root,name)
    need(out.suffix.lower()==suffix and not out.exists() and not out.is_symlink(), '输出必须是新文件 '+suffix)
    out.parent.mkdir(exist_ok=True,parents=True)
    return out

def aud_duration(path):
    p=probe(path)
    ss=[s for s in p['streams'] if s['codec_type']=='audio']
    need(len(ss)==1,'输入必须只有一条音轨 '+path.name)
    d=float(ss[0].get('duration',p['format'].get('duration',0)))
    need(d>0,'无法确定声源时长 '+path.name)
    return d

def safe_input(cmd,src):
    cmd.extend(['-protocol_whitelist','file,pipe','-i',src])

def mix(a,cfg):
    need(not cfg.get('silent',False),'静音项目不混音')
    dest=fresh(a.root,a.wav,'.wav')
    recipe=read(inside(a.root,a.recipe))
    need(set(recipe)<={'tracks','master_db'},'请检查混音总线字段')
    tracks=recipe['tracks']
    need(isinstance(tracks,list) and 0<len(tracks)<=192, '需要 1–192 个声音事件。更复杂时先分轨预混。')
    fps=cfg['fps']
    n=cfg['frames']
    samples=snd(n/fps)
    cmd=['ffmpeg','-nostdin','-v','error','-n']
    nodes=[]
    for i,t in enumerate(tracks):
        need(set(t)<={'file','at','from','frames','gain_db','rate','fade_in','fade_out','lowpass','highpass'},f'第 {i+1} 个声音事件有未知字段')
        src=inside(a.root,t['file'])
        sec=aud_duration(src)
        safe_input(cmd,src)
        at=t['at']
        need(type(at) is int and 0<=at<n,'at 需是片内整数帧')
        start=num(t.get('from',0),0,sec,'from')
        rate=num(t.get('rate',1),.125,8,'rate')
        rate=round(rate*RATE)/RATE
        length=t.get('frames',n-at)
        need(type(length) is int and 0<length<=n-at,'声音越过片尾或长度错误')
        delay=snd(at/fps)
        count=min(snd((sec-start)/rate),snd((at+length)/fps)-delay)
        need(count>1,'声源被截空')
        gain=num(t.get('gain_db',0),-160,48,'gain_db')
        fi=snd(num(t.get('fade_in',0),0,3600,'fade_in'))
        fo=snd(num(t.get('fade_out',0),0,3600,'fade_out'))
        need(fi+fo<=count+1,'淡入淡出长于实际声音 '+src.name)
        filters=['aresample=48000','aformat=sample_fmts=fltp:channel_layouts=stereo',
                 f'atrim=start_sample={snd(start)}','asetpts=PTS-STARTPTS']
        if rate!=1:
            filters+=[f'asetrate={snd(rate)}','aresample=48000']
        filters+=[f'atrim=end_sample={count}',f'volume={gain}dB:precision=float']
        for fx in ('highpass','lowpass'):
            if fx in t:
                filters.append(fx+'=f='+str(num(t[fx],10,23000,fx)))
        if fi: filters.append(f'afade=t=in:ss=0:ns={fi}')
        if fo: filters.append(f'afade=t=out:ss={count-fo}:ns={fo}')
        filters.append(f'adelay={delay}S:all=1')
        nodes.append(f'[{i}:a:0]'+','.join(filters)+f'[t{i}]')
    master=num(recipe.get('master_db',0),-160,48,'master_db')
    nodes.append(''.join(f'[t{i}]' for i in range(len(tracks)))+
                 f'amix=inputs={len(tracks)}:duration=longest:normalize=0,volume={master}dB:precision=float,apad,atrim=end_sample={samples},asetpts=PTS-STARTPTS[m]')
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        tmp=Path(td)/'mix.wav'
        cmd+=['-filter_complex',';'.join(nodes),'-map','[m]','-c:a','pcm_s24le','-ar','48000','-ac','2',tmp]
        call(cmd)
        need(abs(aud_duration(tmp)*RATE-samples)<1.5,'混音时长异常')
        need(not dest.exists(),'输出被占用')
        tmp.rename(dest)
    print(dest.name, samples, '采样 / 声道。保持指定增益。需试听并检查峰值。')

def verify_frames(folder,cfg):
    names={f'{k:04d}.png' for k in range(cfg['frames'])}
    files={p.name for p in folder.glob('*.png') if p.stem.isdecimal()}
    need(files==names, '缺帧或多帧 '+str(sorted(files^names)[:5]))
    for name in sorted(names):
        src=inside(folder,name)
        with src.open('rb') as f:
            header=f.read(24)
        need(header.startswith(b'\x89PNG\r\n\x1a\n') and len(header)==24 and
             struct.unpack('>II',header[16:24])==(cfg['width'],cfg['height']),'尺寸或格式错误 '+name)

def render_signature(a,folder):
    proof=inside(folder,'render.json')
    need(proof.is_file(),'需要渲染清单 render.json')
    need(getattr(a,'blend',None),'请用 --blend 指定与渲染清单配套的 .blend 工程')
    table=read(proof)
    need(isinstance(table,dict),'无效的渲染清单')
    need(table.get('purpose') not in ('probe','keys'),'临时预演和待审关键帧不能作正式底片')
    for fn,label in [(inside(a.root,'plan.json'),'plan'),(inside(a.root,a.blend),'blend'),
                     (Path(__file__).with_name('render_blender.py'),'script')]:
        need(table.get(label+'_sha256')==digest(fn),'本次试剪与渲染签名不一致 '+label)
    return table

def proof_size(a,cfg,folder):
    # Preview a *complete* lower resolution render without weakening the delivery check.
    work=a.root/'work'
    need(not work.is_symlink() and inside(a.root,a.output).is_relative_to(work)
         and folder.is_relative_to(work),'试剪只允许读写 work/ 内的渲染和输出')
    table=render_signature(a,folder)
    pct=table.get('scale')
    need(type(pct) is int and 1<=pct<=100,'清单缺少有效的缩放比例')
    w,h=cfg['width'],cfg['height']
    iw,ih=w*pct//100,h*pct//100
    need(min(iw,ih)>=4 and (iw,ih)==(table.get('width'),table.get('height')),'渲染清单的画幅与计划不一致')
    # Blender truncates, but libx264 4:2:0 needs even dimensions.
    gcd=math.gcd(w,h)
    k=2*max(1,round(gcd*pct/200))
    outw,outh=k*(w//gcd),k*(h//gcd)
    if abs(outw-iw)>max(4,iw*.08) or abs(outh-ih)>max(4,ih*.08):
        outw,outh=iw+iw%2,ih+ih%2
    return dict(cfg,width=iw,height=ih),outw,outh

def pickup_frames(a,folder,cfg,tmp):
    """Re-shoot selected intervals at full size. The base render is never changed."""
    name=inside(a.root,a.pickups)
    rule=read(name)
    need(getattr(a,'blend',None),'补拍需要原始 --blend')
    need(isinstance(rule,dict) and set(rule)=={'replacements'} and
         isinstance(rule['replacements'],list) and rule['replacements'],'补拍表必须指定 replacements')
    total=cfg['frames']
    which=[0]*total
    sources=[];seq=[]
    def register(frame_dir,scene):
        proof=render_signature(SimpleNamespace(root=a.root,blend=scene),frame_dir)
        # first_frame belongs to the scene. render_blender maps first_frame+k to the PNG named k.
        need(type(proof.get('first_frame')) is int,'补拍清单需要有效的场景起帧')
        need((proof.get('scale'),proof.get('width'),proof.get('height'))==
             (100,cfg['width'],cfg['height']),'补拍全程需要同画幅的原尺寸序列')
        need(frame_dir not in seq,'同一补拍序列请合并区间，不能重复登记')
        seq.append(frame_dir)
        sources.append(dict(frames=str(frame_dir.relative_to(a.root)),
                    blend=str(inside(a.root,scene).relative_to(a.root)),render=proof))
    register(folder,a.blend)
    for i,r in enumerate(rule['replacements'],1):
        need(isinstance(r,dict) and set(r)=={'frames','blend','ranges'} and
             isinstance(r['ranges'],list) and r['ranges'],'需要补拍序列、工程和区间')
        register(inside(a.root,r['frames']),r['blend'])
        for span in r['ranges']:
            need(isinstance(span,list) and len(span)==2 and all(type(x) is int for x in span)
                 and 0<=span[0]<span[1]<=total,'补拍区间越界或为空')
            start,end=span
            need(not any(which[start:end]),'补拍区间重叠')
            which[start:end]=[i]*(end-start)
    out=tmp/'cut';out.mkdir()
    shots=[]
    for k,i in enumerate(which):
        fn=f'{k:04d}.png'
        f=inside(seq[i],fn)
        need(f.is_file(),'补拍缺帧 '+fn)
        try:os.link(f,out/fn)
        except OSError:shutil.copyfile(f,out/fn)
        shots.append(dict(frame=k,source=i,sha256=digest(out/fn)))
    verify_frames(out,cfg)
    return out,dict(sources=sources,selected=shots,recipe_sha256=digest(name))

def encode(a,cfg):
    rough=getattr(a,'cmd','')=='rough'
    folder=inside(a.root,a.frames)
    if rough:actual,w,h=proof_size(a,cfg,folder)
    else:actual,w,h=cfg,cfg['width'],cfg['height']
    verify_frames(folder,actual)
    # Render manifest locks the active plan. Non-Blender frame sources can still be encoded.
    if not rough and (getattr(a,'blend',None) or (folder/'render.json').exists() or (folder/'render.json').is_symlink()):
        table=render_signature(a,folder)
        need((table.get('width'),table.get('height'),table.get('scale'))==(w,h,100),
             '成片需要百分之百分辨率的渲染清单')
    output=fresh(a.root,a.output,'.mp4')
    fps=cfg['fps']
    length=cfg['frames']/fps
    need(0<=a.crf<=35,'CRF 范围 0 到 35')
    need(bool(a.audio)!=cfg.get('silent',False),'有声片需 --audio。静音片设 silent 为 true 且不提供音频。')
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        tmp=Path(td)/'master.mp4'
        receipt=None
        if getattr(a,'pickups',None):
            meta=fresh(a.root,output.with_suffix('.cuts.json'),'.json')
            folder,receipt=pickup_frames(a,folder,cfg,Path(td))
        cmd=['ffmpeg','-v','error','-nostdin','-n','-xerror','-framerate',fps,'-start_number',0,'-i',folder/'%04d.png']
        if a.audio:
            wav=inside(a.root,a.audio)
            need(abs(aud_duration(wav)-length)<.5/fps,'混音时长与画面相差半帧或更多，请先修正')
            safe_input(cmd,wav)
        filters=[]
        if (actual['width'],actual['height'])!=(w,h):
            filters.append(f'scale={w}:{h}:flags=lanczos')
        if a.captions:
            src=inside(a.root,a.captions)
            need(src.suffix.lower()=='.ass','文字请使用最终画幅的 ASS 文件')
            shutil.copyfile(src,Path(td)/'card.ass')
            filters.append('ass=card.ass')
        filters+=['scale=in_range=full:out_range=tv:out_color_matrix=bt709','format=yuv420p','setsar=1']
        cmd+=['-map','0:v:0','-vf',','.join(filters),'-c:v','libx264','-preset','medium','-crf',a.crf,
              '-pix_fmt','yuv420p','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709',
              '-color_range','tv','-r',fps,'-fps_mode','cfr']
        if a.audio:
            cmd+=['-map','1:a:0','-c:a','aac','-ar',48000,'-ac',2,'-b:a','256k']
        else:
            cmd+=['-an']
        cmd+=['-t',format(length,'.9f'),'-map_metadata','-1','-movflags','+faststart',tmp]
        call(cmd,at=td)
        p=probe(tmp)
        v=p['streams'][0]
        need(int(v['nb_frames'])==cfg['frames'] and Fraction(v['avg_frame_rate'])==fps,'结果与帧表不符')
        need((v['width'],v['height'])==(w,h),'编码画幅异常')
        need(not output.exists(),'输出被占用')
        if receipt:
            receipt.update(movie_sha256=digest(tmp),movie=output.name,crf=a.crf)
            if a.audio:receipt['audio_sha256']=digest(wav)
            if a.captions:receipt['captions_sha256']=digest(src)
            with meta.open('x',encoding='utf8') as fp:json.dump(receipt,fp,indent=2,ensure_ascii=False)
        tmp.rename(output)
    print(output, f'试剪 {w}×{h}，请运行 screen 试映。' if rough else '导出后运行 qc 并审片。')

def timed_titles(cap,length,fps):
    """Check visible ASS events against the new frame grid, not the old timecode."""
    import re
    text=cap.read_text(encoding='utf-8-sig')
    events=0
    for raw in text.splitlines():
        line=raw.strip()
        if not line.lower().startswith('dialogue:'):continue
        parts=line.partition(':')[2].split(',',3)
        need(len(parts)==4,'字卡的 Dialogue 行不完整')
        def parse(s):
            m=re.fullmatch(r'(\d+):([0-5]\d):([0-5]\d)\.(\d\d)',s.strip())
            need(m is not None,'字卡时间应为 时:分:秒.百分秒')
            h,mi,sec,cs=map(int,m.groups())
            return ((h*60+mi)*60+sec)*100+cs
        x,y=(parse(k) for k in parts[1:3])
        first=(x*fps+99)//100
        need(x<y and first<length and first*100<y*fps,'字卡无可显示的完整帧，请按剪辑后的时间对齐')
        need(y*fps<=100*length+max(100,fps),'字卡结束超出新片长一帧，请检查旧字幕')
        events+=1
    need(events,'字卡未找到 Dialogue')

def recut(a,cfg):
    """Cut in original order. Account for every omitted shot and cue. Require a replacement mix."""
    from studio import plan,write
    from check_ad import audit
    from bisect import bisect_left
    import copy,io,contextlib
    root=a.root
    mod=inside(root,a.map)
    edit=read(mod)
    need(isinstance(edit,dict) and set(edit)<={'frames','why','plan_sha256','audio_sha256','captions_sha256','retime','notes','omit_shots','remaining_takes','cue_names'},'请检查剪辑字段。可用 frames、why、retime、notes、omit_shots、remaining_takes、cue_names 和可选的摘要')
    reason=edit.get('why','')
    need(isinstance(reason,str) and reason.strip(),'在 why 中写明希望省掉哪一段等待，或为何收紧')
    take=edit.get('frames')
    total=cfg['frames']
    need(isinstance(take,list) and 1<=len(take)<=total and all(type(f) is int and 0<=f<total for f in take),'frames 需填零起原帧号，不能超出片尾')
    need(all(b>a0 for a0,b in zip(take,take[1:])),'原帧号需严格递增。停格、倒放与改镜序需另做')
    target=inside(root,a.folder)
    need(not target.exists() and target!=root and not target.is_symlink(),'请用新的剪辑目录')
    name=a.title
    need(name and name==Path(name).name and name.strip()==name and not name.startswith('.') and not any(c in name for c in ('/',chr(92),'\n','\r','\0')) and not name.lower().endswith('.mp4'),'片名只填名称，不带路径和扩展名')
    source=inside(root,a.frames)
    need(not target.is_relative_to(source),'不要把剪辑版放在底片序列内')
    locked=set(take)
    result=copy.deepcopy(cfg)
    result['frames']=len(take)
    # Indices always refer to the untouched plan. A whole shot may go only with
    # its exact list of cues, so an accidental missing range cannot silence an event.
    declarations=edit.get('omit_shots',[])
    need(isinstance(declarations,list),'omit_shots 应为整镜清单')
    omitted={}
    for item in declarations:
        need(isinstance(item,dict) and set(item)=={'shot','events','why'},'整镜需逐项提供 shot、events 和 why')
        sid=item['shot']
        need(type(sid) is int and 0<=sid<len(cfg['shots']) and sid not in omitted,'整镜原编号重复或越界')
        need(isinstance(item['why'],str) and item['why'].strip(),'整镜需注明省去该镜的理由')
        sh=cfg['shots'][sid]
        expected=[dict(frame=c['frame'],event=c['event']) for c in cfg.get('cues',[]) if sh['start']<=c['frame']<sh['end']]
        given=item['events']
        need(isinstance(given,list) and all(isinstance(x,dict) and type(x.get('frame')) is int for x in given)
             and given==expected,'整镜需逐条确认被省去的事件，按原帧表顺序写 frame 和 event')
        omitted[sid]=item
    excluded=set()
    for sid,shot in enumerate(result['shots']):
        x,y=bisect_left(take,shot['start']),bisect_left(take,shot['end'])
        need((x==y)==(sid in omitted),'整镜声明和选帧不同。整镜删除用 omit_shots 明确记录理由和事件')
        if sid in omitted:excluded.update(range(shot['start'],shot['end']))
        shot.update(start=x,end=y)
    if omitted and 'physical_takes' in cfg:
        left=edit.get('remaining_takes')
        need(type(left) is int and max(1,cfg['physical_takes']-len(omitted))<=left<=min(cfg['physical_takes'],len(cfg['shots'])-len(omitted)),
             '整镜删除后，用 remaining_takes 核实保留的真实机位段数')
        result['physical_takes']=left
    else:
        need('remaining_takes' not in edit,'只有原表含 physical_takes 且删除整镜时才填 remaining_takes')
    notes=edit.get('notes',[])
    need(isinstance(notes,list),'notes 按镜头列出文字修改')
    seen=set()
    for patch in notes:
        need(isinstance(patch,dict) and set(patch)<={'shot','action','camera','sound'} and len(patch)>1,'镜头说明只改 action、camera、sound')
        i=patch.get('shot')
        need(type(i) is int and 0<=i<len(result['shots']) and i not in seen,'镜头说明编号须从零起且不重复')
        need(i not in omitted,'已删除整镜不能保留镜头说明')
        seen.add(i)
        for k,v in patch.items():
            if k=='shot':continue
            need(isinstance(v,str) and v.strip(),'镜头说明不可留空')
            result['shots'][i][k]=v
    # If an edit changes the very first frame of a shot, never assume that a sync moved with it.
    shifts=edit.get('retime',[])
    need(isinstance(shifts,list),'retime 需逐事件说明替换依据')
    changes={}
    for patch in shifts:
        need(isinstance(patch,dict) and set(patch)=={'event','from','to','why'},'事件重定需填写 event、from、to、why')
        x,y=patch['from'],patch['to'];e=patch['event'];why=patch['why']
        need(type(x) is int and type(y) is int and isinstance(e,str) and isinstance(why,str) and why.strip(),'事件重定需原帧号和理由')
        need((x,e) not in changes and sum(q['frame']==x and q['event']==e for q in cfg.get('cues',[]))==1,'事件重定要与原帧和事件名一一对应')
        need(x not in excluded,'已删除整镜的事件不可重定')
        need(y in locked and x!=y and (x not in locked or a.pickups),'事件重定仅在原帧被剪掉或补拍时指定新的保留帧')
        need(any(s['start']<=min(x,y) and max(x,y)<s['end'] for s in cfg['shots']),'事件重定需留在同一段内')
        changes[(x,e)]=y
    labels=edit.get('cue_names',[])
    need(isinstance(labels,list),'cue_names 按原事件列出')
    rename={}
    for row in labels:
        need(isinstance(row,dict) and set(row)=={'frame','event','name'},'事件改名需 frame、event、name')
        f,event,new_label=row['frame'],row['event'],row['name']
        need(type(f) is int and f not in excluded and isinstance(event,str) and isinstance(new_label,str) and new_label.strip() and
             (f,event) not in rename and sum((v['frame'],v['event'])==(f,event) for v in cfg.get('cues',[]))==1,
             '事件改名必须唯一指向保留下来的原事件')
        rename[(f,event)]=new_label
    if omitted:
        result['shots']=[sh for i,sh in enumerate(result['shots']) if i not in omitted]
        if 'cues' in result:result['cues']=[c for c in result['cues'] if c['frame'] not in excluded]
    for cue in result.get('cues',[]):
        oldkey=(cue['frame'],cue['event'])
        f=changes.get(oldkey,cue['frame'])
        need(f in locked,'不能丢失计划事件帧 '+str(f)+' '+cue['event'])
        cue['event']=rename.get(oldkey,cue['event'])
        cue['frame']=bisect_left(take,f)
    if rename:
        pairs=[(c['frame'],c['event']) for c in result.get('cues',[])]
        need(len(set(pairs))==len(pairs),'事件改名后同一帧有重名事件')
    silent=cfg.get('silent',False)
    need(bool(a.audio)!=silent,'按新长度重新混音，原来是静音片则不要传 --audio')
    original_plan=digest(inside(root,'plan.json'))
    used=dict(plan_sha256=original_plan)
    if a.audio:
        wave=inside(root,a.audio)
        s=probe(wave)['streams']
        need(wave.suffix.lower()=='.wav' and len(s)==1 and s[0].get('codec_type')=='audio' and
             str(s[0].get('codec_name','')).startswith('pcm_') and s[0].get('channels')==2 and s[0].get('sample_rate')=='48000','剪辑版混音需 48 kHz PCM 立体声 WAV')
        ns=round(len(take)*RATE/cfg['fps'])
        need(abs(aud_duration(wave)*RATE-ns)<=1.01,'声音采样数与新片长不同，目标 '+str(ns))
        used['audio_sha256']=digest(wave)
    if a.captions:
        cap=inside(root,a.captions)
        need(cap.is_file() and cap.suffix.lower()=='.ass','请传入更新过时间的 .ass 字卡')
        timed_titles(cap,len(take),cfg['fps'])
        used['captions_sha256']=digest(cap)
    for k in ('plan_sha256','audio_sha256','captions_sha256'):
        if k in edit:need(k in used and edit[k]==used[k],'剪辑表与文件摘要不匹配 '+k)
    verify_frames(source,cfg)
    sig=render_signature(a,source)
    need(type(sig.get('first_frame')) is int,'剪辑清单需要有效的场景起帧')
    need([sig.get(i) for i in ('width','height','scale')]==[cfg['width'],cfg['height'],100],'只用原尺寸的签名底片')
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='offline-cut-') as scratch:
        tmp=Path(scratch)/'edition'
        tmp.mkdir()
        pool=tmp/'assembling'
        pool.mkdir()
        write(tmp/'plan.json',result)
        need(plan(tmp)==result,'剪辑版帧表有误')
        new_audio=new_caption=None
        if a.audio:
            new_audio=Path('audio/master.wav')
            (tmp/new_audio).parent.mkdir()
            shutil.copyfile(wave,tmp/new_audio)
            need(digest(tmp/new_audio)==used['audio_sha256'],'检查混音副本')
        if a.captions:
            new_caption=Path('source/title.ass')
            (tmp/new_caption).parent.mkdir()
            shutil.copyfile(cap,tmp/new_caption)
            need(digest(tmp/new_caption)==used['captions_sha256'],'检查字卡副本')
        picks=[];original=source
        selection=None
        if a.pickups:
            original,selection=pickup_frames(a,source,cfg,Path(scratch))
            recipe=inside(root,a.pickups)
            need(selection['recipe_sha256']==digest(recipe),'补拍表校验值变了')
            active=set(selection['selected'][f]['source'] for f in take)
            need(all(x in active for x in range(1,len(selection['sources']))),'补拍序列未用到，请确认剪辑范围')
            for (previous,event),dest in changes.items():
                if previous not in locked:continue
                a0=selection['selected'][previous]['source'];a1=selection['selected'][dest]['source']
                need(a0 and a0==a1,'保留事件帧的重定需要前后同一组补拍底片')
                need(any(x<=min(previous,dest) and max(previous,dest)<y for x,y in read(recipe)['replacements'][a0-1]['ranges']),'事件重定须在同一个连续补拍区间')
        for i,k in enumerate(take):
            old=inside(original,f'{k:04d}.png')
            img=pool/f'{i:04d}.png'
            try:os.link(old,img)
            except OSError:shutil.copyfile(old,img)
            picks.append(dict(frame=i,original=k,sha256=digest(img)))
            if selection:
                pick=selection['selected'][k]
                need(pick['sha256']==picks[-1]['sha256'],'剪辑与补拍证据不一致')
                picks[-1]['source']=pick['source']
        movie=Path('deliver')/(name+'.mp4')
        job=SimpleNamespace(root=tmp,cmd='encode',frames=pool,output=movie,blend=None,audio=new_audio,captions=new_caption,crf=a.crf)
        with contextlib.redirect_stdout(io.StringIO()):encode(job,result)
        final=tmp/movie
        need(digest(inside(root,'plan.json'))==original_plan and read(mod)==edit,'剪辑进行中帧表已变化')
        verify=dict(source_frames=str(source.relative_to(root)),source_scene=str(inside(root,a.blend).relative_to(root)),
            source_render=sig,selected=picks,why=reason,crf=a.crf,edit_sha256=digest(mod),
            master_inputs=used,plan_sha256=digest(tmp/'plan.json'),movie_sha256=digest(final))
        if omitted:verify['omitted_shots']=declarations
        if rename:verify['cue_names']=labels
        (tmp/'source').mkdir(exist_ok=True)
        if selection:
            shutil.copyfile(recipe,tmp/'source/pickups.json')
            need(digest(tmp/'source/pickups.json')==selection['recipe_sha256'],'检查补拍表副本')
            verify['pickups']={k:selection[k] for k in ('recipe_sha256','sources')}
        write(final.with_suffix('.recut.json'),verify)
        shutil.copyfile(mod,tmp/'source/edit.json')
        need(digest(tmp/'source/edit.json')==verify['edit_sha256'],'检查剪辑表副本')
        with contextlib.redirect_stdout(io.StringIO()):
            audit(SimpleNamespace(root=tmp,movie=movie,report=Path('审片'),master=new_audio),result)
        need(not target.exists() and not target.is_symlink(),'剪辑目标已占用')
        # Leave the temporary hard links inside the scratch directory.
        pool.rename(Path(scratch)/'unmounted')
        tmp.rename(target)
    print('剪辑版已保存到',target,'。按此目录的新帧表和混音复看。')
