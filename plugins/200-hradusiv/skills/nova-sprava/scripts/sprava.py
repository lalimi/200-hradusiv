#!/usr/bin/env python3
"""Уся справа однією командою: люди, документи, зв'язки, пошуки, перевірка й дерево.

  python3 sprava.py nova ~/rodovid/moia --khto "Вигаданський Марко Олегович"
  python3 sprava.py dokument ТЕКА "Свідоцтво про народження Марка" --vyd racs --fail photos/01.jpg --bachyly
  python3 sprava.py liudyna ТЕКА "Вигаданський Олег Матвійович" --rik 1970 --zhyva tak --dokaz A-0001
  python3 sprava.py zviazok ТЕКА P-0002 batko P-0001 --dokaz A-0001
  python3 sprava.py poshuk ТЕКА --de "ДАХмО 17/2/5" --shcho "народження Матвія, 1911" --storinky 1-40 --rezultat nema --pro P-0004
  python3 sprava.py vyprav ТЕКА P-0004 --rik 1911 --prymitka "у документі 1911, родина каже 1908"
  python3 sprava.py stan ТЕКА
  python3 sprava.py derevo ТЕКА --nazva "Родовід Марка"
  python3 sprava.py zhyve ТЕКА --nazva "Родовід Марка"          вікно, де дерево росте саме (запускати у фоні)

Під капотом реєстри доказів скіла hlybokyi-poshuk: з ними працюють усі його перевірки, а руками CSV правити не треба.
Документ, якого ви не бачили на власні очі, а лише чули про нього, це --vyd perekaz."""
import argparse, os, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

SKILY = Path(__file__).resolve().parents[2]
RUSHII, VIIALO = SKILY / 'hlybokyi-poshuk' / 'scripts', SKILY / 'derevo-viialom' / 'scripts'
if not RUSHII.is_dir(): sys.exit('Поруч немає скіла hlybokyi-poshuk. Встановіть плагін «200 градусів» повністю.')
os.environ.setdefault('KINSHIP_LANG', 'uk'); os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1'); sys.dont_write_bytecode = True
sys.path[:0] = [str(RUSHII), str(VIIALO)]
from research_common import next_id, outside_skill, read_register, register_lock, save_register, SourceError
from sprava_dani import DOVEDENO, NAZVANO, Sprava

R = {'liudy': ('person-register.csv', 'person_id', 'P-'), 'dokumenty': ('artifact-register.csv', 'artifact_id', 'A-'), 'zviazky': ('relationship-register.csv', 'relationship_id', 'R-'), 'poshuky': ('search-log.csv', 'search_id', 'S-')}
# вид: (source_type, directness, чи документ)
VYDY = {'metryka': ('parish-register-entry', 'direct', 1), 'racs': ('civil-registration-record', 'direct', 1), 'viiskovyi': ('military-record', 'direct', 1), 'represii': ('repression-case-record', 'direct', 1),
        'spovidka': ('confession-or-revision-list', 'direct', 1), 'dokument': ('document', 'direct', 1), 'rozmova': ('family-testimony', 'indirect', 0), 'skhema': ('family-testimony-chart', 'indirect', 0),
        'perekaz': ('family-testimony-about-document', 'indirect', 0), 'derevo': ('user-tree', 'lead-only', 0), 'pokazhchyk': ('index-entry', 'lead-only', 0)}
ZV = {'batko': 'father-of', 'maty': 'mother-of', 'podruzhzhia': 'spouse-of'}
ZVU = {'batko': 'тато', 'maty': 'мама', 'podruzhzhia': 'подружжя'}
POLIA = {'preferred_label': 'ім\'я', 'birth_estimate': 'народження', 'death_estimate': 'смерть', 'places': 'місця', 'confession_or_community_as_recorded': 'віра', 'occupation_or_status': 'заняття', 'names_as_written': 'як написано'}
NEPEVNI = ('contradicted', 'hypothesis', 'unresolved')      # на дерево не потрапляють, тож і виправленню не заважають
REZU = {'znaideno': 'знайдено', 'nema': 'не знайдено', 'chastkovo': 'частково', 'zablokovano': 'не пустило'}
ZHYVA = {'tak': 'living', 'ni': 'deceased', 'nevidomo': 'unknown'}
REZ = {'znaideno': 'found', 'nema': 'not-found', 'chastkovo': 'partial', 'zablokovano': 'blocked'}


