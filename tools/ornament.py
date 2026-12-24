"""Give the notes of a .qin score their techniques, by rule. No note is added or moved: only how each one is played changes.
python tools/ornament.py in.qin out.qin
For scores measured from a recording, which know pitch, time and loudness but not the strokes. A tablature is better evidence: use this only without one.
  the same note 2, 3 or more times in quick succession  -> the strokes of 雙彈, 輪, 長鎖
  a loud pair on neighbouring strings, or the lowest open string (with its neighbour when tuned alike) -> 潑 and 剌 in turn
  a thumb or ring note, then its own string open and softer   -> 爪起, 帶起
  a quick softer step down on the same string   -> 掐起;  a quick softer step up -> 罨
  neighbouring open strings running from 7 towards 1 -> 挑 (歷), towards 7 -> 抹 (拂)
  long stopped notes -> 猱 (low or loud) or 吟;  medium ones that move on -> 撞, 逗, 喚, now and then"""
import sys,os,re,collections
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'))
from qinpu import semi,snap,midi,STR,VEL
FAST=.24                                                               # seconds: closer than this is one gesture
STROKES={2:'剔挑',3:'摘剔挑'}
def note(x):
    w=x.split();m=re.fullmatch(r'(散|大|食|中|名|跪)(\d+(?:\.\d+)?)?([一二三四五六七])',w[0]);v=next((float(a[1:]) for a in w[1:] if re.fullmatch(r'力\d+(?:\.\d+)?',a)),next((VEL[a]*100 for a in w[1:] if a in VEL),70.))
    return dict(w=w,f=m[1] if m else w[0][0],h=float(m[2]) if m and m[2] else 0.,s=STR.index(m[3])+1 if m else 0,p=(0. if m[1]=='散' else snap(semi(float(m[2])))) if m else None,v=v,plain=bool(m),slid=any(a[0] in'綽注上下' for a in w[1:]))
def ornament(lines):
    opens=None;rows=[];N=[]
    for ln in lines:
        body=ln.split('#')[0].strip()
        if body.startswith('定弦'):opens=[midi(x) for x in body[2:].split()]
        if '|' not in body:rows.append(ln.rstrip('\n'));continue
        head,*cells=[c.strip() for c in body.split('|')];b=[float(x) for x in head.split('+')]
        if len(b)!=len(cells):raise SystemExit('每一拍都要有自己的秒數：'+ln)
        row=[]
        for d,c in zip(b,cells):
            k=dict(d=d,n=[] if c in('-','') else [note(p.strip()) for p in c.split('+')],raw=c,add=[[],[]]);row.append(k);N.append(k)
        rows.append((head,row))
    count=collections.Counter();turn=collections.Counter()
    one=lambda k:k['n'][0] if len(k['n'])==1 and k['n'][0]['plain'] else None
    pitch=lambda x:opens[x['s']-1]+x['p']
    def give(k,word,name=None,i=0):k['add'][i].append(word);count[name or word]+=1;k['done']=True
    alt=lambda name,words:(turn.update([name]),words[(turn[name]-1)%len(words)])[1]
    # repeated notes: one gesture of the right hand
    i=0
    while i<len(N):
        j=i;a=one(N[i])
        while a and j+1<len(N) and N[j]['d']<=FAST and one(N[j+1]) and one(N[j+1])['s']==a['s'] and one(N[j+1])['p']==a['p']:j+=1
        n=j-i+1
        if n>1:
            st=STROKES.get(n) or ('抹挑'*n)[:max(n-3,0)]+'剔抹挑'
            for q,c in zip(range(i,j+1),st):N[q]['add'][0].append(c);N[q]['done']=True
            count[{2:'雙彈',3:'輪'}.get(n,'長鎖')]+=1
        i=j+1
    # runs over open strings
    i=0
    while i<len(N):
        j=i;a=one(N[i]);step=0
        while a and a['p']==0 and j+1<len(N) and N[j]['d']<=FAST and not N[j].get('done') and one(N[j+1]) and one(N[j+1])['p']==0:
            d=one(N[j+1])['s']-one(N[j])['s']
            if abs(d)!=1 or step and d!=step:break
            step=d;j+=1
        if j>i:
            for q in range(i,j+1):N[q]['add'][0].append('挑' if step<0 else '抹');N[q]['done']=True
            count['歷' if step<0 else '拂']+=1
        i=max(j,i+1)
    for i,k in enumerate(N):
        nx=N[i+1] if i+1<len(N) else None;a=one(k)
        if k.get('done') or not k['n']:pass
        elif a and a['p']==0 and a['s']==1 and k['d']>=.5:
            w=alt('潑剌',('潑','剌'));give(k,w,'潑剌')
            if opens[1]==opens[0]:k['add'][0].insert(0,f'力{a["v"]*.85:.0f}');k['twin']=f'散二 力{a["v"]*.75:.0f} {w}'
        elif len(k['n'])==2 and all(x['plain'] and not x['slid'] for x in k['n']) and abs(k['n'][0]['s']-k['n'][1]['s'])==1 and k['n'][1]['v']>=43:
            w=alt('潑剌',('潑','剌'));give(k,w,'潑剌');k['add'][1].append(w)
        if not a or a['p']==0:continue
        b=one(nx) if nx else None
        if b and b['s']==a['s'] and not nx.get('done') and not b['slid'] and not a['slid']:
            if b['p']==0 and a['f'] in'大名' and b['v']<=a['v']+2:w='爪起' if a['f']=='大' else '帶起';nx['raw']=f'{w} 力{b["v"]:.0f}';nx['done']=nx['set']=True;count[w]+=1
            elif 0<a['p']-b['p']<=3 and k['d']<=.45 and b['v']<=a['v'] and a['f']=='大':nx['raw']=f'掐起{b["h"]:g}@{k["d"]:g} 力{b["v"]:.0f}';nx['done']=nx['set']=nx['ring']=True;count['掐起']+=1
            elif 0<b['p']-a['p']<=3 and k['d']<=.45 and b['v']<=a['v']-4:nx['raw']=f'罨大{b["h"]:g}{STR[b["s"]-1]} 力{min(100,b["v"]*1.4):.0f}';nx['done']=nx['set']=True;count['罨']+=1
        if k.get('set'):continue
        if any(x[0] in'上下' for x in a['w'][1:]):continue
        if k['d']>=1.05:give(k,'猱' if a['s']<=4 or a['v']>=50 else '吟')
        elif k['d']>=.62:give(k,alt('mid',('吟','吟','撞','吟','逗','猱','吟','喚')))
    out=[]
    for r in rows:
        if isinstance(r,str):out.append(r);continue
        cells=[]
        for k in r[1]:
            if k.get('set') or not k['n']:cells.append(k['raw']);continue
            t=[]
            for x,add in zip(k['n'],k['add']+[[]]*9):
                w=[z for z in x['w'] if not(z.startswith('力') and any(q.startswith('力') for q in add))];t.append(' '.join(w+add))
            if k.get('twin'):t.append(k['twin'])
            cells.append(' + '.join(t))
        out.append(r[0]+' | '+' | '.join(cells))
    return out,count
if __name__=='__main__':
    out,count=ornament(open(sys.argv[1],encoding='utf8').readlines());open(sys.argv[2],'w',encoding='utf8').write('\n'.join(out)+'\n');print(dict(count.most_common()))
