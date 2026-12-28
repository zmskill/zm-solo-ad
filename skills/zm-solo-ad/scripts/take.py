"""Project-local ad reviews. Machine checks continuity of evidence, never decides taste."""
import argparse
import json
import re
import hashlib
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from studio import call,digest,inside,need,plan,playback_info,read,write

FORM='source/take.json'
VERSION='ad-2'
import director
import story
def blank():
    return dict(scope=dict(given='',claim='',origin='',proof=''),stop_if='',stress=None,
                want='',risk='',distinction='',beats=['','',''],rival='',similar=[None]*5,
                borrowed='',why_this='',basis='',route='',reason='',at=[],source='',pilot='',first=None)

def selection_form():
    d=blank()
    for old in ('want','stop_if','distinction','rival'):
        del d[old]
    return dict(selection=story.PLAN, **d)

def enabled(root):
    if inside(root,FORM).exists() or inside(root,director.FILE).exists():return True
    proof=inside(root,'input/proof.json')
    return proof.is_file() and read(proof).get('ad_review') in ('ad-1',VERSION)

def local(root,name):
    need(isinstance(name,str) and name.strip() and not Path(name).is_absolute(),'用项目内的相对文件路径')
    f=inside(root,name)
    need(f.is_file() and f.stat().st_size>0,'缺少有效文件 '+name)
    return f

def words(row,*keys):
    seen=set()
    for key in keys:
        v=row.get(key)
        need(type(v)==str and len(v.strip())>=4 and v.strip().lower() not in
             {'未检查','xxxx','none','null','pending','pass','todo','true','一切正常','无需检查','未检查，暂不放行'},
             '用可核对的具体事实补上 '+key)
        norm=''.join(v.casefold().split())
        need(norm not in seen,'不同判断请给不同证据 '+key)
        seen.add(norm)

# Read after independent drafting. Match sequences of role changes, never brand names.
# This is a conservative second look, not semantic search or an originality score.
def echoes(beats):
    patterns=[
       (r'警|响|吵|噪|闹|唤醒|叫醒|发声|报时|signal|alarm|nois',
        r'隔|闷|消音|无声|安静|静音|低沉|收声|止住|听不见|muffl|silenc|quiet',
        r'享受|陶醉|跟着|拍子|节拍|跳舞|舞步|摇摆|停不下|舍不得|入迷|danc|groov|enjoy'),
       (r'城市|街|广场|建筑|旅|巡游|城堡|夜景|驶|地标|旅途|city|road|street',
        r'缩|收进|折入|折进|转成|变成|切面|轮廓|嵌入|同形|重合|缩影|shape|miniature|fold',
        r'带走|随身|留在|装进|口袋|里面|藏在|还在|继续|看见|盛进|inside|carry|pocket'),
       (r'竞速|滑|飞驰|冲刺|跳跃|跑|运动|疾驰|行进|glid|racing|slide|surf',
        r'拭|抹|擦|消|开出|开辟|划出|清除|露出|铺出|清理|remov|erase|clear',
        r'道|轨迹|空白|痕|留白|干净|路径|净白|洁净|trail|path|clean'),
       (r'放下|收|完|结束|停下|停手|空了|吃光|见底|离开|告别|用尽|finish|empty|done',
        r'漏|余|剩|最后|残|角落|一点|回头|回味|没吃|一粒|last|remain|crumb',
        r'再|又|第二|添|续|重[来复]|接着|多选|another|again|second|refill'),
       (r'准备|正要|将要|刚要|打算|惯例|放入|放进|要把|蘸|浸|靠近|搭配|下落|about to|dip',
        r'抢|反过来|反客|扑|截|争|追|偷|夺|咬|忍不住|率先|抢先|主动|snatch|steal|chas|bite',
        r'缺|咬|印|断|一角|得意|咀嚼|吞|咽|少一|少了|碎|叼|吃到|打嗝|消失|gulp|swallow|missing|bite|smug')]
    flags=[]
    for number,roles in enumerate(patterns,1):
        hits=[i for i,(rx,beat) in enumerate(zip(roles,beats)) if re.search(rx,beat,re.IGNORECASE)]
        if len(hits)==3 or (number==5 and hits==[1,2]):
            flags.append(number)
    return flags

