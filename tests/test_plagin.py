"""Перевірки плагіна на вигаданих родинах. Нічого не надсилають і нікуди не ходять.

  python3 -m pytest tests -q                          потрібні pytest і pillow; pymupdf лише для PDF
  HRADUSIV_PLUGIN=/шлях/до/іншої/версії python3 -m pytest tests -q      перевірити іншу версію
"""
import csv, datetime, json, os, re, struct, subprocess, sys, time, zipfile
from pathlib import Path
import pytest
from PIL import Image, ImageDraw

PLAGIN = Path(os.environ.get('HRADUSIV_PLUGIN') or Path(__file__).resolve().parents[1] / 'plugins' / '200-hradusiv')
S = PLAGIN / 'skills'
SPRAVA, VIIALO = S / 'nova-sprava/scripts/sprava.py', S / 'derevo-viialom/scripts'
CHYT, PEREV, HLYB = S / 'chytaty-metryku/scripts', S / 'bezpechno-podilytysia/scripts/perevirka.py', S / 'hlybokyi-poshuk/scripts'
sys.dont_write_bytecode = True
sys.path[:0] = [str(CHYT), str(VIIALO), str(HLYB)]
import chytach


def run(skrypt, *a, kod=0, t=60, **k):
    r = subprocess.run([sys.executable, str(skrypt), *map(str, a)], capture_output=True, encoding='utf-8', timeout=t, **k)
    if kod is not None: assert r.returncode == kod, r.stdout + r.stderr
    assert 'Traceback' not in r.stderr, r.stderr
    return r.stdout + r.stderr


def reiestr(t, f):
    with open(t / f, encoding='utf-8-sig', newline='') as d: return list(csv.DictReader(d))


@pytest.fixture
def teka(tmp_path):
    """Марко (1), Олег (2), Ірина (3), Матвій (4); свідоцтво А-1, розмова А-2, метрика А-3."""
    t = tmp_path / 'sprava'
    run(SPRAVA, 'nova', t, '--khto', 'Вигаданський Марко Олегович', '--rik', '1998')
    run(SPRAVA, 'dokument', t, 'Свідоцтво Марка', '--vyd', 'racs', '--shyfr', '1/1/1', '--bachyly')
    run(SPRAVA, 'dokument', t, 'Розмова з бабусею', '--vyd', 'rozmova', '--vid', 'бабуся')
    run(SPRAVA, 'dokument', t, 'Метрика', '--vyd', 'metryka', '--shyfr', '2/2/2', '--bachyly')
    for i, r in (('Вигаданський Олег Матвійович', '1970'), ('Небувала Ірина Степанівна', '1973'), ('Вигаданський Матвій Якимович', '1941')): run(SPRAVA, 'liudyna', t, i, '--rik', r)
    return t


def kolo(t):
    """Коло пишемо просто в реєстр: команда його вже не пускає, але в старій справі воно може бути."""
    p = t / 'relationship-register.csv'; R = reiestr(t, p.name); zrazok = {k: '' for k in open(p, encoding='utf-8-sig').readline().strip().split(',')}
    for a, b in (('P-0002', 'P-0001'), ('P-0004', 'P-0002'), ('P-0002', 'P-0004')):
        R.append({**zrazok, 'relationship_id': f'R-{len(R) + 1:04d}', 'person_a_id': a, 'relationship_type': 'father-of', 'person_b_id': b, 'supporting_artifact_ids': 'A-0001', 'status': 'single-source', 'rationale': 'Названо в документі'})
    with open(p, 'w', encoding='utf-8', newline='') as f: w = csv.DictWriter(f, zrazok); w.writeheader(); w.writerows(R)


# ---------- реєстр ----------
def test_zdohad_ne_stane_dovedenym(teka):
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001,A-0003', '--zdohad', '--dva-nezalezhni', '--chomu', 'різні документи', kod=1)
    assert not reiestr(teka, 'relationship-register.csv')
    assert 'здогад' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001', '--zdohad')
    run(VIIALO / 'zi_spravy.py', teka); assert '2' not in json.loads((teka / 'derevo.json').read_text('utf-8'))['people']


def test_novyi_dokaz_ne_znyzhuie(teka):
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001,A-0003', '--dva-nezalezhni', '--chomu', 'два різні документи прямо називають тата')
    run(SPRAVA, 'dokument', teka, 'Ще одна довідка', '--vyd', 'racs', '--shyfr', '3/3/3', '--bachyly')
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0004')
    r = reiestr(teka, 'relationship-register.csv')[0]
    assert r['status'] == 'corroborated' and r['confidence'] == 'high' and 'A-0004' in r['supporting_artifact_ids'] and 'два різні' in r['rationale']
    assert 'знову здогад' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--zdohad')      # навмисно знизити можна


def test_druha_rozpovid_ne_dovodyt(teka):
    assert 'зі слів' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001,A-0002', '--chomu', 'Зі слів родини; по батькові в свідоцтві збігається')
    run(SPRAVA, 'dokument', teka, 'Розмова з дядьком', '--vyd', 'rozmova', '--vid', 'дядько')
    assert ': зі слів' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0004')
    assert 'доведено документом' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0003')      # новий документ доводить


