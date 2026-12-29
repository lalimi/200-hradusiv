#!/usr/bin/env python3
"""Живе дерево: вікно поруч із Claude, де предки з'являються самі, щойно їх записано у справу.

  python3 zhyve.py ТЕКА                          відкрити вікно; працює, доки його не закриють
  python3 zhyve.py ТЕКА --fail derevo.html       один файл без сервера: для телефона чи хмарної сесії
  python3 zhyve.py ТЕКА --fail derevo.html --bez-zhyvykh
  python3 zhyve.py derevo.json                   дерево з файла, без справи
  python3 zhyve.py --demo                        вигадана родина

Потрібен лише Python. Вікно бачить тільки цей комп'ютер, в інтернет нічого не йде.
Запускайте у фоні: скрипт сам стежить за реєстрами й вимкнеться за пів години після закриття вікна."""
import argparse, hashlib, json, os, re, secrets, subprocess, sys, threading, time, urllib.parse, urllib.request, webbrowser
from html import escape as h
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import viialo
from sprava_dani import Sprava
from zi_spravy import riznykh, skhema, skhovaty

ASSETS = Path(__file__).resolve().parents[1] / 'assets' / 'zhyve'
PRYKLAD = Path(__file__).resolve().parents[1] / 'examples' / 'vyhadana-rodyna.json'
REIESTRY = ('person-register.csv', 'relationship-register.csv', 'artifact-register.csv', 'derevo-nalashtuvannia.json')
FOTO = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.gif': 'image/gif', '.pdf': 'application/pdf'}
VYD = {'parish-register-entry': 'запис у метричній книзі', 'civil-registration-record': 'документ РАЦС', 'military-record': 'військовий документ', 'repression-case-record': 'архівна справа',
       'confession-or-revision-list': 'сповідний розпис або ревізія', 'family-testimony': 'розповідь родини', 'family-testimony-chart': 'родинна схема', 'family-testimony-about-document': 'переказ документа', 'user-tree': 'чуже дерево', 'index-entry': 'рядок покажчика'}
TYKHO = 1800   # секунд без відкритого вікна, після яких сервер вимикається


def bik(n):
    """«прадідусь по татові» зрозуміліше, ніж просто «прадідусь»."""
    g = viialo.hen(n)
    return viialo.rid(n) + ('' if g < 2 else ' по татові' if (n >> (g - 1)) == 2 else ' по мамі')


def rik(s): return next(iter(re.findall(r'\b(?:1[5-9]|20)\d\d\b', s or '')), '')


def khovaty(S, p): return S.khovaty(p)


def fajl(S, a):
    """Шлях до фото документа, лише якщо воно лежить усередині теки справи."""
    v = (S.A[a].get('source_url_or_path') or '').strip()
    if not v or '://' in v: return None
    t = Path(S.teka).resolve(); f = (t / v).resolve()
    return f if f.suffix.lower() in FOTO and f.is_file() and t in f.parents else None


def dokument(S, a, z_foto):
    r = S.A[a]; f = z_foto and fajl(S, a); u = r['source_url_or_path'].strip()
    return {k: v for k, v in {'nazva': r['source_title'].strip() or a, 'vyd': VYD.get(r['source_type'].strip(), ''), 'data': r['record_date'].strip(), 'shyfr': ' '.join(x for x in (r['repository_or_archive'].strip(), r['archival_reference'].strip()) if x),
                              'foto': a if f else '', 'pdf': bool(f and f.suffix.lower() == '.pdf'), 'url': u if re.match(r'https?://', u) else ''}.items() if v}


def zapyt(imia, rl, st, treba, r, m, oby):
    if treba and st != 'root': return f'{imia}, {rl}. Бракує: {", ".join(treba)}. Де це найшвидше з\'ясувати і що спитати в родини?'
    if st == 'root' or oby: return f'{imia}{", " + rl if rl else ""}. Подивись, що вже є у справі, і скажи, що ще можна дізнатися про цю людину.'
    return f'{imia}, {rl}. Народження: {m}, {r}. Перевір, чи збереглася книга, де можуть бути названі батьки.'


