#!/usr/bin/env python3
"""Родинне дерево віялом на 200 градусів: з файла JSON робить готову сторінку HTML (і PNG, якщо є Chrome).

  python3 viialo.py derevo.json                 -> derevo.html
  python3 viialo.py derevo.json --png           -> derevo.html і derevo.png
  python3 viialo.py --zrazok > derevo.json      порожній зразок

Нумерація людей (як у генеалогів): 1 це людина в центрі, тато людини N має номер 2N, мама 2N+1.
  1 я · 2 тато · 3 мама · 4 і 5 батьки тата · 6 і 7 батьки мами · 8 тато людини 4 …

Поля людини: surname, given, notes (до двох коротких рядків), evidence:
  "document"    документ називає цю людину батьком чи мамою  -> клітинка залита
  "oral"        відомо зі слів родини                        -> пунктир
  "patronymic"  ім'я видно лише з по батькові дитини         -> крапки
marriages: номери чоловіків, чий шлюб із їхньою дружиною названо в документі."""
import argparse, base64, json, os, shutil, subprocess, sys, tempfile
from html import escape as h
from math import cos, degrees, radians as rad, sin
from pathlib import Path

SPAN = 200
R = [(0, 104), (112, 248), (256, 402), (410, 574), (582, 764), (772, 942), (950, 1130)]
SIZE = {'k': (17, 24), 's': (23, 28), 'g': (21, 26), 'e': (17, 22)}
HERE = os.path.dirname(os.path.abspath(__file__))
STAN = {'document': 'doc', 'oral': 'oral', 'patronymic': 'pat'}
ZRAZOK = {"title": "Родовід Марка", "subtitle": "Стан на січень 2027. Прізвища й села вигадані.",
          "people": {"1": {"given": "Марко"}, "2": {"surname": "Вигаданський", "given": "Олег Матвійович", "notes": ["нар. 1970"], "evidence": "document"},
                     "3": {"surname": "Небувала", "given": "Ірина Степанівна", "evidence": "oral"}}, "marriages": [2]}


def hen(n): return n.bit_length() - 1


def rid(n):
    g = hen(n)
    if g == 0: return ''
    if g == 1: return ('тато', 'мама')[n % 2]
    return 'пра' * (g - 2) + ('дідусь', 'бабуся')[n % 2] if g == 2 else 'пра' * (g - 2) + ('дід', 'бабуся')[n % 2]


def kolir(n):
    g = hen(n)
    return 'r' if g < 2 else 'abcd'[(n >> (g - 2)) - 4]


def shyr(t, fs, tov): return len(t) * fs * (.61 if tov else .56)


def riadky(n, p, w, maks):
    """Рядки клітинки під доступну ширину w і висоту maks."""
    L = [('k', rid(n))] if hen(n) < 5 else []
    if p.get('surname'): L.append(('s', p['surname']))
    g = p.get('given', '').strip()
    if g and shyr(g, 21, 0) > w and ' ' in g:
        a, b = g.split(' ', 1); L += [('g', a), ('g', b)]
    elif g: L.append(('g', g))
    if not p.get('surname') and not g: L.append(('g', 'ім\'я невідоме'))
    for e in p.get('notes', [])[:2]:
        if shyr(e, 17, 0) > w * 1.1 and ' ' in e:
            c = e.split(); k = min(range(1, len(c)), key=lambda i: abs(len(' '.join(c[:i])) - len(' '.join(c[i:]))))
            L += [('e', ' '.join(c[:k])), ('e', ' '.join(c[k:]))]
        else: L.append(('e', e))
    while sum(SIZE[c][1] for c, _ in L) > maks:
        i = next((i for i in range(len(L) - 1, -1, -1) if L[i][0] == 'e'), None)
        if i is None: i = 0 if L[0][0] == 'k' else None
        if i is None: break
        L.pop(i)
    return L


def P(r, a): a = rad(a); return f'{r * sin(a):.1f} {-r * cos(a):.1f}'


def sektor(r0, r1, a, b, g=3.2):
    d0, d1 = degrees(g / r0), degrees(g / r1)
    return f'M{P(r0, a + d0)}L{P(r1, a + d1)}A{r1} {r1} 0 0 1 {P(r1, b - d1)}L{P(r0, b - d0)}A{r0} {r0} 0 0 0 {P(r0, a + d0)}Z'