def idea(d):
    need(type(d)==dict,'要填写导演记录')
    single = d.get('selection')==story.PLAN
    if single:
        need(not set(d).intersection(('want','stop_if','rival','distinction')), '目标、对照与退回条件只在选案中写，不复填')
        words(d,'risk','reason')
    else:
        words(d,'want','risk','distinction','rival','reason')
    sc=d.get('scope')
    need(type(sc)==dict,'先对照委托核实广告中真正让人心动的产品特性 scope')
    need(type(sc.get('given'))==str and sc['given'].strip(),'given 只记本次委托中已知的商品')
    need(sc.get('origin') in ('ordinary','brief','visible','authorized'),
         '主卖点依赖未给定的配方、结构、效果或性能时改案。核实 origin 及其 proof')
    words(sc,'claim','proof')
    need(sc['proof'].strip()!=sc['given'].strip(),'要说明这项特性的具体依据')
    if not single:words(d,'stop_if','risk','distinction')
    b=d.get('beats')
    need(type(b)==list and len(b)==3 and all(type(t)==str and len(t.strip())>=2 for t in b)
         and len(set(x.strip() for x in b))==3,'beats 写下三个不同的事实，去掉品名仍能区分起因、商品作用、结果')
    a=d.get('similar')
    need(type(a)==list and len(a)==5 and all(type(i)==int and 0<=i<=3 for i in a),
         '先独立构思。再对照五例按相同的因果环节数填写 similar，不能只查品名')
    suspects=echoes(b)
    if suspects and max(a)<2 and not d.get('borrowed'):
        need(d.get('different'),'可能和对照表 '+str(suspects)+' 的因果次序相近。重看后填写 borrowed 和 why_this。误报可用 different 明确区别')
        words(d,'different','risk') if single else words(d,'different','rival','distinction')
    if max(a)>=2 or d.get('borrowed'):
        words(d,'borrowed','why_this','risk') if single else words(d,'borrowed','why_this','distinction','rival')
        need(d.get('why_this') not in b,'相似结构需要本品证据和取舍，不能重述剧情')
    r=d.get('route');k=d.get('basis')
    need(k in ('physical','optical','graphic','sound','requested-stills'),
         'basis 应为 physical / optical / graphic / sound / requested-stills')
    need(r in ('blender','footage','animation','sound','stills'),'写明实际承担主效果的 route')
    if k=='requested-stills' or r=='stills':
        need(k=='requested-stills' and r=='stills','只有用户明确指定相册或静图片才适用')
        words(d,'request')
    elif r=='sound':
        need(k=='sound','不能用配乐代替实物作用')
    elif k=='sound':
        need(r in ('blender','footage','animation'),'交代声音实验的来源')
    if r=='animation' and k in ('physical','optical'):
        words(d,'reason','equivalent')
    if r=='animation' and k=='graphic':
        words(d,'reason','design')
    return r

def timing(d,cfg):
    t=d.get('at')
    need(type(t)==list and len(t)==3 and all(type(k)==int and 0<=k<cfg['frames'] for k in t)
         and t==sorted(set(t)),'at 填零起的动作前、转折、结果三帧，互异且升序')
    need(d['basis']!='sound' or not cfg.get('silent'),'声效承担卖点时不能是静音片')
    return t

def stress_frame(d,cfg):
    s=d.get('stress')
    need(type(s)==int and 0<=s<cfg['frames'],'stress 填最容易让人劝退、误认商品或觉得平庸的那一帧')
    return s

