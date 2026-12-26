#!/usr/bin/env python3
"""Дати в старих книгах.

  python3 daty.py styl 01.10.1893          старий стиль -> новий
  python3 daty.py styl 13.10.1893 --nazad  новий стиль -> старий
  python3 daty.py vik 1926-12-17 30        вік у документі -> імовірні роки народження
  python3 daty.py storinka 12 96 1 10 --ostannia 120 --misiats 6
        місяць 1 починається на с. 12, місяць 10 на с. 96: де приблизно шукати місяць 6"""
import argparse, re, sys
from datetime import date, timedelta


def rozibraty(t):
    m = re.fullmatch(r'(\d{1,2})[./](\d{1,2})[./](\d{4})', t)
    if m: d, mo, y = map(int, m.groups())
    else:
        m = re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', t)
        if not m: sys.exit('Дата: 01.10.1893 або 1893-10-01')
        y, mo, d = map(int, m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= 31): sys.exit('Такої дати немає')
    return y, mo, d


def jdn(y, m, d, yul):
    a = (14 - m) // 12; Y = y + 4800 - a; M = m + 12 * a - 3
    n = d + (153 * M + 2) // 5 + 365 * Y + Y // 4
    return n - 32083 if yul else n - Y // 100 + Y // 400 - 32045


def z_jdn(j, yul):
    if yul: b, c = 0, j + 32082
    else:
        a = j + 32044; b = (4 * a + 3) // 146097; c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461; e = c - 1461 * d // 4; m = (5 * e + 2) // 153
    return 100 * b + d - 4800 + m // 10, m + 3 - 12 * (m // 10), e - (153 * m + 2) // 5 + 1


def styl(t, nazad=False):
    y, m, d = rozibraty(t); j = jdn(y, m, d, not nazad)
    if z_jdn(j, not nazad) != (y, m, d): sys.exit('Такої дати в цьому календарі немає')
    return z_jdn(j, nazad)


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest='diia', required=True)
    p = s.add_parser('styl'); p.add_argument('data'); p.add_argument('--nazad', action='store_true')
    p = s.add_parser('vik'); p.add_argument('data'); p.add_argument('rokiv', type=int); p.add_argument('--pokhybka', type=int, default=2, help='вік часто записували на око')
    p = s.add_parser('storinka'); p.add_argument('s1', type=int); p.add_argument('s2', type=int); p.add_argument('m1', type=int); p.add_argument('m2', type=int); p.add_argument('--misiats', type=int, required=True); p.add_argument('--ostannia', type=int)
    x = a.parse_args()
    if x.diia == 'styl':
        y, m, d = styl(x.data, x.nazad)
        print(f'{d:02d}.{m:02d}.{y} за {"старим" if x.nazad else "новим"} стилем')
        if not x.nazad and rozibraty(x.data) >= (1918, 2, 16):
            print('Увага: в Україні цивільний новий стиль діє з 1 березня 1918 року. Перевірте, чи книга справді вела старий.')
    elif x.diia == 'vik':
        y, m, d = rozibraty(x.data); lo, hi = y - x.rokiv - 1, y - x.rokiv
        print(f'Точний вік дає {lo} або {hi}. З похибкою ±{x.pokhybka}: шукати {lo - x.pokhybka}–{hi + x.pokhybka}.')
    else:
        if x.m1 == x.m2: sys.exit('Потрібні дві різні точки')
        n = x.s1 + (x.s2 - x.s1) * (x.misiats - x.m1) / (x.m2 - x.m1)
        if x.ostannia: n = min(n, x.ostannia)
        print(f'Почати приблизно зі с. {max(1, round(n))}, далі звірити місяць на сторінці й уточнити.')
