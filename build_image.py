#!/usr/bin/env python3
"""Draw the 26 November 2026 world-news infographic (1024x1024 PNG).

Pure PIL, no network, no randomness, no clock: the same input always
produces the same bytes. Run: python3 build_image.py
"""
import hashlib
import io

from PIL import Image, ImageDraw, ImageFont

W, H = 1024, 1024
OUT = "entry.png"

# ---------------------------------------------------------------- layout
# Card grid and text-area geometry, kept in one place so the layout can
# be tuned without hunting for magic numbers through the drawing code.
PAGE_MARGIN = 24
HEADER_H = 124
HEADER_RULE_H = 4
GRID_TOP = 140
CARD_W, CARD_H = 480, 250
CARD_GAP = 14
CARD_RADIUS = 12
TOP_BAR_H = 14
CARD_PAD = 18
CARD_TEXT_TOP = 64              # headline top, measured from the card top
CARD_TEXT_BOTTOM = CARD_H - 26  # top edge of the stat pill
HEADLINE_LEADING = 34
BODY_LEADING = 27
HEADLINE_BODY_GAP = 6
PILL_H = 22
PILL_RADIUS = 11
FOOTER_TOP = 926
FOOTER_BOTTOM = 1018

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
F_BOLD = FONT_DIR + "DejaVuSans-Bold.ttf"
F_REG = FONT_DIR + "DejaVuSans.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


# ---------------------------------------------------------------- palette
NAVY = (15, 31, 61)
NAVY_SOFT = (185, 196, 214)
GOLD = (232, 179, 60)
BG = (242, 244, 247)
CARD = (255, 255, 255)
INK = (18, 26, 38)
BODY = (58, 68, 82)
WHITE = (255, 255, 255)

STORIES = [
    dict(
        tag="AMERICAS", color=(234, 88, 12), icon="storm",
        headline="Storm halts Thanksgiving",
        body="A major storm batters the US East Coast, forcing New York to postpone the Macy's parade.",
        pill="1st time in 100 yrs",
    ),
    dict(
        tag="MIDDLE EAST", color=(214, 58, 47), icon="flame",
        headline="31 killed in Cairo fire",
        body="A fuel tanker crash sets a Cairo highway ablaze, killing 31 people.",
        pill="31 killed",
    ),
    dict(
        tag="ASIA", color=(14, 116, 144), icon="refinery",
        headline="Bangkok oil depot blast",
        body="An explosion at a Bangkok oil depot injures seven people, four critically.",
        pill="7 injured",
    ),
    dict(
        tag="DIPLOMACY", color=(37, 99, 235), icon="globe",
        headline="Trump tells Putin: end the aggression",
        body="Trump urges Putin to pull back 'all military aggression' in Europe.",
        pill="After China talks",
    ),
    dict(
        tag="TRADE", color=(30, 158, 90), icon="tag",
        headline="US tariffs hit Brazil",
        body="Washington proposes a 10% duty on finished Brazilian aircraft and wider levies.",
        pill="10% on aircraft",
    ),
    dict(
        tag="SPACE", color=(108, 63, 181), icon="satellite",
        headline="SpaceX cleared for 1M satellites",
        body="US regulators clear SpaceX to launch a million satellites for data centres in orbit.",
        pill="1,000,000 satellites",
    ),
]

FOOTER = [
    ("Kim Jong Un shows off nuclear warheads and vows an irreversible nuclear buildup.", (37, 99, 235)),
    ("3.5 billion passwords exposed in a massive data leak.", (30, 158, 90)),
    ("13 killed and 13 trapped in an Indonesia gold-mine flood.", (214, 58, 47)),
]


# ---------------------------------------------------------------- helpers
def wrap(draw, text, fnt, max_w):
    """Greedy word wrap; returns list of lines that fit max_w."""
    lines, cur = [], ""
    for word in text.split(" "):
        trial = word if not cur else cur + " " + word
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def text(draw, xy, s, fnt, fill):
    draw.text(xy, s, font=fnt, fill=fill)


