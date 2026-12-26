#!/usr/bin/env python3
"""Пошук справ у Міжархівному пошуковому порталі (searcharchives.net.ua) одразу в усіх його архівах.

  python3 mizharkhiv.py "Вигадане костьол" "Вигадане метрична" --lim 40
  python3 mizharkhiv.py "Вигадане" --filtr "народж|метрич|церкв"

Портал видає й справи, де є лише одне слово із запиту, тому скрипт лишає ті, де трапилися всі
(з урахуванням відмінків). З --bud показує все підряд. На деякі пари слів портал не дає сторінки
результатів: тоді скрипт сам повторює пошук лише за першим словом, тож назву села пишіть першою.
Пошук іде за описами справ, а не за вмістом книг. Живих людей через нього не шукати."""
import argparse, html, os, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = os.environ.get('HRADUSIV_UA', '200-hradusiv/1.0')
B = 'https://searcharchives.net.ua/'


def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=60) as r:
            return r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        sys.exit(f'Портал відповів {e.code}. Спробуйте в браузері: {B}')
    except OSError as e:
        sys.exit(f'Портал не відповідає: {e}')


def tekst(t):
    return re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', re.sub(r'<(script|style)[\s\S]*?</\1>', '', t))))


def vzirets(w):
    """Слово з будь-яким відмінком: «Погребище» ловить «Погребища», але не сусідні «Погреби»."""
    if re.search('(?i)[ії]в$', w): return r'\b' + re.escape(w[:-2]) + r'[іїеєо]в\w{0,2}\b'
    k = w[:-1] if len(w) > 4 and re.search('(?i)[аеєиіїоуюяйь]$', w) else w
    return r'\b' + re.escape(k) + r'\w{0,2}\b'


def shukaty(q, ids):
    t = tekst(get(B + 'search/?' + urllib.parse.urlencode([('Search', q), ('Digitized', '0')] + [(f'ArchiveIDs[{i}]', v) for i, v in enumerate(ids)])))
    if 'Результати пошуку' not in t: return None
    t = t[t.index('Результати пошуку'):]
    j = [m.start() for m in re.finditer(r'Фонд \S+ (?:Опис|\d{4})', t)]
    return list(dict.fromkeys(t[p:n].strip() for p, n in zip(j, j[1:] + [len(t)])))


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('zapyty', nargs='+'); a.add_argument('--filtr', help='додатковий регулярний вираз'); a.add_argument('--bud', action='store_true', help='не вимагати всіх слів запиту'); a.add_argument('--lim', type=int, default=40)
    x = a.parse_args()
    ids = re.findall(r'name="archive-id"\s+value="(\d+)"', get(B))
    if not ids:
        sys.exit('Портал змінив форму пошуку, перелік архівів не прочитався. Шукайте в браузері: ' + B)
    for k, q in enumerate(x.zapyty):
        if k: time.sleep(1.5)
        R, slova = shukaty(q, ids), re.findall(r"[\w'’-]+", q)
        if R is None and len(slova) > 1:
            time.sleep(1.5); R = shukaty(slova[0], ids); print(f'## {q}: на всі слова разом портал не відповів, шукаю «{slova[0]}» і відбираю сам')
        if R is None:
            print(f'## {q}: портал не показав сторінку результатів. Це не означає, що справ немає: змініть слова або спробуйте в браузері {B}')
            continue
        osn = [vzirets(w) for w in slova]
        H = [r for r in R if (x.bud or all(re.search(o, r, re.I) for o in osn)) and (not x.filtr or re.search(x.filtr, r, re.I))]
        print(f'## {q}: архівів {len(ids)}, записів {len(R)}, підходить {len(H)}')
        for r in H[:x.lim]: print('-', re.sub(r' (Переглянути|Історична довідка).*', '', r)[:300])
        if len(H) > x.lim: print(f'… ще {len(H) - x.lim}, уточніть запит')
