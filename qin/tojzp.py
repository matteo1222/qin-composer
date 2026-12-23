"""text score (.qin) -> 文字譜 line per bar, the words a 減字 glyph abbreviates"""
import re,sys
F={'散':'散','大':'大指','食':'食指','中':'中指','名':'名指','跪':'跪指'}
NUM='零一二三四五六七八九十'
def hui(x):
    i,_,f=x.partition('.');i=int(i);s=(NUM[i] if i<=10 else '十'+NUM[i-10])+'徽'
    return s+(NUM[int(f)]+'分' if f else '')
def note(c):
    w=c.split();h=w[0];rest=w[1:]
    if h=='爪起':return '爪起'
    if h.startswith('掐起'):return '名指'+hui(h[2:].split('@')[0])+'掐起'
    m=re.fullmatch(r'泛(\d+(?:\.\d+)?)(.)',h)
    if m:return '泛'+hui(m[1])+m[2]+'弦'
    m=re.fullmatch(r'走(\d+(?:\.\d+)?)(.)',h)
    if m:return '走'+hui(m[1])
    m=re.fullmatch(r'(散|大|食|中|名|跪)(\d+(?:\.\d+)?)?(.)',h)
    s=m[3];r=next((x for x in rest if x in('勾','挑')),'挑' if s in'六七' else '勾')
    pre=''.join(x for x in rest if x in('綽','大綽','注'))
    lh='散' if m[1]=='散' else F[m[1]]+hui(m[2])
    slide=''.join(('上' if x[0]=='上' else '下')+hui(x[1:].split('@')[0]) for x in rest if re.match(r'[上下]\d',x))
    return (pre+lh+r+s+'弦'+slide)
for line in open(sys.argv[1],encoding='utf8'):
    line=line.split('#')[0].strip()
    if not line or line.startswith(('曲名','定弦')):print(line);continue
    if line.startswith('段'):print('\n'+line);continue
    cells=[c.strip() for c in line.split('|')][1:];out=[]
    for c in cells:
        if c in('-',''):continue
        p=[x.strip() for x in c.split('+')]
        out.append(('撮 '+' ／ '.join(note(x) for x in p)) if len(p)>1 else note(p[0]))
    print('　'.join(out))
