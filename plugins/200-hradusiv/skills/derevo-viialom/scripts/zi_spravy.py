#!/usr/bin/env python3
"""З реєстрів справи робить derevo.json для віяла. Що доведено документом, а що зі слів, береться з реєстрів, а не з пам'яті.

  python3 zi_spravy.py <тека справи> --korin P-0001 --nazva "Родовід Марка"
  python3 viialo.py <тека справи>/derevo.json --png
  python3 zi_spravy.py <тека справи> --bez-zhyvykh             для чужих очей: derevo-bez-zhyvykh.json, імен живих там немає

Гіпотези на дерево не потрапляють: скрипт перелічує їх окремо. Імена, які видно лише з по батькові, додає сам.
Живим лишає тільки рік народження. Наявний derevo.json перезаписує, тож правте реєстри, а не його."""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sprava_dani import Sprava

VYNIATKY = {'Миколай': 'Микола', 'Микол': 'Микола', 'Григор': 'Григорій', 'Васил': 'Василь', 'Василь': 'Василь', 'Гаврил': 'Гаврило', 'Данил': 'Данило', 'Кирил': 'Кирило', 'Самійл': 'Самійло', 'Михайл': 'Михайло', 'Дмитр': 'Дмитро', 'Петр': 'Петро',
            'Павл': 'Павло', 'Карп': 'Карпо', 'Прокоп': 'Прокіп', 'Сав': 'Сава', 'Іл': 'Ілля', 'Ілл': 'Ілля', 'Лук': 'Лука', 'Кузьм': 'Кузьма', 'Хом': 'Хома', 'Фом': 'Фома', 'Микит': 'Микита', 'Ярем': 'Ярема', 'Як': 'Яків', 'Яков': 'Яків', 'Олекс': 'Олекса', 'Марк': 'Марко', 'Левк': 'Левко', 'Ігор': 'Ігор', 'Лаврент': 'Лаврентій', 'Афанас': 'Афанасій', 'Ігнат': 'Гнат'}


def batko(po):
    """«Орестович» -> Орест, «Назарівна» -> Назар. Порожньо, якщо не впевнено."""
    if po in ('Ілліч', 'Лукінічна', 'Кузьмінічна', 'Хомінічна'): return {'І': 'Ілля', 'Л': 'Лука', 'К': 'Кузьма', 'Х': 'Хома'}[po[0]]
    m = re.fullmatch(r"([А-ЯІЇЄҐ][а-яіїєґ'’]+?)(ійович|ійівна|іївна|йович|ївна|ьович|ович|евич|івна|овна|евна|ич|ична|вна)", po)
    if not m: return ''
    o, k = m.groups()
    if k in ('ійович', 'ійівна', 'іївна'): return o + 'ій'
    if k in ('йович', 'ївна'): return VYNIATKY.get(o + 'й', o + 'й')
    if k == 'ьович': return o + 'ь'
    if o in VYNIATKY: return VYNIATKY[o]
    return '' if k in ('ич', 'ична', 'вна') else o


RANH = {'document': 0, 'oral': 1, 'patronymic': 2, '': 3}


def korotko(s, maks=26):
    """Для клітинки: лише суть до першої дужки чи коми, дата звичайним записом, без слів, обрізаних посередині."""
    s = re.sub(r'\b(\d{4})-(\d\d)-(\d\d)\b', r'\3.\2.\1', re.split(r'[;:,(]', s)[0].strip())
    return s if len(s) <= maks else s[:maks + 1].rsplit(' ', 1)[0].rstrip(' ,.') + '…'