def zaraz(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def stop(t): sys.exit('Не записано: ' + t)


class Reiestr:
    def __init__(self, teka, vyd):
        f, self.pole, self.pr = R[vyd]; self.p = Path(teka) / f
        if not self.p.is_file(): stop(f'у теці немає {f}. Спершу: sprava.py nova {teka} --khto "…"')
        self.f, self.r = read_register(self.p, self.pole)
    def znaity(self, i): return next((x for x in self.r if x[self.pole] == i), None)
    def dodaty(self, **k):
        i = next_id(self.r, self.pole, self.pr); self.r.append({**{f: '' for f in self.f}, self.pole: i, **k}); return i
    def zapys(self): save_register(self.p, self.f, self.r)


def nomer(v):      # «Р-0001» кирилицею чи «p-0001» теж номер
    v = (v or '').strip(); return v.upper().translate(str.maketrans('РА', 'PA')) if re.fullmatch(r'[PpAaРрАа]-\d+', v) else v
def spysok(v): return [nomer(x) for x in re.split(r'[;,\s]+', v or '') if x]
def ye(reg, nomery, shcho):
    for n in nomery:
        if not reg.znaity(n): stop(f'{shcho} {n} немає у справі')


def nova(x):
    t = Path(x.teka).expanduser()
    r = subprocess.run([sys.executable, str(RUSHII / 'init_case.py'), '--case-dir', str(t), '--subject-label', x.khto, '--research-question', x.pytannia or f'Хто предки: {x.khto}'], capture_output=True, encoding='utf-8', errors='replace')
    if r.returncode: stop('не вдалося створити справу. ' + ('У цій теці вже є справа, продовжуйте її.' if 'уже существуют' in r.stderr else r.stderr.strip()))
    with register_lock(t):
        P = Reiestr(t, 'liudy'); P.dodaty(preferred_label=x.khto, living_status=ZHYVA[x.zhyva], birth_estimate=x.rik or ''); P.zapys()
    print(f'Справу створено: {t}\nP-0001 {x.khto}: звідси росте дерево.\nТримайте теку приватною: у ній будуть живі люди.')


def dokument(x):
    if not (x.fail or x.url or x.shyfr) and VYDY[x.vyd][2]: stop('у документа має бути --fail, --url або --shyfr. Якщо про нього лише розповіли, поставте --vyd perekaz')
    if VYDY[x.vyd][2] and not x.bachyly: stop('додайте --bachyly, якщо ви самі прочитали цей документ (фото чи скан). Якщо ні, поставте --vyd perekaz або pokazhchyk')
    if x.fail and not (Path(x.teka) / x.fail).is_file() and not Path(x.fail).is_file(): stop(f'файла {x.fail} немає')
    if x.fail:      # у реєстрі шлях від теки справи: інакше дерево не покаже фото
        t = Path(x.teka).resolve(); p = (t / x.fail) if (t / x.fail).is_file() else Path(x.fail); p = p.resolve()
        x.fail = p.relative_to(t).as_posix() if t in p.parents else str(p)
        if t not in p.parents: print('Порада: покладіть копію фото в теку справи, інакше живе дерево його не покаже.')
    st, dr, dok = VYDY[x.vyd]
    with register_lock(Path(x.teka)):
        A, P = Reiestr(x.teka, 'dokumenty'), Reiestr(x.teka, 'liudy'); ye(P, spysok(x.pro), 'людини')
        i = next_id(A.r, 'artifact_id', 'A-')
        hrupa = 'G-' + (re.sub(r'[^\w]+', '-', x.vid.strip().lower()) if x.vid else i)
        A.dodaty(captured_at=zaraz(), source_title=x.nazva, source_url_or_path=x.fail or x.url or '', source_type=st, repository_or_archive=x.arkhiv or '', archival_reference=' '.join(v for v in (x.shyfr, f'арк. {x.arkush}' if x.arkush else '', f'стор. файла {x.storinka}' if x.storinka else '') if v),
                 record_date=x.data or '', place_as_written=x.mistse or '', person_ids=';'.join(spysok(x.pro)), names_as_written=x.napysano or '', summary=x.shcho or x.nazva, directness=dr, originality='image' if dok else 'unknown',
                 independence_group=hrupa, legibility=x.chytaietsia or '', provenance_level='archive' if x.shyfr else 'family', status='reviewed' if dok else 'lead-only')
        A.zapys()
    print(f'{i} {x.nazva} ({"документ" if dok else "не документ: зі слів чи підказка"})')


def liudyna(x):
    with register_lock(Path(x.teka)):
        P, A = Reiestr(x.teka, 'liudy'), Reiestr(x.teka, 'dokumenty'); ye(A, spysok(x.dokaz), 'документа')
        skh = [p for p in P.r if p['preferred_label'].strip().lower() == x.imia.strip().lower()]
        if skh and not x.insha: stop(f'така людина вже є: {skh[0]["person_id"]}. Якщо це тезка, додайте --insha')
        i = P.dodaty(preferred_label=x.imia, living_status='deceased' if x.pomer else ZHYVA[x.zhyva], birth_estimate=x.rik or '', death_estimate=x.pomer or '', places=x.mistse or '', confession_or_community_as_recorded=x.vira or '',
                     occupation_or_status=x.zaniattia or '', names_as_written=x.napysano or '', source_artifact_ids=';'.join(spysok(x.dokaz)), notes=x.prymitka or ''); P.zapys()
    print(f'{i} {x.imia}' + (' (тезка, не сплутайте)' if skh else ''))


def vyprav(x):
    m = {'imia': 'preferred_label', 'rik': 'birth_estimate', 'pomer': 'death_estimate', 'mistse': 'places', 'vira': 'confession_or_community_as_recorded', 'zaniattia': 'occupation_or_status', 'napysano': 'names_as_written'}
    x.id = nomer(x.id)
    with register_lock(Path(x.teka)):
        P, A = Reiestr(x.teka, 'liudy'), Reiestr(x.teka, 'dokumenty'); p = P.znaity(x.id)
        if not p: stop(f'людини {x.id} немає')
        z = []
        for k, f in m.items():
            v = getattr(x, k)
            if v is not None and v != p[f]: z.append(f'{POLIA[f]}: «{p[f]}» → «{v}»'); p[f] = v
        if x.zhyva and ZHYVA[x.zhyva] != p['living_status']: z.append('чи жива: ' + x.zhyva); p['living_status'] = ZHYVA[x.zhyva]
        if x.pomer: p['living_status'] = 'deceased'
        if x.dokaz: ye(A, spysok(x.dokaz), 'документа'); p['source_artifact_ids'] = ';'.join(dict.fromkeys(spysok(p['source_artifact_ids']) + spysok(x.dokaz))); z.append('додано доказ ' + x.dokaz)
        if x.prymitka: p['notes'] = (p['notes'] + ' · ' if p['notes'] else '') + x.prymitka; z.append('додано примітку')
        if not z: stop('нічого не змінилося')
        P.zapys()
    print(f'{x.id} {p["preferred_label"]}: ' + '; '.join(z))


def zviazok(x):
    t, dk = ZV[x.khto], spysok(x.dokaz)
    x.a, x.b = nomer(x.a), nomer(x.b)
    if x.a == x.b: stop('людина не може бути родичем самій собі')
    if x.zdohad and (x.dva_nezalezhni or x.po_batkovi): stop('--zdohad це припущення, тож разом із --dva-nezalezhni чи --po-batkovi не буває. Оберіть щось одне')
    if x.po_batkovi and x.dva_nezalezhni: stop('--po-batkovi і --dva-nezalezhni разом не бувають: по батькові не називає людину, а документи мають її назвати')
    if not dk and not x.zdohad and not x.po_batkovi: stop('потрібен --dokaz A-…, або --zdohad, або --po-batkovi')
    with register_lock(Path(x.teka)):
        P, A, Z = Reiestr(x.teka, 'liudy'), Reiestr(x.teka, 'dokumenty'), Reiestr(x.teka, 'zviazky'); ye(P, [x.a, x.b], 'людини'); ye(A, dk, 'документа')
        nyni = next((r for r in Z.r if r['relationship_type'] == t and ((r['person_a_id'], r['person_b_id']) == (x.a, x.b) or (t == 'spouse-of' and (r['person_b_id'], r['person_a_id']) == (x.a, x.b)))), None)
        if t != 'spouse-of' and not x.zdohad:
            in_ = [r for r in Z.r if r is not nyni and r['relationship_type'] == t and r['person_b_id'] == x.b and r['status'] not in NEPEVNI]
            if in_: stop(f'у {x.b} уже є {ZVU[x.khto]}: {in_[0]["person_a_id"]}. Спершу з\'ясуйте, хто з двох; нового можна додати як --zdohad. Якщо попередній був помилкою, повторіть його зв\'язок із --zdohad, він зникне з дерева')
        if t != 'spouse-of':
            D = {}      # чи не вийде, що людина доводиться предком самій собі
            for r in Z.r:
                if r['relationship_type'] in ('father-of', 'mother-of', 'parent-of') and r['status'] not in NEPEVNI: D.setdefault(r['person_a_id'], set()).add(r['person_b_id'])
            cherha, bulo = [x.b], set()
            while cherha:
                p = cherha.pop()
                if p in bulo: continue
                bulo.add(p); cherha += D.get(p, ())
            if x.a in bulo: stop(f'виходить коло: {x.a} уже записано серед нащадків {x.b}. Перевірте, хто кому тато чи мама, і чи не сплутано тезок')
            if any(r['person_a_id'] == x.a and r['person_b_id'] == x.b and r['relationship_type'] in ('father-of', 'mother-of') and r['relationship_type'] != t and r['status'] not in NEPEVNI for r in Z.r): stop(f'{x.a} уже записано другим із батьків для {x.b}')
        bulo_st = nyni['status'].strip() if nyni else ''
        if bulo_st == 'contradicted' and not x.chomu: stop('цей зв\'язок позначено спростованим. Поясніть у --chomu, що змінилося')
        us = list(dict.fromkeys((spysok(nyni['supporting_artifact_ids']) if nyni else []) + dk))
        hr = list(dict.fromkeys(A.znaity(a)['independence_group'] for a in us)); dok = {A.znaity(a)['independence_group'] for a in us if A.znaity(a)['directness'] == 'direct'}
        st = 'hypothesis' if x.zdohad else 'unresolved' if x.po_batkovi and not us else 'single-source'
        # новий доказ не знижує вже підтвердженого; знизити можна лише навмисно, через --zdohad
        if not x.zdohad and bulo_st in ('corroborated', 'strongly-corroborated'): st = bulo_st
        if x.dva_nezalezhni:
            if len(dok) < 2: stop('для --dva-nezalezhni потрібні два документи різного походження, а не копії одного')
            if not x.chomu: stop('поясніть у --chomu, чому документи незалежні і чому це та сама людина')
            if st != 'strongly-corroborated': st = 'corroborated'
        # старе пояснення лишається, доки новий документ сам не назве батьків: ще одна розповідь не робить зв'язок доведеним
        novi_dok = [a for a in dk if A.znaity(a)['directness'] == 'direct' and a not in spysok(nyni['supporting_artifact_ids'] if nyni else '')]
        stare = nyni['rationale'].strip() if nyni and bulo_st not in ('hypothesis', 'unresolved', 'contradicted') else ''
        poi = x.chomu or ('Збіг, ще не доведено' if x.zdohad else '') or (stare if stare and (not novi_dok or NAZVANO.search(stare) or bulo_st in ('corroborated', 'strongly-corroborated')) else '') or ('Видно з по батькові' if x.po_batkovi else 'Названо в документі' if any(A.znaity(a)['directness'] == 'direct' for a in dk) else 'Зі слів родини')
        d = dict(person_a_id=x.a, relationship_type=t, person_b_id=x.b, supporting_artifact_ids=';'.join(us), independence_groups=';'.join(hr), status=st, confidence='low' if st in ('hypothesis', 'unresolved') else 'high' if len(dok) > 1 else 'moderate', rationale=poi)
        if nyni: nyni.update({**d, 'person_a_id': nyni['person_a_id'], 'person_b_id': nyni['person_b_id']}); i = nyni['relationship_id']
        else: i = Z.dodaty(**d)
        Z.zapys()
    S = Sprava(x.teka); dz = {'document': 'доведено документом', 'oral': 'зі слів', 'patronymic': 'видно з по батькові', '': 'здогад, на дерево не потрапить'}[S.dokaz(Reiestr(x.teka, 'zviazky').znaity(i))]
    print(f'{i} {S.pidpys(x.a)} · {ZVU[x.khto]} для: {S.pidpys(x.b)}: {dz}')
    if x.zdohad and bulo_st in DOVEDENO: print('Увага: досі цей зв\'язок вважався підтвердженим, тепер це знову здогад.')


def poshuk(x):
    with register_lock(Path(x.teka)):
        J, P, A = Reiestr(x.teka, 'poshuky'), Reiestr(x.teka, 'liudy'), Reiestr(x.teka, 'dokumenty'); ye(P, spysok(x.pro), 'людини'); ye(A, spysok(x.dokaz), 'документа')
        if x.rezultat == 'znaideno' and not x.dokaz: stop('знайдене спершу додайте як документ, а сюди впишіть його номер у --dokaz')
        if x.rezultat == 'nema' and not x.storinky: print('Порада: допишіть --storinky, інакше потім не зрозуміти, що саме переглянуто.')
        i = J.dodaty(timestamp=zaraz(), target_person_ids=';'.join(spysok(x.pro)), research_goal=x.shcho, query=x.zapyt or x.shcho, source_or_domain=x.de, filters=f'сторінки {x.storinky}' if x.storinky else '', result_status=REZ[x.rezultat], artifact_ids=';'.join(spysok(x.dokaz)),
                     blocker=x.chomu or '', captcha_attempts='0', next_step=x.dali or ''); J.zapys()
    print(f'{i} записано: {x.de}, {REZU[x.rezultat]}')


def roky(s): return [int(v) for v in re.findall(r'\b(1[5-9]\d\d|20\d\d)\b', s or '')]


def stan(x):
    S = Sprava(x.teka); kor = x.korin
    if kor not in S.P: stop(f'людини {kor} немає')
    cher = [(kor, '')]; dov = sliv = 0; kinci, hip, bulo = [], [], set()
    while cher:
        p, sh = cher.pop(0); bat = {}
        if p in bulo: continue      # спільний предок двох гілок рахується раз, а коло в реєстрі не вішає скрипт
        bulo.add(p)
        for b, (rol, st, dok, why) in S.batky.get(p, {}).items():
            if not dok: hip.append(f'{S.pidpys(b)} → {S.pidpys(p)}'); continue
            z = {'F': 'тато', 'M': 'мама'}.get(rol) or {'M': 'тато', 'F': 'мама'}.get(S.stat(b), '?'); bat[z] = b
            dov += dok == 'document'; sliv += dok != 'document'; cher.append((b, (sh + ' → ' if sh else '') + z))
        for z in ('тато', 'мама'):
            if z not in bat: kinci.append((p, sh, z))
    print(f'Людей у справі {len(S.P)}, документів {sum(a["directness"] == "direct" for a in S.A.values())}. Зв\'язків із батьками на дереві: доведено {dov}, зі слів {sliv}.')
    print('\nДе обривається і чого бракує:'); bach = set()
    for p, sh, z in kinci:
        if p in bach: continue
        bach.add(p); r = S.P[p]; v = roky(r['birth_estimate']); oby = sum(k[0] == p for k in kinci) == 2
        br = S.brakuie(p)
        print(f'- {S.pidpys(p)} ({sh or "корінь дерева"}): немає {"обох батьків" if oby else "тата" if z == "тато" else "мами"}. ' + ('Можна шукати книгу: ' + r['places'].split(';')[0].strip() + f', {v[0]}.' if not br else 'Спершу з\'ясувати: ' + ', '.join(br) + '.'))
    uv = list(S.poza) + [f'Коло: {" → ".join(S.pidpys(p) for p in k)}. Людина не може бути предком самій собі, виправте один із цих зв\'язків' for k in S.kola()]
    for d, b in S.batky.items():
        yd = roky(S.P[d]['birth_estimate'])
        for q, (rol, st, dok, why) in b.items():
            yb, pb = roky(S.P[q]['birth_estimate']), roky(S.P[q]['death_estimate']); z = {'F': 'M', 'M': 'F'}.get(rol) or S.stat(q)
            if yd and yb:
                v = yd[0] - yb[0]
                if v < 15 or v > (50 if z == 'F' else 75): uv.append(f'{S.pidpys(q)} → {S.pidpys(d)}: між народженням {"тата" if z == "M" else "мами"} й дитини {v} р. Перевірте роки або чи не сплутано людей')
            if yd and pb and yd[0] > pb[0] + (1 if z == 'M' else 0): uv.append(f'{S.pidpys(d)}: рік народження {yd[0]}, а смерть {"тата" if z == "M" else "мами"} ({S.pidpys(q)}) {pb[0]}')
    for p, r in S.P.items():
        a, b = roky(r['birth_estimate']), roky(r['death_estimate'])
        if a and b and not 0 <= b[0] - a[0] <= 105: uv.append(f'{S.pidpys(p)}: {a[0]}–{b[0]}, перевірте роки')
        if S.zhyva(p) and a and a[0] < 1920: uv.append(f'{S.pidpys(p)}, {a[0]} р. н.: позначено як живу людину або невідомо. Уточніть')
    if uv: print('\nНе сходиться:'); [print('-', u) for u in dict.fromkeys(uv)]
    if hip: print('\nЗдогади, ще не на дереві:'); [print('-', h) for h in dict.fromkeys(hip)]
    J = Reiestr(x.teka, 'poshuky').r; dali = [j for j in J if j['next_step'].strip()]
    if J: print(f'\nПошуків записано {len(J)}, без результату {sum(j["result_status"] == "not-found" for j in J)}.')
    if dali: print('Записано як наступне:'); [print('-', j['next_step']) for j in dali[-5:]]
    r = subprocess.run([sys.executable, str(RUSHII / 'audit_evidence.py'), '--case-dir', x.teka], capture_output=True, encoding='utf-8', errors='replace')
    pom = [l for l in (r.stdout + r.stderr).splitlines() if re.match(r'\s*[-•]?\s*(ОШИБКА|ERROR|Ошибка)', l)] if r.returncode else []
    print('\nПеревірка реєстрів:', 'усе гаразд.' if not r.returncode else 'є помилки, деталі нижче (мовою базового скрипта).')
    if r.returncode: print('\n'.join(pom[:12]) or (r.stdout + r.stderr)[-1500:])


def derevo(x):
    bz = ['--bez-zhyvykh'] if x.bez_zhyvykh else []
    for k in ([str(VIIALO / 'zi_spravy.py'), x.teka, '--korin', x.korin] + (['--nazva', x.nazva] if x.nazva else []) + bz, [str(VIIALO / 'viialo.py'), str(Path(x.teka) / ('derevo-bez-zhyvykh.json' if bz else 'derevo.json'))] + ([] if x.bez_png else ['--png'])):
        r = subprocess.run([sys.executable] + k)
        if r.returncode: sys.exit(r.returncode)


def zhyve(x):
    k = [sys.executable, str(VIIALO / 'zhyve.py'), x.teka, '--korin', x.korin]
    for v, o in ((x.nazva, '--nazva'), (x.fail, '--fail')): k += [o, v] if v else []
    sys.exit(subprocess.run(k + (['--bez-zhyvykh'] if x.bez_zhyvykh else []) + (['--bez-vikna'] if x.bez_vikna else [])).returncode)


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); q = a.add_subparsers(dest='d', required=True, metavar='дія')
    def K(n, h):
        p = q.add_parser(n, help=h, description=h); p.add_argument('teka'); return p
    p = K('nova', 'створити справу'); p.add_argument('--khto', required=True, help='людина, від якої росте дерево: «Прізвище Ім\'я По батькові»'); p.add_argument('--rik'); p.add_argument('--zhyva', choices=ZHYVA, default='tak'); p.add_argument('--pytannia')
    p = K('dokument', 'додати документ, розмову чи підказку'); p.add_argument('nazva'); p.add_argument('--vyd', choices=VYDY, required=True); p.add_argument('--bachyly', action='store_true', help='документ прочитано на власні очі')
    for o, h in (('fail', 'файл у теці справи'), ('url', ''), ('arkhiv', ''), ('shyfr', 'фонд/опис/справа'), ('arkush', ''), ('storinka', 'сторінка файла'), ('data', ''), ('mistse', 'як написано'), ('napysano', 'імена, як написано'), ('shcho', 'що там сказано'), ('pro', 'кого стосується: P-0001,P-0002'), ('vid', 'хто розповів чи звідки: кілька розповідей однієї людини це одне джерело'), ('chytaietsia', 'good, partial, poor')): p.add_argument('--' + o, help=h)
    for n, h in (('liudyna', 'додати людину'), ('vyprav', 'виправити дані людини')):
        p = K(n, h); p.add_argument('imia' if n == 'liudyna' else 'id')
        if n == 'vyprav': p.add_argument('--imia')
        else: p.add_argument('--insha', action='store_true', help='це тезка, а не та сама людина')
        p.add_argument('--zhyva', choices=ZHYVA, default='nevidomo' if n == 'liudyna' else None)
        for o in ('rik', 'pomer', 'mistse', 'vira', 'zaniattia', 'napysano', 'dokaz', 'prymitka'): p.add_argument('--' + o)
    p = K('zviazok', 'A є татом, мамою або подружжям для B'); p.add_argument('a'); p.add_argument('khto', choices=ZV); p.add_argument('b'); p.add_argument('--dokaz', help='A-0001,A-0002'); p.add_argument('--chomu')
    p.add_argument('--zdohad', action='store_true'); p.add_argument('--po-batkovi', action='store_true'); p.add_argument('--dva-nezalezhni', action='store_true', help='підтверджено двома незалежними документами')
    p = K('poshuk', 'записати, де шукали'); p.add_argument('--de', required=True); p.add_argument('--shcho', required=True); p.add_argument('--rezultat', choices=REZ, required=True)
    for o in ('storinky', 'zapyt', 'pro', 'dokaz', 'chomu', 'dali'): p.add_argument('--' + o)
    p = K('stan', 'що доведено, де обривається, що не сходиться'); p.add_argument('--korin', default='P-0001')
    p = K('derevo', 'намалювати віяло з реєстрів'); p.add_argument('--korin', default='P-0001'); p.add_argument('--nazva'); p.add_argument('--bez-png', action='store_true'); p.add_argument('--bez-zhyvykh', action='store_true', help='для чужих очей: сховати живих')
    p = K('zhyve', 'відкрити живе дерево або зробити з нього один файл'); p.add_argument('--korin', default='P-0001'); p.add_argument('--nazva'); p.add_argument('--fail', help='замість вікна записати файл для телефона'); p.add_argument('--bez-zhyvykh', action='store_true'); p.add_argument('--bez-vikna', action='store_true')
    x = a.parse_args(); x.teka = str(Path(x.teka).expanduser())
    if getattr(x, 'korin', None): x.korin = nomer(x.korin)
    try: globals()[x.d](x)
    except (SourceError, OSError) as e: stop(str(e))
