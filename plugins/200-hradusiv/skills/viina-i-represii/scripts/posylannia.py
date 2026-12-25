#!/usr/bin/env python3
"""Посилання для ручного пошуку людини, яка вже померла.

  python3 posylannia.py Вигаданський Яким Орестович
  python3 posylannia.py Вигаданський Яким --rosiiskoiu "Выгаданский Аким"

Скрипт нічого не відкриває й не надсилає: запит піде на сайт, лише коли людина сама натисне посилання.
Не використовуйте для живих."""
import argparse
from urllib.parse import quote, urlencode

IMENA = {'іван': 'Иван', 'петро': 'Петр', 'павло': 'Павел', 'микола': 'Николай', 'михайло': 'Михаил', 'олексій': 'Алексей', 'олександр': 'Александр', 'григорій': 'Григорий', 'степан': 'Степан', 'семен': 'Семен', 'яків': 'Яков', 'яким': 'Аким', 'йосип': 'Иосиф', 'осип': 'Осип', 'федір': 'Федор', 'андрій': 'Андрей', 'василь': 'Василий', 'володимир': 'Владимир', 'дмитро': 'Дмитрий', 'данило': 'Данил', 'кирило': 'Кирилл', 'гаврило': 'Гавриил', 'прокіп': 'Прокофий', 'пилип': 'Филипп', 'хома': 'Фома', 'панас': 'Афанасий', 'опанас': 'Афанасий', 'остап': 'Остап', 'омелян': 'Емельян', 'олена': 'Елена', 'ганна': 'Анна', 'анна': 'Анна', 'марія': 'Мария', 'катерина': 'Екатерина', 'єлизавета': 'Елизавета', 'євдокія': 'Евдокия', 'оксана': 'Ксения', 'надія': 'Надежда', 'сергій': 'Сергей', 'юрій': 'Юрий', 'георгій': 'Георгий', 'євген': 'Евгений', 'антін': 'Антон', 'антон': 'Антон', 'лука': 'Лука', 'матвій': 'Матвей', 'тимофій': 'Тимофей', 'гнат': 'Игнат', 'сава': 'Савва'}
RU = str.maketrans({'і': 'и', 'ї': 'и', 'и': 'ы', 'є': 'е', 'ґ': 'г', "'": 'ъ', '’': 'ъ'})
LAT = {'а': 'a', 'б': 'b', 'в': 'w', 'г': 'h', 'ґ': 'g', 'д': 'd', 'е': 'e', 'є': 'je', 'ж': 'sch', 'з': 's', 'и': 'y', 'і': 'i', 'ї': 'ji', 'й': 'j', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'ch', 'ц': 'z', 'ч': 'tsch', 'ш': 'sch', 'щ': 'schtsch', 'ю': 'ju', 'я': 'ja', 'ь': '', "'": '', '’': ''}


def rus(s):
    s = s.lower()
    for a, b in (('ський', 'ский'), ('цький', 'цкий'), ('зький', 'зкий'), ('ська', 'ская'), ('цька', 'цкая'), ('зька', 'зкая')):
        if s.endswith(a): return (s[:-len(a)].translate(RU) + b).capitalize()
    return s.translate(RU).replace('гы', 'ги').replace('кы', 'ки').replace('хы', 'хи').replace('жы', 'жи').replace('шы', 'ши').replace('чы', 'чи').capitalize()


def nim(s): return ''.join(LAT.get(c, c) for c in s.lower().replace('ський', 'ski').replace('цький', 'zki')).capitalize()


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('prizvyshche'); a.add_argument('imia', nargs='?', default=''); a.add_argument('po_batkovi', nargs='?', default='')
    a.add_argument('--rosiiskoiu', help='готове російське написання «Прізвище Ім\'я По-батькові», якщо підказка скрипта хибна')
    x = a.parse_args()
    if x.rosiiskoiu:
        c = (x.rosiiskoiu.split() + ['', ''])[:3]
    else:
        c = [rus(x.prizvyshche), IMENA.get(x.imia.lower(), rus(x.imia)), '']
    pn = lambda f, i, o='': 'https://pamyat-naroda.ru/heroes/?' + urlencode({'adv_search': 'y', 'last_name': f, 'first_name': i, 'middle_name': o, 'group': 'all'}, quote_via=quote)
    print('Російське написання:', ' '.join(v for v in c if v), '(перевірте; уточнити можна через --rosiiskoiu)')
    print("«Пам'ять народу», загиблі й нагороджені:", pn(*c))
    if x.imia: print("  те саме, лише прізвище:", pn(c[0], ''))
    print('FamilySearch, зображення за словами:', 'https://www.familysearch.org/records/images/beta/search-results?' + urlencode({'keyword': f'{x.prizvyshche} {x.imia}'.strip()}, quote_via=quote))
    print('Арользен, німецьким написанням:', 'https://collections.arolsen-archives.org/en/search?' + urlencode({'s': nim(x.prizvyshche)}, quote_via=quote), '| пробуйте й польською латинкою')
    print('Банк репресованих, пошук у формі на сторінці: https://www.reabit.org.ua/nbr/')
    if x.po_batkovi: print(f'По батькові «{x.po_batkovi}» шукайте очима у видачі: російською його писали по-різному.')
