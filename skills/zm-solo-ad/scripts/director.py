"""Local evidence for the choice of method. This tool cannot authenticate chat or grade art."""
import argparse
import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import call, digest, inside, need, plan, playback_info, read, write

FILE = 'source/director.json'
CHOICES = 'source/decisions'
VIDEO = {'.mp4', '.mov', '.avi', '.webm', '.m4v', '.mkv', '.mxf', '.mts', '.ts'}
METHODS = {'blender', 'footage', 'mixed', 'animation', 'sound', 'stills'}
FORMS = {'brief', 'accepted', 'specified', 'delegated', 'hold'}
LEVEL = {'hold':0,'frames':1,'pilot':2,'full':3}


def blank():
    return dict(method='', intent='', promise='', gain='', alternative='', compare=None,
                high_risk=None, media=[], made=[])


def key(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def words(row, *names):
    from take import words as check
    need(isinstance(row, dict), '记录须为对象')
    check(row, *names)


def spec(root):
    f = inside(root, FILE)
    need(f.is_file(), '缺导演提案。旧片只读回查，重制用新版副本，见 references/director-check.md')
    return read(f)


def describe(root, d, data):
    """Bind the user-facing decision to promises, not to punctuation in a timing sheet."""
    method = data.get('method')
    route = d.get('route')
    words(data, 'promise', 'gain', 'alternative')
    need(method in METHODS and route in METHODS - {'mixed'}, '核对提案 method 与主制作路径 route')
    need(method == route or (method == 'mixed' and route in ('blender', 'animation', 'sound')),
         '混合由实际合成主工程承载。纯路线和主要制作方式必须相符')
    intent = data.get('intent')
    need(intent in ('original', 'adaptation', 'preview'), '明确原创、素材改编或概念预览 intent')
    need(type(data.get('compare')) is bool and type(data.get('high_risk')) is bool,
         '明确是否需试两种方法 compare、是否有误读等风险 high_risk')
    media = data.get('media')
    need(type(media) is list and all(type(m) is dict for m in media), 'media 应为入片来源列表')
    need(bool(media) == (method in ('mixed', 'footage','stills')), '有入片素材须说明实拍、混合或受托相册，参考资料另记')
    if method=='stills':
        need(all(Path(m.get('file','')).suffix.lower() not in VIDEO for m in media),
             '受托相册仅用于静态图片，不代替动态广告')
    kinds = set()
    for m in media:
        need(m.get('kind') in ('personal','stock','brand','created'), '注明素材属自摄、图库、品牌或另制')
        need(m.get('use') in ('own','cleared','preview'), '注明素材可用范围')
        need(m['kind'] not in ('brand','stock') or m['use'] != 'own', '外部成片不能写成本次自摄')
        need(m['use'] != 'preview' or intent == 'preview', '素材仅限预览，不能交作可商用成片')
        kinds.add((m['kind'], m['use']))
    if method in ('footage','mixed','stills'):
        need(data.get('relation') in ('event','montage'), '同一事件 event 或剪辑演绎 montage 需区分')
        if method=='stills':
            need(intent!='original', '受托照片集注明改编或预览，不标成原创动态广告')
    else:
        need(not data.get('made') and not data.get('relation'), '无素材时不填写片段表和事件关系')
    if data['compare']:
        words(data, 'question', 'alternative')
    section = read(inside(root,'plan.json'))
    return dict(product=section['product'], claim=d['scope']['claim'], route=route,
                promise=data['promise'], gain=data['gain'], method=method, intent=intent,
                material=sorted([list(i) for i in kinds]), relation=data.get('relation'),
                compare=data['compare'])


def responses(root):
    path = inside(root, CHOICES)
    if not path.exists():
        return []
    need(path.is_dir(), '选择记录路径异常')
    rows = []
    for file in sorted(path.glob('*.json')):
        need(not file.is_symlink() and file.name == f'{len(rows)+1:05}.json', '保留连续的提案选择记录')
        x = read(file)
        need(x.get('previous') == (key(rows[-1]) if rows else ''), '早先的用户选择有改动')
        rows.append(x)
    return rows


def authorize(row):
    """Catch common scope mistakes. A record is a transcript excerpt, never a credential."""
    kind, scope = row.get('kind'), row.get('scope')
    need(kind in FORMS and kind != 'hold' and scope in ('frames','pilot','full'), '已暂停或未选择拍法')
    reply = row.get('reply')
    need(isinstance(reply,str) and 0 < len(reply.strip()) <= 500, '摘录本次用户原话，别存整段聊天')
    text = re.sub(r'[\s。！，,.!]+', '', reply).casefold()
    need(text and text not in ('不','算了','再说','改一下','算了吧','不用了','未回复','待确认','沉默','未选择','无','pending','none','null','自动','默认','喜欢','不错','很棒','好看','好创意'),
         '沉默和对创意的评价都不能授权制作')
    # A restriction on a later stage is not a refusal of an explicitly requested earlier one.
    pictures=r'静帧|静图|分镜图|预览图|效果图|关键帧|构图|关键画面|看(?:看)?图|[一二两三四五六七八九十0-9几]张(?:图|照片|画面)'
    sample=r'样片|小样|试片|试拍|试几|试做|试一|试这|试给|试试|关键片段|几秒|[一二两三四五六七八九十0-9]秒'
    # "I only have two photos" describes the input. Leave "show me two photos" intact.
    supplied=(r'(?:只有|已有|现在有|手里有|发给你|先给你|给你|用|拿|根据|基于|带着)'
              r'(?:我|手里|这|那|的|仅有|拍的|发的|提供的|随手拍的)*[一二两三四五六七八九十0-9几]*张'
              r'(?:随手拍的|产品|商品|原始|参考|实拍|手机拍的|手机|高清|效果|普通|正面|侧面|细节|现场|的)*'
              r'(?:照片|图片|图|相片|截图|关键帧)')
    request=re.sub(supplied,'',text)
    request=re.sub(r'(?:这|那)?[一二两三四五六七八九十0-9几]张(?:随手拍的|商品|产品|参考)?(?:图片|图|照片)(?=给我(?:拍|做|剪)|帮我(?:拍|做|剪)|就够|做[个条]|用来|拍一条)','',request)
    wants_frames=bool(re.search(pictures,request))
    wants_sample=bool(re.search(sample,text))
    if scope=='frames':
        ids=row.get('frames')
        need(isinstance(ids,list) and ids and all(type(k)==int and k>=0 for k in ids)
             and ids==sorted(set(ids)),'静帧委托单列本轮实际要看的帧号 --frames，例如 2,8')
        if wants_frames:
            text=re.sub(r'(?:先|暂时)?(?:别做|不做|不要做|不用做)(?:动态|视频|小样|整片|整条|成片)','',text)
    else:
        need(not row.get('frames'),'静帧号仅用于 frames')
    if scope=='pilot' and wants_sample:
        # Mentioning the purpose of a sample or the stop AFTER it is not permission for a whole film.
        text=re.sub(r'(?<=[做拍])可(?:用来)?判断创意(?:的)?(?=[^。！]{0,6}(?:小样|样片|试片))','',text)
        text=re.sub(r'((?:小样|样片|试片)(?:经trial|做完|完成|做好|放完)?后)(?:就)?停下',r'\1',text)
        text=re.sub(r'(?:先|暂时)?(?:别做|不做|不要做|不用做)(?:整片|整条|全片|成片|完整视频)','',text)
        text=re.sub(r'(?:整片|整条|全片|成片|完整视频)(?:先|暂时)?(?:别做|不做|不要做|不用做)','',text)
    need(not re.search(r'换(?:一?[个种]|个?点子|个?创意|方案|思路|拍法)|先别|暂缓|暂不|不做了|不同意|不接受|等我说|再想想|停[一下]|^不行|^不要$|^不用$|^no$|^stop$|只[给看要].{0,5}(点子|文字)',text),
         '用户要求暂停、改案或未同意，不能继续')
    need(not re.search(r'^(?:先)?(?:别做|不要做)(?:了|视频|片子)?$|还没(?:想好|决定)|等我确认|等我同意|不急着做|别开拍|只是问问|先等等|还没答应',text),'用户尚未同意开拍')
    need(not re.search(r'^(?:这个|你的|这条)?(?:创意|想法|点子|故事|方向)(?:我)?(?:很好|行|挺好|不错|很好看|有意思|喜欢|可以|很喜欢)(?:的|啊|呀)?$',text),
         '肯定点子还没有选择制作方式')
    need(not re.search(r'为什么|怎么选|怎么决定|哪[种个]更好|是[吗么]$|^你建议|你推荐什么|[？?]$',text),
         '先答用户的问题，不能把咨询当作授权')
    if scope == 'full':
        need(not re.search(r'只试|先不做全|暂不做全|别做整|不要做整|先不做整|再等我|等我点头|先试|暂时只|先给我看|先让我看|(只|先).{0,12}(样片|小样|试片|试拍|试几|试做|关键片段|听听|听点子|分镜|看看效果|几秒|[一二两三四五六七八九十0-9]秒)|sampleonly|pilotonly',request),
             '这次最多同意小样或更早节点，不能出整片')
    need(not re.search(r'(?:只|先).{0,8}(?:点子|创意|文字分镜|想法|听听方向|听方向|口头提案|文字方案)|先别动',text),
         '先交口头提案，尚未确认制作')
    need(scope=='frames' or not (wants_frames and re.search('先|只|给我|想看|看看',request)),
         '这次只看静帧，不要进行动态试拍')
    sel = row['choice']
    ordinary = sel['method']=='blender' and sel['intent']!='adaptation' and not sel['compare']
    if kind=='brief':
        need(ordinary, '实拍、混合或其他非 Blender 拍法需本人选择、明确指定或单独授权')
    if kind in ('specified','delegated'):
        need(text not in ('全交给你','交给你','全权交给你','随便','随你','你定','你决定','直接做','做吧','你来定','全权处理','直接出片','一切交给你','你看着办','好','可以'),
             '普通代办没有指定拍法，也没有放弃选择拍法')
        if kind=='delegated':
            subject=r'拍法|拍摄方式|拍摄方法|制作方法|制作方式|做法|怎么拍|怎么做|用什么|用不用|制作路线|制作工具|工具选择|选择素材|素材选择|实拍还是|三维还是|productionmethod|technique'
            grant=r'你.{0,5}(?:决定|安排|挑|选|定|处理|做主|判断|拿主意|看着办)|交给你|听你的|随你|你说了算|都可以|都行|不限制|全权委托|you(?:decide|choose)|uptoyou'
            waive=r'(?:全程|中间|任何事|什么|问题都).{0,4}(?:别|不用|无需|不要|不必)(?:再)?问(?:我|了|我了)?$|^(?:别|不用|无需|不要|不必)问(?:我|我了)?(?:任何问题|直接做|直接出片|直接拍)$|noquestions|do(?:not|n.t)askmeanything'
            need((re.search(subject,text) and re.search(grant,text) and not re.search(r'别让|不能|不由|不要你决定|我来(?:选|定|决定)|问过我',text)) or re.search(waive,text),
                 '只在明确委托拍法或明确全程不问时使用 delegated')
        else:
            filmed=r'实拍|真人|实景|改剪|重剪|剪成|混剪|用.{0,7}(?:素材|原片|片段|现成视频)|footage'
            cg=r'三维|3d|blender'
            choices={'blender':cg,'animation':r'动画|二维|2d|animation','stills':r'静帧|照片集|相册|图集|slideshow',
                     'sound':r'音频|听觉|音效|声音|声效|配音|sound','footage':filmed,
                     'mixed':r'混合|合成|混用|结合|混搭|mix'}
            instruction=re.sub(r'(?:不要|禁止|别|避免|不用|不许|不想|不能)(?:用|采用|做)?(?:实拍|真人|混合|动画|三维|3d|blender|(?:网上|品牌|官网)素材)', '', text)
            instruction=re.sub(r'(实拍|真人|三维|3d|blender)(?:质感|感|风格|素材可参考|就好看|的感觉|的质感)|网上.{0,4}有.{0,5}实拍|有.{0,5}实拍(?:视频|素材|画面)','',instruction)
            matches=re.search(choices[sel['method']],instruction)
            if sel['method']=='mixed':
                matches=matches or re.search(filmed,instruction) and re.search(cg+'|动画|声音',instruction)
            need(matches,
                 'specified 需有明确指定同一做法的原话。回答提案用 accepted')
    if kind=='accepted':
        words(row, 'shown')
        need(not re.search(r'不想|不要|不做|不用这|不用实拍|别用|取消|多看|多点|再加|改成|改做|改用|换成|更想|不满意|不合适|重新|能否|要不|换一|只做(?:三维|实拍|动画|3d)',text),
             '修改要求或拒绝不能当作同意原拍法。明确改用其他方式时，按新建议或本人指定处理')
        need(not re.fullmatch(r'(?:我)?(?:同意|喜欢|认可)(?:这个|你的|这条|这件)?(?:点子|想法|创意|故事|方向)',text),
             '仅认同创意，尚未答应拍法和范围')
        if re.fullmatch(r'[a-z0-9]',text):
            shown=row['shown'].casefold()
            entry=re.search(r'(?<![a-z0-9])'+re.escape(text)+r'[、.．\s）:：]+([^。；\n/]+?)(?=$|[。；\n/]|\s+[a-z0-9][、.．）:：])',shown)
            need(entry, '只有本轮明示选项和含义才接受单个代号')
            meaning=entry[1].strip()
            need(not re.fullmatch(r'[a-z0-9]',re.sub(r'[\s。！，,.!]+','',meaning)),
                 '选项需要清楚的文字含义')
            # A label and its wording are subject to exactly the same limits.
            return authorize(dict(row,reply=meaning))
        else:
            # A tentative compliment or an upload is not confirmation of a concrete proposal.
            ok=re.fullmatch(r'(?:好|行|成|对|好的|好嘞|是的|嗯|同意|没问题|可以|没错|开始|继续|通过|确认|确定|做|拍|开拍|ok|okay|yes|go)(?:的|啊|呀|吧|了|哇|啦|哈|就行)*',text)
            act=re.search(r'^(?:做|拍|剪|生成)(?:整条|整片|全片|完整版|成片)(?:吧)?$|^(?:好的?|行|可以|没问题)(?:那)?(?:做吧|拍吧|开始吧|就这么定了|继续吧)$|按.{0,12}(?:拍|做|剪|开|来|走|试|执行|继续)|(?:就|你|请|直接|开始|去|可以)(?:这样|这么|照着|动手|给我)?(?:开拍|做|拍|剪|出片|开工)|开拍|就这么办|就这样办|就这么定了|就用你说的|选你推荐的|我同意|按推荐|按建议|照.{0,6}(?:拍|做|来)|继续制作|goahead|proceed',text)
            limited=(scope=='frames' and wants_frames) or (scope=='pilot' and wants_sample)
            need(ok or act or limited,'未找到对本次制作的明确同意。只摘录实际的肯定答复，不补写授权')
        need(text not in ('全交给你','我再想想','官网有素材','有素材','网上有','你看着办','再看看'), '尚未同意这次具体推荐')
    if kind in ('specified','accepted','delegated'):
        words(row,'shown')


def save_choice(root, kind, scope, reply, shown, frames=None):
    book = responses(root)
    row = dict(kind=kind, scope=scope, reply=reply, shown=shown,
               previous=key(book[-1]) if book else '')
    if kind != 'hold':
        from take import idea
        d = read(inside(root,'source/take.json'))
        idea(d)
        data = spec(root)
        row['choice'] = describe(root,d,data)
        if scope=='frames':
            count=read(inside(root,'plan.json'))['frames']
            need(frames and len(frames)<count and max(frames)<count,'请列出这次委托的静帧号，范围须小于全片')
            row.update(frames=frames,frame_plan=digest(inside(root,'plan.json')))
        else:need(frames is None,'只在静帧委托中使用 --frames')
        authorize(row)
        if book:
            old = book[-1]
            if LEVEL[old['scope']]<LEVEL[scope]:
                need(kind!='brief' and (reply,shown)!=(old['reply'],old['shown']),
                     '上次暂停或仅限前一阶段，先确认本轮新授权')
            if old.get('choice') != row['choice']:
                need(kind!='brief', '实质变化要按新约定留依据，不得退回普通代办')
    else:
        row['scope']='hold'
        need(isinstance(reply,str) and reply.strip(), '注明暂停原因')
    name = inside(root, CHOICES + f'/{len(book)+1:05}.json')
    write(name,row)
    return name


def check(root, full=False, d=None, frames_ok=False):
    d = d if d is not None else read(inside(root,'source/take.json'))
    data = spec(root)
    active = describe(root,d,data)
    book = responses(root)
    need(book, '先处理导演提案。收到真实答复或已满足免问条件后用 director.py record 留依据')
    last = book[-1]
    authorize(last)
    need(last['choice']==active, '商品、承诺、拍法或使用边界已改变，回到提案决策')
    if last['scope']=='frames':
        need(frames_ok and not full,'只同意了静帧，动态试拍或整片需要新的答复')
        need(last['frame_plan']==digest(inside(root,'plan.json')),'静帧计划变化，请更新这次确认的内容')
    need(not full or last['scope']=='full', '只同意了小样，先展示并等用户同意整片')
    return data, last


def validate_media(root,cfg,d,doc):
    """Coverage is exact for declared spans. Human review determines meaning and continuity."""
    from take import local
    media, made = doc['media'], doc.get('made',[])
    need(isinstance(made,list), 'made 填自制区间列表')
    need((doc['method']=='mixed')==bool(made),'混合要列自制镜头或合成层所在区间。实拍剪辑只列原片')
    out, spans, owners = {}, [], {n:[] for n in d['at']}
    n = cfg['frames']
    def interval(a,b):
        need(type(a) is int and type(b) is int and 0<=a<b<=n, '素材映射超出时间线或区间为空')
        spans.append((a,b))
    for span in made:
        need(isinstance(span,list) and len(span)==2,'made 采用 [起,止) 的两帧号')
        interval(*span)
    for m in media:
        words(m,'origin','role')
        path=m['file']
        file=local(root,path)
        need(file.relative_to(root).as_posix()==path and path not in out, '同一来源只记一次，使用相对路径')
        need(not file.is_relative_to(inside(root,'deliver')) and file!=inside(root,d['pilot']),
             '不能将试片或交片重新登记为来源')
        is_video=file.suffix.lower() in VIDEO
        if is_video:
            meta=playback_info(file)
            need(meta['n']>=3,'实拍来源至少要有连续帧')
        else:
            from studio import pixels
            need(file.suffix.lower() in ('.jpg','.jpeg','.png','.webp','.tif','.tiff','.avif','.bmp'),
                 '需要可核验的影片或静帧原件')
            w,h=pixels(file)
            meta={'w':w,'h':h,'n':1,'fps':None}
        cuts=m.get('cuts')
        need(isinstance(cuts,list) and cuts, '标出每次实际入片范围和原片对应帧')
        for row in cuts:
            need(isinstance(row,list) and len(row)==4 and all(type(i) is int for i in row),
                 '每段填 [成片开始,成片结束不含,第一原帧,最后原帧含]')
            a,b,x,y=row
            interval(a,b)
            need(0<=min(x,y)<=max(x,y)<meta['n'], '对应原帧越界 '+path)
            for k in owners:
                if a<=k<b:owners[k].append(path)
        out[path]=dict(sha256=digest(file),meta=meta,cuts=cuts,use=m['use'],kind=m['kind'])
    if media:
        cursor=0
        for a,b in sorted(spans):
            need(a<=cursor, '有一段画面没有来源 '+str(cursor))
            cursor=max(cursor,b)
        need(cursor==n, '片尾仍有未说明来源的画面')
        if doc['method']=='footage':
            need(d['source'] in owners[d['at'][1]], '声明的主原片必须覆盖主作用那一帧')
            need(any(x!=y and b-a>=3 and a<=d['at'][1]<b for a,b,x,y in out[d['source']]['cuts']),
                 '不能把停格或单次闪过的镜头签成连续主表演')
        if doc['relation']=='event' and len({v['sha256'] for v in out.values()})>1:
            words(doc,'anchor','gain')
    return dict(inputs=out,at={str(i):s for i,s in owners.items()},made=made)


def still(file, frame):
    import base64
    vf = r'select=eq(n\,%d),scale=288:288:force_original_aspect_ratio=decrease' % frame
    b=call(['ffmpeg','-v','error','-nostdin','-xerror','-threads','2','-protocol_whitelist','file,pipe',
            '-i',file,'-map','0:v:0','-an','-sn','-frames:v','1','-vf',vf,'-q:v','3','-c:v','mjpeg','-f','image2pipe','-'])
    need(b.startswith(b'\xff\xd8'), '无法解码映射中的帧 '+file.name)
    return 'data:image/jpeg;base64,'+base64.b64encode(b).decode('ascii')


def sheet(root,core):
    """Side-by-side reference for the director only. Anonymous audiences see the actual video."""
    from html import escape
    from take import local, proxy
    trace=core['director']['mapping']
    if not trace['inputs']:return None
    d=read(inside(root,'source/take.json'))
    pilot=local(root,d['pilot'])
    rows=[]
    views=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>原片和小样对看</title><style>body{font:16px/1.7 system-ui;background:#151619;color:#ddd;max-width:760px;padding:3vw;margin:auto}section{display:grid;grid-template-columns:1fr 1fr;gap:12px}img{background:black;display:block;object-fit:contain;width:100%;height:min(47vw,288px)}h2{border-top:1px solid #555;padding-top:1em;font-size:18px}small{color:#b9c9d2}</style>',
           '<h1>原片和小样多了什么不同？</h1><p>左列是申报的完整原帧，右列是小样。变速按区间线性取近似帧，必要时细分区间。逐段听看，核清动作、视线与新关系。相似或不同都不能单独说明创意成立。</p>']
    for k in core['at']:
        partner=False
        for path,item in trace['inputs'].items():
            for a,b,x,y in item['cuts']:
                if not a<=k<b:continue
                partner=True
                source=local(root,path)
                n=x+round((k-a)*(y-x)/max(1,b-a-1))
                j=k-core['first']
                s1,s2=proxy(source,n),proxy(pilot,j)
                mae=round(sum(abs(u-v) for u,v in zip(s1,s2))/len(s1),2)
                rows.append(dict(project=k,source=path,frame=n,mae=mae))
                views.append('<h2>项目帧 %d</h2><section><div><img alt="申报原帧" src="%s"><small>%s · %d</small></div><div><img alt="小样帧" src="%s"><small>试片 · %d</small></div></section>' %
                             (k,still(source,n),escape(path),n,still(pilot,j),j))
        if not partner:
            views.append('<h2>项目帧 %d · 自制区间</h2><section><div>核对相应主工程</div><img alt="小样帧" src="%s"></section>'%(k,still(pilot,k-core['first'])))
    views.append('</html>')
    name='work/source-pairs/'+key(core)+'.html'
    path=inside(root,name)
    path.parent.mkdir(parents=True,exist_ok=True)
    payload='\n'.join(views).encode('utf-8')
    if not path.exists():
        with path.open('xb') as out:out.write(payload)
    need(path.read_bytes()==payload,'对照片已改变，另建取样记录')
    return dict(path=name,sha256=digest(path),samples=rows)


def pair_check(root, trial):
    pairs=trial.get('pairs')
    if trial['inputs']['director']['mapping']['inputs']:
        need(pairs and digest(inside(root,pairs['path']))==pairs['sha256'],'原片取样已改变，重查小样与来源')
        return pairs['samples']
    return []


def rejection(root,pilot,view=None):
    """Retain negative findings for this file even if its working copy is later re-filled."""
    p=inside(root,'work/first-look/declined/'+pilot+'.json')
    if view and view.get('result') in ('repair','revise') and not p.exists():
        write(p,dict(pilot=pilot,view=view))
    need(not p.exists(),'这份小样已有退回意见。保留原反馈，先实际修改，不能重签同一文件。')


def capture(root):
    from take import local
    import story
    need(not story.active(root),'用 produce.py observe 记录原话。导演退回用 check，新增意见用 flag')
    target=local(root, read(inside(root,'source/take.json'))['pilot'])
    pilot=digest(target)
    f=local(root,'work/first-look/'+pilot+'.json')
    v=read(f)
    need(v.get('result')=='revise', '只在首看需要返工时使用 decline')
    words(v,'first','problem')
    try:rejection(root,pilot,v)
    except ValueError:
        if not inside(root,'work/first-look/declined/'+pilot+'.json').exists():raise
    print('已保留该小样的退回意见。修改后再试。')


def review_needed(doc):
    return doc['high_risk'] or doc['compare'] or doc['method'] in ('mixed','footage')


def bind(root,cfg,d):
    data,decision=check(root,d=d)
    return dict(policy=digest(Path(__file__)),proposal=digest(inside(root,FILE)),
                expectation=key(decision['choice']),mapping=validate_media(root,cfg,d,data),
                high=review_needed(data))


def dependencies(root,record,spec):
    deps=spec.get('dependencies',[])
    listed=record['mapping']['inputs']
    for path,item in listed.items():
        need(path in deps, '入片原件须放入关键帧 dependencies，防止换片 '+path)
    for name in deps:
        need(Path(name).suffix.lower() not in VIDEO or name in listed,
             '依赖中有未登记的影片，说明使用段落 '+name)
    if record['mapping']['made']:
        words(spec,'composite')
    # A photo only used for identity/light is not a filmed insert.
    for shot in spec.get('sources',[]):
        if shot.get('role')=='direct':
            need(shot['file'] in listed,'直接作为画面使用的照片也要登记用途、范围和拍法')
    direct={shot['file'] for shot in spec.get('sources',[]) if shot.get('role')=='direct'}
    need(all(Path(name).suffix.lower() in VIDEO or name in direct for name in listed),
         '直接入镜的静图须做有效分辨率核对，写进 key.json 的 direct 来源')


def new_view(root, where, core):
    """One first look per exact pilot. Rechecking a rejected cut cannot erase that response."""
    path=inside(root,'work/first-look/'+core['pilot']+'.json')
    import story
    if story.active(root):
        if not path.exists():write(path,story.form())
        print('只给评审匿名声画，按 references/run.md 原样留反应',path)
        return
    if not path.exists():
        doc=spec(root)
        form=dict(who='',first='',urge='',evidence='',frame=None,result='pending',problem='')
        if inside(root,'input/commission.json').is_file():
            form.update(first_item='',recognition='unknown',appeal='unknown',next_beat='')
        if doc['media']:
            form.update(added='',continuity='',originality='')
        if doc['compare']:
            form.update(other=dict(file='',method='',difference='',winner=''))
        write(path, form)
    print('先收未提示的真实反应，再填写',path,'。若有反向理解先返工。未通过不渲全片。')


def compare(root,x,core,cfg):
    """Require a comparable clip rather than a claim that one could have been made."""
    from take import local
    words(x,'difference')
    need(x.get('winner')=='pilot','没有胜出的实测版本，先修最重要的动作')
    path=local(root,x.get('file'))
    need(path.is_relative_to(inside(root,'work')), '比较片留在 work 下')
    need(x.get('method') in METHODS and x.get('method')!=spec(root)['method'],
         '比较要用另一种实际拍法')
    d=read(inside(root,'source/take.json'))
    pilot=local(root,d['pilot'])
    a,b=playback_info(pilot),playback_info(path)
    need(a['n']==b['n'] and a['w']*b['h']==b['w']*a['h'] and
         Fraction(b['fps'])==cfg['fps'] and a['audio']==b['audio'],
         '两段取相同起落、时长、比例、帧率和声画条件')
    need(digest(path)!=core['pilot'], '对照片不能是原样副本')
    # Decode both streams. Trivial rewrapping must not count as a new performance.
    def signal(f):
        base=['ffmpeg','-v','error','-nostdin','-xerror','-threads','2',
              '-protocol_whitelist','file,pipe','-i',f]
        if core['basis']=='sound':
            return call(base+['-map','0:a:0','-ac','1','-ar','8000','-f','s16le','-'])
        return call(base+['-map','0:V:0','-an','-sn','-vf','scale=64:64:flags=area,format=gray','-f','rawvideo','-'])
    u,v=signal(pilot),signal(path)
    need(len(u)==len(v) and u!=v,'两种做法解码相同或长度不匹配')
    if core['basis']!='sound':
        indexes=[k-core['first'] for k in core['at']]
        seen=max(sum(abs(i-j)>8 for i,j in zip(u[k*4096:(k+1)*4096],v[k*4096:(k+1)*4096])) for k in indexes)
        if seen<8:
            words(x,'local_difference','difference')
    return digest(path)


def contribution(root,core,doc,view,rows):
    """Flag a literal replay. Subjective montage, timing and sound still require actual viewing."""
    from take import local
    original=view['originality']
    if original=='adaptation':
        need(doc['intent'] in ('adaptation','preview'),'单纯改剪不能作为原创交片')
        return
    need(doc['method']!='stills','受托相册请如实标成素材改编')
    d=read(inside(root,'source/take.json'))
    if original=='sound':
        need(playback_info(local(root,d['pilot']))['audio'],'试片没有声轨，不能声称由声音产生新含义')
        return
    mapping=core['director']['mapping']
    start,end=core['at'][0],core['at'][-1]+1
    overlaps=lambda a,b: a<end and b>start
    has_made=any(overlaps(a,b) for a,b in mapping['made'])
    # A rate conversion, a duplicate file or a split in the ledger is not a creative cut.
    spans=sorted((a,b,x,y,v['sha256']) for v in mapping['inputs'].values()
                 for a,b,x,y in v['cuts'] if overlaps(a,b))
    if not spans:return
    continuous=len(set(row[-1] for row in spans))==1
    for (a,b,x,y,_),(c,d1,p,q,_) in zip(spans,spans[1:]):
        step=max(1,(abs(y-x)+max(1,b-a-1)-1)//max(1,b-a-1),
                 (abs(q-p)+max(1,d1-c-1)-1)//max(1,d1-c-1))
        direction=(y-x) or (q-p)
        follows=0<=(p-y)*(1 if direction>=0 else -1)<=step+1
        if b!=c or not follows or (y-x)*(q-p)<0:continuous=False
    if original=='edit':
        need(has_made or not continuous,'主段是一段连续原镜头。把产生新含义的切点或并置也纳入试片和三帧')
        return
    samples=[r for r in rows if r.get('project',start) in core['at']]
    if len(samples)>=3 and all(r['mae']<1.5 for r in samples):
        need(not all(r['mae']==0 for r in samples),'三个位置与原镜头一致，不能凭原有动作申报新增表演')
        words(view,'local_difference','evidence')


def pilot_review(root,core,cfg,commit=False):
    import story
    from take import local
    doc,last=check(root,full=True)
    path=local(root,'work/first-look/'+core['pilot']+'.json')
    if story.active(root):
        view, note, log, signed = story.ruling(root,core,deciding=commit)
    else:
        view=read(path)
    rejection(root,core['pilot'])
    need(view.get('result')=='keep', '小样未通过，换一段真实修过的试片再审')
    need(view.get('who') in ('independent','user','self'), '说明小样由谁实际看过')
    need(type(view.get('frame')) is int and core['at'][0]<=view['frame']<=core['at'][-1],
         '观众感受到产品作用的帧须在试拍主动作内')
    if not story.active(root):words(view,'first','urge','evidence','problem')
    if view['who']=='self' and review_needed(doc) and not story.active(root):
        need(doc['intent']=='preview', '高风险只有自审，找获准的独立首看或交本人看小样。自审无法给正式成片放行')
        words(view,'unavailable','problem')
    if doc['media']:
        words(view,'added','continuity','evidence')
        need(view.get('originality') in ('change','edit','sound','adaptation'),
             '对比原始素材，指出新增表演、剪辑关系、声音含义或按委托改编')
        from take import trial_file
        proof,stamp=trial_file(root,core,cfg)
        verified=read(proof)
        need(verified['inputs']==stamp,'原片对照不属当前试片')
        contribution(root,core,doc,view,pair_check(root,verified))
    info=dict(look=digest(path),observer=view['who'],decision=key(last),method=doc['method'],intent=doc['intent'])
    if doc['compare']:info['other']=compare(root,view.get('other'),core,cfg)
    if story.active(root):
        info.update(story.commit(root,note,log,signed,view,commit))
    return info


def final_note(root,take,x):
    doc,decision=check(root,full=True)
    tested=take['screening']
    need(tested['decision']==key(decision),'拍法或范围已改，重新核对')
    if review_needed(doc):
        words(x,'contribution','countercheck')
        need(x.get('kept') is True, '未在成片中兑现小样承诺，先修改再交付')
        need(tested['observer']!='self' or tested.get('basis') or doc['intent']=='preview','缺少小样首看')
    if doc['intent']!='original':
        words(x,'limitation','evidence')
    return dict(method=doc['method'],intent=doc['intent'],decision=key(decision),
                screening=tested,material=take['director']['mapping'],
                limits=x.get('limitation',''))


def audit(root):
    """Read-only explanation of what the current records can and cannot support."""
    from take import FORM, inspect_trial, trial_file
    project=read(inside(root,FORM))
    cfg=plan(root)
    issues=[]
    m=inside(root,FILE)
    def probe(task):
        try:return task()
        except (ValueError,OSError,TypeError,KeyError,IndexError) as exc:
            issues.append(str(exc));return None
    if not m.exists():
        issues.append('没有拍法提案、用户范围和素材映射。旧记录不能作为新版放行依据。')
    else:
        probe(lambda:check(root,True))
        core=probe(lambda:inspect_trial(root,cfg))
        if core:
            q,expected=trial_file(root,core,cfg)
            if not q.is_file() or read(q).get('inputs')!=expected:
                issues.append('缺当前版本试片记录')
            else:
                probe(lambda:pair_check(root,read(q)))
                probe(lambda:pilot_review(root,core,cfg))
            if inside(root,'source/key.json').is_file():
                probe(lambda:dependencies(root,core['director'],read(inside(root,'source/key.json'))))
    listed=[]
    for x in sorted(inside(root,'source').glob('*.json')):
        r=read(x) if x.name in ('key.json','keys.json') else {}
        for f in r.get('dependencies',[]):
            if Path(f).suffix.lower() in VIDEO:listed.append(f)
    if not m.exists() and len(set(listed))>1:
        issues.append('关键帧有多条视频依赖，不能用一条原片证明所有动作')
    return dict(method=project.get('route'),source=project.get('source'),dependencies=sorted(set(listed)),
                gaps=issues,stage='回到提案或试拍' if issues else '记录可复查，仍需同版验收')


def main():
    parser=argparse.ArgumentParser(description='只记录已经发生的用户选择。不得替用户作答。')
    sub=parser.add_subparsers(dest='cmd',required=True)
    for mode in ('record','hold','status','audit','decline'):
        p=sub.add_parser(mode)
        p.add_argument('project',type=Path)
        if mode in ('record','hold'):p.add_argument('--reply',required=True)
        if mode=='record':
            p.add_argument('--kind',choices=sorted(FORMS-{'hold'}),required=True)
            p.add_argument('--scope',choices=['frames','pilot','full'],required=True)
            p.add_argument('--frames',help='仅静帧委托，用逗号列出帧号')
            p.add_argument('--shown',default='')
    a=parser.parse_args()
    root=a.project.expanduser().resolve(strict=True)
    if a.cmd=='record':
        ids=[int(k) for k in a.frames.split(',')] if a.frames else None
        print('记录本次委托，非聊天认证',save_choice(root,a.kind,a.scope,a.reply,a.shown,ids))
    elif a.cmd=='hold':
        print('已暂停',save_choice(root,'hold','hold',a.reply,''))
    elif a.cmd=='decline':capture(root)
    elif a.cmd=='status':
        doc,stamp=check(root,frames_ok=True)
        print('方法',doc['method'],'用途',doc['intent'],'已记录范围',stamp['scope'],stamp.get('frames',''))
    else:
        result=audit(root)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['gaps']:sys.exit(2)


if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,KeyError,OSError,IndexError) as e:
        sys.exit('暂不制作。'+str(e))
