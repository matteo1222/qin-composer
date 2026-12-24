"""Seven strings, a board, a bridge and a body, stepped in time: the sound comes out of the motion, nothing is a recorded or drawn partial.
  python physics.py SCORE.qin OUT.wav

Every string moves in two directions (w up and down, u across the strings) on a grid:
  mass * acceleration = tension * curvature - stiffness - losses + forces
* tension rises when the string is stretched, so a hard pluck starts sharp and its partials feed each other
* the board lies under the string, close to it near a stopping finger, so a wide swing hits the wood and rattles (煞音)
* a pluck is a nail that lands on the string, drags over its winding for some 20 ms, slips in jerks and lets go; flesh lets go more slowly
* the left hand is a point that holds the string on the board; it moves, and the winding of the string rubs under it
* all strings end on one bridge that drives the body and is moved by it, so the other strings answer by themselves
"""
import json,os,numpy as np,numba as nb
from scipy.signal import fftconvolve
SR=44100;L=1.10;HB=.0145                                               # string length, bridge height over the board (metres)
F0=[65.4,73.4,87.3,98.,110.,130.8,146.8]
CT=16                                                                  # control values every 16 samples
@nb.njit(fastmath=True,cache=True)
def run(steps,NN,h,mu,T0,EA,kap,s0,s1,W,U,XF,PRESS,TOUCH,RUB,PN,PT,PF,PX,PA,PR,PW,wm,zm,fz,fy,mm,rad,nail,slip,PN2,holdv,holdu,flesh,restit,KN,KT,KA,out,seed):
    k=1/SR;S=len(NN);M=len(wm);M_=W.shape[2];q=np.zeros(M);qd=np.zeros(M);yb=0.;yu=0.;np.random.seed(seed);buzz=0;ph=np.zeros(S);nl=np.zeros(S);acc=np.zeros(4)
    SL=6;lt=np.zeros((S,SL));lw=np.zeros((S,SL));last_=np.ones(S);nz=np.zeros(S);nz2=np.zeros(S);ph_=np.zeros(S);tailn=int(.02*SR)
    for n in range(steps):
        c=n//CT;a_=(n%CT)/CT;Fz=0.;Fy=0.;Ff=0.;air=0.
        for s in range(S):
            N=NN[s];w=W[s,1];wp=W[s,0];wn=W[s,2];u=U[s,1];up_=U[s,0];un=U[s,2]
            w[0]=yb;u[0]=yu
            if n%4==0:                                                   # how much longer the bent string is
                z=0.
                for i in range(N):z+=(w[i+1]-w[i])**2+(u[i+1]-u[i])**2
                nl[s]=z/(2*h[s]*L)
            T=T0[s]+EA[s]*nl[s];g=k*k/mu[s];A=T*g/h[s]**2;B=kap[s]**2*k*k/h[s]**4;d0=s0[s]*k;D=2*s1[s]*k/h[s]**2;iv=1/(1+d0)
            xf=XF[s,c]*(1-a_)+XF[s,c+1]*a_;pr=PRESS[s,c];tc=TOUCH[s,c]
            for i in range(2,N-1):
                l1=w[i+1]-2*w[i]+w[i-1];wn[i]=(2*w[i]-(1-d0)*wp[i]+A*l1-B*(w[i+2]-4*w[i+1]+6*w[i]-4*w[i-1]+w[i-2])+D*(l1-(wp[i+1]-2*wp[i]+wp[i-1])))*iv
            for i in range(2,N-1):
                l1=u[i+1]-2*u[i]+u[i-1];un[i]=(2*u[i]-(1-d0)*up_[i]+A*l1-B*(u[i+2]-4*u[i+1]+6*u[i]-4*u[i-1]+u[i-2])+D*(l1-(up_[i+1]-2*up_[i]+up_[i-1])))*iv
            for i in (1,N-1):
                l1=w[i+1]-2*w[i]+w[i-1];wn[i]=(2*w[i]-(1-d0)*wp[i]+A*l1+D*(l1-(wp[i+1]-2*wp[i]+wp[i-1])))*iv
                l1=u[i+1]-2*u[i]+u[i-1];un[i]=(2*u[i]-(1-d0)*up_[i]+A*l1+D*(l1-(up_[i+1]-2*up_[i]+up_[i-1])))*iv
            wn[N]=0.;un[N]=0.
            # plucks: the nail lands on the string, drags across its winding, slips in a few jerks, lets go
            for j in range(PN[s]):
                m=n-PT[s,j];up=PR[s,j,0];rl=PR[s,j,1]
                if m==-up:
                    for i in range(SL):lt[s,i]=-abs(np.random.normal())*slip[0]*SR;lw[s,i]=slip[1]*np.random.random()
                if -up<=m<=rl+tailn:
                    v_=(m+up)/up;e=v_*v_*(3-2*v_) if m<0 else 0.;hold_=e if m<0 else 0.
                    if m<0:
                        g_=1.
                        for i in range(SL):
                            if m>lt[s,i]:g_-=lw[s,i]*min(1.,(m-lt[s,i])/rl)/SL
                        e*=g_;last_[s]=g_
                    elif m<=rl:e=last_[s]*(.5+.5*np.cos(np.pi*m/rl))
                    t1=(m+up)/SR;t2=m/SR;z=np.random.normal();nz[s]+=nail[4]*(z-nz[s]);z=z-nz[s];z,nz2[s]=z-nz2[s],z                         # scratch: bright noise
                    en=nail[0]*np.exp(-t1/.0012)+(nail[1]*(.4+.6*abs(np.sin(ph_[s]))) if m<0 else 0.)+nail[2]*np.exp(-(t2/.0018)**2 if t2<0 else -t2/.004);ph_[s]+=.004+.02*np.random.random()
                    nf=PF[s,j]*en*z*PN2[s,j]
                    f=PF[s,j]*e+nf;air+=nf
                    x0=PX[s,j]/h[s];wd=PW[s,j]/h[s];lo=max(1,int(x0-3*wd-1));hi=min(N-1,int(x0+3*wd+2));z=0.
                    for i in range(lo,hi):z+=np.exp(-.5*((i-x0)/wd)**2)
                    ca=np.cos(PA[s,j]);sa=np.sin(PA[s,j]);dm=.10*min(1.,(m+up)/60) if m<0 else 0.
                    for i in range(lo,hi):
                        v=np.exp(-.5*((i-x0)/wd)**2);fo=f*v/z*k*k/(mu[s]*h[s]);wn[i]+=fo*ca;un[i]+=fo*sa   # the finger also stops what was still sounding
                        wn[i]-=dm*v*(wn[i]-wp[i]);un[i]-=dm*v*(un[i]-up_[i])
            # the left hand
            if pr>0 or tc>0:
                p=xf/h[s];i0=min(max(int(p),1),N-3);fr=p-i0
                c0=-fr*(fr-1)*(fr-2)/6;c1=(fr+1)*(fr-1)*(fr-2)/2;c2=-(fr+1)*fr*(fr-2)/2;c3=(fr+1)*fr*(fr-1)/6;cc=c0*c0+c1*c1+c2*c2+c3*c3
                if pr>0:
                    a=c0*wn[i0-1]+c1*wn[i0]+c2*wn[i0+1]+c3*wn[i0+2];b=c0*un[i0-1]+c1*un[i0]+c2*un[i0+1]+c3*un[i0+2];fw=pr*holdv*a/cc;fu=pr*holdu*b/cc
                    if RUB[s,c]!=0.:                                     # ridges of the winding pass under the finger
                        v=abs(XF[s,c+1]-XF[s,c])*SR/CT;ph[s]+=2*np.pi*v/.00028*k*(1+.25*np.random.normal());vv=min(v,1.6)
                        fr_=RUB[s,c]*vv*(np.sin(ph[s])+.45*np.sin(2*ph[s])+.8*np.random.normal());fw-=fr_*.35*k*k/(mu[s]*h[s]);fu-=fr_*k*k/(mu[s]*h[s]);Ff+=fr_*.6
                    wn[i0-1]-=fw*c0;wn[i0]-=fw*c1;wn[i0+1]-=fw*c2;wn[i0+2]-=fw*c3;un[i0-1]-=fu*c0;un[i0]-=fu*c1;un[i0+1]-=fu*c2;un[i0+2]-=fu*c3
                    Ff+=fw*mu[s]*h[s]/(k*k)*.5
                    for i in range(i0+3,N):wn[i]-=.05*pr*(wn[i]-wp[i]);un[i]-=.05*pr*(un[i]-up_[i])
                    m=int(.012/h[s])+1
                    for i in range(max(1,i0-m),i0+3):wn[i]-=flesh*pr*(wn[i]-wp[i]);un[i]-=flesh*pr*(un[i]-up_[i])
                    ge=HB/max(p,1.)                                       # the board: the string slopes from the bridge down to the finger
                    for i in range(max(2,int(p*.45)),i0-1):
                        gap=HB-ge*i+.00025
                        if wn[i]<-gap:wn[i]=-gap+(wn[i]+gap)*restit;buzz+=1
                if tc>0:
                    m=max(1,int(.006/h[s]))
                    for i in range(max(1,i0-m),min(N,i0+m+1)):wn[i]-=tc*(wn[i]-wp[i]);un[i]-=tc*(un[i]-up_[i])
            if pr==0:
                gs=(HB-.004)/N
                for i in range(int(N*.55),N-2):
                    gap=HB-gs*i
                    if wn[i]<-gap:wn[i]=-gap+(wn[i]+gap)*restit;buzz+=1
            Fz+=T*(w[1]-w[0])/h[s];Fy+=T*(u[1]-u[0])/h[s]
            W[s,0]=w;W[s,1]=wn;U[s,0]=u;U[s,1]=un
        for j in range(len(KN)):                                         # finger on wood
            if KT[j]<=n<KT[j]+KN[j]:Ff+=KA[j]*np.sin(np.pi*(n-KT[j])/KN[j])**2
        yb=0.;yu=0.;o0=0.;o1=0.
        for m in range(M):
            f=fz[m]*(Fz+Ff)+fy[m]*Fy;qd[m]+=k*(f/mm[m]-2*zm[m]*wm[m]*qd[m]-wm[m]**2*q[m]);q[m]+=k*qd[m];yb+=fz[m]*q[m];yu+=fy[m]*q[m];o0+=rad[0,m]*qd[m];o1+=rad[1,m]*qd[m]
        o0+=nail[3]*air;o1+=nail[3]*air;out[0,n]=o0;out[1,n]=o1;out[2,n]=Fz;out[3,n]=Fy
    return buzz
