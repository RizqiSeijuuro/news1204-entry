#!/usr/bin/env python3
"""
main.py - make.fun bounty "news-image-20261204"

Renders a single 1024x1024 PNG summarizing world news of 4 December 2026:
a title bar plus a 2x3 grid of six story cards (Gulf conflict, Ukraine war,
NATO diplomacy, Papua unrest, Japan-China tension, Korea-China summit).

Standard library only (zlib + struct for a hand-rolled PNG encoder, plus a
tiny embedded 5x7 bitmap font for text). No network access, no third-party
packages. Output is fully deterministic: the same code always produces the
same bytes, because every pixel is derived purely from constants below
(no randomness, no wall-clock timestamps, no filesystem/dict-order
dependent iteration).
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------------------
# Canvas constants
# ---------------------------------------------------------------------------

WIDTH = 1024
HEIGHT = 1024

COLOR_BG = (10, 14, 32)          # dark navy background
COLOR_TITLEBAR = (16, 22, 46)    # slightly lighter navy for the title bar
COLOR_CARD_BG = (22, 28, 54)     # card background
COLOR_CARD_BORDER = (46, 56, 92) # subtle card border
COLOR_WHITE = (240, 244, 255)
COLOR_DATE = (150, 170, 210)

# ---------------------------------------------------------------------------
# Tiny embedded 5x7 bitmap font.
#
# Each glyph is a tuple of 7 strings, 5 characters wide, '1' = pixel on.
# Covers A-Z, 0-9, space, and basic punctuation: . , ' - : $ % /
# ---------------------------------------------------------------------------

FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01111", "10000", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'J': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10101", "10011", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'Q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'V': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'W': ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    'Y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'Z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    '2': ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    '3': ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    '4': ("10010", "10010", "10010", "11111", "00010", "00010", "00010"),
    '5': ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    '6': ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    '7': ("11111", "00001", "00010", "00100", "01000", "10000", "10000"),
    '8': ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    '9': ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ',': ("00000", "00000", "00000", "00000", "01100", "01100", "10000"),
    "'": ("01000", "01000", "10000", "00000", "00000", "00000", "00000"),
    '-': ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ':': ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    '$': ("00100", "01111", "10100", "01110", "00101", "11110", "00100"),
    '%': ("10011", "10010", "01100", "00100", "01000", "10011", "00001"),
    '/': ("00001", "00010", "00100", "00100", "01000", "10000", "10000"),
}

GLYPH_W = 5
GLYPH_H = 7
CHAR_ADVANCE = 6  # 5px glyph + 1px gap, in font-pixel units


def text_width(text, scale):
    """Pixel width if `text` were rendered at `scale`. Matches the
    max-chars-per-line formula: width / (CHAR_ADVANCE * scale).
    Slightly overestimates the true rendered width (no trailing gap
    after the last glyph), which keeps the fit check conservative."""
    return len(text) * CHAR_ADVANCE * scale


# ---------------------------------------------------------------------------
# Raw pixel buffer + drawing primitives (RGB, row-major, 1 byte/channel)
# ---------------------------------------------------------------------------


def new_buffer(width, height, color):
    row = bytes(color) * width
    return bytearray(row * height)


def fill_rect(buf, width, height, x, y, w, h, color):
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(width, x + w)
    y1 = min(height, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    seg = bytes(color) * (x1 - x0)
    for yy in range(y0, y1):
        start = (yy * width + x0) * 3
        buf[start:start + len(seg)] = seg


def set_px(buf, width, height, x, y, color):
    if 0 <= x < width and 0 <= y < height:
        i = (y * width + x) * 3
        buf[i] = color[0]
        buf[i + 1] = color[1]
        buf[i + 2] = color[2]


def fill_circle(buf, width, height, cx, cy, r, color):
    for dy in range(-r, r + 1):
        rem = r * r - dy * dy
        if rem < 0:
            continue
        dx = math.isqrt(rem)
        fill_rect(buf, width, height, cx - dx, cy + dy, 2 * dx + 1, 1, color)


def _sign(p1, p2, p3):
    return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])


def _in_triangle(pt, a, b, c):
    d1 = _sign(pt, a, b)
    d2 = _sign(pt, b, c)
    d3 = _sign(pt, c, a)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def fill_triangle(buf, width, height, p1, p2, p3, color):
    xs = (p1[0], p2[0], p3[0])
    ys = (p1[1], p2[1], p3[1])
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    for yy in range(y0, y1 + 1):
        for xx in range(x0, x1 + 1):
            if _in_triangle((xx + 0.5, yy + 0.5), p1, p2, p3):
                set_px(buf, width, height, xx, yy, color)


def draw_text(buf, width, height, x, y, text, scale, color):
    cx = x
    for ch in text.upper():
        glyph = FONT.get(ch, FONT[' '])
        for ry in range(GLYPH_H):
            row = glyph[ry]
            for rx in range(GLYPH_W):
                if row[rx] == '1':
                    fill_rect(buf, width, height,
                              cx + rx * scale, y + ry * scale,
                              scale, scale, color)
        cx += CHAR_ADVANCE * scale


# ---------------------------------------------------------------------------
# Minimal PNG encoder (stdlib only: zlib + struct)
# ---------------------------------------------------------------------------


def _chunk(tag, data):
    return (struct.pack('>I', len(data)) + tag + data +
            struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))


def write_png(path, width, height, buf):
    sig = b'\x89PNG\r\n\x1a\n'
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 ("none") for every scanline
        start = y * stride
        raw.extend(buf[start:start + stride])
    idat = zlib.compress(bytes(raw), 9)
    png = sig + _chunk(b'IHDR', ihdr) + _chunk(b'IDAT', idat) + _chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

MARGIN = 24
TITLE_H = 110
GRID_GAP = 20
COLS, ROWS = 2, 3

GRID_TOP = TITLE_H + MARGIN
GRID_BOTTOM = HEIGHT - MARGIN
GRID_W = WIDTH - 2 * MARGIN
GRID_H = GRID_BOTTOM - GRID_TOP
CARD_W = (GRID_W - (COLS - 1) * GRID_GAP) // COLS
CARD_H = (GRID_H - (ROWS - 1) * GRID_GAP) // ROWS

ACCENT_W = 8
PAD = 16
CONTENT_W = CARD_W - ACCENT_W - 2 * PAD  # usable text/icon width inside a card
ICON_BOX = 56

TITLE_SCALE = 3
CAPTION_SCALE = 2
LINE_GAP = 6
LINE_H = GLYPH_H * CAPTION_SCALE + LINE_GAP

MAX_TITLE_CHARS = CONTENT_W // (CHAR_ADVANCE * TITLE_SCALE)
MAX_CAPTION_CHARS = CONTENT_W // (CHAR_ADVANCE * CAPTION_SCALE)

# ---------------------------------------------------------------------------
# Story data: six cards covering five real early-December-2026 stories
# (Ukraine military strikes and the Brussels NATO diplomacy response are
# split into two cards for breadth).
# ---------------------------------------------------------------------------

ACCENT_RED = (235, 90, 70)
ACCENT_BLUE = (70, 130, 235)
ACCENT_GOLD = (235, 185, 60)
ACCENT_AMBER = (240, 150, 40)
ACCENT_CRIMSON = (225, 60, 60)
ACCENT_PURPLE = (175, 110, 230)

STORIES = [
    {
        "title": "GULF CONFLICT",
        "lines": [
            "HOUTHI MISSILE HITS RIYADH",
            "DEBRIS WOUNDS 4 IN OLAYA TOWER",
            "SAUDI FACES MORE HOUTHI STRIKES",
        ],
        "accent": ACCENT_RED,
        "icon": "missile",
    },
    {
        "title": "UKRAINE WAR",
        "lines": [
            "RUSSIAN DRONES HIT KYIV CITY",
            "GERMAN EMBASSY DAMAGED IN RAID",
            "AT LEAST 8 KILLED ACROSS KYIV",
        ],
        "accent": ACCENT_BLUE,
        "icon": "drone",
    },
    {
        "title": "NATO DIPLOMACY",
        "lines": [
            "FOREIGN MINISTERS MEET IN BRUSSELS",
            "RUBIO WARNS WAR COULD SPREAD",
            "POLAND WANTS MISSILES INTERCEPTED",
        ],
        "accent": ACCENT_GOLD,
        "icon": "table",
    },
    {
        "title": "PAPUA UNREST",
        "lines": [
            "INDONESIA UNREST DEATH TOLL 10",
            "MORE KILLINGS REPORTED IN NDUGA",
            "BUILDINGS BURNED IN THREE CITIES",
        ],
        "accent": ACCENT_AMBER,
        "icon": "flame",
    },
    {
        "title": "JAPAN - CHINA",
        "lines": [
            "JAPAN SCRAMBLES FIGHTER JETS",
            "CHINESE H-6 BOMBER SPOTTED NEARBY",
            "BEIJING CITES JAPAN PROVOCATIONS",
        ],
        "accent": ACCENT_CRIMSON,
        "icon": "jets",
    },
    {
        "title": "KOREA - CHINA",
        "lines": [
            "KIM VISITS BEIJING FOR SUMMIT",
            "KIM AND XI PLEDGE CLOSER TIES",
            "NO MENTION OF DENUCLEARIZATION",
        ],
        "accent": ACCENT_PURPLE,
        "icon": "summit",
    },
]


def _check_text_fits():
    """Fail loudly (rather than silently overflow a card) if any caption
    or title would exceed the card's available text width."""
    for story in STORIES:
        title = story["title"]
        assert len(title) <= MAX_TITLE_CHARS, (
            f"title too long: {title!r} ({len(title)} > {MAX_TITLE_CHARS})")
        for line in story["lines"]:
            assert len(line) <= MAX_CAPTION_CHARS, (
                f"caption too long: {line!r} ({len(line)} > {MAX_CAPTION_CHARS})")


