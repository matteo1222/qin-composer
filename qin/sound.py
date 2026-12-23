"""Guqin sound built from partials: every string mode has its own pitch, level and decay, then the wooden body, the other open strings and a room answer it.
python sound.py OUT.wav"""
import numpy as np,sys,notes as NO
from scipy.signal import fftconvolve,butter,sosfilt
from scipy.io import wavfile
SR=44100;rng=np.random.default_rng(7);EV,END=NO.events();hz=lambda m:440*2**((m-69)/12)
ss=lambda x:(lambda x:x*x*(3-2*x))(np.clip(x,0,1))
# body: (Hz, width, gain). Long narrow box of paulownia over catalpa: air mode, a few low plate modes, then a broad woody rise
BODY=[(98,22,.9),(176,34,1.25),(262,48,1.0),(395,75,1.1),(560,110,.95),(790,160,.8),(1150,260,.55),(1750,420,.33)]
def body(f):
    r=.30/(1+(f/1500)**2)
    for c,w,g in BODY:r=r+g/(1+((f-c)/w)**2)*.8
    return r*np.minimum(1,(f/75)**2)
def string(m,dur,v,beta,open_,off=0.,offd=.12,vib=0.,soft=0.,glide=None,damp=1.,pure=0.):
    """one plucked note. beta: plucking point, off: slide into the note in semitones, soft: 0 nail .. 1 flesh"""
    n=int(SR*dur);t=np.arange(n)/SR;f0=hz(m);y=np.zeros(n)
    dp=.13*v*np.exp(-t/.09)                                   # tension: a hard pluck starts a few cents sharp
    if off:dp=dp+off*(1-ss((t-.015)/offd))
    q_=0.
    for a_,to,d_ in glide or ():dp=dp+(to-q_)*ss((t-a_)/d_);q_=to
    if vib:
        r=3.5+.35*np.sin(2*np.pi*.31*t+m);w=np.sin(2*np.pi*np.cumsum(r)/SR-1.2);dp=dp+vib*w*ss((t-.16)/.25)*np.exp(-t*.45)
    ph=2*np.pi*np.cumsum(f0*2**(dp/12))/SR
    a=0.;B=5.5e-5 if open_ else 9e-5
    for k in range(1,int(min(46,7800/f0))+1):
        fk=f0*k*np.sqrt(1+B*k*k);st=np.sqrt(1+B*k*k)
        lev=abs(np.sin(np.pi*k*beta))/k**(.62+.35*soft+.35*(1-v))*np.exp(-fk/(1500+2600*v-900*soft))*body(fk)
        # decay in dB per second, from the recording: open strings about 9-16, stopped about 28-34, faster for high partials
        d=(8.5 if open_ else 20.)+(4.2 if open_ else 7.5)*(fk/500)**.9;d*=damp*(1+.12*rng.normal())
        if pure:lev*=k**-pure;d*=.72
        s=d/8.686;p0=rng.uniform(0,.5);df=rng.uniform(.12,.45)
        env=.72*np.exp(-t*s*1.9)+.28*np.exp(-t*s*.62)
        y+=lev*np.sin(ph*k*st+p0)*env;y+=.22*lev*np.sin(ph*k*st+2*np.pi*df*t+p0+1.)*np.exp(-t*s*.75)
    at=.0016+.0045*soft;y*=1-np.exp(-t/at);return y*v**1.35
def band(n,lo,hi):return sosfilt(butter(2,[lo,hi],'band',fs=SR,output='sos'),rng.normal(size=n))
def knock(v,soft):
    """the finger leaving the string and the wood it wakes up"""
    n=int(SR*.35);t=np.arange(n)/SR;y=np.zeros(n)
    for f,g,d in((92,.9,.055),(171,1.,.05),(268,.6,.035),(402,.4,.022),(610,.22,.015)):y+=g*np.sin(2*np.pi*f*t+rng.uniform(0,6))*np.exp(-t/d)
    y*=.10*(1+.6*soft);y+=band(n,1400,5200)*np.exp(-t/.0035)*.10*(1-.6*soft);return y*v*np.minimum(1,t/.0008)
T=int(SR*(END+2.5));dry=np.zeros(T);nz=np.zeros(T)
def put(x,y,t):
    a=int(t*SR)
    if a<0:y=y[-a:];a=0
    y=y[:len(x)-a];x[a:a+len(y)]+=y
def scrape(t,d,st,g):
    """skin moving along silk"""
    n=int(SR*(d+.03));u=np.arange(n)/SR;w=np.sin(np.pi*np.clip(u/(d+.03),0,1))**1.5;put(nz,(band(n,700,2600)*.8+band(n,2600,6000)*.35)*w*g*min(abs(st),4)/3,t)
