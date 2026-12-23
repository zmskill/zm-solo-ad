"""Local, read-only capability checks for studio.py. No installation or project creation."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

def options(parser):
    parser.add_argument('--json', action='store_true', help='机器可读报告，包含本机路径，只在本机排查')
    parser.add_argument('--at', type=Path, default=Path.cwd(), help='已有的输出父目录，用于核对磁盘')
    parser.add_argument('--silent', action='store_true', help='本次明确要求静音，不检查有声流程是否齐备')
    parser.add_argument('--3d', action='store_true', dest='three_d', help='项目使用本机 Blender')
    parser.add_argument('--blender', type=Path, help='使用已核实来源的 Blender 可执行文件绝对路径')
    parser.add_argument('--captions', action='store_true', help='使用 FFmpeg 的 ASS 字卡')
    parser.add_argument('--soundstage', action='store_true', help='项目使用可选分轨工具，实测音频库导入')

def executable(name):
    # Never discover an executable implicitly from a customer's photo folder on Windows.
    key = name + '.exe' if os.name == 'nt' else name
    if os.name == 'nt':
        for part in os.get_exec_path():
            folder = Path(part.strip('"'))
            if folder.is_absolute() and folder != Path.cwd() and (folder / key).is_file():
                return str(folder / key)
        return None
    return shutil.which(key, path=os.pathsep.join(
        d for d in os.get_exec_path() if os.path.isabs(d) and Path(d) != Path.cwd()))

def blender_path(given):
    if given:
        item = given.expanduser()
        return str(item) if item.is_absolute() and item.is_file() else None
    found = executable('blender')
    if found:
        return found
    places = []
    if sys.platform == 'darwin':
        for parent in [Path('/Applications'), Path.home() / 'Applications']:
            places.append(parent / 'Blender.app/Contents/MacOS/Blender')
            places.extend(sorted(parent.glob('Blender*/Blender.app/Contents/MacOS/Blender'), reverse=True))
    elif os.name == 'nt':
        for var in ['ProgramW6432','ProgramFiles','LOCALAPPDATA']:
            base = os.environ.get(var)
            if base and Path(base).is_absolute():
                parent = Path(base) / ('Programs' if var == 'LOCALAPPDATA' else '') / 'Blender Foundation'
                places.extend(sorted(parent.glob('Blender */blender.exe'), reverse=True))
    return next((str(p) for p in places if p.is_file()), None)

def run(args, timeout=8):
    try:
        child = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return '', '超时，请检查程序能否独立启动'
    except OSError as exc:
        return '', f'无法启动（{type(exc).__name__}）'
    if child.returncode:
        return '', f'退出码 {child.returncode}，请先检查版本、权限或运行库'
    return child.stdout.decode('utf-8', 'replace'), ''

def program(path, name):
    if not path:
        return dict(path=None, version=None, issue='在已检查的位置未找到')
    out, issue = run([path, '--version' if name == 'Blender' else '-version'])
    match = re.search(r'^' + re.escape(name) + r'(?: version)?\s+(\S+)', out, re.M)
    if not match and not issue:
        issue = '无法确认程序版本'
    return dict(path=path, version=match[1] if match else None, issue=issue)

def check_ffmpeg(path, silent, captions):
    tables = {
        'encoders': ['mjpeg','png','libx264'],
        'decoders': ['mjpeg','png','h264'],
        'filters': ['scale','format','setsar','select','tile','overlay','lutrgb','split'],
        'muxers': ['mp4','image2'],
    }
    if not silent:
        tables['encoders'] += ['aac','pcm_s24le']
        tables['decoders'] += ['aac','pcm_s24le']
        tables['filters'] += ['amix','ebur128','aresample','atrim','apad','afade','volume','adelay','asetpts','aformat']
        tables['muxers'] += ['wav']
    if captions:
        tables['filters'].append('ass')
    gaps, support = [], {}
    for option, needed in tables.items():
        out, issue = run([path,'-hide_banner','-'+option])
        if issue:
            gaps.append(f'{option} 查询{issue}')
            continue
        names = {row[1] for line in out.splitlines() if len(row := line.split()) >= 2}
        gaps += [option+'/'+item for item in needed if item not in names]
        if option == 'filters':
            support.update({item:item in names for item in ('ass','amix','ebur128','loudnorm')})
        if option == 'encoders':
            support.update({item:item in names for item in ('libx264','aac')})
    out, issue = run([path,'-hide_banner','-h','full'])
    if issue or not re.search(r'^\s*-fps_mode\b', out, re.M):
        gaps.append('无法确认 -fps_mode' if issue else '-fps_mode')
    return gaps, support

def report(a):
    issues, notes = [], []
    need3d = bool(a.three_d or a.blender)
    if a.blender and not a.blender.expanduser().is_absolute():
        raise ValueError('请为 --blender 指定已核实的绝对路径')
    if a.silent and a.soundstage:
        raise ValueError('静音与分轨音频检查不可同时选择')
    if sys.version_info[:2] < (3,9):
        issues.append('请选择 Python 3.9 或更高版本')
    at = a.at.expanduser().resolve()
    space = None
    if not at.is_dir():
        issues.append('请先指定已存在的输出父目录')
    else:
        try:
            space = shutil.disk_usage(at).free
            if space <= 0:
                issues.append('输出磁盘已满')
        except OSError:
            notes.append('暂时无法读取输出盘余量，开拍前复查')
        if not os.access(at, os.W_OK):
            issues.append('目标位置可能不可写，先核对用户指定的输出目录与权限')
    tools = {name:program(executable(name),name) for name in ('ffmpeg','ffprobe')}
    tools['Blender'] = program(blender_path(a.blender), 'Blender')
    for name, entry in tools.items():
        if entry['issue']:
            if name == 'Blender' and not need3d:
                notes.append('未确认 Blender，仅需三维时排查')
            else:
                issues.append(name+' '+entry['issue'])
    ff = tools['ffmpeg']
    support = {}
    if not ff['issue']:
        gaps, support = check_ffmpeg(ff['path'], a.silent, a.captions)
        if gaps:
            issues.append('当前 FFmpeg 缺少或未能核实 '+', '.join(gaps))
    heif = executable('sips') or executable('heif-convert')
    if not heif:
        notes.append('未找到独立 HEIC 解码器。遇到该格式先核对主图尺寸和方向')
    if a.captions:
        notes.append('字卡还需用实际中文和目标字体检查字形与边界')
    libs = {lib: bool(importlib.util.find_spec(lib)) for lib in ('numpy','scipy','soundfile')} if not a.silent else {}
    if a.soundstage:
        missing = [key for key,value in libs.items() if not value]
        if missing:
            issues.append('分轨工具缺少 '+', '.join(missing))
        else:
            # Keep the current interpreter. Exclude the working folder from -c imports.
            code = 'import sys;sys.path[:]=[p for p in sys.path if p];import numpy,soundfile;from scipy import signal'
            _, err = run([sys.executable,'-E','-B','-c',code], timeout=20)
            if err:
                issues.append('分轨音频库存在但导入失败，检查当前解释器和原生库。'+err)
    notes.append('仅核对工具。没有渲染、导出或试装，能否容纳全片要按实际镜头测算')
    return dict(ok=not issues, platform=sys.platform, python=sys.version.split()[0],
                interpreter=sys.executable, tools=tools, features=support, heic=heif,
                audio_packages_found=libs, at=str(at), free_bytes=space,
                requested=dict(blender=need3d, sound=not a.silent, captions=a.captions, soundstage=a.soundstage),
                blockers=issues, notes=notes)

def doctor(a):
    info = report(a)
    if a.json:
        print(json.dumps(info, ensure_ascii=True, indent=2))
    else:
        print('本次工具检查通过' if info['ok'] else '当前制作路径需要处理，仍可讨论创意')
        print('Python', info['python'], info['interpreter'])
        for name, record in info['tools'].items():
            print(name,record['version'] or record['issue'], record['path'] or '')
        print('HEIC 解码辅助',info['heic'] or '待核')
        if info['free_bytes'] is not None:
            print('剩余 GB', round(info['free_bytes']/1e9,1),info['at'])
        print('支持',info['features'])
        for issue in info['blockers']:
            print('需处理 ·',issue)
        for note in info['notes']:
            print('说明 ·',note)
    return 0 if info['ok'] else 1
