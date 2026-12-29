#!/usr/bin/env python3
"""Уся справа у GEDCOM 5.5.1: з братами, сестрами, джерелами й статусами, для MyHeritage, Geni чи Gramps.

  python3 gedcom_spravy.py <тека справи> [вихідний.ged] [--korin P-0001] [--lyshe-dovedene] [--bez-zhyvykh]

Бере реєстри справи (формат скіла hlybokyi-poshuk). Гіпотези потрапляють у файл із приміткою «ГІПОТЕЗА»;
з --lyshe-dovedene їх немає зовсім: так безпечніше для спільного дерева.
З --bez-zhyvykh живі й ті, про кого це невідомо, лишаються без імен, дат і джерел, а в інших немає приміток: там бувають імена живих.
Без нього у файлі є дані про живих. Не публікуйте його."""
import argparse, collections, datetime, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sprava_dani import DOVEDENO, Sprava
import sys as _s  # Windows: інакше українські літери ламають вивід
for _p in (_s.stdin, _s.stdout, _s.stderr):
    if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')

_a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
_a.add_argument('teka'); _a.add_argument('out', nargs='?'); _a.add_argument('--korin', default='P-0001'); _a.add_argument('--lyshe-dovedene', action='store_true'); _a.add_argument('--bez-zhyvykh', action='store_true')
_x = _a.parse_args(); SP = Sprava(_x.teka); P, A, ROOT = SP.P, SP.A, _x.korin
if ROOT not in P: sys.exit(f'Людини {ROOT} немає в person-register.csv')
OUT = _x.out or os.path.join(_x.teka, 'derevo-bez-zhyvykh.ged' if _x.bez_zhyvykh else 'derevo.ged')
BZ = _x.bez_zhyvykh
head, sex, name = SP.pidpys, SP.stat, SP.imia
def year(pid):
    m = re.search(r'(1[5-9]\d\d|20\d\d)', P[pid].get('birth_estimate', '') or '')
    return int(m[1]) if m else 9999
ok = lambda st, dok: dok == 'document' or not _x.lyshe_dovedene and (dok or not BZ)      # без приміток здогад не відрізнити від доведеного
par = collections.defaultdict(dict); spo = collections.defaultdict(dict)
for c, b in SP.batky.items():
    for q, (rol, st, dok, why) in b.items():
        if ok(st, dok): par[c][q] = (rol, 'family' if dok == 'oral' else 'patronymic' if dok == 'patronymic' else st, why)
for a, b in SP.shliub.items():
    for q, (st, dok, why) in b.items():
        if ok(st, dok): spo[a][q] = ('family' if dok == 'oral' else st, why)

SYLA = {'family': 1, 'patronymic': 1, 'hypothesis': 0, 'unresolved': 0}; inshi = collections.defaultdict(list)
for c, ps in par.items():      # у родині одне місце для тата й одне для мами: зайвий кандидат іде в примітку
    for s in 'MF':
        T = sorted((q for q in ps if ({'F': 'M', 'M': 'F'}.get(ps[q][0]) or sex(q)) == s), key=lambda q: -SYLA.get(ps[q][1], 2))
        for q in T[1:]: inshi[c].append((q, ps.pop(q)))
adj = collections.defaultdict(set)
for c, ps in par.items():
    for p in ps: adj[c].add(p); adj[p].add(c)
for a in spo:
    for b in spo[a]: adj[a].add(b)
inc, st = {ROOT}, [ROOT]
while st:
    x = st.pop()
    for y in adj[x]:
        if y not in inc: inc.add(y); st.append(y)

MON = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
def _den(d, m, r):
    """Дата, якщо такий день і місяць бувають; 1911-00-00 дає лише рік."""
    d, m = int(d or 0), int(m or 0)
    return (f'{d} ' if 1 <= d <= 31 and 1 <= m <= 12 else '') + (f'{MON[m - 1]} ' if 1 <= m <= 12 else '') + r