def inspect_trial(root,cfg,signature=None,check_route=False):
    f=local(root,FORM);d=read(f)
    r=idea(d);t=timing(d,cfg)
    src=local(root,d.get('source'));pilot=local(root,d.get('pilot'))
    need(src!=pilot and pilot.is_relative_to(inside(root,'work')),'试片须独立放在 work 下')
    need(pilot.suffix.lower() in ('.mov','.mp4','.mkv','.webm','.m4v'),'试片必须是实际可解码的动态片段')
    if r=='blender':
        need(src.suffix.lower()=='.blend','交代实际参与主镜头的 .blend')
        if check_route:
            need(signature and signature.get('blend_sha256')==digest(src),'主镜头必须由所列 Blender 工程出帧，用 render_blender.py --check')
    elif r=='footage':
        need(src.suffix.lower() in ('.mp4','.mov','.mxf','.mkv','.webm','.m4v','.avi') and playback_info(src)['n']>=3,
             '实拍请列出产生动作的连续原视频，静帧不算实拍动作')
    elif r=='animation':
        need(src.suffix.lower() not in ('.jpg','.jpeg','.png','.heic','.webp','.tif','.avif','.gif','.bmp','.svg'),
             '动画应提交可复验的工程或脚本，单幅图不足以说明表演')
    if r!='blender' and check_route and signature:
        need(d['basis']=='sound','实际使用 Blender 主工程时按 blender 核验')
    meta=playback_info(pilot);start=d.get('first')
    need(type(start)==int and 0<=start<=t[0] and t[-1]<start+meta['n']<=cfg['frames'],
         'first 填试片起帧，片段需覆盖动作前、中、后，不能跳帧')
    need(start<=stress_frame(d,cfg)<start+meta['n'],'连续小样还须包含最危险的一刻 stress，别只截最好看的片段')
    need(Fraction(meta['fps'])==cfg['fps'],'局部试片按时间表原速出片')
    need(d['basis']!='sound' or meta['audio'],'听觉主创意必须有实际声音试片')
    return dict(director=director.bind(root,cfg,d),form=digest(f),route=r,at=t,source=digest(src),pilot=digest(pilot),first=start,
                check=digest(Path(__file__)),basis=d['basis'])

def trial_file(root,t,cfg):
    key=dict(t,plan=digest(inside(root,'plan.json')),diagnostic=digest(Path(__file__).with_name('motion_read.py')),
             exposure=digest(Path(__file__).with_name('check_ad.py')))
    token=hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()
    return inside(root,'work/trials/'+token+'.json'),key

def trial(root,d,cfg):
    from motion_read import scan
    check=inspect_trial(root,cfg)
    at=[k-check['first'] for k in check['at']]
    film=local(root,d['pilot']);meta=playback_info(film)
    if check['basis'] not in ('requested-stills','sound'):
        need(len({proxy(film,k) for k in at})>1,'试片中的三帧完全相同。核对表演、帧号或试片本身')
    where,key=trial_file(root,check,cfg)
    if not where.exists():
        view=scan(film,cfg['fps'],meta['n'],at)
        from check_ad import visual
        exposure=visual(film,{'width':meta['w'],'height':meta['h'],'fps':cfg['fps']})
        need(exposure['decoded_frames']==meta['n'],'小样明暗检查解码帧数不符')
        light={k:exposure[k] for k in ('dark','bright','local_clipping')}
        for edge in light['local_clipping']:edge['project_frame']=edge['frame']+check['first']
        from check_ad import pace_hint
        write(where,dict(inputs=key,analysis=view,light=light,pairs=director.sheet(root,check),
                         pace_note=pace_hint(exposure,cfg['fps'],check['first'])))
    result=read(where)
    need(result['inputs']==key,'试片来源变化，请重新核对')
    print(json.dumps({k:v for k,v in result['analysis'].items() if k!='details'},ensure_ascii=False))
    if result.get('pace_note'):print('定位复看，不评分。',result['pace_note'])
    light=result['light']
    if any(light.values()):print('小样局部突变或极端曝光，请逐帧复核',json.dumps(light,ensure_ascii=False)[:800])
    director.pair_check(root,result)
    if result.get('pairs'):print('对看原帧与小样',inside(root,result['pairs']['path']))
    director.new_view(root,where,check)
    print('核实实际商品。对照第',d['stress'],'帧的前后动作与预先约定的淘汰条件。未解先修。试片记录',where)

