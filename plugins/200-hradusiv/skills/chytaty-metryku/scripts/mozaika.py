#!/usr/bin/env python3
"""Мозаїка: з багатьох сторінок книги вирізає одне й те саме поле (наприклад, рядок із прізвищем) і складає на один аркуш.
Замість 12 сторінок досить подивитися одну картинку.

  python3 mozaika.py skany/*.jpg --pole 5-60,18-26 --out arkush.jpg
  python3 mozaika.py skany/ --pole 0-100,0-100 --kolonok 4 --mashtab 0.25     цілі сторінки, щоб знайти розділ

--pole це частка сторінки у відсотках: зліва-справа,згори-донизу. Спершу відкрийте одну сторінку повністю й підберіть поле,
зробіть пробний аркуш і переконайтеся, що прізвище не зрізане. Коли бланк у книзі змінюється, поле треба підібрати наново.
Кожен можливий збіг відкривайте в повному розмірі. Потрібен Pillow: pip install pillow"""
import argparse, glob, os, re, sys


def nomer(f):
    m = re.findall(r'\d+', os.path.basename(f)); return int(m[-1]) if m else 0


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('fajly', nargs='+'); a.add_argument('--pole', required=True); a.add_argument('--kolonok', type=int, default=2)
    a.add_argument('--mashtab', type=float, default=.6); a.add_argument('--na-arkush', type=int, default=12); a.add_argument('--out', default='mozaika.jpg')
    x = a.parse_args()
    try: from PIL import Image, ImageDraw, ImageOps
    except ImportError: sys.exit('Потрібен Pillow: pip install pillow')
    m = re.fullmatch(r'([\d.]+)-([\d.]+),([\d.]+)-([\d.]+)', x.pole)
    if not m: sys.exit('--pole у вигляді 5-60,18-26')
    x0, x1, y0, y1 = (float(v) / 100 for v in m.groups())
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1): sys.exit('--pole: числа від 0 до 100, перше менше за друге')
    F = []
    for f in x.fajly:
        F += [os.path.join(f, g) for g in os.listdir(f)] if os.path.isdir(f) else [f] if os.path.exists(f) else glob.glob(f)      # на Windows зірочку розкриває сам скрипт
    F = sorted((f for f in F if re.search(r'(?i)\.(jpe?g|jfif|png|webp|tiff?|bmp)$', f) and not os.path.basename(f).startswith('.')), key=lambda f: (nomer(f), f))
    if not F: sys.exit('Немає картинок')
    base, ext = os.path.splitext(x.out)
    for k in range(0, len(F), x.na_arkush):
        T = []
        for f in F[k:k + x.na_arkush]:
            im = ImageOps.exif_transpose(Image.open(f)).convert('RGB'); w, h = im.size
            c = im.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1))); c = c.resize((max(1, int(c.width * x.mashtab)), max(1, int(c.height * x.mashtab))), Image.LANCZOS)
            t = Image.new('RGB', (c.width + 4, c.height + 22), '#ffe14d'); t.paste(c, (2, 20)); ImageDraw.Draw(t).text((4, 4), os.path.basename(f)[-60:], fill='black'); T.append(t)
        kol = min(x.kolonok, len(T)); W = max(t.width for t in T); H = max(t.height for t in T)
        o = Image.new('RGB', (W * kol, H * -(-len(T) // kol)), 'white')
        for i, t in enumerate(T): o.paste(t, (i % kol * W, i // kol * H))
        out = x.out if len(F) <= x.na_arkush else f'{base}-{k // x.na_arkush + 1}{ext}'
        o.save(out, quality=85); print(out, o.size, f'сторінок {len(T)}')
