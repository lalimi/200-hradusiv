#!/usr/bin/env python3
"""Порівнює виписані програмою прізвища з контрольним списком. Нічого не надсилає.

kontrol.csv — сторінки, прочитані людиною, з колонками:
сторінка, половина, прізвище, ім'я та вік, впевнено (так/ні)
Сторінка: номер у PDF або назва файла скана.

  python3 porivniaty.py kontrol.csv <папка>/usi-prizvyshcha.csv
"""
import csv, re, sys
from collections import Counter, defaultdict
from chytach import fold, similar
import sys as _s  # Windows: інакше українські літери ламають вивід
for _p in (_s.stdin, _s.stdout, _s.stderr):
    if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')

def kliuch(s):
    """«стор. 5, ліва половина, смуга 2 згори» і «5» це та сама сторінка; скан звемо за назвою файла без розширення."""
    s = re.sub(r"(, (ліва|права) половина)?(, смуга \d+ згори)?$", "", s.strip())
    s = re.sub(r"\.(jpe?g|jfif|png|webp|tiff?|bmp)$", "", s, flags=re.I); m = re.fullmatch(r"(?:стор\. ?)?0*(\d+)", s)
    return m[1] if m else s

def load(p):
    d = defaultdict(list)
    with open(p, encoding="utf-8-sig", newline="") as f:
        rozdil = "," if "," in f.readline() else ";"; f.seek(0)      # Excel з українськими налаштуваннями зберігає через «;»
        for r in csv.DictReader(f, delimiter=rozdil): d[kliuch(r["сторінка"])].append(r)
    return d

if len(sys.argv) != 3 or sys.argv[1].startswith("-"): sys.exit(__doc__)
control, read = load(sys.argv[1]), load(sys.argv[2])
total, lines = {"так": Counter(), "ні": Counter()}, []
if not set(control) & set(read): sys.exit(f"Жодна сторінка контролю не збіглася зі звітом. У контролі: {', '.join(list(control)[:5])}; у звіті: {', '.join(list(read)[:5])}")
for page in sorted(control, key=lambda s: (len(s), s)):
    left = [r["прізвище"] for r in read.get(page, [])]          # кожне прочитання рахуємо один раз
    for want in ("точно", "близько"):
        for r in control[page]:
            if "k" in r or not left: continue
            s, got = max((similar(r["прізвище"], x), x) for x in left)
            if (want == "точно" and fold(got) == fold(r["прізвище"])) or (want == "близько" and s >= .65):
                r["k"] = want; r["got"] = got; left.remove(got)
    for r in control[page]:
        k = r.get("k", "пропущено"); total["ні" if r["впевнено"].strip().lower() == "ні" else "так"][k] += 1
        if k != "точно": lines.append(f'  стор. {page}: {r["прізвище"]} → {r.get("got", "—")} ({k})')
for sure, name in (("так", "Певні прізвища контролю"), ("ні", "Сумнівні в самому контролі (?)")):
    c = total[sure]; n = sum(c.values())
    print(f"{name}: {n}. Точно {c['точно']}, близько {c['близько']}, пропущено або неправильно {c['пропущено']}")
print("Не збіглися точно:", *lines, sep="\n")
