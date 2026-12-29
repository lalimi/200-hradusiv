#!/usr/bin/env python3
"""Читач: дешево шукає прізвища в рукописних книгах (PDF або тека зі сканами).

Слабка й дешева модель Claude Haiku виписує всі прізвища зі сторінок, не знаючи, кого шукають.
Програма порівнює їх з вашим списком і складає звіт зі сторінками, які варто відкрити.
Це сито, а не остаточне читання: кожен збіг перевіряйте очима.

Два способи заплатити за читання:

  --pidpyska  у межах підписки Claude, ключ не потрібен. Програма ріже сторінки й готує завдання,
              Claude роздає їх помічникам «chytach» (зі --shvydko дешевшим), а та сама команда вдруге складає звіт.
  --tak       через Claude API з ключем, пакетом: для цілих книг. Без --tak лише показує ціну.

  python3 chytach.py skany/ --prizvyshcha Петренко Вигаданюк --pidpyska
  python3 chytach.py книга.pdf --storinky 118-129 --prizvyshcha Петренко Вигаданюк [--tak]

Регіон можна підказати моделі англійською: --rehion "Poltava region, Ukraine".
Прізвища пишіть кирилицею чи латинкою: «Ковальський» знайде й «Kowalski».
Для книг РАЦС (один акт на сторінку) додайте --akty. Уже прочитану книгу можна
перевірити на інші прізвища безкоштовно: просто впишіть нові після --prizvyshcha.
"""
import argparse, base64, csv, difflib, hashlib, html, json, math, os, re, sys, time, unicodedata
from pathlib import Path

MODEL = "claude-haiku-5-5"
TSINY = {"claude-haiku-5-5": (0.05, 0.25), "claude-sonnet-5-6": (1.0, 5.0), "claude-opus-5-6": (2.0, 10.0)}   # $ за 1 млн токенів, пакетний режим (Batch API)
MAX_EDGE, MAX_TOKENS = 2576, 4784     # межі зображення для моделі
OUT_GUESS = 1500                      # припущення: токенів відповіді на пів розвороту
BATCH_BYTES = 150_000_000             # межа API — 256 МБ на пакет
SMUHA = 1800                          # ширина смуги для помічника: дрібні скани збільшуються до неї
PO_SKILKY = 3                         # смуг на одного помічника

