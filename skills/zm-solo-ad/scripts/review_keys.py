"""Evidence for keyframes. Standard library + ffprobe; no network and no automatic taste score."""
import argparse
import json
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from studio import digest,inside,need,pixels,plan,read,write
import take

def filled(s):
    return isinstance(s,str) and len(s.strip())>=6 and s.strip().lower() not in ('pending','未检查，暂不放行')

def file(root,name):
    need(isinstance(name,str) and name and not Path(name).is_absolute(),'证据用项目内的相对路径')
    f=inside(root,name)
    need(f.is_file() and f.stat().st_size,'证据缺失或为空 '+name)
    return f

def tracked(root,names):
    need(type(names)==list and all(type(n)==str for n in names),'依赖是项目内相对路径列表')
    return {n:digest(file(root,n)) for n in names}

def sources(root,spec):
    pictures=spec.get('sources',[])
    need(isinstance(pictures,list),'sources 应为列表')
    concept=spec.get('concept','')
    need(bool(pictures)!=bool(concept) and (not concept or filled(concept)),
         '实物拍摄要列来源。只有无图概念片才改填 concept 和依据')
    checks=[]
    for p in pictures:
        name=p['file'];photo=file(root,name)
        need(p.get('role') in ('identity','light','direct'),'写明 identity、light 或 direct')
        need(filled(p.get('note')) and isinstance(p.get('origin'),str) and p['origin'].strip(),
             '写明原图来源、核过的细节和使用边界')
        w,h=pixels(photo)
        roi=p.get('roi')
        need(isinstance(roi,list) and len(roi)==4 and all(type(k)==int for k in roi),'roi 填已转正原图的四个像素坐标')
        l,t,r,b=roi
        need(0<=l<r<=w and 0<=t<b<=h,'取景框超界 '+name)
        out=dict(file=name,sha256=digest(photo),role=p['role'],image=[w,h],usable=[r-l,b-t])
        if p['role']=='direct' or 'target' in p:
            goal=p.get('target')
            need(isinstance(goal,list) and len(goal)==2 and all(type(x)==int and x>0 for x in goal),
                 '直接入镜须写对应的最大目标像素宽高')
            out['enlargement']=max(goal[0]/(r-l),goal[1]/(b-t))
            need(p['role']!='direct' or out['enlargement']<=1,
                 f'{name} 可用 {r-l} × {b-t}，目标 {goal[0]} × {goal[1]}。先补清晰同款或缩小直接取样的景别')
        checks.append(out)
    need(not pictures or any(p['role'] in ('direct','identity') for p in pictures),
         '光感参考不能单独证明商品身份')
    return checks

