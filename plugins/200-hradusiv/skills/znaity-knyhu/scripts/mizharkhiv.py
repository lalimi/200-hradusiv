#!/usr/bin/env python3
"""Пошук справ у Міжархівному пошуковому порталі (searcharchives.net.ua) одразу в усіх його архівах.

  python3 mizharkhiv.py "Вигадане костьол" "Вигадане метрична" --lim 40
  python3 mizharkhiv.py "Вигадане церква" --filtr "народж|метрич" --bud

Портал видає й справи, де є лише одне слово із запиту, тому скрипт лишає ті, де трапилися всі
(за початком слова, щоб ловити відмінки). З --bud показує все підряд.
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


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('zapyty', nargs='+'); a.add_argument('--filtr', help='додатковий регулярний вираз'); a.add_argument('--bud', action='store_true', help='не вимагати всіх слів запиту'); a.add_argument('--lim', type=int, default=40)
    x = a.parse_args()
    ids = re.findall(r'name="archive-id"\s+value="(\d+)"', get(B))
    if not ids:
        sys.exit('Портал змінив форму пошуку, перелік архівів не прочитався. Шукайте в браузері: ' + B)
    for k, q in enumerate(x.zapyty):
        if k: time.sleep(1.5)
        t = tekst(get(B + 'search/?' + urllib.parse.urlencode([('Search', q), ('Digitized', '0')] + [(f'ArchiveIDs[{i}]', v) for i, v in enumerate(ids)])))
        if 'Результати пошуку' not in t:
            print(f'## {q}: портал не показав сторінку результатів. Це не означає, що справ немає: змініть слова або спробуйте в браузері {B}')
            continue
        t = t[t.index('Результати пошуку'):]
        j = [m.start() for m in re.finditer(r'Фонд \S+ (?:Опис|\d{4})', t)]
        R = list(dict.fromkeys(t[p:n].strip() for p, n in zip(j, j[1:] + [len(t)])))
        osn = [re.escape(w[:max(4, len(w) - 2)]) for w in re.findall(r"[\w'’-]+", q)]
        H = [r for r in R if (x.bud or all(re.search(o, r, re.I) for o in osn)) and (not x.filtr or re.search(x.filtr, r, re.I))]
        print(f'## {q}: архівів {len(ids)}, записів {len(R)}, підходить {len(H)}')
        for r in H[:x.lim]: print('-', re.sub(r' (Переглянути|Історична довідка).*', '', r)[:300])
        if len(H) > x.lim: print(f'… ще {len(H) - x.lim}, уточніть запит')
