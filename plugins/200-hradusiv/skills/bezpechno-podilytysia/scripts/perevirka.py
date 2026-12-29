#!/usr/bin/env python3
"""Перевірка теки перед тим, як показати її комусь: чи не лишилося там зайвого про живих людей.

  python3 perevirka.py ТЕКА                                    або один файл, наприклад derevo.html
  python3 perevirka.py ТЕКА --slova slova.txt                  слова, яких не має бути (по одному в рядку)
  python3 perevirka.py ТЕКА --reiestr person-register.csv      прізвища й імена взяти зі стовпця preferred_label
  python3 perevirka.py ТЕКА --slova slova.txt --istoriia       ще й в історії git: старі версії та описи комітів

Шукає: слова зі списку в будь-якому відмінку, телефони, пошту, номери паспортів і свідоцтв, РНОКПП, ключі доступу,
координати у фото; окремо перелічує фото, PDF та аудіо, бо їх треба переглянути очима.
Читає й тексти всередині docx, xlsx, odt та архівів zip. Код виходу 1, якщо щось знайдено. Чистий результат не гарантує безпеки: скрипт не читає, що написано на фото."""
import argparse, csv, html, io, os, re, struct, subprocess, sys, unicodedata, zipfile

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


PRYH = 'бвгґджзйклмнпрстфхцчшщ'
def rivno(s): return re.sub("[’ʼ`‘´]", "'", unicodedata.normalize('NFC', s))      # різні апострофи й «й» із двох знаків


def vzirets(w):
    """Регулярний вираз, що ловить слово в інших відмінках: Анни, Прокопа, Якова, Шевця, Ользі."""
    w = rivno(w).lower()
    for k in ('ський', 'цький', 'зький', 'ська', 'цька', 'зька'):
        if w.endswith(k): return re.escape(w[:-2 if k.endswith('ий') else -1])
    m = re.fullmatch(r'(.{2,})([гкх])а', w)
    if m: return re.escape(m[1]) + {'г': '[гз]', 'к': '[кц]', 'х': '[хс]'}[m[2]]      # Ольга, Ользі
    osoblyvi = {'лев': 'л[еь]в', 'швець': 'ш(?:вец|евц)', 'жнець': 'ж(?:нец|енц)'}
    for k, v in osoblyvi.items():
        if w.endswith(k) and (k != 'лев' or w == k): return re.escape(w[:-len(k)]) + v
    if w.endswith('єць'): return re.escape(w[:-3]) + '[єй]ц'      # Заєць, Зайця
    if len(w) > 4 and w.endswith(('ий', 'ій', 'ей')): return re.escape(w[:-2])      # Чорний, Чорного; Соловей, Солов'я
    if len(w) > 2 and w[-1] in 'аеиіїйоуюяь': w = w[:-1]
    m = re.fullmatch('(.+)ець?', w)
    if m: return re.escape(m[1]) + '(?:ец|ц)'      # Кравець, Кравця
    m = re.fullmatch(rf'(.*[{PRYH}])([оеє])([кнл])', w)
    if m and len(w) > 3: return re.escape(m[1]) + f'{m[2]}?' + m[3]      # Горобок, Горобка
    m = re.fullmatch(rf"(.+)([ії])([{PRYH}]{{1,2}})", w)
    if m and len(w) > 3: return re.escape(m[1]) + ('[іоеє]' if m[2] == 'і' else '[їоеє]') + re.escape(m[3])      # Прокіп, Прокопа; Яків, Якова
    return re.escape(w)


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
        l = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m[1], 16)), html.unescape(l))      # &#x27; у сторінках, \\u0456 у JSON
        n = rivno(l).lower()
        for w, r in slova:
            if r.search(n): yield i, f'слово «{w}»'
        for k, r in ZRAZKY.items():
            if re.search(r, l): yield i, k


def rozkoduvaty(d):
    """Текст файла або None, якщо це не текст. Блокнот і Excel на Windows пишуть ще в UTF-16 і cp1251."""
    if d[:2] in (b'\xff\xfe', b'\xfe\xff'): return d.decode('utf-16', 'replace')
    if b'\0' in d[:4096]: return None
    if d[:5] == b'{\\rtf':
        t = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]).decode('cp1251', 'replace'), d.decode('cp1251', 'replace'))
        t = re.sub(r"\\u(-?\d+) ?\??", lambda m: chr(int(m[1]) % 65536), t)
        return re.sub(r'\\[a-z]+-?\d* ?|[{}]', '', re.sub(r'\\(?:par|line|tab|cell)\b ?', '\n', t))
    try: return d.decode('utf-8-sig')
    except UnicodeDecodeError: return d.decode('cp1251', 'replace')


