"""Continuity of a commission. Keep reactions, judgements and delivery checks distinct.

A local append-only sequence detects accidental edits. It cannot authenticate people,
judge natural language or turn an AI reaction into consumer research.
"""
import re
from pathlib import Path
from director import key, spec, review_needed, rejection
from studio import call, digest, inside, need, read, write

LABEL = 'solo-ad-1.2'
ORDER = 'input/commission.json'
PLAN = 'source/selection.json'
JOURNAL = 'work/story'


def active(root):
    p = inside(root, ORDER)
    return p.exists() and read(p).get('version') == LABEL


def history(root):
    events = []
    folder = inside(root, JOURNAL)
    for p in sorted(folder.glob('[0-9]*.json')):
        x = read(inside(folder, p.name))
        need(x['previous'] == (key(events[-1]) if events else '') and
             p.name == '%05d-%s.json' % (len(events)+1, key(x)), '复查原始审片记录，缺页、错序或内容已变')
        events.append(x)
    return events


def add(root, events, kind, **data):
    e = dict(kind=kind, previous=key(events[-1]) if events else '', **data)
    folder = inside(root, JOURNAL)
    write(inside(folder, '%05d-%s.json' % (len(events)+1, key(e))), e)
    events.append(e)
    return e


def plan_record(root, create=False, filing=False):
    """Carry the first question even if the proposed answer changes."""
    sel = read(inside(root, PLAN))
    log = history(root)
    order = digest(inside(root, ORDER))
    if not log and create:
        need(not any(inside(root, 'work/prepare').glob('*.json')), '找回最初的选案和审片记录，勿重置已有委托')
        add(root, log, 'start', order=order, original=sel)
    need(log and log[0]['kind']=='start' and log[0]['order']==order, '初始委托丢失或发生变化')
    need(log[0]['original']['goal']==sel['goal'], '同一委托沿用原目标，换创意时只调整达成方式和验证方法')
    continuity(root,log)
    if not filing:
        check_rounds(root,log)
    return log


def reviewer(watch):
    who=watch.get('who')
    return who if who in ('user','independent') else 'director'


def check_rounds(root,log):
    # A new round (including recuts) must not strand a written objection in a previous watch.
    filed={(x['cut'],x['reason'],x['source']) for x in log if x['kind']=='return' and x['level']=='story'}
    work=inside(root,'work')
    for p in work.glob('**/review/*/submission.json'):
        sub=read(inside(work,p.relative_to(work)))
        watch=read(inside(work,p.with_name('watch.json').relative_to(work)))
        if watch.get('verdict')=='revise':
            reason=watch.get('countercheck')
            need(isinstance(reason,str) and reason.strip(),str(p.parent)+' 的退回原话需要保存在 countercheck')
            need((sub['digest'],reason,reviewer(watch)) in filed, '旧轮已有退回。先用 flag --round '+sub['round']+
                 (' --edit '+sub['edit'] if sub.get('edit') else '')+' 和原意见登记，不能另开一轮盖过去')


def continuity(root,log):
    """Each original negative remains discoverable from its separate decline copy."""
    declined = {p.stem for p in inside(root,'work/first-look/declined').glob('[0-9a-f]*.json')}
    noted = {x['cut'] for x in log if x['kind']=='return'}
    need(declined==noted,'缺原有退回记录或索引。先恢复，不能跳过旧异议')


def outstanding(root,log):
    """Do not let changing the pilot path strand written but unfiled reactions."""
    recorded={x['cut']:x['raw'] for x in log if x['kind'] in ('look','consult')}
    folder = inside(root, 'work/first-look')
    for p in folder.glob('[0-9a-f]*.json'):
        need(read(inside(folder,p.name))==recorded.get(p.stem,form()),
             '有未归档的首看原话。先回上稿 observe 或还原，不能换名跳过')
    outstanding_review(root,log[-1])


def outstanding_review(root,last):
    if last['kind'] in ('look','consult'):
        p=inside(root,'work/ruling/'+last['cut']+'.json')
        if p.is_file():
            need(read(p).get('result') not in ('revise','repair'), '上稿导演已退回，先运行 check 保留原意见')


def issues(log):
    opened = {}
    for i, x in enumerate(log, 1):
        if x['kind']=='return':
            opened['R%d' % i] = x
        elif x['kind']=='keep':
            need(set(opened)==set(x['decision'].get('answers',{})), '原有异议与当时的答复不符')
            opened.clear()
    return opened


