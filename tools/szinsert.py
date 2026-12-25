#!/usr/bin/env python3
"""Shizuku W95 inserter: English from map/scnNNN.tsv -> W95 script text blocks.

Each W95 block is rebuilt from its own token stream: commands stay where they are, the
Japanese text of every mapped group of segments is replaced by the row's English, the
group's last segment keeps its own end code (\\p\\n / \\c / \\e). English is word-wrapped
by pixel width (VWF widths) and paged when a page would pass MAX_LINES.

English markup in the TSV: @ = wait for key (mid line), <i>..</i> = italic (delusion text),
\\n = forced line break. Rows with empty EN keep the Japanese.
Voices (szvoice.py): {vN} before a row's @-segment becomes text code VOICE_CODE + N, which
the patched drawers (patches/voice.c) play as VOICE/NNNN.WAV and draw as nothing.

  szinsert.py                 build all scenes, print stats
  szinsert.py 4 --dump        show the rebuilt text of scene 4
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from leafpak import Pak, split_scn, lzs2_compress
import sztext as S
import szfont
import szvoice

ROOT = os.path.normpath(os.path.join(HERE, '..'))
import config
MAP = config.get('map') or os.path.join(ROOT, 'map')

X0, MAXW = 16, 576          # text origin x, usable line width in px (engine wraps at x>591)
MAX_LINES = 13              # rows per page (y 10 + 30*n inside the 400 px window)
WAIT, NEWLINE, PAGE, END = b'k', b'r', b'p', b'$'
VOICE_CODE = 0x6000         # text codes 0x6000 + clip (patches/voice.c)


def voice_marks():
    return szvoice.table()[0] if VOICES else {}


VOICES = True


def read_map(n):
    p = os.path.join(MAP, 'scn%03d.tsv' % n)
    rows = {}
    if not os.path.exists(p):
        return rows
    voices = voice_marks().get(n, {})
    for ln in open(p, encoding='utf-8').read().splitlines()[1:]:
        f = ln.split('\t')
        if len(f) < 5:
            continue
        ref, en = f[1], f[4].replace('\\N', '\n')
        if en and f[0] in voices:
            en = szvoice.inject(en, voices[f[0]])
        b, _, segs = ref.partition('.')
        a, _, z = segs.partition('-')
        rows[(int(b), int(a))] = (int(z or a), en)
    return rows


class Encoder:
    def __init__(self, widths, charset):
        self.w = widths; self.cs = charset; self.missing = {}

    def units(self, text):
        """English -> list of ('w', [codes...]) words, ('sp', code), ('wait',), ('br',)"""
        out = []; ital = False; word = []; i = 0
        def flush():
            nonlocal word
            if word: out.append(('w', word)); word = []
        while i < len(text):
            if text.startswith('<i>', i): ital = True; i += 3; continue
            if text.startswith('</i>', i): ital = False; i += 4; continue
            if text.startswith('\\n', i) or text[i] == '\n':
                flush(); out.append(('br',)); i += 2 if text[i] == '\\' else 1; continue
            if text.startswith('{v', i) and '}' in text[i:i + 8]:
                j = text.index('}', i)
                word.append(('voice', int(text[i + 2:j]))); i = j + 1; continue
            c = text[i]; i += 1
            if c == '@':
                word.append(('wait',)); continue
            if c not in self.cs:
                self.missing[c] = self.missing.get(c, 0) + 1; c = '?'
            code = (szfont.ITA if ital else szfont.REG) + ord(c)
            if c == ' ':
                flush(); out.append(('sp', code))
            else:
                word.append(code)
        flush()
        return out

    def width(self, word):
        return sum(self.w[c] for c in word if not isinstance(c, tuple))

    def layout(self, text, x, line):
        """-> (bytes, x, line) continuing a page at pen x / line count"""
        out = bytearray(); pend_sp = None
        def code(c):
            return bytes((0x80 | c >> 8, c & 0xFF))
        def newline():
            nonlocal x, line
            line += 1; x = X0
            if line >= MAX_LINES:           # full page: the page code waits, then clears (page.c)
                out.extend(page_break(out)); line = 0
            else:
                out.extend(NEWLINE)
        for u in self.units(text):
            if u[0] == 'br':
                newline(); pend_sp = None
            elif u[0] == 'sp':
                pend_sp = u[1]
            else:
                ww = self.width(u[1]) + (self.w[pend_sp] if pend_sp and x > X0 else 0)
                if x > X0 and x - X0 + ww > MAXW:
                    newline(); pend_sp = None
                if pend_sp and x > X0:
                    out += code(pend_sp); x += self.w[pend_sp]
                pend_sp = None
                for c in u[1]:
                    if isinstance(c, tuple) and c[0] == 'voice':
                        out += code(VOICE_CODE + c[1])
                    elif isinstance(c, tuple):
                        out.extend(WAIT)
                    else:
                        out += code(c); x += self.w[c]
        return bytes(out), x, line


def page_break(out):
    """a line end that would pass the last row: a page code instead (it waits for the click
    itself, so it replaces the segment's own pause; patches/page.c clears the page)"""
    if out.endswith(WAIT):
        del out[-len(WAIT):]
    return PAGE


def rebuild_block(blk, bi, rows, enc):
    """-> new block bytes (blk unchanged if no English for it)"""
    toks = list(S.tokens(blk))
    # segment ids per token, mirroring sztext.segments()
    seg_of = [None]*len(toks); term = [False]*len(toks)
    si = 0; has_text = False; start = 0; i = 0
    while i < len(toks):
        t = toks[i]
        if t[0] == 't':
            has_text = True
        elif t[1] in ('p', 'P') and i+1 < len(toks) and toks[i+1][0] == 'c' and toks[i+1][1] in ('n', 'N'):
            if has_text:
                for k in range(start, i+2): seg_of[k] = si
                term[i] = term[i+1] = True; si += 1
            has_text = False; start = i + 2; i += 2; continue
        elif t[1] in ('c', 'e'):
            if has_text:
                for k in range(start, i+1): seg_of[k] = si
                term[i] = True; si += 1
            has_text = False; start = i + 1
        i += 1
    if has_text:
        for k in range(start, len(toks)): seg_of[k] = si
    if not any((bi, s) in rows and rows[(bi, s)][1] for s in range(si + 1)):
        return blk
    # group membership: segment -> (first, last, en)
    group = {}
    for (b, a), (z, en) in rows.items():
        if b == bi and en:
            for s in range(a, z+1): group[s] = (a, z, en)
    out = bytearray(); x = X0; line = 0; done = set()
    for k, t in enumerate(toks):
        s = seg_of[k]; g = group.get(s) if s is not None else None
        if g is None:
            if t[0] == 'c' and t[1] in ('n', 'N') and line + 1 >= MAX_LINES:
                out += page_break(out); x = X0; line = 0
                continue
            out += t[-1]
            if t[0] == 'c' and t[1] in ('n', 'N'): x = X0; line += 1
            elif t[0] == 'c' and t[1] in ('c', 'e'): x = X0; line = 0
            elif t[0] == 't': x += 24
            continue
        a, z, en = g
        if t[0] == 'c' and t[1] in ('n', 'N') and not term[k] and not any(
                toks[j][0] == 't' for j in range(k+1, len(toks)) if seg_of[j] == s):
            if a in done:                   # trailing line break of the segment (choices): keep
                out += t[-1]; x = X0; line += 1
                continue
        if t[0] == 't' or (t[0] == 'c' and t[1] in S.SIMPLE and not term[k]):
            if a not in done:
                done.add(a)
                b_, x, line = enc.layout(en, x, line)
                out += b_
            continue
        if term[k]:
            if s != z:
                continue                    # end codes inside a merged group are dropped
            if t[1] in ('n', 'N') and line + 1 >= MAX_LINES:
                out += page_break(out); x = X0; line = 0
                continue
            out += t[-1]
            if t[1] in ('n', 'N'): x = X0; line += 1
            if t[1] in ('c', 'e'): x = X0; line = 0
            continue
        out += t[-1]                        # command inside a segment: keep
    return bytes(out)


def without_visuals(raw, have):
    """raw scnNNN.dat with its VISUAL commands whose visNN.lfg is not in HAVE (pak names)
    left out. For scn205 (vis30-36, which no release of the game has; debug builds only):
    other scenes use VISUAL 21 and 28, which the EXE draws without a file"""
    _, text = split_scn(raw)
    blks, tail = S.split(text)
    new = [b''.join(t[-1] for t in S.tokens(b)
                    if not (t[0] == 'c' and t[1] in ('VISUAL', 'visual') and 'vis%s.lfg' % t[2][:2].decode() not in have))
           for b in blks]
    if new == blks:
        return raw
    plain = S.build(new, tail)
    tp = struct.unpack_from('<H', raw, 2)[0] * 16
    body = raw[:tp] + struct.pack('<I', len(plain)) + lzs2_compress(plain)
    return body + bytes(-len(body) % 16)


def build_scene(raw, rows, enc):
    """raw scnNNN.dat -> new raw (same object if unchanged)"""
    _, text = split_scn(raw)
    blks, tail = S.split(text)
    new = [rebuild_block(b, i, rows, enc) for i, b in enumerate(blks)]
    if new == blks:
        return raw
    plain = S.build(new, tail)
    tp = struct.unpack_from('<H', raw, 2)[0] * 16
    body = raw[:tp] + struct.pack('<I', len(plain)) + lzs2_compress(plain)
    return body + bytes(-len(body) % 16)


def main(argv):
    font, widths = szfont.build()
    enc = Encoder(widths, szfont.charset())
    pk = Pak(config.path('w95_game', 'MAX_DATA.PAK'))
    scenes = [int(a) for a in argv if a.isdigit()] or \
        sorted(int(nm[3:6]) for nm, _, _ in pk.files if nm.startswith('scn'))
    changed = 0
    for n in scenes:
        raw = pk.get('scn%03d.dat' % n)
        new = build_scene(raw, read_map(n), enc)
        changed += new is not raw
        if '--dump' in argv:
            font_jp = S.load_font()
            en_font = {0x8000 | szfont.REG + c: chr(c) for c in range(32, 127)}
            en_font.update({0x8000 | szfont.ITA + c: chr(c) for c in range(32, 127)})
            en_font.update(font_jp)
            for i, b in enumerate(S.blocks(split_scn(new)[1])):
                print('{BLOCK:%d}' % i, S.render(b, en_font))
    print('scenes changed %d/%d' % (changed, len(scenes)))
    if enc.missing:
        print('missing glyphs:', enc.missing)


if __name__ == '__main__':
    main(sys.argv[1:])