DEF=dict(TEN=72.,EA=9000.,s0=[0.257, 0.282, 0.814, 0.823, 0.822, 1.334, 1.581],s1=[0.001089, 0.001017, 0.000697, 0.00139, 0.001181, 0.000795, 0.000834],B=1.5e-5,flesh=.0022,holdv=1.,holdu=1.,restit=.15,rub=.011,force=6.,tap=1.2,nail=(0.178,0.00609,0.151,0,0.15),slip=(0.002345,1.9),contact=.022,csd=.004,seed=3,side=.45,ang=.9)
BODY=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'body.json')))
def body(C):
    """the modes of a real guqin box, driven at the bridge (body.json: where they come from is in docs/PHYSICS.md)"""
    f,Q,a,r=(np.array(BODY[k],float) for k in 'fQar');M=len(f);g=np.random.default_rng(C['seed'])
    fy=C['side']*g.uniform(.5,1.4,M)*g.choice([-1,1],M);return 2*np.pi*f,.5/Q,np.ones(M),fy,1/a,r/a
SOFT={'g':.5,'t':.05,'c':.25,'z':.6,'q':.15,'h':.2,'m':.45,'i':.08,'d':.65,'a':.15,'b':.05,'o':.3}
PLACE={'g':.105,'t':.085,'c':.095,'h':.09,'m':.09,'i':.10,'d':.115,'a':.11,'b':.075,'o':.075}
ss=lambda x:(lambda x:x*x*(3-2*x))(np.clip(x,0,1))
glide=lambda x:1-(1-np.clip(x,0,1))**2.2                                # a slide into a note starts fast and settles slowly
def score(ev,opens,end,damps=(),C=DEF):
    """events of qinpu.parse -> what both hands do to the seven strings
    an event may also carry stop: seconds after the pluck at which the string is silenced"""
    R=SR/CT;n=int((end)*R)+3;t=np.arange(n)/R;XF=np.full((7,n),L*.6);PR=np.zeros((7,n));TC=np.zeros((7,n));RUB=np.zeros((7,n));PL=[[] for _ in range(7)];K=[];rg=np.random.default_rng(5)
    pos=lambda p:L*2**(-np.asarray(p,float)/12);ix=lambda x:int(np.clip(x*R,0,n-1))
    by=[[e for e in ev if e['s']==s+1] for s in range(7)];stops=sorted((e['t'],float(pos(e['p'])),e['s']) for e in ev if e['p']>0 and e['how']!='h')
    for s in range(7):
        cur=None                                                         # place where the finger rests, None = open
        for j,e in enumerate(by[s]):
            nx=by[s][j+1]['t'] if j+1<len(by[s]) else end;how=e['how'];t0=e['t']+(0 if how in'cu' else rg.normal()*.002);a=ix(t0)
            if how=='h':
                x=float(pos(e['p']));PR[s,ix(t0-.04):]=0;i0,i1=ix(t0-.025),ix(t0+.055);XF[s,i0:]=x;TC[s,i0:i1]=.12;cur=None
            elif e['p']==0:
                b=ix(t0+(.004 if how=='z' else -.012));PR[s,b:]=0
                if cur is not None and how!='z':TC[s,ix(t0-.03):b]=.05
                cur=None
            else:
                near=min((T for T,x,S in stops if T>t0+.03 and T<nx-.02 and S!=s+1 and abs(x-float(pos(e['end'])))>.10),default=None)
                off=nx if near is None else max(near-.05,t0+.12);b=ix(off);p=np.full(n-a,float(e['p']));u=t[a:]-t0
                if how!='u':
                    if e['o']:p+=e['o']*(1-(glide if (e.get('od') or 0)>.1 else ss)(u/(e.get('od') or (.30 if e['o']<-.6 else .08 if e['o']<0 else .15))))
                elif cur is not None:p+=e['o']*(1-ss(u/(.10+.045*abs(e['o']))))
                q=e['p']
                for a_,to,d_ in e['path']:p+=(to-q)*ss((u-a_)/d_);q=to
                ln=off-t0;vb=e.get('vib') or ((.10,3.6) if ln>.6 and not e['path'] and how!='q' else None)
                if vb:p+=vb[0]*np.sin(2*np.pi*vb[1]*u-1.2)*ss((u-.16)/.25)*np.exp(-u*.4)
                first=float(p[0])
                if cur is not None and how not in'uqy':                    # travel to the next stop, lightly pressed
                    d=min(.10,.5*(t0-last));i0=ix(t0-d);w=ss((t[i0:a]-t[i0])/max(d*.8,.01));XF[s,i0:a]=cur+(float(pos(first))-cur)*w;PR[s,i0:a]=np.where(w<.98,.25,1.)
                elif how!='y':                                             # onto an open string: the flesh first quiets it, then presses; a sudden full press would hit a ringing string
                    d=min(.05,.5*(t0-by[s][j-1]['t'])) if j else .05;i0=ix(t0-d);w=(t[i0:a]-t[i0])/max(d,1e-3);XF[s,i0:a]=float(pos(first));TC[s,i0:a]=np.maximum(TC[s,i0:a],.05*(w<.7));PR[s,i0:a]=ss((w-.4)/.5)**2
                else:XF[s,ix(t0-.03):a]=float(pos(first));PR[s,a-1:a]=1.
                XF[s,a:]=pos(p);PR[s,a:]=1.;RUB[s,a:]=1.;PR[s,b:]=0;RUB[s,b:]=0
                if near is not None:TC[s,b:ix(off+.05)]=.04
                if how!='u':K.append((t0-(.03 if how!='y' else 0),.004,C['tap']*(.35*e['v'] if how!='y' else 5.*e['v'])))
                cur=float(pos(q)) if near is None else None;last=t0+(max([a_+d_ for a_,_,d_ in e['path']],default=0))
            if e.get('stop') and t0+e['stop']<nx-.05:                        # a hand laid on this one string makes it silent
                i0,i1=ix(t0+e['stop']),ix(t0+e['stop']+.1);PR[s,i0-2:]=0;RUB[s,i0-2:]=0;XF[s,i0:]=.2;TC[s,i0:i1]=.06;cur=None
            if how not in'uy':
                so=SOFT[how];x=PLACE.get(how) or (float(pos(e['p']))-.03 if how=='q' else float(pos(by[s][j-1]['p']))-.02 if j else .3);x*=1 if how in'zq' else rg.uniform(.93,1.07);v=e['v']
                PL[s].append((t0,C['force']*v**1.35*(.55 if how in'zq' else 1)*(1.25 if how=='h' else 1),x,C['ang']+rg.uniform(-.12,.12),float(np.clip(rg.normal(C['contact'],C['csd']),.006,.03)) if j==0 else float(min(np.clip(rg.normal(C['contact'],C['csd']),.006,.03),.35*(t0-by[s][j-1]['t'])+.002)),.0001+.0002*so,.001+.003*so))
    for d in damps:                                                      # the palm lies on all strings; a finger that held one lets go until its next note
        TC[:,ix(d):ix(d+.12)]=.15;XF[:,ix(d):ix(d+.12)]=.2;K.append((d,.012,6.))
        for s in range(7):PR[s,max(0,ix(d)-2):max(ix(d+.12),ix(min((e['t'] for e in by[s] if e['t']>d),default=end)-.13))]=0
    return XF,PR,TC,RUB*C['rub'],PL,K