def remind(log):
    for number, x in issues(log).items():
        print(number, x['level'], x['cut'][:10], x['source'], x['reason'])


def identity(v):
    person = v.get('viewer')
    need(isinstance(person, str) and re.fullmatch(r'self|user|(?:ai|human)-[a-zA-Z0-9_-]{1,36}', person),
         'viewer 用 self、user 或不含个人信息的稳定代号 ai-… / human-…')
    return person if person in ('self','user') else 'independent'


def form():
    return dict(viewer='', exposure='', coverage='', first='', urge='', first_item='', next_beat='',
                recognition='unknown', effect='unknown')


def signal(path):
    # Repackaging a declined cut with a different file name or container changes nothing.
    return key(call(['ffmpeg','-nostdin','-v','error','-xerror','-threads','2','-protocol_whitelist',
                     'file,pipe','-i',path,'-map','0:V:0','-map','0:a:0?','-f','streamhash','-hash','sha256','-'], True))


def failed(v):
    return v.get('recognition')=='wrong' or v.get('effect') in ('elsewhere','avoid')


def objection(root, log, cut, level, source, reason, mark, **extra):
    need(level in ('story','craft') and isinstance(reason,str) and reason.strip(), '保留具体原话或发生问题的那一下')
    # An escalation can quote the exact same words. Re-running the same command stays idempotent.
    if not any(x['kind']=='return' and x['cut']==cut and x['source']==source and
               x['reason']==reason and x['level']==level for x in log):
        add(root, log, 'return', cut=cut, level=level, source=source, reason=reason, signal=mark, **extra)
    remind(log)
    try:
        # The per-cut file preserves the first return. The journal retains every later objection.
        result = 'repair' if level=='craft' else 'revise'
        rejection(root, cut, dict(result=result, problem=reason, source=source, **extra))
    except ValueError:
        need(inside(root, 'work/first-look/declined/'+cut+'.json').is_file(), '未写入退回记录')
    raise ValueError('已退回。原问题仍在，按原委托修改后再看，不重签这一版。')


def current(root, core):
    from take import local
    cut = core['pilot']
    log = plan_record(root)
    v = read(local(root, 'work/first-look/'+cut+'.json'))
    return cut, log, v, inside(root, 'work/ruling/'+cut+'.json')


def seen(log, cut):
    return next((x for x in log if x['kind']=='look' and x['cut']==cut), None)


def audience(root,log,plan):
    independent = read(inside(root, ORDER))['independent']
    fresh = any(x['level']=='story' for x in issues(log).values()) or (
        (independent or review_needed(spec(root))) and not original_look(log,dict(plan=plan)))
    if fresh:
        return 'fresh','需要独立首看。知情复看用于诊断，请把匿名声画先给未看过原案和前稿的人。'
    if independent:
        return 'independent','已约定独立复核，技术修订可由原评审复看。'
    return 'review','可按实际身份复看。'