def test_rozpovid_pislia_zdohadu(teka):
    """Документ лише супроводжував здогад. Розповідь робить зв'язок відомим зі слів, а не доведеним."""
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001', '--zdohad')
    assert ': зі слів' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0002')


def test_pomylku_mozhna_vypravyty(teka):
    run(SPRAVA, 'zviazok', teka, 'P-0001', 'batko', 'P-0002', '--dokaz', 'A-0001'); run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001', kod=1)
    run(SPRAVA, 'zviazok', teka, 'P-0001', 'batko', 'P-0002', '--zdohad'); run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001')


@pytest.mark.parametrize('chomu,dz', [('документ не прямо називає батька', 'зі слів'), ('у свідоцтві батька не зазначено', 'зі слів'), ('у документі батька немає, лише збіг віку', 'зі слів'),
    ('Названо в документі; дівоче прізвище матері не вказано', 'доведено документом'), ('Прямо названо в документі', 'доведено документом'), ('метрика 1911, вік не вказано', 'доведено документом')])
def test_poiasnennia(teka, chomu, dz): assert f': {dz}' in run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001', '--chomu', chomu)


def test_dokument_shcho_ne_nazyvaie(teka):
    assert ': зі слів' in run(SPRAVA, 'zviazok', teka, 'P-0003', 'maty', 'P-0001', '--dokaz', 'A-0001', '--chomu', 'документ матір не називає, лише збіг віку')


def test_kolo_ne_zapysuietsia(teka):
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001'); run(SPRAVA, 'zviazok', teka, 'P-0004', 'batko', 'P-0002', '--dokaz', 'A-0003')
    assert 'коло' in run(SPRAVA, 'zviazok', teka, 'P-0001', 'batko', 'P-0004', '--dokaz', 'A-0001', kod=1)


def test_kolo_v_starii_spravi(teka):
    kolo(teka)
    assert 'Коло' in run(SPRAVA, 'stan', teka, t=20)
    assert 'коло' in run(VIIALO / 'zi_spravy.py', teka, t=20)
    assert 'Людей 3,' in run(VIIALO / 'gedcom_spravy.py', teka, t=20)
    run(VIIALO / 'zhyve.py', teka, '--fail', teka / 'd.html', t=20)
    run(HLYB / 'kinship_charts.py', '--case-dir', teka, '--root', 'P-0001', t=20)


def test_spilnyi_predok_odyn(teka):
    """Батьки мають спільного тата: він один, хоч у віялі стоїть двічі."""
    for a, z, b in (('P-0002', 'batko', 'P-0001'), ('P-0003', 'maty', 'P-0001'), ('P-0004', 'batko', 'P-0002'), ('P-0004', 'batko', 'P-0003')): run(SPRAVA, 'zviazok', teka, a, z, b, '--dokaz', 'A-0001')
    run(SPRAVA, 'liudyna', teka, 'Вигаданський Яким Орестович'); run(SPRAVA, 'zviazok', teka, 'P-0005', 'batko', 'P-0004', '--dokaz', 'A-0003')
    s = run(SPRAVA, 'stan', teka); assert 'доведено 5,' in s and s.count('Вигаданський Яким Орестович (') == 1
    assert 'Людей 6,' in run(VIIALO / 'zi_spravy.py', teka)      # п'ятеро й Орест, видний з по батькові (у двох гілках)
    assert 'Людей 5,' in run(VIIALO / 'gedcom_spravy.py', teka)


def test_foto_vidnosno_robochoi_teky(teka):
    (teka / 'photos').mkdir(exist_ok=True); Image.new('L', (20, 20)).save(teka / 'photos/01.jpg')
    run(SPRAVA, 'dokument', teka, 'Фото', '--vyd', 'racs', '--fail', f'{teka.name}/photos/01.jpg', '--bachyly', cwd=teka.parent)
    assert reiestr(teka, 'artifact-register.csv')[-1]['source_url_or_path'] == 'photos/01.jpg'


