"""CSMT Guqin-Dataset (MusicXML: pitch, rhythm, harmonics) -> .qin scores with a computed fingering.
git clone https://github.com/lukewys/Guqin-Dataset, then: python tools/csmt2qin.py Guqin-Dataset out_dir
The dataset has no license and most of its pieces are modern realisations (打譜), so the output stays out of this repo."""
import sys,os,glob,csv,json,re,statistics
from collections import Counter
import xml.etree.ElementTree as ET
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'))
import fingering as F,qincheck
import qinpu
from score import write
STEP=dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11);DO=dict(C=0,F=5,bB=10,G=7,bE=3);Z=(36,38,41,43,45,48,50)
TUNING={'正调':{},'紧五弦':{5:1},'紧二五弦':{2:1,5:1},'慢三弦':{3:-1},'慢一三六':{1:-1,3:-1,6:-1},'慢三六弦':{3:-1,6:-1},'紧五慢一':{5:1,1:-2},'紧二五七弦':{2:1,5:1,7:1}}
MODERN={'好了歌','红楼梦','求索','越人歌','映山红','楼兰散'}          # new works by living or recent composers: leave out
def opens(t):return [z+TUNING[t].get(i+1,0) for i,z in enumerate(Z)]
def read(f):
    """[[(beat length, [pitches], harmonic)]] per measure, lengths in quarter notes; no pitches = rest"""
    out=[];div=1
    for m in ET.parse(f).getroot().iter('measure'):
        div=int(m.findtext('.//divisions') or div);bar=[]
        for x in m.findall('note'):
            p=x.find('pitch');v=None if p is None else 12*(int(p.findtext('octave'))+1)+STEP[p.findtext('step')]+int(float(p.findtext('alter') or 0))
            if x.find('chord') is not None and bar and v is not None:bar[-1][1].append(v);continue
            tied=any(t.get('type')=='stop' for t in x.findall('tie'))
            if tied and bar:bar[-1][0]+=int(x.findtext('duration') or 0)/div;continue
            bar.append([int(x.findtext('duration') or 0)/div,[] if v is None else [v],x.find('.//staccato') is not None])
        if bar:out.append(bar)
    return out
def place(ns,key,named):
    """tuning and octave that make the most notes playable; ns = [(pitch, harmonic)]"""
    best=None
    for t in ([named] if named in TUNING else TUNING):
        o=opens(t)
        for oc in(-24,-12,0,12):
            sh=DO[key]+oc;c=lambda m,h:bool(F.options(m+sh,o,h))
            v=sum(c(*x) for x in ns)/len(ns)+.1*sum(m+sh in o for m,h in ns if not h)/len(ns)
            if best is None or v>best[0]+1e-9:best=(v,t,sh)
    return best[1:]
def convert(name,secs,key,named):
    """sections of bars from read() -> (piece, info)"""
    bars=[b for s in secs for b in s];seq=[x for b in bars for x in b if x[1]]
    for p,x,n in zip(seq,seq[1:],seq[2:]):
        if len(x[1])>1 and p[2] and n[2]:x[2]=True                     # chords lose the harmonic mark in the dataset; between harmonics they are harmonics
    ns=[(m,x[2]) for x in seq for m in x[1]];t,sh=place(ns,key,named);o=opens(t);skip=0
    q=min(1.15,max(.6,.62/statistics.mean(x[0] for x in seq)))          # tempo: the measured recordings play about 1.3-1.8 notes a second
    for x in seq:
        ps=sorted({m+sh for m in x[1]});x[1]=[m for m in ps if F.options(m,o,x[2]) or F.options(m,o,False)];skip+=len(ps)-len(x[1])
    while True:
        seq=[x for x in seq if x[1]]
        try:ch=F.solve([(x[1],x[2],x[0]*q) for x in seq],o);break
        except F.CannotPlay as e:x=seq[e.args[0]];x[1]=x[1][1:];skip+=1     # drop the lowest note of a chord one hand cannot hold
    C={id(x):[n[:3] for n in c] for x,c in zip(seq,ch)}
    return dict(name=name,opens=o,do=DO[key],quarter=round(q,3),sections=[[[(x[0],C.get(id(x),[])) for x in b if x[0]>0] for b in s] for s in secs]),dict(name=name,tuning=t,shift=sh,skipped=skip,notes=len(ns))
if __name__=='__main__':
    root,out=sys.argv[1],sys.argv[2];only=set(sys.argv[3:]);os.makedirs(out,exist_ok=True);D=os.path.join(root,'Guqin_Dataset_v1');T=[];pieces=[]
    for r in csv.DictReader(open(D+'/reference.csv',encoding='utf-8-sig')):
        n=r['曲谱名称']
        if n in MODERN or only and n not in only:continue
        k=r['定弦'].split();key=k[0][2:];named=k[1].replace('定弦','') if len(k)>1 else '正调' if key=='F' else None
        fs=sorted(glob.glob(f'{D}/xml/*/{n}_*.xml'),key=lambda f:int(re.search(r'_(\d+)\.xml$',f)[1])) or glob.glob(f'{D}/xml_no_split/*/{n}.xml')
        secs=[read(f) for f in fs];want=[m for s in secs for b in s for _,ps,_ in b for m in set(ps)]
        piece,info=convert(n,secs,key,named);pieces.append(piece);p=f'{out}/{n}.qin';open(p,'w',encoding='utf8').write(write(piece,'音高與節奏來自 CSMT Guqin-Dataset，指法由 qin/fingering.py 排'));c=qincheck.check(p)
        P=qinpu.parse(p);got=[round(e.get('m',P['open'][e['s']-1]+e['p'])) for e in P['ev']]                 # round trip: the score must hold the dataset's pitches
        info.update(sections=len(fs),ok=c['ok'],errors=c['errors'][:2],warn=len(c['warnings']),**{k:c['info'].get(k) for k in('out_of_mode','per_second')},same_pitches=round(1-sum((Counter(m+info['shift'] for m in want)-Counter(got)).values())/len(want),3));T.append(info);print(info,flush=True)
    json.dump(T,open(out+'/index.json','w'),ensure_ascii=False,indent=0);json.dump(pieces,open(out+'/pieces.json','w'),ensure_ascii=False)