def teksty(nazva, d, hlyb=0):
    """[(назва, текст)] файла, а для docx, xlsx, odt чи zip ще й того, що всередині. Текст None: прочитати не вдалося."""
    if d[:4] != b'PK\3\4': return [(nazva, rozkoduvaty(d))]
    ofis = nazva.lower().endswith(('.docx', '.xlsx', '.pptx', '.odt', '.ods')); out = []
    try:
        with zipfile.ZipFile(io.BytesIO(d)) as z:
            for i in z.infolist():
                if ofis and i.filename.lower().endswith(MEDIA + ('.emf', '.wmf', '.gif', '.bin')): out.append((f'{nazva} → {i.filename}', None)); continue
                if i.is_dir() or (ofis and not i.filename.endswith('.xml')): continue
                if i.file_size > 50_000_000 or hlyb > 1: out.append((f'{nazva} → {i.filename}', None)); continue
                v = z.read(i)
                if ofis: out.append((nazva, html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'</(?:w:p|a:p|text:p|text:h|si|row|c)>|<(?:w:tab|w:br|w:cr|a:br|text:tab|text:line-break|text:s)\b[^>]*>', '\n', v.decode('utf-8', 'replace'))))))
                elif i.filename.lower().endswith(MEDIA): out.append((f'{nazva} → {i.filename}', None))
                else: out += teksty(f'{nazva} → {i.filename}', v, hlyb + 1)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError): return [(nazva, None)]      # пошкоджений або з паролем
    return out


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('teka', help='тека або один файл'); a.add_argument('--slova'); a.add_argument('--reiestr'); a.add_argument('--istoriia', action='store_true'); a.add_argument('--bez', action='append', default=[], help='слово зі списку, яке дозволене')
    x = a.parse_args(); W = set()
    for v in (x.teka, x.slova, x.reiestr):
        if v and not os.path.exists(v): sys.exit(f'Немає {v}. Нічого не перевірено.')
    if x.slova: W |= {l.strip() for l in (rozkoduvaty(open(x.slova, 'rb').read()) or '').splitlines() if l.strip() and not l.startswith('#')}
    if x.reiestr:
        for r in csv.DictReader(open(x.reiestr, encoding='utf-8-sig', newline='')):
            W |= {w for w in re.findall(r"[^\W\d_][\w'’ʼ-]{2,}", r.get('preferred_label') or '') if w.lower() not in ZAGALNI and w[0].isupper()}
    W -= set(x.bez)
    slova = [(w, re.compile(r"(?<![\w'])" + vzirets(w) + r"[\w']{0,4}(?![\w'])")) for w in sorted(W)]
    zn = 0; media = []; ne_tekst = []; tekstiv = 0
    for k, D, F in os.walk(x.teka) if os.path.isdir(x.teka) else [(os.path.dirname(x.teka) or '.', [], [os.path.basename(x.teka)])]:
        D[:] = sorted(d for d in D if d not in PROPUSK)
        for f in sorted(F):
            p = os.path.join(k, f); rel = os.path.relpath(p, x.teka if os.path.isdir(x.teka) else k)
            for _, w in shukaty(rel, slova): print(f'{rel}: у назві файла {w}'); zn += 1
            if f.lower().endswith(MEDIA):
                media.append(rel)
                if f.lower().endswith(('.jpg', '.jpeg')) and gps(p): print(f'{rel}: у фото записано координати зйомки'); zn += 1
                continue
            try:
                with open(p, 'rb') as v: d = v.read()
            except OSError: ne_tekst.append(rel); continue
            bachyly = set()
            for nz, t in teksty(rel, d):
                if t is None: ne_tekst.append(nz); continue
                tekstiv += nz not in bachyly; bachyly.add(nz)
                for i, w in shukaty(re.sub(r'base64,[A-Za-z0-9+/=]+', 'base64,…', t), slova): print(f'{nz}:{i}: {w}'); zn += 1
    if x.istoriia:
        try: g = subprocess.run(['git', '-C', x.teka, 'log', '-p', '--all', '--format=коміт %h%n%an <%ae>%n%B'], capture_output=True); pom = g.returncode and g.stderr.decode('utf-8', 'replace').strip()
        except OSError as e: pom = str(e)
        if pom: sys.exit(f'Історію git не перевірено: {pom}')
        g = g.stdout.decode('utf-8', 'replace')
        kom = '?'; bachyly = set()
        for l in g.split('\n'):
            m = re.match(r'коміт (\w+)$', l); kom = m[1] if m else kom
            for _, w in shukaty(re.sub(r'base64,[A-Za-z0-9+/=]+', '', l), slova):
                if 'noreply' in l or (kom, w) in bachyly: continue
                bachyly.add((kom, w)); print(f'історія, коміт {kom}: {w}'); zn += 1
    print(f'\nПеревірено текстових файлів: {tekstiv}, слів у списку: {len(slova)}, знахідок: {zn}.')
    if media: print(f'Переглянути очима ({len(media)}):', *media[:60], *([f'… ще {len(media) - 60}'] if len(media) > 60 else []), sep='\n  ')
    if ne_tekst: print(f'Не прочитано, перевірте самі ({len(ne_tekst)}):', *ne_tekst[:60], *([f'… ще {len(ne_tekst) - 60}'] if len(ne_tekst) > 60 else []), sep='\n  ')
    if not slova: print('Список слів порожній: імена й прізвища не перевірялися. Додайте --slova або --reiestr.')
    sys.exit(1 if zn else 0)
