#!/usr/bin/env python3
"""Описи архівів на українських Вікіджерелах: пошук, перегляд опису з фільтром, сирий текст сторінки.

  python3 vikidzherela.py poshuk "Вигадане метрична"
  python3 vikidzherela.py opys "Архів:ДАХмО/17/1" --filtr "костел|косцел" --roky 1890-1920
  python3 vikidzherela.py storinka "Архів:АРХІВ/фонд/опис/справа"

Лише стандартна бібліотека. Запити йдуть по одному; на відповідь 429 скрипт чекає, скільки просить сайт."""
import argparse, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = os.environ.get('HRADUSIV_UA', '200-hradusiv/1.0')
API = 'https://uk.wikisource.org/w/api.php?'


def get(url, sprob=6):
    """Повертає (код, текст). Чекає Retry-After, паралельно нічого не шле."""
    for n in range(sprob):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40) as r:
                return r.status, r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or n == sprob - 1:
                return e.code, ''
            ra = e.headers.get('Retry-After', '')
            s = max(12, int(ra) + 2 if ra.isdigit() else 12)
            print(f'Сайт просить зачекати, пауза {s} с…', file=sys.stderr, flush=True); time.sleep(s)
        except OSError as e:
            if n == sprob - 1:
                sys.exit(f'Немає зв\'язку з сайтом: {e}')
            time.sleep(5)
    return 429, ''


def vidmova(c):
    if c in (429, 503): return f'сайт перевантажений ({c}). Це не означає, що справ немає: повторіть за кілька хвилин.'
    if c == 404: return 'такої сторінки немає. Перевірте шифр і скорочення архіву.'
    return f'сайт відповів {c}.'


def chysto(t):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()


def poshuk(zapyt, lim):
    c, t = get(API + urllib.parse.urlencode(dict(action='query', list='search', srsearch=zapyt, srnamespace='*', srlimit=lim, format='json')))
    if c != 200:
        sys.exit(vidmova(c))
    r = json.loads(t).get('query')
    if not r: sys.exit('Сайт не прийняв запит. Спростіть слова й спробуйте ще раз.')
    print(f'Усього збігів: {r["searchinfo"]["totalhits"]}, показано {len(r["search"])}')
    for x in r['search']:
        print('-', x['title'], '|', chysto(x['snippet'])[:220])


def roky_v(riadok):
    """Усі роки рядка. «1905–1908» розгортається в діапазон."""
    out = set()
    for a, b in re.findall(r'\b(1[5-9]\d\d)\s*[-–—]\s*(1[5-9]\d\d)\b', riadok):
        if 0 <= int(b) - int(a) <= 120:
            out |= set(range(int(a), int(b) + 1))
    return out | {int(y) for y in re.findall(r'\b1[5-9]\d\d\b', riadok)}


def opys(nazva, filtr, roky):
    c, t = get('https://uk.wikisource.org/wiki/' + urllib.parse.quote(nazva.replace(' ', '_')))
    if c != 200:
        sys.exit(f'{nazva}: ' + vidmova(c))
    rows = []
    for r in re.findall(r'<tr[\s\S]*?</tr>', t):
        cells = [chysto(z) for z in re.findall(r'<t[dh][\s\S]*?</t[dh]>', r)]
        if cells:
            rows.append((' | '.join(cells), 'redlink=1' in r))
    lo = hi = None
    if roky:
        m = re.fullmatch(r'(\d{4})(?:\s*[-–—]\s*(\d{4}))?', roky.strip())
        if not m: sys.exit('Роки пишіть як 1911 або 1900-1920')
        lo, hi = int(m[1]), int(m[2] or m[1])
    hits = [(s, red) for s, red in rows
            if (not filtr or re.search(filtr, s, re.I)) and (lo is None or roky_v(s) & set(range(lo, hi + 1)))]
    print(f'{nazva}: рядків {len(rows)}, підходить {len(hits)}')
    for s, red in hits:
        print('-', s[:320], '[окремої сторінки справи немає]' if red else '')
    if not rows:
        pid = sorted(set(re.findall(r'title="(Архів:[^"]+)"', t)))
        print('Таблиці немає. Сторінки всередині:', *pid[:60], sep='\n  ')


def storinka(nazva):
    c, t = get(API + urllib.parse.urlencode(dict(action='query', prop='revisions', rvprop='content', rvslots='main', titles=nazva, format='json', formatversion=2)))
    if c != 200:
        sys.exit(vidmova(c))
    p = json.loads(t)['query']['pages'][0]
    print(p['revisions'][0]['slots']['main']['content'] if 'revisions' in p else 'Такої сторінки немає.')


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest='diia', required=True)
    p = s.add_parser('poshuk', help='пошук по всіх сторінках'); p.add_argument('zapyt'); p.add_argument('--lim', type=int, default=30)
    p = s.add_parser('opys', help='таблиця опису з фільтром'); p.add_argument('nazva'); p.add_argument('--filtr', help='регулярний вираз, регістр не важить'); p.add_argument('--roky', help='наприклад 1900-1920')
    p = s.add_parser('storinka', help='вікітекст сторінки'); p.add_argument('nazva')
    x = a.parse_args()
    if x.diia == 'poshuk': poshuk(x.zapyt, x.lim)
    elif x.diia == 'opys': opys(x.nazva, x.filtr, x.roky)
    else: storinka(x.nazva)