def misce(n):
    g = hen(n); w = SPAN / 2 ** g; k = n - 2 ** g; a = -SPAN / 2 + k * w
    return g, a, a + w


def porozhni(L):
    """Порожні клітинки: друге з подружжя і вся решта кілець до прадідів, якщо хоч один прадід уже є."""
    G = max(map(hen, L)); Q = {n ^ 1 for n in L if 0 < hen(n) < 5}
    Q |= {m for n in L if 1 <= hen(n) + 1 <= min(3, G) for m in (2 * n, 2 * n + 1)}
    return sorted(Q - set(L))


def ramka(L):
    """Межі малюнка: без порожнього місця там, де предків ще не знайдено."""
    X = [R[0][1]]; T = [R[0][1]]; B = [R[0][1]]; V = [R[0][1]]
    for m in list(L) + porozhni(L):
        if m == 1: continue
        g, a, b = misce(m); r0, r1 = R[g]
        (V if b <= 0 else X).append(r1 * max(abs(sin(rad(t))) for t in ((a, b) if not a < -90 < b and not a < 90 < b else (90,))))
        T.append(r1 * cos(rad(0 if a <= 0 <= b else min(abs(a), abs(b)))))
        B.append(-min(r * cos(rad(t)) for r in (r0, r1) for t in (a, b)))
    return -max(V) - 8, -max(T) - 8, max(V) + max(X) + 16, max(T) + max(B) + 16


def klityny(D):
    """Частини малюнка окремо: {номер: клітинка}, {номер чоловіка: знак шлюбу}, центр."""
    L = {int(k): v for k, v in D['people'].items()}
    K, Z = {}, {}
    for n in sorted(L):
        if n == 1: continue
        p = L[n]; g, a, b = misce(n); r0, r1 = R[g]; m = (a + b) / 2; st = STAN[p.get('evidence', 'oral')]
        o = []; d = sektor(r0, r1, a, b); full = ' '.join(x for x in (p.get('surname', ''), p.get('given', '')) if x) or 'ім\'я невідоме'
        o.append(f'<g class="fs {kolir(n)} {st}" data-n="{n}"><title>{h(rid(n))}: {h(full)}</title><path class="bg" d="{d}"/><path class="fr" d="{d}"/>')
        duga = rad(b - a) * (r0 + r1) / 2
        if g < 5:
            T = riadky(n, p, duga - 18, r1 - r0 - 12); tot = sum(SIZE[c][1] for c, _ in T); r = (r0 + r1) / 2 + tot / 2
            for j, (c, t) in enumerate(T):
                fs, lh = SIZE[c]; r -= lh; rb = r + lh * .26; half = min((b - a) / 2, 88)
                o.append(f'<path id="t{n}_{j}" class="tp" d="M{P(rb, m - half)}A{rb:.1f} {rb:.1f} 0 0 1 {P(rb, m + half)}"/><text class="f{c}" font-size="{fs}" data-w="{rad(b - a) * rb - 16:.0f}"><textPath href="#t{n}_{j}" startOffset="50%" text-anchor="middle">{h(t)}</textPath></text>')
        else:
            T = riadky(n, p, r1 - r0 - 18, duga - 8); tot = sum(SIZE[c][1] for c, _ in T); y = -tot / 2
            o.append(f'<g transform="translate({P((r0 + r1) / 2, m)}) rotate({m - 90 if m >= 0 else m + 90:.2f})">')
            for c, t in T:
                fs, lh = SIZE[c]; y += lh
                o.append(f'<text class="f{c}" font-size="{fs}" data-w="{r1 - r0 - 16}" text-anchor="middle" y="{y - lh * .27:.1f}">{h(t)}</text>')
            o.append('</g>')
        o.append('</g>'); K[n] = ''.join(o)
    for q in porozhni(L):  # порожня клітинка показує, кого ще шукати
        g, a, b = misce(q); r0, r1 = R[g]; rm = (r0 + r1) / 2 - 6
        K[q] = (f'<g class="fs none" data-n="{q}"><path class="fr" d="{sektor(r0, r1, a, b)}"/><path id="u{q}" class="tp" d="M{P(rm, a)}A{rm} {rm} 0 0 1 {P(rm, b)}"/><text class="fe" font-size="17" data-w="{rad(b - a) * rm - 14:.0f}"><textPath href="#u{q}" startOffset="50%" text-anchor="middle">{("невідомий", "невідома")[q % 2]}</textPath></text></g>')
    for n in D.get('marriages', []):
        n -= n % 2; g, a, b = misce(n); r = R[g][0] + 26; q = rad(b)
        Z[n] = (f'<g class="ring {kolir(n)}" transform="translate({r * sin(q):.1f} {-r * cos(q):.1f}) rotate({b:.2f})"><rect x="-21" y="-14" width="42" height="28" rx="14"/><circle cx="-5.5" r="7.5"/><circle cx="5.5" r="7.5"/></g>')
    kor = (L[1].get('given') or 'Я').split()[0]
    return K, Z, (f'<circle class="root" r="{R[0][1]}"/><text class="rt" y="12" data-w="180" font-size="40" text-anchor="middle">{h(kor)}</text>')


