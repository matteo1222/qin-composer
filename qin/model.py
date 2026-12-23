"""The composing model: a small transformer that writes a piece note by note, and only ever picks moves a player can make.
A piece becomes tokens: tuning, key, then for each section its role (first/mid/last, harmonics or not), bars, and for each beat its length
and notes. A note is two tokens: the pitch counted from do, then how and on which string it is played; the 徽 follows from those two."""
import math,random
import torch,torch.nn as nn,torch.nn.functional as Fn
import fingering as F
from qinpu import HARM
from score import pitch
LENS=[.125,.1875,.25,1/3,.375,.5,2/3,.75,1.,1.25,1.5,1.75,2.,2.5,3.,4.,6.,8.]
LOW,HIGH=-24,60
class Vocab:
    def __init__(self,tunings):
        self.tunings=[tuple(t) for t in tunings];self.names=['<pad>','<end>','BAR','REST','+']+[f'TUN{i}' for i in range(len(tunings))]+[f'DO{i}' for i in range(12)]
        self.names+=[f'SEC_{r}_{h}' for r in('first','mid','last') for h in('n','h')]+[f'L{i}' for i in range(len(LENS))]+[f'P{p}' for p in range(LOW,HIGH+1)]+[f'{h}{s}' for h in'osuh' for s in range(7)]
        self.id={n:i for i,n in enumerate(self.names)}
    def __len__(self):return len(self.names)
def rel(piece):return piece['do']+36                                     # do in the octave of the lowest string is pitch 0
def encode(piece,V):
    o,base=piece['opens'],rel(piece);t=[V.id[f'TUN{V.tunings.index(tuple(o))}'],V.id[f'DO{piece["do"]}']];n=len(piece['sections'])
    for i,s in enumerate(piece['sections']):
        allh=[x[0]=='h' for b in s for _,ns in b for x in ns];role='first' if i==0 and n>1 else 'last' if i==n-1 else 'mid'
        t.append(V.id[f'SEC_{role}_{"h" if sum(allh)>.6*len(allh) else "n"}'])
        for b in s:
            t.append(V.id['BAR'])
            for d,ns in b:
                t.append(V.id[f'L{min(range(len(LENS)),key=lambda k:abs(LENS[k]-d))}'])
                if not ns:t.append(V.id['REST'])
                for k,x in enumerate(ns):
                    if k:t.append(V.id['+'])
                    t+=[V.id[f'P{pitch(o,x)-base}'],V.id[f'{x[0]}{x[1]}']]
    return t+[V.id['<end>']]
def decode(tokens,V,quarter=.9,name='無題'):
    piece=dict(name=name,quarter=quarter,sections=[]);S=piece['sections'];p=None
    for i in tokens:
        w=V.names[i]
        if w.startswith('TUN'):piece['opens']=list(V.tunings[int(w[3:])])
        elif w.startswith('DO'):piece['do']=int(w[2:])
        elif w.startswith('SEC'):S.append([])
        elif w=='BAR':S[-1].append([])
        elif w[0]=='L':S[-1][-1].append((LENS[int(w[1:])],[]))
        elif w[0]=='P' :p=int(w[1:])+rel(piece)
        elif w in V.id and w[0] in'osuh' and w[1:].isdigit():S[-1][-1][-1][1].append(place(piece['opens'],w[0],int(w[1:]),p))
    piece['sections']=[[b for b in s if b] for s in S];piece['sections']=[s for s in piece['sections'] if s];return piece
def place(o,how,s,m):
    return next((x[:3] for x in sorted(F.options(m,o,True),key=lambda x:abs(x[2]-7)) if x[1]==s),None) if how=='h' else (how,s,float(m-o[s]))
class Rules:
    """what may come next: the order of tokens, and what the strings and the left hand allow"""
    def __init__(self,V,only_harm=False):self.V=V;self.only_harm=only_harm;self.o=None;self.last='';self.hand=None;self.beat=[];self.p=None;self.harm=False
    def feed(self,i):
        w=self.V.names[i]
        if w.startswith('TUN'):self.o=self.V.tunings[int(w[3:])]
        elif w.startswith('DO'):self.base=int(w[2:])+36
        elif w[0]=='L':self.prev=self.beat;self.beat=[]
        elif w.startswith('SEC'):self.hand=None;self.harm=self.only_harm and w.endswith('_h')
        elif w[0]=='P':self.p=int(w[1:])+self.base
        elif w[0] in'osuh' and w[1:].isdigit():
            n=place(self.o,w[0],int(w[1:]),self.p);self.beat.append(n)
            if n[0] in'su':self.hand=n
        self.last=w
    def moves(self,m):
        out=[]
        for h,s,p,_ in F.options(m,self.o,False)+F.options(m,self.o,True):
            if any(s==b[1] for b in self.beat):continue
            if self.harm and h!='h':continue
            if h=='s' and any(b[0] in'su' and abs(F.pos(b[2])-F.pos(p))>.12 for b in self.beat):continue
            if self.beat and (h=='h')!=(self.beat[0][0]=='h'):continue
            out.append(f'{h}{s}')
        if not self.harm and not self.beat and self.hand is not None and len(self.prev)==1 and self.prev[0]==self.hand:
            s,p=self.hand[1],m-self.o[self.hand[1]]
            if 2<=p<=29 and 0<abs(p-self.hand[2])<=5:out.append(f'u{s}')
        return out
    def allowed(self):
        w,V=self.last,self.V;ids=lambda pre:[i for n,i in V.id.items() if n.startswith(pre) and n[len(pre):].lstrip('-').isdigit()]
        pitches=lambda:[i for i in ids('P') if self.moves(int(V.names[i][1:])+self.base)]
        if w.startswith('SEC'):return [V.id['BAR']]
        if w=='BAR':return ids('L')
        if w[0]=='L':return pitches()+[V.id['REST']]
        if w=='+':return pitches()
        if w[0]=='P':return [V.id[x] for x in set(self.moves(self.p))]
        end=[V.id['BAR'],V.id['<end>']]+[i for n,i in V.id.items() if n.startswith('SEC')]
        more=[V.id['+']] if w!='REST' and len(self.beat)<2 and w[0]!='u' and pitches_exist(self) else []
        return ids('L')+end+more