PROMPT = """This is a scan from a parish or civil register{region} (1780s-1940s), handwritten in Russian (often pre-reform spelling) or Ukrainian. It may be a list of households, a table of entries, or one act on a printed form.

List every person whose SURNAME is written by hand, top to bottom. For each: the surname exactly as written, letter by letter; the given name and patronymic; the role or age if shown (head of household, child, father, mother, deceased, witness, godparent, reporter).
Transcribe the letters you see. Do not replace a surname with a more familiar one and do not guess: set "sure" to false when any letter of the surname is doubtful. Skip people written without a surname. If there is no handwriting, return an empty list and set "legible" to true; if there is handwriting you cannot read, set "legible" to false."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["legible", "people"],
    "properties": {
        "legible": {"type": "boolean"},
        "people": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["surname", "name", "role", "sure"],
            "properties": {"surname": {"type": "string"}, "name": {"type": "string"},
                           "role": {"type": "string"}, "sure": {"type": "boolean"}}}}}}


# ---------- порівняння прізвищ ----------
FOLD = str.maketrans({"ѣ": "е", "ё": "е", "є": "е", "э": "е", "і": "и", "ї": "и", "ы": "и", "й": "и",
                      "ѵ": "и", "ѳ": "ф", "ґ": "г", "ъ": "", "ь": "", "’": "", "'": "", "ʼ": "", "-": ""})
KYR = re.compile(r"[а-яёіїєґѣѳѵ]", re.I)
DVIINYKY = str.maketrans("ABCEHIKMOPTXYaceiopxy", "АВСЕНІКМОРТХУасеіорху")   # латинські літери, що випадково стоять у кириличному слові
SKLADY = [("schtsch", "щ"), ("shch", "щ"), ("szcz", "щ"), ("tsch", "ч"), ("sch", "ш"), ("sz", "ш"), ("cz", "ч"), ("ch", "х"), ("kh", "х"), ("zh", "ж"), ("sh", "ш"),
          ("rz", "р"), ("tz", "ц"), ("ts", "ц"), ("ph", "ф"), ("th", "т"), ("ck", "к"), ("ja", "я"), ("je", "е"), ("ju", "ю"), ("jo", "о"), ("ji", "и"), ("ya", "я"), ("yu", "ю"), ("ia", "я"), ("ie", "е"), ("iu", "ю"), ("io", "о")]
LAT = {**dict(zip("abcdefghijklmnopqrstuvwyz", "абцдефггииклмнопкрстуввиз")), "x": "кс", "ł": "л", "ż": "ж", "ž": "ж", "č": "ч", "š": "ш", "ş": "ш", "ș": "ш", "ţ": "ц", "ț": "ц", "ä": "е", "ö": "е", "ü": "и", "ß": "с"}

def z_latynky(s):
    """Польський чи латинський запис кирилицею «на слух»: Dąbrowski -> домбровски."""
    s = re.sub("ą(?=[bp])", "om", re.sub("ę(?=[bp])", "em", s)).replace("ą", "on").replace("ę", "en")
    for a, b in SKLADY: s = s.replace(a, b)
    return "".join(LAT.get(c) or LAT.get(unicodedata.normalize("NFD", c)[0], c) for c in s)

def fold(s):
    """Зводить старий і новий, російський, український і польський правопис до однієї форми."""
    s = unicodedata.normalize("NFC", s).replace("(?)", "")
    s = s.translate(DVIINYKY).lower() if KYR.search(s) else z_latynky(s.lower())
    s = re.sub(r"[^а-яёіїєґѣѳѵъь'’ʼ-]", "", s).translate(FOLD).replace("о", "а")
    return re.sub(r"(ск|цк|зк)(ии|ая|аи|ую|ага|аму|и|а)$", r"\1", re.sub(r"(ав|ев|ин)(а|аи|у)$", r"\1", s))

def similar(a, b):
    a, b = fold(a), fold(b)
    if a == b: return 1.0 if a else 0.0      # «Ус» чи «Юр» теж прізвища
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if len(a) > 2 and len(b) > 2 else 0.0

def best(surname, targets):
    """Найближче шукане прізвище; подвійне «Попивъ-Кумъ» перевіряє і по частинах."""
    parts = [surname] + [p for p in re.split(r"[-\s/]+", surname) if len(p) > 2]
    return max(((similar(p, t), t) for p in parts for t in targets), default=(0.0, ""))


# ---------- сторінки ----------
def pages_arg(text, total):
    if not text: return list(range(1, total + 1))
    out = []
    for part in text.replace(" ", "").split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    bad = [p for p in out if not 1 <= p <= total]
    if bad: sys.exit(f"У файлі {total} сторінок, а запитано {bad[0]}.")
    return sorted(set(out))

def tokens(w, h): return math.ceil(w / 28) * math.ceil(h / 28)

def shrink(im):
    from PIL import Image
    w, h = im.size
    k = min(1.0, MAX_EDGE / max(w, h))
    while tokens(round(w * k), round(h * k)) > MAX_TOKENS: k *= 0.99
    return im if k == 1.0 else im.resize((round(w * k), round(h * k)), Image.LANCZOS)

SKANY = (".jpg", ".jpeg", ".jfif", ".png", ".webp", ".tif", ".tiff", ".bmp")
def images(src):
    """Скани в теці чи окремі картинки, у природному порядку назв."""
    F = [f for f in (src.iterdir() if src.is_dir() else [src]) if f.suffix.lower() in SKANY and not f.name.startswith(".") and f.is_file()]
    return sorted(F, key=lambda f: [int(x) if x.isdecimal() else x for x in re.split(r"([0-9]+)", f.name)])

def pidpys(f):
    """Відбиток вмісту: файл лишається собою, хоч би як його перейменували чи доклали поруч нові."""
    h = hashlib.sha256()
    with open(f, "rb") as d:
        for k in iter(lambda: d.read(1 << 20), b""): h.update(k)
    return h.hexdigest()[:16]

def sira(im):
    """Сіра картинка так, як її бачить людина: з поворотом із телефона, без прозорості, 16 біт зведено до 8."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(im)
    if im.mode.startswith("I"): im = im.convert("I").point(lambda v: v / 256)
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA"); im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    return im.convert("L")