def include(root,cfg,spec,signature,record):
    if not enabled(root):return
    director.check(root,full=True)
    t=timing(read(local(root,FORM)),cfg)
    main=(spec['hero']==t[1])
    # Supporting pickups keep all original geometry and photographic checks.
    # They can't authorize the central action at delivery.
    if not main:
        need(spec.get('support') is True,'主镜头 hero 应为 at 中间帧。仅非主动作补拍可标 support 为 true')
        record['support']=True
        return
    d=read(local(root,FORM))
    if d.get('scope',{}).get('origin')=='visible':
        need(not spec.get('concept') and any(x.get('role') in ('identity','direct') for x in spec.get('sources',[])),
             '声称可见的产品特性，需要实物原图来源。概念片与气氛参考不能充当原图')
    core=inspect_trial(root,cfg,signature,True)
    where,key=trial_file(root,core,cfg)
    need(where.is_file(),'先用制作环境运行 take.py trial 对当前试片留样。改动工程或记录后重验')
    proof=read(where)
    need(proof.get('inputs')==key,'试片与当前版本不一致')
    director.dependencies(root,core['director'],spec)
    director.pair_check(root,proof)
    screening=director.pilot_review(root,core,cfg)
    record['take']=dict(core,trial=digest(where),signal=proof['analysis']['status'],screening=screening)
    record['take']['light_review']=any(proof['light'].values())
    record['keys']=sorted(set(record['keys'])|set(t)|{stress_frame(d,cfg)})

def notes(current=False):
    x=dict(against='',evidence='',from_state='',to_state='',change='',plane_review='',
                stress=None,triggered=None,worst_moment='',light_review='')
    if not current:x['reading']=''
    return x

def judge(r,d,signal,light=False,selection=None):
    if d.get('selection')==story.PLAN:
        need(type(r)==dict and 'reading' not in r, '实帧核查只记可见事实，无需重写购买判断')
    else:need(type(r)==dict and r.get('reading')=='desire','本品吸引力未确认。若只看懂、想要别的或想躲开，先改案')
    need(type(r.get('stress'))==int and r['stress']==d.get('stress'),'复查预设的最不利帧，不能改挑漂亮瞬间')
    need(r.get('triggered') is False,'淘汰信号出现或仍不确定。回到创意或试拍，技术合格不能覆盖')
    words(r,'worst_moment','evidence','against')
    forecast = (selection or {}).get('visible_test',d.get('stop_if'))
    loss = (selection or {}).get('loss_without_product',d.get('distinction',''))
    need(r['worst_moment'].strip() not in (forecast,loss,d.get('risk')),
         '最不利时刻需要观察，不能抄拍前预测')
    if light:words(r,'light_review','worst_moment')
    change={'physical':{'contact','behavior','material'},'optical':{'optics','material','behavior'},
         'graphic':{'drawn','material','behavior'},'sound':{'heard'},'requested-stills':{'by-request'}}
    need(r.get('change') in change[d['basis']],'需核实商品或承受方的变化。镜头移动、字幕、叠层不能签成表演')
    words(r,'against','evidence','from_state','to_state')
    if signal!='inspect':
        words(r,'plane_review','evidence')
    need(r['against'].strip()!=d['risk'].strip() and r['evidence'].strip()!=loss.strip(),
         '要写试片中实际看到的反证与结果，不能复制拍前预想')

def open_watch(root,cfg,movie,folder):
    """Append a separate *unsigned* form to a new technical report, even if the report is for an old edit."""
    from motion_read import scan
    src=inside(root,movie);base=inside(root,folder)
    recut=src.with_suffix('.recut.json')
    if not enabled(root) and not (recut.is_file() and not recut.is_symlink()):
        print('仅完成技术检查。旧工程保留原验收范围。重做或新片请用 produce.py start 新建。')
        return
    try:
        time=timing(read(local(root,FORM)),cfg) if enabled(root) else []
        result=scan(src,cfg['fps'],cfg['frames'],time)
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.CalledProcessError) as ex:
        result={'status':'manual','reason':'无法自动稳定取样，须回看原片。'+str(ex)[:240]}
    result['movie_sha256']=digest(src)
    result['plan_sha256']=digest(inside(root,'plan.json'))
    write(inside(base,'motion-read.json'),result)
    form=dict(who='',first_impression='',item_read='',as_sold=None,want_now='',frame=None,reading='',action='',issue='',
              evidence='',countercheck='',plane_review='',verdict='')
    if enabled(root) and inside(root,director.FILE).is_file():
        info=director.spec(root)
        if director.review_needed(info):form.update(kept=None,contribution='')
        if info.get('intent')!='original':form.update(limitation='')
    write(inside(base,'watch.json'),form)
    print('技术检查已完成。动作提示',result['status'],'。请先收未提示的观感，再看听实际文件。复看表',base/'watch.json')
    if inside(root,'input/commission.json').is_file():
        print('正式送审用 produce.py review。先填同轮 watch.json 和 listening.json，交片前依次用 deliver 与 verify。')

