#!/usr/bin/env python3
"""Порівнює виписані програмою прізвища з контрольним списком. Нічого не надсилає.

kontrol.csv — сторінки, прочитані людиною, з колонками:
сторінка, половина, прізвище, ім'я та вік, впевнено (так/ні)

  python3 porivniaty.py kontrol.csv <папка>/usi-prizvyshcha.csv
"""
import csv, sys
from collections import Counter, defaultdict
from chytach import fold, similar
import sys as _s  # Windows: інакше українські літери ламають вивід
for _p in (_s.stdin, _s.stdout, _s.stderr):
    if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')

def load(p):
    d = defaultdict(list)
    for r in csv.DictReader(open(p, encoding="utf-8-sig", newline="")): d[int(r["сторінка"])].append(r)
    return d

if len(sys.argv) != 3 or sys.argv[1].startswith("-"): sys.exit(__doc__)
control, read = load(sys.argv[1]), load(sys.argv[2])
total, lines = {"так": Counter(), "ні": Counter()}, []
for page in sorted(control):
    left = [r["прізвище"] for r in read.get(page, [])]          # кожне прочитання рахуємо один раз
    for want in ("точно", "близько"):
        for r in control[page]:
            if "k" in r or not left: continue
            s, got = max((similar(r["прізвище"], x), x) for x in left)
            if (want == "точно" and fold(got) == fold(r["прізвище"])) or (want == "близько" and s >= .65):
                r["k"] = want; r["got"] = got; left.remove(got)
    for r in control[page]:
        k = r.get("k", "пропущено"); total[r["впевнено"]][k] += 1
        if k != "точно": lines.append(f'  стор. {page}: {r["прізвище"]} → {r.get("got", "—")} ({k})')
for sure, name in (("так", "Певні прізвища контролю"), ("ні", "Сумнівні в самому контролі (?)")):
    c = total[sure]; n = sum(c.values())
    print(f"{name}: {n}. Точно {c['точно']}, близько {c['близько']}, пропущено або неправильно {c['пропущено']}")
print("Не збіглися точно:", *lines, sep="\n")