def zi_spravy(teka, korin, nazva, zhyvi, z_foto):
    S = Sprava(teka)
    if korin not in S.P: raise ValueError(f'людини {korin} немає в person-register.csv')
    N, L, shl, uv = skhema(S, korin); nomer = {p: i for i, p in enumerate(S.P)}
    skh = set() if zhyvi else skhovaty(S, N, L)
    K, cherha = {}, {}
    for n in sorted(L):
        p = N.get(n); d = N.get(n // 2); st = 'root' if n == 1 else L[n]['evidence']
        cherha[n] = max(nomer.get(p, 0), cherha.get(n // 2, -1) + .01)
        if n in skh: K[n] = {'st': st, 'imia': 'Приховано', 'skh': 1}; continue
        if not p: K[n] = {'st': st, 'imia': L[n]['given'], 'chomu': f'Ім\'я видно лише з по батькові: {" ".join(L[n // 2]["given"].split()[:2])}.', 'zapyt': f'{L[n]["given"]}, {bik(n)}: ім\'я відоме лише з по батькові дитини. Який документ назве повне ім\'я?'}; continue
        r = S.P[p]; zh = S.zhyva(p); m = '' if zh else re.split(r'[;(]', r['places'])[0].strip(); nar = rik(r['birth_estimate']) if zh else r['birth_estimate'].split(';')[0].strip()
        chomu = S.batky[d][p][3].strip() if n > 1 else ''
        docs = list(S.docs.get((d, p), [])) if n > 1 else []; vlasni = [a for a in S.A if p in re.split(r'[;,\s]+', S.A[a]['person_ids']) or a in re.split(r'[;,\s]+', r['source_artifact_ids'])]
        if not zhyvi: chomu, docs, vlasni = '', [], []   # у назвах і поясненнях можуть бути імена живих
        treba = [t for t in S.brakuie(p) if not (zh and t == 'віра')]; oby = 2 * n in N and 2 * n + 1 in N
        braty = [b for b in S.braty(p) if zhyvi or not khovaty(S, b)]
        prosto = lambda s: s if zhyvi else re.split(r'[;(,]', s)[0].strip()      # для чужих: лише рік і перше слово суті, без вільного тексту
        imia = S.pidpys if zhyvi else lambda b: ' '.join(reversed(S.imia(b))).strip()
        if not zhyvi: nar = rik(nar)
        K[n] = {k: v for k, v in {'st': st, 'imia': ' '.join(x for x in (L[n].get('surname', ''), L[n]['given']) if x), 'nar': nar, 'pom': '' if zh else r['death_estimate'].split(';')[0].strip() if zhyvi else rik(r['death_estimate']), 'mistse': m,
                'vira': '' if zh else prosto(r['confession_or_community_as_recorded'].strip()), 'sprava': '' if zh else prosto(r['occupation_or_status'].strip()), 'chomu': chomu, 'docs': [dokument(S, a, z_foto) for a in dict.fromkeys(docs)],
                'inshi': [dokument(S, a, z_foto) for a in vlasni if a not in docs][:6], 'braty': [imia(b) for b in braty], 'treba': treba,
                'zapyt': zapyt(imia(p), bik(n), st, treba, nar, m, oby)}.items() if v}
    for n in shl:
        for a, b in ((n, n + 1), (n + 1, n)):
            if a not in skh and b not in skh: K[a]['shliub'] = S.pidpys(N[b]) if zhyvi else ' '.join(reversed(S.imia(N[b]))).strip()
    # рядки про реєстр потрібні Claude, а не людині перед вікном
    if not zhyvi: uv = [f'Приховано людей: {riznykh(N, skh)}.'] if skh else []   # у застереженнях бувають імена живих, яких на дереві немає
    else: uv = [u.replace('розберіться в реєстрі', 'попросіть Claude розібратися') for u in uv if 'спростовано' not in u]
    return {'title': nazva if nazva and 1 not in skh else 'Родинне дерево', 'people': {str(n): L[n] for n in sorted(L)}, 'marriages': shl}, K, sorted(L, key=lambda n: (cherha[n], n)), uv, len({N[n] for n in L if n in N and khovaty(S, N[n])}), riznykh(N, L), len({(N.get(n // 2), N.get(n)) for n in L if K[n]['st'] == 'document'})


def z_fajla(f, nazva):
    D = json.load(open(f, encoding='utf-8')); uv = viialo.perevirka(D); K = {}
    for k, v in D['people'].items():
        n = int(k); K[n] = {'st': 'root' if n == 1 else v.get('evidence', 'oral'), 'imia': ' '.join(x for x in (v.get('surname', ''), v.get('given', '')) if x) or 'Ім\'я невідоме', 'notes': v.get('notes', [])}
        K[n]['zapyt'] = f'{K[n]["imia"]}{", " + bik(n) if n > 1 else ""}. Який документ назве батьків цієї людини і де його шукати?'
    return {**D, 'title': nazva or D.get('title', 'Родинне дерево')}, K, sorted(K), uv, 0, len(K), sum(v['st'] == 'document' for v in K.values())


def dani(dzherelo, korin='P-0001', nazva=None, zhyvi=True, z_foto=True):
    D, K, cherha, uv, zhyvykh, liudei, dovedeno = zi_spravy(dzherelo, korin, nazva, zhyvi, z_foto) if os.path.isdir(dzherelo) else z_fajla(dzherelo, nazva)
    kl, shl, ts = viialo.klityny(D)
    for q in kl:
        if q not in K:
            b = K[q // 2]; im = b['imia'] if not b.get('skh') else ''
            K[q] = {'st': 'none', 'imia': 'Ще невідомо', 'chomu': f'Тут має бути {"тато" if q % 2 == 0 else "мама"} людини: {im}.' if im else '', 'zapyt': f'{im}. Хто {"батько" if q % 2 == 0 else "мати"} цієї людини? Подивись, що вже є у справі, і скажи, який документ чи чия розповідь це покаже.' if im else ''}
    for n in K: K[n].update(rid=bik(n), kol=viialo.kolir(n))
    return {'nazva': D['title'], 'pidpys': D.get('subtitle', ''), 'span': viialo.SPAN, 'r': viialo.R, 'klityny': kl, 'shliuby': shl, 'tsentr': ts, 'liudy': K, 'cherha': cherha, 'uvaha': uv,
            'liudei': liudei, 'dovedeno': dovedeno, 'zhyvykh': zhyvykh}


def storinka(D=None, nonce=''):
    """Уся сторінка одним файлом: стилі, шрифт і програма всередині."""
    js = (ASSETS / 'vikno.js').read_text('utf-8'); css = (ASSETS / 'vikno.css').read_text('utf-8'); t = (ASSETS / 'vikno.html').read_text('utf-8')
    d = json.dumps(D, ensure_ascii=False).replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029') if D else 'null'
    for a, b in (('{{NAZVA}}', h(D['nazva'] if D else 'Живе дерево')), ('{{SHRYFT}}', viialo.shryfty()), ('{{KLITYNY}}', viialo.KOLORY + viialo.KLITYNY), ('{{CSS}}', css), ('{{FAJL}}', '1' if D else '0'), ('{{NONCE}}', nonce), ('{{JS}}', js), ('{{DANI}}', d)): t = t.replace(a, b)
    return t


class Dzherelo:
    """Стежить за файлами й рахує версії."""
    def __init__(self, x):
        self.x, self.versiia, self.vikon, self.ostannie, self.pomylka = x, 1, 0, time.time(), ''
        self.zminy = threading.Condition(); self.kesh = {}; self.vidbytok = self.znimok()
        t = os.path.abspath(x.dzherelo); self.kliuch = hashlib.sha256(f'{t}|{x.korin}'.encode()).hexdigest()[:16]
    def fajly(self): return [os.path.join(self.x.dzherelo, f) for f in REIESTRY] if os.path.isdir(self.x.dzherelo) else [self.x.dzherelo]
    def znimok(self):
        o = []
        for f in self.fajly():
            try: s = os.stat(f); o.append((s.st_mtime_ns, s.st_size))
            except OSError: o.append(None)
        return o
    def daty(self, zhyvi):
        v = self.versiia
        if self.kesh.get(zhyvi, (0,))[0] != v:
            try: self.kesh[zhyvi] = (v, dani(self.x.dzherelo, self.x.korin, self.x.nazva, zhyvi)); self.pomylka = ''
            except (Exception, SystemExit) as e:   # реєстр саме переписують або в ньому помилка: лишаємо останній добрий стан
                self.pomylka = str(e) or type(e).__name__
                if zhyvi not in self.kesh: raise ValueError(self.pomylka)
        return {**self.kesh[zhyvi][1], 'pomylka': self.pomylka}
    def stezhyty(self):
        while True:
            time.sleep(.6); z = self.znimok()
            if z != self.vidbytok:
                time.sleep(.25)
                self.vidbytok = self.znimok()
                with self.zminy: self.versiia += 1; self.zminy.notify_all()
            if self.vikon: self.ostannie = time.time()
            elif time.time() - self.ostannie > self.x.tykho: print('Вікно закрите давно, вимикаюся.', flush=True); os._exit(0)


def obrobnyk(Z):
    class O(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *a): pass
        def vidp(self, kod, typ, tilo, **zah):
            self.send_response(kod); self.send_header('Content-Type', typ); self.send_header('Content-Length', str(len(tilo)))
            for k, v in {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Frame-Options': 'DENY', 'Cross-Origin-Resource-Policy': 'same-origin', **{k.replace('_', '-'): v for k, v in zah.items()}}.items(): self.send_header(k, v)
            self.end_headers(); self.wfile.write(tilo)
        def nema(self, kod=404, t='Немає такої сторінки'): self.vidp(kod, 'text/plain; charset=utf-8', t.encode())
        def do_GET(self):
            # лише власне вікно: чужий сайт не дістанеться сюди ні напряму, ні через підмінений домен
            port = self.server.server_address[1]
            if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}') or self.headers.get('Sec-Fetch-Site', 'none') not in ('none', 'same-origin'): return self.nema(403, 'Лише для цього комп\'ютера')
            u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query); zhyvi = q.get('zhyvi', ['1'])[0] != '0'
            try:
                if u.path == '/':
                    n = secrets.token_urlsafe(16)
                    return self.vidp(200, 'text/html; charset=utf-8', storinka(None, n).encode(), Content_Security_Policy=f"default-src 'none'; script-src 'nonce-{n}'; style-src 'unsafe-inline'; img-src 'self' data: blob:; font-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
                if u.path == '/khto': return self.vidp(200, 'application/json', json.dumps({'prohrama': '200-hradusiv', 'kliuch': Z.kliuch}).encode())
                if u.path == '/dani': return self.vidp(200, 'application/json; charset=utf-8', json.dumps(Z.daty(zhyvi), ensure_ascii=False).encode())
                if u.path == '/fajl':
                    t = storinka(dani(Z.x.dzherelo, Z.x.korin, Z.x.nazva, zhyvi, False)).encode()
                    return self.vidp(200, 'text/html; charset=utf-8', t, Content_Disposition='attachment; filename="derevo.html"')
                if u.path == '/podii': return self.podii()
                m = re.fullmatch(r'/foto/(A-\d+)', u.path)
                if m and os.path.isdir(Z.x.dzherelo):
                    S = Sprava(Z.x.dzherelo); f = fajl(S, m[1]) if m[1] in S.A else None
                    if f: return self.vidp(200, FOTO[f.suffix.lower()], f.read_bytes())
                return self.nema()
            except (BrokenPipeError, ConnectionResetError): pass
            except ValueError as e: self.nema(500, str(e))
        def podii(self):
            self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.send_header('Cache-Control', 'no-store'); self.send_header('Connection', 'close'); self.end_headers(); self.close_connection = True
            Z.vikon += 1; bulo = 0
            try:
                while True:
                    with Z.zminy:
                        if Z.versiia == bulo: Z.zminy.wait(10)
                        v = Z.versiia
                    self.wfile.write((f'data: {v}\n\n' if v != bulo else ': tut\n\n').encode()); self.wfile.flush(); bulo = v
            except OSError: pass
            finally: Z.vikon -= 1
    return O


def vikno(url):
    """Окреме вікно без рядка адреси, якщо є Chrome чи Edge; інакше звичайна вкладка."""
    if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')): return False
    b = viialo.brauzer()
    try:
        if b: subprocess.Popen([b, f'--app={url}', '--window-size=1240,880'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); return True
    except OSError: pass
    return webbrowser.open(url)


def vzhe_ie(port, kliuch):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f'http://127.0.0.1:{port}/khto', timeout=.6) as r: return json.load(r) == {'prohrama': '200-hradusiv', 'kliuch': kliuch}
    except (OSError, ValueError): return False


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('dzherelo', nargs='?', help='тека справи або derevo.json'); a.add_argument('--demo', action='store_true'); a.add_argument('--korin', default='P-0001'); a.add_argument('--nazva')
    a.add_argument('--fail', help='записати один файл і вийти'); a.add_argument('--bez-zhyvykh', action='store_true', help='разом із --fail: прибрати живих з файла')
    a.add_argument('--port', type=int, default=2000); a.add_argument('--bez-vikna', action='store_true', help='не відкривати вікно, лише показати адресу'); a.add_argument('--tykho', type=int, default=TYKHO, help=argparse.SUPPRESS)
    x = a.parse_args()
    if x.demo: x.dzherelo = str(PRYKLAD)
    if not x.dzherelo: a.error('вкажіть теку справи, derevo.json або --demo')
    x.dzherelo = os.path.expanduser(x.dzherelo)
    if not os.path.exists(x.dzherelo) or os.path.isdir(x.dzherelo) and not os.path.exists(os.path.join(x.dzherelo, REIESTRY[0])): sys.exit(f'Тут немає справи: {x.dzherelo}')
    if x.bez_zhyvykh and not os.path.isdir(x.dzherelo): sys.exit('--bez-zhyvykh працює лише з текою справи: у derevo.json не записано, хто живий. Або приберіть живих із файла самі.')
    if x.fail:
        try: D = dani(x.dzherelo, x.korin, x.nazva, not x.bez_zhyvykh, False)
        except ValueError as e: sys.exit(str(e))
        v = Path(x.fail).expanduser(); v.parent.mkdir(parents=True, exist_ok=True); v.write_text(storinka(D), 'utf-8'); print(f'Готово: {x.fail}. Людей {D["liudei"]}, доведено документом {D["dovedeno"]}.')
        if D['zhyvykh']: print('Живих приховано.' if x.bez_zhyvykh else f'Увага: у файлі є живі люди або ті, про кого це невідомо ({D["zhyvykh"]}). Показуєте не лише рідним? Зробіть із --bez-zhyvykh.')
        sys.exit()
    Z = Dzherelo(x)
    try: Z.daty(True)
    except ValueError as e: sys.exit(str(e))
    for p in range(x.port, x.port + 10):
        if vzhe_ie(p, Z.kliuch): u = f'http://127.0.0.1:{p}/'; x.bez_vikna or vikno(u); print('Живе дерево вже працює:', u); sys.exit()
    for p in [*range(x.port, x.port + 10), 0]:
        try: srv = Server(('127.0.0.1', p), obrobnyk(Z)); break
        except OSError: pass
    u = f'http://127.0.0.1:{srv.server_address[1]}/'
    threading.Thread(target=Z.stezhyty, daemon=True).start()
    print('Живе дерево:', u, flush=True)
    if not x.bez_vikna and not vikno(u): print('Вікно тут не відкрити. Якщо це хмарна сесія чи телефон, зробіть файл: --fail derevo.html', flush=True)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