def _part(a):
    """one stretch of the piece, sample n0 to n1, after a run-up that lets the strings get going"""
    n0,n1,pre,opens,(XF,PR,TC,RUB,PL,K),C=a;k=1/SR;f=np.array([440*2**((m-69)/12) for m in opens]);s1=np.array(C['s1']);b0=n0-pre
    kap=np.sqrt(C['B'])*2*L*L*f/np.pi;c=2*L*f/np.sqrt(1+C['B']);z=(c*k)**2*1.10+4*s1*k;h=np.sqrt((z+np.sqrt(z**2+16*kap**2*k*k))/2);NN=np.floor(L/h).astype(np.int64);h=L/NN;mu=C['TEN']/c**2;M=NN.max()+3;W=np.zeros((7,3,M));U=np.zeros((7,3,M));wm,zm,fz,fy,mm,rad=body(C)
    PL=[[q for q in p if b0<q[0]*SR-q[4]*SR and q[0]*SR<n1+2000] for p in PL];J=max(1,max(len(p) for p in PL));PN=np.array([len(p) for p in PL]);PT=np.zeros((7,J),np.int64);PF,PX,PA,PW=(np.zeros((7,J)) for _ in range(4));PRR=np.ones((7,J,2),np.int64)
    for s,p in enumerate(PL):
        for j,(t0,F,x,g,up,rl,w) in enumerate(p):PT[s,j]=int(t0*SR)-b0;PF[s,j]=F;PX[s,j]=x;PA[s,j]=g;PRR[s,j]=(int(up*SR),max(3,int(rl*SR)));PW[s,j]=w
    K=[q for q in K if b0<=q[0]*SR<n1] or [(-9.,.004,0.)];steps=n1-b0;out=np.zeros((4,steps),np.float32)
    b=run(steps,NN,h,mu,np.full(7,C['TEN']),np.full(7,C['EA']),kap,np.array(C['s0']),s1,W,U,XF,PR,TC,RUB,PN,PT,PF,PX,PA,PRR,PW,wm,zm,fz,fy,mm,rad,np.array(C['nail']),np.array(C['slip']),1.2-.4*np.clip((PW-.001)/.003,0,1),C['holdv'],C['holdu'],C['flesh'],C['restit'],np.array([int(x[1]*SR) for x in K]),np.array([int(x[0]*SR)-b0 for x in K]),np.array([x[2] for x in K]),out,1)
    return out[:,pre:],b