def load(src, n, scans):
    from PIL import Image
    if scans:
        with Image.open(scans[n - 1]) as im:
            if getattr(im, "n_frames", 1) > 1: raise ValueError(f"у ньому {im.n_frames} сторінок. Збережіть його як PDF або окремими картинками")
            return sira(im)
    import pymupdf
    page = load.doc[n - 1]
    zoom = min(5000 / max(page.rect.width, page.rect.height), 6)
    # скільки точок скана припадає на одиницю сторінки; скан у PDF буває порізаний на шматки
    native = max((max(i["width"], i["height"]) / max(1, i["bbox"][2] - i["bbox"][0], i["bbox"][3] - i["bbox"][1]) for i in page.get_image_info()), default=2)
    z = max(.1, min(zoom, native)); pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)

def zapysaty(f, d):
    """Спершу поруч, потім на місце: обірваний запис не зіпсує вже оплаченого."""
    t = f.with_name(f.name + ".tmp"); t.write_text(json.dumps(d, ensure_ascii=False), "utf-8"); os.replace(t, f)

def prochytaty(f):
    if not f.exists(): return None
    try: return json.loads(f.read_text("utf-8"))
    except ValueError: sys.exit(f"Файл {f} зіпсовано. Перейменуйте його й запустіть ще раз: сторінки доведеться прочитати знову.")

def prepare(src, pages, scans, folder, whole, tiles):
    """Зберігає сторінки як JPEG; розворот розрізає на дві половини з нахлестом (крім --akty).
    Для помічників ще ріже на смуги з нахлестом і збільшує: цілу сторінку слабка модель читає помітно гірше.
    pages: [(номер у звіті, номер у книзі, відбиток файла)]. Уже нарізане вдруге не ріже. Повертає частини й те, що не відкрилося."""
    from PIL import Image
    parts, zli, kf = [], {}, folder / "narizka.json"; kesh = json.loads(kf.read_text("utf-8")) if kf.exists() else {}
    for n, k_knyzi, vid in pages:
        kliuch = f"{vid} {int(whole)} {int(tiles)} {SMUHA} {MAX_EDGE} {MAX_TOKENS}"; bulo = kesh.get(str(n), ["", []])
        if bulo[0] == kliuch and all((folder / f"{c}.jpg").is_file() for c in bulo[1]):
            for c in bulo[1]:
                with Image.open(folder / f"{c}.jpg") as im: parts.append((c, folder / f"{c}.jpg", tokens(*im.size)))
            continue
        try: im = load(src, k_knyzi, scans)
        except Exception as e: zli[f"s{n:04d}a"] = f"файл не відкрився: {e}"; continue
        (w, h), cids = im.size, []
        halves = {"l": im.crop((0, 0, int(w * .53), h)), "p": im.crop((int(w * .47), 0, w, h))} if w > h * 1.1 and not whole else {"a": im}
        for side, part in halves.items():
            pw, ph = part.size
            k = max(1, min(6, round(ph / pw * 2))) if tiles else 1; step = ph / k
            rows = {str(i + 1): part.crop((0, int(max(0, step * (i - .12))), pw, int(min(ph, step * (i + 1.12))))) for i in range(k)} if k > 1 else {"": part}
            for row, t in rows.items():
                cid = f"s{n:04d}{side}{row}"; f = folder / f"{cid}.jpg"
                if tiles: z = min(SMUHA / t.width, 2.5); t = t.resize((max(1, round(t.width * z)), max(1, round(t.height * z))))
                t = shrink(t); t.save(f, quality=88)
                parts.append((cid, f, tokens(*t.size))); cids.append(cid)
        kesh[str(n)] = [kliuch, cids]; zapysaty(kf, kesh)
    return parts, zli

