#!/usr/bin/env python3
"""Качиний Інспектор (inspector.duckarchive.com): один пошук по описах багатьох українських архівів і перевірка, чи є скан.

  python3 duck.py poshuk "Назва села" --roky 1905-1915                 усе, де є ця назва
  python3 duck.py poshuk "Назва села" --roky 1911 --onlain --arkhiv ДАВіО
  python3 duck.py poshuk "Назва" --neshyvko                            приблизний збіг, якщо написання інше
  python3 duck.py shyfr ДАВіО --filtr "метричн|консистор"              фонди архіву
  python3 duck.py shyfr ДАВіО 904                                      описи фонду
  python3 duck.py shyfr ДАВіО 904 1 --filtr "Назва" --roky 1912        справи опису
  python3 duck.py shyfr ДАВіО 904 1 203                                одна справа: хто вів, роки, де є копії

Пишіть кирилицею, архів скороченням, як у шифрі. Проєкт волонтерський: не більше 5 запитів за 10 секунд, скрипт сам тримає паузу.
Шукайте місця й церкви, а не живих людей. Порожньо не означає, що справи немає."""
import argparse, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

UA = os.environ.get('HRADUSIV_UA', '200-hradusiv/1.0')
SAIT = 'https://inspector.duckarchive.com'
ost = [0.0]


def zapyt(u, tilo=None):
    time.sleep(max(0, 2.2 - (time.time() - ost[0]))); ost[0] = time.time()
    r = urllib.request.Request(SAIT + u, headers={'User-Agent': UA, 'Content-Type': 'application/json'}, data=json.dumps(tilo).encode() if tilo is not None else None)
    try:
        with urllib.request.urlopen(r, timeout=55) as o: return json.load(o)
    except urllib.error.HTTPError as e:
        if e.code == 404: sys.exit('Такого шифру в каталозі немає. Перевірте скорочення архіву й номери: радянські фонди бувають із «Р» (Р6193 або Р-6193).')
        if e.code == 400: sys.exit('Каталог не прийняв запит. Перевірте, чи немає латинських літер: він розуміє лише кирилицю.')
        sys.exit(f'Каталог відповів {e.code}. Спробуйте пізніше або відкрийте {SAIT} у браузері.')
    except (OSError, ValueError) as e: sys.exit(f'Каталог не відповів: {e}')


def roky(x): return ', '.join(f"{y['start_year']}" if y['start_year'] == y['end_year'] else f"{y['start_year']}–{y['end_year']}" for y in x.get('years') or []) or 'роки не вказано'
def mezhi(s):
    if not s: return None
    m = re.fullmatch(r'(\d{4})(?:\s*[-–]\s*(\d{4}))?', s.strip())
    if not m: sys.exit('Роки пишіть як 1911 або 1905-1915')
    return int(m[1]), int(m[2] or m[1])
def adresa(ch): return SAIT + '/archives/' + '/'.join(urllib.parse.quote(v, safe='') for v in ch)
def rivno(t): return re.sub(r'\s+', ' ', t or 'без назви').strip()


def poshuk(x):
    t = {'title': x.nazva}
    if x.arkhiv: t['archive'] = x.arkhiv
    if x.onlain: t['is_online'] = True
    if x.neshyvko: t['fuzziness'] = 0.4
    if m := mezhi(x.roky): t['year_from'], t['year_to'] = str(m[0]), str(m[1])
    F = zapyt('/api/search', t)
    if not isinstance(F, list): sys.exit('Незрозуміла відповідь каталогу')
    H = [f for f in F if not x.filtr or re.search(x.filtr, f"{f.get('title')} {f.get('info')} {' '.join(f.get('tags') or [])}", re.I)]
    print(f'Знайдено {len(F)}' + (' (це межа каталогу, звузьте роки або архів)' if len(F) >= 50 else '') + (f', після відбору {len(H)}' if x.filtr else ''))
    for f in H[:x.lim]:
        k = f['full_code'].split('-')
        a = k if len(k) == 4 else [k[0], '-'.join(k[1:-2]), k[-2], k[-1]]
        print(f"- {'/'.join(a)} | {roky(f)} | {'є онлайн' if f.get('is_online') else 'скану не видно'} | {rivno(f.get('title'))[:230]}\n    {adresa(a)}")
    if len(H) > x.lim: print(f'… ще {len(H) - x.lim}')
    if not F: print('Спробуйте стару назву села, назву парафії, --neshyvko або пошук без років.')


def shyfr(x):
    n = len(x.shyfr)
    if n > 4: sys.exit('Шифр має до чотирьох частин: архів фонд опис справа')
    u = '/api/catalog/' + '/'.join(urllib.parse.quote(v, safe='') for v in x.shyfr)
    d = zapyt(u); print('/'.join(x.shyfr) + ':', rivno(d.get('title')), '|', adresa(x.shyfr))
    if n == 4:
        print('  роки:', roky(d))
        for c in d.get('authors') or []: print('  хто вів:', c['author']['title'])
        K = {urllib.parse.urlsplit(c['url']).netloc for c in d.get('online_copies') or [] if c.get('availability') == 'PUBLIC'}
        print('  копії онлайн:', ', '.join(sorted(K)) + ' (посилання на сторінці справи вгорі)' if K else 'не видно: спитайте архів'); return
    kl = ('fonds', 'inventories', 'files')[n - 1]; F = d.get(kl) or []; s = 1; m = mezhi(x.roky)
    while kl == 'files' and len(F) == 5000 * s and s < 8: F += zapyt(f'{u}?page={s}').get('files') or []; s += 1
    H = [f for f in F if (not x.filtr or re.search(x.filtr, f.get('title') or '', re.I)) and (not m or any(y['start_year'] <= m[1] and y['end_year'] >= m[0] for y in f.get('years') or []))]
    H.sort(key=lambda f: ([int(v) for v in re.findall(r'\d+', f['code'])] or [10 ** 9], f['code']))
    print({'fonds': 'Фондів', 'inventories': 'Описів', 'files': 'Справ'}[kl], len(F), '| підходить', len(H))
    for f in H[:x.lim]: print('-', f['code'], '|', roky(f), '|', rivno(f.get('title'))[:230])
    if len(H) > x.lim: print(f'… ще {len(H) - x.lim}, уточніть --filtr або --roky')


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); q = a.add_subparsers(dest='d', required=True)
    p = q.add_parser('poshuk'); p.add_argument('nazva'); p.add_argument('--arkhiv'); p.add_argument('--onlain', action='store_true'); p.add_argument('--neshyvko', action='store_true')
    s = q.add_parser('shyfr'); s.add_argument('shyfr', nargs='+', metavar='архів фонд опис справа')
    for r in (p, s): r.add_argument('--roky'); r.add_argument('--filtr', help='слово або регулярний вираз'); r.add_argument('--lim', type=int, default=30)
    x = a.parse_args(); (poshuk if x.d == 'poshuk' else shyfr)(x)
