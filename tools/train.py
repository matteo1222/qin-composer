"""Train the composing model on pieces.json (from tools/csmt2qin.py), and compare it with an n-gram baseline on pieces it never saw.
python tools/train.py pieces.json out.pt [--steps 3000] [--likes ranking.csv] [--all]    --all trains on every piece (for the final model)"""
import sys,os,json,math,random,argparse,time,csv
from collections import Counter,defaultdict
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'))
import torch,torch.nn.functional as Fn
from model import Vocab,encode,Composer
HELD=['平沙落雁','良宵引','酒狂','阳关三叠','鸥鹭忘机','秋塞吟','风雷引','楚歌']
KIND={'P':'pitch','L':'length','o':'move','s':'move','u':'move','h':'move'}
def ngram(train,test,n,order=4):
    """interpolated n-gram (Witten-Bell), nats per token"""
    C=[defaultdict(Counter) for _ in range(order)]
    for t in train:
        for i in range(len(t)):
            for k in range(order):
                if i>=k:C[k][tuple(t[i-k:i])][t[i]]+=1
    def p(h,x):
        v=1/n
        for k in range(order):
            if k>len(h):break
            c=C[k].get(tuple(h[len(h)-k:]))
            if c:T=len(c);N=sum(c.values());v=(c[x]+T*v)/(N+T)
        return v
    return sum(-math.log(p(t[max(0,i-order+1):i],t[i])) for t in test for i in range(2,len(t)))/sum(len(t)-2 for t in test)
@torch.no_grad()
def evaluate(m,test,V,ctx):
    m.eval();s=Counter();c=Counter()
    for t in test:
        for a in range(0,len(t)-1,ctx//2):                                     # every token is scored with at least half a window of history
            w=t[max(0,a-ctx//2):a+ctx//2+1]
            if a>ctx//2:w=t[:2]+w[2:]                                            # the tuning and key stay in view, as in training
            x=torch.tensor(w)[None];l=Fn.cross_entropy(m(x[:,:-1])[0],x[0,1:],reduction='none');k=len(t[a:a+ctx//2+1])-1
            for y,v in zip(x[0,-k:].tolist(),l[-k:].tolist()):kind=KIND.get(V.names[y][0],'other');s[kind]+=v;c[kind]+=1;s['all']+=v;c['all']+=1
    m.train();return {k:round(s[k]/c[k],3) for k in s}
if __name__=='__main__':
    A=argparse.ArgumentParser();A.add_argument('data');A.add_argument('out');A.add_argument('--steps',type=int,default=2500);A.add_argument('--likes');A.add_argument('--all',action='store_true');A.add_argument('--d',type=int,default=192);A.add_argument('--layers',type=int,default=5);A.add_argument('--drop',type=float,default=.25);A.add_argument('--ctx',type=int,default=512);A.add_argument('--batch',type=int,default=12);A.add_argument('--seed',type=int,default=0);A.add_argument('--minutes',type=float,default=60);a=A.parse_args()
    torch.manual_seed(a.seed);random.seed(a.seed);P=json.load(open(a.data));V=Vocab(sorted({tuple(p['opens']) for p in P}));T=defaultdict(list)
    for p in P:T[p['name']].append(encode(p,V))                              # [0] is the piece as it is, the rest are the same piece in other tunings
    test=[T[n][0] for n in HELD];train={n:t for n,t in T.items() if a.all or n not in HELD};W={n:1. for n in train}
    if a.likes:
        from opencc import OpenCC
        s=OpenCC('t2s');R={s.convert(r['曲名']):float(r['分數（各版本中位數）']) for r in csv.DictReader(open(a.likes,encoding='utf-8-sig'))};mean=sum(R.values())/len(R);W={n:min(2.,max(.6,R.get(n,mean)/mean)) for n in train}
    names=list(train);prob=[W[n]*len(train[n][0])**.7 for n in names];m=Composer(len(V),a.d,a.layers,a.d//32,a.drop)
    print('train',len(train),'pieces',sum(len(t[0]) for t in train.values()),'tokens; params',sum(p.numel() for p in m.parameters()),flush=True)
    if not a.all:print('baseline nats/token: unigram %.3f 4-gram %.3f 6-gram %.3f'%tuple(ngram([t[0] for t in train.values()],test,len(V),k) for k in(1,4,6)),flush=True)
    opt=torch.optim.AdamW(m.parameters(),lr=1.5e-3,weight_decay=.05,betas=(.9,.98));best=9;t0=time.time()
    for i in range(a.steps):
        done=max(i/a.steps,(time.time()-t0)/60/a.minutes)
        if done>=1:break
        for g in opt.param_groups:g['lr']=1.5e-3*min(1,(i+1)/150)*(.03+.97*.5*(1+math.cos(math.pi*done)))
        X=torch.zeros(a.batch,a.ctx+1,dtype=torch.long)
        for b in range(a.batch):
            t=train[random.choices(names,prob)[0]];t=t[0] if random.random()<.5 else random.choice(t);s=random.randint(0,max(0,len(t)-a.ctx//2)) if random.random()<.85 else 0;w=t[s:s+a.ctx+1]
            if s:w=t[:2]+w[:-2]                                            # keep the tuning and key in view
            X[b,:len(w)]=torch.tensor(w)
        
        with torch.autocast('cpu',torch.bfloat16):y=m(X[:,:-1])
        l=Fn.cross_entropy(y.float().flatten(0,1),X[:,1:].flatten(),ignore_index=0);opt.zero_grad();l.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if i%100==99 or i==20:
            e={} if a.all else evaluate(m,test,V,a.ctx);print(i+1,f'{time.time()-t0:.0f}s train {l.item():.3f} held-out',e,flush=True)
            if not a.all and e['all']<best:best=e['all'];torch.save(dict(state=m.state_dict(),cfg=m.cfg,tunings=V.tunings,step=i+1,held=e),a.out)
    if a.all:torch.save(dict(state=m.state_dict(),cfg=m.cfg,tunings=V.tunings,step=i,held=None),a.out)
