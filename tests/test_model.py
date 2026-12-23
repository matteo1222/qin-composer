"""python -m pytest tests       an untrained model already has to write scores a player can play"""
import os,sys
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..');sys.path[:0]=[ROOT+'/qin',ROOT+'/tools']
import torch,qincheck,critic
from model import Vocab,Composer,generate,encode,decode
from score import write,pitch
from csmt2qin import opens
def draft(tuning='正调',do=5,plan=('SEC_first_h','SEC_mid_n','SEC_last_n@2')):
    torch.manual_seed(0);V=Vocab([opens(tuning)]);m=Composer(len(V),32,1,1);t=generate(m,V,opens(tuning),do,plan,(3,5));return V,t,decode(t,V)
def pitches(p):return [[pitch(p['opens'],n) for n in ns] for s in p['sections'] for b in s for _,ns in b]
def test_untrained_drafts_are_playable(tmp_path):
    for tuning,do in(('正调',5),('慢三弦',0),('紧五弦',10)):
        _,_,p=draft(tuning,do);f=tmp_path/'a.qin';f.write_text(write(p),encoding='utf8');bad=[e for e in qincheck.check(str(f))['errors'] if '調內' not in e];assert not bad   # which notes suit the mode is what training teaches
def test_ends_on_do():
    _,_,p=draft();last=[ns for ns in pitches(p) if ns][-1];assert any((m-5)%12==0 for m in last)
def test_first_section_is_harmonics():
    _,_,p=draft();assert all(n[0]=='h' for b in p['sections'][0] for _,ns in b for n in ns)
def test_theme_comes_back():
    _,_,p=draft();a,b=p['sections'][1],p['sections'][2];assert a[0]==b[0]
def test_tokens_keep_the_music():
    V,t,p=draft();assert pitches(decode(encode(p,V),V))==pitches(p)
def test_critic_prefers_a_melody_to_one_repeated_note():
    _,_,p=draft();o=p['opens'];dull=dict(p,sections=[[[(1.,[('o',2,0.)])]*2]*12]);tune=dict(p,sections=[[[(1.,[('o',s,0.)]),(.5,[('o',(s+1)%7,0.)]),(1.5,[('s',5,3.)])] for s in(2,3,4,5,2,3,4,5,3,2)]+[[(2.,[('o',2,0.)])]]]);assert critic.score(tune)>critic.score(dull)