def pitches_exist(r):return any(r.moves(m) for m in range(34,80))
class Block(nn.Module):
    def __init__(s,d,h,drop):super().__init__();s.h=h;s.q=nn.Linear(d,3*d);s.o=nn.Linear(d,d);s.m=nn.Sequential(nn.Linear(d,4*d),nn.GELU(),nn.Linear(4*d,d),nn.Dropout(drop));s.a,s.b=nn.LayerNorm(d),nn.LayerNorm(d);s.drop=drop
    def forward(s,x,rot,cache=None):
        B,T,D=x.shape;q,k,v=[y.view(B,T,s.h,D//s.h).transpose(1,2) for y in s.q(s.a(x)).chunk(3,-1)];q,k=turn(q,rot),turn(k,rot)
        if cache is not None:
            if cache:k,v=torch.cat([cache[0],k],2),torch.cat([cache[1],v],2)
            cache[:]=[k,v]
        y=Fn.scaled_dot_product_attention(q,k,v,is_causal=T>1,dropout_p=0.);x=x+Fn.dropout(s.o(y.transpose(1,2).reshape(B,T,D)),s.drop,s.training);return x+s.m(s.b(x))
def turn(x,rot):
    c,s=rot;a,b=x.chunk(2,-1);return torch.cat([a*c-b*s,a*s+b*c],-1)
class Composer(nn.Module):
    def __init__(s,n,d=192,layers=5,heads=6,drop=.25):
        super().__init__();s.cfg=dict(n=n,d=d,layers=layers,heads=heads,drop=drop);s.e=nn.Embedding(n,d);s.b=nn.ModuleList(Block(d,heads,drop) for _ in range(layers));s.f=nn.LayerNorm(d);s.drop=drop;s.dh=d//heads
        nn.init.normal_(s.e.weight,std=.02)
    def forward(s,x,caches=None,at=0):
        t=torch.arange(at,at+x.shape[1]).float()[:,None]/10000**(torch.arange(0,s.dh//2)/(s.dh//2));rot=(t.cos(),t.sin());h=Fn.dropout(s.e(x),s.drop,s.training)
        for i,b in enumerate(s.b):h=b(h,rot,None if caches is None else caches[i])
        return s.f(h)@s.e.weight.T
@torch.no_grad()
def generate(model,V,opens,do,plan,bars=(10,16),temp=.95,top_p=.95,seed=0,limit=1600):
    """plan: section roles such as ['SEC_first_h','SEC_mid_n','SEC_mid_n@2','SEC_last_n']; each section runs bars[0]-bars[1] bars, and the last note is made to be do.
    @2 opens a section with the first bars of section 2: a small model forgets its themes, so the plan brings them back"""
    model.eval();g=torch.Generator().manual_seed(seed);R=Rules(V,True);out=[]                 # a harmonics section holds nothing but harmonics
    caches=[[] for _ in model.b];plan=list(plan);nb=0;target=bars[1]
    starts=[]
    def push(i):
        nonlocal logits;R.feed(i);out.append(i);logits=model(torch.tensor([[i]]),caches,len(out)-1)[0,-1]
    def section(entry):
        nonlocal nb
        role,_,src=entry.partition('@');starts.append(len(out));push(V.id[role]);nb=0
        if src:
            a=starts[int(src)-1]+1;b=starts[int(src)] if int(src)<len(starts) else a;cut=[k for k in range(a,b) if out[k]==V.id['BAR']];stop=cut[4] if len(cut)>4 else b
            for i in out[a:stop]:
                nb+=i==V.id['BAR'];push(i)
    logits=None;push(V.id[f'TUN{V.tunings.index(tuple(opens))}']);push(V.id[f'DO{do}']);section(plan.pop(0))
    while len(out)<limit:
        ok=R.allowed();name=V.names
        secs=[i for i in ok if name[i].startswith('SEC') or name[i]=='<end>']
        if secs:
            ok=[i for i in ok if i not in secs];want=V.id[plan[0].partition('@')[0]] if plan else V.id['<end>']
            closes=nb>=bars[0] and name[out[-1]][0] in'osuh' and (plan or (R.p-R.base)%12==0)      # only the last section has to end on do
            if closes:ok.append(want)
            if nb>=bars[1]+(0 if plan else 6) and V.id['BAR'] in ok:
                if plan:section(plan.pop(0));continue
                if closes:out.append(want);break
        m=torch.full_like(logits,-1e9);m[ok]=logits[ok]/temp;p=m.softmax(-1);v,ix=p.sort(descending=True);v[(v.cumsum(0)-v)>top_p]=0;i=int(ix[torch.multinomial(v/v.sum(),1,generator=g)])
        if name[i]=='<end>':out.append(i);break
        if name[i].startswith('SEC'):section(plan.pop(0));continue
        if name[i]=='BAR':nb+=1
        push(i)
    return out