# ---------------------------------------------------------------------------
# Icon drawing: small abstract geometric icons built from circles,
# rectangles and triangles, drawn in white on top of the card's accent
# color, inside an ICON_BOX x ICON_BOX square at (ix, iy).
# ---------------------------------------------------------------------------


def draw_icon(buf, ix, iy, kind, accent):
    fill_rect(buf, WIDTH, HEIGHT, ix, iy, ICON_BOX, ICON_BOX, accent)
    w = COLOR_WHITE
    cx, cy = ix + ICON_BOX // 2, iy + ICON_BOX // 2

    if kind == "missile":
        # an intercepted missile: a triangle streaking up, burst circle
        fill_triangle(buf, WIDTH, HEIGHT,
                      (ix + 14, iy + 46), (ix + 26, iy + 10), (ix + 30, iy + 46), w)
        fill_circle(buf, WIDTH, HEIGHT, ix + 40, iy + 16, 9, w)
    elif kind == "drone":
        # a building struck from above by a drone
        fill_rect(buf, WIDTH, HEIGHT, ix + 14, iy + 26, 28, 24, w)
        fill_circle(buf, WIDTH, HEIGHT, ix + 28, iy + 14, 7, w)
        fill_triangle(buf, WIDTH, HEIGHT,
                      (ix + 22, iy + 24), (ix + 34, iy + 24), (ix + 28, iy + 16), w)
    elif kind == "table":
        # a diplomatic meeting: building block plus a globe-like circle
        fill_rect(buf, WIDTH, HEIGHT, ix + 10, iy + 30, 36, 18, w)
        fill_triangle(buf, WIDTH, HEIGHT,
                      (ix + 10, iy + 30), (ix + 46, iy + 30), (ix + 28, iy + 12), w)
        fill_circle(buf, WIDTH, HEIGHT, ix + 28, iy + 44, 4, accent)
    elif kind == "flame":
        # unrest / fire: a flame triangle above a burning building block
        fill_rect(buf, WIDTH, HEIGHT, ix + 12, iy + 38, 32, 14, w)
        fill_triangle(buf, WIDTH, HEIGHT,
                      (ix + 18, iy + 38), (ix + 38, iy + 38), (ix + 28, iy + 10), w)
    elif kind == "jets":
        # two fighter jets scrambling
        fill_triangle(buf, WIDTH, HEIGHT,
                      (ix + 8, iy + 42), (ix + 30, iy + 42), (ix + 24, iy + 14), w)
        fill_triangle(buf, WIDTH, HEIGHT,
                      (ix + 26, iy + 48), (ix + 48, iy + 48), (ix + 42, iy + 24), w)
    elif kind == "summit":
        # two leaders meeting: two overlapping circles
        fill_circle(buf, WIDTH, HEIGHT, cx - 10, cy, 15, w)
        fill_circle(buf, WIDTH, HEIGHT, cx + 10, cy, 15, w)
        fill_circle(buf, WIDTH, HEIGHT, cx, cy, 9, accent)
    else:
        fill_circle(buf, WIDTH, HEIGHT, cx, cy, 18, w)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render():
    _check_text_fits()
    buf = new_buffer(WIDTH, HEIGHT, COLOR_BG)

    # Title bar
    fill_rect(buf, WIDTH, HEIGHT, 0, 0, WIDTH, TITLE_H, COLOR_TITLEBAR)
    title_text = "WORLD NEWS"
    title_scale = 6
    tw = text_width(title_text, title_scale)
    draw_text(buf, WIDTH, HEIGHT, (WIDTH - tw) // 2, 14, title_text, title_scale, COLOR_WHITE)
    date_text = "4 DECEMBER 2026"
    date_scale = 3
    dw = text_width(date_text, date_scale)
    draw_text(buf, WIDTH, HEIGHT, (WIDTH - dw) // 2, 14 + GLYPH_H * title_scale + 8,
              date_text, date_scale, COLOR_DATE)
    fill_rect(buf, WIDTH, HEIGHT, 0, TITLE_H - 3, WIDTH, 3, COLOR_CARD_BORDER)

    # Cards
    for idx, story in enumerate(STORIES):
        row = idx // COLS
        col = idx % COLS
        card_x = MARGIN + col * (CARD_W + GRID_GAP)
        card_y = GRID_TOP + row * (CARD_H + GRID_GAP)

        fill_rect(buf, WIDTH, HEIGHT, card_x, card_y, CARD_W, CARD_H, COLOR_CARD_BG)
        fill_rect(buf, WIDTH, HEIGHT, card_x, card_y, CARD_W, 2, COLOR_CARD_BORDER)
        fill_rect(buf, WIDTH, HEIGHT, card_x, card_y, 2, CARD_H, COLOR_CARD_BORDER)
        fill_rect(buf, WIDTH, HEIGHT, card_x + CARD_W - 2, card_y, 2, CARD_H, COLOR_CARD_BORDER)
        fill_rect(buf, WIDTH, HEIGHT, card_x, card_y + CARD_H - 2, CARD_W, 2, COLOR_CARD_BORDER)

        accent = story["accent"]
        fill_rect(buf, WIDTH, HEIGHT, card_x, card_y, ACCENT_W, CARD_H, accent)

        content_x = card_x + ACCENT_W + PAD
        content_y = card_y + PAD

        draw_icon(buf, content_x, content_y, story["icon"], accent)

        title_y = content_y + ICON_BOX + 10
        draw_text(buf, WIDTH, HEIGHT, content_x, title_y, story["title"],
                  TITLE_SCALE, COLOR_WHITE)

        caption_y = title_y + GLYPH_H * TITLE_SCALE + 10
        for i, line in enumerate(story["lines"]):
            draw_text(buf, WIDTH, HEIGHT, content_x, caption_y + i * LINE_H,
                      line, CAPTION_SCALE, COLOR_WHITE)

    return buf


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "entry.png")
    buf = render()
    write_png(out_path, WIDTH, HEIGHT, buf)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