def svg(D):
    L = {int(k): v for k, v in D['people'].items()}
    K, Z, C = klityny(D); kor = (L[1].get('given') or 'Я').split()[0]
    x, y, w, v = ramka(L)
    return f'<svg class="fansvg" style="max-width:{w * 1.15:.0f}px" viewBox="{x:.0f} {y:.0f} {w:.0f} {v:.0f}" role="img" aria-label="Дерево віялом: у центрі {h(kor)}, ліворуч рід тата, праворуч рід мами">{"".join([*K.values(), *Z.values(), C])}</svg>'



def spysok(L):
    G = [('r', 2, 'Батьки'), ('a', 4, 'Рід дідуся по татові'), ('b', 5, 'Рід бабусі по татові'), ('c', 6, 'Рід дідуся по мамі'), ('d', 7, 'Рід бабусі по мамі')]
    out = []
    for c, _, t in G:
        N = [n for n in sorted(L) if n > 1 and kolir(n) == c]
        if not N: continue
        li = ''.join(f'<li class="{STAN[L[n].get("evidence", "oral")]}"><i>{rid(n)}</i>{h(" ".join(x for x in (L[n].get("surname", ""), L[n].get("given", "")) if x) or NEVIDOMO)}' + (f'<small>{h(", ".join(e.strip(" ,;") for e in L[n]["notes"]))}</small>' if L[n].get('notes') else '') + '</li>' for n in N)
        out.append(f'<section class="{c}"><h3>{t}</h3><ol>{li}</ol></section>')
    return f'<h2>Хто є хто</h2><div class="who">{"".join(out)}</div>' if out else ''


