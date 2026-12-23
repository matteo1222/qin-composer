"""Turn A/B picks into the critic's taste (the reward-model step of MusicRL, small enough for a few dozen picks).
python tools/learn_taste.py picks.json drafts.json...      picks: [{knob:'PIECE', piece:'idA|idB', choice:'lo'|'hi'|'same'}] (lo = idA); drafts: {id: piece}
Bradley-Terry on the difference of the two pieces' features, held close to zero so that a handful of picks cannot swing it. Writes qin/taste.json."""
import sys,os,json
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','qin'))
import torch,critic
def fit(X,y,ridge):
    w=torch.zeros(X.shape[1],requires_grad=True);o=torch.optim.LBFGS([w],max_iter=100)
    def step():o.zero_grad();l=torch.nn.functional.binary_cross_entropy_with_logits(X@w,y,reduction='sum')+ridge*(w**2).sum();l.backward();return l
    o.step(step);return w.detach()
if __name__=='__main__':
    picks=[p for p in json.load(open(sys.argv[1])) if p['knob']=='PIECE'];D={}
    for f in sys.argv[2:]:D.update(json.load(open(f)))
    F={k:critic.features(v) for k,v in D.items()};keys=list(critic.CRITIC['norm']);w_=[critic.CRITIC['norm'][k][1] for k in keys]
    pairs=[(p['piece'].split('|'),{'hi':1.,'lo':0.,'same':.5}[p['choice']]) for p in picks];pairs=[(ab,c) for ab,c in pairs if ab[0] in F and ab[1] in F]
    if len(pairs)<15:sys.exit(f'只有 {len(pairs)} 筆，至少要 15 筆才學得到東西')
    X=torch.tensor([[(F[b][k]-F[a][k])/s for k,s in zip(keys,w_)] for (a,b),_ in pairs]);y=torch.tensor([c for _,c in pairs]);hit=n=0
    for i in range(len(y)):                                                     # leave one out: does it guess a pick it has not seen?
        if y[i]==.5:continue
        m=torch.arange(len(y))!=i;hit+=float((X[i]@fit(X[m],y[m],3.)>0)==(y[i]>.5));n+=1
    w=fit(X,y,3.);print(f'{len(y)} picks; guesses an unseen pick right {hit/max(n,1):.0%} of the time (coin toss 50%)',{k:round(v,2) for k,v in sorted(zip(keys,w.tolist()),key=lambda x:-abs(x[1]))[:6]})
    if hit/max(n,1)<.55:sys.exit('猜不準，先不寫入 taste.json')
    json.dump({k:round(v,3) for k,v in zip(keys,w.tolist())},open(os.path.join(critic.HERE,'taste.json'),'w'))
