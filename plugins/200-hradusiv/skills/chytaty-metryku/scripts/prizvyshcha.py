#!/usr/bin/env python3
"""Як ще могли записати прізвище: підказки для пошуку, а не доказ, що це та сама родина.

  python3 prizvyshcha.py Вигаданський
  python3 prizvyshcha.py Нікітчук --povno

Друкує форми українською, російською (радянською й дореформеною) та латинкою, а також типові заміни на слух."""
import argparse, re, sys, unicodedata

GOL = 'аеєиіїоуюяэыё'
RU = {'і': 'и', 'ї': 'и', 'и': 'ы', 'є': 'е', 'ґ': 'г', "'": 'ъ', '’': 'ъ'}
PL = {'а': 'a', 'б': 'b', 'в': 'w', 'г': 'h', 'ґ': 'g', 'д': 'd', 'е': 'e', 'є': 'je', 'ж': 'ż', 'з': 'z', 'и': 'y', 'і': 'i', 'ї': 'ji', 'й': 'j', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'ch', 'ц': 'c', 'ч': 'cz', 'ш': 'sz', 'щ': 'szcz', 'ю': 'ju', 'я': 'ja', 'ь': '', "'": '', '’': ''}


def velyka(s): return s[:1].upper() + s[1:]


def rosiiskoiu(s):
    """Кілька російських форм. Українське «и» частіше лишали «и», рідше писали «ы»; «Ви-» ставало «Вы-», «-ець» ставало «-ец»."""
    s = re.sub(r'ць$', 'ц', s)
    s = re.sub(r'(ськ|цьк|зьк)(ий|а)$', lambda m: {'ськ': 'ск', 'цьк': 'цк', 'зьк': 'зк'}[m[1]] + {'ий': 'ий', 'а': 'ая'}[m[2]], s)
    kin = ''
    m = re.search(r'(ский|цкий|зкий|ская|цкая|зкая)$', s)
    if m: kin, s = m[1], s[:m.start()]
    zvuk = ''.join(RU.get(c, c) for c in s)
    zvuk = re.sub(r'([жчшщгкх])ы', r'\1и', zvuk).replace('ьо', 'ё').replace('йо', 'ё')
    out = [zvuk.replace('ы', 'и') + kin, zvuk + kin]
    if not kin and re.search(r'[^гкхжчшщ]ый$', zvuk): out.insert(0, zvuk[:-2].replace('ы', 'и') + 'ый')
    if 'і' in s: out.append(''.join('е' if c == 'і' else RU.get(c, c) for c in s).replace('ы', 'и') + kin)
    if zvuk.startswith('вы'): out.insert(0, 'вы' + zvuk[2:].replace('ы', 'и') + kin)
    if 'ъ' in zvuk: out.append(zvuk.replace('ъ', 'ь') + kin)
    if s.endswith('ів'): out.insert(0, zvuk[:-2] + 'ов')
    return list(dict.fromkeys(out))


def doreform(s):
    s = re.sub(r'и(?=[аеиоуыэюяй])', 'і', s)
    return s + 'ъ' if s[-1] not in GOL + 'йьъ' else s


def latynkoiu(s):
    s = re.sub(r'(с|ц|з)ьк(ий|а)$', lambda m: {'с': 'с', 'ц': 'ц', 'з': 'з'}[m[1]] + 'к' + ('#' if m[2] == 'ий' else '$'), s)
    out = ''
    for i, c in enumerate(s):
        if c in 'єюя' and i and s[i - 1] not in GOL + "'’ь": out += {'є': 'ie', 'ю': 'iu', 'я': 'ia'}[c]
        elif c == '#': out += 'i'
        elif c == '$': out += 'a'
        else: out += PL.get(c, c)
    f = re.sub(r'l(?=[aouy]|[bcdfghkmnprstwz]|$)', 'ł', out).replace('łi', 'li')
    return list(dict.fromkeys([f, f.replace('h', 'g'), f.replace('ł', 'l')]))


ZAMINY = [('и', 'і'), ('і', 'и'), ('е', 'и'), ('и', 'е'), ('о', 'а'), ('а', 'о'), ('у', 'о'), ('г', 'х'), ('х', 'г'), ('ф', 'хв'), ('хв', 'ф'), ('щ', 'шч'), ('ч', 'щ'), ('в', 'у'), ('м', 'н'), ('н', 'м'), ('нь', 'н'), ('ль', 'л'), ('ськ', 'ск')]


def na_slukh(s, povno):
    out = []
    for a, b in ZAMINY:
        for m in re.finditer(re.escape(a), s):
            if a == 'в' and (m.start() == 0 or s[m.start() - 1] not in GOL): continue
            if a == 'ськ' or (povno or m.start() <= max(3, len(s) // 2)):
                out.append(s[:m.start()] + b + s[m.end():])
    for a, b in (('енко', 'ченко'), ('чук', 'юк'), ('юк', 'чук'), ('ук', 'ик'), ('ський', ''), ('ук', 'ук')):
        if s.endswith(a) and a != b: out.append(s[:-len(a)] + b)
    out = [x for x in dict.fromkeys(out) if x != s and len(x) > 2]
    return out if povno else out[:14]


def zhinoche(s):
    if s.endswith('ий'): return s[:-2] + 'а'
    if re.search(r'(ов|ев|єв|їв|ін|ин)$', s): return s + 'а'


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('prizvyshche'); a.add_argument('--povno', action='store_true', help='усі заміни на слух, не лише найчастіші')
    x = a.parse_args(); s = re.sub("[ʼ`‘´]", "’", unicodedata.normalize('NFC', x.prizvyshche.strip().lower()))
    if not s or re.search('[a-z]', s): sys.exit('Напишіть прізвище кирилицею, як по-українськи: не Kowalski, а Ковальський. Латинську форму скрипт покаже сам.')
    ru = rosiiskoiu(s); zh = zhinoche(s)
    P = lambda n, L: print(f'{n}:', ', '.join(velyka(v) for v in dict.fromkeys(L)))
    P('Українською', [s] + ([zh] if zh else []))
    P('Російською', ru)
    P('До 1918 року', [doreform(v) for v in ru])
    P('Латинкою', latynkoiu(s))
    P('На слух', na_slukh(s, x.povno))
    print('Збіг прізвища нічого не доводить: потрібні ще вік, село, дружина чи чоловік, діти.')
