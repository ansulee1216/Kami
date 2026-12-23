"""Rebuild site/data/library.json from the workbook (pipeline/workbook/Kami_Database.xlsx).
Usage: python3 pipeline/build_library.py [workbook.xlsx]"""
import openpyxl, json, re, collections, datetime
import sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'pipeline/workbook/Kami_Database.xlsx')
wb=openpyxl.load_workbook(SRC,read_only=True)
def sheet(n):
    R=list(wb[n].iter_rows(values_only=True)); H=R[0]; ix={h:i for i,h in enumerate(H)}
    return [list(r) for r in R[1:] if any(v is not None for v in r)], ix
def split_names(s):
    out=[]
    for part in (s or '').split(' / '):
        part=part.strip()
        if not part: continue
        m=re.match(r'^(.*?)\s*\(([^()]*)\)\s*$',part)
        if m and m.group(1).strip(): out+= [m.group(1).strip(), m.group(2).strip()]
        else: out.append(part)
    seen=[];[seen.append(x) for x in out if x and x not in seen];return seen
def csv(s): return [t.strip() for t in (s or '').split(',') if t.strip()]
# ---- load both sheets, then apply research not yet written into the workbook (see pipeline/research.py)
A,ai=sheet('Anime'); A.sort(key=lambda r:r[ai['Rank']])
C,ci=sheet('Characters'); C=[r for r in C if r[ci['Name']]]; C.sort(key=lambda r:r[ci['Rank']])
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import research
_n = research.overlay(C, ci, A, ai)
if _n: print(f'applied {_n} pending research item(s) on top of the workbook')
# ---- loose tags: titles that carry a tag but don't fit the question built on it (see pipeline/tag_fixes.json)
import json as _j
_fx=_j.load(open(os.path.join(ROOT,'pipeline/tag_fixes.json'),encoding='utf-8')); _rm=0
_nn=lambda x: research.norm(str(x).replace('☆',''))
for _tag,_names in _fx.items():
    _col=ai['Genres'] if _tag.startswith('G:') else ai['Tags']; _t=_tag[2:] if _tag.startswith('G:') else _tag
    _ex={_nn(x) for x in _names if not x.endswith('*')}; _pre=tuple(_nn(x[:-1]) for x in _names if x.endswith('*')); _hit=set()
    for r in A:
        cur=csv(r[_col])
        if _t not in cur: continue
        n=_nn(r[ai['English title']] or r[ai['Title (romaji)']])
        m=[x for x in _pre if n.startswith(x)]
        if n in _ex or m: cur.remove(_t); r[_col]=', '.join(cur); _rm+=1; _hit.add(n); _hit.update(m)
    _miss=[x for x in _names if _nn(x.rstrip('*')) not in _hit]
    if _miss: print('tag_fixes: no match for',_tag,_miss)
print(f'removed {_rm} loose tag(s)')
# ---- anime
tagc=collections.Counter()
for r in A:
    for g in csv(r[ai['Genres']]): tagc['G:'+g]+=1
    for t in csv(r[ai['Tags']]): tagc[t]+=1
tags=[t for t,_ in sorted(tagc.items(),key=lambda x:(-x[1],x[0]))]; tix={t:i for i,t in enumerate(tags)}
anime=[]
for r in A:
    tl=['G:'+g for g in csv(r[ai['Genres']])]+csv(r[ai['Tags']])
    aid=r[ai['AniList ID']]; mal=r[ai['MyAnimeList ID']]
    anime.append([int(aid) if aid and str(aid).isdigit() else 0, r[ai['Title (romaji)']] or '', r[ai['English title']] or '',
        split_names(r[ai['Other titles']]), int(r[ai['AniList members']] or 0), [tix[t] for t in dict.fromkeys(tl)],
        r[ai['Year']] or 0, r[ai['Format']] or '', int(mal) if mal and str(mal).isdigit() else 0])
# ---- characters
trc=collections.Counter(t for r in C for t in csv(r[ci['Traits']]))
traits=[t for t,_ in sorted(trc.items(),key=lambda x:(-x[1],x[0]))]; trix={t:i for i,t in enumerate(traits)}
chars=[[r[ci['Name']].strip(), [a for a in split_names(r[ci['Other names']]) if a!=r[ci['Name']].strip()], int(r[ci['AniList favorites']] or 0),
        r[ci['Anime']] or '', [trix[t] for t in dict.fromkeys(csv(r[ci['Traits']]))]] for r in C]
codes={'g':'wears glasses','s':'scar on face','f':'can fly or levitate','w':'fights with a sword','F':'fire powers','I':'ice powers',
 'L':'lightning powers','t':'can transform','n':'not human','m':'wears a mask','h':'iconic hat','e':'animal ears','R':'red hair',
 'W':'white or silver hair','P':'pink hair','B':'blue hair','Y':'blonde hair','k':'royalty','T':'teacher','v':'has been an antagonist'}
assert all(v in trix for v in codes.values()), [v for v in codes.values() if v not in trix]
lib={'v':3,'built':datetime.date.today().isoformat(),'tags':tags,'anime':anime,'traits':traits,'codes':codes,'chars':chars}
json.dump(lib,open(os.path.join(ROOT,'site/data/library.json'),'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
print(len(anime),len(chars),len(tags),len(traits), sum(1 for c in chars if c[4]))
