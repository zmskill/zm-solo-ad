#!/usr/bin/env python3
"""Local production utilities for the zm-solo-ad skill. No network or API."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unicodedata
sys.dont_write_bytecode = True

def need(test, msg):
    if not test:
        raise ValueError(msg)

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')

def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return json.load(f)

def call(cmd, txt=False, at=None):
    p = subprocess.run([str(x) for x in cmd], cwd=at, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise ValueError(str(cmd[0]) + ' 失败\n' + p.stderr.decode(errors='replace')[-1400:])
    return p.stdout.decode('utf8') if txt else p.stdout

def digest(f):
    sha = hashlib.sha256()
    with f.open('rb') as s:
        for b in iter(lambda: s.read(1024 * 1024), b''):
            sha.update(b)
    return sha.hexdigest()

def inside(root, path):
    given = root / path
    need(not given.is_symlink(),'不要把文件链接作为项目输入输出 '+str(path))
    file = given.resolve()
    need(file.is_relative_to(root.resolve()), '文件路径必须在当前项目内 '+str(path))
    return file

HEIF={'.heic','.heif','.hif'}
def pixels(img):
    s=json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-select_streams','v:0',
            '-show_entries','stream=width,height','-of','json',img],True))['streams'][0]
    return [s['width'],s['height']]

def as_jpeg(src,dst,filters=None,q=1):
    cmd=['ffmpeg','-nostdin','-v','error','-n','-protocol_whitelist','file,pipe','-i',src,
        '-map','0:v:0','-map_metadata','-1','-frames:v','1']
    if filters:cmd+=['-vf',filters]
    call(cmd+['-q:v',q,dst])
    return pixels(dst)

def full_size(src,dst):
    # An HEIC encoded as many thumbnails must not be read as its first 512px tile.
    if shutil.which('sips'):
        with tempfile.TemporaryDirectory(dir=dst.parent) as temp:
            jpg=Path(temp)/'master.jpg'
            call(['sips','-s','format','jpeg','-s','formatOptions','100',src,'--out',jpg])
            dims=as_jpeg(jpg,dst)
            need(sorted(dims)==sorted(pixels(jpg)),'HEIC 转正后像素不一致')
    elif shutil.which('heif-convert'):
        with tempfile.TemporaryDirectory(dir=dst.parent) as temp:
            jpg=Path(temp)/'master.jpg'
            call(['heif-convert','-q','100',src,jpg])
            need(jpg.is_file(),'多张 HEIF 需核对主图后再导入。')
            dims=as_jpeg(jpg,dst)
    else:
        dims=as_jpeg(src,dst)
    if max(dims)<=512 and src.stat().st_size>100000:
        raise ValueError('疑似 HEIC 分块误读。请用系统图像解码器获取完整主图。')
    return dims

def detected(src):
    # Product CDNs negotiate the file encoding independently of the URL suffix.
    with src.open('rb') as f:head=f.read(40)
    if head.startswith(b'\x89PNG\r\n\x1a\n'):return '.png'
    if head.startswith(b'\xff\xd8\xff'):return '.jpg'
    if head[:4]==b'RIFF' and head[8:12]==b'WEBP':return '.webp'
    if head[:4] in (b'II*\x00',b'MM\x00*'):return '.tif'
    if head[4:8]==b'ftyp':
        if head[8:12] in (b'avif',b'avis'):return '.avif'
        if head[8:12] in (b'heic',b'heix',b'hevc',b'hevx',b'mif1'):return '.heic'
    return src.suffix.lower()

def preview(src,dst):
    limit="scale='min(1536,iw)':'min(1536,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
    # Composite against neutral paper for preview only. Never bake a matte into the reference.
    if src.suffix.lower() in {'.png','.webp','.avif','.tiff','.tif','.bmp'}:
        limit+=",format=rgba,split[plate][obj];[plate]lutrgb=r=244:g=244:b=244:a=255[under];[under][obj]overlay=format=rgb:alpha=straight,format=yuvj444p"
    return as_jpeg(src,dst,limit,2)

def geometry(a):
    w,h = a.size
    need(0 < w <= 8192 and 0 < h <= 8192 and w%2==0 and h%2==0, '宽、高必须为正偶数')
    need(1 <= a.fps <= 120, '帧率范围 1–120')
    return {'width':w,'height':h,'fps':a.fps}

def start(a):
    out = a.root.expanduser().absolute()
    need(not out.exists() and not out.is_symlink(), '请选择未使用的项目路径，原目录不覆盖')
    out.parent.mkdir(exist_ok=True,parents=True)
    stage = geometry(a)
    with tempfile.TemporaryDirectory(prefix='.intake-',dir=out.parent) as folder:
        root = Path(folder)
        for d in ['input','source','audio','work','deliver']:
            (root/d).mkdir()
        photos = []
        for i,photo in enumerate(a.photos,1):
            src = photo.expanduser().resolve(strict=True)
            suffix=src.suffix.lower()
            need(src.is_file() and suffix in {'.jpeg','.jpg','.png','.webp','.heic','.heif','.hif','.avif','.tif','.tiff','.bmp'}, '只接受本地照片 '+src.name)
            codec=detected(src)
            raw=root/'input'/('original-%02d'%i+codec)
            thumb=root/'input'/('view-%02d.jpg'%i)
            with raw.open('xb') as f, src.open('rb') as original:
                shutil.copyfileobj(original,f)
            source=raw
            more={}
            if codec!=suffix:
                print('检测到',suffix,'实际编码为',codec,'。按编码命名副本。')
                more['input_suffix']=suffix
            if codec in HEIF:
                source=root/'input'/('full-%02d.jpg'%i)
                more['full_pixels']=full_size(raw,source)
                more['full']=str(source.relative_to(root))
            info=preview(source,thumb)
            h=digest(raw)
            need(h==digest(src), '输入文件发生变更')
            if any(x['sha256']==h for x in photos):
                print('注意：相同内容不能作为第二视角。')
            photos.append({'file':str(raw.relative_to(root)),'view':str(thumb.relative_to(root)),
                         'sha256':h,'view_pixels':info,'view_sha256':digest(thumb),**({'full_sha256':digest(source)} if 'full' in more else {}),**more})
        import take
        write(root/'input'/'proof.json',{'local_photos':photos,'ad_review':take.VERSION})
        write(root/take.FORM,take.blank())
        write(root/take.director.FILE,take.director.blank())
        stage.update({'product':a.product,'frames':0,'shots':[],'cues':[]})
        write(root/'plan.json',stage)
        need(not out.exists(),'目标被占用')
        root.rename(out)
    print(out, '\n已建立独立项目。先处理拍法选择。见 references/director-check.md，填写 source/director.json 和 source/take.json。仅记录真实委托。批准小样不能制作整片。')
    print(json.dumps(photos,ensure_ascii=False))

def framing(a):
    """Suggest visible bounds on a flat pale plate. Never cut out or resample the original."""
    root=a.root.expanduser().resolve(strict=True)
    proof=read(inside(root,'input/proof.json'))
    pics=proof['local_photos']
    manual={}
    req=a.subject_width
    need(req is None or 0<req<=32768,'主体目标宽度请输入正像素值，最大 32768')
    for idx,x0,y0,x1,y1 in a.box or []:
        need(1<=idx<=len(pics) and idx not in manual,'手选图号从 1 开始且同图不重复')
        manual[idx]=(x0,y0,x1,y1)
    def guess(pixel,w,h):
        # Only suggest a proxy for a high-contrast silhouette with visibly plain margins.
        if min(w,h)<40:return None,'预览太小，请看原图',None
        n=max(1,min(w,h)//72)
        around=[(x,y) for y in range(0,h,max(1,h//75)) for x in (0,n,w-n-1,w-1)]
        around+=[(x,y) for x in range(0,w,max(1,w//75)) for y in (0,n,h-n-1,h-1)]
        corners=[pixel[(y*w+x)*3:(y*w+x)*3+3] for x,y in around]
        bg=[sorted(row[k] for row in corners)[len(corners)//2] for k in range(3)]
        if min(bg)<213 or max(bg)-min(bg)>21 or sum(max(abs(row[k]-bg[k]) for k in range(3))>12 for row in corners)>len(around)*.007:
            return None,'底色复杂、物体贴边或无可靠留白，请手选',None
        cols=[0]*w;rows=[0]*h;core_x=[0]*w;core_y=[0]*h
        r,g,b=bg
        for y in range(h):
            offset=y*w*3
            for x in range(w):
                j=offset+x*3
                v=max(abs(pixel[j]-r),abs(pixel[j+1]-g),abs(pixel[j+2]-b))
                if v>=27:cols[x]+=1;rows[y]+=1
                if v>=60:core_x[x]+=1;core_y[y]+=1
        def span(xx,yy):
            X=[k for k,n in enumerate(xx) if n>=max(2,h//540)]
            Y=[k for k,n in enumerate(yy) if n>=max(2,w//540)]
            return (X[0],Y[0],X[-1]+1,Y[-1]+1) if X and Y else None
        box=span(cols,rows)
        strong=span(core_x,core_y)
        if not box or not strong:return None,'主体对比不足或纯色，请手选',None
        bw,bh=box[2]-box[0],box[3]-box[1]
        if min(box[0],box[1],w-box[2],h-box[3])<n or min(bw,bh)<7:
            return None,'可能截边或细节过小，请手选',None
        if any(abs(u-v)>max(4,dim*.12) for u,v,dim in zip(box,strong,(bw,bh,bw,bh))):
            return None,'弱轮廓或阴影改变了范围，请手选',None
        return box,'平底图的可见色差范围，须目视确认',strong
    images=[];seen={}
    for i,item in enumerate(pics,1):
        raw=inside(root,item['file'])
        preview=inside(root,item['view'])
        need(raw.is_file() and digest(raw)==item['sha256'],'原片校验值已变，先核实来源')
        w,h=pixels(preview)
        need([w,h]==item['view_pixels'] and 1<=w<=4096 and 1<=h<=4096,'预览尺寸与记录不符或超限')
        if item.get('view_sha256'):need(digest(preview)==item['view_sha256'],'预览内容已变，需重新导入')
        if i in manual:
            bounds=manual[i];reason='手选范围';strong=None
            x0,y0,x1,y1=bounds
            need(0<=x0<x1<=w and 0<=y0<y1<=h,'手选矩形须在已转正预览内，右下端不含')
        else:
            rgb=call(['ffmpeg','-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',preview,
                      '-map','0:v:0','-vf','format=rgb24','-frames:v','1','-f','rawvideo','-'])
            need(len(rgb)==w*h*3,'预览方向或尺寸需要复核')
            bounds,reason,strong=guess(rgb,w,h)
        full=None
        if item.get('full'):
            f=inside(root,item['full']);full=pixels(f)
            need(full==item['full_pixels'],'转正全图尺寸不符')
            if item.get('full_sha256'):need(digest(f)==item['full_sha256'],'转正全图内容已变')
        elif raw.suffix.lower() not in HEIF:
            full=pixels(raw)
        if full:
            if abs(full[0]/full[1]-w/h)>abs(full[1]/full[0]-w/h):full=full[::-1]
            if abs(full[0]*h-full[1]*w)>3.5*max(full):full=None
        row=dict(photo=i,source=item['file'],source_sha256=item['sha256'],preview=item['view'],
            preview_px=[w,h],full_px=full,box_xyxy=bounds,core_xyxy=strong,assessment=reason)
        if item['sha256'] in seen:row['same_file_as']=seen[item['sha256']]
        else:seen[item['sha256']]=i
        if bounds and full:
            x0,y0,x1,y1=bounds
            est=[round(full[0]*(x1-x0)/w),round(full[1]*(y1-y0)/h)]
            row['visible_px_estimate']=est
            if req:row['scale_to_requested_width']=round(req/max(1,est[0]),3)
        images.append(row)
    print(json.dumps(dict(images=images,subject_width=req,guide='范围按转正预览计，右下端不含。估计包含阴影、道具或字标，不能替代看原图或分辨真实清晰度。每图先看活动件和遮挡，再决定是不是同一个动作。'),ensure_ascii=False,indent=2))

def plan(root):
    obj=read(root/'plan.json')
    for key in ('width','height','fps','frames'):
        need(type(obj.get(key)) is int and obj[key]>0, key+' 应为正整数')
    need(obj['fps']<=120 and max(obj['width'],obj['height'])<=8192 and obj['width']%2==obj['height']%2==0,'画幅或帧率异常')
    need(isinstance(obj.get('product'),str) and obj['product'].strip(),'填入产品可核实的名称')
    pos=0
    need(isinstance(obj.get('shots'),list) and obj['shots'],'缺少镜头')
    for i,shot in enumerate(obj['shots'],1):
        need(type(shot['start']) is int and shot['start']==pos and type(shot['end']) is int and shot['end']>pos,
             f'第 {i} 镜应从 {pos} 开始且时长为正，使用左闭右开区间')
        for key in ('action','camera','sound'):
            need(isinstance(shot.get(key),str) and shot[key].strip(),f'第 {i} 镜缺少 '+key)
        pos=shot['end']
    if 'physical_takes' in obj:
        value=obj['physical_takes']
        need(type(value) is int and 1<=value<=len(obj['shots']),'physical_takes 应为不大于段数的正整数')
    need(pos==obj['frames'], f'镜头覆盖到 {pos}，目标 {obj["frames"]}')
    need(type(obj.get('silent',False)) is bool,'silent 必须为布尔值')
    need(isinstance(obj.get('cues',[]),list),'cues 必须为数组')
    for c in obj.get('cues',[]):
        need(type(c['frame']) is int and 0<=c['frame']<pos and isinstance(c['event'],str) and c['event'].strip(),'检查事件帧和名称')
        need(type(c.get('sync',False)) is bool and not (obj.get('silent') and c.get('sync')),'静音片不能标注有声同步事件')
    return obj

def norm(z):
    need(isinstance(z,str),'请把品类、片名、意象写成文字')
    return ''.join(unicodedata.normalize('NFKC',z).casefold().split())

def motifs(record):
    need(isinstance(record,dict),'意象检查需要 JSON 对象')
    raw=record.get('motifs',[])
    need(isinstance(raw,list) and len(raw)<=10 and all(isinstance(tag,str) and 0<len(tag.strip())<=28 for tag in raw),
         'motifs 只放 1 至 10 个简短的意象词，无需时可省略')
    return {norm(z) for z in raw}

def playback_info(f):
    from fractions import Fraction
    need(f.is_file(), '找不到本地影片 '+f.name)
    meta=json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file','-count_frames','-show_streams','-of','json',f],True))
    vs=[x for x in meta['streams'] if x['codec_type']=='video' and not x.get('disposition',{}).get('attached_pic')]
    need(len(vs)==1,'只接受一条主画面的本地粗剪')
    v=vs[0]
    need(v.get('avg_frame_rate') not in (None,'0/0') and str(v.get('nb_read_frames','')).isdigit(),'无法确定实际帧率或帧数')
    fps=Fraction(v['avg_frame_rate']);rat=Fraction(v.get('r_frame_rate','0/1'))
    need(fps>0 and abs(fps-rat)<.001,f'请先导出恒定帧率的试片 {f.name} 读取结果 {fps} / {rat}')
    need(not any(x.get('rotation',0) for x in v.get('side_data_list',[])), '请先把旋转信息烘焙到粗剪画面')
    need(v.get('sample_aspect_ratio','1:1') in ('1:1','N/A','0:1'),'请先转为方形像素')
    return dict(n=int(v['nb_read_frames']),fps=str(fps),w=v['width'],h=v['height'],
                audio=any(s['codec_type']=='audio' for s in meta['streams']))

def stills_page(folder,info):
    """Single offline viewer. Only blind labels, ordinal positions and display dimensions go into its source."""
    labels=info['order'][0];size=info['thumbnail']
    need(2<=len(labels)<=6 and len(labels)==len(set(labels)) and all(len(x)==1 and 'A'<=x<='Z' for x in labels),'检查匿名编号')
    need(len(size)==2 and all(isinstance(v,int) and v>0 for v in size) and 1<=len(info['at'])<=8,'检查放映帧数与尺寸')
    value=json.dumps(dict(labels=labels,frames=len(info['at']),size=size),separators=(',',':'))
    tpl=Path(__file__).resolve().with_name('stills.html').read_text(encoding='utf8')
    tag='id="setup">{}</script>'
    need(tpl.count(tag)==1,'找不到试镜模板入口')
    with (folder/'index.html').open('x', encoding='utf8') as f:f.write(tpl.replace(tag,'id="setup">'+value+'</script>'))

def stills(a):
    """A blind first-look test of several RGB PNG sequences. No changes to the original frames."""
    import itertools, secrets, struct
    root=a.root.expanduser().resolve(strict=True)
    dest=inside(root,a.folder)
    need(not dest.exists(),'试映目录已存在，请换新目录')
    sources=[inside(root,x) for x in a.sources]
    need(2<=len(sources)<=6 and len(set(sources))==len(sources),'请给出 2 至 6 个不同的帧目录')
    need(all(p.is_dir() and not dest.is_relative_to(p) for p in sources),'试映目录须与已有底片目录分开')
    ns=a.at
    need(1<=len(ns)<=8 and len(set(ns))==len(ns) and min(ns)>=0,'按观看顺序给 1 至 8 个不重复的非负帧号')
    need(96<=a.width<=1080,'试看宽度为 96 至 1080 像素')
    def loadpng(p):
        need(p.is_file() and not p.is_symlink(),'缺少试镜帧或意外文件链接 '+p.name)
        with p.open('rb') as f:b=f.read(26)
        need(len(b)==26 and b[:16]==b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' and b[24:]==b'\x08\x02','请使用已经合成的不透明 8 位 RGB PNG')
        w,h=struct.unpack('>II',b[16:24])
        need(0<w<=16384 and 0<h<=16384 and w*h<=40000000,'帧尺寸异常')
        return w,h
    def raw(p,filters='format=rgb24'):
        return call(['ffmpeg','-v','error','-xerror','-nostdin','-threads','1','-filter_threads','1','-protocol_whitelist','file',
                     '-noautorotate','-f','image2pipe','-c:v','png','-i',p,'-map','0:v:0','-frames:v','1',
                     '-vf',filters,'-pix_fmt','rgb24','-f','rawvideo','-'])
    def encode(buf,size,out):
        # Only pixel data crosses this boundary. Renderer metadata, project names and EXIF stay private.
        cmd=['ffmpeg','-v','error','-nostdin','-n','-f','rawvideo','-pixel_format','rgb24','-video_size','%dx%d'%size,
             '-i','pipe:0','-map','0:v:0','-map_metadata','-1','-frames:v','1','-threads','1','-c:v','png','-update','1',str(out)]
        res=subprocess.run(cmd,input=buf,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        need(res.returncode==0 and loadpng(out)==size and raw(out)==buf,'复核失败，试镜图像素有变化')
    labels=list('ABCDEFGHJKLMNPQRSTUVWXYZ')
    rng=secrets.SystemRandom()
    chosen=sorted(rng.sample(labels,len(sources)))
    order=chosen.copy();rng.shuffle(order);rng.shuffle(sources)
    first=inside(root,sources[0]/('%04d.png'%ns[0]))
    w,h=loadpng(first)
    fw=min(a.width,w);fh=max(1,round(h*fw/w))
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='stills-') as td:
        tmp=Path(td)/'reel';small=tmp/'01';full=tmp/'02'
        small.mkdir(parents=True);full.mkdir()
        table={};proxy={}
        for tag,src in zip(chosen,sources):
            same=full/tag;same.mkdir()
            records=[]
            for pos,k in enumerate(ns,1):
                ref=inside(root,src/('%04d.png'%k))
                need(loadpng(ref)==(w,h),'各份试镜帧需要相同的画面尺寸')
                buf=raw(ref)
                need(len(buf)==w*h*3,'底片解码不完整')
                dst=same/('%02d.png'%pos)
                encode(buf,(w,h),dst)
                records.append(dict(frame=k,sha256=digest(ref),pixels=hashlib.sha256(buf).hexdigest(),copy=digest(dst)))
                if pos==1:
                    cell=raw(dst,'scale=%d:%d:flags=lanczos,format=rgb24'%(fw,fh))
                    preview=small/(tag+'.png');encode(cell,(fw,fh),preview)
                    proxy[tag]=cell
            table[tag]=dict(source=src.relative_to(root).as_posix(),stills=records,first=digest(small/(tag+'.png')))
        pairs=[]
        for x,y in itertools.combinations(chosen,2):
            changed=[i['frame'] for i,j in zip(table[x]['stills'],table[y]['stills']) if i['pixels']!=j['pixels']]
            need(changed,'候选在所给全部时刻像素相同，请核对试镜')
            delta=[abs(i-j) for i,j in zip(proxy[x],proxy[y])]
            pairs.append(dict(pair=[x,y],changed=changed,first_peak=max(delta),first_mae=round(sum(delta)/len(delta),6)))
        info=dict(original=[w,h],thumbnail=[fw,fh],at=ns,order=[order,order[::-1]],candidates=table,pairs=pairs)
        write(tmp/'key.json',info)
        stills_page(tmp,info)
        need(not dest.exists() and not dest.is_symlink(),'目标目录已存在')
        tmp.rename(dest)
    print(json.dumps(dict(order=info['order'],first='01',full='02',first_identical=[t['pair'] for t in pairs if not t['first_peak']]),ensure_ascii=False))

def audition(a):
    """Put matched low-res pickup variants into a cut to compare acting, not encodes.
    Only make disposable workprints. A single spool on disk avoids retaining a film in RAM."""
    import itertools,math,secrets,struct
    from fractions import Fraction
    root=a.root.expanduser().resolve(strict=True)
    dest=inside(root,a.folder);movie=inside(root,a.movie)
    need(not dest.exists(),'试映目录已存在，请换新目录')
    dirs=[inside(root,p) for p in a.sources]
    need(2<=len(dirs)<=6 and len(set(dirs))==len(dirs),'每组需要 2 至 6 个不同的补拍目录，含同设置对照')
    need(all(p.is_dir() and not dest.is_relative_to(p) for p in dirs),'试映与补拍目录分开')
    meta=playback_info(movie);n=meta['n'];fps=Fraction(meta['fps'])
    need(0<n and n<=100000,'请先拆成要比较的广告片段')
    need(96<=a.width<=min(meta['w'],1080) and not a.width%2,'试映宽度须为不大于原片的偶数，限 96 到 1080')
    w=a.width;h=2*round(w*meta['h']/meta['w']/2)
    need(2<=h<=4096,'试映高度异常')
    stride=w*h*3//2
    sha=digest(movie);srcmap=list(range(n))
    if a.recut:
        rec=read(inside(root,a.recut))
        need(rec.get('movie_sha256')==sha,'重剪表不属于这份片')
        table=rec['selected'];srcmap=[v['original'] for v in table]
        need([v['frame'] for v in table]==list(range(n)) and all(type(k)==int and k>=0 for k in srcmap) and
             all(k<j for k,j in zip(srcmap,srcmap[1:])),'重剪表须对应每个成片帧且原帧严格递增')
    else:
        need(a.film_numbers,'请注明用成片编号，或提供 --recut 还原底片编号')
    slots=[];end=0
    for start,stop in a.span:
        need(end<=start<stop<=n,'试验区间按序、不交叠、在片长内，止帧不含')
        slots+=list(range(start,stop));end=stop
    need(len(slots)<n,'请保留一段原镜头作上下文。比较整片可直接用 screen 与 compare')
    chosen=set(slots);srcidx=[srcmap[k] for k in slots]
    ff=['ffmpeg','-nostdin','-hide_banner','-v','error','-xerror','-n','-threads','2','-filter_threads','2']
    info=json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file','-show_streams','-of','json',movie],True))
    sounds=[x for x in info['streams'] if x['codec_type']=='audio']
    need(not sounds or (len(sounds)==1 and sounds[0]['codec_name']=='aac'),'请先合成单条 AAC 混音，或用无音轨的片子')
    toc=json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file','-select_streams','v:0',
                   '-show_entries','frame=best_effort_timestamp_time','-of','json',movie],True))['frames']
    need(len(toc)==n and all(abs(float(x['best_effort_timestamp_time'])*float(fps)-i)<.05 for i,x in enumerate(toc)),
         '需要零点开始、每帧等长的正向影片')
    if sounds:
        track=sounds[0]
        need(abs(float(track.get('start_time',0)))<.002 and abs(float(track['duration'])-n/float(fps))<max(.045,1/float(fps)),'轨道起点或长度不同，请先对齐混音')
    def pcm(f):
        if not sounds:return None
        return call(ff+['-protocol_whitelist','file','-i',f,'-map','0:a:0','-ar','48000','-ac','2','-c:a','pcm_s16le','-f','hash','-hash','sha256','-'],True).strip()
    audio=pcm(movie)
    def frame_hashes(f):
        txt=call(ff+['-protocol_whitelist','file','-i',f,'-map','0:v:0','-pix_fmt','yuv420p','-fps_mode','passthrough',
                     '-f','framehash','-hash','sha256','-'],True)
        values=[r.split(',')[-1].strip() for r in txt.splitlines() if r and not r.startswith('#')]
        need(len(values)==n,'试映副本解码帧数变化')
        return values
    size=None;records={}
    rng=secrets.SystemRandom()
    labels=sorted(rng.sample(list('ABCDEFGHJKLMNPQRSTUVWXYZ'),len(dirs)));rng.shuffle(dirs)
    order=labels.copy();rng.shuffle(order)
    settings=[]
    for label,folder in zip(labels,dirs):
        rec={'source':folder.relative_to(root).as_posix(),'images':[]}
        records[label]=rec
        stamp=inside(root,folder/'render.json')
        if stamp.exists():
            render=read(stamp)
            rec['render']=render
            settings.append([render[k] for k in ('width','height','plan_sha256','scale','samples','engine','device','script_sha256','version')])
        for k in srcidx:
            p=inside(root,folder/(str(k).zfill(4)+'.png'))
            need(p.is_file(),'缺少补拍帧 '+p.name)
            with p.open('rb') as f:head=f.read(26)
            need(len(head)==26 and head[:16]==b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' and head[24:]==b'\x08\x02','请用不透明 8 位 RGB PNG')
            dims=struct.unpack('>II',head[16:24])
            size=size or dims
            need(dims==size and w<=size[0]<=16384 and 0<size[1]<=16384 and math.prod(size)<=40000000,'补拍帧须同尺寸且不小于试映宽度')
            need(abs(size[1]-size[0]*meta['h']/meta['w'])<=max(2,meta['h']/meta['w']+1),'补拍与原片宽高比例不符')
            rec['images'].append(digest(p))
    need(not settings or (len(settings)==len(dirs) and all(v==settings[0] for v in settings) and tuple(settings[0][:2])==size),'各候选的渲染规格与时间表需要相同')
    report={'movie':movie.relative_to(root).as_posix(),'sha256':sha,'spans':a.span,'film':slots,'numbers':srcidx,
            'original_size':size,'preview':[w,h],'frames':n,'fps':str(fps),'original_pcm':audio,
            'order':[order,order[::-1]],'candidates':records,'pairs':[],
            'purpose':'只用于判断画面与原声配合。未重新制作字卡，替换镜头内若有原字幕会随画面一起换掉。'}
    decoded={}
    dest.parent.mkdir(exist_ok=True,parents=True)
    need(shutil.disk_usage(dest.parent).free>stride*(n+len(slots))*2+16000000,'当前没有足够的试映临时空间')
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='audition-') as temp:
        td=Path(temp);show=td/'projection';show.mkdir();spool=td/'base.yuv'
        convert=['-map','0:v:0','-vf',f'scale={w}:{h}:flags=lanczos:out_color_matrix=bt709,format=yuv420p',
                 '-fps_mode','passthrough','-threads','1','-f','rawvideo']
        call(ff+['-protocol_whitelist','file','-i',movie]+convert+[spool])
        need(spool.stat().st_size==n*stride,'原片解码帧数变化')
        for label,folder in zip(labels,dirs):
            raw=td/(label+'.yuv');target=show/(label+'.mp4')
            with tempfile.TemporaryFile(dir=td) as log:
                with subprocess.Popen(ff+['-f','image2pipe','-c:v','png','-i','pipe:0']+convert+[str(raw)],
                                      stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log) as proc:
                    try:
                        with proc.stdin as stream:
                            for i,k in enumerate(srcidx):
                                f=inside(root,folder/f'{k:04d}.png')
                                data=f.read_bytes()
                                need(hashlib.sha256(data).hexdigest()==records[label]['images'][i],'输入在试映时发生变化')
                                stream.write(data)
                    except BrokenPipeError:pass
                    code=proc.wait()
                log.seek(0)
                need(code==0 and raw.is_file() and raw.stat().st_size==stride*len(slots),'补拍解码失败 '+log.read(500).decode('utf8','replace'))
            with spool.open('r+b') as video,raw.open('rb') as buf:
                for k in slots:
                    video.seek(k*stride);video.write(buf.read(stride))
            raw.unlink()
            cmd=ff+['-f','rawvideo','-pixel_format','yuv420p','-video_size',f'{w}x{h}','-framerate',str(fps),
                    '-i',spool,'-protocol_whitelist','file','-i',movie,'-map','0:v:0']
            if sounds:cmd+=['-map','1:a:0','-c:a','copy','-metadata:s:a:0','handler_name=SoundHandler']
            # Independent pictures at a constant quantizer. Compare every decoded frame outside the replacement.
            call(cmd+['-map_metadata','-1','-map_chapters','-1','-c:v','libx264','-preset','fast','-qp','15','-g','1',
                    '-threads','2','-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
                    '-movflags','+faststart',target])
            check=playback_info(target)
            need(check==dict(meta,w=w,h=h) and pcm(target)==audio,'试映的帧率、形状或原声有变')
            records[label]['sha256']=digest(target);decoded[label]=frame_hashes(target)
        for x,y in itertools.combinations(labels,2):
            changed=[k for k,(u,v) in enumerate(zip(decoded[x],decoded[y])) if u!=v]
            need(changed,'存在两份完全相同的试映画面')
            need(set(changed)<=chosen,'发现对照区间外的画面改变')
            report['pairs'].append({'labels':[x,y],'changed':changed})
        need(digest(movie)==sha,'原片在试映中改变')
        write(show/'key.json',report)
        need(not dest.exists(),'输出已经存在')
        show.rename(dest)
    print(json.dumps({'order':report['order'],'frames':n,'changed_pairs':len(report['pairs']),'unchanged_audio':bool(audio),
                      'between_inserts':untested(a.span,a.span[0][0],a.span[-1][1])},ensure_ascii=False))

def untested(spans,start,stop):
    """Return intervals still supplied by the old movie, expressed in viewing frames."""
    gaps=[];at=start
    for i,j in spans:
        if j<=at:continue
        if i>=stop:break
        if at<i:gaps.append([at,i])
        at=max(at,j)
    if at<stop:gaps.append([at,stop])
    return gaps

def trace_coverage(a):
    """Check a visual change against the frames between inserts. Use only shot labels in the reading desk."""
    from fractions import Fraction
    from urllib.parse import quote
    import os
    root=a.root.expanduser().resolve(strict=True)
    desk=inside(root,a.screening);dest=inside(root,a.folder)
    need(not dest.exists() and not dest.is_relative_to(desk),'复查请用试映目录外的新位置')
    key=inside(root,desk/'key.json')
    original=digest(key);doc=read(key);n=doc['frames'];spans=doc['spans']
    need(type(n) is int and 1<=n<=100000 and isinstance(spans,list) and spans,'请提供有效的 audition 试映表')
    lo,hi=a.track
    need(0<=lo<hi<=n,'追踪区间超出成片，止帧不含')
    last=0
    for z in spans:
        need(type(z) is list and len(z)==2 and all(type(x) is int for x in z) and last<=z[0]<z[1]<=n,'试映表区间异常')
        last=z[1]
    slots=[j for l,h in spans for j in range(l,h)]
    need(all(type(x) is int for x in doc['film']) and doc['film']==slots,'试映表与替换帧不符')
    src=inside(root,Path(doc['movie']))
    need(digest(src)==doc['sha256'],'原片与试映表不符')
    missing=untested(spans,lo,hi)
    chosen=doc['candidates']
    need(type(chosen) is dict and 2<=len(chosen)<=6 and all(len(k)==1 and k in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' for k in chosen),'试映代号异常')
    need(len(missing)<=32,'未换区间过多，分段追踪')
    sub=[];sample=set();rows={}
    for first,stop in missing:
        # The previous intervention, both edges and the middle of the retained interval, the next intervention.
        positions=sorted({i for i in (first-1,first,(first+stop-1)//2,stop-1,stop) if lo<=i<hi})
        sub.append(dict(start=first,stop=stop,inspect=positions))
        sample.update(positions)
    sample=sorted(sample)
    imgs=[];nav=[]
    for code,rec in sorted(chosen.items()):
        fn=inside(root,desk/(code+'.mp4'))
        need(digest(fn)==rec['sha256'],'试映文件与放映表不符')
        meta=playback_info(fn)
        need(meta['n']==n and meta['fps']==doc['fps'] and [meta['w'],meta['h']]==doc['preview'],'试映规格、帧数或帧率不同')
        rows[code]=dict(sha256=rec['sha256'],pictures={})
        nav.append('<a href="'+quote(os.path.relpath(fn,dest),safe='/')+'">播放 '+code+' ↗</a>')
    dest.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='track-') as td:
        out=Path(td)/'view';out.mkdir()
        for code in rows:
            if not sample:break
            fn=inside(root,desk/(code+'.mp4'))
            sel='+'.join('eq(n\\,%d)'%k for k in sample)
            call(['ffmpeg','-v','error','-nostdin','-xerror','-n','-protocol_whitelist','file','-i',fn,'-map','0:V:0',
                  '-vf','select='+sel+',format=rgb24','-fps_mode','passthrough','-threads','1','-start_number','0',
                  '-frames:v',len(sample),'-compression_level','2',out/(code+'-%03d.png')])
            for j,k in enumerate(sample):
                pic=out/(code+'-%03d.png'%j)
                rows[code]['pictures'][str(k)]={'path':pic.name,'sha256':digest(pic)}
            need(digest(fn)==rows[code]['sha256'],'试映文件在解码时改变')
        fps=Fraction(doc['fps'])
        for g in sub:
            ix,jx=g['start'],g['stop']
            html=f'<section><h2>第 {ix}–{jx-1} 帧　<small>{float(ix/fps):.2f}–{float(jx/fps):.2f} 秒</small></h2>'
            for code,row in rows.items():
                html+=f'<div class="line"><b>{code}</b>'
                for k in g['inspect']:
                    pic=row['pictures'][str(k)]['path']
                    css='old' if ix<=k<jx else 'new'
                    note='沿用' if css=='old' else '替换'
                    html+=f'<a class="{css}" href="{pic}"><img loading="lazy" alt="{code} 第 {k} 帧" src="{pic}"><span>{note} {k}</span></a>'
                html+='</div>'
            imgs.append(html+'</section>')
        text='琥珀色标出的画面仍取自先前剪辑。看前后两个蓝色位置，再看中间。若同一道具在场，核对形状、位置和材质是否连得上。' if sub else '这个区间已全部替换。还要在画面上核对是否同一物件，包含景深外和反光里的部分。'
        html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>换镜头时，东西跟过来了吗？</title>
<style>
*{box-sizing:border-box}body{background:#f7f6f0;color:#1b2024;font:16px/1.62 system-ui,sans-serif;margin:auto;padding:4vmin;max-width:1000px}
h1{font-size:clamp(24px,4vw,40px);line-height:1.3}h2{font-size:18px}small{font-weight:400;color:#545c59}
a{color:#153da8}nav{display:flex;gap:18px;flex-wrap:wrap}section{border-top:1px solid #ccc;margin:26px 0}
.line{display:grid;grid-template-columns:18px repeat(5,minmax(0,1fr));align-items:center;gap:6px;margin:12px 0}
.line a{text-decoration:none;min-width:0;text-align:center;background:#e4ecfc;border-top:3px solid #174bc5}
img{display:block;width:100%;height:auto}.old{background:#ffebc2!important;border-color:#b65b07!important;color:#692e02}
span{display:block;font-size:clamp(11px,1.5vw,14px);padding:4px 0;overflow-wrap:anywhere}
@media(max-width:560px){.line{grid-template-columns:14px repeat(5,minmax(0,1fr));gap:2px} body{padding:12px}p{font-size:14px}}
</style><body><main><h1>换镜头时，东西跟过来了吗？</h1>'''
        html+=f'<p>追踪第 {lo}–{hi-1} 帧，沿用 {len(sub)} 段。{text}</p><p>点缩图打开原帧。这里只取样，看片请用下方原试映副本。</p><nav>'+''.join(nav)+'</nav>'+''.join(imgs)+'</main></body></html>'
        (out/'index.html').write_text(html,encoding='utf8')
        write(out/'coverage.json',dict(track=a.track,intervals=sub,frames=n,sampled=sample,table_sha256=original,candidates=rows))
        need(digest(key)==original and digest(src)==doc['sha256'],'来源在复查过程中改变')
        need(not dest.exists(),'复查页面已存在')
        out.rename(dest)
    print(json.dumps(dict(still_from_prior_cut=missing,sampled=sample,page=str(dest/'index.html')),ensure_ascii=False))

def adjacent_changes(frames,start):
    """List candidate transitions to inspect, without treating intentional cuts as errors."""
    from statistics import median
    scores=[0.0 if a==b else sum(abs(i-j) for i,j in zip(a,b))/len(a) for a,b in zip(frames,frames[1:])]
    def peak(i):
        neighbours=scores[max(0,i-4):i]+scores[i+1:i+5]
        context=median(neighbours) if neighbours else None
        return dict(before=start+i,after=start+i+1,rgb_mae=round(scores[i],6),
                    nearby_median=None if context is None else round(context,6))
    positive=[i for i,n in enumerate(scores) if n>0]
    high=sorted(positive,key=lambda i:-scores[i])[:3]
    strongest=[peak(i) for i in high]
    return dict(first_after=start+1,changes=[round(x,6) for x in scores],strongest=strongest)

def compare_prints(a):
    """Compare a matching action in the actual viewing copies, including each pair of alternatives."""
    import itertools
    root=a.root.expanduser().resolve(strict=True)
    files=[inside(root,x) for x in a.movies]
    need((1 if a.steps else 2)<=len(files)<=6,'每次比较 2 至 6 份试映文件，--steps 也可以只查 1 份')
    start,end=a.frames
    need(0<=start<end and end-start<=600,'请给出 1 至 600 帧的动作区间，止帧不含')
    if a.steps:need(end-start>=2,'相邻帧检查至少要两帧')
    info=[playback_info(x) for x in files]
    q=info[0]
    need(all(k['fps']==q['fps'] and (k['w'],k['h'])==(q['w'],q['h']) for k in info),'先把候选片导出为相同尺寸、相同帧率')
    need(all(k['n']>=end for k in info),'动作区间超出片长')
    x,y,w,h=a.box or [0,0,q['w'],q['h']]
    need(0<=x<x+w<=q['w'] and 0<=y<y+h<=q['h'],'取景范围越界')
    # Three channels retain isoluminant colour changes. This intentionally stays a small proxy.
    u=max(1,round(96*w/max(w,h)));v=max(1,round(96*h/max(w,h)))
    vf=f'trim=start_frame={start}:end_frame={end},format=rgb24,crop={w}:{h}:{x}:{y}:exact=1,scale={u}:{v}:flags=area,format=rgb24'
    sources=[];cells=[]
    for path,meta in zip(files,info):
        ff=['ffmpeg','-v','error','-xerror','-nostdin','-protocol_whitelist','file','-threads','1','-filter_threads','1','-i',path]
        raw=call(ff+['-map','0:V:0','-vf',vf,'-fps_mode','passthrough','-f','rawvideo','-'])
        stride=3*u*v
        need(len(raw)==stride*(end-start),'未能完整读取所选画面')
        signature=None
        if meta['audio']:
            signature=call(ff+['-map','0:a:0','-ac','2','-ar','48000','-c:a','pcm_s16le','-hash','sha256','-f','hash','-'],True).strip()
        cells.append([raw[i:i+stride] for i in range(0,len(raw),stride)])
        sources.append({'file':str(path.relative_to(root)),'sha256':digest(path),'window_rgb':hashlib.sha256(raw).hexdigest(),
                        'full_audio_pcm48k_stereo':signature,'frames':meta['n']})
        if a.steps:sources[-1]['steps']=adjacent_changes(cells[-1],start)
    pairs=[]
    for left,right in itertools.combinations(range(len(files)),2):
        scores=[];hot=[];changed=[]
        for n,(A,B) in enumerate(zip(cells[left],cells[right]),start):
            if A==B:
                scores.append(0.);hot.append(0.);continue
            diff=[abs(i-j) for i,j in zip(A,B)]
            scores.append(sum(diff)/stride)
            hot.append(sum(k>=12 for k in diff)/stride)
            changed.append(n)
        pk=max(scores)
        i,j=sources[left],sources[right]
        tag='相同缩图' if not changed else ('微小差异' if pk<.75 and max(hot)<.005 else '存在差异')
        pairs.append({'files':[i['file'],j['file']],'picture':tag,'frames_changed':len(changed),'max_rgb_mae':round(pk,6),
                      'strong_channel_fraction':round(max(hot),6),'peak_frame':start+scores.index(pk) if changed else None,
                      'same_full_pcm':i['full_audio_pcm48k_stereo']==j['full_audio_pcm48k_stereo'] if i['full_audio_pcm48k_stereo'] or j['full_audio_pcm48k_stereo'] else None})
    print(json.dumps({'frames':[start,end],'fps':q['fps'],'crop_xywh':[x,y,w,h],'preview_wh':[u,v],'sources':sources,'pairs':pairs,
                     'scope':'画面只比较所选区间的 RGB 缩图，声音是全片首轨的统一双声道样本。相邻帧差异会受剪辑、闪光等影响，复看原片判断动作。'},ensure_ascii=False,indent=2))

EXAMPLES=('five-more','perfume','snow','sauce','cookie')

BOARD='''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>双片试映</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#151717;color:#f3efe7;font:16px/1.55 system-ui,sans-serif;text-align:center}main{width:min(94vw,760px);margin:auto;padding:2.4vh 0}
header{display:flex;align-items:center;gap:.5em;justify-content:space-between;padding:0 .25rem}
nav{display:flex;flex-wrap:wrap;gap:.25rem;justify-content:center}
button{color:#d1d2ce;font:inherit;border:1px solid #555b5b;background:none;border-radius:.42rem;padding:.47em .82em;cursor:pointer;min-height:44px}
button:hover:not([aria-pressed=true]){border-color:#f9f7f4}
button:focus-visible{outline:2px solid #ebc485;outline-offset:2px}
[aria-pressed=true]{color:#161918;background:#f3efe7;border-color:#f3efe7}
#tracks button{min-width:3rem;font-weight:700}#mode{font-size:.875rem}#mode button{border-color:transparent}
#mode [aria-pressed=true]{background:#363d3d;color:#ffdfaa;border-color:transparent}
section{position:relative;margin:1rem 0;background:#090a0a;height:min(69vh,1020px);border-radius:.48rem;overflow:hidden;display:grid;align-items:center;justify-items:center}
video{width:100%;height:100%;object-fit:contain;position:absolute;inset:0}audio{width:min(90%,400px);display:block;margin:2rem auto 0}
#ear{width:100%;padding:0 1rem}#ear b{font-size:1.3rem;font-weight:500}#ear p{color:#b7b8b7;margin:.75rem auto 0}
h1{font-size:1.05rem;font-weight:500;letter-spacing:.06em;margin:.2rem auto}
p{color:#bbbebc;font-size:.94rem;margin:.25rem auto}a{color:inherit}[hidden]{display:none!important}
@media(max-width:390px){header{justify-content:center;gap:.4em}button{padding:.44em .57em}#tracks button{min-width:2.55rem}}
@media(max-width:335px){header{flex-wrap:wrap}section{height:57vh}}
@media(max-height:570px){section{height:58vh;margin:.45rem auto}}
</style>
<main>
<header>
<nav aria-label="选择影片" id="tracks"><button aria-pressed="true">A</button><button aria-pressed="false">B</button></nav>
<nav aria-label="播放方式" id="mode" __DISABLED__><button aria-pressed="true">声画</button><button aria-pressed="false">只听</button><button aria-pressed="false">静音</button></nav>
</header>
<section>
<video src="A.mp4" playsinline controls preload="none" aria-label="影片"></video>
<div id="ear" hidden><b>先听，画面暂时藏起来。</b><p>哪一声最清楚？像什么？</p><audio controls preload="none" aria-label="声轨"></audio></div>
</section>
<h1 id="ask">先各看一遍，再说你想留下哪支。</h1>
<p id="detail" aria-live="polite">两支都留或都不留也可以。哪一刻改变了你的想法？</p>
<noscript><a href="A.mp4">播放 A</a>　<a href="B.mp4">播放 B</a></noscript>
</main>
<script>
const find=s=>document.querySelector(s),v=find('video'),a=find('audio'),ear=find('#ear'),ask=find('#ask'),detail=find('#detail')
const visualOnly=find('#mode').hidden
let take='A', mode=visualOnly?2:0
function promptFor(){
 ask.textContent=['先各看一遍，再说你想留下哪支。','哪段声音让你愿意听完？','哪一下最想接着看？'][mode]
 detail.textContent=visualOnly?'其中一支没有声轨。两支均为静音副本。':['两支都留或都不留也可以。哪一刻改变了你的想法？','先记下自己的感觉，再打开画面对照。','重新打开声音时，留意它多给了你什么。'][mode]
}
function replay(){
 const hear=mode===1,player=hear?a:v,other=hear?v:a
 v.pause()
 a.pause()
 other.removeAttribute('src')
 other.load()
 v.hidden=hear
 ear.hidden=!hear
 v.muted=mode===2
 player.src=take+'.mp4'
 promptFor()
 player.play().catch(err=>{if(err.name!=='AbortError')detail.textContent='请点播放器内的播放键。若仍无法播放，可用本机播放器打开同目录副本。'})
}
function wire(id,handler){
 const buttons=find(id).querySelectorAll('button')
 buttons.forEach((b,i)=>b.onclick=()=>{
  buttons.forEach(el=>el.setAttribute('aria-pressed',String(el===b)))
  handler(i)
  replay()
 })
}
wire('#tracks',i=>{take=i?'B':'A'})
wire('#mode',i=>{mode=i})
if(visualOnly){v.muted=true;promptFor()}
</script></html>'''

def screening(a):
    """Local, spoiler-free workprint. Paths stay in this project and frames are counted after decoding."""
    from fractions import Fraction
    import secrets
    import math
    root=a.root.expanduser().resolve(strict=True)
    bench=getattr(a,'cmd','')=='bench'
    ref_id=getattr(a,'example',None)
    data=[inside(root,a.movie)]
    if ref_id:
        assets=Path(__file__).resolve().parent.parent/'assets'
        need(bench and not assets.is_symlink() and ref_id in EXAMPLES, '只读本包观摩片')
        data.append(inside(assets,ref_id+'.mp4'))
    elif a.alternate:
        data.append(inside(root,a.alternate))
    target=inside(root,a.folder)
    if bench:
        work=inside(root,'work')
        need(work==root/'work' and target!=work and target.is_relative_to(work), '对看副本只能放在本机工程 work 子目录里')
    need(not target.exists(), '试映目录已存在。请更换名称，保留旧版本')
    need(160<=a.width<=1920 and a.width%2==0,'宽度需为 160 至 1920 的偶数')
    need(len(set(data))==len(data),'两个版本不能指向同一个文件')
    card_at=getattr(a,'card_at',None)
    def probe(p,copy=False):
        # A tagged default mix may not be the first track. Inspect decoded timestamps,
        # not just nominal FPS or container duration. Never retime the source in place.
        info=playback_info(p)
        def meta(*args):
            return json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file',*args,'-of','json',p],True))
        def times(index,fields):
            return meta('-select_streams',str(index),'-show_entries','frame='+fields).get('frames',[])
        def pts(frame):
            val=frame.get('best_effort_timestamp_time')
            need(val not in (None,'N/A'),'时间戳不明，保留原件并直接查原片')
            return float(val)
        streams=meta('-show_streams')['streams']
        track=next(x for x in streams if x['codec_type']=='video' and not x.get('disposition',{}).get('attached_pic'))
        vid=track['index']; vf=times(vid,'best_effort_timestamp_time')
        f=float(Fraction(info['fps'])); length=info['n']/f
        need(len(vf)==info['n'] and all(abs(pts(t)-i/f)<=.0015 for i,t in enumerate(vf)),
             '画面未从零开始或逐帧时间不均。不要重置起点，请按原时间线审原片')
        sounds=[x for x in streams if x['codec_type']=='audio']
        if len(sounds)>1:
            sounds=[x for x in sounds if x.get('disposition',{}).get('default')==1]
            need(len(sounds)==1,'多音轨且没有唯一默认混音。先核对实际播放轨道，按原时间线审原片')
        info.update(video_stream=vid,audio_stream=None,lead_silence_48k=0)
        if not sounds:return info
        track=sounds[0]
        af=times(track['index'],'best_effort_timestamp_time,nb_samples')
        rate=int(track.get('sample_rate',0))
        need(rate>0 and af,'音轨没有可核对的采样，请听原片')
        start=pts(af[0]); samples=0
        need(-.0015<=start<length,'声音在画面之外，请按原时间线听原片')
        for a1 in af:
            take=int(a1.get('nb_samples',0))
            need(take>0 and abs(pts(a1)-start-samples/rate)<=.0015,'音轨时间有跳跃，请按原时间线听原片')
            samples+=take
        # AAC frames include a small final packet pad. Never cut a real audio outro.
        pad=max(.002, max(int(x['nb_samples']) for x in af)/rate+.0015)
        if track.get('codec_name') in ('aac','mp3','opus','vorbis','ac3'):pad=min(.05,pad)
        else:pad=.002
        need(start+samples/rate<=length+pad,'原声晚于画面结束，不能安全截掉尾音，请审原片')
        if copy:
            need(abs(start)<=.0015 and abs(samples/rate-length)<=pad,'副本声画时长或起点不同，请审原片')
        info.update(audio_stream=track['index'],lead_silence_48k=max(0,round(48000*start)))
        return info
    def aligned(info,n):
        # Fill only time already silent on the source timeline. Bound every padding
        # operation, including a preview cut made before the first audible sample.
        count=round(48000*Fraction(n,1)/Fraction(info['fps']))
        delay=info['lead_silence_48k']
        return (f"asetpts=PTS-STARTPTS,aresample=48000,adelay={delay}S:all=1,"
                f"apad=whole_len={count},atrim=end_sample={count}")
    versions=[(f,probe(f)) for f in data]
    q=versions[0][1];fps=Fraction(q['fps'])
    for f,info in versions:
        if bench:
            need(info['n']>0 and 0.4<=info['w']/info['h']<=2.5,'对看用标准画幅，其他比例直接复查原片')
            continue
        need(0<a.before<info['n'],'截断帧应在片内。传第一个不让观众看到的帧号')
        if card_at is not None:
            need(a.before<card_at<info['n'],'--card-at 应晚于 --before 且在每个版本片内，填解释开始的第一帧')
        need(info['fps']==q['fps'] and info['h']*q['w']==info['w']*q['h'], '同场比较需同帧率、同比例')
        need(info['audio']==q['audio'], '两个版本应当同为有声或静音')
    def level(f,info):
        cmd=['ffmpeg','-nostdin','-v','info','-protocol_whitelist','file','-i',str(f),'-map','0:'+str(info['audio_stream']),
             '-af',aligned(info,info['n'])+',loudnorm=I=-16:TP=-2:LRA=11:print_format=json','-f','null','-']
        out=subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE).stderr.decode(errors='replace')
        need('input_i' in out and '{' in out,'无法读取响度')
        x=json.loads(out[out.rfind('{'):out.rfind('}')+1])
        return float(x['input_i']),float(x['input_tp'])
    # A constant gain for each complete clip. The excerpt inherits it so dynamics stay meaningful.
    gains={p:0. for p,_ in versions};levels={}
    use_audio=all(info['audio'] for p,info in versions)
    if len(data)>1 and use_audio:
        levels={p:level(p,info) for p,info in versions}
        need(all(math.isfinite(i) and math.isfinite(tp) for i,tp in levels.values()), '无法比较静音或太短的声音')
        target_i=min([-16.]+[i-tp-2. for i,tp in levels.values()])
        gains={p:target_i-i for p,(i,_) in levels.items()}
    secrets.SystemRandom().shuffle(versions)
    result={}
    need(len({digest(p) for p in data})==len(data),'两个试片内容相同')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='audience-') as tmp:
        folder=Path(tmp)/'print'
        folder.mkdir()
        for (p,info),name in zip(versions,'AB'):
            d=folder/('view' if bench else name);d.mkdir(exist_ok=bench)
            fps=Fraction(info['fps'])
            which='example/'+p.name if ref_id and p==data[1] else str(p.relative_to(root))
            result[name]={'input':which, 'sha256':digest(p),'gain_db':round(gains[p],5),
                          'before':a.before,'input_lufs':levels[p][0] if p in levels else None,**info}
            if bench:
                cuts=[(name,info['n'],not use_audio)]
            else:
                cuts=[('01',a.before,False),('02',info['n'],False)]
            if not bench and info['audio']:
                cuts.append(('03',info['n'],True))
            if card_at is not None:
                result[name]['card_at']=card_at
                # Private strip, never put the answer inside the neutral viewer folder.
                marks = [card_at-2,card_at-1,card_at]
                probe_name = name+'-cut.jpg'
                rule='+'.join(f'eq(n\\,{x})' for x in marks)
                call(['ffmpeg','-nostdin','-n','-v','error','-xerror','-protocol_whitelist','file','-i',p,
                      '-map','0:'+str(info['video_stream']),'-map_metadata','-1','-frames:v','1',
                      '-vf',f'select={rule},scale={min(a.width,360)}:-2:flags=lanczos,setsar=1,tile=3x1:padding=2:color=black',
                      '-q:v','2',folder/probe_name])
                pixels(folder/probe_name)
                result[name]['boundary']={'file':probe_name,'frames':marks}
                cuts.append(('04',card_at,True))
                if info['audio']:
                    cuts.append(('05',card_at,False))
            for title,n,silent in cuts:
                out=d/(title+'.mp4')
                vf=f'trim=end_frame={n},setpts=PTS-STARTPTS,scale={a.width}:-2:flags=lanczos,setsar=1,format=yuv420p'
                cmd=['ffmpeg','-nostdin','-n','-v','error','-xerror','-protocol_whitelist','file','-i',p,
                     '-map','0:'+str(info['video_stream']),'-map_metadata','-1','-map_chapters','-1','-vf',vf,
                     '-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','15','-r',str(fps),'-fps_mode','cfr','-movie_timescale',str(math.lcm(48000,fps.numerator))]
                if info['audio'] and not silent:
                    cmd+=['-map','0:'+str(info['audio_stream']),'-af',aligned(info,n)+f',volume={gains[p]:.6f}dB',
                          '-ar','48000','-c:a','aac','-b:a','224k']
                else:cmd+=['-an']
                call(cmd+['-movflags','+faststart',out])
                ck=probe(out,copy=True)
                need(ck['n']==n and ck['audio']==(info['audio'] and not silent) and ck['w']==a.width
                     and abs(Fraction(ck['fps'])-fps)<.001, '试映副本复核失败')
            if bench:
                result[name]['proxy_sha256']=digest(out)
                result[name]['both_audible_tracks_selected']=use_audio
                if use_audio:
                    after,tp=level(out,ck)
                    need(math.isfinite(after) and math.isfinite(tp) and tp<0,'对看副本听感存疑，保留原片直接对听')
                    result[name]['output_lufs']=after
                    result[name]['output_true_peak']=tp
        if bench:
            if use_audio:
                need(abs(result['A']['output_lufs']-result['B']['output_lufs'])<=1,
                     '等响复查偏差较大，请直接听原片，不用这组副本')
            (folder/'view'/'index.html').write_text(BOARD.replace('__DISABLED__','' if use_audio else 'hidden'),encoding='utf8')
        write(folder/'key.json',result)
        need(not target.exists(),'试映目录已被创建')
        folder.rename(target)
    if bench:
        print('仅供内部对看，副本保留各自帧率。'+('两条都做了等响复查。可在首页先选「只听」，切换 A、B，记下声音像什么再看画面。' if use_audio else '含无声片，两条副本均静音，请另听有声原版。'))
        print('看',target/'view','。先各自看，后揭晓。原文件对照表只留给导演。')
        return
    print('副本已解码。预测看 01，自然首看直接看 02。对照表留给导演。')
    if q['audio']:print('03 是完整静音副本。')
    if card_at is not None:
        print('04 静音截至第 %d 帧（含）。%s先看上级目录的字母-cut.jpg。左、中保留，右起截掉。请确认没有提前露字或切掉动作。' %
              (card_at-1,'05 保留同段声音。' if q['audio'] else ''))

def recent(ledger,latest=False):
    logs=[]
    if ledger.is_file():
        for row in ledger.read_text(encoding='utf8').splitlines():
            if row.strip():logs.append(json.loads(row))
    if not latest:return logs
    cur={}; opinions={}; uncertain={}
    for ev in logs:
        k=(norm(ev.get('category','')),norm(ev.get('project','')))
        status=ev.get('status')
        user=status in ('用户认可','用户否决') or (status=='待修改' and ev.get('feedback_source')=='用户')
        if user:
            opinions[k]={i:ev.get(i,'') for i in ('status','feedback','date')}
            uncertain.pop(k,None)
        elif status=='待修改' and not ev.get('feedback_source'):
            # Legacy revisions may be an internal note. Do not turn a previous approval into today's decision.
            uncertain[k]={i:ev.get(i,'') for i in ('status','feedback','date')}
        cur.pop(k,None)
        row=dict(ev)
        if not user and k in opinions:row['previous_user_feedback']=opinions[k]
        if k in uncertain:row['unattributed_revision']=uncertain[k]
        cur[k]=row
    return list(cur.values())

def challenge(args):
    """Two incompatible rehearsal questions. Never choose a product, claim, storyline or winner."""
    import random,secrets
    token=secrets.token_hex(6) if args.seed is None else args.seed
    need(1<=len(token)<=36 and token.isascii() and all(c.isalnum() or c in '-_' for c in token),
         '试验编号用一至三十六位英文字母、数字、连字符或下划线，不放用户资料')
    r=random.Random(token)
    # Open a different creative question. No product examples or scores.
    human=r.choice([
        '从人说的和下意识做的不一致里找一个小秘密。',
        '用过它的人才懂哪一件小事？让第一次看到的人也分享那份乐趣。',
        '哪一刻人同时想要两件相冲的事？',
        '把顾客嘴边的夸张话暂时当真。它暴露了哪一点期待？',
        '哪件本来不值得等的事，有了它却有人会等？',
        '从顾客想留住、舍不得错过的一瞬找一个真实的心愿。',
        '找出一种不方便说出口、却能从动作或物品上认出的感情。',
        '想一个不用介绍商品也能让人认出自己的处境。什么能让他有点得意？'])
    turn=r.choice([
        '如果这个愿望真能被人看见或听到，现场会多出什么？',
        '把人最在意的那一点放大到出乎意料，又让人觉得说得太对了。',
        '打破这件事最理所当然的部分，保留用过它的人会认同的部分。',
        '找出一个能让观众也想加入的瞬间。让人感到诱惑，先别替人下结论。'])
    obj=r.choice([
        '用一个准确的动词形容它改变了什么，隐去品名。另一件靠同样动作才成立的事是什么？',
        '从它独有的一段声音或运动出发。人听到或看到同样的过程时，还会期待什么？',
        '把商品的一处设计看成一条规律。什么异想天开的世界靠这条规律运转？',
        '它带来的感受，和哪件意料之外的经历有相同的起伏或节奏？',
        '从一处真实的使用痕迹或轮廓出发。换一种读法，它还能代表什么？',
        '哪件事的结果必须靠它的作用才能保住？试一个离惯常场景很远的答案。',
        '平时只在心里感受到的那一点，有什么让人一眼就懂的等价动作或形象？',
        '如果观众能在一个瞬间身临其境，哪一处真实细节能让他产生完全不同的联想？'])
    make=r.choice([
        '找一件一发生就能同时读懂两层意思的事。',
        '把两个想法接在同一个真实细节上，让它影响结局或观看感受。',
        '把那层联想变成这件商品的表演，让人亲身感到它的好处。',
        '让这层关系改变一次大家都熟悉的期待，留一个让人能看懂的凭据。'])
    draw=dict(seed=token,
        human='先忘记首稿的场面。'+human+turn+'从顾客舍不得省掉的享受往前倒推，让它决定最精彩的一刻。只写能看到或听到的事。',
        object='换一条独立的思路。'+obj+make+'别增加功能。改好两案再选。站到早已会用的顾客那边，哪一下想亲历？片子真的让他体验到了吗？')
    if args.only:
        draw={'seed':token,args.only:draw[args.only]}
    print(json.dumps(draw,ensure_ascii=False))

def history(a):
    ledger=a.file.expanduser()
    need(1<=a.last<=200, 'last 的范围为 1 至 200')
    need(not ledger.is_symlink(),'不要把记录库本身指向外部链接')
    terms=getattr(a,'also',[]) or []
    need(not terms or a.check,'--also 只和 --check 一起用')
    need(len(terms)<=6 and all(0<len(norm(term))<=20 for term in terms),'额外品类最多六个，各用一至二十字')
    if a.check:
        proposal=json.load(sys.stdin) if str(a.check)=='-' else read(a.check)
        requested=motifs(proposal)
        subject=norm(proposal.get('category',''))
        need(requested,'先填写意象词 motifs')
        found=0;rel=0;broad=0;fragments=0
        def comparable(word):
            return (len(word)>=4 if word.isascii() else len(word)>=2) and any(z.isalnum() for z in word)
        if ledger.is_file():
            for old in recent(ledger,a.latest):
                previous=motifs(old)
                common=sorted(requested & previous)
                bits=sorted((x,y) for x in requested for y in previous if x!=y and comparable(x) and comparable(y) and (x in y or y in x))
                cat=norm(old.get('category',''))
                related=subject and cat and (subject==cat or
                             (min(len(cat),len(subject))>=2 and (cat in subject or subject in cat)))
                extra=sorted({norm(w) for w in terms if norm(w) in cat})
                if not (common or related or extra or bits):continue
                found+=int(bool(common))
                rel+=int(bool(related))
                prefix='、'.join(common) if common else '无同词'
                if bits:
                    fragments+=1
                    prefix+=' · 短语相含 '+ '、'.join(x+'∼'+y for x,y in bits[:4])
                if related:prefix+=' · 品类相关'
                elif extra:
                    broad+=1
                    prefix+=' · 宽查品类「'+old['category']+'」命中'+ '、'.join(extra)+'，请复核'
                print(prefix,'↔',old.get('project',''),old.get('status',''),old.get('device',''),'→',old.get('ending',''))
                if old.get('form'):print('  观看方式',old['form'])
                if old.get('sound'):print('  声音动作',old['sound'])
                prior=old.get('previous_user_feedback',old)
                pending=old.get('unattributed_revision')
                if prior.get('status') in ('用户认可','用户否决') or (prior.get('status')=='待修改' and
                        ('previous_user_feedback' in old or prior.get('feedback_source')=='用户')):
                    print('  较早本人意见' if pending else '  本人上次意见',prior['status'],prior.get('feedback',''))
                if pending or (old.get('status')=='待修改' and not old.get('feedback_source')):
                    print('  后有待修改记录，来源未注明，请核对原话',(pending or old).get('feedback',''))
        if fragments:print('短语线索',fragments,'条。仅指包含关系，未做语义匹配。')
        if terms:print('额外宽查',broad,'条。只作线索，不算自动同类。')
        print('同词记录',found,'条。相关品类',rel,'条。请去掉专名比较观看位置、商品作用和结果。未检出也不代表创意新鲜。')
        return
    if not a.entry:
        if ledger.is_file():
            for obj in recent(ledger,a.latest)[-a.last:]:
                print(json.dumps(obj,ensure_ascii=False))
        else:
            print('暂无记录')
        return
    record=json.load(sys.stdin) if str(a.entry)=='-' else read(a.entry)
    fields=['project','category','insight','device','form','sound','ending','status','feedback']
    need(isinstance(record,dict) and set(record)-{'motifs','feedback_source'}==set(fields), '所需字段 '+', '.join(fields)+'。可选 motifs 与待修改的 feedback_source')
    if 'feedback_source' in record:
        need(record['status']=='待修改' and record['feedback_source'] in ('用户','导演','评审'),'feedback_source 只用于待修改，可填用户、导演或评审')
    motifs(record)
    need(all(isinstance(record[k],str) and 0<len(record[k].strip())<=300 for k in fields),'请用非空短句')
    need(record['status'] in ['交付','用户认可','用户否决','待修改','内部测试'],'状态不支持')
    record['date']=datetime.date.today().isoformat()
    ledger.parent.mkdir(exist_ok=True,parents=True)
    # Files imported from another editor sometimes lack the last newline.
    # Verify existing rows before opening for append. Never rewrite the earlier bytes.
    need(not ledger.exists() or ledger.is_file(),'记录库应为普通文件')
    separator=''
    if ledger.is_file() and ledger.stat().st_size:
        need(all(isinstance(x,dict) for x in recent(ledger)),'请核对已有记录')
        with ledger.open('rb') as f:
            f.seek(-1,2)
            if f.read(1)!=b'\n':separator='\n'
    with ledger.open('a',encoding='utf8') as f:
        f.write(separator+json.dumps(record,ensure_ascii=False)+'\n')
    print('已追加',record['project'],record['status'])
def inspect_action(a):
    """A contact sheet that keeps both ends of a transfer visible, even across different cuts."""
    from fractions import Fraction
    root=a.root.expanduser().resolve(strict=True)
    target=inside(root,a.folder)
    need(not target.exists(),'动作复看目录已存在，请换新目录')
    files=[inside(root,a.movie)]
    if a.alternate:files.append(inside(root,a.alternate))
    need(not a.other_at or a.alternate,'第二组帧号需要第二条片')
    need(not a.other_at or len(a.other_at)==len(a.at),'两边要有相同数量的动作时刻')
    need(len(set(files))==len(files),'两条来源不能是同一个文件')
    need(3<=len(a.at)<=8,'请选 3 至 8 个动作时刻，包含动作后的停留')
    need(len(a.box)<=2,'最多观察两处区域')
    rows=[];views=a.box
    for j,path in enumerate(files):
        meta=playback_info(path)
        fps=Fraction(meta['fps'])
        if j:
            need(all(meta[k]==rows[0][k] for k in ['w','h']),'对照画面像素尺寸要相同')
            need(a.other_at or meta['fps']==rows[0]['fps'],'不同帧率请分别指明对应帧号')
        sel=a.other_at if j and a.other_at else a.at
        need(sel==sorted(set(sel)),'帧号从小到大且不能重复')
        need(0<=sel[0] and sel[-1]<meta['n'],'动作时刻越界，按实际零起帧号选择')
        for x,y,w,h in views:
            need(min(x,y)>=0 and min(w,h)>0 and x+w<=meta['w'] and y+h<=meta['h'],'取景范围越界')
        rows.append(dict(meta,label='AB'[j],file=str(path.relative_to(root)),sha256=digest(path),
                        at=sel,seconds=[float(k/fps) for k in sel],images=[]))
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='action-') as td:
        tmp=Path(td)/'desk';tmp.mkdir()
        for path,row in zip(files,rows):
            selected='+'.join('eq(n\\,%d)'%k for k in row['at'])
            call(['ffmpeg','-hide_banner','-v','error','-xerror','-nostdin','-n','-protocol_whitelist','file',
                 '-i',path,'-an','-sn','-dn','-map','0:V:0','-vf','select='+selected+',format=rgb24',
                 '-fps_mode','passthrough','-frames:v',str(len(row['at'])),'-compression_level','3',
                 '-c:v','png','-start_number','0',tmp/(row['label']+'-%02d.png')])
            for j,k in enumerate(row['at']):
                file=tmp/(row['label']+'-%02d.png'%j)
                need(file.exists() and file.stat().st_size>33,'取帧不完整')
                with file.open('rb') as fh:
                    header=fh.read(24)
                need(header[:8]==b'\x89PNG\r\n\x1a\n' and [int.from_bytes(header[z:z+4],'big') for z in (16,20)]==[row['w'],row['h']],'取帧尺寸错误')
                row['images'].append(dict(frame=k,image=file.name,sha256=digest(file)))
            need(digest(path)==row['sha256'],'取图期间片源变化，请复查')
        W,H=rows[0]['w'],rows[0]['h']
        panels=[];labels=['看全景','看原处','看去处']
        for n,(x,y,w,h) in enumerate([[0,0,W,H]]+views):
            # Reuse the same decoded lossless files for every region of interest.
            section=[]
            for r in rows:
                cells=[]
                for info,t in zip(r['images'],r['seconds']):
                    url=info['image'];k=info['frame']
                    tag=r['label']+' · '+str(k)
                    cells.append(f'<figure><a href="{url}" target="_blank" rel="noopener" style="aspect-ratio:{w}/{h}" aria-label="放大 {tag}"><img src="{url}" alt="{tag}" style="width:{W/w*100:.8f}%;left:{-x/w*100:.8f}%;top:{-y/h*100:.8f}%"></a><figcaption>{tag} 帧 <span>{t:.3f} s</span></figcaption></figure>')
                section.append('<div class="line">'+''.join(cells)+'</div>')
            panels.append('<section id="p'+str(n)+'"'+(' hidden' if n else '')+'>'+''.join(section)+'</section>')
        buttons=''.join('<button aria-controls="p%d" aria-pressed="%s">%s</button>'%(i,'false' if i else 'true',labels[i]) for i in range(len(panels)))
        stamp='　'.join(r['label']+'　'+r['sha256'][:12]+'　·　'+r['fps']+' fps' for r in rows)
        page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>动作复看</title>
<style>
*{box-sizing:border-box}body{background:#f7f6f1;color:#182023;margin:auto;font:15px/1.6 -apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif}main{width:min(1320px,94%);margin:38px auto}small{color:#1441c2;font-weight:660}h1{font-size:clamp(23px,4vw,37px);letter-spacing:-.032em;margin:6px 0}p{margin:.32em 0;color:#515d5d}nav{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}button{color:#182023;cursor:pointer;font:inherit;border:1px solid #ced2cd;background:white;border-radius:7px;padding:7px 14px}button[aria-pressed=true]{background:#1441c2;color:white;border-color:#1441c2}.screen{overflow:auto;padding:0 0 7px}.line{display:grid;grid-template-columns:repeat(__N__,minmax(136px,1fr));gap:10px;margin-bottom:14px;min-width:calc(146px * __N__ - 10px)}figure{margin:0;padding:0}figcaption{display:flex;justify-content:space-between;gap:5px;margin-top:4px;font-size:13px;font-weight:630;font-variant-numeric:tabular-nums}span,footer{font-size:12px;font-weight:400;color:#566363}a{position:relative;display:block;overflow:hidden;background:#14202b;border-radius:6px}img{position:absolute;display:block;height:auto;max-width:none}footer{border-top:1px solid #d2d8cf;padding:13px 0;overflow-wrap:anywhere}.screen:focus-visible,button:focus-visible,a:focus-visible{outline:3px solid #f99454;outline-offset:1px}@media(max-width:620px){main{margin:16px auto}button{padding:6px 9px}p{font-size:14px}nav{margin:12px 0}.line{gap:6px;min-width:calc(142px * __N__ - 6px)}}
</style><main><small>导演工作台　/　动作复看</small><h1>动作结束后，画面留下了什么？</h1>
<p>先看移动的东西，再看它离开的地方。把同一列上下比较。点图可看原尺寸，窄屏可左右滑动。</p>
<nav>__B__</nav><div class="screen" tabindex="0" aria-label="动作各时刻">__P__</div><footer>__S__<br>从第 0 帧计。时间对应各自的影片。静帧用来核对痕迹，节奏和声音请回到原片判断。</footer></main>
<script>const tabs=[...document.querySelectorAll('button')];tabs.forEach(b=>b.onclick=()=>{tabs.forEach(a=>{a.setAttribute('aria-pressed',String(a===b));document.getElementById(a.getAttribute('aria-controls')).hidden=a!==b})})</script></html>'''
        page=page.replace('__N__',str(len(a.at))).replace('__B__',buttons).replace('__P__',''.join(panels)).replace('__S__',stamp)
        if len(rows)==1:page=page.replace('把同一列上下比较。','')
        (tmp/'index.html').write_text(page,encoding='utf-8')
        write(tmp/'frames.json',dict(versions=rows,boxes=views,first_frame=0,comparison='对应动作' if a.other_at else '同一帧号'))
        need(not target.exists(),'动作复看目录已存在')
        tmp.rename(target)
    print(target/'index.html')
    print('从成片解码。两处取景只适合位置稳定的画面，跟拍时请先对齐物体再看。')

def main():
    cli=argparse.ArgumentParser(description='一个人的广告公司 · 本地制作工具')
    sub=cli.add_subparsers(dest='cmd',required=True)
    from preflight import options, doctor
    options(sub.add_parser('doctor',help='只读检查本次需要的制片工具'))
    p=sub.add_parser('challenge',help='随机抽取两个相互独立的试镜问题，只作挑战，不替导演选案')
    p.add_argument('--seed',help='可选无隐私的英数字编号。用同一版脚本与编号复现两条练习。')
    p.add_argument('--only',choices=('human','object'),help='仅显示这道试题和编号，方便不泄露另一组思路。重用编号可独立取出另一题。')
    p=sub.add_parser('start')
    p.add_argument('root',type=Path)
    p.add_argument('photos',nargs='*',type=Path)
    p.add_argument('--product',default='')
    p.add_argument('--fps',type=int,default=30)
    p.add_argument('--size',type=int,nargs=2,default=(1080,1920))
    p=sub.add_parser('framing',help='估计照片中真正能给商品用的像素，复杂背景可指定预览范围')
    p.add_argument('root',type=Path)
    p.add_argument('--subject-width',type=int,help='期望画面里商品本身占多少像素宽')
    p.add_argument('--box',type=int,nargs=5,action='append',metavar=('PHOTO','X0','Y0','X1','Y1'),help='手动圈出第几张图的范围。图号从 1 开始，坐标取自项目预览，右下端不含。可重复')
    p=sub.add_parser('history')
    p.add_argument('file',type=Path)
    action=p.add_mutually_exclusive_group()
    action.add_argument('--entry',type=Path);action.add_argument('--check',type=Path)
    p.add_argument('--last',type=int,default=8)
    p.add_argument('--also',action='append',help='只在 --check 时额外查上位词或同义词，可重复，命中需复核')
    p.add_argument('--latest',action='store_true',help='按品类与片名只看最后事件，保留本人最近意见。跨版本查重时请省略 --latest')
    p=sub.add_parser('stills',help='多组同尺寸 RGB PNG 样帧匿名试镜。先只给第一张的手机尺寸，再复看各组原尺寸')
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('sources',nargs='+',type=Path)
    p.add_argument('--at',nargs='+',type=int,required=True,help='实际零起帧号。首个时刻用于第一眼测试，支持非时间顺序')
    p.add_argument('--width',type=int,default=300,help='首次试看像素宽度，不放大')
    p=sub.add_parser('audition',help='将几组小样按实际帧号分别放回整片，遮住版本名，保留同一条声音')
    p.add_argument('root',type=Path)
    p.add_argument('movie',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('sources',type=Path,nargs='+',help='相同设置的帧目录，含一份基准')
    p.add_argument('--span',nargs=2,action='append',type=int,required=True,metavar=('START','END'),help='成片区间，止帧不含，可重复')
    number=p.add_mutually_exclusive_group(required=True)
    number.add_argument('--recut',type=Path,help='使用相应的成片 .recut.json 映射至原帧号')
    number.add_argument('--film-numbers',action='store_true',help='补拍样帧按实际成片帧号命名')
    p.add_argument('--width',type=int,default=324)
    p=sub.add_parser('continuity',help='复看试映里一个物件经过的所有镜头，找仍用旧画面的时段')
    p.add_argument('root',type=Path)
    p.add_argument('screening',type=Path,help='audition 导出的试映目录')
    p.add_argument('folder',type=Path,help='在本项目内新建的导演复核目录')
    p.add_argument('--track',nargs=2,required=True,type=int,metavar=('START','END'),help='从首次入画到离开的成片帧号，止帧不含')
    p=sub.add_parser('compare',help='逐对核查试片画面与声音，选 --steps 也可只查一部片里相邻帧的变化')
    p.add_argument('root',type=Path)
    p.add_argument('movies',nargs='+',type=Path)
    p.add_argument('--frames',nargs=2,type=int,required=True,metavar=('START','END'),help='逐帧比较的区间，从 0 开始，止帧不含')
    p.add_argument('--box',type=int,nargs=4,metavar=('X','Y','W','H'),help='可选，只看主体局部，左上角坐标、宽和高')
    p.add_argument('--steps',action='store_true',help='逐片比较前后两帧的缩图。只查一份也可，变化大不一定是穿帮')
    p=sub.add_parser('bench',help='导演对看两部独立作品，保留原帧率、匿名、等响。仅供本地复看')
    p.add_argument('root',type=Path)
    p.add_argument('movie',type=Path)
    p.add_argument('folder',type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--case',dest='example',choices=EXAMPLES,help='随包观摩片')
    g.add_argument('--against',dest='alternate',type=Path,help='本工程内获准对看的片子')
    p.add_argument('--width',type=int,default=360)
    p.set_defaults(before=None)
    p=sub.add_parser('screen',help='给首次观看者做截断、全片和静音副本')
    p.add_argument('root',type=Path)
    p.add_argument('movie',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--before',type=int,required=True,help='第一帧不公开的帧号，从零计')
    p.add_argument('--card-at',type=int,help='解释性字卡开始的第一帧，另出此前静音 04 和有声 05（有声源片）。不去除已烘入的文字')
    p.add_argument('--alternate',type=Path,help='对照版，若两条都有声音则等响度比较')
    p.add_argument('--width',type=int,default=360)
    p=sub.add_parser('action',help='复看关键动作前、中、后，可同时看原处和去处，可对照同动作的另一剪辑')
    p.add_argument('root',type=Path)
    p.add_argument('movie',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--at',type=int,nargs='+',required=True,help='零起帧号，从小到大，3 至 8 个')
    p.add_argument('--alternate',type=Path,help='可选对照版，画面像素尺寸相同')
    p.add_argument('--other-at',type=int,nargs='+',help='对照剪辑的对应帧号，数量与第一版一致')
    p.add_argument('--box',type=int,nargs=4,action='append',default=[],metavar=('X','Y','W','H'),help='左上像素坐标与宽高，可重复一次')
    p=sub.add_parser('recut',help='在签名底片上重剪。省去整镜用 omit_shots 核对事件，用新混音制成独立版本，保留原片。')
    p.add_argument('root',type=Path)
    p.add_argument('frames',type=Path,help='完整的原尺寸渲染帧目录')
    p.add_argument('map',type=Path,help='原帧编号清单 JSON，含 frames 和 why')
    p.add_argument('folder',type=Path,help='项目内尚不存在的剪辑目录')
    p.add_argument('--blend',type=Path,required=True)
    p.add_argument('--pickups',type=Path,help='可选。原帧坐标里的补拍表，先补拍后重剪')
    p.add_argument('--audio',type=Path,help='新时长的 48 kHz 立体声 PCM WAV')
    p.add_argument('--captions',type=Path,help='已经按新时间调整的 ASS')
    p.add_argument('--title',required=True,help='只写名称，不含扩展名')
    p.add_argument('--crf',type=int,default=16)
    for name in ('plan','mix','encode','rough','qc'):
        p=sub.add_parser(name)
        p.add_argument('root',type=Path)
        if name=='mix':
            p.add_argument('recipe',type=Path)
            p.add_argument('wav',type=Path)
        if name in ('encode','rough'):
            p.add_argument('--blend',type=Path,required=(name=='rough'),help='使用 render.json 时核对工程、帧表和脚本签名')
            p.add_argument('frames',type=Path,help='零起帧 %%04d.png 序列目录')
            p.add_argument('output',type=Path)
            p.add_argument('--audio',type=Path)
            p.add_argument('--captions',type=Path)
            p.add_argument('--crf',type=int,default=16)
        if name=='encode':
            p.add_argument('--pickups',type=Path,help='可选，同一帧表局部重拍的 JSON 区间表')
        if name=='qc':
            p.add_argument('movie',type=Path)
            p.add_argument('report',type=Path)
            p.add_argument('--master',type=Path,help='验证本次成片用的指定混音，无须其他音频库')
            p.add_argument('--edit',type=Path,help='与 finish 一样指定原工程内的重剪目录。影片、报告与母带相对重剪目录。')
    a=cli.parse_args()
    if a.cmd=='doctor':raise SystemExit(doctor(a))
    if a.cmd=='challenge':return challenge(a)
    if a.cmd=='start':
        print('TECH_ONLY · 兼容旧工程。委托新片或重做时从 produce.py start 新建，不能事后补签。')
        return start(a)
    if a.cmd=='framing':return framing(a)
    if a.cmd=='history':return history(a)
    if a.cmd=='stills':return stills(a)
    if a.cmd=='audition':return audition(a)
    if a.cmd=='continuity':return trace_coverage(a)
    if a.cmd=='compare':return compare_prints(a)
    if a.cmd in ('screen','bench'):return screening(a)
    if a.cmd=='action':return inspect_action(a)
    a.root=a.root.expanduser().resolve(strict=True)
    cfg=plan(a.root)
    if a.cmd=='plan':
        parts=len(cfg['shots'])
        continuity=(str(cfg['physical_takes'])+' 镜 / ') if 'physical_takes' in cfg else ''
        audio='静音，无音轨' if cfg.get('silent') else '有声'
        print('%s · %dx%d · %d 帧 · %.4f 秒 · %s%d 段 · %s' % (cfg['product'],cfg['width'],cfg['height'],cfg['frames'],cfg['frames']/cfg['fps'],continuity,parts,audio))
        if cfg.get('cues'):
            print('起帧\t秒\t'+('' if cfg.get('silent') else '采样点@48kHz\t')+'事件')
        for c in cfg.get('cues',[]):
            k=c['frame']
            sync='' if cfg.get('silent') else str(round(k*48000/cfg['fps']))+'\t'
            print(f"{k}\t{k/cfg['fps']:.4f}\t{sync}{c['event']}")
        return
    if a.cmd in ('encode','recut','rough'):
        import take
        if take.enabled(a.root):take.director.check(a.root,full=True)
        if (a.root/'input/commission.json').exists():
            import produce
            produce.readiness(a.root)
            if a.cmd!='recut':
                need(inside(a.root,a.output).is_relative_to(inside(a.root,'work')),
                     '编码的文件须先放 work 内。由 produce.py review 送审，再用 deliver 与 verify 核交付副本')
        print('WORK_ONLY · 试剪或编码只产生待审文件。')
    if a.cmd=='recut':
        from post import recut
        return recut(a,cfg)
    if a.cmd=='qc':
        from check_ad import audit
        import take
        print('TECH_ONLY · 技术诊断不能交片。用 produce.py review 送审，deliver 和 verify 核验。')
        if (a.root/'input/commission.json').exists():
            dest = inside(a.root,a.edit) if a.edit else a.root
            need(inside(dest,a.report).is_relative_to(inside(a.root,'work')),
                 '本轮审片报告应放在 work 内。')
        source=a.root
        where=[]
        if a.edit is not None:
            need(not a.edit.is_absolute(),'用原工程内的剪辑相对目录')
            a.root=inside(source,a.edit)
            need(a.root!=source and take.enabled(source),'传入最初的广告工程和单独的重剪目录')
            master_cfg=cfg
            cfg=plan(a.root)
            t=take.timing(read(take.local(source,take.FORM)),master_cfg)
            doc=take.director.spec(source)
            film=take.local(a.root,str(a.movie))
            proof=read(take.local(a.root,str(a.movie.with_suffix('.recut.json'))))
            need(proof['movie_sha256']==digest(film) and proof['plan_sha256']==digest(a.root/'plan.json')
                 and proof['master_inputs']['plan_sha256']==digest(source/'plan.json'),'重剪影片、原计划或重剪计划已变化')
            need(all(cfg[k]==master_cfg[k] for k in ('fps','width','height','product')),'重剪不得替换产品、帧率或画幅')
            if a.master is not None:
                need(digest(take.local(a.root,str(a.master)))==proof['master_inputs'].get('audio_sha256'),'重剪母带与选帧记录不符')
            selected=proof['selected']
            need(isinstance(selected,list) and len(selected)==cfg['frames'],'重剪帧数未完整记录')
            idx={}
            prev=-1
            for i,x in enumerate(selected):
                need(isinstance(x,dict) and type(x.get('frame')) is int and x['frame']==i and type(x.get('original')) is int
                     and prev<x['original']<master_cfg['frames'],'重剪帧表须完整，原帧号严格递增且不越界')
                prev=x['original']
                idx[prev]=i
            edit_file=take.local(a.root,'source/edit.json')
            need(proof['edit_sha256']==digest(edit_file) and read(edit_file)['frames']==list(idx),'重剪帧表与原选择不一致')
            need(all(k in idx for k in t),'剪掉了主动作证据。重新留样，勿用邻帧代替')
            where=[idx[k] for k in t]
        audit(a,cfg)
        movie=inside(a.root,a.movie)
        side=movie.with_suffix('.recut.json')
        if not where and not (side.is_file() and not side.is_symlink()):
            return take.open_watch(a.root,cfg,a.movie,a.report)
        # Keep the full-cut detector and a new empty questionnaire. Only --edit may open the original project.
        import contextlib,io
        folder=inside(a.root,a.report)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                take.open_watch(a.root,cfg,a.movie,Path(tmp))
            state=read(Path(tmp)/'motion-read.json')
            form=read(Path(tmp)/'watch.json')
        if where:
            from motion_read import scan
            if take.director.review_needed(doc):form.update(kept=None,contribution='')
            if doc.get('intent')!='original':form.update(limitation='')
            try:
                hero=scan(movie,cfg['fps'],cfg['frames'],where)
            except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.CalledProcessError) as exc:
                hero={'status':'manual','reason':str(exc)[:240]}
            state.update(full_status=state['status'],original_at=t,at=where,focused=hero,
                         hero_pairs=hero.get('hero_pairs',0),hero_fraction=hero.get('hero_fraction'))
            if state['status']=='inspect':
                state['status']=hero['status']
            if state['status']=='inspect' and state['hero_pairs']<2:
                state.update(status='manual',reason='主动作可追踪帧对不足，人工比较三帧及其相邻动作。')
            print('主动作原帧',t,'重剪帧',where)
        else:
            state.update(full_status=state['status'],status='manual',reason='未传原工程，无法定位原主动作。建议从原工程用 qc --edit 重新核对。')
            form.update(kept=None,contribution='',limitation='')
            print(state['reason'])
        write(folder/'motion-read.json',state)
        write(folder/'watch.json',form)
        print('技术检查已完成。动作提示',state['status'],'。按真实首看填写',folder/'watch.json','再用原工程运行 finish --edit。')
        return
    from post import mix,encode
    return (mix if a.cmd=='mix' else encode)(a,cfg)

if __name__=='__main__':
    try:
        main()
    except (KeyError,ValueError,OSError,TypeError,IndexError,ZeroDivisionError,subprocess.CalledProcessError) as exc:
        print('未完成。'+str(exc),file=sys.stderr)
        sys.exit(2)
