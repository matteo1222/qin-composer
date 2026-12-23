"""More training data from the same melodies: play each piece in the other tunings, with a fingering worked out again.
python tools/retune.py pieces.json out.json        only moves whole pieces; a copy is kept when one hand can play at least 97% of it"""
import sys,os,json
from multiprocessing import Pool
sys.path[:0]=[os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'),os.path.dirname(os.path.abspath(__file__))]
import fingering as F
from score import pitch
from csmt2qin import opens
TARGETS=[('正调',5),('正调',0),('紧五弦',10),('慢三弦',0),('紧二五弦',10),('慢一三六',7),('慢三六弦',7)]
def play(piece,o,do):
    cells=[(d,[pitch(piece['opens'],n) for n in ns],bool(ns) and all(n[0]=='h' for n in ns)) for s in piece['sections'] for b in s for d,ns in b];total=sum(len(c[1]) for c in cells);best=None
    for oc in(-12,0,12):
        sh=do-piece['do']+oc;ok=sum(bool(F.options(m+sh,o,h)) for _,ps,h in cells for m in ps)-.05*abs(sh)
        if best is None or ok>best[0]:best=(ok,sh)
    sh=best[1];seq=[[d,[m+sh for m in ps if F.options(m+sh,o,h) or F.options(m+sh,o,False)],h] for d,ps,h in cells]
    while True:
        go=[x for x in seq if x[1]]
        if sum(len(x[1]) for x in go)<.97*total:return None
        try:ch=F.solve([(x[1],x[2],x[0]*piece['quarter']) for x in go],o,beam=30);break
        except F.CannotPlay as e:go[e.args[0]][1].pop(0)
    C={id(x):[n[:3] for n in c] for x,c in zip(go,ch)};it=iter(seq)
    return dict(piece,opens=o,do=do,sections=[[[(d,C.get(id(next(it)),[])) for d,_ in b] for b in s] for s in piece['sections']])
def job(a):
    p,t,do=a;o=opens(t);return None if o==p['opens'] and do==p['do'] else play(p,o,do)
if __name__=='__main__':
    P=json.load(open(sys.argv[1]))
    with Pool() as pool:Q=[q for q in pool.map(job,[(p,t,do) for p in P for t,do in TARGETS],chunksize=2) if q]
    json.dump(P+Q,open(sys.argv[2],'w'),ensure_ascii=False);print(len(P),'pieces ->',len(P)+len(Q))