PAN=[-.10,-.07,-.04,0,.03,.06,.09]
for i,q in enumerate(EV):
    nx=next((z for z in EV[i+1:] if z['s']==q['s']),None)
    dur=min((nx['t']-q['t']+.012) if nx else 7.,7.);m=q.get('m',NO.OPEN[q['s']-1]+q['p']);how=q['how'];op=q['p']==0 or how=='h'
    beta={'g':.135,'t':.105,'c':.12,'z':.36,'q':.31,'u':.33,'h':.12}[how];soft={'g':.45,'t':.05,'c':.2,'z':.75,'q':.6,'u':.85,'h':.35}[how]
    if q['s']<=2:soft=min(soft+.1,1)
    ln=(nx['t']-q['t']) if nx else 3.;pa=q['path'];vib=0 if op or how=='q' or ln<.45 or pa else .075+.05*(ln>.9)
    y=string(m,dur+.05,q['v']*(1.15 if how=='h' else .72 if op else 1.),beta,op,q['o'],.10+.045*abs(q['o']) if how=='u' else .30 if q['o']<-.6 else .08 if q['o']<0 else .15,vib,soft,[(a_,to-q['p'],d_) for a_,to,d_ in pa],1.7 if how=='c' and op and dur<2 else .62 if pa else 1.,1.5 if how=='h' else 0.)
    e=int(.03*SR);k=int(dur*SR)
    if nx:y=y[:k];y[-e:]*=np.linspace(1,0,min(e,len(y)))
    j=rng.normal()*.004 if how!='c' else (.016 if q['s']==6 else 0)   # the two strings of 撮 never land exactly together
    put(dry,y,q['t']+j);put(dry,knock(q['v'],soft)*(1.3 if how in'zqu' else 1.),q['t']+j-.002)
    if q['o']:scrape(q['t']+.01,.14+(.03*abs(q['o']) if how=='u' else 0),q['o'],.010)
    pp=q['p']
    for a_,to,d_ in pa:scrape(q['t']+a_,d_,to-pp,.014);pp=to
# the hand travelling between stops is faintly audible, as on every close recording
L=[q for q in EV if q['p']>0]
for a,b in zip(L,L[1:]):
    if abs(a['end']-b['p'])>1 and b['t']-a['t']>.5:scrape(b['t']-.2,.13,b['p']-a['p'],.004)
# sympathetic strings: the mix drives every open string it is in tune with
n=int(SR*5.);t=np.arange(n)/SR;ir=np.zeros((2,n))
for s,m in enumerate(NO.OPEN):
    for k in range(1,15):
        f=hz(m)*k*np.sqrt(1+5.5e-5*k*k)*2**(rng.normal()*.02/12);d=(8+4.5*(f/500)**.9)/8.686;g=k**-.45*np.sqrt(d);pan=(s-3)*.10
        for c in(0,1):ir[c]+=g*(1+(pan if c else -pan))*np.sin(2*np.pi*f*t+rng.uniform(0,6.28))*np.exp(-t*d)
ir/=np.sqrt((ir**2).sum(1).mean());ir*=np.minimum(1,t/.004)
def lv(x):return np.sqrt((x**2).mean())
src=dry+nz;sym=np.stack([fftconvolve(src,h)[:T] for h in ir]);sym*=lv(dry)/lv(sym)*.20
# a quiet timber room: early reflections, then a tail whose highs die first
n=int(SR*2.2);t=np.arange(n)/SR;room=np.zeros((2,n))
for c in(0,1):
    for lo,hi,rt,g in((60,250,1.5,.8),(250,1000,1.45,1.),(1000,3000,1.05,.62),(3000,7000,.6,.28)):room[c]+=band(n,lo,hi)*10**(-3*t/rt)*g
    room[c]*=ss((t-.012)/.05)
    for _ in range(9):k=int(rng.uniform(.007,.055)*SR);room[c,k]+=rng.choice([-1,1])*rng.uniform(4,10)*.4
    room[c]/=np.sqrt((room[c]**2).sum())
wet=np.stack([fftconvolve(src+.7*sym[c],room[c])[:T] for c in(0,1)]);wet*=lv(dry)/lv(wet)*.30
out=np.stack([src+sym[c]+wet[c] for c in(0,1)],1);out=sosfilt(butter(2,42,'high',fs=SR,output='sos'),out,axis=0)
f=int(SR*1.8);out[-f:]*=np.linspace(1,0,f)[:,None]**1.4;out=np.tanh(out/np.abs(out).max()*1.35)
hiss=band(T,300,6000)*.00025;out+=hiss[:,None];out*=.89/np.abs(out).max()
if __name__=='__main__':wavfile.write(sys.argv[1],SR,(out*32767).astype(np.int16));print(T/SR,'rms',lv(out))