# кольори й клітинки спільні з живим вікном (zhyve.py)
KOLORY = ''':root{--bg:#f1f4f7;--card:#fff;--ink:#18202c;--mut:#566173;--rule:#d5dbe3;--a:#1b4fa8;--b:#92306f;--c:#1e6b45;--d:#97490a;--r:#18202c}
@media(prefers-color-scheme:dark){:root{--bg:#11161d;--card:#1b222c;--ink:#edf1f6;--mut:#a5b0bf;--rule:#333d4a;--a:#8fb6ff;--b:#f09bd2;--c:#7fd3a6;--d:#f3b071;--r:#edf1f6}}
.a{--k:var(--a)}.b{--k:var(--b)}.c{--k:var(--c)}.d{--k:var(--d)}.r{--k:var(--r)}'''
NEVIDOMO = "ім'я невідоме"
KLITYNY = '''.bg{fill:var(--card)}.fr{fill:var(--k);fill-opacity:.1;stroke:var(--k);stroke-width:2.4;stroke-dasharray:9 6}.doc .fr{fill-opacity:1;stroke-dasharray:none}.pat .fr{fill-opacity:.03;stroke-dasharray:2 6;stroke-linecap:round}.none .fr{fill:none;stroke:var(--mut);stroke-opacity:.45;stroke-width:1.6;stroke-dasharray:2 6;stroke-linecap:round}
.fs text{fill:var(--ink)}.fs .fk{font-weight:600;fill:var(--k)}.fs text.fs{font-weight:750}.fs .fg{font-weight:500}.fs .fe{fill:var(--mut)}.fs.doc text{fill:var(--card)}.tp{fill:none}.root{fill:var(--ink)}.rt{fill:var(--card);font-weight:800}.ring rect{fill:var(--card);stroke:var(--k);stroke-width:2}.ring circle{fill:none;stroke:var(--k);stroke-width:2.6}'''
CSS = '*{box-sizing:border-box}' + KOLORY + '\n' + KLITYNY + '''
body{margin:0;background:var(--bg);color:var(--ink);font:400 18px/1.5 Golos,system-ui,sans-serif}main{max-width:1440px;margin:auto;padding:44px 28px 72px}h1{font-size:clamp(34px,5vw,56px);line-height:1.05;margin:0 0 12px;font-weight:850;letter-spacing:-.02em}h2{font-size:28px;margin:52px 0 16px}.sub{max-width:44em;margin:0 0 18px;color:var(--mut)}
.key{display:flex;flex-wrap:wrap;gap:10px 28px;font-size:16px;margin:0 0 8px;padding:0;list-style:none}.key li{display:flex;align-items:center;gap:10px}.sw{width:34px;height:22px;border-radius:4px;border:2.4px solid var(--ink);background:var(--ink)}.sw.x{border-style:dashed;background:none}.sw.y{border-style:dotted;background:none}.key svg{width:44px;height:24px;fill:none;stroke:var(--ink);stroke-width:2.6}
.fan{overflow:auto;-webkit-overflow-scrolling:touch;margin-top:10px}.fansvg{display:block;width:100%;height:auto;margin:0 auto;font-family:Golos,system-ui,sans-serif}
.who{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px}.who section{background:var(--card);border-radius:8px;border-top:6px solid var(--k);padding:18px 20px}.who h3{margin:0 0 8px;color:var(--k);font-size:19px}.who ol{list-style:none;padding:0;margin:0}.who li{padding:9px 0 9px 24px;border-top:1px solid var(--rule);position:relative;line-height:1.35}.who li::before{content:"";position:absolute;left:0;top:14px;width:13px;height:13px;border-radius:3px;border:2px dashed var(--k)}.who li.doc::before{background:var(--k);border-style:solid}.who li.pat::before{border-style:dotted}.who i{font-style:normal;color:var(--k);font-weight:650;font-size:14px;display:block}.who small{display:block;color:var(--mut);font-size:14.5px}
.zoom{display:none}@media(max-width:700px){main{padding:28px 18px 56px}.zoom{display:inline-block;font:650 16px Golos,system-ui,sans-serif;color:var(--card);background:var(--ink);border:0;border-radius:8px;padding:12px 18px;margin-top:16px;min-height:44px}.fan.big{max-height:78vh;border:1px solid var(--rule);border-radius:8px}.fan.big .fansvg{width:1500px;max-width:none!important}}
body.png .zoom,body.png .who,body.png h2{display:none}@media print{.zoom{display:none!important}body{background:#fff}main{padding:0}}'''
JS = '''(function(){if(location.hash==='#png')document.body.classList.add('png');function fit(){document.querySelectorAll('.fansvg text[data-w]').forEach(function(t){var w=+t.dataset.w,l=t.getComputedTextLength(),f=+t.getAttribute('font-size');if(l>w)t.setAttribute('font-size',Math.max(9,f*w/l-.2).toFixed(1))})}(document.fonts&&document.fonts.ready?document.fonts.ready:Promise.resolve()).then(fit);
var f=document.querySelector('.fan'),b=document.querySelector('.zoom');function z(x,y){var g=f.classList.toggle('big');b.textContent=g?'Показати все дерево':'Збільшити дерево';if(g){f.scrollLeft=(x==null?.5:x)*f.scrollWidth-f.clientWidth/2;f.scrollTop=(y==null?.5:y)*f.scrollHeight-f.clientHeight/2}}b.onclick=function(){z()};f.addEventListener('click',function(e){if(innerWidth>700||f.classList.contains('big'))return;var r=f.getBoundingClientRect();z((e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height)})})()'''


def shryfty():
    out = ''
    for s, u in (('cyrillic', 'U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116'), ('latin', 'U+0000-00FF,U+2000-206F,U+20AC')):
        f = os.path.join(HERE, '..', 'assets', 'fonts', f'golos-text-{s}-wght-normal.woff2')
        if os.path.exists(f):
            out += f"@font-face{{font-family:Golos;font-weight:400 900;src:url(data:font/woff2;base64,{base64.b64encode(open(f, 'rb').read()).decode()}) format('woff2');unicode-range:{u}}}"
    return out