def test_komandy_odnochasno_i_stare_blokuvannia(teka):
    P = [subprocess.Popen([sys.executable, str(SPRAVA), 'liudyna', str(teka), f'Одночасний Іван {i}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(8)]
    assert [p.wait(60) for p in P] == [0] * 8 and len(reiestr(teka, 'person-register.csv')) == 12
    b = teka / '.register-search.lock'; b.write_text('1'); os.utime(b, (time.time() - 900,) * 2)
    run(SPRAVA, 'liudyna', teka, 'Після Збою')
    run(SPRAVA, 'liudyna', teka.parent / 'nemaie', 'Хтось', kod=1); assert not (teka.parent / 'nemaie').exists()


def test_porozhnii_riadok_excel(teka):
    p = teka / 'person-register.csv'; n = p.read_text('utf-8').split('\n')[0].count(',')
    with open(p, 'a', encoding='utf-8', newline='') as f: f.write(',' * n + '\n')
    run(SPRAVA, 'liudyna', teka, 'Небувалий Степан'); run(SPRAVA, 'stan', teka); assert len(reiestr(teka, 'person-register.csv')) == 5


def test_bez_zhyvykh_ne_nazyvaie_zhyvykh(teka):
    """Сторінка магазину обіцяє файл, картинку й файл для MyHeritage без живих. Імені живих не має бути ніде, навіть у примітках."""
    for p in ('P-0001', 'P-0002', 'P-0003'): run(SPRAVA, 'vyprav', teka, p, '--pomer', '2020', '--prymitka', 'розповів Живенко Остап')
    run(SPRAVA, 'liudyna', teka, 'Живенко Остап', '--zhyva', 'tak', '--rik', '1950', '--dokaz', 'A-0001'); run(SPRAVA, 'liudyna', teka, 'Живенко Уляна Несторівна')
    for a, z, b, *d in (('P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001'), ('P-0003', 'maty', 'P-0001', '--dokaz', 'A-0001'), ('P-0005', 'batko', 'P-0003', '--dokaz', 'A-0001'), ('P-0006', 'maty', 'P-0003', '--dokaz', 'A-0001', '--chomu', 'Названо в документі, підтвердив Живенко'), ('P-0005', 'batko', 'P-0002', '--zdohad')): run(SPRAVA, 'zviazok', teka, a, z, b, *d)
    f = teka / 'd.html'; run(VIIALO / 'zhyve.py', teka, '--fail', f, '--bez-zhyvykh')
    run(SPRAVA, 'derevo', teka, '--bez-zhyvykh', '--bez-png'); run(VIIALO / 'gedcom_spravy.py', teka, '--bez-zhyvykh')
    for x in (f, teka / 'derevo-bez-zhyvykh.html', teka / 'derevo-bez-zhyvykh.json', teka / 'derevo-bez-zhyvykh.ged'):
        s = x.read_text('utf-8'); assert 'Живенко' not in s and 'Нестор' not in s and 'Небувала' in s, x


def test_vilnyi_tekst_ne_vydaie_zhyvykh(teka):
    """Ім'я живого в полі року, смерті чи підпису людини, а рік «після 1910» ще не означає, що людина померла."""
    run(SPRAVA, 'vyprav', teka, 'P-0001', '--pomer', '2020')
    run(SPRAVA, 'vyprav', teka, 'P-0003', '--imia', 'Небувала Ірина (мама Живенка Остапа)', '--rik', '1940 зі слів Живенко Уляни', '--pomer', '2001 (сказала Живенко Уляна)', '--mistse', 'Небилівка (хата Живенків)', '--zaniattia', 'швачка, вчила Живенко')
    run(SPRAVA, 'liudyna', teka, 'Живенко Остап', '--rik', 'після 1910'); run(SPRAVA, 'zviazok', teka, 'P-0003', 'maty', 'P-0001', '--dokaz', 'A-0001'); run(SPRAVA, 'zviazok', teka, 'P-0005', 'batko', 'P-0003', '--dokaz', 'A-0001')
    run(VIIALO / 'zhyve.py', teka, '--fail', teka / 'd.html', '--bez-zhyvykh'); run(SPRAVA, 'derevo', teka, '--bez-zhyvykh', '--bez-png'); run(VIIALO / 'gedcom_spravy.py', teka, '--bez-zhyvykh')
    for x in ('d.html', 'derevo-bez-zhyvykh.html', 'derevo-bez-zhyvykh.ged'): s = (teka / x).read_text('utf-8'); assert 'Живенк' not in s and 'Небувала' in s, x
    run(VIIALO / 'zhyve.py', teka / 'derevo.json' if (teka / 'derevo.json').exists() else S / 'derevo-viialom/examples/vyhadana-rodyna.json', '--fail', teka / 'j.html', '--bez-zhyvykh', kod=1)


def test_zdohad_ne_potrapliaie_v_gedcom_bez_prymitok(teka):
    for p in ('P-0001', 'P-0002'): run(SPRAVA, 'vyprav', teka, p, '--pomer', '2020')
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--zdohad'); run(VIIALO / 'gedcom_spravy.py', teka, '--bez-zhyvykh')
    assert 'NAME Олег ' not in (teka / 'derevo-bez-zhyvykh.ged').read_text('utf-8')
    run(VIIALO / 'gedcom_spravy.py', teka); assert 'ГІПОТЕЗА' in (teka / 'derevo.ged').read_text('utf-8')


# ---------- GEDCOM ----------
def test_daty_gedcom(teka):
    for i, (d, g) in enumerate({'1911-00-00': '1911', '45.13.1911': '1911', '1911-05': 'MAY 1911', 'близько 1911 р.': 'ABT 1911', '1911 або 1912': 'BET 1911 AND 1912', '05.03.1911': '5 MAR 1911', 'до 1911': 'BEF 1911', '1911-03-05': '5 MAR 1911'}.items()):
        run(SPRAVA, 'vyprav', teka, 'P-0001', '--rik', d); run(VIIALO / 'gedcom_spravy.py', teka)
        assert f'2 DATE {g}\n' in (teka / 'derevo.ged').read_text('utf-8'), d


def test_dovha_prymitka_bez_zlyplykh_sliv(teka):
    t = ' '.join(f'слово{i}' for i in range(90)); run(SPRAVA, 'vyprav', teka, 'P-0001', '--prymitka', t); run(VIIALO / 'gedcom_spravy.py', teka)
    g = (teka / 'derevo.ged').read_text('utf-8')
    zlyto = re.sub(r'[ ]*\n\d+ CONC ', '', g); assert t in zlyto      # програми обрізають пробіл наприкінці рядка


def test_hlybokyi_rozumie_batka_i_matir(teka):
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001'); run(SPRAVA, 'zviazok', teka, 'P-0003', 'maty', 'P-0001', '--dokaz', 'A-0001')
    run(HLYB / 'kinship_charts.py', '--case-dir', teka, '--root', 'P-0001'); v = (teka / 'charts/fan.svg').read_text('utf-8')
    assert 'Олег' in v and 'Ірина' in v and 'одне джерело' in v
    run(VIIALO / 'gedcom_spravy.py', teka); run(HLYB / 'check_gedcom.py', teka / 'derevo.ged', '--case-dir', teka)


def test_prodovzhennia_riadka_na_svoiemu_rivni(teka):
    run(SPRAVA, 'vyprav', teka, 'P-0001', '--prymitka', 'дуже довга примітка ' * 40); run(VIIALO / 'gedcom_spravy.py', teka)
    for a, b in zip(*(lambda L: (L, L[1:]))((teka / 'derevo.ged').read_text('utf-8').split('\n'))):
        if ' CONC ' in b: assert b[0] == (a[0] if a[2:6] in ('CONT', 'CONC') else str(int(a[0]) + 1)), a


def test_dva_kandydaty_ne_pidmina_mamy(teka):
    run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001'); run(SPRAVA, 'zviazok', teka, 'P-0004', 'batko', 'P-0001', '--zdohad'); run(VIIALO / 'gedcom_spravy.py', teka)
    g = (teka / 'derevo.ged').read_text('utf-8'); assert 'WIFE' not in g and 'інший кандидат: Вигаданський Матвій' in g.replace('\n', ' ')


# ---------- прізвища ----------
@pytest.mark.parametrize('a,b', [('Kowalski', 'Ковальський'), ('Dąbrowska', 'Домбровський'), ('Szczepański', 'Щепанський'), ('Wyszyński', 'Вишинський'), ('Hrycenko', 'Гриценко'), ('Kowalski', 'Kowalska'), ('Покровской', 'Покровский'), ('Ус', 'Усъ'), ('Пeтрeнко', 'Петренко')])
def test_prizvyshcha_ti_sami(a, b): assert chytach.similar(a, b) == 1


@pytest.mark.parametrize('a,b', [('Kowalski', 'Петренко'), ('Nowak', 'Петренко'), ('Ус', 'Юр'), ('', 'Петренко'), ('???', '???')])
def test_prizvyshcha_rizni(a, b): assert chytach.similar(a, b) < .65


# ---------- читач ----------
def skan(f, w=1000, h=1400, t='A'):
    im = Image.new('L', (w, h), 'white'); ImageDraw.Draw(im).text((40, 40), t, fill=0); im.save(f)


def chytaty(knyha, *a, **k): return run(CHYT / 'chytach.py', knyha, '--prizvyshcha', 'Петренко', *a, **k)
def vidpovid(o, cid, *liudy): (o / 'vidpovidi').mkdir(exist_ok=True); (o / f'vidpovidi/{cid}.json').write_text(json.dumps({'legible': True, 'people': [dict(surname=p, name=i, role='father', sure=True) for p, i in liudy]}, ensure_ascii=False), 'utf-8')
def zvit(o): return (o / 'zvit.html').read_text('utf-8')


@pytest.fixture
def skany(tmp_path): t = tmp_path / 'skany'; t.mkdir(); skan(t / '02.jpg', t='B'); return t


def test_dvi_rodyny_na_storintsi(skany):
    o = skany.parent / 'skany-chytach'; chytaty(skany, '--pidpyska')
    inshi = [('Вигадько', 'Яковъ')] * 3
    vidpovid(o, 's0001a1', ('Петренко', 'Иванъ Осиповъ'), *inshi, ('Петренко', 'Демьянъ Лукинъ')); vidpovid(o, 's0001a2', ('Петренко', 'Демьянъ Лукинъ'), *inshi, ('Петренко', 'Григорій Савинъ')); vidpovid(o, 's0001a3', *inshi)
    s = chytaty(skany, '--pidpyska'); z = zvit(o)
    assert 'Збігів: 3;' in s      # Дем'ян на межі смуг один раз, решта не сховані
    assert all(i in z for i in ('Иванъ Осиповъ', 'Демьянъ Лукинъ', 'Григорій Савинъ')) and z.count('Демьянъ Лукинъ') == 1
    assert z.count('src="storinky/s0001a1.jpg"') == 1 and z.count('src="storinky/s0001a2.jpg"') == 1


def test_tezky_v_susidnikh_smuhakh_ne_znykaiut(skany):
    """Два Івани Петренки: перший угорі верхньої смуги, другий унизу нижньої. Це не нахлест."""
    o = skany.parent / 'skany-chytach'; chytaty(skany, '--pidpyska'); inshi = [('Вигадько', 'Яковъ')] * 3
    vidpovid(o, 's0001a1', ('Петренко', 'Иванъ'), *inshi); vidpovid(o, 's0001a2', *inshi, ('Петренко', 'Иванъ'))
    assert 'Збігів: 2;' in chytaty(skany, '--pidpyska')


def test_skhozhi_imena_dvi_liudyny(skany):
    o = skany.parent / 'skany-chytach-shvydko'; chytaty(skany, '--pidpyska', '--shvydko')
    vidpovid(o, 's0001a1', ('Петренко', 'Степанъ'), ('Петренко', 'Марія Иванова')); vidpovid(o, 's0001a1.2', ('Петренко', 'Степанида'), ('Петренко', 'Дарья Иванова'))
    chytaty(skany, '--pidpyska', '--shvydko'); z = zvit(o); assert all(i in z for i in ('Степанъ', 'Степанида', 'Марія', 'Дарья'))


def test_zaiva_kopiia_vidpovidi(skany):
    o = skany.parent / 'skany-chytach'; chytaty(skany, '--pidpyska'); vidpovid(o, 's0001a1', ('Петренко', 'Иванъ')); vidpovid(o, 's0001a1 (1)', ('Петренко', 'Иванъ'))
    assert 'Збігів: 1;' in chytaty(skany, '--pidpyska')


def test_bahatostorinkovyi_tiff(tmp_path):
    Image.new('L', (300, 400), 'white').save(tmp_path / 'k.tif', save_all=True, append_images=[Image.new('L', (300, 400))] * 2); assert '3 сторінок' in chytaty(tmp_path / 'k.tif')


@pytest.mark.parametrize('novishi', [('01.png',), ('01.png', '02.png', '03.png')])
def test_perezberezhena_teka_22(tmp_path, novishi):
    """Скани повернули чи скопіювали після читання у 2.2: нових немає, порядок той самий."""
    t = tmp_path / 'k'; t.mkdir(); o = tmp_path / 'k-chytach'; o.mkdir()
    for n in ('01.png', '02.png', '03.png'): skan(t / n, t=n); os.utime(t / n, (time.time() + (99 if n in novishi else -99),) * 2)
    (o / 'stan-pidpyska.json').write_text(json.dumps({'batches': [], 'sent': [], 'done': [], 'failed': {}, 'usage': [0, 0], 'read': {f's000{i}a1': {'legible': True, 'people': [{'surname': 'Петренко', 'name': n, 'role': '', 'sure': True}]} for i, n in enumerate(('Перший', 'Другий', 'Третій'), 1)}}), 'utf-8')
    s = chytaty(t, '--pidpyska'); assert all(re.search(rf'{f}, смуга 1 згори: Петренко {n}', s) for f, n in (('01.png', 'Перший'), ('02.png', 'Другий'), ('03.png', 'Третій')))


def test_obryv_ne_platyt_dvichi(skany, monkeypatch):
    """Перша картинка з помилкою, потім зв'язок обірвався посеред відповідей. Повторно йде лише та, за яку не платили."""
    from types import SimpleNamespace as N
    for i in (3, 4): skan(skany / f'0{i}.jpg', t=str(i))
    P, obryv = [], [True]
    class B:
        def create(self, requests): P.append([r['custom_id'] for r in requests]); return N(id=f'b{len(P)}')
        def retrieve(self, i): return N(processing_status='ended', request_counts=N(processing=0))
        def results(self, i):
            for k, c in enumerate(P[int(i[1:]) - 1]):
                if i == 'b1' and k == 0: yield N(custom_id=c, result=N(type='errored')); continue
                if obryv[0]: obryv[0] = False; raise ConnectionError('обрив')
                yield N(custom_id=c, result=N(type='succeeded', message=N(usage=N(input_tokens=1, output_tokens=1), stop_reason='end_turn', content=[N(type='text', text='{"legible": true, "people": []}')])))
    monkeypatch.setattr(chytach, 'client', lambda: N(messages=N(batches=B())))
    def raz(*a): monkeypatch.setattr(sys, 'argv', ['chytach.py', str(skany), '--prizvyshcha', 'Петренко', '--tak', *a]); chytach.main()
    with pytest.raises(SystemExit): raz()
    raz('--storinky', '2-3'); raz(); raz()
    assert [len(p) for p in P] == [3, 1] and P[1] == P[0][:1]


def test_druhe_chytannia_ne_dubliuie(skany):
    o = skany.parent / 'skany-chytach-shvydko'; chytaty(skany, '--pidpyska', '--shvydko')
    vidpovid(o, 's0001a1', ('Петренко', 'Иванъ Осиповъ')); vidpovid(o, 's0001a1.2', ('Петренка', 'Иванъ Осипов'))
    s = chytaty(skany, '--pidpyska', '--shvydko'); assert 'Збігів: 1;' in s and 'ще прочитано як Петренка' in zvit(o)


def test_dokladenyi_skan_ne_zsuvaie(skany):
    """Файл 01.jpg докладено після читання 02.jpg: відповідь лишається при своїй сторінці, нова стає в чергу."""
    o = skany.parent / 'skany-chytach'; chytaty(skany, '--pidpyska')
    for c in ('s0001a1', 's0001a2', 's0001a3'): vidpovid(o, c, ('Петренко', 'Иванъ'))
    chytaty(skany, '--pidpyska'); skan(skany / '01.jpg', t='A')
    s = chytaty(skany, '--pidpyska'); assert 'готово 3 з 6' in s and '01.jpg' not in zvit(o) and '02.jpg' in zvit(o)


def test_dva_sposoby_odni_nomery(skany):
    """Підписка й API користуються тими самими картинками, тож номер скана в них один."""
    chytaty(skany, '--pidpyska'); skan(skany / '01.jpg', t='A'); chytaty(skany); o = skany.parent / 'skany-chytach'
    assert {n: k for k, n in json.loads((o / 'skany.json').read_text('utf-8')).values()} == {'02.jpg': 1, '01.jpg': 2}


def test_sprava_z_22_prodovzhuietsia(skany):
    """Стан версії 2.2 без відбитків файлів: прочитане не пропадає."""
    o = skany.parent / 'skany-chytach'; o.mkdir()
    (o / 'stan-pidpyska.json').write_text(json.dumps({'batches': [], 'sent': [], 'done': [], 'failed': {}, 'usage': [0, 0], 'read': {f's0001a{i}': {'legible': True, 'people': [{'surname': 'Петренко', 'name': f'Імʼя{i}', 'role': '', 'sure': True}]} for i in (1, 2, 3)}}), 'utf-8')
    os.utime(skany / '02.jpg', (time.time() - 99,) * 2); skan(skany / '01.jpg'); os.utime(skany / '01.jpg', (time.time() + 99,) * 2)
    s = chytaty(skany, '--pidpyska'); assert 'готово 3 з 6' in s and '02.jpg' in zvit(o) and '01.jpg' not in zvit(o)


def test_ne_rizhe_vdruhe(skany):
    o = skany.parent / 'skany-chytach/storinky'; chytaty(skany, '--pidpyska'); bulo = {f.name: f.stat().st_mtime_ns for f in o.glob('*.jpg')}
    chytaty(skany, '--pidpyska'); assert bulo and bulo == {f.name: f.stat().st_mtime_ns for f in o.glob('*.jpg')}
    skan(skany / '02.jpg', t='інший'); chytaty(skany, '--pidpyska'); assert len(list(o.glob('*.jpg'))) == 6      # змінений файл ріжеться як новий


def test_foto_z_telefona_povernute(tmp_path):
    f = tmp_path / 'a.jpg'; im = Image.new('L', (900, 1600), 'white'); x = im.getexif(); x[274] = 6; im.save(f, exif=x)
    chytaty(f); assert {p.name for p in (tmp_path / 'a-chytach/storinky').glob('*.jpg')} == {'s0001l.jpg', 's0001p.jpg'}      # насправді це розворот


def test_zipsovanyi_skan_ne_zupyniaie(skany):
    (skany / '03.jpg').write_bytes(b'ne kartynka'); (skany / '._02.jpg').write_bytes(b'mac')
    s = chytaty(skany, '--pidpyska'); assert 'Пропущено 03.jpg' in s and 'Сторінок 2,' in s


def test_porozhnia_teka(tmp_path): (tmp_path / 'x').mkdir(); assert 'немає сканів' in chytaty(tmp_path / 'x', kod=1)


def test_model(skany):
    s = chytaty(skany, '--model', 'claude-sonnet-5-6'); assert '$0.0' in s
    assert 'не знає' in chytaty(skany, '--model', 'claude-maibutnia-9'); chytaty(skany, '--model', 'x', '--pidpyska', kod=2)


def test_paket_pidstavnyi(skany, monkeypatch, capsys):
    """Увесь шлях через API на підставному сервері: модель, повторний запуск без другої оплати, зіпсована відповідь."""
    from types import SimpleNamespace as N
    zapyty = []
    class B:
        def create(self, requests): zapyty.append(requests); return N(id=f'b{len(zapyty)}')
        def retrieve(self, i): return N(processing_status='ended', request_counts=N(processing=0))
        def results(self, i):
            for r in zapyty[int(i[1:]) - 1]: yield N(custom_id=r['custom_id'], result=N(type='succeeded', message=N(usage=N(input_tokens=1000, output_tokens=100), stop_reason='end_turn' if len(zapyty) > 1 else 'max_tokens', content=[N(type='text', text='{"legible": true, "people": [{"surname": "Petrenko", "name": "Jan", "role": "", "sure": true}]}')])))
    monkeypatch.setattr(chytach, 'client', lambda: N(messages=N(batches=B())))
    for _ in range(3): monkeypatch.setattr(sys, 'argv', ['chytach.py', str(skany), '--prizvyshcha', 'Петренко', '--tak', '--model', 'claude-sonnet-5-6']); chytach.main()
    assert len(zapyty) == 2 and zapyty[0][0]['params']['model'] == 'claude-sonnet-5-6' and 'Збігів: 1' in capsys.readouterr().out


def test_pdf(tmp_path):
    pymupdf = pytest.importorskip('pymupdf'); Image.new('L', (1600, 2200), 'white').save(tmp_path / 'i.png')
    def pdf(n, t):
        d = pymupdf.open()
        for i in range(n): p = d.new_page(width=300, height=400); p.insert_image(p.rect, filename=str(tmp_path / 'i.png')); p.insert_text((20, 20), f'{t}{i}')
        d.save(tmp_path / 'k.pdf')
    pdf(2, 'a'); chytaty(tmp_path / 'k.pdf', '--pidpyska', '--storinky', '2'); o = tmp_path / 'k-chytach'
    assert sorted(p.name for p in (o / 'storinky').glob('*.jpg'))[0].startswith('s0002'); vidpovid(o, 's0002a1', ('Петренко', 'Иванъ')); chytaty(tmp_path / 'k.pdf', '--pidpyska', '--storinky', '2')
    pdf(3, 'b'); assert 'іншої книги' in chytaty(tmp_path / 'k.pdf', '--pidpyska', '--storinky', '2') and '"s0002a1"' in (o / 'stan-pidpyska.json').read_text('utf-8')


def test_porivniaty(skany):
    o = skany.parent / 'skany-chytach'; chytaty(skany, '--pidpyska'); vidpovid(o, 's0001a1', ('Петренко', 'Иванъ'), ('Вигаданюкъ', 'Петръ')); chytaty(skany, '--pidpyska')
    k = skany.parent / 'k.csv'; k.write_text("сторінка,половина,прізвище,ім'я та вік,впевнено\n02,,Петренко,Іван,так\n02,,Вигаданюк,Петро,так\n02,,Загубленко,Лука,ні\n", 'utf-8')
    s = run(CHYT / 'porivniaty.py', k, o / 'usi-prizvyshcha.csv'); assert 'контролю: 2. Точно 2' in s and 'Загубленко' in s


def test_mozaika_zirochka(skany):
    run(CHYT / 'mozaika.py', str(skany / '*.jpg'), '--pole', '0-100,0-50', '--out', skany.parent / 'm.jpg'); assert (skany.parent / 'm.jpg').exists()


# ---------- живе вікно ----------
def test_zhyve_vikno(teka):
    """Вікно саме бачить нову людину; з «сховати живих» імен немає."""
    from urllib.request import ProxyHandler, build_opener
    p = subprocess.Popen([sys.executable, '-u', str(VIIALO / 'zhyve.py'), str(teka), '--bez-vikna', '--port', '28431'], stdout=subprocess.PIPE, encoding='utf-8')
    try:
        u = p.stdout.readline().split()[-1]; vid = lambda s: build_opener(ProxyHandler({})).open(u + s, timeout=10).read().decode()
        assert '<svg' in vid('') and json.loads(vid('dani'))['liudei'] == 1
        run(SPRAVA, 'zviazok', teka, 'P-0002', 'batko', 'P-0001', '--dokaz', 'A-0001')
        for _ in range(40):
            d = json.loads(vid('dani'))
            if d['liudei'] > 1: break
            time.sleep(.25)
        assert d['dovedeno'] == 1 and 'Олег' in json.dumps(d, ensure_ascii=False) and 'Олег' not in vid('dani?zhyvi=0')
    finally: p.kill(); p.stdout.close(); p.wait()


# ---------- перед публікацією ----------
def test_perevirka_vidminky_i_kodyrovky(tmp_path):
    t = tmp_path / 'd'; t.mkdir(); sl = tmp_path / 's.txt'; sl.write_text('Яна\nПрокіп\nКравець\nОльга', 'utf-8-sig')
    for i, (x, k) in enumerate((('бачив Яну', 'utf-8'), ('лист Прокопа', 'cp1251'), ('дім Кравця', 'utf-16'), ('написала Ользі', 'utf-8'))): (t / f'{i}.txt').write_text(x, k)
    s = run(PEREV, t, '--slova', sl, kod=1); assert 'знахідок: 4' in s


def test_perevirka_docx_fajl_i_khybnyi_shliakh(tmp_path):
    import docx
    d = docx.Document(); d.add_paragraph('Розповідь Небувалої Ірини'); f = tmp_path / 'r.docx'; d.save(f); sl = tmp_path / 's.txt'; sl.write_text('Небувала', 'utf-8')
    assert 'слово «Небувала»' in run(PEREV, f, '--slova', sl, kod=1)
    assert 'Немає' in run(PEREV, tmp_path / 'nemaie', '--slova', sl, kod=1)
    (tmp_path / 'b').mkdir(); (tmp_path / 'b/baza.db').write_bytes(b'SQLite\0\0Nebuvala'); assert 'Не прочитано' in run(PEREV, tmp_path / 'b', '--slova', sl)


@pytest.mark.parametrize('slovo,tekst', [('Чорний', 'Чорного'), ('Білий', 'Білому'), ('Лісовий', 'Лісового'), ('Швець', 'Шевця'), ('Заєць', 'Зайця'), ('Соловей', "Солов'я"), ('Орел', 'Орла'), ("Лук'янчук", 'Лук&#x27;янчука'), ('Іван', '"\\u0406\\u0432\\u0430\\u043d"')])
def test_perevirka_vidminky(tmp_path, slovo, tekst):
    (tmp_path / 's.txt').write_text(slovo, 'utf-8'); (tmp_path / 'a.html').write_text(f'пишу про {tekst} тут', 'utf-8'); run(PEREV, tmp_path / 'a.html', '--slova', tmp_path / 's.txt', kod=1)


def test_perevirka_docx_tabuliatsiia_foto_rtf_git(tmp_path):
    import docx
    sl = tmp_path / 's.txt'; sl.write_text('Небувала', 'utf-8'); skan(tmp_path / 'i.jpg'); t = tmp_path / 'd'; t.mkdir()
    d = docx.Document(); d.add_paragraph('Мати\tНебувала'); d.add_picture(str(tmp_path / 'i.jpg')); d.save(t / 'a.docx')
    s = run(PEREV, t, '--slova', sl, kod=1); assert 'знахідок: 1' in s and 'media/image' in s
    (tmp_path / 'r').mkdir(); (tmp_path / 'r/a.rtf').write_bytes(b"{\\rtf1\\ansicpg1251 " + ''.join(f"\\'{b:02x}" for b in 'Небувала'.encode('cp1251')).encode() + b'\\par}'); assert 'знахідок: 1' in run(PEREV, tmp_path / 'r', '--slova', sl, kod=1)
    assert 'не перевірено' in run(PEREV, tmp_path / 'r', '--slova', sl, '--istoriia', kod=1, env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(tmp_path)})


# ---------- решта ----------
def test_prizvyshcha_apostrof_i_latynka():
    assert 'Лукьянчук' in run(CHYT / 'prizvyshcha.py', 'Лукʼянчук'); assert 'кирилицею' in run(CHYT / 'prizvyshcha.py', 'Kowalski', kod=1)


def test_katalog_ukrainski_nazvy():
    for q in ('Хмельницький', 'Київ', 'Чернігів', 'розстріляні'): assert 'https' in run(HLYB / 'find_sources.py', '--suggest', q), q


def test_apostrofy_v_tablytsi(tmp_path):
    f = tmp_path / 't.csv'; f.write_text("Імя,Рік\nМар’яна,1901\nМарʼяна,1902\nМар'яна,1903\n", 'utf-8')
    s = run(HLYB / 'table_index.py', f, '--name-column', 'Імя', '--variant', "Мар'яна", kod=None); assert all(r in s for r in ('1901', '1902', '1903'))


def test_kartynka_stara_ne_vydaie_sebe(tmp_path):
    """Chrome не впорався: стара PNG не повинна вважатися новою."""
    if os.name == 'nt': pytest.skip('підставний браузер тут оболонка sh')
    b = tmp_path / 'chrome'; b.write_text('#!/bin/sh\nexit 1\n'); b.chmod(0o755); (tmp_path / 'd.png').write_bytes(b'stara')
    (tmp_path / 'd.json').write_text((S / 'derevo-viialom/examples/vyhadana-rodyna.json').read_text('utf-8'), 'utf-8')
    s = run(VIIALO / 'viialo.py', tmp_path / 'd.json', '--png', kod=None, env={**os.environ, 'CHROME_PATH': str(b)}); assert 'PNG не вийшов' in s and not (tmp_path / 'd.png').exists()


def test_versiia_i_sklad():
    d = json.loads((PLAGIN / '.claude-plugin/plugin.json').read_text('utf-8')); assert d['version'] == '2.3.0'
    assert len([p for p in S.glob('*/SKILL.md')]) == 8 and len(list(S.glob('*/scripts/*.py'))) == 40 and len(list(S.glob('*/references/*.md'))) == 43


def test_python_39():
    import ast
    for f in S.glob('*/scripts/*.py'): ast.parse(f.read_text('utf-8'), feature_version=(3, 9))
