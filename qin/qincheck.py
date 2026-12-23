"""Music checks for a .qin score, beyond what the parser catches.
python qincheck.py score.qin [--json]
Header comments it reads (optional):  # 主音 F    # 變音 E Bb  (notes outside the tuning's five that are allowed)
Exit code 0 = no errors (warnings are fine), 1 = errors."""
import sys,re,json,math,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import qinpu
PC='C C# D D# E F F# G G# A A# B'.split();FLAT={'Db':1,'Eb':3,'Gb':6,'Ab':8,'Bb':10}
def pc(name):return FLAT[name] if name in FLAT else PC.index(name)
def pos(semi):return 1-2**(-semi/12)          # where the finger is, as a share of the string from the 岳山 end
def check(path):
    errs,warns,info=[],[],{}
    try:P=qinpu.parse(path)
    except qinpu.QinError as x:return dict(ok=False,errors=[f'語法：{x}'],warnings=[],info={})
    head=open(path,encoding='utf8').read()
    m=re.search(r'#\s*主音\s*([A-G][#b]?)',head);tonic=pc(m[1]) if m else None
    m=re.search(r'#\s*變音\s*([A-G#b ]+)',head);extra={pc(x) for x in m[1].split()} if m else set()
    opens=P['open'];mode={o%12 for o in opens}|extra
    if len({o%12 for o in opens})!=5:warns.append(f'定弦有 {len({o%12 for o in opens})} 個音名，不是五聲；調式檢查只用定弦的音')
    ev=sorted(P['ev'],key=lambda e:e['t']);out,offpitch=[],[]
    if not ev:return dict(ok=False,errors=['譜裡沒有任何音'],warnings=[],info={})
    for e in ev:
        m_=e.get('m',opens[e['s']-1]+e['p']);r=round(m_);e['_m']=m_
        if abs(m_-r)>.3 and e['how']!='h':offpitch.append(e)
        if r%12 not in mode:out.append(e)
        for _,q,_d in e['path']:
            if round(opens[e['s']-1]+q)%12 not in mode and abs(opens[e['s']-1]+q-round(opens[e['s']-1]+q))<.3:out.append(dict(e,_slide=q))
    for e in out:
        what='滑到' if '_slide' in e else ''
        msg=f'第 {e["line"]} 行：{what}{PC[round(e["_m"] if "_slide" not in e else opens[e["s"]-1]+e["_slide"])%12]} 不在調內'
        warns.append(msg)
    share=len({id(e) for e in out if '_slide' not in e})/max(len(ev),1);info_out=round(share,3)
    if share>.3:errs.append(f'{share:.0%} 的音不在調內（量測的 9 首大師曲目最多 21%），調式可能整個寫錯')
    for e in offpitch:warns.append(f'第 {e["line"]} 行：音高差半音的 {abs(e["_m"]-round(e["_m"])):.2f}，徽位可能寫錯')
    # one left hand: stopped notes that sound together must sit close, and fast moves must be possible
    stopped=[e for e in ev if e['how'] not in('h',) and e['p']>0]
    byt={}
    for e in stopped:byt.setdefault(round(e['t'],3),[]).append(e)
    allt={}
    for e in ev:allt.setdefault(round(e['t'],3),[]).append(e)
    for t,g in allt.items():
        ss=[x['s'] for x in g if x['how']!='u']
        if len(ss)!=len(set(ss)):errs.append(f'第 {g[0]["line"]} 行：同一條弦同時彈兩個音')
    for t,g in byt.items():
        if len(g)>1 and max(pos(x['p']) for x in g)-min(pos(x['p']) for x in g)>.12:errs.append(f'第 {g[0]["line"]} 行：同時按兩個音相距太遠，一隻左手按不到')
    for a,b in zip(stopped,stopped[1:]):
        dt=b['t']-a['t'];d=abs(pos(b['p'])-pos(a['end'] if 'end' in a else a['p']))
        if dt>0 and d/dt>1.6 and d>.08:warns.append(f'第 {b["line"]} 行：左手 {dt:.2f} 秒內移動 {d:.2f} 弦長，太快')
    # ending and shape
    last=[e for e in ev if abs(e['t']-ev[-1]['t'])<.05]
    def final(e):return opens[e['s']-1]+e['path'][-1][1] if e['path'] else e['_m']
    if tonic is not None and not any(round(final(e))%12==tonic for e in last):warns.append(f'最後一個音不是主音 {PC[tonic]}')
    gaps=[b['t']-a['t'] for a,b in zip(ev,ev[1:])]
    info=dict(out_of_mode=info_out,notes=len(ev),seconds=round(P['end']-1,1),per_second=round(len(ev)/max(P['end']-1,1),2),
              harmonics=sum(e['how']=='h' for e in ev),stopped=len(stopped),open=sum(e['p']==0 and e['how']!='h' for e in ev),
              slides=sum(bool(e['path']) or e['o']!=0 for e in ev),longest_gap=round(max(gaps or [0]),2),
              range=[PC[round(min(e['_m'] for e in ev))%12]+str(round(min(e['_m'] for e in ev))//12-1),PC[round(max(e['_m'] for e in ev))%12]+str(round(max(e['_m'] for e in ev))//12-1)])
    return dict(ok=not errs,errors=errs,warnings=warns,info=info)
if __name__=='__main__':
    R=check(sys.argv[1])
    if '--json' in sys.argv:print(json.dumps(R,ensure_ascii=False))
    else:
        print(('通過' if R['ok'] else '不通過'),R['info'])
        for x in R['errors']:print(' 錯',x)
        for x in R['warnings'][:12]:print(' 注意',x)
        if len(R['warnings'])>12:print(f' …另有 {len(R["warnings"])-12} 則注意')
    sys.exit(0 if R['ok'] else 1)
