"""Pitches -> fingering. A melody written as pitches does not say which string or 徽 plays it; this finds a playable way.
It is a beam search over the choices each note has (open string, stopped note, slide of the left hand alone, harmonic),
and WEIGHTS says what each choice costs. They were fitted on pieces with a real tablature (see tools/fit_fingering.py)."""
import math,itertools
from qinpu import HUI,HARM,semi,snap
class CannotPlay(ValueError):
    """no left hand can hold this chord; args[0] is the index of the note"""
WEIGHTS=dict(stop=.76,move=1.85,far=1.1,offhui=1.39,high=2.,slide=0.,slide_len=.2,slide_long=1.31,open_leave=-.1,string_jump=.15,low_string=.3)
# how much each 徽 position is liked: the ones players use all the time are free, the rest cost
COMMON={7.:0,9.:0,10.:0,7.6:.15,7.9:.2,8.5:.4,6.2:.2,6.4:.2,5.6:.3,5.:.2,10.8:.2,12.:.5,13.:.6,8.:.3,4.:.4,4.4:.5,6.7:.5,11.:.5,4.6:.5,4.8:.6,5.3:.6,9.5:.5}
def hui_of(p):
    """semitones above the open string -> 徽 position to one decimal (7.9 = 七徽九分)"""
    f=2**(-p/12);i=max(k for k in range(15) if HUI[k]<=f+1e-9);i=min(i,13)
    h=round(i+(f-HUI[i])/(HUI[i+1]-HUI[i]),1)
    for c in COMMON:                                   # prefer the name players use when it gives the same semitone
        if abs(semi(c)-p)<.45 and abs(c-h)<.35:return c
    return h
def pos(p):return 1-2**(-p/12)                          # finger place as a share of the string
def options(m,opens,harm):
    """every way to play pitch m: (how, string, semitones or 徽)"""
    if harm:
        o=[('h',s,h,m) for s in range(7) for h,n in HARM.items() if abs(opens[s]+12*math.log2(n)-m)<.3 and h in(4,5,7,9,10,2)]
        return o
    o=[('o',s,0.,m) for s in range(7) if opens[s]==m]
    for s in range(7):
        p=m-opens[s]
        if 2<=p<=29 and abs(semi(hui_of(p))-p)<.45:o.append(('s',s,float(p),m))
    return o
def solve(notes,opens,w=None,beam=60):
    """notes: list of (pitches, harmonic, seconds). Returns one list of (how, string 0-6, semitones/徽) per note; how: o s u h."""
    w={**WEIGHTS,**(w or {})};B=[(0.,None,None,())]        # cost, hand (string, semis) , string the hand could still slide on, choices
    for ps,harm,dur in notes:
        ps=sorted(ps);alts=[options(m,opens,harm) for m in ps]
        if any(not a for a in alts):alts=[options(m,opens,False) if not a else a for a,m in zip(alts,ps)]
        if any(not a for a in alts):raise ValueError(f'沒有辦法彈 {ps}')
        combos=[c for c in itertools.product(*alts) if len({x[1] for x in c})==len(c)] or [(a[0],) for a in alts[:1]]
        N={}
        for cost,hand,ring,ch in B:
            cands=[(c,None) for c in combos]
            if ring is not None and len(ps)==1 and not harm:
                p=ps[0]-opens[ring[0]]
                if 2<=p<=29 and 0<abs(p-ring[1])<=5:cands.append((((('u',ring[0],float(p),ps[0])),),True))
            for c,sl in cands:
                x=cost;h=hand;r=None;st=[q for q in c if q[0] in'su']
                if len(st)>1 and max(pos(q[2]) for q in st)-min(pos(q[2]) for q in st)>.12:continue
                for how,s,p,m in c:
                    if how=='o':
                        if ring is not None and ring[0]==s:x+=w['open_leave']
                        continue
                    if how=='h':
                        x+=.1*abs(p-7)+(.12*abs(pos(semi(p))-pos(h[1]))*10 if h else 0);h=(s,semi(p));continue
                    x+=w['offhui']*COMMON.get(hui_of(p),1.)+w['high']*max(0,pos(p)-.62)*8+w['low_string']*(s<2 and p>12)
                    d=abs(pos(p)-pos(h[1])) if h else 0
                    if how=='u':x+=w['slide']+w['slide_len']*abs(p-ring[1])+w['slide_long']*max(0,dur-.6)
                    else:x+=w['stop']+w['move']*max(0,d-.06)+w['far']*(d>.2)+w['string_jump']*(abs(s-h[0]) if h else 0)
                    h=(s,p);r=(s,p)
                key=(h,r)
                if key not in N or N[key][0]>x:N[key]=(x,h,r,ch+(tuple(c),))
        if not N:raise CannotPlay(len(B[0][3]))
        B=sorted(N.values(),key=lambda b:b[0])[:beam]
    return B[0][3]
def finger(p,s):
    """which left finger players use at this place"""
    h=hui_of(p)
    if s<2 and h>=7:return '中'
    return '名' if h>=9.6 else '大'