def gdate(s):
    s = re.sub(r'\s*(?:рр?\.|рік|року|роки|років)(?:\s*н\.)?\s*$', '', re.split(r'[(,;]', (s or ''))[0].strip().lower()).strip()
    s = re.sub(r'^(?:близько|прибл(?:изно|\.)|десь|~|біля|ок(?:оло|\.))\s*', 'бл. ', s)
    if not s: return ''
    m = re.fullmatch(r'(\d{4})-(\d{1,2})(?:-(\d{1,2}))?', s)
    if m and not (len(m[2]) == 2 and not m[3] and int(m[2]) > 12): return _den(m[3], m[2], m[1])
    m = re.fullmatch(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', s)
    if m: return _den(m[1], m[2], m[3])
    m = re.fullmatch(r'(\d{1,2})\.(\d{4})', s)
    if m: return _den(0, m[1], m[2])
    m = re.fullmatch(r'до\s*(?:бл\.\s*)?(\d{4})', s)
    if m: return f'BEF {m[1]}'
    m = re.fullmatch(r'(?:після|по)\s*(?:\d{1,2}\.\d{1,2}\.)?(\d{4})', s)
    if m: return f'AFT {m[1]}'
    m = re.fullmatch(r'(\d{4})', s)
    if m: return m[1]
    m = re.fullmatch(r'(?:бл\.\s*)?(\d{4})\s*\??', s)
    if m: return f'ABT {m[1]}'
    m = re.fullmatch(r'(?:бл\.\s*|між\s*)?(\d{4})\s*(?:–|-|—|/|і|й|та|або|чи)\s*(\d{4})', s)
    if m: return f'BET {min(m[1], m[2])} AND {max(m[1], m[2])}'
    return ''

STATUSW = {'single-source': 'одне джерело', 'corroborated': 'підтверджено двома джерелами',
           'strongly-corroborated': 'надійно підтверджено', 'hypothesis': 'ГІПОТЕЗА', 'unresolved': 'ГІПОТЕЗА, не з\'ясовано',
           'family': 'родинний переказ', 'patronymic': 'з по батькові'}

# ---- build ----
L = []
def w(level, tag, val=''):
    val = str(val).replace('\r', ' ').replace('\n', ' ') if val else ''
    if val and not re.fullmatch(r'@[A-Z]\d+@', val): val = val.replace('@', '@@')      # посилання @I1@ не подвоювати
    line = f'{level} {tag}' + (f' {val}' if val else '')
    while len(line.encode('utf-8')) > 240:
        cut = 200
        while len(line[:cut].encode('utf-8')) > 230: cut -= 10
        cut = next((k for k in range(cut, cut - 60, -1) if ' ' not in line[k - 1:k + 1] and '@' not in line[k - 1:k + 1]), cut)      # пробіл на межі рядка програми гублять
        L.append(line[:cut]); line = f'{level if tag == "CONT" else level + 1} CONC ' + line[cut:]
    L.append(line)

def wnote(level, text):
    if BZ: return
    parts = text.split('\n')
    w(level, 'NOTE', parts[0])
    for p in parts[1:]: w(level + 1, 'CONT', p)

ids = {pid: f'@I{n}@' for n, pid in enumerate(sorted(inc), 1)}
srcs = {}
fams = {}
for c in sorted(inc):
    ps = [p for p in par.get(c, {}) if p in inc]
    key = frozenset(ps)
    if len(ps) == 1:
        (p,) = ps
        sp = [s for s in spo.get(p, {}) if s in inc]
        # only a documented spouse is not enough to add a second parent; keep single-parent family
    if ps: fams.setdefault(key, []).append(c)
for a in sorted(inc):
    for b in spo.get(a, {}):
        if b in inc and frozenset((a, b)) not in fams: fams.setdefault(frozenset((a, b)), [])
fid = {k: f'@F{n}@' for n, k in enumerate(sorted(fams, key=lambda k: sorted(k)), 1)}

w(0, 'HEAD'); w(1, 'SOUR', '200-HRADUSIV'); w(2, 'NAME', '200 hradusiv')
w(1, 'DATE', datetime.date.today().strftime('%d %b %Y').upper())
w(1, 'GEDC'); w(2, 'VERS', '5.5.1'); w(2, 'FORM', 'LINEAGE-LINKED'); w(1, 'CHAR', 'UTF-8'); w(1, 'LANG', 'Ukrainian')
w(1, 'SUBM', '@U1@')
w(0, '@U1@ SUBM'); w(1, 'NAME', 'Researcher')

for pid in sorted(inc):
    p = P[pid]; gn, sn = name(pid); sx = sex(pid)
    w(0, f'{ids[pid]} INDI')
    if BZ and SP.khovaty(pid):
        w(1, 'NAME', 'Приховано //'); w(1, 'SEX', sx)
        for k, f in fid.items():
            if pid in k: w(1, 'FAMS', f)
        for k, f in fid.items():
            if pid in fams[k]: w(1, 'FAMC', f)
        continue
    w(1, 'NAME', f'{gn} /{sn}/'.strip())
    if gn: w(2, 'GIVN', gn)
    if sn: w(2, 'SURN', sn)
    w(1, 'SEX', sx)
    b, d = p['birth_estimate'], p['death_estimate']
    if gdate(b):
        w(1, 'BIRT'); w(2, 'DATE', gdate(b))
    dd = '' if d.strip().startswith('після') else gdate(d)      # «після 1935» = був живий, а не дата смерті
    dead = d or p['living_status'].lower().startswith('deceased')
    if dead:
        w(1, 'DEAT', '' if dd else 'Y')
        if dd: w(2, 'DATE', dd)
    arts = [x.strip() for x in re.split(r'[;, ]+', p['source_artifact_ids']) if x.strip() in A]
    for aid in arts if not BZ else ():      # у назвах документів бувають імена живих
        if aid not in srcs: srcs[aid] = f'@S{len(srcs) + 1}@'
        w(1, 'SOUR', srcs[aid])
    w(1, 'REFN', pid)
    bits = [f'Як у документах: {p["names_as_written"]}' if p['names_as_written'] else '',
            f'Народження (як записано): {b}' if b else '', f'Смерть (як записано): {d}' if d else '',
            f'Місця: {p["places"]}' if p['places'] else '',
            f'Статус у дослідженні: {p["candidate_status"]}' if p['candidate_status'] else '',
            p['notes'] if p['notes'] else '']
    pn = [f'{"батько" if v[0] == "F" else "мати" if v[0] == "M" else "батько/мати"} {head(q)} — {STATUSW.get(v[1], v[1])}'
          for q, v in par.get(pid, {}).items() if q in inc]
    pn += [f'інший кандидат: {head(q)} — {STATUSW.get(v[1], v[1])}' for q, v in inshi.get(pid, [])]
    if pn: bits.append('Зв’язки з батьками: ' + '; '.join(pn))
    wnote(1, '\n'.join(x for x in bits if x))
    for k, f in fid.items():
        if pid in k: w(1, 'FAMS', f)
    for k, f in fid.items():
        if pid in fams[k]: w(1, 'FAMC', f)

for k, f in fid.items():
    w(0, f'{f} FAM')
    mem = sorted(k, key=lambda x: sex(x) != 'M')
    for m in mem:
        w(1, 'HUSB' if sex(m) == 'M' and not any(sex(o) == 'M' and o != m and mem.index(o) < mem.index(m) for o in mem) else 'WIFE', ids[m])
    if len(k) == 2:
        a, b = tuple(k)
        if b in spo.get(a, {}):
            s, why = spo[a][b]
            w(1, 'MARR', 'Y'); wnote(2, f'Шлюб: {STATUSW.get(s, s)}. {why}')
    for c in sorted(fams[k], key=year):
        w(1, 'CHIL', ids[c])
    if BZ and any(v[1] not in DOVEDENO for c in fams[k] for q, v in par[c].items() if q in k): w(1, 'NOTE', 'Батьківство в цій родині відоме зі слів рідних або з по батькові, документом не доведене.')
    weak = [(c, q, v) for c in fams[k] for q, v in par[c].items() if q in k and v[1] not in DOVEDENO]
    if weak:
        wnote(1, 'Непідтверджені зв’язки: ' + '; '.join(f'{head(q)} → {head(c)}: {STATUSW.get(v[1], v[1])}' + (f' ({v[2]})' if v[1] in ('hypothesis', 'unresolved') else '') for c, q, v in weak))

for aid, s in srcs.items():
    a = A[aid]
    w(0, f'{s} SOUR')
    w(1, 'TITL', (a['source_title'] or aid)[:240])
    if a['repository_or_archive']: w(1, 'AUTH', a['repository_or_archive'][:200])
    pub = ' '.join(x for x in (a['archival_reference'][:200], a['source_url_or_path'] if a['source_url_or_path'].startswith('http') else '') if x)
    if pub: w(1, 'PUBL', pub)
    if a['summary']: wnote(1, a['summary'])
w(0, 'TRLR')
open(OUT, 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')
print(f'Готово: {OUT}. Людей {len(inc)}, родин {len(fid)}, джерел {len(srcs)}.')
zh = [p for p in inc if SP.khovaty(p)]
if BZ: print(f'Приховано людей: {len(zh)}.')
elif zh: print(f'Увага: живих або з невідомою долею {len(zh)}. Файл не для чужих; для спільного дерева зробіть із --bez-zhyvykh.')
