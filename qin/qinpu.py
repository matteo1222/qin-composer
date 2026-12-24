"""Readable guqin score -> events. The sound, both hands and the game all come from these events.
python qinpu.py score.qin        prints a check list
python qinpu.py score.qin json   prints the events for the game"""
import re,sys,math,json,os
HUI=[0,1/8,1/6,1/5,1/4,1/3,2/5,1/2,3/5,2/3,3/4,4/5,5/6,7/8,1.]
STR='一二三四五六七';FING={'大':'D','食':'S','中':'Z','名':'M','跪':'G'}
HARM={7:2,9:3,5:3,10:4,4:4,11:5,8:5,6:5,3:5,12:6,2:6,13:8,1:8}   # 泛音: touching this 徽 leaves only every n-th partial
VEL={'極輕':.27,'最輕':.36,'輕':.48,'平':.70,'重':.87,'最重':1.}
NOTE={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
def semi(h):
    """stopping point (徽.分) -> semitones above the open string"""
    i=int(h);f=HUI[i]+(HUI[min(i+1,14)]-HUI[i])*(h-i);return -12*math.log2(f)
def snap(x):r=round(x);return float(r) if abs(x-r)<.45 else x
def midi(n):m=re.match(r'([A-G])([#b]?)(\d)',n);return 12*(int(m[3])+1)+NOTE[m[1]]+{'#':1,'b':-1,'':0}[m[2]]
STROKE={'抹':'m','挑':'t','勾':'g','剔':'i','打':'d','摘':'a','擘':'b','托':'o'}   # inward / outward of 食 中 名 大 (擘 is outward, 托 inward)
# one word, several strokes on the same string: (stroke, seconds until the next one). `輪@.07` sets the shortest gap, the others keep their proportion
MANY={'輪':[('a',.085),('i',.085),('t',0)],'半輪':[('a',.09),('i',0)],'雙彈':[('i',.11),('t',0)],'疊涓':[('m',.10),('g',0)],'背鎖':[('i',.10),('m',.10),('t',0)],
      '短鎖':[('m',.30),('g',.30),('i',.10),('m',.10),('t',0)],'長鎖':[('m',.18),('t',.18),('m',.18),('g',.18),('i',.10),('m',.10),('t',0)]}
SWEEP={'滾':('a',.075),'拂':('m',.075),'歷':('t',.11)}                      # 滾七二: 摘 from string 7 to 2; 拂一七: 抹 from 1 to 7; 歷七六: 挑
FLAM=.012                                                               # 潑 and 剌: three fingers brush the string almost together
VIB={'吟':(.18,4.2),'細吟':(.10,4.6),'猱':(.45,2.5)}                         # half swing in semitones, swings per second
class QinError(Exception):pass
def near(h,share):
    """semitones at a point `share` of the way from this 徽 to the next one up (negative: down)"""
    return semi(max(h-share,.5))
def wave(word,h,p):
    """撞 逗 喚 as short moves away from the stop and back: [start in seconds, semitones, seconds]"""
    up,dn=near(h,.33),near(h,-.33)
    return {'撞':[(.28,up,.08),(.37,p,.08)],'雙撞':[(.28,up,.08),(.37,p,.08),(.50,up,.08),(.59,p,.08)],'反撞':[(.28,dn,.08),(.37,p,.08)],
            '逗':[(.01,up,.08),(.09,p,.08)],'喚':[(.25,near(h,.2),.12),(.38,near(h,-.2),.16),(.56,p,.12)]}[word]
def parse(path,lead=1.0):
    title,opens,ev,bars,damps='',None,[],[],[];t=lead
    for ln,line in enumerate(open(path,encoding='utf8'),1):
        line=line.split('#')[0].strip()
        if not line:continue
        if line.startswith('曲名'):title=line[2:].strip();continue
        if line.startswith('定弦'):
            opens=[midi(x) for x in line[2:].split()]
            if len(opens)!=7:raise QinError(f'第 {ln} 行：定弦要有七條弦')
            continue
        if line.startswith('段'):sec=line[1:].strip();continue
        head,*cells=[c.strip() for c in line.split('|')]
        try:beats=[float(x) for x in head.split('+')];dur=sum(beats)   # 1.31+1.26 gives every beat its own length, as measured
        except ValueError:raise QinError(f'第 {ln} 行：開頭要是這小節的秒數')
        n=len(cells)
        if n==0:raise QinError(f'第 {ln} 行：秒數後面要有用 | 隔開的拍子')
        if len(beats)>1 and len(beats)!=n:raise QinError(f'第 {ln} 行：秒數有 {len(beats)} 個，拍子有 {n} 個')
        step=(min(dur,1.0) if dur>2 else dur)/n;bars.append((t,dur,n))
        for i,cell in enumerate(cells):
            if cell in('-',''):continue
            if len(beats)>1:step=beats[i]
            at=t+sum(beats[:i]) if len(beats)>1 else t+step*(i+(.035 if i==1 and n==3 else 0));parts=[p.strip() for p in cell.split('+')]
            for part in parts:
                w=part.split();h=w[0];rest=w[1:];e=dict(t=at,bar=len(bars)-1,o=0.,path=[],line=ln)
                v=next((x for x in rest if x in VEL),'平');f_=next((x for x in rest if re.fullmatch(r'力\d+(?:\.\d+)?',x)),None);e['v']=round(float(f_[1:])/100,3) if f_ else VEL[v]   # 力72: loudness measured note by note, 100 = the loudest
                if f_:rest=[x for x in rest if x!=f_]
                if h=='伏':damps.append(at);continue                    # the palm falls on the strings: everything stops
                sw=re.fullmatch(r'(滾|拂|歷)([一二三四五六七])([一二三四五六七])(?:@(\d*\.?\d+))?',h)
                if sw:
                    c_,gap=SWEEP[sw[1]];gap=float(sw[4] or gap);a,b=STR.index(sw[2])+1,STR.index(sw[3])+1;d=1 if b>a else -1
                    if (d==1)!=(sw[1]=='拂'):raise QinError(f'第 {ln} 行：「{h}」方向反了，滾和歷由七往一，拂由一往七')
                    for k,s in enumerate(range(a,b+d,d)):ev.append(dict(e,t=at+k*gap,s=s,p=0.,f='',how=c_,path=[]))
                    continue
                if h in('爪起','帶起','推出'):                           # the finger that stops the string plucks it open as it leaves
                    f1={'爪起':'D','帶起':'MG','推出':'Z'}[h];pr=next((q for q in reversed(ev) if q['f'] and q['f'] in f1),None)
                    if pr is None:raise QinError(f'第 {ln} 行：{h}前面要先有{dict(爪起="大指",帶起="名指",推出="中指")[h]}按的音')
                    if h=='推出' and pr['s']!=1:raise QinError(f'第 {ln} 行：推出只用在一弦')
                    e.update(s=pr['s'],p=0.,f=pr['f'],how='z')
                elif h.startswith('罨'):                                 # the left hand strikes the string onto the wood, no pluck (虛罨 when nothing was held)
                    m=re.fullmatch(r'罨(大|中|名)?(\d+(?:\.\d+)?)([一二三四五六七])',h)
                    if not m:raise QinError(f'第 {ln} 行：看不懂「{h}」')
                    e.update(s=STR.index(m[3])+1,p=snap(semi(float(m[2]))),f=FING[m[1] or '大'],how='y')
                elif h.startswith('掐起'):
                    pr=next((q for q in reversed(ev) if q['f']=='D'),None);hh,_,gap=h[2:].partition('@');e.update(t=pr['t']+float(gap or .18),s=pr['s'],p=snap(semi(float(hh))),f='M',how='q')   # the thumb pulls right after its own note: .15-.20 s in the recording
                elif h.startswith('泛'):   # harmonic: the finger only touches the string over the 徽
                    m=re.fullmatch(r'泛(\d+)([一二三四五六七])',h)
                    if not m or int(m[1]) not in HARM:raise QinError(f'第 {ln} 行：看不懂「{h}」')
                    s=STR.index(m[2])+1;e.update(s=s,p=snap(semi(float(m[1]))),f='M' if int(m[1])>=10 else 'D',how='h',m=opens[s-1]+12*math.log2(HARM[int(m[1])]))
                elif h.startswith('走'):   # the left hand alone: it slides on, or taps the string again
                    m=re.fullmatch(r'走(\d+(?:\.\d+)?)([一二三四五六七])',h)
                    if not m:raise QinError(f'第 {ln} 行：看不懂「{h}」')
                    s=STR.index(m[2])+1;pr=next((q for q in reversed(ev) if q['s']==s),None);p=snap(semi(float(m[1])))
                    if pr is None or pr['how']!='u' and pr['p']==0:raise QinError(f'第 {ln} 行：走手音前面，這條弦要先按著')
                    was=pr['path'][-1][1] if pr['path'] else pr['p'];e.update(s=s,p=p,f=pr['f'],how='u',o=float(was-p))
                else:
                    m=re.fullmatch(r'(散|大|食|中|名|跪)(\d+(?:\.\d+)?)?([一二三四五六七])',h)
                    if not m or (m[1]=='散')!=(m[2] is None):raise QinError(f'第 {ln} 行：看不懂「{h}」')
                    s=STR.index(m[3])+1;p=0. if m[1]=='散' else snap(semi(float(m[2])));r=next((x for x in rest if x in STROKE),None);how='c' if len(parts)>1 else STROKE.get(r,'t' if s>=6 else 'g');e.update(s=s,p=p,f=FING.get(m[1],''),how=how)
                    many=None
                    for x in rest:
                        w_,_,gap=x.partition('@')
                        q=re.fullmatch(r'(上|下)(\d+(?:\.\d+)?)(?:@(\d*\.?\d+))?(?:~(\d*\.?\d+))?',x)
                        if x=='綽':e['o']=-.38
                        elif x=='大綽':e['o']=-.9
                        elif x=='注':e['o']=.6
                        elif re.fullmatch(r'(綽|注)\d*\.?\d+~\d*\.?\d+',x):d_,l_=x[1:].split('~');e['o']=(-1 if x[0]=='綽' else 1)*float(d_);e['od']=float(l_)   # 綽注大小: 綽2~.3 comes up from 2 semitones below in .3 s, as measured
                        elif q:e['path'].append([float(q[3] or .85)*step,snap(semi(float(q[2])))]+([float(q[4])] if q[4] else []))   # 上9@.1~.5: starts a tenth of the note in, takes half a second
                        elif w_ in MANY:many=MANY[w_];k_=float(gap)/min(g for _,g in many if g) if gap else 1.;many=[(c_,g*k_) for c_,g in many]
                        elif x in('潑','剌'):many=[(c_,FLAM) for c_ in('dgm' if x=='潑' else 'ait')]
                        elif x in VIB or x in('撞','雙撞','反撞','逗','喚'):
                            if m[1]=='散':raise QinError(f'第 {ln} 行：散音不能{x}')
                            if x in VIB:e['vib']=VIB[x]
                            else:e['path']+=[list(q_) for q_ in wave(x,float(m[2]),p)]
                        elif x not in VEL and x not in STROKE:raise QinError(f'第 {ln} 行：看不懂「{x}」')
                    if many:                                            # every stroke but the last is a plain note; slides and 吟猱 belong to the last
                        dt=0.
                        for c_,g in many[:-1]:ev.append(dict(e,t=at+dt,how=c_,path=[],vib=None));dt+=g
                        e.update(t=at+dt,how=many[-1][0],o=0.)
                ev.append(e)
        t+=dur
    # each slide takes about a fifth of a second, longer for longer ways
    for e in ev:
        p=e['p'];out=[]
        for k,(a,q,*w) in enumerate(e['path']):
            d=w[0] if w else .12+.045*abs(q-p);nx=e['path'][k+1][0] if k+1<len(e['path']) else 9;d=min(d,max(nx-a,.08));out.append([a,q,d]);p=q
        e['path']=out;e['end']=p
    return dict(title=title,open=opens,ev=ev,bars=bars,end=t,damps=damps)
SCORE=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','examples','zero-shot','dongye.qin')
if __name__=='__main__':
    P=parse(sys.argv[1] if len(sys.argv)>1 else SCORE)
    if len(sys.argv)>2:print(json.dumps(dict(title=P['title'],open=P['open'],notes=[[round(e['t']-1,3),e['s'],round(e['p'],2),e['how'],e['v'],e['f'],e['o'],[[round(x,3) for x in q] for q in e['path']]]+([e['od']] if e.get('od') else []) for e in P['ev']]),separators=(',',':')))
    else:
        N='C C# D Eb E F F# G Ab A Bb B'.split()
        for e in P['ev']:m=e.get('m',P['open'][e['s']-1]+e['p']);print(f"{e['t']:6.2f} 第{e['bar']+1}小節 {STR[e['s']-1]}弦 {e['f'] or '散'} {N[int(round(m))%12]}{int(round(m))//12-1} {m:.2f} {e['how']} {e['v']}",e['path'] or '')
        print(P['title'],round(P['end'],1),'秒',len(P['ev']),'音')