def riznykh(N, L):
    """Скільки різних людей у клітинках: спільний предок двох гілок стоїть у віялі двічі, але він один."""
    return len({N.get(n) or ('з по батькові', N.get(n // 2, n)) for n in L})


def skhema(S, korin):
    """Реєстри -> ({номер у дереві: person_id}, клітинки, шлюби, застереження)."""
    N, L, uv = {1: korin}, {}, list(S.poza)
    for n in range(1, 128):
        if n not in N: continue
        p = N[n]; r = S.P[p]; g, s = S.imia(p); q = {'given': g.split(' / ')[0]}   # другий варіант імені видно в картці
        if s: q['surname'] = s
        rik = re.search(r'(1[5-9]|20)\d\d', r['birth_estimate']); d = korotko(r['death_estimate'])
        if S.zhyva(p): nt = [f'нар. {rik[0]}'] if rik and n > 1 else []
        else: nt = [v for v in (f"нар. {korotko(r['birth_estimate'])}" if korotko(r['birth_estimate']) else '', f'пом. {d}' if re.match(r'\d', d) else korotko(r['places'])) if v]
        if nt: q['notes'] = nt
        if n > 1: q['evidence'] = S.batky[N[n // 2]][p][2]
        L[n] = q
        for b, (rol, st, dok, why) in sorted(S.batky.get(p, {}).items(), key=lambda t: RANH[t[1][2]]):   # місце дістається тому, хто краще доведений
            z = {'F': 'M', 'M': 'F'}.get(rol) or S.stat(b); m = 2 * n if z == 'M' else 2 * n + 1
            if b in {N.get(n >> i) for i in range(n.bit_length())}: uv.append(f'{S.pidpys(b)} → {S.pidpys(p)}: коло, людина виходить предком самій собі. Далі цієї гілки не малюю, виправте реєстр')
            elif not dok: uv.append(f'{S.pidpys(b)} → {S.pidpys(p)}: гіпотеза ({st}), на дерево не потрапляє')
            elif z == 'U': uv.append(f'{S.pidpys(b)}: не видно, тато це чи мама. Запишіть зв\'язок як father-of або mother-of')
            elif m in N: uv.append(f'{S.pidpys(p)}: два кандидати на місце {"тата" if z == "M" else "мами"} ({S.pidpys(N[m])} і {S.pidpys(b)}). Показано краще підтвердженого, розберіться в реєстрі')
            elif m > 127: uv.append(f'{S.pidpys(b)}: далі шостого покоління, зробіть окреме дерево')
            else: N[m] = b
    for n in [n for n in sorted(L) if n > 1 and 2 * n not in L and 2 * n < 128]:
        t = L[n]['given'].split()
        b = batko(t[1]) if len(t) > 1 else ''
        if b: L[2 * n] = {'given': b, 'evidence': 'patronymic'}
    shl = [n for n in sorted(N) if n > 1 and n % 2 == 0 and n + 1 in N and S.shliub.get(N[n], {}).get(N[n + 1], ('', ''))[1] == 'document']
    return N, L, shl, uv


def skhovaty(S, N, L):
    """Прибирає з клітинок живих і тих, хто може бути живий, разом з іменами, видними з їхнього по батькові. Повертає сховані номери."""
    skh = {n for n, p in N.items() if S.khovaty(p)}; skh |= {n for n in L if n not in N and n // 2 in skh}
    for n, p in N.items():      # у вільному тексті поруч із роком бувають імена живих
        if n in L and n not in skh:
            r = S.P[p]; a, b = (re.search(r'\b(?:1[5-9]|20)\d\d\b', r[k]) for k in ('birth_estimate', 'death_estimate')); L[n].pop('notes', None)
            nt = [t for t in (f'нар. {a[0]}' if a else '', f'пом. {b[0]}' if b else '') if t]
            if nt: L[n]['notes'] = nt
    for n in skh: L[n] = {'given': 'Я' if n == 1 else 'приховано', **({'evidence': L[n]['evidence']} if n > 1 else {})}
    return skh


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('teka'); a.add_argument('--korin', default='P-0001'); a.add_argument('--nazva'); a.add_argument('--pidpys', default=''); a.add_argument('--out'); a.add_argument('--bez-zhyvykh', action='store_true', help='сховати живих і тих, про кого це невідомо')
    x = a.parse_args(); S = Sprava(x.teka)
    if x.korin not in S.P: sys.exit(f'Людини {x.korin} немає в person-register.csv')
    N, L, shl, uv = skhema(S, x.korin)
    skh = skhovaty(S, N, L) if x.bez_zhyvykh else set()
    if x.bez_zhyvykh: uv = [f'Приховано людей: {riznykh(N, skh)}. Перш ніж показувати чужим, подивіться на дерево самі'] if skh else []
    D = {'title': x.nazva if x.nazva and 1 not in skh else 'Родинне дерево', 'subtitle': x.pidpys, 'people': {str(n): L[n] for n in sorted(L)}, 'marriages': shl}
    out = x.out or os.path.join(x.teka, 'derevo-bez-zhyvykh.json' if x.bez_zhyvykh else 'derevo.json')
    json.dump(D, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'Готово: {out}. Людей {riznykh(N, L)}, доведено документом {len({(N.get(n // 2), N.get(n)) for n, v in L.items() if v.get("evidence") == "document"})}.')
    for u in uv: print('Увага:', u)