def audience(x,cfg,t,report):
    need(x.get('who') in ('self','user','independent'),'who 写实际来源 self / independent / user')
    need(x.get('reading')=='desire' and x.get('verdict')=='ready','最终首看仍有误解、不想选或欠证据，回到出错的一拍')
    need(x.get('action')=='seen','产品作用未在成片中确认')
    need(x.get('as_sold') is True,'成片展示的商品或主要承诺与委托不符或没核对。先修商品与作用')
    words(x,'first_impression','item_read','evidence')
    frame=x.get('frame')
    need(type(frame)==int and t[0]<=frame<=t[-1] and frame<cfg['frames'],'购买理由需落在看过的主镜头里，核对输出帧号')
    words(x,'first_impression','want_now','evidence','countercheck')
    need(x.get('issue')=='resolved','先处理实际疑点和用户不同意见，再看最终版本')
    if report['status']!='inspect':
        words(x,'plane_review','evidence')
    return True

def proxy(path,frame):
    vf='select=eq(n\\,%d),scale=48:64:flags=area,format=gray'%frame
    a=call(['ffmpeg','-v','error','-nostdin','-xerror','-threads','2','-protocol_whitelist','file,pipe',
            '-i',path,'-map','0:V:0','-an','-sn','-frames:v','1','-vf',vf,'-f','rawvideo','-'])
    need(len(a)==48*64,'无法核实抽帧 '+path.name)
    return a

def shot_diffs(root,work,src,t,out_t):
    rows=[]
    for k,j in zip(t,out_t):
        a=proxy(local(work,'%04d.png'%k),0);b=proxy(src,j)
        ds=[abs(x-y) for x,y in zip(a,b)]
        rows.append(dict(source=k,output=j,mae=round(sum(ds)/len(ds),3),large=sum(d>36 for d in ds)))
    return rows

