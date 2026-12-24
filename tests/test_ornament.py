import sys,os
R=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..');sys.path[:0]=[os.path.join(R,'qin'),os.path.join(R,'tools')]
import qinpu
from ornament import ornament
def test_keeps_every_note(tmp_path):
    body='曲名 試\n定弦 C2 C2 F2 G2 A2 C3 D3\n.1+.1+.9+.3+.8+1.5 | 大9六 力40 | 大9六 力40 | 大9六 力50 | 大9六 力50 | 散六 力30 | 散一 力60\n'
    out,count=ornament(body.splitlines(True));a,b=tmp_path/'a.qin',tmp_path/'b.qin';a.write_text(body,encoding='utf8');b.write_text('\n'.join(out)+'\n',encoding='utf8')
    k=lambda p:{(round(e['t'],3),e['s'],e['p']) for e in qinpu.parse(str(p))['ev']}
    assert k(a)<=k(b) and count['輪']==1 and count['爪起']==1 and count['潑剌']==1
