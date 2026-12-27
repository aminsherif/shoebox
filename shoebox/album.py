"""A printable A4 album. Drawn with Pillow, 150 dots to the inch."""
import datetime
import io

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .config import HERE

W, H, DPI = 1240, 1754, 150
PAPER, INK, FADED, PINE, STAMP = (252, 250, 249), (38, 44, 41), (104, 110, 106), (31, 74, 61), (222, 84, 20)


def font(name, size): return ImageFont.truetype(str(HERE / "fonts" / f"{name}.ttf"), size)


def _runs(text, name, size):
    """Split text so Amharic letters use a font that has them."""
    out = []
    for ch in text:
        f = "Ethiopic" if "\u1200" <= ch <= "\u139f" or "\u2d80" <= ch <= "\u2ddf" else name
        if out and (out[-1][1] == f or ch == " "): out[-1][0] += ch
        else: out.append([ch, f])
    return [(t, font(f, round(size * (.86 if f == "Ethiopic" else 1)))) for t, f in out]


def width(text, name, size): return sum(f.getlength(t) for t, f in _runs(text, name, size))


def put(d, x, y, text, name, size, fill, centre=False):
    if centre: x -= width(text, name, size) / 2
    for t, f in _runs(text, name, size): d.text((x, y), t, font=f, fill=fill, anchor="ls"); x += f.getlength(t)


def wrap(text, name, size, room, lines):
    out, line = [], ""
    for word in text.split():
        while width(word, name, size) > room: word = word[:-2] + "…" if len(word) > 3 else word[:1]
        if line and width(line + " " + word, name, size) > room: out.append(line); line = word
        else: line = (line + " " + word).strip()
    out.append(line)
    if len(out) > lines: out = out[:lines]; out[-1] = out[-1].rstrip(".,; ") + "…"
    return [l for l in out if l]


def _page(): im = Image.new("RGB", (W, H), PAPER); return im, ImageDraw.Draw(im)


def _photo(page, d, item, top, room):
    im = ImageOps.exif_transpose(Image.open(item["path"])).convert("RGB")
    text = wrap(item["caption"], "Kalam", 34, 940, 2); names = wrap(", ".join(item["people"]), "Barlow", 24, 940, 1)
    under = 62 + 44 * len(text) + 36 * len(names)
    im.thumbnail((980, room - under - 40), Image.LANCZOS)
    x, y = (W - im.width) // 2, top + (room - under - im.height) // 2
    d.rectangle((x - 13, y - 13, x + im.width + 16, y + im.height + 16), fill=(226, 222, 219)); d.rectangle((x - 14, y - 14, x + im.width + 13, y + im.height + 13), fill="white", outline=(205, 200, 196))
    page.paste(im, (x, y))
    for cx, cy, sx, sy in ((x - 14, y - 14, 1, 1), (x + im.width + 13, y - 14, -1, 1), (x + im.width + 13, y + im.height + 13, -1, -1), (x - 14, y + im.height + 13, 1, -1)):   # paper photo corners
        d.polygon([(cx - 6 * sx, cy - 6 * sy), (cx + 52 * sx, cy - 6 * sy), (cx - 6 * sx, cy + 52 * sy)], fill=PINE)
    y += im.height + 62
    put(d, W / 2, y, item["date"][:1].upper() + item["date"][1:], "BarlowCondensed", 27, STAMP, True)
    for l in text: y += 44; put(d, W / 2, y, l, "Kalam", 34, INK, True)
    for l in names: y += 36; put(d, W / 2, y, l, "Barlow", 24, FADED, True)


def make(items, title="Our family album") -> bytes:
    """`items` are dicts with path, decade, date, caption and people, in date order."""
    pages = []
    im, d = _page()
    d.rectangle((0, 0, W, H), fill=PINE); d.rectangle((170, 520, W - 170, 1010), fill=PAPER); d.rectangle((190, 540, W - 190, 990), outline=INK, width=3)
    size = 92
    while width(title, "BarlowCondensed", size) > 780 and size > 40: size -= 4
    put(d, W / 2, 740, title, "BarlowCondensed", size, INK, True)
    span = sorted({i["decade"] for i in items}); put(d, W / 2, 820, span[0] if len(span) == 1 else f"{span[0]} to {span[-1]}", "Kalam", 46, STAMP, True)
    put(d, W / 2, 925, f"{len(items)} photo{'s' if len(items) != 1 else ''}, put together {datetime.date.today():%B %Y}", "Barlow", 26, FADED, True)
    pages.append(im)
    n = 1
    for dec in span:
        mine = [i for i in items if i["decade"] == dec]
        for k in range(0, len(mine), 2):
            im, d = _page(); top = 90
            if k == 0:
                d.polygon([(90, 150), (115, 78), (375, 78), (400, 150)], fill=(201, 162, 111)); d.rectangle((90, 148, W - 90, 153), fill=(201, 162, 111)); put(d, 245, 134, "The " + dec, "BarlowCondensed", 48, INK, True); top = 185
            pair = mine[k:k + 2]; room = (H - 100 - top) // len(pair)
            for j, it in enumerate(pair): _photo(im, d, it, top + j * room, room)
            put(d, W / 2, H - 48, str(n), "Barlow", 22, FADED, True); n += 1; pages.append(im)
    out = io.BytesIO(); pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=DPI, quality=88, title=title, creator="Shoebox")
    return out.getvalue()