def perevirka(D):
    pom = []
    if '1' not in D.get('people', {}): sys.exit('Немає людини 1 (центр дерева).')
    for k, p in D['people'].items():
        if not k.isdigit() or int(k) < 1: sys.exit(f'Номер «{k}» не підходить: лише цілі числа від 1.')
        n = int(k)
        if hen(n) >= len(R): sys.exit(f'Людина {n}: віяло показує до {len(R) - 1} поколінь предків. Далеких покажіть окремим деревом.')
        if n > 1 and str(n // 2) not in D['people']: pom.append(f'людина {n} є, а її дитини {n // 2} немає: клітинка висітиме окремо')
        if p.get('evidence', 'oral') not in STAN: sys.exit(f'Людина {n}: evidence має бути document, oral або patronymic.')
    for n in D.get('marriages', []):
        if str(n - n % 2) not in D['people'] or str(n - n % 2 + 1) not in D['people']: pom.append(f'шлюб {n}: у дереві немає обох')
    D['marriages'] = [n for n in D.get('marriages', []) if str(n - n % 2) in D['people'] and str(n - n % 2 + 1) in D['people']]
    return pom


def storinka(D):
    L = {int(k): v for k, v in D['people'].items()}; dok = sum(v.get('evidence') == 'document' for v in L.values())
    t = D.get('title', 'Родинне дерево')
    return f'''<!DOCTYPE html><html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>{h(t)}</title><style>{shryfty()}{CSS}</style></head><body><main><div id="tree"><h1>{h(t)}</h1>{f'<p class="sub">{h(D["subtitle"])}</p>' if D.get("subtitle") else ""}
<ul class="key"><li><span class="sw"></span>батьківство в документі: {dok}</li><li><span class="sw x"></span>зі слів родини</li><li><span class="sw y"></span>ім'я видно лише з по батькові</li>{'<li><svg viewBox="-22 -12 44 24"><circle cx="-6" r="9"/><circle cx="6" r="9"/></svg>шлюб названо в документі</li>' if D.get('marriages') else ''}</ul>
<button class="zoom" type="button">Збільшити дерево</button><div class="fan">{svg(D)}</div></div>{spysok(L)}</main><script>{JS}</script></body></html>'''


def brauzer():
    for x in (os.environ.get('CHROME_PATH'), '/opt/pw-browsers/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', *(os.path.join(os.environ.get(b, ''), v) for b in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA') for v in (r'Google\Chrome\Application\chrome.exe', r'Microsoft\Edge\Application\msedge.exe')), *map(shutil.which, ('google-chrome', 'chromium', 'chromium-browser', 'chrome', 'msedge'))):
        if x and os.path.isfile(x): return x


if __name__ == '__main__':
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('json', nargs='?'); a.add_argument('--out'); a.add_argument('--png', action='store_true'); a.add_argument('--zrazok', action='store_true')
    x = a.parse_args()
    if x.zrazok: print(json.dumps(ZRAZOK, ensure_ascii=False, indent=1)); sys.exit()
    if not x.json: a.error('потрібен файл JSON або --zrazok')
    D = json.load(open(x.json, encoding='utf-8')); pom = perevirka(D)
    out = x.out or os.path.splitext(x.json)[0] + '.html'
    open(out, 'w', encoding='utf-8').write(storinka(D)); print('Готово:', out)
    for p in pom: print('Увага:', p)
    if x.png:
        b = brauzer()
        if not b: sys.exit('PNG не зроблено: не знайдено Chrome. Вкажіть шлях у змінній CHROME_PATH або зробіть знімок екрана.')
        png = os.path.splitext(out)[0] + '.png'
        _, _, w, v = ramka({int(k): 1 for k in D['people']})
        H = int(min(1384, w * 1.15) * v / w) + (275 if len(D.get('subtitle', '')) < 90 else 330)
        if os.path.exists(png): os.remove(png)      # стара картинка не повинна видавати себе за нову
        prof = tempfile.mkdtemp()      # свій профіль: відкритий поруч Chrome не заважає
        try: subprocess.run([b, '--headless', '--no-sandbox', f'--user-data-dir={prof}', '--no-first-run', '--disable-background-networking', '--disable-component-update', '--hide-scrollbars', '--force-device-scale-factor=2', f'--window-size=1440,{H}', '--virtual-time-budget=4000', f'--screenshot={os.path.abspath(png)}', Path(out).resolve().as_uri() + '#png'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.TimeoutExpired): pass
        shutil.rmtree(prof, ignore_errors=True)
        if os.path.exists(png): print('Готово:', png)
        else: sys.exit('PNG не вийшов. Дерево є у файлі HTML: відкрийте його й зробіть знімок екрана або збережіть картинку з живого дерева.')
