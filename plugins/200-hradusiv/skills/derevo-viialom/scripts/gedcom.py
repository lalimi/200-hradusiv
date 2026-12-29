#!/usr/bin/env python3
"""Дерево з derevo.json у GEDCOM: файл, який відкривають MyHeritage, Geni, Gramps та інші.

  python3 gedcom.py derevo.json                   -> derevo.ged
  python3 gedcom.py derevo.json --lyshe-dokumenty   лише лінії, доведені документами

У примітці до кожної людини написано, звідки вона відома. Якщо дерево на сайті спільне або публічне,
імпортуйте лише доведене (--lyshe-dokumenty) і приберіть живих."""
import argparse, json, os
from datetime import date

ZVIDKY = {'document': 'Батьківство назване в документі.', 'oral': 'Зі слів родини, документом не доведено.', 'patronymic': "Ім'я відоме лише з по батькові дитини."}


def ryadok(riven, teg, t=''):
    """Рядок GEDCOM; довгий текст ділиться на CONC, @ подвоюється."""
    t = str(t).replace('@', '@@').replace('\n', ' '); out = []
    while len(t) > 180:
        k = next((k for k in range(180, 100, -1) if ' ' not in t[k - 1:k + 1] and '@' not in t[k - 1:k + 1]), 180)   # пробіл на межі рядка програми гублять
        out.append(t[:k]); t = t[k:]
    out.append(t)
    return [f'{riven} {teg} {out[0]}'.rstrip()] + [f'{riven + 1} CONC {v}' for v in out[1:]]


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('json'); a.add_argument('--out'); a.add_argument('--lyshe-dokumenty', action='store_true')
    x = a.parse_args(); D = json.load(open(x.json, encoding='utf-8')); L = {int(k): v for k, v in D['people'].items()}
    if x.lyshe_dokumenty:
        L = {n: p for n, p in sorted(L.items()) if n == 1 or all(L.get(n >> i, {}).get('evidence') == 'document' for i in range(n.bit_length() - 1))}
    o = ['0 HEAD', '1 SOUR 200-HRADUSIV', '1 GEDC', '2 VERS 5.5.1', '2 FORM LINEAGE-LINKED', '1 CHAR UTF-8', f'1 DATE {date.today().strftime("%d %b %Y").upper()}', '1 SUBM @U1@', '0 @U1@ SUBM', '1 NAME 200 hradusiv']
    rodyny = sorted({n // 2 for n in L if n > 1 and n // 2 in L})
    for n, p in sorted(L.items()):
        o.append(f'0 @I{n}@ INDI'); o += ryadok(1, 'NAME', f'{p.get("given", "")} /{p.get("surname", "")}/'.strip())
        if n > 1: o.append('1 SEX ' + 'MF'[n % 2])
        t = '; '.join(p.get('notes', [])); z = ZVIDKY[p.get('evidence', 'oral')] if n > 1 else ''
        if t or z: o += ryadok(1, 'NOTE', ' '.join(v for v in (z, t) if v))
        if n in rodyny: o.append(f'1 FAMC @F{n}@')
        if n > 1 and n // 2 in rodyny: o.append(f'1 FAMS @F{n // 2}@')
    for d in rodyny:
        o.append(f'0 @F{d}@ FAM')
        if 2 * d in L: o.append(f'1 HUSB @I{2 * d}@')
        if 2 * d + 1 in L: o.append(f'1 WIFE @I{2 * d + 1}@')
        o.append(f'1 CHIL @I{d}@')
        if 2 * d in [m - m % 2 for m in D.get('marriages', [])]: o += ['1 MARR Y', '2 NOTE Шлюб названо в документі.']
    out = x.out or os.path.splitext(x.json)[0] + '.ged'
    open(out, 'w', encoding='utf-8-sig').write('\n'.join(o + ['0 TRLR', ''])); print(f'Готово: {out}. Людей {len(L)}, родин {len(rodyny)}.')