def keys(cfg,spec):
    n=cfg['frames'];hero=spec.get('hero')
    def valid(x):return type(x)==int and 0<=x<n
    events=spec.get('risks')
    need(valid(hero) and type(events)==list and all(map(valid,events)),
         '核对主动作帧 hero 与易穿帮帧 risks，均从 0 起')
    need(events or filled(spec.get('isolated')),'列出接触、离开或最危险的时刻')
    extra=spec.get('extra',[])
    need(type(extra)==list and all(map(valid,extra)),'extra 需为有效帧号列表')
    picks={0,n-1,hero,*extra}
    for i in events+[hero]:
        picks.update(k for k in (i-1,i,i+1) if valid(k))
    for shot in cfg['shots']:
        if not any(shot['start']<=x<shot['end'] for x in picks):
            picks.add((shot['start']+shot['end']-1)//2)
    return sorted(picks)

def prepare(root,name,cfg,signature=None):
    if (root/'input/commission.json').exists() and signature is None:
        import produce
        produce.readiness(root)
    path=file(root,name)
    spec=read(path)
    deps=tracked(root,spec.get('dependencies',[]))
    custom=signature is None
    need(not custom or deps,'自建路线列出源代码、镜头与依赖文件')
    evidence={'version':1,'path':name,'spec':digest(path),'plan':digest(file(root,'plan.json')),
              'keys':keys(cfg,spec),'sources':sources(root,spec),'dependencies':deps,
              'renderer':signature,'checker':digest(Path(__file__))}
    if not custom:evidence['geometry_checker']=digest(Path(__file__).with_name('contacts.py'))
    take.include(root,cfg,spec,signature,evidence)
    return spec,evidence

def draft(root,cfg,target):
    best=cfg.get('cues') or [dict(frame=cfg['frames']//2)]
    output=inside(root,target)
    need(output!=root and output.suffix=='.json','指定新 JSON 文件')
    write(output,dict(hero=best[0]['frame'],risks=[c['frame'] for c in best],extra=[],checks=[],
                      isolated='',dependencies=[],sources=[],concept=''))

def template(cfg):
    fields=['choice','contact','material','continuity','phone']
    if not cfg.get('silent',False):fields.append('sound')
    return {key:{'pass':False,'frame':None,'observation':''} for key in fields}

def pngs(root,folder,record,cfg):
    photos={}
    for k in record['keys']:
        name=f'{k:04d}.png'
        p=file(folder,name)
        with p.open('rb') as f:header=f.read(24)
        need(len(header)==24 and header.startswith(b'\x89PNG\r\n\x1a\n') and
             (int.from_bytes(header[16:20],'big'),int.from_bytes(header[20:24],'big'))==(cfg['width'],cfg['height']),
             name+' 需要交付原尺寸关键帧')
        photos[name]=digest(p)
    return photos

def ready(root,folder,cfg,record,physical):
    need(physical.get('pass_geometry') is True,'几何检查未通过')
    # The evidence is kept separate from the editable, initially negative observations.
    data=dict(inputs=record,geometry=physical,stills=pngs(root,folder,record,cfg))
    check=folder/'evidence.json'
    if check.exists():need(read(file(folder,check.name))==data,'留样已变化，另建复验目录')
    else:write(check,data)
    if not (folder/'review.json').exists():
        fields=template(cfg)
        if 'take' in record:
            fields['performance']=take.notes('record' in record['take']['screening'])
            print('先看连续试片。按 references/take.md 核实最容易讨人厌的读法和实际改变。')
        write(folder/'review.json',fields)
    print('KEYS',record['keys'],'逐张检查实帧和前后动作，再填写',folder/'review.json')

def custom_physics(root,spec):
    # No automatic judgement on third-party engines. Require a local measured report, not a skip flag.
    ref=spec.get('motion_report')
    need(isinstance(ref,str) and ref.strip(),'先在设置里填写 motion_report 的项目内报告路径')
    p=file(root,ref)
    report=read(p)
    need(report.get('pass_geometry') is True and filled(report.get('method')) and filled(report.get('result')),
         '自建路线要有实际遮挡、接触、运动的核验方法和结果')
    return dict(pass_geometry=True,path=ref,sha256=digest(p))

def workdir(root,loc):
    work=inside(root,'work');folder=inside(root,loc)
    need(folder!=work and folder.is_relative_to(work),'试验只能保存在项目 work 的独立子目录')
    return folder

def verify(root,loc,cfg,signature=None):
    folder=workdir(root,loc)
    record=file(folder,'evidence.json');data=read(record)
    if signature is None:
        need(data['inputs']['renderer'] is None,'Blender 的放行复核请用 render_blender.py --approved 加 --audit-only')
    spec,evidence=prepare(root,data['inputs']['path'],cfg,signature)
    # Preserve verification of unmodified pre-4.7 engineering records on old projects.
    # They cannot issue a 4.7 commercial release.
    prior='8715dd9cd4304c33ff2c153d53ab396682c3e17cef1b2c00112cbd94db16ee50'
    if data['inputs'].get('checker')==prior and not take.enabled(root):
        evidence['checker']=prior
        print('旧版关键帧复核，仅涵盖原记录。')
    need(data['inputs']==evidence,'工程、设置、帧表、脚本或参考已变，请重新检查')
    need(data['geometry'].get('pass_geometry') is True,'几何未放行')
    if signature is None:need(custom_physics(root,spec)==data['geometry'],'运动报告已变')
    else:need(read(file(folder,'geometry.json'))==data['geometry'],'几何记录已变')
    need(pngs(root,folder,evidence,cfg)==data['stills'],'关键帧变化，重新看图')
    signed=file(folder,'review.json');notes=read(signed)
    seen=set()
    for key in template(cfg):
        row=notes.get(key,{})
        need(isinstance(row,dict) and row.get('pass') is True and filled(row.get('observation')),
             '未通过实帧检查 '+key+'。先复查修正，不能空签')
        k=row.get('frame')
        need(type(k)==int and k in evidence['keys'],'观察记录须指向已检查的帧 '+key)
        need(key!='choice' or k==spec['hero'],'卖点证据应指向 hero')
        need(key!='contact' or not spec['risks'] or k in spec['risks'],'支撑或最危险的时刻须在 risks 中')
        note=row['observation'].strip()
        need(note not in seen,'逐项记录具体观察，不能复制同一句')
        seen.add(note)
    if 'take' in evidence:
        shot=read(file(root,take.FORM))
        selection=read(file(root,take.story.PLAN)) if shot.get('selection')==take.story.PLAN else None
        take.judge(notes.get('performance'),shot,evidence['take']['signal'],evidence['take'].get('light_review',False),selection)
    return {'evidence_sha256':digest(record),'review_sha256':digest(signed)}

def main():
    p=argparse.ArgumentParser(description='本地关键帧证据检查。实帧审美和购买理由需执行者亲自判断。')
    p.add_argument('command',choices=['draft','sources','list','collect','verify'])
    p.add_argument('project',type=Path)
    p.add_argument('path',help='项目内的设置 JSON，相对路径。verify 时为 work 内留样目录')
    p.add_argument('--folder',help='collect 时已有原尺寸关键帧的 work 子目录')
    a=p.parse_args();root=a.project.expanduser().resolve(strict=True)
    if a.command=='sources':
        print(json.dumps(sources(root,read(file(root,a.path))),ensure_ascii=False,indent=2));return
    cfg=plan(root)
    if a.command=='draft':draft(root,cfg,a.path)
    if a.command=='list':
        spec=read(file(root,a.path))
        picks=keys(cfg,spec)
        if take.enabled(root) and not spec.get('support'):
            record=read(file(root,take.FORM))
            at=take.timing(record,cfg)
            picks=sorted(set(picks)|set(at)|{take.stress_frame(record,cfg)})
        print(json.dumps(dict(keys=picks,sources=sources(root,spec)),ensure_ascii=False,indent=2))
    if a.command=='collect':
        need(a.folder,'指定 --folder')
        folder=workdir(root,a.folder)
        need(not (folder/'render.json').exists(),'Blender 工程使用 --check 和 --approved')
        spec,record=prepare(root,a.path,cfg)
        ready(root,folder,cfg,record,custom_physics(root,spec))
    if a.command=='verify':
        print('CUSTOM',verify(root,a.path,cfg))

if __name__=='__main__':
    try:main()
    except (KeyError,TypeError,ValueError,OSError,IndexError) as exc:sys.exit('未放行，请核对 '+str(exc))
