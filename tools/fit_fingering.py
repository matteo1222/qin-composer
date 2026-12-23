"""Fit the weights of qin/fingering.py on scores whose fingering comes from a real tablature, and report how well it does.
python tools/fit_fingering.py score.qin[:first_n_notes] ...      each piece is tested with weights fitted on the others"""
import sys,os,random
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'))
import qinpu,fingering as F
def load(arg):
    path,_,n=arg.partition(':');P=qinpu.parse(path);g={}
    for e in P['ev'][:int(n) if n else None]:g.setdefault(round(e['t'],2),[]).append(e)
    notes,gold=[],[];T=sorted(g)
    for i,t in enumerate(T):
        es=g[t];o=P['open']
        kind=lambda e:'h' if e['how']=='h' else 'u' if e['how']=='u' else 'o' if e['p']==0 else 's'
        m=[round(e.get('m',o[e['s']-1]+e['p'])) for e in es];notes.append((m,all(e['how']=='h' for e in es),(T[i+1] if i+1<len(T) else t+1)-t))
        gold.append({mm:(kind(e),e['s']-1,round(e['p'])) for mm,e in zip(m,es)})
    return os.path.basename(path),notes,gold,P['open']
def score(piece,w):
    _,notes,gold,o=piece;s=k=n=tp=u=0
    for ch,g in zip(F.solve(notes,o,w,30),gold):
        for how,st,p,m in ch:
            q=g.get(round(m))
            if q is None:continue
            n+=1;s+=q[1]==st;k+=q[0]==how;tp+=how==q[0]=='u';u+=(how=='u')+(q[0]=='u')
    return s,k,n,2*tp,u
def greedy(piece):
    """the obvious rule: an open string if there is one, else the stop nearest the 7th 徽"""
    _,notes,gold,o=piece;s=n=0
    for (ms,h,_),g in zip(notes,gold):
        for m in ms:
            a=F.options(m,o,h);
            if not a:continue
            b=min(a,key=lambda x:(x[0]=='s',abs(x[2]-(7 if x[0]=='h' else 12))));n+=1;s+=b[1]==g[m][1]
    return s,n
def fit(P,tries=250,seed=0):
    r=random.Random(seed);best=dict(F.WEIGHTS)
    def obj(w):                                                            # right string, right technique, and slides found (F1): without the last one, rare slides are simply dropped
        A=[score(p,w) for p in P];return sum((a[0]+.5*a[1])/a[2] for a in A)/len(A)+.5*sum(a[3] for a in A)/max(1,sum(a[4] for a in A))
    bv=obj(best)
    for i in range(tries):
        w=dict(best)
        for key in r.sample(list(w),r.choice((1,1,2,3))):w[key]=max(-2,w[key]*r.choice((.5,.7,1.4,2))+r.choice((0,0,-.3,.3)))
        v=obj(w)
        if v>bv:best,bv=w,v
    return best
if __name__=='__main__':
    P=[load(a) for a in sys.argv[1:]];tot=[0]*5;gt=[0,0]
    for i,p in enumerate(P):
        w=fit(P[:i]+P[i+1:],80);a=score(p,w);g=greedy(p);tot=[x+y for x,y in zip(tot,a)];gt=[x+y for x,y in zip(gt,g)]
        print(f'{p[0]:24} string {a[0]/a[2]:.2f}  technique {a[1]/a[2]:.2f}  greedy string {g[0]/g[1]:.2f}  n={a[2]}',flush=True)
    print(f'held-out total: string {tot[0]/tot[2]:.3f} technique {tot[1]/tot[2]:.3f} slides F1 {tot[3]/tot[4]:.2f}; greedy string {gt[0]/gt[1]:.3f}; n={tot[2]}')
    print('weights fitted on all:',{k:round(v,2) for k,v in fit(P,100).items()})
