#!/usr/bin/env python3
"""Сторінки метричних книг із Вікісховища: знайти файл, дізнатися розмір, завантажити потрібні сторінки.

  python3 skany.py znaity "Метрична книга 1911 Бердичівського повіту"
  python3 skany.py info "АРХІВ 1-2-3. 1911. ….pdf"
  python3 skany.py storinky "АРХІВ 1-2-3. 1911. ….pdf" 41 43 45 --teka skany
  python3 skany.py storinky "….pdf" 41 --shyryna 1920

Завантажує лише названі сторінки, а не всю книгу: сайт часто відповідає 429 «забагато запитів».
Скрипт іде в одну чергу й чекає, скільки просить сайт. Не запускайте кілька копій одразу."""
import argparse, hashlib, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = os.environ.get('HRADUSIV_UA', '200-hradusiv/1.0')
API = 'https://commons.wikimedia.org/w/api.php?'
SHYRYNY = (500, 960, 1280, 1920, 3840)  # інших ширин Вікісховище не віддає


def zapyt(url, binary=False):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=70) as r:
        d = r.read()
    return d if binary else d.decode('utf-8', 'replace')


def api(**k):
    for _ in range(5):
        try:
            r = json.loads(zapyt(API + urllib.parse.urlencode(dict(k, format='json', formatversion=2))))
            if 'error' not in r:
                return r
            c = r['error'].get('code', 'помилка')
            time.sleep(10)
        except urllib.error.HTTPError as e:
            c = e.code
            if c != 429:
                break
            ra = e.headers.get('Retry-After', '')
            time.sleep(max(10, int(ra) + 2 if ra.isdigit() else 10))
        except (OSError, ValueError) as e:
            sys.exit(f'Немає зв\'язку з Вікісховищем: {e}. Це не означає, що файла немає.')
    sys.exit(f'Вікісховище відповіло {c}. Спробуйте за кілька хвилин. Назва файла часто є і на сторінці справи у Вікіджерелах: vikidzherela.py storinka …')


def nazva(t):
    m = re.search(r'[?&]title=([^&#]+)', t)      # посилання, яке друкує сам скрипт
    if m: t = m[1].replace('+', ' ')
    t = re.sub(r'^(File|Файл):', '', urllib.parse.unquote(t.split('/wiki/')[-1]).strip()).replace('_', ' ')
    return t[:1].upper() + t[1:]


def znaity(q, lim):
    r = api(action='query', list='search', srsearch=q, srnamespace=6, srlimit=lim)['query']
    print('Збігів:', r['searchinfo']['totalhits'])
    for x in r['search']:
        print('-', x['title'][5:])


def info(t):
    p = api(action='query', titles='File:' + nazva(t), prop='imageinfo', iiprop='size|url')['query']['pages'][0]
    if 'imageinfo' not in p:
        sys.exit('Файла з такою назвою немає. Назву треба скопіювати точно, разом із .pdf')
    i = p['imageinfo'][0]
    print(f'{nazva(t)}\nсторінок: {i.get("pagecount", "?")}, розмір: {i["size"] / 1e6:.0f} МБ\n{i["descriptionurl"]}')


def posylannia(t, p):
    return 'https://commons.wikimedia.org/w/index.php?' + urllib.parse.urlencode({'title': 'File:' + nazva(t).replace(' ', '_'), 'page': p})


def adresa(t, p, w):
    f = nazva(t).replace(' ', '_')
    h = hashlib.md5(f.encode()).hexdigest()
    q = urllib.parse.quote(f, safe="()'!*,;:@")
    return f'https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/page{p}-{w}px-{q}.jpg'


def storinka(t, p, w, teka, sprob=16):
    o = os.path.join(teka, f'{hashlib.md5(nazva(t).encode()).hexdigest()[:6]}_{p:04d}_{w}.jpg')
    if os.path.exists(o):
        return o, 'вже є'
    for _ in range(sprob):
        try:
            d = zapyt(adresa(t, p, w), True)
            if d[:3] != b'\xff\xd8\xff':
                return o, 'це не зображення'
            open(o, 'wb').write(d)
            return o, 'готово'
        except urllib.error.HTTPError as e:
            if e.code != 429:
                return o, f'відповідь {e.code}: перевірте назву й номер сторінки'
            ra = e.headers.get('Retry-After', '')
            time.sleep(max(20, int(ra) + 3 if ra.isdigit() else 20))
        except OSError:
            time.sleep(10)
    return o, 'ліміт сайту, спробуйте пізніше'


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest='diia', required=True)
    p = s.add_parser('znaity'); p.add_argument('q'); p.add_argument('--lim', type=int, default=20)
    p = s.add_parser('info'); p.add_argument('fail')
    p = s.add_parser('storinky'); p.add_argument('fail'); p.add_argument('n', type=int, nargs='+'); p.add_argument('--shyryna', type=int, default=960, choices=SHYRYNY); p.add_argument('--teka', default='skany')
    x = a.parse_args()
    if x.diia == 'znaity': znaity(x.q, x.lim)
    elif x.diia == 'info': info(x.fail)
    else:
        os.makedirs(x.teka, exist_ok=True)
        for k, n in enumerate(x.n):
            if k: time.sleep(6 + random.random() * 4)
            o, st = storinka(x.fail, n, x.shyryna, x.teka)
            print(time.strftime('%H:%M:%S'), n, st, o, flush=True)
            print('  відкрити в браузері:', posylannia(x.fail, n))
            if st.startswith('ліміт'): sys.exit(1)
