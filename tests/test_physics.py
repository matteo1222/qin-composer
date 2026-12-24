"""the simulated string is in tune, rings like a guqin string, and does not blow up"""
import os,sys,numpy as np
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','qin'));import physics as P
OPEN=[36,38,41,43,45,48,50]
def ev(s,p,how='g',v=.6,t=.1,**k):return dict(dict(s=s,p=p,how=how,v=v,t=t,o=0.,path=[],end=p),**k)
def pitch(y,f0,a,n=32768):
    m=np.abs(np.fft.rfft(y[a:a+n]*np.hanning(n),1<<19));f=np.fft.rfftfreq(1<<19,1/P.SR);w=(f>f0*.94)&(f<f0*1.06);return 1200*np.log2(f[w][m[w].argmax()]/f0)
def test_pitch_and_decay():
    for s,p in((1,0),(4,0),(7,0),(3,7),(6,12)):
        o,_=P.play([ev(s,p)],OPEN,2.,jobs=1);y=o[:2].mean(0);assert np.isfinite(y).all()
        assert abs(pitch(y,440*2**((OPEN[s-1]+p-69)/12),int(.3*P.SR)))<15
        r=lambda t:np.sqrt((y[int(t*P.SR):int((t+.3)*P.SR)]**2).mean());d=20*np.log10(r(.3)/r(1.3));assert 2<d<30,(s,p,d)
def test_hard_pluck_and_finish():
    o,_=P.play([ev(1,0,v=1.),ev(5,7,'g',1.,.9,o=-2.,od=.2)],OPEN,2.,jobs=1);y=P.finish(o);assert y.shape[0]==2 and np.isfinite(y).all() and .79<np.abs(y).max()<.81
def test_palm_and_stopped_string():
    e=[ev(1,12,v=.7),ev(7,7,v=.7),ev(1,9,t=1.2,v=.7)];o,_=P.play(e,OPEN,2.,damps=(.8,),jobs=1);assert np.isfinite(o).all()
    r=lambda o,t:np.sqrt((o[2:,int(t*P.SR):int((t+.1)*P.SR)]**2).mean())
    a,_=P.play([ev(4,5)],OPEN,2.,jobs=1);b,_=P.play([ev(4,5,stop=.6)],OPEN,2.,jobs=1);assert np.isfinite(b).all() and r(b,1.2)<.3*r(a,1.2)