def observe(root, core):
    """Record the unprompted response before disclosing the brief and earlier objections."""
    cut, log, v, where = current(root, core)
    rejection(root, cut)
    who = identity(v)
    note = seen(log, cut)
    if note:
        need(note['raw']==v and note['sample']==key(core), '原始反应或送审版本已变，先还原')
    else:
        from take import local, FORM
        need(v.get('exposure') in ('fresh','informed') and v.get('coverage') in ('playback','sequence','excerpt'),
             '说明是否知情，以及实看、连续帧加整轨或只看节选')
        need(v['exposure']!='fresh' or (who!='self' and not any(
             v['viewer'] in (x.get('raw',{}).get('viewer'),x.get('source')) for x in log)), '参与过制作、改片、看过提案或先前版本，只能记知情复看。不换代号')
        need(all(isinstance(v.get(i),str) and v[i].strip() for i in ('first','urge')), '先留自发复述和看完想做什么的原话，可以是“没有”')
        need(set(v)==set(form()),'原话表不要混入签收决定，导演在 observe 后再决定')
        need(v.get('recognition') in ('match','wrong','unknown') and v.get('effect') in
             ('linked','elsewhere','avoid','unknown'), '认知与反应未记录。如无法判断用 unknown')
        if not failed(v):
            need(all(isinstance(v.get(i),str) and v[i].strip() for i in ('first_item','next_beat')), '保留最初品类判断 first_item 与下一刻的期待 next_beat')
        mark = signal(local(root,read(local(root,FORM))['pilot']))
        need(not any(x.get('signal')==mark for x in log if x['kind'] in ('return','look')),
             '相同声画已经看过。不能换容器或换人重投，保留原反应')
        plan = read(inside(root, PLAN))
        # Partial evidence can expose a problem. It cannot replace a full viewing.
        level, advice = audience(root,log,plan)
        consult = v['coverage']=='excerpt' and not failed(v)
        if v['recognition']=='match' and v['effect']=='linked':
            consult |= (level=='fresh' and v['exposure']!='fresh') or (level=='independent' and who=='self')
        prior=log[-1] if log[-1]['kind']=='consult' and log[-1]['cut']==cut else None
        if prior:
            outstanding_review(root,prior)
            if not consult and where.is_file():
                draft=inside(root,'work/ruling/notes/'+key(prior)+'.json')
                draft.parent.mkdir(parents=True,exist_ok=True)
                need(not draft.exists(),'复看草稿已存。先核原版记录，不能覆盖旧稿。')
                where.rename(draft)
        if consult and prior and prior['raw']==v:
            note=prior
        else:
            note=add(root,log,'consult' if consult else 'look',cut=cut,sample=key(core),raw=v,signal=mark,plan=plan)
    if failed(v):
        objection(root, log, cut, 'story', v['viewer'], v['first']+' / '+v['urge'], note['signal'], look=key(note))
    print('已留原话', v['first'], v['urge'], '\n原委托', log[0]['original']['goal'],
          '\n原先最怕',log[0]['original']['visible_test'],'\n本案实测', note['plan']['visible_test'])
    remind(log)
    if not where.exists():
        decision = dict(result='pending', problem='', evidence='', frame=None)
        if issues(log):
            decision['answers'] = {k:dict(change='', proof='') for k in issues(log)}
        doc = spec(root)
        if doc['media']:
            decision.update(added='', continuity='', originality='')
        if doc['compare']:
            decision.update(other=dict(file='', method='', difference='', winner=''))
        write(where, decision)
    if note['kind']=='consult':
        print('只存复看笔记。'+advice+' 明确的问题直接退回。补看整片后仍用此表再 observe，原话留存。看过节选的人记知情复看。')
    else:
        print('对照导演自己的判断。只有一个展示位，会给新片还是给最好的同款原图、原声或真实演示？')
        print('problem 写最可能输在哪一秒。evidence 对照原定疑点和片中实际声画，哪一拍改变了选择？看懂也能退。')
        print('导演核对实际作品后填写', where, '再执行 check。')


def validate_answers(opened, v, d):
    from take import words
    answers = d.get('answers',{})
    need(set(answers)==set(opened),'逐项回答仍未解决的原话，不能用本轮评语覆盖上轮')
    for number, x in opened.items():
        answer = answers[number]
        words(answer, 'change')
        proof = answer.get('proof')
        need(isinstance(proof,str) and proof.strip() and proof!=answer['change'], number+' 缺改后证据')
        if x['level']=='story':
            need(len(proof.strip())>=2 and any(proof in v[s] for s in ('first','urge','first_item','next_beat')),
                 number+' 请直接引用本次未提示观感中回答原疑问的那句，不能拿制作说明替代')
        else:
            words(answer, 'proof')


def original_look(log,note):
    if any(x['level']=='story' for x in issues(log).values()):
        return ''
    for prev in reversed(log):
        if prev['kind']=='keep':
            return prev['basis'] if prev['selection']==key(note['plan']) else ''
        if prev['kind']=='return' and prev['level']=='craft' and prev.get('look'):
            original=seen(log,prev['cut'])
            if not original or original['plan']!=note['plan']:
                return ''
            v=original['raw']
            if (prev['look']==key(original) and v['exposure']=='fresh' and identity(v)!='self'
                    and v['coverage']!='excerpt' and v['recognition']=='match' and v['effect']=='linked'):
                return key(original)
    return ''