def vcenter_offset(head_lines, body_lines):
    """Vertical offset that centres the headline+body block in a card.

    The text area runs from CARD_TEXT_TOP down to the stat pill. A card
    whose headline wraps to one line (or whose body is short) is pushed
    down so the empty space above the body matches the space below it,
    instead of the text bunching at the top and leaving a dead gap.
    Cards with a full two-line headline and three-line body barely move.
    """
    content = (len(head_lines) * HEADLINE_LEADING + HEADLINE_BODY_GAP
               + len(body_lines) * BODY_LEADING)
    area = CARD_TEXT_BOTTOM - CARD_TEXT_TOP
    return max(0, (area - content) // 2)


# ---------------------------------------------------------------- icons
def icon_storm(d, cx, cy, s):
    # cloud: three overlapping discs, then three rain strokes below
    d.ellipse([cx - s * 0.85, cy - s * 0.45, cx - s * 0.15, cy + s * 0.25], fill=WHITE)
    d.ellipse([cx - s * 0.35, cy - s * 0.75, cx + s * 0.45, cy + s * 0.05], fill=WHITE)
    d.ellipse([cx + s * 0.15, cy - s * 0.35, cx + s * 0.85, cy + s * 0.35], fill=WHITE)
    d.rectangle([cx - s * 0.85, cy - s * 0.05, cx + s * 0.85, cy + s * 0.35], fill=WHITE)
    for k, off in enumerate((-0.5, 0.0, 0.5)):
        d.line([(cx + off * s, cy + s * 0.55), (cx + (off - 0.12) * s, cy + s * 0.95)],
               fill=(232, 179, 60), width=3)


def icon_flame(d, cx, cy, s):
    d.polygon([(cx, cy - s * 0.95), (cx + s * 0.55, cy - s * 0.15),
               (cx + s * 0.75, cy + s * 0.45), (cx + s * 0.3, cy + s * 0.85),
               (cx - s * 0.3, cy + s * 0.85), (cx - s * 0.75, cy + s * 0.45),
               (cx - s * 0.55, cy - s * 0.15)], fill=WHITE)
    d.polygon([(cx, cy - s * 0.15), (cx + s * 0.3, cy + s * 0.2),
               (cx + s * 0.2, cy + s * 0.6), (cx - s * 0.2, cy + s * 0.6),
               (cx - s * 0.3, cy + s * 0.2)], fill=(232, 179, 60))


def icon_refinery(d, cx, cy, s):
    d.rectangle([cx - s * 0.8, cy - s * 0.2, cx - s * 0.35, cy + s * 0.7], fill=WHITE)
    d.rectangle([cx - s * 0.15, cy - s * 0.55, cx + s * 0.3, cy + s * 0.7], fill=WHITE)
    d.rectangle([cx + s * 0.45, cy + s * 0.1, cx + s * 0.85, cy + s * 0.7], fill=WHITE)
    d.polygon([(cx - s * 0.55, cy - s * 0.2), (cx - s * 0.35, cy - s * 0.75),
               (cx - s * 0.15, cy - s * 0.2)], fill=(232, 179, 60))
    d.polygon([(cx + s * 0.05, cy - s * 0.55), (cx + s * 0.25, cy - s * 1.0),
               (cx + s * 0.4, cy - s * 0.55)], fill=(232, 179, 60))


def icon_globe(d, cx, cy, s):
    d.ellipse([cx - s * 0.8, cy - s * 0.8, cx + s * 0.8, cy + s * 0.8],
              outline=WHITE, width=3)
    d.ellipse([cx - s * 0.35, cy - s * 0.8, cx + s * 0.35, cy + s * 0.8],
              outline=WHITE, width=3)
    d.line([(cx - s * 0.8, cy), (cx + s * 0.8, cy)], fill=WHITE, width=3)
    d.arc([cx - s * 0.8, cy - s * 0.45, cx + s * 0.8, cy + s * 0.45],
          0, 360, fill=WHITE, width=2)


def icon_tag(d, cx, cy, s):
    d.polygon([(cx - s * 0.85, cy - s * 0.25), (cx + s * 0.15, cy - s * 0.25),
               (cx + s * 0.85, cy + s * 0.45), (cx + s * 0.15, cy + s * 0.85),
               (cx - s * 0.85, cy + s * 0.85)], fill=WHITE)
    d.ellipse([cx - s * 0.6, cy + s * 0.05, cx - s * 0.3, cy + s * 0.35],
              fill=(30, 158, 90))
    d.line([(cx - s * 0.1, cy - s * 0.05), (cx + s * 0.5, cy + s * 0.55)],
           fill=(30, 158, 90), width=3)


def icon_satellite(d, cx, cy, s):
    d.rectangle([cx - s * 0.75, cy - s * 0.3, cx - s * 0.2, cy + s * 0.3],
                fill=WHITE)
    d.rectangle([cx + s * 0.2, cy - s * 0.3, cx + s * 0.75, cy + s * 0.3],
                fill=WHITE)
    d.rectangle([cx - s * 0.2, cy - s * 0.45, cx + s * 0.2, cy + s * 0.45],
                fill=WHITE)
    d.line([(cx, cy - s * 0.45), (cx + s * 0.45, cy - s * 0.9)],
           fill=WHITE, width=3)
    d.ellipse([cx + s * 0.35, cy - s * 1.0, cx + s * 0.55, cy - s * 0.8],
              fill=(232, 179, 60))


ICONS = {"storm": icon_storm, "flame": icon_flame, "refinery": icon_refinery,
         "globe": icon_globe, "tag": icon_tag, "satellite": icon_satellite}


# ---------------------------------------------------------------- card
def draw_card(d, x, y, w, h, story):
    color = story["color"]
    d.rounded_rectangle([x, y, x + w, y + h], radius=CARD_RADIUS, fill=CARD)
    # coloured top bar with rounded top corners
    d.rounded_rectangle([x, y, x + w, y + TOP_BAR_H], radius=CARD_RADIUS, fill=color)
    d.rectangle([x, y + TOP_BAR_H // 2, x + w, y + TOP_BAR_H], fill=color)
    # icon disc + tag
    cx, cy, r = x + 40, y + 36, 20
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    ICONS[story["icon"]](d, cx, cy, 13)
    text(d, (x + 72, y + 27), story["tag"], font(F_BOLD, 21), color)
    # headline, max 2 lines
    hl = wrap(d, story["headline"], font(F_BOLD, 29), w - CARD_PAD * 2)
    assert len(hl) <= 2, story["headline"]
    # body, max 3 lines
    bl = wrap(d, story["body"], font(F_REG, 22), w - CARD_PAD * 2)
    assert len(bl) <= 3, story["body"]
    # Vertically balance the headline+body block inside the card's text
    # area so a one-line headline does not leave a dead gap above the body.
    yy = y + CARD_TEXT_TOP + vcenter_offset(hl, bl)
    for line in hl:
        text(d, (x + CARD_PAD, yy), line, font(F_BOLD, 29), INK)
        yy += HEADLINE_LEADING
    yy += HEADLINE_BODY_GAP
    for line in bl:
        text(d, (x + CARD_PAD, yy), line, font(F_REG, 22), BODY)
        yy += BODY_LEADING
    # stat pill: light tint of the story colour, bold text in full colour
    pill_f = font(F_BOLD, 17)
    pw = d.textlength(story["pill"], font=pill_f) + 26
    assert x + CARD_PAD + pw <= x + w - CARD_PAD, story["pill"]
    py = y + CARD_TEXT_BOTTOM
    tint = tuple(int(c + (255 - c) * 0.88) for c in color)
    d.rounded_rectangle([x + CARD_PAD, py, x + CARD_PAD + pw, py + PILL_H],
                        radius=PILL_RADIUS, fill=tint)
    text(d, (x + CARD_PAD + 13, py + 2), story["pill"], pill_f, color)


# ---------------------------------------------------------------- page
def build():
    """Draw the page and return the finished image (no file written)."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img, "RGBA")

    # header
    d.rectangle([0, 0, W, HEADER_H], fill=NAVY)
    text(d, (PAGE_MARGIN, 12), "WORLD NEWS", font(F_BOLD, 48), WHITE)
    text(d, (PAGE_MARGIN, 72), "THURSDAY, 26 NOVEMBER 2026", font(F_BOLD, 26), GOLD)
    d.text((W - PAGE_MARGIN, 16), "THE DAY IN", font=font(F_BOLD, 24), fill=WHITE, anchor="ra")
    d.text((W - PAGE_MARGIN, 48), "ONE PAGE", font=font(F_BOLD, 24), fill=WHITE, anchor="ra")
    d.text((W - PAGE_MARGIN, 84), "6 big stories + more", font=font(F_REG, 21), fill=NAVY_SOFT, anchor="ra")
    d.rectangle([0, HEADER_H, W, HEADER_H + HEADER_RULE_H], fill=GOLD)

    # story grid 2 x 3
    for i, story in enumerate(STORIES):
        x = PAGE_MARGIN + (i % 2) * (CARD_W + CARD_GAP)
        y = GRID_TOP + (i // 2) * (CARD_H + CARD_GAP)
        draw_card(d, x, y, CARD_W, CARD_H, story)

    # footer strip
    d.rounded_rectangle([PAGE_MARGIN, FOOTER_TOP, W - PAGE_MARGIN, FOOTER_BOTTOM],
                        radius=CARD_RADIUS, fill=CARD)
    text(d, (44, 934), "ALSO TODAY", font(F_BOLD, 20), NAVY)
    yy = 958
    for s, c in FOOTER:
        d.ellipse([44, yy + 5, 56, yy + 17], fill=c)
        text(d, (66, yy), s, font(F_REG, 19), BODY)
        yy += 21

    return img


def render_png():
    """Render the page and return its PNG bytes."""
    buf = io.BytesIO()
    build().save(buf, format="PNG")
    return buf.getvalue()


def write_entry():
    """Render twice, verify determinism and size, then write entry.png.

    Raises if the two renders differ, if the image is not exactly
    1024x1024, or if the PNG is 1 MiB or larger.
    """
    first = render_png()
    second = render_png()
    if first != second:
        raise SystemExit("non-deterministic render: two draws differ")
    img = Image.open(io.BytesIO(first))
    assert img.size == (W, H), img.size
    assert len(first) < 1024 * 1024, len(first)
    with open(OUT, "wb") as f:
        f.write(first)
    return first


if __name__ == "__main__":
    data = write_entry()
    print("size", len(data), "sha256", hashlib.sha256(data).hexdigest())
