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
Для книг РАЦС (один акт на сторінку) додайте --akty. Уже прочитану книгу можна
перевірити на інші прізвища безкоштовно: просто впишіть нові після --prizvyshcha.
"""
import argparse, base64, csv, difflib, html, io, json, math, re, sys, time
from pathlib import Path

MODEL = "claude-haiku-5-5"
PRICE_IN, PRICE_OUT = 0.05, 0.25      # $ за 1 млн токенів, пакетний режим (Batch API)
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

def fold(s):
    """Зводить старий і новий, російський і український правопис до однієї форми."""
    s = re.sub(r"[^а-яёіїєґѣѳѵъь'’ʼ-]", "", s.lower().replace("(?)", ""))
    s = s.translate(FOLD).replace("о", "а")
    return re.sub(r"(ск|цк)(ии|ая|ои|а)$", r"\1", re.sub(r"(ав|ев|ин)(а|аи|у)$", r"\1", s))

def similar(a, b):
    a, b = fold(a), fold(b)
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if len(a) > 2 and len(b) > 2 else 0.0

def best(surname, targets):
    """Найближче шукане прізвище; подвійне «Попивъ-Кумъ» перевіряє і по частинах."""
    parts = [surname] + [p for p in re.split(r"[-\s/]+", surname) if len(p) > 3]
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

def images(src):
    """Скани в теці чи окремі картинки, у природному порядку назв."""
    F = [f for f in (src.iterdir() if src.is_dir() else [src]) if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    return sorted(F, key=lambda f: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", f.name)])

def load(src, n, scans):
    from PIL import Image
    if scans: return Image.open(scans[n - 1]).convert("L")
    import pymupdf
    page = load.doc[n - 1]
    zoom = min(5000 / max(page.rect.width, page.rect.height), 6)
    native = max((i["width"] / page.rect.width for i in page.get_image_info()), default=2)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(min(zoom, native), min(zoom, native)), colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)

def prepare(src, pages, scans, folder, whole, tiles):
    """Зберігає сторінки як JPEG; розворот розрізає на дві половини з нахлестом (крім --akty).
    Для помічників ще ріже на смуги з нахлестом і збільшує: цілу сторінку слабка модель читає помітно гірше."""
    parts = []
    for n in pages:
        im = load(src, n, scans); w, h = im.size
        halves = {"l": im.crop((0, 0, int(w * .53), h)), "p": im.crop((int(w * .47), 0, w, h))} if w > h * 1.1 and not whole else {"a": im}
        for side, part in halves.items():
            pw, ph = part.size
            k = max(1, min(6, round(ph / pw * 2))) if tiles else 1; step = ph / k
            rows = {str(i + 1): part.crop((0, int(max(0, step * (i - .12))), pw, int(min(ph, step * (i + 1.12))))) for i in range(k)} if k > 1 else {"": part}
            for row, t in rows.items():
                cid = f"s{n:04d}{side}{row}"; f = folder / f"{cid}.jpg"
                if tiles: z = min(SMUHA / t.width, 2.5); t = t.resize((round(t.width * z), round(t.height * z)))
                t = shrink(t); t.save(f, quality=88)
                parts.append((cid, f, tokens(*t.size)))
    return parts


# ---------- помічники у межах підписки ----------
def tasks(out, parts, state, region, times):
    """Пише завдання для помічників. Шуканих прізвищ там немає навмисно: інакше модель «побачить» саме їх."""
    zav, vid = out / "zavdannia", out / "vidpovidi"; zav.mkdir(exist_ok=True); vid.mkdir(exist_ok=True)
    for f in zav.glob("*.json"): f.unlink()
    todo = [(f"{c}{'' if t == 1 else f'.{t}'}", p) for t in range(1, times + 1) for c, p, _ in parts]
    todo = [x for x in todo if x[0] not in state["read"]]; files = []
    for k in range(0, len(todo), PO_SKILKY):
        f = zav / f"{k // PO_SKILKY + 1:03d}.json"; files.append(f)
        f.write_text(json.dumps({"region": region or "unknown, former Russian Empire or USSR", "pages": [{"image": str(p.resolve()), "answer": str((vid / f"{c}.json").resolve())} for c, p in todo[k:k + PO_SKILKY]]}, ensure_ascii=False, indent=1), "utf-8")
    return files

def answers(out, state):
    """Забирає відповіді помічників; зіпсовані лишає в черзі."""
    for f in sorted((out / "vidpovidi").glob("s*.json")):
        try:
            d = json.loads(f.read_text("utf-8-sig"))
            d = {"legible": bool(d["legible"]), "people": [{"surname": str(p["surname"]), "name": str(p.get("name") or ""), "role": str(p.get("role") or ""), "sure": bool(p.get("sure"))} for p in d["people"]]}
        except (ValueError, KeyError, TypeError) as e: state["failed"][f.stem] = f"відповідь зіпсована: {e}"; continue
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
            "model": MODEL, "max_tokens": 8000,
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
                {"type": "text", "text": state["prompt"]}]}]}}))
        size += len(data)
    flush()

def collect(cl, state, wait):
    for bid in state["batches"]:
        if bid in state["done"]: continue
        while True:
            b = cl.messages.batches.retrieve(bid)
            if b.processing_status == "ended": break
            print(f"Читає… лишилося {b.request_counts.processing}. Можна закрити й запустити пізніше тією ж командою.")
            time.sleep(wait)
        for r in cl.messages.batches.results(bid):
            if r.result.type != "succeeded":      # за такі не платять, можна надіслати ще раз
                state["failed"][r.custom_id] = r.result.type; state["sent"].remove(r.custom_id); continue
            m = r.result.message
            state["usage"][0] += m.usage.input_tokens; state["usage"][1] += m.usage.output_tokens
            text = next((x.text for x in reversed(m.content) if x.type == "text"), "")
            try:
                if m.stop_reason != "end_turn": raise ValueError(m.stop_reason)
                state["read"][r.custom_id] = json.loads(text); state["failed"].pop(r.custom_id, None)
            except ValueError as e:
                state["failed"][r.custom_id] = str(e); state["sent"].remove(r.custom_id)
        state["done"].append(bid); state["save"]()


# ---------- звіт ----------
SIDE = {"l": "ліва половина", "p": "права половина", "a": ""}
def where(cid):
    cid = cid.split(".")[0]; return ", ".join(x for x in (SIDE[cid[5]], f"смуга {cid[6:]} згори" if cid[6:] else "") if x)

def report(out, book, targets, state, limit, names):
    rows, unread = [], []
    for cid, d in sorted(state["read"].items()):
        if not d["legible"]: unread.append(cid)
        for p in d["people"]:
            s, t = best(p["surname"], targets)
            rows.append((cid, p["surname"], p["name"], p["role"], p["sure"], t if s >= limit else "", round(s, 2)))
    e = html.escape
    def page(cid):
        n = int(cid[1:5]); return (names.get(str(n)) or f"стор. {n}") + (f", {where(cid)}" if where(cid) else "")
    with open(out / "usi-prizvyshcha.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["сторінка", "прізвище", "ім'я", "хто", "впевнено", "схоже на", "схожість"])
        w.writerows([(page(r[0]), *r[1:4], "так" if r[4] else "ні", *r[5:]) for r in rows])
    # той самий запис видно в сусідній смузі й у другому читанні: збираємо в один збіг
    G = {}
    for r in rows:
        if r[5]: G.setdefault((r[0][:6], r[5]), []).append(r)
    hits = sorted((sorted(g, key=lambda r: -r[6]) for g in G.values()), key=lambda g: (-g[0][6], g[0][0]))
    bad = "".join(f"<li>{e(page(c))}: {e(why)}</li>" for c, why in
                  [(c, "рукопис не прочитано") for c in unread] + sorted((c, f"помилка ({w})") for c, w in state["failed"].items()))
    cards = ""
    for g in hits:
        r = g[0]; img = f'storinky/{r[0].split(".")[0]}.jpg'; other = sorted({x[1] for x in g} - {r[1]})
        cards += (f'<section><h2>{e(r[1])} <small>схоже на {e(r[5])}, {round(r[6]*100)}%</small></h2><p>{e(page(r[0]))} · {e(r[2])} · {e(r[3])}{"" if r[4] else " · читання непевне"}'
                  f'{" · ще прочитано як " + e(", ".join(other)) if other else ""}</p><a href="{img}"><img loading="lazy" src="{img}" alt=""></a></section>')
    cost = (state["usage"][0] * PRICE_IN + state["usage"][1] * PRICE_OUT) / 1e6
    (out / "zvit.html").write_text(f"""<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Звіт читача</title><style>body{{font:16px/1.5 system-ui;max-width:900px;margin:24px auto;padding:0 16px;color:#222;background:#fff}}
section{{border-top:1px solid #ccc;padding:12px 0}}h2{{margin:0;font-size:20px}}small{{font-weight:400;color:#666}}img{{max-width:100%}}</style>
<h1>{e(book)}</h1><p>Шукали: {e(", ".join(targets))}. Прочитано зображень: {len(state["read"])}, прізвищ: {len(rows)}, збігів: {len(hits)}.{f" Витрачено ≈ ${cost:.2f}." if cost else ""}</p>
<p>Збіг — це підказка: відкрийте сторінку й перевірте очима. Якщо збігів немає, це ще не доказ, що родини в книзі немає.</p>
{"<h2>Переглянути очима</h2><ul>" + bad + "</ul>" if bad else ""}{cards or "<p><b>Збігів немає.</b></p>"}</html>""", encoding="utf-8")
    vytraty = f"Витрачено ≈ ${cost:.2f}" if cost else ""
    print(f"Збігів: {len(hits)}; не прочитано: {len(unread) + len(state['failed'])}. {vytraty}\nЗвіт: {out / 'zvit.html'}")
    for r in [g[0] for g in hits[:20]]: print(f"  {page(r[0])}: {r[1]} {r[2]} (схоже на {r[5]}, {round(r[6]*100)}%)")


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
    a.add_argument("--pauza", type=int, default=60, help=argparse.SUPPRESS)
    o = a.parse_args()
    o.chytan = o.chytan or (2 if o.shvydko else 1); pomichnyk = "chytach-shvydkyi" if o.shvydko else "chytach"
    if o.pidpyska and o.tak: a.error("--pidpyska і --tak разом не бувають: оберіть щось одне")
    src = Path(o.knyha)
    if not src.exists(): sys.exit(f"Немає {src}")
    scans = [] if src.suffix.lower() == ".pdf" else images(src)
    try:
        import PIL
        if not scans: import pymupdf; load.doc = pymupdf.open(src)
    except ImportError as e: sys.exit(f"Бракує бібліотеки: pip install pillow{'' if scans else ' pymupdf'} ({e})")
    except Exception as e: sys.exit(f"Не вдалося відкрити {src}: {e}")
    total = len(scans) or load.doc.page_count
    base = (src.resolve() if src.is_dir() else src.with_suffix("")).name[:60]
    out = src.resolve().parent / f"{base}-chytach{'-shvydko' if o.shvydko else ''}"; img = out / "storinky"; img.mkdir(parents=True, exist_ok=True)
    pages = pages_arg(o.storinky, total); names = {str(n): scans[n - 1].name for n in pages} if scans else {}
    parts = prepare(src, pages, scans, img, o.akty, o.pidpyska)
    sf = out / ("stan-pidpyska.json" if o.pidpyska else "stan.json")
    state = json.loads(sf.read_text("utf-8")) if sf.exists() else {"batches": [], "sent": [], "done": [], "read": {}, "failed": {}, "usage": [0, 0]}
    state["save"] = lambda: sf.write_text(json.dumps({k: v for k, v in state.items() if k not in ("save", "prompt")}, ensure_ascii=False), "utf-8")
    state["prompt"] = PROMPT.replace("{region}", f" of {o.rehion}" if o.rehion else "")
    if o.pidpyska:
        answers(out, state); state["save"](); T = tasks(out, parts, state, o.rehion, o.chytan); vsi = len(parts) * o.chytan
        if T:
            print(f"Сторінок {len(pages)}, смуг {len(parts)}, читань {o.chytan}: готово {len(state['read'])} з {vsi}. Лишилося завдань: {len(T)}, на кожне один помічник «200-hradusiv:{pomichnyk}», якому дати лише шлях:")
            for t in T: print(" ", t)
            print("Прізвищ, які шукаємо, помічникам не казати. Потім запустити цю саму команду ще раз.")
        if state["read"]: report(out, base, o.prizvyshcha, state, o.skhozhist, names)
        return
    new = [p for p in parts if p[0] not in state["sent"]]
    cost = sum((t + 700) * PRICE_IN + OUT_GUESS * PRICE_OUT for _, _, t in new) / 1e6
    print(f"Сторінок: {len(pages)}, нових зображень: {len(new)}. Орієнтовна ціна: ${cost:.3f}")
    if new and not o.tak:
        print("Нічого не надіслано. Щоб прочитати ці сторінки, додайте --tak")
        if not state["read"]: return
    elif new or any(b not in state["done"] for b in state["batches"]):
        cl = client(); send(cl, parts, state); collect(cl, state, o.pauza)
    report(out, base, o.prizvyshcha, state, o.skhozhist, names)

if __name__ == "__main__":
    import sys as _s  # Windows: інакше українські літери ламають вивід
    for _p in (_s.stdin, _s.stdout, _s.stderr):
        if hasattr(_p, 'reconfigure'): _p.reconfigure(encoding='utf-8', errors='replace')
    main()