def nomery(out, scans):
    """Кожен скан має сталий номер за вмістом. Інакше докладений у теку файл зсував би решту, і відповіді діставалися б чужим сторінкам.
    Номери спільні для всіх способів читання, бо картинки в них теж спільні. Повертає [(номер, відбиток)] і {номер: назва файла}."""
    nf = out / "skany.json"; bulo = prochytaty(nf); F = bulo or {}
    vid = {f: pidpys(f) for f in scans}; cherha = scans; stany = [] if F else list(out.glob("stan*.json"))
    zaniati = [rozibraty(c)[0] for s in map(prochytaty, stany) for c in [*s["read"], *s["sent"]] if CID.fullmatch(c)]
    if zaniati:      # справа з версії 2.2: старі файли тримають старі номери, новіші стають у кінець
        zaniati += [int(m[1]) for m in (re.match(r"s(\d+)[lpa]", f.name) for f in (out / "storinky").glob("s*.jpg")) if m]
        koly = max(s.stat().st_mtime for s in stany); novi = [f for f in scans if f.stat().st_mtime > koly]
        # новими вважаємо лише стільки файлів, скільки їх справді додалося; скопійована чи перезбережена тека лишає старий порядок
        stari = [f for f in scans if f not in novi] if len(novi) <= len(scans) - max(zaniati) else scans; cherha = stari + [f for f in scans if f not in stari]
        zaniati = [n for n in zaniati if n > len(stari)]
        for n, f in enumerate(stari, 1): F.setdefault(vid[f], [n, f.name])
    dali = max([0, *zaniati, *(n for n, _ in F.values())])
    for f in cherha:
        if vid[f] not in F: dali += 1; F[vid[f]] = [dali, f.name]
        F[vid[f]][1] = f.name
    zapysaty(nf, F)
    return [(F[vid[f]][0], vid[f]) for f in scans], {str(n): f for n, f in F.values()}


# ---------- помічники у межах підписки ----------
def tasks(out, parts, state, region, times):
    """Пише завдання для помічників. Шуканих прізвищ там немає навмисно: інакше модель «побачить» саме їх."""
    zav, vid = out / "zavdannia", out / "vidpovidi"; zav.mkdir(exist_ok=True); vid.mkdir(exist_ok=True)
    for f in zav.glob("*.json"): f.unlink()
    todo = [(f"{c}{'' if t == 1 else f'.{t}'}", p) for t in range(1, times + 1) for c, p, _ in parts]
    todo = [x for x in todo if x[0] not in state["read"]]; files = []; region = region or "unknown, former Russian Empire or USSR"
    for k in range(0, len(todo), PO_SKILKY):
        f = zav / f"{k // PO_SKILKY + 1:03d}.json"; files.append(f)
        f.write_text(json.dumps({"region": region, "pages": [{"image": str(p.resolve()), "answer": str((vid / f"{c}.json").resolve())} for c, p in todo[k:k + PO_SKILKY]]}, ensure_ascii=False, indent=1), "utf-8")
    return files

def answers(out, state):
    """Забирає відповіді помічників; зіпсовані лишає в черзі."""
    for f in sorted((out / "vidpovidi").glob("s*.json")):
        if not CID.fullmatch(f.stem): continue      # копія на зразок «s0001a1 (1).json»
        try:
            d = json.loads(f.read_text("utf-8-sig"))
            tak = lambda v: v is True or str(v).strip().lower() in ("true", "1", "yes")
            d = {"legible": tak(d["legible"]), "people": [{"surname": str(p["surname"] or ""), "name": str(p.get("name") or ""), "role": str(p.get("role") or ""), "sure": tak(p.get("sure"))} for p in d["people"]]}
        except (ValueError, KeyError, TypeError, AttributeError) as e: state["failed"][f.stem] = f"відповідь зіпсована: {e}"; continue
        state["read"][f.stem] = d; state["failed"].pop(f.stem, None)


# ---------- робота з API ----------
def client():
    import anthropic
    return anthropic.Anthropic()

