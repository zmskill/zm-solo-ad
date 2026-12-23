"""Optional local stem composer. Requires numpy, scipy, soundfile. No preset score or sample pack.
Use with owned or permitted local audio. All positions refer to the picture's zero-based frame sheet.
"""
from pathlib import Path
from functools import lru_cache
import math
import numpy as np
import soundfile as sf
from scipy import signal
from studio import plan, inside, need
SR=48000
def sm(sec):return round(SR*sec)
def db(value):return 10.**(float(value)/20)
def peak(x):return float(np.max(np.abs(x),initial=0))
def norm(x,level):
    m=peak(x)
    need(m>1e-8,'声源是静音，无法匹配峰值')
    return x*(db(level)/m)
def trim(x,sec=0,duration=None):
    need(sec>=0 and (duration is None or duration>0),'裁切范围错误')
    return x[sm(sec):sm(sec+duration) if duration is not None else None].copy()
def pitch(x,rate):
    """Resampling changes both speed and pitch. No artificial time-stretch."""
    need(.125<=rate<=8,'检查播放速度')
    if abs(rate-1.)<1e-7:return x.copy()
    return signal.resample_poly(x,1000,round(rate*1000),axis=0)
def tone(x,hi=0,lo=0):
    y=x
    for f,typ in ((hi,'highpass'),(lo,'lowpass')):
        if f:
            need(0<f<SR/2,'截止频率越界')
            y=signal.sosfilt(signal.butter(2,f,btype=typ,fs=SR,output='sos'),y,axis=0)
    return y
def fades(x,attack=.002,release=.032):
    need(len(x)>2 and attack>=0 and release>=0,'素材或包络无效')
    a=min(len(x)//2,sm(attack));b=min(len(x)-a,sm(release))
    y=x.copy()
    if a:y[:a]*=(.5-.5*np.cos(np.linspace(0,np.pi,a)))[:,None]
    if b:y[-b:]*=(.5+.5*np.cos(np.linspace(0,np.pi,b)))[:,None]
    return y
@lru_cache(maxsize=48)
def load(path):
    p=Path(path)
    meta=sf.info(str(p))
    need(0<meta.duration<180,'长素材先截取所需片段')
    x,rate=sf.read(str(p),always_2d=True)
    need(x.shape[1] in (1,2),'仅支持单或双声道')
    if x.shape[1]==1:x=np.repeat(x,2,axis=1)
    if rate!=SR:x=signal.resample_poly(x,SR,rate,axis=0)
    x.setflags(write=False)
    return x
def root_note(path,base_midi,note_midi,duration):
    x=load(path)
    first=np.flatnonzero(np.max(abs(x),axis=1)>peak(x)*.038)
    need(len(first)>0,'乐器样本无起音')
    x=x[max(0,int(first[0]) - sm(.004)):]
    ratio=2**((note_midi-base_midi)/12)
    return pitch(x[:sm((duration+.04)*ratio)],ratio)[:sm(duration)]
def space(x,tail=.25,wet_db=-20,seed=194):
    need(.04<tail<5,'检查空间长度')
    rng=np.random.default_rng(seed)
    t=np.arange(sm(tail))/SR
    ir=rng.normal(0,1,(len(t),2))*np.exp(-6.91*t[:,None]/tail)*np.clip((t[:,None]-.009)/.008,0,1)
    ir=tone(ir,170,5400)
    ir/=np.maximum(1e-7,np.sqrt((ir*ir).sum(axis=0)))
    for ch in [0,1]:
        for ms,amount in [(.012,.5),(.021,.31),(.036,.18)]:
            ir[sm(ms+rng.uniform(-.001,.001)),ch]+=amount
    return x+db(wet_db)*signal.fftconvolve(x,ir,axes=0)[:len(x)]
class Stage:
    def __init__(self,project):
        self.root=Path(project).resolve()
        cfg=plan(self.root)
        need(not cfg.get('silent'),'静音项目无需配乐')
        self.fps=cfg['fps'];self.n=sm(cfg['frames']/self.fps)
        self.stems={}
    def at(self,name,frame,x,peak_db,pan=0.,offset=0.,attack=.002,release=.024,hi=0,lo=0):
        need(-1<=pan<=1 and -140<=peak_db<=0,'检查声像和峰值')
        need(x.ndim==2 and x.shape[1]==2,'需立体声阵列')
        first=sm(frame/self.fps+offset)
        src=max(-first,0);first=max(0,first)
        count=min(self.n-first,len(x)-src)
        need(count>2,'声音事件在画面外')
        if name not in self.stems:self.stems[name]=np.zeros((self.n,2))
        y=norm(fades(tone(x[src:src+count],hi,lo),attack,release),peak_db)
        self.stems[name][first:first+count]+=y*np.array([math.sqrt(1-pan),math.sqrt(1+pan)])
    def save(self,name,rel,ceiling=None,room=None,release=.07):
        dest=inside(self.root,rel)
        need(dest.suffix.lower()=='.wav' and not dest.exists(),'换用新的 WAV 文件名')
        x=self.stems[name]
        if room:x=space(x,**room)
        x=fades(x,.001,release)
        if ceiling is not None:x=norm(x,ceiling)
        need(1e-8<peak(x)<1,'声轨静音或过载')
        dest.parent.mkdir(exist_ok=True,parents=True)
        with dest.open('xb') as f:sf.write(f,x,SR,subtype='PCM_24',format='WAV')
        print(dest.name,'peak',round(20*math.log10(peak(x)),1))