def ruling(root, core, deciding=False):
    """Return the single decision and its source. No new taste votes at frame or export."""
    from take import words
    cut, log, v, where = current(root, core)
    rejection(root,cut)
    note = seen(log, cut)
    if deciding and not note and failed(v):
        observe(root,core)
    if not note and log[-1]['kind']=='consult' and log[-1]['cut']==cut:
        note=log[-1]
    need(note, '先用 observe 保留自发原话，再由导演独立判断')
    need(note['raw']==v and note['sample']==key(core) and note['plan']==read(inside(root,PLAN)),
         '原话、选案或试片与留证不符。还原原件，不覆盖初看反应')
    need(where.is_file(),'缺导演判断。运行 observe 找到原记录')
    d = read(where)
    who = identity(v)
    approved = next((x for x in log if x['kind']=='keep' and x['cut']==cut),None)
    if approved:
        need(approved==log[-1] and approved['decision']==d and approved['look']==key(note),
             '签收内容已变或有后续意见。回看保留的原件与问题')
    else:
        need(note==log[-1], '请用最新的取样和原话')
        if deciding and d.get('result') in ('revise','repair'):
            objection(root, log, cut, 'story' if d['result']=='revise' else 'craft',
                      'director', d['problem'], note['signal'],look=key(note), decision=d)
        need(d.get('result')=='keep', '导演尚未作出决定')
    need(v['recognition']=='match' and v['effect']=='linked' and not failed(v),
         '证据未知或和目标无关，不能靠填写通过放行。先调整小样')
    need(v['coverage']!='excerpt','节选只能发现问题，连续看完整段与声音再下结论')
    need(not ({'viewer','exposure','coverage','first_item','next_beat','who','urge','first','reading','want_now','effect','recognition'} & set(d)),
         '评审身份和原话由原记录提供，不能在决定里重填')
    words(d,'evidence','problem')
    if not approved:
        opened = issues(log)
        level, advice = audience(root,log,note['plan'])
        if level=='fresh':
            need(who!='self' and v['exposure']=='fresh',advice)
        elif level=='independent':
            need(who!='self',advice)
        need(note['kind']=='look','复看笔记不得直接签收')
        validate_answers(opened,v,d)
    return dict(d,who=who,first=v['first'],urge=v['urge']),note,log,approved


def commit(root,note,log,approved,decision,allow):
    if not approved:
        need(allow,'先由导演用 produce.py check 审核本次试片')
        d = {k:v for k,v in decision.items() if k not in ('who','first','urge')}
        basis = key(note) if note['raw']['exposure']=='fresh' else original_look(log,note)
        approved = add(root,log,'keep', cut=note['cut'],look=key(note),decision=d,
                       selection=key(note['plan']),basis=basis)
    first=next((x for x in log if x['kind']=='look' and key(x)==approved['basis']),note)
    return dict(record=key(approved),basis=approved['basis'],original_viewer=first['raw']['viewer'],
                original_exposure=first['raw']['exposure'],original_coverage=first['raw']['coverage'],
                viewer=note['raw']['viewer'],exposure=note['raw']['exposure'],
                coverage=note['raw']['coverage'],check=digest(Path(__file__)))


def confirm_cut(root, cut, path):
    returns = [x for x in plan_record(root) if x['kind']=='return']
    if returns:
        need(not any(x['cut']==cut for x in returns), '这版曾被退回，不能再用来交片')
        mark=signal(path)
        need(not any(x['signal']==mark for x in returns), '这段声画曾被退回，不能换名后交付')


def flag(root, cut, path, origin, problem):
    """A material objection can also surface at keys, on the finished film or after handover."""
    log=plan_record(root,filing=True)
    objection(root,log,cut,'story',origin,problem,signal(path))


def conform(x,cfg,t,report):
    from take import words
    need(not set(x).intersection(('want_now','reading','first_impression','issue')),
         '不要在终审重写首看或代填欲望，发现新的异议请退回')
    need(x.get('who') in ('self','user','independent') and x.get('verdict')=='ready','核对本次复看身份和结论')
    need(x.get('action')=='seen' and x.get('as_sold') is True, '商品承诺或主动作尚未在成片中兑现')
    words(x,'item_read','evidence','countercheck')
    need(type(x.get('frame')) is int and t[0]<=x['frame']<=t[-1]<cfg['frames'],'核对最终动作的实际帧号')
    if report['status']!='inspect':
        words(x,'plane_review','evidence')
