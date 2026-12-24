import sys,os,glob,pytest
R=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..');sys.path.insert(0,os.path.join(R,'qin'))
import qinpu,qincheck
def ev(tmp_path,body):
    p=tmp_path/'a.qin';p.write_text('曲名 試\n定弦 C2 D2 F2 G2 A2 C3 D3\n'+body+'\n',encoding='utf8');return qinpu.parse(str(p))
@pytest.mark.parametrize('word,strokes',[('輪','ait'),('半輪','ai'),('雙彈','it'),('背鎖','imt'),('短鎖','mgimt'),('長鎖','mtmgimt')])
def test_strokes(tmp_path,word,strokes):
    e=ev(tmp_path,f'2+0 | 大9六 {word} | -')['ev'];assert ''.join(x['how'] for x in e)==strokes and all(a['t']<b['t'] for a,b in zip(e,e[1:]))
def test_gap(tmp_path):
    e=ev(tmp_path,'2+0 | 大9六 輪@.05 | -')['ev'];assert e[1]['t']-e[0]['t']==pytest.approx(.05)
def test_sweeps(tmp_path):
    assert [x['s'] for x in ev(tmp_path,'2+0 | 滾七二 | -')['ev']]==[7,6,5,4,3,2]
    assert [x['s'] for x in ev(tmp_path,'2+0 | 拂一七 | -')['ev']]==[1,2,3,4,5,6,7]
    with pytest.raises(qinpu.QinError):ev(tmp_path,'2+0 | 滾一七 | -')
def test_left_hand(tmp_path):
    P=ev(tmp_path,'1+1+1 | 大9六 撞 | 名10五 吟 | 帶起');assert P['ev'][0]['end']==7 and P['ev'][1]['vib'] and P['ev'][2]['p']==0 and P['ev'][2]['s']==5
    for bad in('1+1 | 散五 | 帶起','1+1 | 中10二 | 推出','1+0 | 散五 吟 | -'):
        with pytest.raises(qinpu.QinError):ev(tmp_path,bad)
def test_damp(tmp_path):assert ev(tmp_path,'.5+1 | 散一 | 伏')['damps']==[1.5]
def test_samples():
    F=sorted(glob.glob(os.path.join(R,'examples','techniques','*.qin')));assert len(F)==34
    for f in F:assert qincheck.check(f)['ok'],f
