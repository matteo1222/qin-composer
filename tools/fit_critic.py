"""Teach the critic to tell real pieces from music without a plan: 4-gram drafts and real pieces with their notes shuffled.
python tools/fit_critic.py model.pt pieces.json        trained on the training pieces only; tools/evaluate.py tests it on the held-out ones"""
import sys,os,json,random,statistics
sys.path[:0]=[os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'),os.path.dirname(os.path.abspath(__file__))]
from multiprocessing import Pool
import torch,critic
from train import HELD
from evaluate import make,shuffled,excerpts
SKIP=('close','last_long','cadence')                                            # excerpts stop anywhere, so endings are judged by rule instead
if __name__=='__main__':
    path,pieces=sys.argv[1:3];P=[p for p in json.load(open(pieces)) if p['name'] not in HELD];real=excerpts(P,each=8,seed=1)
    with Pool() as p:gram=p.map(make,[('gram',path,pieces,1000+i) for i in range(200)])
    good=[critic.features(q) for q in real];bad=[f for f in map(critic.features,gram+[shuffled(q) for q in real[::3]]) if f];keys=[k for k in good[0] if k not in SKIP]
    norm={k:[round(statistics.median(f[k] for f in good),4),round(max(statistics.pstdev(f[k] for f in good),.02),4)] for k in keys};critic.CRITIC=dict(norm=norm)
    X=torch.tensor([critic.vector(f) for f in good+bad]);y=torch.tensor([1.]*len(good)+[0.]*len(bad));w=torch.zeros(X.shape[1],requires_grad=True);b=torch.zeros(1,requires_grad=True);wt=torch.where(y>0,len(bad)/len(good),1.);o=torch.optim.LBFGS([w,b],max_iter=200)
    def step():o.zero_grad();l=torch.nn.functional.binary_cross_entropy_with_logits(X@w+b,y,wt)+.02*(w**2).sum();l.backward();return l
    o.step(step);Z=(X@w+b)[:len(good)];q=lambda v,p:sorted(v)[int(len(v)*p)]
    json.dump(dict(norm=norm,range={k:[round(q([f[k] for f in good],p),4) for p in(.05,.95)] for k in keys},typical=round(Z.median().item(),3),w=[round(x,4) for x in w.tolist()],b=round(b.item(),4)),open(os.path.join(critic.HERE,'critic.json'),'w'))
    print('training accuracy %.2f'%(((X@w+b)>0)==(y>0)).float().mean(),{k:round(v,2) for k,v in sorted(zip(keys,w.tolist()),key=lambda x:-abs(x[1]))})
