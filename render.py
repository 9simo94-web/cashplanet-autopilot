"""Ca$h Planet graphic renderer: post (1080x1350) and story (1080x1920)."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
BOLD = os.path.join(FONTS, "NotoSans-Bold.ttf")
REG = os.path.join(FONTS, "NotoSans-Regular.ttf")

LIME = (183, 238, 92)
GOLD = (254, 205, 66)
WHITE = (245, 250, 240)
MINT = (200, 230, 215)
DARK = (8, 40, 38)
CTA_FILL = (6, 52, 52)


def font(path, size):
    return ImageFont.truetype(path, size)


def gradient(w, h):
    tl, tr, bl, br = (5, 32, 43), (3, 56, 60), (0, 79, 74), (0, 105, 91)
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        fy = y / (h - 1)
        for x in range(w):
            fx = x / (w - 1)
            px[x, y] = tuple(int(
                tl[i] * (1 - fx) * (1 - fy) + tr[i] * fx * (1 - fy)
                + bl[i] * (1 - fx) * fy + br[i] * fx * fy) for i in range(3))
    return img


def wrap(draw, text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= maxw:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def sparkle(d, x, y, r=10, c=(210, 240, 225)):
    d.line([(x - r, y), (x + r, y)], fill=c, width=2)
    d.line([(x, y - r), (x, y + r)], fill=c, width=2)
    d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=c)


def planet(img, cx, cy, R):
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([cx - R - 30, cy - R - 30, cx + R + 30, cy + R + 30], fill=(80, 220, 160, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(30))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)
    # back half of orbit
    ring = [cx - R * 1.55, cy - R * 0.38, cx + R * 1.55, cy + R * 0.38]
    d.arc(ring, 180, 360, fill=LIME, width=7)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(28, 190, 140))
    d.pieslice([cx - R, cy - R, cx + R, cy + R], 20, 160, fill=(16, 150, 115))
    d.ellipse([cx - R * 0.65, cy - R * 0.45, cx - R * 0.05, cy - R * 0.05], fill=(90, 220, 150))
    d.ellipse([cx + R * 0.05, cy + R * 0.25, cx + R * 0.55, cy + R * 0.6], fill=(90, 220, 150))
    d.arc(ring, 0, 180, fill=LIME, width=7)
    # coin
    ccx, ccy, cr = cx + R * 0.5, cy - R * 0.55, R * 0.52
    d.ellipse([ccx - cr - 6, ccy - cr - 6, ccx + cr + 6, ccy + cr + 6], fill=(255, 235, 150))
    d.ellipse([ccx - cr, ccy - cr, ccx + cr, ccy + cr], fill=GOLD, outline=(225, 160, 30), width=4)
    d.ellipse([ccx - cr * 0.78, ccy - cr * 0.78, ccx + cr * 0.78, ccy + cr * 0.78], outline=(225, 160, 30), width=3)
    f = font(BOLD, int(cr * 1.1))
    d.text((ccx, ccy), "$", font=f, fill=(140, 80, 10), anchor="mm")


def check(d, x, y, r=26):
    d.ellipse([x - r, y - r, x + r, y + r], fill=LIME)
    d.line([(x - r * 0.45, y), (x - r * 0.1, y + r * 0.38), (x + r * 0.5, y - r * 0.4)], fill=DARK, width=6, joint="curve")


def render(kicker, headline, body, checks, cta, out, story=False, dots=None):
    W, H = (1080, 1920) if story else (1080, 1350)
    top = 230 if story else 0  # safe area for story UI
    img = gradient(W, H).convert("RGBA")
    planet(img, 850, top + 210, 150)
    d = ImageDraw.Draw(img)
    for (x, y) in [(210, top + 70), (760, top + 80), (1010, top + 300), (70, top + 430), (980, top + 760), (150, H - 230 - (230 if story else 0))]:
        sparkle(d, x, y)
    X = 72
    # kicker pill
    fk = font(BOLD, 34)
    tw = d.textlength(kicker.upper(), font=fk)
    d.rounded_rectangle([X, top + 78, X + tw + 56, top + 150], radius=36, fill=LIME)
    d.text((X + 28, top + 114), kicker.upper(), font=fk, fill=DARK, anchor="lm")
    # headline
    size = 92
    while True:
        fh = font(BOLD, size)
        lines = wrap(d, headline, fh, 720)
        if len(lines) <= 3 or size <= 64:
            break
        size -= 6
    y = top + (300 if not story else 380)
    for i, ln in enumerate(lines):
        d.text((X, y), ln, font=fh, fill=WHITE)
        y += int(size * 1.13)
    d.rounded_rectangle([X, y + 14, X + 140, y + 26], radius=6, fill=GOLD)
    y += 80
    # body
    fb = font(REG, 44)
    for ln in wrap(d, body or "", fb, 880):
        d.text((X, y), ln, font=fb, fill=MINT)
        y += 63
    y += 40
    if story:
        y += 80
    fc = font(BOLD, 42)
    for c in (checks or [])[:3]:
        check(d, X + 30, y + 28)
        d.text((X + 80, y + 28), c, font=fc, fill=WHITE, anchor="lm")
        y += 80 if not story else 110
    # CTA
    cy = H - 180 - (230 if story else 0)
    d.rounded_rectangle([X, cy, W - X, cy + 100], radius=28, fill=CTA_FILL, outline=(120, 220, 180), width=2)
    d.text((X + 36, cy + 50), cta, font=font(BOLD, 40), fill=WHITE, anchor="lm")
    ax = W - X - 70
    d.line([(ax, cy + 28), (ax + 26, cy + 50), (ax, cy + 72)], fill=LIME, width=6, joint="curve")
    if dots:
        i, n = dots
        sx = W // 2 - (n - 1) * 14
        for k in range(n):
            col = LIME if k == i else (90, 140, 130)
            d.ellipse([sx + k * 28 - 6, H - 50 - 6, sx + k * 28 + 6, H - 50 + 6], fill=col)
    img.convert("RGB").save(out, quality=92)
    return out


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    render("Nuova guida", "Ripetizioni online di nicchia",
           "Una materia specifica o una competenza tecnica vale più di un'offerta generica.",
           ["Scegli una nicchia precisa", "Parti da piattaforme note", "Tariffe realistiche, niente miracoli"],
           "Leggi la guida: link in bio", os.path.join(HERE, "out", "post_prova.jpg"))
    render("Lo sapevi?", "Meno materie, più studenti",
           "Chi insegna una nicchia trova meno concorrenza e clienti più motivati.",
           ["Matematica per ingegneria", "Excel e Python base", "Lingue per esami specifici"],
           "Guida completa sul sito", os.path.join(HERE, "out", "storia_prova.jpg"), story=True)
