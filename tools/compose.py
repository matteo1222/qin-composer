"""Write new pieces with a trained model: many drafts, then keep the ones the critic likes best.
python tools/compose.py model.pt out_dir --name 新曲 --tuning 正调 --key F --plan first_h,mid_n,last_n --bars 8,12 --drafts 32 --keep 3 [--pieces pieces.json]
--pieces also measures how much of a draft is copied from the training pieces, and drops drafts that copy a phrase."""
import sys,os,json,argparse
from multiprocessing import Pool
sys.path[:0]=[os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'),os.path.dirname(os.path.abspath(__file__))]
import torch,critic,qincheck
from model import Vocab,Composer,generate,decode
from score import write
from csmt2qin import opens,DO
def load(path):
    c=torch.load(path,weights_only=True);m=Composer(**{k:c['cfg'][k] for k in('n','d','layers','heads','drop')});m.load_state_dict(c['state']);return m.eval(),Vocab(c['tunings'])
def motifs(piece,n=12):
    """runs of n notes as (interval, length), so a copied tune is found in any key"""
    m=critic.line(piece);return [tuple((m[i+k+1][4]-m[i+k][4],round(m[i+k][3]*4)) for k in range(n)) for i in range(len(m)-n)]
def longest_copy(piece,known):
    """length in notes of the longest run that also stands in a training piece; known: {n: set}"""
    best=0
    for n in sorted(known):
        if any(x in known[n] for x in motifs(piece,n)):best=n
        else:break
    return best
def known(P,upto=40):return {n:{x for p in P for x in motifs(p,n)} for n in range(4,upto,2)}
def draft(a):
    path,o,do,plan,bars,temp,seed,quarter,name=a;global M
    try:M
    except NameError:torch.set_num_threads(1);M=load(path)
    return decode(generate(M[0],M[1],o,do,plan,bars,temp,.95,seed),M[1],quarter,name)
if __name__=='__main__':
    A=argparse.ArgumentParser();A.add_argument('model');A.add_argument('out');A.add_argument('--name',default='新曲');A.add_argument('--tuning',default='正调');A.add_argument('--key',default='F');A.add_argument('--plan',default='first_h,mid_n,last_n');A.add_argument('--bars',default='8,12');A.add_argument('--drafts',type=int,default=32);A.add_argument('--keep',type=int,default=3);A.add_argument('--temp',type=float,default=1.);A.add_argument('--quarter',type=float,default=.9);A.add_argument('--seed',type=int,default=0);A.add_argument('--pieces');A.add_argument('--max-copy',type=int,default=12);A.add_argument('--jobs',type=int,default=os.cpu_count());a=A.parse_args()
    os.makedirs(a.out,exist_ok=True);plan=['SEC_'+x for x in a.plan.split(',')]   # last_n@1 = the last section opens with the theme of section 1
    bars=tuple(map(int,a.bars.split(',')));K=known(json.load(open(a.pieces))) if a.pieces else {}
    with Pool(a.jobs) as p:D=p.map(draft,[(a.model,opens(a.tuning),DO[a.key],plan,bars,a.temp,a.seed+i,a.quarter,a.name) for i in range(a.drafts)],chunksize=1)
    R=[]
    for i,d in enumerate(D):
        q=f'{a.out}/{a.name}-{a.seed+i}.qin';open(q,'w',encoding='utf8').write(write(d,f'qin-composer 模型寫的，種子 {a.seed+i}'));c=qincheck.check(q);R.append(dict(file=q,score=round(critic.score(d),2),copy=longest_copy(d,K),ok=c['ok'],errors=c['errors'],seconds=c['info'].get('seconds'),notes=c['info'].get('notes'),piece=d))
    ok=sorted((r for r in R if r['ok'] and r['copy']<=a.max_copy),key=lambda r:-r['score'])
    print(f'{len(R)} drafts, {sum(r["ok"] for r in R)} pass the checker, {sum(r["copy"]>a.max_copy for r in R)} dropped for copying')
    for r in R:
        if r not in ok[:a.keep]:os.remove(r['file'])
    for r in ok[:a.keep]:print({k:r[k] for k in('file','score','copy','seconds','notes')})
    json.dump([dict(r,rank=ok.index(r)+1 if r in ok else None) for r in R],open(f'{a.out}/{a.name}-drafts.json','w'),ensure_ascii=False)
