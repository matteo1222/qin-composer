"""How good is a draft? Scores a piece on things that can be counted, so that many drafts can be ranked and the best kept.
critic.json holds a small classifier that learned to tell real pieces from a 4-gram's drafts and shuffled pieces (tools/fit_critic.py);
taste.json, once there are A/B picks from a listener, adds what that listener likes (tools/learn_taste.py)."""
import math,json,os
from collections import Counter
from score import pitch
def line(piece):
    """melody: (section, bar, start in quarters, length, top pitch, how)"""
    o=piece['opens'];out=[];t=0
    for si,s in enumerate(piece['sections']):
        for bi,b in enumerate(s):
            for d,ns in b:
                if ns:n=max(ns,key=lambda n:pitch(o,n));out.append((si,bi,t,d,pitch(o,n),n[0]))
                t+=d
    return out
def features(piece):
    m=line(piece);do=piece['do'];p=[x[4] for x in m];n=len(m)
    if n<12:return None
    iv=[b-a for a,b in zip(p,p[1:])];pc=Counter((x-do)%12 for x in p);ent=lambda c:-sum(v/sum(c.values())*math.log2(v/sum(c.values())) for v in c.values())
    grams=lambda k_:Counter(tuple((iv[i+k],round(m[i+k+1][3]*4)) for k in range(k_)) for i in range(len(iv)-k_+1));again=lambda g:sum(v for v in g.values() if v>1)/max(sum(g.values()),1);bars=Counter()
    for s in piece['sections']:
        for b in s:bars[tuple((round(d,2),tuple(sorted(pitch(piece['opens'],x) for x in ns))) for d,ns in b)]+=1
    N=sum(bars.values());runs=[];r=1
    for a,b in zip(p,p[1:]):
        if a==b:r+=1
        else:runs.append(r);r=1
    runs.append(r);ends=[[x for x in m if x[0]==s][-1] for s in {x[0] for x in m}]
    return dict(step=sum(0<abs(i)<=2 for i in iv)/len(iv),leap=sum(abs(i)>7 for i in iv)/len(iv),same=sum(i==0 for i in iv)/len(iv),longest_same=max(runs),
        motif=again(grams(3)),theme=again(grams(6)),bar_repeat=1-len(bars)/N,scale=sum(pc[d] for d in(0,2,4,7,9))/n,colour=ent(pc),
        rhythm=ent(Counter(round(x[3],2) for x in m)),long=sum(x[3]>=2 for x in m)/n,reach=max(p)-min(p),slides=sum(x[5]=='u' for x in m)/n,open=sum(x[5]=='o' for x in m)/n,
        cadence=sum((x[4]-do)%12 in(0,7) for x in ends)/len(ends),close=float((p[-1]-do)%12==0),last_long=float(m[-1][3]>=1))
HERE=os.path.dirname(os.path.abspath(__file__))
def load(name):
    p=os.path.join(HERE,name);return json.load(open(p)) if os.path.exists(p) else None
CRITIC=load('critic.json');TASTE=load('taste.json') or {}
def vector(f):
    """features measured in spreads from a typical real piece, and squared: too much of something is as wrong as too little"""
    z=[max(-3,min(3,(f[k]-m)/w)) for k,(m,w) in CRITIC['norm'].items()];return z+[x*x for x in z]
def score(piece):
    """the score of a typical real piece is the most a draft can get, plus what the listener's taste adds; the further below, the less it holds together"""
    f=features(piece)
    if f is None:return -99
    v=vector(f);out=sum(max(0,(a-f[k])/w,(f[k]-b)/w) for k,(a,b) in CRITIC['range'].items() for w in [CRITIC['norm'][k][1]])   # a classifier can be fooled by one note repeated for ever, so leaving the range of real pieces costs
    end=-2*(1-f['close'])-1*(1-f['last_long'])                       # a finished piece ends on a long do
    return min(sum(a*b for a,b in zip(v,CRITIC['w']))+CRITIC['b'],CRITIC['typical'])-3*out+end+sum(w*(f[k]-CRITIC['norm'][k][0])/CRITIC['norm'][k][1] for k,w in TASTE.items() if k in f)
