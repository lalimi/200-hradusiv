#!/usr/bin/env python3
"""Перевірка теки перед тим, як показати її комусь: чи не лишилося там зайвого про живих людей.

  python3 perevirka.py ТЕКА
  python3 perevirka.py ТЕКА --slova slova.txt                  слова, яких не має бути (по одному в рядку)
  python3 perevirka.py ТЕКА --reiestr person-register.csv      прізвища й імена взяти зі стовпця preferred_label
  python3 perevirka.py ТЕКА --slova slova.txt --istoriia       ще й в історії git: старі версії та описи комітів

Шукає: слова зі списку в будь-якому відмінку, телефони, пошту, номери паспортів і свідоцтв, РНОКПП, ключі доступу,
координати у фото; окремо перелічує фото, PDF та аудіо, бо їх треба переглянути очима.
Код виходу 1, якщо щось знайдено. Чистий результат не гарантує безпеки: скрипт не читає, що написано на фото."""
import argparse, csv, os, re, struct, subprocess, sys

ZRAZKY = {
    'пошта': r'(?<![\w.])[\w.+-]+@(?!example\.)[\w-]+\.[a-z]{2,}',
    'телефон': r'(?<![\d.])(?:\+?38[\s(-]*)?0\d{2}[\s)-]*\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)',
    'номер паспорта чи свідоцтва': r'(?<!\w)(?:[А-ЯІЇЄҐ]{2}|[IVXІХ]+-[А-ЯІЇЄҐ]{2})\s*№?\s*\d{6}(?!\d)',
    'РНОКПП (10 цифр)': r'(?i)(?:рнокпп|іпн|инн)\D{0,12}\d{10}(?!\d)',
    'ключ доступу': r'(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',
}
MEDIA = ('.jpg', '.jpeg', '.png', '.heic', '.webp', '.tif', '.tiff', '.pdf', '.ogg', '.mp3', '.m4a', '.wav', '.mp4', '.mov')
PROPUSK = {'.git', 'node_modules', '__pycache__'}
ZAGALNI = {'невідомо', 'невідома', 'невідомий', 'батько', 'мати', 'дід', 'баба', 'лише', 'по', 'батькові', 'імовірно', 'особа', 'основна', 'жива'}


def osnova(w):
    """Початок слова, спільний для відмінків."""
    w = w.lower().replace('’', "'")
    for k in ('ський', 'цький', 'зький', 'ська', 'цька', 'зька'):
        if w.endswith(k): return w[:-2 if k.endswith('ий') else -1]
    return w[:-1] if len(w) > 4 and w[-1] in 'аеиіїйоуюяь' else w


def gps(f):
    """Чи є у JPEG координати зйомки (розділ GPS в EXIF)."""
    d = open(f, 'rb').read(262144); i = d.find(b'Exif\0\0')
    if i < 0: return False
    t = d[i + 6:]
    try:
        e = '<' if t[:2] == b'II' else '>'; o = struct.unpack(e + 'I', t[4:8])[0]; n = struct.unpack(e + 'H', t[o:o + 2])[0]
        return any(struct.unpack(e + 'H', t[o + 2 + 12 * k:o + 4 + 12 * k])[0] == 0x8825 for k in range(n))
    except struct.error:
        return False


def shukaty(tekst, slova):
    for i, l in enumerate(tekst.split('\n'), 1):
        n = l.lower().replace('’', "'")
        for w, r in slova:
            if r.search(n): yield i, f'слово «{w}»'
        for k, r in ZRAZKY.items():
            if re.search(r, l): yield i, k


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('teka'); a.add_argument('--slova'); a.add_argument('--reiestr'); a.add_argument('--istoriia', action='store_true'); a.add_argument('--bez', action='append', default=[], help='слово зі списку, яке дозволене')
    x = a.parse_args(); W = set()
    if x.slova: W |= {l.strip() for l in open(x.slova, encoding='utf-8') if l.strip() and not l.startswith('#')}
    if x.reiestr:
        for r in csv.DictReader(open(x.reiestr, encoding='utf-8-sig')):
            W |= {w for w in re.findall(r"[^\W\d_][\w'’-]{3,}", r.get('preferred_label', '')) if w.lower() not in ZAGALNI and w[0].isupper()}
    W -= set(x.bez)
    slova = [(w, re.compile(r"(?<![\w'])" + re.escape(osnova(w)) + r"[\w'’]{0,4}(?![\w'])")) for w in sorted(W)]
    zn = 0; media = []; tekstiv = 0
    for k, D, F in os.walk(x.teka):
        D[:] = sorted(d for d in D if d not in PROPUSK)
        for f in sorted(F):
            p = os.path.join(k, f); rel = os.path.relpath(p, x.teka)
            for _, w in shukaty(rel, slova): print(f'{rel}: у назві файла {w}'); zn += 1
            if f.lower().endswith(MEDIA):
                media.append(rel)
                if f.lower().endswith(('.jpg', '.jpeg')) and gps(p): print(f'{rel}: у фото записано координати зйомки'); zn += 1
                continue
            d = open(p, 'rb').read()
            if b'\0' in d[:4096]: continue
            tekstiv += 1
            for i, w in shukaty(re.sub(r'base64,[A-Za-z0-9+/=]+', 'base64,…', d.decode('utf-8', 'replace')), slova): print(f'{rel}:{i}: {w}'); zn += 1
    if x.istoriia:
        g = subprocess.run(['git', '-C', x.teka, 'log', '-p', '--all', '--format=коміт %h%n%an <%ae>%n%B'], capture_output=True).stdout.decode('utf-8', 'replace')
        kom = '?'; bachyly = set()
        for l in g.split('\n'):
            m = re.match(r'коміт (\w+)$', l); kom = m[1] if m else kom
            for _, w in shukaty(re.sub(r'base64,[A-Za-z0-9+/=]+', '', l), slova):
                if 'noreply' in l or (kom, w) in bachyly: continue
                bachyly.add((kom, w)); print(f'історія, коміт {kom}: {w}'); zn += 1
    print(f'\nПеревірено текстових файлів: {tekstiv}, слів у списку: {len(slova)}, знахідок: {zn}.')
    if media: print(f'Переглянути очима ({len(media)}):', *media[:60], sep='\n  ')
    if not slova: print('Список слів порожній: імена й прізвища не перевірялися. Додайте --slova або --reiestr.')
    sys.exit(1 if zn else 0)
