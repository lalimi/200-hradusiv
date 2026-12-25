#!/usr/bin/env python3
"""Читач: дешево шукає прізвища в рукописних книгах (PDF).

Модель Claude Haiku 5.5 виписує всі прізвища зі сторінок, програма порівнює їх
з вашим списком і складає звіт зі сторінками, які варто відкрити самій.
Це сито, а не остаточне читання: кожен збіг перевіряйте очима.

  python3 chytach.py книга.pdf --storinky 118-129 --prizvyshcha Петренко Вигаданюк
  ... ті самі слова + --tak        надіслати (без --tak лише показує ціну)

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

def prepare(pdf, pages, folder, whole):
    """Зберігає сторінки як JPEG; розворот розрізає на дві половини з нахлестом (крім --akty)."""
    import pymupdf
    from PIL import Image
    doc, parts = pymupdf.open(pdf), []
    for n in pages:
        page = doc[n - 1]
        zoom = min(5000 / max(page.rect.width, page.rect.height), 6)
        native = max((i["width"] / page.rect.width for i in page.get_image_info()), default=2)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(min(zoom, native), min(zoom, native)), colorspace=pymupdf.csGRAY)
        im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        w, h = im.size
        halves = {"l": im.crop((0, 0, int(w * .53), h)), "p": im.crop((int(w * .47), 0, w, h))} if w > h * 1.1 and not whole else {"a": im}
        for side, part in halves.items():
            f = folder / f"s{n:04d}{side}.jpg"
            part = shrink(part); part.save(f, quality=85)
            parts.append((f"s{n:04d}{side}", f, tokens(*part.size)))
    return parts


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

def report(out, book, targets, state, limit):
    rows, unread = [], []
    for cid, d in sorted(state["read"].items()):
        n, side = int(cid[1:5]), cid[5]
        if not d["legible"]: unread.append(cid)
        for p in d["people"]:
            s, t = best(p["surname"], targets)
            rows.append((n, side, p["surname"], p["name"], p["role"], p["sure"], t if s >= limit else "", round(s, 2)))
    with open(out / "usi-prizvyshcha.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["сторінка", "половина", "прізвище", "ім'я", "хто", "впевнено", "схоже на", "схожість"])
        w.writerows([(r[0], SIDE[r[1]], *r[2:5], "так" if r[5] else "ні", *r[6:]) for r in rows])
    hits = sorted((r for r in rows if r[6]), key=lambda r: (-r[7], r[0]))
    e = html.escape
    def page(cid): return f"стор. {int(cid[1:5])}" + (f", {SIDE[cid[5]]}" if SIDE[cid[5]] else "")
    bad = "".join(f"<li>{page(c)}: {e(why)}</li>" for c, why in
                  [(c, "рукопис не прочитано") for c in unread] + sorted((c, f"помилка ({w})") for c, w in state["failed"].items()))
    cards = "".join(f'<section><h2>{e(r[2])} <small>схоже на {e(r[6])}, {round(r[7]*100)}%</small></h2>'
                    f'<p>{page(f"s{r[0]:04d}{r[1]}")} · {e(r[3])} · {e(r[4])}{"" if r[5] else " · читання непевне"}</p>'
                    f'<a href="storinky/s{r[0]:04d}{r[1]}.jpg"><img loading="lazy" src="storinky/s{r[0]:04d}{r[1]}.jpg" alt=""></a></section>' for r in hits)
    cost = (state["usage"][0] * PRICE_IN + state["usage"][1] * PRICE_OUT) / 1e6
    (out / "zvit.html").write_text(f"""<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Звіт читача</title><style>body{{font:16px/1.5 system-ui;max-width:900px;margin:24px auto;padding:0 16px;color:#222;background:#fff}}
section{{border-top:1px solid #ccc;padding:12px 0}}h2{{margin:0;font-size:20px}}small{{font-weight:400;color:#666}}img{{max-width:100%}}</style>
<h1>{e(book)}</h1><p>Шукали: {e(", ".join(targets))}. Прочитано зображень: {len(state["read"])}, прізвищ: {len(rows)}, збігів: {len(hits)}. Витрачено ≈ ${cost:.2f}.</p>
<p>Збіг — це підказка: відкрийте сторінку й перевірте очима. Якщо збігів немає, це ще не доказ, що родини в книзі немає.</p>
{"<h2>Переглянути самій</h2><ul>" + bad + "</ul>" if bad else ""}{cards or "<p><b>Збігів немає.</b></p>"}</html>""", encoding="utf-8")
    print(f"Збігів: {len(hits)}; не прочитано: {len(unread) + len(state['failed'])}. Витрачено ≈ ${cost:.2f}\nЗвіт: {out / 'zvit.html'}")
    for r in hits[:20]: print(f"  стор. {r[0]} {SIDE[r[1]]}: {r[2]} {r[3]} (схоже на {r[6]}, {round(r[7]*100)}%)")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("pdf"); a.add_argument("--storinky", help="напр. 118-129 або 5,7,10-20; без цього вся книга")
    a.add_argument("--prizvyshcha", nargs="+", required=True)
    a.add_argument("--akty", action="store_true", help="книга РАЦС: один акт на сторінку, не розрізати")
    a.add_argument("--rehion", default="", help="губернія чи область англійською, підказка для моделі")
    a.add_argument("--skhozhist", type=float, default=0.65, help="поріг схожості 0–1; менше = більше підказок")
    a.add_argument("--tak", action="store_true", help="надіслати й заплатити")
    a.add_argument("--pauza", type=int, default=60, help=argparse.SUPPRESS)
    o = a.parse_args()
    import pymupdf
    pdf = Path(o.pdf)
    out = pdf.parent / (pdf.stem[:60] + "-chytach"); img = out / "storinky"; img.mkdir(parents=True, exist_ok=True)
    pages = pages_arg(o.storinky, pymupdf.open(pdf).page_count)
    parts = prepare(pdf, pages, img, o.akty)
    sf = out / "stan.json"
    state = json.loads(sf.read_text("utf-8")) if sf.exists() else {"batches": [], "sent": [], "done": [], "read": {}, "failed": {}, "usage": [0, 0]}
    state["save"] = lambda: sf.write_text(json.dumps({k: v for k, v in state.items() if k not in ("save", "prompt")}, ensure_ascii=False), "utf-8")
    state["prompt"] = PROMPT.replace("{region}", f" of {o.rehion}" if o.rehion else "")
    new = [p for p in parts if p[0] not in state["sent"]]
    cost = sum((t + 700) * PRICE_IN + OUT_GUESS * PRICE_OUT for _, _, t in new) / 1e6
    print(f"Сторінок: {len(pages)}, нових зображень: {len(new)}. Орієнтовна ціна: ${cost:.3f}")
    if new and not o.tak:
        print("Нічого не надіслано. Щоб прочитати ці сторінки, додайте --tak")
        if not state["read"]: return
    elif new or any(b not in state["done"] for b in state["batches"]):
        cl = client(); send(cl, parts, state); collect(cl, state, o.pauza)
    report(out, pdf.stem, o.prizvyshcha, state, o.skhozhist)

if __name__ == "__main__":
    main()