def play(ev,opens,end,damps=(),C=DEF,tail=2.5,jobs=None):
    """-> left, right, and the two bridge forces, before the room"""
    from multiprocessing import get_context
    end=end+tail;S=score(ev,opens,end,damps,C);n=(int(end*SR)//CT-1)*CT;jobs=jobs or os.cpu_count();m=max(1,min(jobs,int(end/12)));cut=[int(n*i/m)//CT*CT for i in range(m+1)];X=int(.02*SR);A=[]
    for a,b in zip(cut,cut[1:]):
        pre=min(a,int(6*SR)//CT*CT);b=min(n,b+(X//CT+1)*CT);i,j=(a-pre)//CT,b//CT+2;A.append((a,b,pre,opens,(*[z[:,i:j].copy() for z in S[:4]],S[4],S[5]),C))
    if m==1:R=[_part(A[0])]
    else:
        with get_context('fork').Pool(m) as p:R=p.map(_part,A,chunksize=1)
    out=np.zeros((4,n),np.float32);w=np.linspace(0,1,X)
    for i,((a,b,*_),(y,_b)) in enumerate(zip(A,R)):
        y=y.copy()
        if i:y[:,:X]*=w
        if i<m-1:y[:,b-a-(b-cut[i+1]):b-a-(b-cut[i+1])+X]*=1-w;y=y[:,:cut[i+1]-a+X]
        out[:,a:a+y.shape[1]]+=y
    return out,sum(r[1] for r in R)

ROOM=dict(seed=57,early=(.05,-6.),wet=-14.,t=[.8,.8,.7,.5])                                       # dB, and seconds to fade by 60 dB in four bands
def _tone(n=8192):
    """what the modes miss: the measured loudness of single partials against the simulated ones, as a filter without added delay"""
    f=np.fft.rfftfreq(4*n,1/SR);g,d=BODY['eq'];L=np.interp(f,np.r_[1,30,g,8000,22050],np.r_[-6,-3,d,0,0])*np.log(10)/20;w=np.zeros(4*n);w[0]=1;w[1:2*n]=2;w[2*n]=1
    h=np.fft.irfft(np.exp(np.fft.rfft(np.fft.irfft(L)*w)))[:n];h[-n//4:]*=np.linspace(1,0,n//4);return h
def finish(o,room=ROOM):
    """what the box radiates -> the same in a room, stereo"""
    y=o[:2]/np.abs(o[:2]).max()
    if 'eq' in BODY:h=_tone();y=np.stack([fftconvolve(c,h)[:len(c)] for c in y])
    r=np.random.default_rng(room.get('seed',1));n=int(1.6*SR);t=np.arange(n)/SR;q=np.fft.rfftfreq(n,1/SR);out=[]
    if room.get('early'):                                                # table, walls and the wood itself: dense first reflections blur the pulse of every period
        T,w=room['early'];h=r.normal(size=(2,int(2*T*SR)))*10**(-3*np.arange(int(2*T*SR))/SR/T);h[:,:30]=0;h*=10**(w/20)/np.sqrt((h**2).sum(1))[:,None];y=np.stack([c+fftconvolve(c,x)[:len(c)] for c,x in zip(y,h)])
    m=y.mean(0)
    for c in range(2):
        x=np.zeros(n)
        for (lo,hi),T in zip(((60,250),(250,1000),(1000,4000),(4000,12000)),room['t']):
            z=np.fft.rfft(r.normal(size=n));z[(q<lo)|(q>=hi)]=0;x+=np.fft.irfft(z,n)*10**(-3*t/T)
        x*=np.clip((t-.008)/.02,0,1);out.append(y[c]+fftconvolve(.75*m+.25*y[c],x/np.sqrt((x**2).sum())*10**(room['wet']/20))[:len(m)])
    y=np.stack(out);return (y/np.abs(y).max()*.8).astype(np.float32)
if __name__=='__main__':
    import sys,qinpu
    from scipy.io import wavfile
    Q=qinpu.parse(sys.argv[1]);o,b=play(Q['ev'],Q['open'],Q['end'],Q.get('damps',()));wavfile.write(sys.argv[2],SR,finish(o).T);print(f'{o.shape[1]/SR:.1f} s, {b} touches of the board')
