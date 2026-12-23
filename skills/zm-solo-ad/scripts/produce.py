"""Local ad pipeline. Files are evidence of work, not authentication or a taste score."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import studio
import director
import take
import review_keys
from studio import digest, inside, need, plan, read, write
from take import local, words
from director import key

BRIEF = 'input/commission.json'
LABEL = 'solo-ad-1.1'
DECISION = 'source/selection.json'


def friendly(text):
    need(isinstance(text, str) and text == text.strip() and 0 < len(text) <= 80
         and text not in ('.', '..') and not re.search(r'[\x00-\x1f/\\:*?"<>|]', text)
         and not text.startswith('.') and not text.endswith('.'), '用简短文件名，不含目录和特殊字符')
    return text


def voice_instruction(request):
    """Conservative cross-check for a quoted request. It cannot infer or grant consent."""
    text = request.casefold()
    term = r'(?:旁白|解说|配音|配个音|口播|念白|画外音)'
    compact = re.sub(r'\s+', '', text)
    # Declined, conditional or still being discussed. Quote just the actual order when clear.
    if re.search(r'[?？]|吗|是否|么[。！]?$|要不要|能不能|如何|怎么|如果|假如|要是|的话'
                 r'|(?:不|没|别|禁|无|勿|停用|关闭|删掉|删去|去除|去掉|取消|静音)[^，。]{0,14}'+term+
                 r'|'+term+r'.{0,9}(?:不用|不必|不要|不加|别|取消|去掉|关掉|禁止|删除|删掉|去除|静音|算了|关闭|免了|再说|以后|后面|先问)',
                 compact):
        return False
    if re.search(r'\b(?:if|no|not|without|don.t|dont|remove|avoid|leave|later|would|could|might)\b', text):
        return False
    # Keep the request verb and the voice in one clause. "Add music. I have an audio tool." is not a request.
    english = (r'^(?:(?:please )?(?:add |use |include |make )|i (?:want|need) ).{0,48}'
               r'\b(?:voice[ -]?over|narration|narrator)\b|^(?:please )?narrate (?:this|it|my)\b')
    lead = (r'^(?:这(?:次|回|条|支|个)|这个广告|广告|这支广告|这条片子?|视频|这条广告)?'
            r'(?:请|麻烦|麻烦你|请你|帮我|替我|我想让你|我希望你|我想|我要你|你来|直接|就)?')
    verb = r'(?:帮我|直接加|请|我需要|加|添|搭|带上|录|读|念|制作|使用|用|保留|启用|开启|做|给|生成|配|来|放入|把|要|我要|需要|只要|得有)'
    order = (lead+r'(?:'+verb+r'.{0,35}'+term+r'|'+term+
             r'(?:请|加上|要加|要用|用|就用|由|配上|交给|保留|读|念|打开|启用|帮我|按|照着|说|[：:])'
             r'|(?:请|帮我|请你|请帮我|让你|你来|麻烦)(?:配音|配个音)(?:吧)?$)')
    discussion = (r'先说|先看|知道|流程|放一放|前提|示例|参考|样例|合适|解说词|解释|告诉我|看看|先给我看|先问|请教'
                  r'|方案|建议|文案|文本|考虑|以后|后面|再说|收费|之前|付费|写|台词|报价|分析|脚本|稿|成本|给你一|^给你'
                  r'|(?:能|可以)(?:用来|做|生成|制作)?'+term+
                  r'|(?:要|用|看).+好不好'
                  r'|'+term+r'(?:的)?(?:工具|服务|插件|接口|模型|功能|权限|mcp|api)(?!.*'+term+r')')
    for part in re.split(r'[，。！,.;；!…\n]', text):
        clause = ' '.join(part.split())
        if re.search(r'\b(?:how|explain|script|example|price)\b', clause):
            continue
        zh = clause.replace(' ', '')
        if re.search(english, clause) or (re.search(order, zh) and not re.search(discussion, zh)):
            return True
    return False


def mode(request, source):
    if not request and not source:
        return {'narration': False}
    need(request and source, '默认无旁白。开启时须同时提供用户主动要求的原话与获准声源')
    need(isinstance(request,str) and isinstance(source,str) and len(source.strip()) >= 2
         and source.casefold().strip() not in ('mcp','api','工具','配音','同意','授权','用户授权','任意声源','不知道','未指定','默认','none','todo'),
         '记录本人给出的音轨或具体获准的声音工具，不记录密钥')
    need(voice_instruction(request),
         '用户未明确要旁白。疑问、禁用或仅接入工具均不能开启。引用清楚的配音指令')
    need(not re.search(r'系统|内置朗读|\bsay\b|espeak|sapi|speechsynthesis|pyttsx|system.?voice',
                       source, re.I), '不用系统朗读代替获准的配音')
    return {'narration': True, 'request': request, 'source': source}


def start(a):
    sound = mode(a.voice_request, a.voice_source)
    studio.start(a)
    root = a.root.expanduser().resolve(strict=True)
    write(inside(root, BRIEF), dict(version=LABEL, independent=a.independent,
                                   product=a.product, sound=sound))
    write(inside(root, DECISION), dict(customer='', candidate='', challenger='',
           choice='', loss_without_product='', visible_test=''))
    print('准备中。', '获准旁白，交片时核原声。' if sound['narration'] else '默认无旁白，保留音乐与动作声。',
          '先完成创意对比与拍法选择，试拍前用 prepare。')


def commission(root):
    f = inside(root, BRIEF)
    need(f.is_file(), '无新版开拍记录。旧片可做技术诊断。重做请用 produce.py start 新建工程，不补签旧片')
    b = read(f)
    need(b.get('version') == LABEL and type(b.get('independent')) is bool, '委托记录不可用')
    m = b['sound']
    need(m == mode(m.get('request'), m.get('source')), '旁白委托不一致')
    return b


def pre(root, full=False, allow_frames=False):
    b = commission(root)
    cfg = plan(root)
    need(cfg['product'] == b['product'], '商品与开拍记录不一致')
    proof = read(local(root, 'input/proof.json'))
    need(proof.get('ad_review') == take.VERSION, '缺广告验收标记')
    for image in proof['local_photos']:
        for field, h in (('file', 'sha256'), ('view', 'view_sha256'), ('full','full_sha256')):
            if field in image:
                need(digest(local(root, image[field])) == image[h], '商品参考已变，先核对原件')
    d = read(local(root, take.FORM))
    take.idea(d)
    at = take.timing(d, cfg)
    stress = take.stress_frame(d, cfg)
    sel = read(local(root, DECISION))
    words(sel, 'customer', 'candidate', 'challenger', 'choice', 'loss_without_product', 'visible_test')
    need(sel['loss_without_product'].strip() != d['stop_if'].strip(), '分别记录去掉卖点的损失与本片淘汰条件')
    doc, row = director.check(root, d=d, full=full, frames_ok=allow_frames)
    need(not (cfg.get('silent') and b['sound']['narration']), '静音片不能配旁白')
    if row['scope'] == 'frames':
        return cfg, d, doc, row, None, None
    p = d['pilot']
    need(type(p) is str and not Path(p).is_absolute(), '先约定 work 内小样路径')
    dest = inside(root, p)
    need(dest.is_relative_to(inside(root, 'work')) and dest.suffix.lower() in
         ('.mp4','.mov','.webm','.mkv','.m4v'), '先约定 work 内的动态小样')
    need(type(d['first']) is int and 0 <= d['first'] <= min(at[0], stress), '核对试片起帧 first')
    need(d['source'] and not Path(d['source']).is_absolute() and inside(root, d['source']) != dest,
         '约定试拍源工程和小样两个相对路径')
    ctx = dict(protocol=LABEL, inputs={p:digest(local(root,p)) for p in
               [BRIEF, 'input/proof.json', 'plan.json', take.FORM, director.FILE, DECISION]},
               choice=key(row['choice']), pilot=dest.relative_to(root).as_posix())
    stamp = inside(root, 'work/prepare/' + key(ctx['pilot']) + '.json')
    return cfg, d, doc, row, ctx, stamp


def prepared(root, full=False):
    cfg, d, doc, row, ctx, stamp = pre(root, full)
    need(stamp.is_file() and read(stamp) == ctx,
         '试拍前的选择、帧表或文件已变。保留原样，改用新小样路径重新 prepare')
    return cfg, d, doc, row, ctx


def prepare(root):
    cfg, d, doc, row, ctx, stamp = pre(root, allow_frames=True)
    if not ctx:
        print('只可制作已委托的静帧', row['frames'], '。不授权动态小样或整片。')
        return
    if not stamp.exists():
        need(not inside(root, ctx['pilot']).exists(), '已有小样，不能事后补签。先确定新版拍法和新样片路径')
        write(stamp, ctx)
    prepared(root)
    print('可试拍', ctx['pilot'], '·', doc['method'], '·', row['scope'], '· 未放行整片。')


def pilot(root, capture=False):
    cfg, d, doc, row, ctx = prepared(root)
    if capture:
        take.trial(root, d, cfg)
        print('待首看。未看到的内容留空，记录反向感受，执行 check。')
        return
    core = take.inspect_trial(root, cfg)
    where, stamp = take.trial_file(root, core, cfg)
    need(where.is_file() and read(where).get('inputs') == stamp, '对当前试片运行 trial，不能沿用旧工程的审片记录')
    response = read(local(root, 'work/first-look/'+core['pilot']+'.json'))
    refusal = response.get('recognition') == 'wrong' or response.get('appeal') in ('avoid', 'indifferent')
    if refusal and response.get('result') != 'revise':
        director.rejection(root, core['pilot'], dict(response, result='revise', recorded_result=response.get('result')))
    if response.get('result') == 'revise':
        words(response, 'first', 'problem')
        director.rejection(root, core['pilot'], response)
    director.rejection(root, core['pilot'])
    if row['scope']=='pilot':
        print('SAMPLE_ONLY · 可给用户看本轮约定的小样。授权整片后还须核首看与实帧。')
        return core, None
    screening = director.pilot_review(root, core, cfg)
    words(response,'first_item','next_beat','evidence')
    need(response.get('recognition') == 'match', '认错商品或仍有歧义，先改商品出场时的识别证据，不能只靠尾标解释')
    need(response.get('appeal') == 'want', '只想看特效、喜欢配角或没有想试的感受，先改关键段')
    if commission(root)['independent']:
        need(screening['observer'] in ('independent', 'user'), '本次约定独立首看，不能由制作者代签')
    return core, screening


def readiness(root, keys=None, frames=None):
    cfg, d, doc, row, ctx = prepared(root, full=True)
    need(doc['intent'] != 'preview', '授权或素材只够概念预览，不可进入正式交付')
    core, screening = pilot(root)
    state = dict(context=key(ctx), core=key(core), screening=screening)
    if keys is None:
        return state
    folder = review_keys.workdir(root, keys)
    data = read(local(folder, 'evidence.json'))['inputs']
    need('take' in data and data['take']['screening'] == screening, '缺当前主镜头审核，补拍不能替代')
    sig = data['renderer']
    ticket = review_keys.verify(root, keys, cfg, sig)
    state['ticket'] = ticket
    if sig:
        need(frames, '指定与放行工程一致的正式序列 --frames work/full')
        folder = review_keys.workdir(root, frames)
        info = read(local(folder,'render.json'))
        need(info.get('purpose') == 'production' and info.get('review') == ticket and
             all(info.get(k) == v for k,v in sig.items()), '全片与审过的工程不符')
    return state

def paths(root, edit, r):
    out = review_keys.workdir(root, edit) if edit else root
    return out, inside(out, 'work/review/' + friendly(r))


def review(root, a):
    state = readiness(root, a.keys, a.frames)
    out, folder = paths(root, a.edit, a.round)
    src = local(out, a.movie)
    need(src.is_relative_to(inside(root,'work')) and src.suffix.lower() == '.mp4',
         '送审视频限原工程 work 内的 MP4，未放行不放在交付目录')
    need(not folder.exists(), '保留旧意见，用新的 --round 名称重新送审')
    need(plan(out).get('silent') or a.master, '有声片需指定本次混音 --master')
    master = digest(local(out, a.master)) if a.master else None
    narration = commission(root)['sound']['narration']
    need(narration == bool(a.voice), '无授权不加旁白。有授权时传 --voice 及实际旁白声轨')
    audio = {}
    if narration:
        stem = local(root, a.voice)
        need(digest(stem) != master, '旁白分轨与整片母带须分别核实')
        studio.call(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file,pipe',
                     '-i',stem,'-map','0:a:0','-t','1','-f','null','-'])
        audio = dict(file=a.voice, sha256=digest(stem))
    cmd = [sys.executable,'-B',HERE/'studio.py','qc',root,a.movie,str(folder.relative_to(out))]
    if a.master:
        cmd += ['--master', a.master]
    if a.edit:
        cmd += ['--edit', a.edit]
    subprocess.run([str(x) for x in cmd], check=True)
    evidence = {p: digest(local(folder, p)) for p in ('report.json','motion-read.json')}
    write(inside(folder, 'submission.json'),
          dict(state=state, movie=a.movie, digest=digest(src), keys=a.keys,
               frames=a.frames, edit=a.edit, master=a.master, audio_sha256=master,
               voice=audio, evidence=evidence, round=a.round))
    write(inside(folder, 'listening.json'), dict(narration_heard=None, sound_evidence=''))
    print('REVIEW_ONLY · 仅供复看。实看同版 MP4，填写 watch.json 及 listening.json。', folder)


def gate(root, edit, r, verifying=False):
    commission(root)
    out, folder = paths(root, edit, r)
    sub = local(folder, 'submission.json')
    x = read(sub)
    need(x['edit'] == edit and x['round'] == r and x['state'] == readiness(root, x['keys'], x['frames']),
         '当前送审与拍摄或复查记录不一致')
    movie = local(out, x['movie'])
    need(movie.is_relative_to(inside(root,'work')) and x['digest'] == digest(movie), '送审视频已变化，重新送审')
    for name in ('report.json', 'motion-read.json'):
        need(x['evidence'][name] == digest(local(folder,name)), '技术检测记录已变，重新送审')
    if x['master']:
        need(digest(local(out,x['master'])) == x['audio_sha256'], '混音已换，重新送审')
    b = commission(root)
    if b['sound']['narration']:
        need(digest(local(root,x['voice']['file'])) == x['voice']['sha256'], '旁白发生变化，需要重新听审')
    listening = local(folder, 'listening.json')
    sound = read(listening)
    need(sound.get('narration_heard') is b['sound']['narration'], '实听与旁白约定不符或未核。默认无旁白')
    words(sound, 'sound_evidence')
    w = read(local(folder, 'watch.json'))
    if b['independent']:
        need(w.get('who') in ('user','independent'), '约定独立复看，不能自己代评')
    if verifying:
        local(folder, 'release.json')
    args = argparse.Namespace(project=root, edit=edit, report=str(folder.relative_to(out)),
                              movie=x['movie'], keys=x['keys'], frames=x['frames'])
    with redirect_stdout(io.StringIO()):
        take.finish(args)
    cert = local(folder, 'release.json')
    release = read(cert)
    need(release['status']=='records-checked' and release['director']['intent'] != 'preview'
         and release['sha256'] == x['digest'], '缺当前片对应的正式交付依据')
    return movie, dict(protocol=LABEL, submission=digest(sub), release=digest(cert),
                       listening=digest(listening), method=release['director']['method'],
                       intent=release['director']['intent'], observer=release['observer'],
                       narration=sound['narration_heard'], sha256=x['digest'], edit=edit, round=r)


def release(root, a):
    ready = a.cmd == 'verify'
    name = friendly(a.name)
    need(not name.lower().endswith('.mp4'), '--name 不含 .mp4 后缀')
    source, receipt = gate(root, a.edit, a.round, ready)
    base = inside(root,'deliver')
    dst = inside(base,name)
    filename = name+'.mp4'
    receipt['file'] = filename
    if not ready:
        need(not dst.exists(), '已交过同名版本，保留旧版，换一个 --name')
        base.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            bundle = Path(tmp)/'bundle'
            bundle.mkdir()
            shutil.copyfile(source, bundle/filename)
            need(digest(bundle/filename) == receipt['sha256'], '交付复制不完整')
            write(bundle/'receipt.json',receipt)
            need(not dst.exists(), '输出已被占用')
            bundle.rename(dst)
    need(receipt == read(local(dst,'receipt.json')) and digest(local(dst, filename)) == receipt['sha256'],
         '交付版本与来源不一致，勿发出')
    if not ready:
        print('PENDING_VERIFY · 本机副本已生成，先用 produce.py verify 按同一片名与轮次复查。还不能交片。')
        return
    print('VERIFIED', receipt['intent'], receipt['method'], '审片来源', receipt['observer'],
          '旁白' if receipt['narration'] else '无旁白', dst/filename)
    print('已核记录和文件。审美与听感来自实际审片，程序不能预测购买意愿或认证对话。')


def main():
    parser = argparse.ArgumentParser(description='创建、试拍、复看或交付本地商品广告。仅 VERIFIED 表示可以交付。')
    actions = parser.add_subparsers(dest='cmd', required=True)
    for name in ['start','prepare','trial','check','review','deliver','verify']:
        p = actions.add_parser(name)
        p.add_argument('root', type=Path)
        if name == 'start':
            p.add_argument('photos', nargs='*', type=Path)
            p.add_argument('--product', required=True)
            p.add_argument('--size', nargs=2, type=int, default=(1080,1920))
            p.add_argument('--fps', type=int, default=30)
            p.add_argument('--independent', action='store_true', help='按约定要求小样及终片均有独立或用户复看')
            p.add_argument('--voice-request')
            p.add_argument('--voice-source')
        if name in ('review','deliver','verify'):
            p.add_argument('--round', default='01')
            p.add_argument('--edit', help='保留主动作的重剪，须在原工程 work 内')
            if name == 'review':
                p.add_argument('movie')
                p.add_argument('--master')
                p.add_argument('--voice')
                p.add_argument('--keys', default='work/keys')
                p.add_argument('--frames', default='work/full')
            else:
                p.add_argument('--name', required=True)
    a = parser.parse_args()
    if a.cmd == 'start':
        return start(a)
    root = a.root.expanduser().resolve(strict=True)
    if a.cmd == 'prepare':
        return prepare(root)
    if a.cmd == 'trial':
        return pilot(root, True)
    if a.cmd == 'check':
        _, screening = pilot(root)
        if screening is None:
            return
        doc, row = director.check(root)
        print('小样已核。', '可进入实帧审核。' if row['scope']=='full' and doc['intent']!='preview'
              else '仅限已授权范围，未批准正式成片。')
        return
    if a.cmd == 'review':
        return review(root,a)
    return release(root,a)


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,RuntimeError,OSError,
            subprocess.CalledProcessError,ZeroDivisionError) as exc:
        sys.exit('BLOCKED · 未放行。'+str(exc))