def send(cl, parts, state):
    """Надсилає ще не надіслані половини; номери пакетів зберігає, щоб не платити двічі."""
    todo = [p for p in parts if p[0] not in state["sent"]]
    group, size = [], 0
    def flush():
        nonlocal group, size
        if not group: return
        b = cl.messages.batches.create(requests=[r for _, r in group])
        state["batches"].append(b.id); state["sent"] += [i for i, _ in group]; state["save"]()
        print(f"Надіслано {len(group)} зображень, пакет {b.id}")
        group, size = [], 0
    for cid, f, _ in todo:
        data = base64.standard_b64encode(f.read_bytes()).decode()
        if size + len(data) > BATCH_BYTES: flush()
        group.append((cid, {"custom_id": cid, "params": {
            "model": state["model"], "max_tokens": 8000,
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
                {"type": "text", "text": state["prompt"]}]}]}}))
        size += len(data)
    flush()

def collect(cl, state, wait):
    def zniaty(cid): state["sent"] = [c for c in state["sent"] if c != cid]
    for bid in state["batches"]:
        if bid in state["done"]: continue
        while True:
            b = cl.messages.batches.retrieve(bid)
            if b.processing_status == "ended": break
            print(f"Читає… лишилося {b.request_counts.processing}. Можна закрити й запустити пізніше тією ж командою.")
            time.sleep(wait)
        for r in list(cl.messages.batches.results(bid)):      # спершу весь пакет, потім зміни: обрив зв'язку не призведе до другої оплати
            if r.result.type != "succeeded":      # за такі не платять, можна надіслати ще раз
                state["failed"][r.custom_id] = r.result.type; zniaty(r.custom_id); continue
            m = r.result.message
            state["usage"][0] += m.usage.input_tokens; state["usage"][1] += m.usage.output_tokens
            text = next((x.text for x in reversed(m.content) if x.type == "text"), "")
            try:
                if m.stop_reason != "end_turn": raise ValueError(m.stop_reason)
                state["read"][r.custom_id] = json.loads(text); state["failed"].pop(r.custom_id, None)
            except ValueError as e:
                state["failed"][r.custom_id] = str(e); zniaty(r.custom_id)
        state["done"].append(bid); state["save"]()


# ---------- звіт ----------
CID = re.compile(r"s(\d+)([lpa])(\d*)(?:\.(\d+))?")
SIDE = {"l": "ліва половина", "p": "права половина", "a": ""}
def rozibraty(cid):
    """s0012l3.2 -> (12, "l", 3, 2): сторінка, половина, смуга (0, якщо не різали), котре читання."""
    m = CID.fullmatch(cid)
    return int(m[1]), m[2], int(m[3] or 0), int(m[4] or 1)

def where(cid):
    _, s, k, _ = rozibraty(cid); return ", ".join(x for x in (SIDE[s], f"смуга {k} згори" if k else "") if x)

def imena_skhozhi(a, b):
    """Те саме ім'я в іншому читанні. Без імені не вгадуємо: краще зайва картка, ніж загублена родина."""
    A, B = a.split(), b.split()
    return bool(A and B) and similar(A[0], B[0]) >= .85 and similar("".join(A), "".join(B)) >= .75      # Степанъ і Степанида це двоє людей

def kartky(rows):
    """Збіги, зібрані в картки: одна картка на одне зображення, у ній усі люди зі схожим прізвищем.
    Другого читання й нахлесту смуг не дублює, але ніколи не ховає іншої родини на тій самій сторінці.
    rows: (зображення, прізвище, ім'я, хто, впевнено, схоже на, схожість, місце на смузі від 0 до 1)."""
    K = {}
    for r in rows:
        if not r[5]: continue
        n, s, k, chyt = rozibraty(r[0]); L = K.setdefault((n, s, k, r[5]), [])
        # те саме зображення, інше читання: той самий запис
        z = next((z for z in L if chyt not in z["chyt"] and imena_skhozhi(z["r"][2], r[2])), None)
        if z:
            z["chyt"].add(chyt); z["inshi"].add(r[1:3])
            if r[6] > z["r"][6]: z["r"] = r
        else: L.append({"r": r, "chyt": {chyt}, "inshi": {r[1:3]}, "shche": []})
    for (n, s, k, t) in sorted(K):      # запис на межі видно в обох сусідніх смугах
        nyz = K.get((n, s, k + 1, t))
        if not k or not nyz: continue
        for z in K[n, s, k, t]:
            d = next((d for d in nyz if z["r"][7] >= .5 and d["r"][7] <= .5 and imena_skhozhi(z["r"][2], d["r"][2]) and similar(z["r"][1], d["r"][1]) >= .75), None)
            if d: nyz.remove(d); z["shche"].append(d["r"][0].split(".")[0]); z["inshi"] |= d["inshi"]
    out = [(k, sorted(L, key=lambda z: -z["r"][6])) for k, L in K.items() if L]
    return sorted(out, key=lambda x: (-x[1][0]["r"][6], x[0]))

