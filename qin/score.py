"""A piece as data, and how to write it as a .qin score.
piece = dict(name, opens=[7 midi pitches], do=0-11, quarter=seconds, sections=[section]); section = [bar]; bar = [(length in quarter notes, [(how, string 0-6, place)])]
how: o open, s stopped, u left hand alone, h harmonic. place: semitones above the open string, or the 徽 for a harmonic. No notes = rest."""
import math
import fingering as F
from qinpu import STR,HARM
NAME='C C# D Eb E F F# G Ab A Bb B'.split()
def pitch(opens,n):
    how,s,p=n;return round(opens[s]+(12*math.log2(HARM[int(p)]) if how=='h' else p))
def write(piece,notes=''):
    """Rubato and loudness are rules, not data: the last bars of a section slow down; open bass strings and left-hand notes are soft,
    the first beat of a bar is firm, and high notes that open a bar are strong."""
    o,do=piece['opens'],piece['do'];extra=sorted({(do+d)%12 for d in(0,2,4,7,9)}-{x%12 for x in o})
    L=([f'# {notes}'] if notes else [])+[f'# 主音 {NAME[do]}']+(['# 變音 '+' '.join(NAME[x] for x in extra)] if extra else [])+[f'曲名 {piece["name"]}','定弦 '+' '.join(NAME[m%12]+str(m//12-1) for m in o)]
    tops=sorted(max(pitch(o,n) for n in ns) for s in piece['sections'] for b in s for _,ns in b if ns);hi=tops[int(len(tops)*.8)] if tops else 99
    for si,s in enumerate(piece['sections']):
        L+=['',f'段 {si+1}']
        for bi,b in enumerate(s):
            left=len(s)-1-bi;slow={0:1.25,1:1.1}.get(left,1.);at=0;secs,cells=[],[]
            for d,ns in b:
                secs.append(max(d*piece['quarter']*slow,.12));beat=at%1<1e-6;out=[]
                for how,st,p in ns:
                    v='輕' if how in'uh' or not beat or how=='o' and st<3 else '重' if at<1e-6 and pitch(o,(how,st,p))>=hi else '平'
                    h=f'{F.hui_of(p):g}' if how in'su' else ''
                    out.append({'o':'散','h':f'泛{p:g}','u':f'走{h}','s':F.finger(p,st)+h}[how]+STR[st]+' '+v)
                cells.append(' + '.join(out) or '-');at+=d
            L.append('+'.join(f'{x:.2f}' for x in secs)+' | '+' | '.join(cells))
    return '\n'.join(L)+'\n'