def finish(a):
    import review_keys as kr
    root=a.project.resolve(strict=True);cfg=plan(root)
    out=inside(root,a.edit) if a.edit else root
    tgt=plan(out);src=local(out,a.movie);folder=inside(out,a.report)
    q=read(local(folder,'report.json'));movie_sha=digest(src)
    need(q['sha256']==movie_sha and q['file']==src.name and q['target']==tgt and
         q['plan_sha256']==digest(local(out,'plan.json')) and q.get('errors')==[],'先对当前帧表和最终 MP4 重新做技术 qc')
    work=kr.workdir(root,a.keys);rec=read(local(work,'evidence.json'))['inputs']
    need('take' in rec,'旧技术签字、补拍或试渲不能单独批准新广告。核实主镜头重新留样')
    take=rec['take'];s=rec['renderer'];t=take['at']
    ticket=kr.verify(root,a.keys,cfg,s)
    production_record={}
    if s:
        need(s['script_sha256']==digest(Path(__file__).with_name('render_blender.py')),'检查渲染脚本版本')
        need(a.frames,'主镜头需有正式渲染序列 --frames work/full')
        prod=inside(root,a.frames);info=read(local(prod,'render.json'))
        need(info.get('purpose')=='production' and info.get('review')==ticket and
             all(info.get(k)==v for k,v in s.items()),'正式渲染与放行工程、帧表或审片签名不符')
        production_record={'render':digest(prod/'render.json'),'frames':{str(k):digest(local(prod,'%04d.png'%k)) for k in t}}
    out_t=t
    if a.edit:
        receipt=read(local(out,str(src.with_suffix('.recut.json').relative_to(out))))
        need(receipt['movie_sha256']==movie_sha and receipt['master_inputs']['plan_sha256']==digest(root/'plan.json')
             and receipt['plan_sha256']==q['plan_sha256'],'重剪来源或版本错误')
        mapping={x['original']:x['frame'] for x in receipt['selected']}
        need(all(k in mapping for k in t),'重剪删去了主证据，改镜头需重新留样')
        out_t=[mapping[k] for k in t]
        need(out_t==sorted(set(out_t)),'动作前后次序不能颠倒')
    else:need(cfg==tgt,'检查原工程帧表')
    watch=local(folder,'watch.json');x=read(watch)
    movement=local(folder,'motion-read.json');flag=read(movement)
    need(flag.get('status') in ('inspect','check-plane','manual','uncertain'),'须重做动作检查')
    need(flag.get('movie_sha256')==movie_sha and flag.get('plan_sha256')==q['plan_sha256'],'动作取样与送审视频不同')
    if story.active(root):
        story.confirm_cut(root,movie_sha,src)
        story.conform(x,tgt,out_t,flag)
    else:audience(x,tgt,out_t,flag)
    compares=shot_diffs(root,work,src,t,out_t)
    if take['basis'] not in ('sound','requested-stills'):
        need(len({proxy(src,k) for k in out_t})>=2,'画面三帧完全相同。复查最终动作和帧号')
    need(sum(r['mae']>38 or r['large']>1500 for r in compares)<2,'成片与批准画面严重不一致，按合成最终效果重审')
    if any(r['mae']>13 or r['large']>380 for r in compares):
        words(x,'post_changes','evidence')
        need(x.get('post_confirmed') is True,'放行三帧与最终文件差异明显。按同一位置核对合法后期变化或重新放行')
    report=dict(file=src.name,sha256=movie_sha,render=production_record,original=t,output=out_t,route=take['route'],
                pilot_sha256=take['pilot'],source_sha256=take['source'],audit=ticket,
                qc_sha256=digest(folder/'report.json'),watch_sha256=digest(watch),motion_sha256=digest(movement),
                match=compares,observer=x['who'],status='records-checked')
    report['director']=director.final_note(root,take,x)
    f=inside(folder,'release.json')
    if f.exists():need(read(f)==report,'放行后版本已变，另建复验目录')
    else:write(f,report)
    print('交付分类',report['director']['intent'],report['director']['method'],report['director']['limits'],'请向用户简述实际拍法、原创贡献和适用范围。')
    print('已核对工程、主镜头和同版成片。这是底层记录。新版用 produce.py deliver 与 verify 核交付副本。程序不预测销量。',f)

def main():
    parser=argparse.ArgumentParser(description='由制作方核对广告动机、试拍和同版成片。')
    sub=parser.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','idea','trial','finish'):
        p=sub.add_parser(cmd)
        p.add_argument('project',type=Path)
        if cmd=='finish':
            p.add_argument('movie');p.add_argument('report');p.add_argument('--keys',required=True)
            p.add_argument('--frames');p.add_argument('--edit')
    a=parser.parse_args();root=a.project.expanduser().resolve(strict=True);a.project=root
    if a.cmd=='finish':return finish(a)
    if a.cmd=='init':
        need(not inside(root,FORM).exists() and not inside(root,director.FILE).exists(),'已有制作记录，勿覆盖，重制请用新副本')
        write(inside(root,FORM),blank());write(inside(root,director.FILE),director.blank())
        print('已建取舍和导演提案空表，见 references/director-check.md');return
    d=read(local(root,FORM));r=idea(d)
    director.check(root,d=d,frames_ok=(a.cmd=='idea'))
    print('已记录取舍和预期反感。需以实际视听验证。',r)
    if a.cmd=='trial':trial(root,d,plan(root))
if __name__=='__main__':
    try:main()
    except (IndexError,TypeError,KeyError,ValueError,OSError,RuntimeError,subprocess.CalledProcessError) as exc:
        sys.exit('未放行。'+str(exc))