def report(out, book, targets, state, limit, names, zli=()):
    rows, unread, e = [], [], html.escape
    for cid, d in sorted(state["read"].items(), key=lambda x: rozibraty(x[0])):
        if not d["legible"]: unread.append(cid)
        L = d["people"]
        for i, p in enumerate(L):
            s, t = best(p["surname"], targets)
            rows.append((cid, p["surname"], p["name"], p["role"], p["sure"], t if s >= limit else "", round(s, 2), i / (len(L) - 1) if len(L) > 1 else .5))
    def page(cid):
        n = rozibraty(cid)[0]; return (names.get(str(n)) or f"стор. {n}") + (f", {where(cid)}" if where(cid) else "")
    try:
        with open(out / "usi-prizvyshcha.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f); w.writerow(["сторінка", "прізвище", "ім'я", "хто", "впевнено", "схоже на", "схожість"])
            w.writerows([(page(r[0]), *r[1:4], "так" if r[4] else "ні", *r[5:7]) for r in rows])
    except PermissionError: print("usi-prizvyshcha.csv не оновлено: закрийте його в Excel і запустіть ще раз.")
    hits = kartky(rows); zapysiv = sum(len(L) for _, L in hits); zli = {**state["failed"], **dict(zli)}
    bad = "".join(f"<li>{e(page(c))}: {e(why)}</li>" for c, why in
                  [(c, "рукопис не прочитано") for c in unread] + sorted((c, w if w.startswith("файл") else f"помилка ({w})") for c, w in zli.items()))
    cards = ""
    for _, L in hits:
        cid = L[0]["r"][0].split(".")[0]; img = f"storinky/{cid}.jpg"
        cards += f'<section><h2>{e(L[0]["r"][1])} <small>схоже на {e(L[0]["r"][5])}, {round(L[0]["r"][6]*100)}%{f", записів тут: {len(L)}" if len(L) > 1 else ""}</small></h2><p>{e(page(cid))}</p><ul>'
        for z in L:
            r = z["r"]; other = sorted({" ".join(x if fold(x[1].replace(" ", "")) != fold(r[2].replace(" ", "")) else x[:1]).strip() for x in z["inshi"]} - {r[1]})
            cards += (f'<li>{" · ".join(e(v) for v in (r[1], r[2], r[3]) if v)}{"" if r[4] else " · читання непевне"}{" · ще прочитано як " + e(", ".join(other)) if other else ""}'
                      + "".join(f' · <a href="storinky/{c}.jpg">схожий запис є ще тут: {e(where(c))}</a>' for c in z["shche"]) + "</li>")
        cards += f'</ul><a href="{img}"><img loading="lazy" src="{img}" alt=""></a></section>'
    tsina = TSINY.get(state.get("model") or MODEL); cost = (state["usage"][0] * tsina[0] + state["usage"][1] * tsina[1]) / 1e6 if tsina else 0
    (out / "zvit.html").write_text(f"""<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Звіт читача</title><style>body{{font:16px/1.5 system-ui;max-width:900px;margin:24px auto;padding:0 16px;color:#222;background:#fff}}
section{{border-top:1px solid #ccc;padding:12px 0}}h2{{margin:0;font-size:20px}}small{{font-weight:400;color:#666}}p{{margin:4px 0}}ul{{margin:4px 0 10px;padding-left:20px}}img{{max-width:100%}}</style>
<h1>{e(book)}</h1><p>Шукали: {e(", ".join(targets))}. Прочитано зображень: {len(state["read"])}, прізвищ: {len(rows)}, збігів: {zapysiv}.{f" Витрачено ≈ ${cost:.2f}." if cost else ""}</p>
<p>Збіг — це підказка: відкрийте сторінку й перевірте очима. Якщо збігів немає, це ще не доказ, що родини в книзі немає.</p>
{"<h2>Переглянути очима</h2><ul>" + bad + "</ul>" if bad else ""}{cards or "<p><b>Збігів немає.</b></p>"}</html>""", encoding="utf-8")
    vytraty = f"Витрачено ≈ ${cost:.2f}" if cost else ""
    print(f"Збігів: {zapysiv}; не прочитано: {len(unread) + len(zli)}. {vytraty}\nЗвіт: {out / 'zvit.html'}")
    R = [z["r"] for _, L in hits for z in L]
    for r in R[:20]: print(f"  {page(r[0])}: {r[1]} {r[2]} (схоже на {r[5]}, {round(r[6]*100)}%)")
    if len(R) > 20: print(f"  … ще {len(R) - 20}, усі у звіті")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("knyha", help="PDF, тека зі сканами або одна картинка"); a.add_argument("--storinky", help="напр. 118-129 або 5,7,10-20; без цього вся книга")
    a.add_argument("--prizvyshcha", nargs="+", required=True)
    a.add_argument("--akty", action="store_true", help="книга РАЦС: один акт на сторінку, не розрізати")
    a.add_argument("--rehion", default="", help="губернія чи область англійською, підказка для моделі")
    a.add_argument("--skhozhist", type=float, default=0.65, help="поріг схожості 0–1; менше = більше підказок")
    a.add_argument("--pidpyska", action="store_true", help="читати помічниками Claude у межах підписки, без ключа")
    a.add_argument("--chytan", type=int, choices=(1, 2, 3), help="лише для --pidpyska: скільки незалежних читань кожної смуги, типово 1, зі --shvydko 2")
    a.add_argument("--shvydko", action="store_true", help="лише для --pidpyska: дешевий помічник, для великих стосів; пропускає більше")
    a.add_argument("--tak", action="store_true", help="надіслати через API й заплатити")
    a.add_argument("--model", default=MODEL, help=f"лише для --tak: яка модель читає, типово {MODEL}; уважніша й дорожча claude-sonnet-5-6")
    a.add_argument("--pauza", type=int, default=60, help=argparse.SUPPRESS)
    o = a.parse_args()
    o.chytan = o.chytan or (2 if o.shvydko else 1); pomichnyk = "chytach-shvydkyi" if o.shvydko else "chytach"
    if o.pidpyska and o.tak: a.error("--pidpyska і --tak разом не бувають: оберіть щось одне")
    if o.pidpyska and o.model != MODEL: a.error("--model діє лише разом із --tak; у межах підписки модель задає помічник: звичайний або --shvydko")
    if not re.fullmatch(r"[\w.:@-]+", o.model): a.error("--model: назва моделі без пробілів, наприклад claude-sonnet-5-6")
    src = Path(o.knyha).expanduser()
    if not src.exists(): sys.exit(f"Немає {src}")
    pdf = src.suffix.lower() == ".pdf" and src.is_file(); scans = [] if pdf else images(src)
    if not pdf and not scans: sys.exit(f"Тут немає сканів: {src}. Підходять PDF і картинки {', '.join(x[1:] for x in SKANY)}. Фото HEIC з айфона спершу збережіть як JPG.")
    try:
        import PIL
        if pdf: import pymupdf; load.doc = pymupdf.open(src)
    except ImportError as e: sys.exit(f"Бракує бібліотеки: pip install pillow{' pymupdf' if pdf else ''} ({e})")
    except Exception as e: sys.exit(f"Не вдалося відкрити {src}: {e}")
    if pdf and load.doc.needs_pass: sys.exit("PDF захищено паролем. Збережіть копію без пароля.")
    total = load.doc.page_count if pdf else len(scans)
    base = (src.resolve() if src.is_dir() else src.with_suffix("")).name[:60]; vid = pidpys(src) if pdf else ""; khv = f"-chytach{'-shvydko' if o.shvydko else ''}"
    out = src.resolve().parent / (base + khv)
    # тека з такою назвою вже належить іншій книзі: не змішувати
    if any((s.get("knyha", vid) != vid if pdf else "knyha" in s) for s in map(prochytaty, out.glob("stan*.json"))) or (pdf and (out / "skany.json").exists()):
        out = out.with_name(f"{base}-{vid[:6] or 'skany'}{khv}"); print(f"Поруч є тека іншої книги з такою назвою, тому ця читається окремо: {out.name}")
    img = out / "storinky"; img.mkdir(parents=True, exist_ok=True)
    sf = out / ("stan-pidpyska.json" if o.pidpyska else "stan.json" if o.model == MODEL else f"stan-{re.sub('[^A-Za-z0-9.-]', '-', o.model)}.json")
    state = prochytaty(sf) or {"batches": [], "sent": [], "done": [], "read": {}, "failed": {}, "usage": [0, 0]}
    for k in ("read", "failed"): state[k] = {c: v for c, v in state[k].items() if CID.fullmatch(c)}
    ob = pages_arg(o.storinky, total)
    if pdf: state["knyha"] = vid; pages = [(n, n, vid) for n in ob]; names = {}
    else:
        N, names = nomery(out, scans); pages = list({N[n - 1][0]: (N[n - 1][0], n, N[n - 1][1]) for n in ob}.values())
    state["model"] = "" if o.pidpyska else o.model
    state["save"] = lambda: zapysaty(sf, {k: v for k, v in state.items() if k not in ("save", "prompt")})
    state["prompt"] = PROMPT.replace("{region}", f" of {o.rehion}" if o.rehion else "")
    state["save"](); parts, zli = prepare(src, pages, scans, img, o.akty, o.pidpyska)
    for c, w in zli.items(): print(f"Пропущено {names.get(str(rozibraty(c)[0])) or 'стор. ' + str(rozibraty(c)[0])}: {w}")
    if o.pidpyska:
        answers(out, state); state["save"](); T = tasks(out, parts, state, o.rehion, o.chytan); vsi = len(parts) * o.chytan
        hotovo = sum(f"{c}{'' if k == 1 else f'.{k}'}" in state["read"] for c, _, _ in parts for k in range(1, o.chytan + 1))
        if T:
            print(f"Сторінок {len(pages)}, смуг {len(parts)}, читань {o.chytan}: готово {hotovo} з {vsi}. Лишилося завдань: {len(T)}, на кожне один помічник «200-hradusiv:{pomichnyk}», якому дати лише шлях:")
            for t in T: print(" ", t)
            print("Прізвищ, які шукаємо, помічникам не казати. Потім запустити цю саму команду ще раз.")
        if state["read"]: report(out, base, o.prizvyshcha, state, o.skhozhist, names, zli)
        return
    new = [p for p in parts if p[0] not in state["sent"]]; tsina = TSINY.get(o.model)
    if tsina: cost = sum((t + 700) * tsina[0] + OUT_GUESS * tsina[1] for _, _, t in new) / 1e6; skilky = f"Орієнтовна ціна: ${cost:.3f}"
    else: skilky = f"Ціни моделі {o.model} програма не знає: це приблизно {sum(t + 700 for _, _, t in new)} токенів на вхід і {OUT_GUESS * len(new)} на вихід, ціну подивіться на platform.claude.com"
    print(f"Сторінок: {len(pages)}, нових зображень: {len(new)}. {skilky}")
    if new and not o.tak:
        print("Нічого не надіслано. Щоб прочитати ці сторінки, додайте --tak")
        if not state["read"]: return
    elif new or any(b not in state["done"] for b in state["batches"]):
        try: cl = client()
        except ImportError: sys.exit("Бракує бібліотеки: pip install anthropic")
        try: send(cl, parts, state); collect(cl, state, o.pauza)
        except KeyboardInterrupt: sys.exit("Зупинено. Надіслане не пропаде: запустіть ту саму команду пізніше.")
        except Exception as e:
            sys.exit(f"Claude API не прийняв запит: {type(e).__name__}: {e}\nПеревірте ключ ANTHROPIC_API_KEY, гроші на рахунку й назву моделі. Уже надіслане не пропаде: запустіть ту саму команду ще раз.")
    report(out, base, o.prizvyshcha, state, o.skhozhist, names, zli)

if __name__ == "__main__":
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    main()
