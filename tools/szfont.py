#!/usr/bin/env python3
"""Shizuku W95 English font: To Heart 1997 Latin glyphs added to the game's KNJ_ALL.KNJ.

KNJ: 24x24 1bpp glyphs, 72 bytes each, no header, stored as three 8-pixel-wide column strips
of 24 bytes (left strip rows 0-23, then middle, then right; DrawGlyph_40bfe0). The To Heart
KNJ is row-major (3 bytes per row) and is converted; text code c (2-byte 0x80|hi, lo in the
script, 15-bit value) draws glyph c-1, code 0 draws nothing.
English codes:  regular 0x800 + ASCII (To Heart font.KNJ glyphs),
                italic (delusion text) 0x900 + ASCII, rendered from a real italic TTF face
                (--italic, default fonts/NotoSerif-ExtraBoldItalic.ttf) at the size whose capitals match
                the To Heart glyphs' cap height.
Widths: one byte per text code (0..NCODE-1), used by the VWF patch; Japanese codes keep 24.

  szfont.py OUT.knj OUT_widths.bin [--preview "text" out.png]
"""
import os, sys, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from leafpak import Pak

ROOT = os.path.normpath(os.path.join(HERE, '..'))
import config
TH_KNJ = config.path('toheart_font', 'font.KNJ')
TH_W = config.path('toheart_font', 'font_widths.bin')
PAK = config.path('w95_game', 'MAX_DATA.PAK')

BPG = 72
REG, ITA = 0x800, 0x900
NCODE = 0xA00
BASELINE = 16          # last ink row of capitals in the To Heart font
ITALIC_TTF = os.path.join(ROOT, 'fonts', 'NotoSerif-ExtraBoldItalic.ttf')
TILDE_TTF = os.path.join(ROOT, 'fonts', 'NotoSerif-ExtraBold.ttf')

# To Heart text index of each Latin character (tl-tools/knjfont.py CHARMAP); glyph = index-1
TH_MAP = {' ': 0x00}
TH_MAP.update({chr(65+i): 0x02+i for i in range(26)})
TH_MAP.update({chr(97+i): 0x1C+i for i in range(26)})
TH_MAP.update({chr(48+i): 0x36+i for i in range(10)})
TH_MAP.update({'(': 0xE7, ')': 0xE8, '?': 0xE9, '!': 0xEA, ':': 0xEB, '-': 0xEC, '.': 0xF1,
               ',': 0xF2, "'": 0xA8D, '*': 0xA9B, '"': 0xAA7, '%': 0xA9A, '/': 0xA98, '&': 0xA94})


def rows_of(g):
    return [int.from_bytes(g[y*3:y*3+3], 'big') for y in range(24)]


def glyph_of(rows):
    """rows (24-bit ints, MSB = left) -> Shizuku column-strip glyph"""
    return bytes((rows[y] >> (16 - 8*b)) & 0xFF for b in range(3) for y in range(24))


def rows_of_sz(g):
    return [(g[y] << 16) | (g[24+y] << 8) | g[48+y] for y in range(24)]


def th_glyphs():
    d = open(TH_KNJ, 'rb').read(); w = open(TH_W, 'rb').read()
    out = {}
    for ch, idx in TH_MAP.items():
        if idx == 0:
            out[ch] = ([0]*24, w[0])
        else:
            out[ch] = (rows_of(d[(idx-1)*BPG:idx*BPG]), w[idx])
    # ';' = top dot of ':' + tail of ','
    colon, comma = out[':'][0], out[','][0]
    out[';'] = (colon[:13] + comma[13:], out[','][1])
    # '~': not in the To Heart font; rendered from the face its Latin glyphs come from,
    # Noto Serif ExtraBold, at the To Heart cap height
    out['~'] = render_italic(TILDE_TTF, '~', cap_height(out))['~']
    return out


def cap_height(rows_by_char):
    tops = []
    for ch in 'HIEFT':
        rows = rows_by_char[ch][0]
        tops.append(next(y for y in range(24) if rows[y]))
    return BASELINE + 1 - min(tops)


def render_italic(ttf, chars, cap):
    """-> {char: (rows, advance)} rendered from a TTF, baseline on BASELINE, 1bpp threshold"""
    from PIL import Image, ImageDraw, ImageFont
    S = 8
    size = 24
    for _ in range(40):            # find the size whose 'H' ink height == cap
        f = ImageFont.truetype(ttf, size * S)
        b = f.getbbox('H')
        h = (b[3] - b[1]) / S
        if abs(h - cap) < 0.25: break
        size *= cap / h
    f = ImageFont.truetype(ttf, size * S)
    asc = f.getmetrics()[0]
    out = {}
    for ch in chars:
        adv = int(round(f.getlength(ch) / S))
        if ch == ' ':
            out[ch] = ([0]*24, adv); continue
        im = Image.new('L', (24*S, 24*S), 0)
        ImageDraw.Draw(im).text((S, (BASELINE + 1)*S - asc), ch, font=f, fill=255)
        im = im.resize((24, 24), Image.BOX)
        px = im.load()
        rows = [sum(1 << (23-x) for x in range(24) if px[x, y] >= 112) for y in range(24)]
        out[ch] = (rows, adv + 1)
    return out


def build(italic_ttf=ITALIC_TTF):
    base = Pak(PAK).get('knj_all.knj')
    nglyph = NCODE - 1
    font = bytearray(base) + bytes(nglyph*BPG - len(base))
    widths = bytearray([24]*NCODE)
    reg = th_glyphs()
    ita = render_italic(italic_ttf, reg.keys(), cap_height(reg))
    for off, glyphs in ((REG, reg), (ITA, ita)):
        for ch, (rows, w) in glyphs.items():
            code = off + ord(ch)
            font[(code-1)*BPG:code*BPG] = glyph_of(rows)
            widths[code] = w
    for n in range(1, 8):                   # blank spacers REG+1..7, n px (szexetext credits)
        widths[REG + n] = n
    return bytes(font), bytes(widths)


def charset():
    """the characters the English font has (To Heart's Latin set)"""
    return set(TH_MAP) | {';', '~'}


def preview(font, widths, text, path):
    from PIL import Image
    W = 640; im = Image.new('L', (W, 40), 0); px = im.load(); x = 8; ital = False; i = 0
    while i < len(text):
        if text.startswith('<i>', i): ital = True; i += 3; continue
        if text.startswith('</i>', i): ital = False; i += 4; continue
        code = (ITA if ital else REG) + ord(text[i]); i += 1
        g = rows_of_sz(font[(code-1)*BPG:code*BPG])
        for y in range(24):
            for xx in range(24):
                if (g[y] >> (23-xx)) & 1 and x+xx < W:
                    px[x+xx, y+8] = 255
        x += widths[code]
    im.save(path)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('knj'); ap.add_argument('widths')
    ap.add_argument('--italic', default=ITALIC_TTF, help='italic TTF/OTF face for <i> text')
    ap.add_argument('--preview', nargs=2, metavar=('TEXT', 'PNG'))
    a = ap.parse_args()
    f, w = build(a.italic)
    open(a.knj, 'wb').write(f); open(a.widths, 'wb').write(w)
    if a.preview:
        preview(f, w, a.preview[0], a.preview[1])
