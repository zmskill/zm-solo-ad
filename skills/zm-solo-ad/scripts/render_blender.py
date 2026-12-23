"""Render a trusted, locally authored, packed Blender scene to a new frame directory.
blender -b --factory-startup --disable-autoexec file.blend --python-exit-code 2 -P render_blender.py -- PROJECT work/keys --check source/key.json
Then review work/keys/review.json with the actual stills. Use --approved work/keys for production.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy
import review_keys
from studio import digest, inside, need, plan, read, write

def device(mode, scene):
    scene.cycles.device='CPU'
    if mode=='cpu':return 'CPU'
    try:
        prefs=bpy.context.preferences.addons['cycles'].preferences
        for driver in ('METAL','OPTIX','CUDA','HIP','ONEAPI'):
            try:
                prefs.compute_device_type=driver
                prefs.refresh_devices()
                available=[d for d in prefs.devices if d.type==driver]
                if available:
                    for d in prefs.devices:d.use=d.type==driver
                    scene.cycles.device='GPU'
                    return driver+' '+' / '.join(d.name for d in available)
            except (TypeError,RuntimeError,ValueError,AttributeError):
                continue
    except Exception as exc:
        print('GPU 检查',str(exc))
    need(mode=='auto','未找到 Cycles GPU，检查设备或用 auto')
    return 'CPU'

def parse(s,n):
    if s is None:return range(n)
    out=set()
    for t in s.split(','):
        if '-' in t:
            a,b=map(int,t.split('-'))
            need(0<=a<=b<n,'帧范围越界')
            out.update(range(a,b+1))
        else:
            k=int(t)
            need(0<=k<n,'帧号越界')
            out.add(k)
    return sorted(out)

def complete(file,w,h):
    try:
        if file.is_symlink():return False
        with file.open('rb') as f:
            head=f.read(24)
            f.seek(-12,2)
            tail=f.read()
        return (len(head)==24 and head.startswith(b'\x89PNG\r\n\x1a\n') and
           struct.unpack('>II',head[16:])==(w,h) and tail==b'\x00\x00\x00\x00IEND\xaeB\x60\x82')
    except OSError:return False

def run():
    p=argparse.ArgumentParser()
    p.add_argument('project',type=Path)
    p.add_argument('folder')
    p.add_argument('--device',choices=['auto','gpu','cpu'],default='auto')
    p.add_argument('--scale',type=int,default=100)
    p.add_argument('--samples',type=int)
    p.add_argument('--pick')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--audit-only',action='store_true',help='只核验 --approved 或扫描 --check，不出帧、不创建目录')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--preview',action='store_true',help='局部找光或动作试验，须 --pick，不能作正式成片')
    mode.add_argument('--check',help='按项目内 JSON 测几何并制作用于复查的关键帧')
    mode.add_argument('--approved',help='已审实帧的 work 子目录，完整渲染与补拍均需要')
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    root=a.project.expanduser().resolve(strict=True)
    cfg=plan(root)
    need(a.check or a.approved or a.preview,
         '未放行。先用 --check source/key.json，检查实际画面后用 --approved work/keys。局部测试用 --preview --pick')
    if a.audit_only:
        need(not (a.preview or a.resume or a.pick),'只验模式不接受预演、续渲或选帧')
    selection=None
    if review_keys.take.enabled(root):
        _,selection=review_keys.take.director.check(root,full=not a.preview,frames_ok=a.preview)
    if (root/'input/commission.json').exists():
        import produce
        if a.preview and selection and selection['scope']=='frames':
            produce.pre(root,allow_frames=True)
        elif a.preview:
            produce.prepared(root)
        else:
            produce.readiness(root)
        review_keys.workdir(root,a.folder)
    if a.preview or a.check:
        review_keys.workdir(root,a.folder)
    if a.preview:
        need(a.pick and not a.resume,'临时预演只准 --pick 且另存，不可续成整片')
    if a.check:need(a.scale==100 and not a.pick,'关键帧采用实际交付尺寸，按检查表选帧')
    dest=inside(root,a.folder)
    need(dest!=root,'请指定独立帧目录')
    need(bpy.data.filepath and not bpy.data.is_dirty,'先保存本次版本的可信工程，再单独渲染')
    blend=Path(bpy.data.filepath).resolve()
    need(blend.is_relative_to(root),'将可信工程和依赖放到项目内')
    s=bpy.context.scene
    r=s.render
    need(s.camera is not None,'缺少有效相机')
    need(abs(r.fps/r.fps_base-cfg['fps'])<.00001,'工程帧率和帧表不符')
    need((r.resolution_x,r.resolution_y)==(cfg['width'],cfg['height']),'工程像素尺寸和帧表不符')
    need(s.frame_end-s.frame_start+1==cfg['frames'],'工程帧数和帧表不符')
    need(1<=a.scale<=100,'缩放范围 1–100')
    need(r.pixel_aspect_x==r.pixel_aspect_y,'需方形像素')
    need(not r.use_border,'请关闭局部渲染')
    indices=parse(a.pick,cfg['frames'])
    if a.preview:
        if selection and selection['scope']=='frames':
            need(set(indices)<=set(selection['frames']),'只输出本轮约定的静帧，不能扩展到其他帧')
        need(0<len(indices)<cfg['frames'],'局部测试不能渲整片，先按 --check 抽关键帧')
    r.resolution_percentage=a.scale
    w=r.resolution_x*a.scale//100;h=r.resolution_y*a.scale//100
    need(min(w,h)>=4,'预览过小')
    engine=r.engine
    found=engine
    if engine=='CYCLES':
        if a.samples is not None:
            need(1<=a.samples<=65536,'检查 samples 参数')
            s.cycles.samples=a.samples
        found=device(a.device,s)
        r.use_persistent_data=True
    else:
        need(a.samples is None and a.device=='auto','设备与采样选项只对 Cycles 生效')
    r.image_settings.file_format='PNG'
    r.image_settings.color_mode='RGB'
    r.image_settings.color_depth='8'
    r.image_settings.compression=20
    r.use_file_extension=True
    r.use_overwrite=False
    # Packed projects are intentional. Changing an external dependency requires a new directory.
    signature={'blend_sha256':digest(blend),'plan_sha256':digest(root/'plan.json'),
      'script_sha256':digest(Path(__file__)),'width':w,'height':h,'scale':a.scale,
      'samples':s.cycles.samples if engine=='CYCLES' else None,'engine':engine,'device':found,
      'version':bpy.app.version_string,'scene':s.name,'first_frame':s.frame_start}
    if a.preview:
        signature.update(purpose='probe')
    else:
        # A full-length lower-resolution rough can reuse full-size approval, never vice versa.
        identity=dict(signature,width=cfg['width'],height=cfg['height'],scale=100)
        if a.check:
            settings,record=review_keys.prepare(root,a.check,cfg,identity)
            indices=record['keys']
            need(len(indices)<cfg['frames'] or cfg['frames']<=5,
                 '检查选帧覆盖整片。请把风险定位到关键时刻，稠密运动用几何检查和局部预演')
            signature.update(purpose='keys',inputs=record)
        else:
            ticket=review_keys.verify(root,a.approved,cfg,identity)
            signature.update(purpose='production',review=ticket)
    if a.audit_only:
        if a.check:
            from contacts import audit
            scan=audit(s,settings,cfg)
            print('GEOMETRY',json.dumps(scan,ensure_ascii=False))
            need(scan['pass_geometry'],'几何未通过')
        else:print('REVIEW',ticket)
        print('AUDITED ONLY')
        return
    state=dest/'render.json'
    if dest.exists():
        need(a.resume and state.is_file() and not state.is_symlink(),'新建目录，或明确用 --resume 续渲本脚本的帧目录')
        need(read(state)==signature,'工程、设置或环境有变化。使用新的帧目录避免混帧。')
    else:
        dest.mkdir(exist_ok=False,parents=True)
        write(state,signature)
    if a.check:
        from contacts import audit
        physical=audit(s,settings,cfg)
        log=dest/'geometry.json'
        if log.exists():
            need(read(review_keys.file(dest,log.name))==physical,'复验几何结果不同，请另建目录')
        else:write(log,physical)
        need(physical['pass_geometry'],'几何未通过，查看 '+str(log)+' 的对象、帧和原因。修复后用新目录重检')
    print('RENDER',signature['purpose'],signature['engine'],signature['device'],flush=True)
    started=time.monotonic()
    made=0
    for k in indices:
        path=dest/f'{k:04d}.png'
        if path.exists() or path.is_symlink():
            need(a.resume and complete(path,w,h),'发现异常文件，保留并改用新目录 '+path.name)
            continue
        s.frame_set(s.frame_start+k)
        tmp=dest/f'.pending-{k:04d}.png'
        need(not tmp.exists() and not tmp.is_symlink(),'检查中断的临时帧 '+tmp.name)
        r.filepath=str(tmp)
        bpy.ops.render.render(write_still=True)
        need(complete(tmp,w,h) and not path.exists() and not path.is_symlink(),'渲染帧不完整或输出被占用 '+path.name)
        tmp.rename(path)
        made+=1
        if made==1 or made%10==0:
            print('FRAME',k,round(time.monotonic()-started,1),'s',flush=True)
    if a.check:review_keys.ready(root,dest,cfg,record,physical)
    print('FINISHED',made,'new,',len(indices)-made,'reused',flush=True)

if __name__=='__main__':run()
