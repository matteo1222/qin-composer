"""Do the model's drafts look like real pieces, and does the critic know a good one? python tools/evaluate.py model.pt pieces.json [n]
Compares four kinds of music on the same critic: pieces the model never saw, the model's drafts, drafts from a 4-gram, and real pieces with their bars shuffled."""
import sys,os,json,random,statistics
sys.path[:0]=[os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'),os.path.dirname(os.path.abspath(__file__))]
from collections import Counter,defaultdict
from multiprocessing import Pool
import torch,critic
from model import encode,decode,generate
from train import HELD
from compose import load,known,longest_copy
from csmt2qin import opens

def excerpts(P,bars=(24,48),each=12,seed=1):
    """stretches of real pieces about as long as a draft"""
    r=random.Random(seed);out=[]
    for p in P:
        for _ in range(each):
            n=r.randint(*bars);flat=[(i,b) for i,s in enumerate(p['sections']) for b in s];a=r.randint(0,max(0,len(flat)-n));cut={}
            for i,b in flat[a:a+n]:cut.setdefault(i,[]).append(b)
            q=dict(p,sections=list(cut.values()))
            if critic.features(q):out.append(q)
    return out
PLAN=['SEC_first_n','SEC_mid_n','SEC_last_n']
class NGram:
    """stands in for the transformer: same rules, same sampler, no long memory"""
    b=[]
    def __init__(s,seqs,n):
        s.n,s.C,s.h=n,[defaultdict(Counter) for _ in range(4)],[]
        for t in seqs:
            for i in range(len(t)):
                for k in range(4):
                    if i>=k:s.C[k][tuple(t[i-k:i])][t[i]]+=1
    def eval(s):s.h=[];return s
    def __call__(s,x,caches,at):
        s.h.append(int(x));p=torch.full((s.n,),1/s.n)
        for k in range(4):
            c=s.C[k].get(tuple(s.h[len(s.h)-k:]))
            if c:
                N,T=sum(c.values()),len(c);q=torch.zeros(s.n)
                for i,v in c.items():q[i]=v
                p=(q+T*p)/(N+T)
        return p.log()[None,None]
def make(a):
    kind,path,pieces,seed=a;global M
    try:M
    except NameError:torch.set_num_threads(1);m,V=load(path);M=dict(model=m,V=V,gram=NGram([encode(p,V) for p in json.load(open(pieces)) if p['name'] not in HELD],len(V)))
    return decode(generate(M[kind],M['V'],opens('正调'),5,PLAN,(8,14),.9,.95,seed),M['V'])
def shuffled(q,r=random.Random(5)):
    B=[b for s in q['sections'] for b in s];r.shuffle(B);ns=[c[1] for b in B for c in b];r.shuffle(ns);it=iter(ns);return dict(q,sections=[[[(c[0],next(it)) for c in b] for b in B]])
def auc(good,bad):return sum((a>b)+.5*(a==b) for a in good for b in bad)/len(good)/len(bad)
if __name__=='__main__':
    path,pieces=sys.argv[1:3];n=int(sys.argv[3]) if len(sys.argv)>3 else 60;P=json.load(open(pieces));K=known([p for p in P if p['name'] not in HELD])
    held=excerpts([p for p in P if p['name'] in HELD],each=max(1,n//8),seed=9)
    with Pool() as p:S=dict(held=held,model=p.map(make,[('model',path,pieces,i) for i in range(n)]),gram=p.map(make,[('gram',path,pieces,i) for i in range(n)]))
    S['shuffled']=[shuffled(q) for q in held];ends=lambda q:2*(1-critic.features(q)['close'])+1-critic.features(q)['last_long'] if critic.features(q) else 0     # excerpts do not end like whole pieces, so leave endings out
    R={k:[critic.score(q)+ends(q) for q in v] for k,v in S.items()}
    for k,v in S.items():
        f=[critic.features(q) for q in v];f=[x for x in f if x];c=sorted(longest_copy(q,K) for q in v)
        print(f'{k:9} n={len(v)} critic median {statistics.median(R[k]):.2f}  longest run also in the training pieces: median {c[len(c)//2]} max {c[-1]} notes  '+' '.join(f'{x}={statistics.mean(y[x] for y in f):.2f}' for x in('step','leap','motif','theme','bar_repeat','rhythm','slides')))
    print('critic tells held-out from shuffled %.2f, from 4-gram %.2f, from model %.2f (1 = always, 0.5 = cannot tell)'%tuple(auc(R['held'],R[k]) for k in('shuffled','gram','model')))
