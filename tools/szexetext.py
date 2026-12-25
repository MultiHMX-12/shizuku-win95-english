#!/usr/bin/env python3
"""Shizuku W95 EXE text: extract to map/exe.tsv, and the data the inserter needs.

Kinds of row (column `kind`):
  font     a game-font string in .data (script codes: s0, X..Y.., glyphs, r, k, p, $), drawn by
           the game's text routine. Found as targets of .reloc entries; the English copy goes to
           a new section and every reference is repointed, so length is free.
  credit   one line of the staff roll (one block at 0x414350, 14 screens split by '#'); the
           English line is re-centred on the Japanese one.
  sjis     a Shift-JIS C string (message boxes, window title), repointed the same way.
  menu     a MAX_MENU item (window menu bar), rebuilt into a new resource section.
  dialog   a MAX_DIALOG text (settings dialog), same.
The game logo and other images are not touched.

TSV columns: id  kind  addr  flag  JP  EN
  flag  pc98   English from the PC-98 English patch's PC98 patch (files/write/Script.txt)
        draft  new translation, to review
  EN markup (font/credit): plain text; in multi-page font strings (the teaser) '|' = wait for
  a key + new line, as the Japanese \\p\\n.

  szexetext.py            (re)write map/exe.tsv, keeping any EN already in it
"""
import os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sztext as S
import szfont

ROOT = os.path.normpath(os.path.join(HERE, '..'))
try:
    import config
    MAPDIR = config.get('map') or os.path.join(ROOT, 'map')
except ImportError:
    MAPDIR = os.path.join(ROOT, 'map')
EXE = config.path('w95_game', 'SIZUKU.EXE')
TSV = os.path.join(MAPDIR, 'exe.tsv')
BASE = 0x400000
CREDITS, CREDITS_END = 0x414350, 0x4146F8
DATA = (0x413000, 0x415C00)

# ----------------------------------------------------------------------------- PE helpers
def sections(d):
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    n = struct.unpack_from('<H', d, pe + 6)[0]
    first = pe + 24 + struct.unpack_from('<H', d, pe + 20)[0]
    return [(bytes(d[o:o+8]).rstrip(b'\0'),) + struct.unpack_from('<IIII', d, o + 8)
            for o in (first + 40*i for i in range(n))]


def off(d, va):
    for _, vs, rva, rs, ro in sections(d):
        if rva <= va - BASE < rva + max(vs, rs):
            return va - BASE - rva + ro
    return None


def relocs(d):
    """-> {target VA: [site VA, ...]} for every HIGHLOW fixup"""
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    rva, size = struct.unpack_from('<II', d, pe + 24 + 96 + 8*5)
    o = off(d, BASE + rva); end = o + size; out = {}
    while o < end:
        page, bs = struct.unpack_from('<II', d, o)
        if not bs: break
        for k in range((bs - 8)//2):
            e = struct.unpack_from('<H', d, o + 8 + 2*k)[0]
            if e >> 12 == 3:
                site = BASE + page + (e & 0xFFF); so = off(d, site)
                if so is not None:
                    out.setdefault(struct.unpack_from('<I', d, so)[0], []).append(site)
        o += bs
    return out

# ----------------------------------------------------------------------------- W95 string codec
ARG1 = set(b'sfbd')
ARG0 = set(b'xrmkKp<>{}QF')


def tokens(b, i=0):
    """W95 text-routine tokens from b[i:] up to and including '$' -> list of (kind, raw)"""
    out = []
    while i < len(b):
        c = b[i]
        if c & 0x80:
            out.append(('t', b[i:i+2])); i += 2
        elif c == 0x24:
            out.append(('end', b[i:i+1])); return out
        elif c in ARG1:
            out.append(('c', b[i:i+2])); i += 2
        elif c in b'XY':
            j = i + 1
            while j < len(b) and 0x30 <= b[j] <= 0x39: j += 1
            out.append(('c', b[i:j])); i = j
        elif c in ARG0:
            out.append(('c', b[i:i+1])); i += 1
        else:
            return None
    return None


def jp(toks, font):
    s = []
    for k, raw in toks:
        if k == 't':
            s.append(font.get((raw[0] << 8) | raw[1], '{%s}' % raw.hex()))
        elif raw in (b'k', b'K'):
            s.append('|' if False else '\\p')
        elif raw in (b'r', b'm'):
            s.append('\\n')
        elif raw == b'p':
            s.append('\\c')
    return ''.join(s)

# ----------------------------------------------------------------------------- resources
def res_tree(d):
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    rva, size = struct.unpack_from('<II', d, pe + 24 + 96 + 16)
    ro = off(d, BASE + rva)
    def walk(o):
        _, _, _, _, nn, ni = struct.unpack_from('<IIHHHH', d, ro + o)
        ents = []
        for i in range(nn + ni):
            name, ptr = struct.unpack_from('<II', d, ro + o + 16 + 8*i)
            if name & 0x80000000:
                no = ro + (name & 0x7FFFFFFF); ln = struct.unpack_from('<H', d, no)[0]
                name = d[no+2:no+2+2*ln].decode('utf-16le')
            if ptr & 0x80000000:
                ents.append((name, walk(ptr & 0x7FFFFFFF)))
            else:
                drva, dsz, cp, _ = struct.unpack_from('<IIII', d, ro + ptr)
                o2 = off(d, BASE + drva)
                ents.append((name, (bytes(d[o2:o2+dsz]), cp)))
        return ents
    return walk(0)


def res_find(tree, *path):
    node = tree
    for p in path:
        node = dict(node)[p]
    return node


def menu_items(data):
    """MENUTEMPLATE -> list of (flags, id or None, text)"""
    i = 4; out = []
    while i < len(data):
        fl = struct.unpack_from('<H', data, i)[0]; i += 2
        mid = None
        if not fl & 0x10:
            mid = struct.unpack_from('<H', data, i)[0]; i += 2
        j = i
        while data[j:j+2] != b'\0\0': j += 2
        out.append((fl, mid, data[i:j].decode('utf-16le'))); i = j + 2
    return out


def menu_build(data, texts):
    items = menu_items(data); out = bytearray(data[:4])
    for (fl, mid, _), t in zip(items, texts):
        out += struct.pack('<H', fl)
        if mid is not None: out += struct.pack('<H', mid)
        out += t.encode('utf-16le') + b'\0\0'
    return bytes(out)


def _sz(data, i):
    """sz_Or_Ord at i -> (value, next i)"""
    if data[i:i+2] == b'\xff\xff':
        return struct.unpack_from('<H', data, i+2)[0], i + 4
    j = i
    while data[j:j+2] != b'\0\0': j += 2
    return data[i:j].decode('utf-16le'), j + 2


def dialog_parse(data):
    """classic DLGTEMPLATE -> (header fields..., [items]) as a re-buildable structure"""
    style, exs, n, x, y, cx, cy = struct.unpack_from('<IIHhhhh', data, 0)
    i = 18
    menu, i = _sz(data, i); cls, i = _sz(data, i); title, i = _sz(data, i)
    font = None
    if style & 0x40:
        pt = struct.unpack_from('<H', data, i)[0]; i += 2
        face, i = _sz(data, i); font = (pt, face)
    items = []
    for _ in range(n):
        i = (i + 3) & ~3
        st, ex, ix, iy, icx, icy, iid = struct.unpack_from('<IIhhhhH', data, i); i += 18
        icls, i = _sz(data, i); txt, i = _sz(data, i)
        extra = struct.unpack_from('<H', data, i)[0]; i += 2
        xb = data[i:i+extra]; i += extra
        items.append([st, ex, ix, iy, icx, icy, iid, icls, txt, xb])
    return [style, exs, x, y, cx, cy, menu, cls, title, font, items]


def _wsz(v):
    if isinstance(v, int):
        return struct.pack('<HH', 0xFFFF, v)
    return v.encode('utf-16le') + b'\0\0'


def dialog_build(p):
    style, exs, x, y, cx, cy, menu, cls, title, font, items = p
    out = bytearray(struct.pack('<IIHhhhh', style, exs, len(items), x, y, cx, cy))
    out += _wsz(menu) + _wsz(cls) + _wsz(title)
    if font:
        out += struct.pack('<H', font[0]) + _wsz(font[1])
    for st, ex, ix, iy, icx, icy, iid, icls, txt, xb in items:
        out += bytes(-len(out) % 4)
        out += struct.pack('<IIhhhhH', st, ex, ix, iy, icx, icy, iid) + _wsz(icls) + _wsz(txt)
        out += struct.pack('<H', len(xb)) + xb
    return bytes(out)

# ----------------------------------------------------------------------------- extraction
SJIS = [0x4133E4, 0x41341C, 0x41355C, 0x4135B4, 0x4135F8, 0x413AC8, 0x413AF8, 0x413E5C,
        0x413E94, 0x413EAC, 0x413ED0, 0x413EE4, 0x413EF0, 0x413F24, 0x413F44, 0x413F74,
        0x413F88, 0x413FBC, 0x413FDC, 0x4141C4, 0x4141D4, 0x4142E8, 0x414308,
        0x414320, 0x414330]
# not 0x414300: its first 8 bytes "LEAFCODE" are the image signature FUN_0040d9b0 checks
FONT_SKIP = {0x414AF8}     # "ＮＯ．００": the digits are rewritten at run time


def extract():
    d = open(EXE, 'rb').read(); font = S.load_font(); refs = relocs(d)
    rows = []
    for t in sorted(refs):
        if not (DATA[0] <= t < DATA[1]) or CREDITS <= t < CREDITS_END or t in FONT_SKIP:
            continue
        o = off(d, t); tk = tokens(d, o)
        if not tk or not any(k == 't' for k, _ in tk) or d[o] not in b'sxX' and not d[o] & 0x80:
            continue
        if any(k == 't' and ((r[0] << 8) | r[1]) not in font for k, r in tk):
            continue
        rows.append(('font', t, jp(tk, font)))
    o = off(d, CREDITS); i = o; end = off(d, CREDITS_END)
    while i < end:
        if d[i] == 0x23:
            i += 1; continue
        tk = tokens(d, i)
        rows.append(('credit', BASE + (i - o) + (CREDITS - BASE), jp(tk, font)))
        i += sum(len(r) for _, r in tk)
    for a in SJIS:
        so = off(d, a); e = d.index(b'\0', so)
        rows.append(('sjis', a, d[so:e].decode('cp932').replace('\n', '\\n')))
    tree = res_tree(d)
    for k, (fl, mid, txt) in enumerate(menu_items(res_find(tree, 4, 'MAX_MENU', 1041)[0])):
        if txt:
            rows.append(('menu', k, txt))
    dp = dialog_parse(res_find(tree, 5, 'MAX_DIALOG', 1041)[0])
    rows.append(('dialog', 'title', dp[8]))
    for k, it in enumerate(dp[10]):
        if isinstance(it[8], str) and it[8]:
            rows.append(('dialog', k, it[8]))
    return rows

# ----------------------------------------------------------------------------- prefill
PC98 = {}   # JP -> English prefills for write_map (empty here)
DRAFT = {}   # JP -> English prefills for write_map (empty here)


DRAFT_ID = {}   # the 次回予告 teaser pages (Kizuato) stay Japanese unless translated by hand


def norm(s):
    return s.replace('\\n', '').strip('　 ')


def prefill(jp_text):
    k = jp_text.replace('\\n', '') if jp_text not in DRAFT else jp_text
    for table, flag in ((PC98, 'pc98'), (DRAFT, 'draft')):
        for cand in (jp_text, k, norm(jp_text)):
            if cand in table:
                return table[cand], flag
    return '', ''


def rid(kind, addr):
    return '%s_%s' % (kind, ('%x' % addr) if isinstance(addr, int) and kind != 'menu' and kind != 'dialog' else addr)


def read_tsv(path=TSV):
    rows = {}
    if os.path.exists(path):
        for ln in open(path, encoding='utf-8').read().splitlines()[1:]:
            f = ln.split('\t')
            if len(f) >= 6:
                rows[f[0]] = f
    return rows


def write_map():
    old = read_tsv()
    with open(TSV, 'w', encoding='utf-8', newline='\n') as f:
        f.write('id\tkind\taddr\tflag\tJP\tEN\n')
        n = 0
        for kind, addr, j in extract():
            i = rid(kind, addr)
            if i in old and old[i][5]:
                flag, en = old[i][3], old[i][5]
            elif i in DRAFT_ID:
                en, flag = DRAFT_ID[i], 'draft'
            else:
                en, flag = prefill(j)
            a = '%x' % addr if isinstance(addr, int) and kind not in ('menu', 'dialog') else str(addr)
            f.write('\t'.join((i, kind, a, flag, j, en)) + '\n'); n += 1
    print(TSV, n, 'rows')


if __name__ == '__main__':
    write_map()

# ----------------------------------------------------------------------------- insertion
def _codes(enc, text):
    """English -> glyph bytes (no wrapping); '@' not used here"""
    out = bytearray()
    for u in enc.units(text):
        if u[0] == 'sp':
            out += bytes((0x80 | u[1] >> 8, u[1] & 0xFF))
        elif u[0] == 'w':
            for c in u[1]:
                if not isinstance(c, tuple):
                    out += bytes((0x80 | c >> 8, c & 0xFF))
    return bytes(out)


def _width(enc, text):
    w = 0
    for u in enc.units(text):
        if u[0] == 'sp': w += enc.w[u[1]]
        elif u[0] == 'w': w += enc.width(u[1])
    return w


def _split(tk):
    """tokens -> (prefix raw, suffix raw): commands before the first / after the last glyph"""
    g = [i for i, (k, _) in enumerate(tk) if k == 't']
    pre = b''.join(r for _, r in tk[:g[0]]); suf = b''.join(r for _, r in tk[g[-1]+1:])
    return pre, suf


def font_string(d, va, en, enc):
    tk = tokens(d, off(d, va)); pre, suf = _split(tk)
    if '|' in en or any(r in (b'k', b'K') for _, r in tk):
        import szinsert
        body = bytearray(); x, line = szinsert.X0, 0
        for k, seg in enumerate(en.split('|')):
            if k:
                body += b'kr'; x, line = szinsert.X0, line + 1
            before = line
            b, x, line = enc.layout(seg, x, line)
            if line < before:
                print('warning: %x does not fit one page (%d lines max), shorten it' % (va, szinsert.MAX_LINES))
            body += b
        return pre + bytes(body) + suf
    return pre + _codes(enc, en) + suf


def credits_block(d, rows, enc):
    o = off(d, CREDITS); i = o; end = off(d, CREDITS_END); out = bytearray()
    while i < end:
        if d[i] == 0x23:
            out.append(0x23); i += 1; continue
        tk = tokens(d, i); raw = b''.join(r for _, r in tk)
        va = CREDITS + (i - o); i += len(raw)
        en = rows.get('credit_%x' % va)
        if not en:
            out += raw; continue
        pre, suf = _split(tk)
        m = re.match(rb'(.*?)X(\d+)(.*)', pre, re.S)
        pad = b''
        if m:   # every line centred on the screen (x 320): X counts 8 px, a blank spacer
                # glyph (szfont: REG+1..7, 1-7 px wide) does the rest
            left = max(0, 320 - _width(enc, en) // 2)
            nx, r = divmod(left, 8)
            pre = m.group(1) + b'X%d' % nx + m.group(3)
            if r:
                c = szfont.REG + r
                pad = bytes((0x80 | c >> 8, c & 0xFF))
        out += pre + pad + _codes(enc, en) + suf
    return bytes(out)


def build_data(d, rows, enc, base):
    """-> (section bytes, {old VA: new VA}) for font / credit / sjis rows with English"""
    out = bytearray(); moved = {}
    def put(old, blob):
        moved[old] = base + len(out); out.extend(blob); out.extend(b'\0' * (-len(out) % 4))
    tsv = {k: v for k, v in rows.items()}
    for i, f in tsv.items():
        kind, addr, en = f[1], f[2], f[5]
        if not en or kind not in ('font', 'sjis'):
            continue
        va = int(addr, 16)
        if kind == 'font':
            put(va, font_string(d, va, en, enc))
        else:
            put(va, en.replace('\\n', '\n').encode('cp932') + b'\0')
    cr = {i: f[5] for i, f in tsv.items() if f[1] == 'credit' and f[5]}
    if cr:
        put(CREDITS, credits_block(d, cr, enc))
    return bytes(out), moved


def repoint(d, moved, refs):
    n = 0
    for old, new in moved.items():
        for site in refs.get(old, []):
            so = off(d, site)
            if struct.unpack_from('<I', d, so)[0] == old:
                struct.pack_into('<I', d, so, new); n += 1
    return n


def _res_serialize(tree, rva):
    """resource tree (as res_tree returns) -> section bytes placed at rva"""
    dirs = []; names = []; datas = []
    def collect(node):
        idx = len(dirs); dirs.append(node)
        for name, child in node:
            if isinstance(name, str): names.append(name)
            if isinstance(child, list): collect(child)
            else: datas.append(child)
        return idx
    collect(tree)
    # sizes
    dir_size = sum(16 + 8*len(n) for n in dirs)
    name_off = {}; p = dir_size
    for nm in dict.fromkeys(names):
        name_off[nm] = p; p += 2 + 2*len(nm)
    p = (p + 3) & ~3
    de_off = p; p += 16*len(datas)
    data_off = []
    for blob, _ in datas:
        p = (p + 7) & ~7; data_off.append(p); p += len(blob)
    out = bytearray(p)
    # directories, in collect order
    dpos = []; q = 0
    for n in dirs:
        dpos.append(q); q += 16 + 8*len(n)
    di = [0]; dd = [0]
    def emit(node):
        me = di[0]; di[0] += 1; o = dpos[me]
        named = [e for e in node if isinstance(e[0], str)]; ided = [e for e in node if not isinstance(e[0], str)]
        struct.pack_into('<IIHHHH', out, o, 0, 0, 4, 0, len(named), len(ided))
        for k, (name, child) in enumerate(named + ided):
            nf = (0x80000000 | name_off[name]) if isinstance(name, str) else name
            if isinstance(child, list):
                struct.pack_into('<II', out, o + 16 + 8*k, nf, 0x80000000 | dpos[di[0]])
                emit(child)
            else:
                j = dd[0]; dd[0] += 1
                struct.pack_into('<II', out, o + 16 + 8*k, nf, de_off + 16*j)
                blob, cp = child
                struct.pack_into('<IIII', out, de_off + 16*j, rva + data_off[j], len(blob), cp, 0)
                out[data_off[j]:data_off[j]+len(blob)] = blob
    emit(tree)
    for nm, o in name_off.items():
        struct.pack_into('<H', out, o, len(nm)); out[o+2:o+2+2*len(nm)] = nm.encode('utf-16le')
    return bytes(out)


def _res_replace(tree, path, value):
    out = []
    for name, child in tree:
        if name == path[0]:
            child = value if len(path) == 1 else _res_replace(child, path[1:], value)
        out.append((name, child))
    return out


def build_rsrc(d, rows, rva, english=True, debug=True):
    """english=False: the Japanese menu/dialog, with only the soundtrack list, Debug and Language added"""
    if not english:
        rows = {}
    tree = res_tree(d)
    mdata, cp = res_find(tree, 4, 'MAX_MENU', 1041)
    items = menu_items(mdata)
    texts = [rows.get('menu_%d' % k, [''] * 6)[5] or t for k, (_, _, t) in enumerate(items)]
    tree = _res_replace(tree, [4, 'MAX_MENU', 1041], (menu_build(mdata, texts), cp))
    ddata, cp = res_find(tree, 5, 'MAX_DIALOG', 1041)
    p = dialog_parse(ddata)
    t = rows.get('dialog_title'); p[8] = t[5] if t and t[5] else p[8]
    if p[9] and english:
        p[9] = (p[9][0], 'MS Sans Serif')
    WIDEN = 30 if english else 0                      # dialog units: English labels are longer
    p[4] += WIDEN
    for k, it in enumerate(p[10]):
        r = rows.get('dialog_%d' % k)
        if r and r[5]:
            it[8] = r[5]
        if it[7] == 128 and it[6] in (1, 2):    # OK / Cancel buttons move right
            it[2] += WIDEN
        elif it[7] == 128:                      # check boxes get the room
            it[4] = 91 + WIDEN - 4 - it[2]          # up to the buttons' column
    # soundtrack drop-down (patches/ost.c) under "Play music"; the rows below move down
    OST_ROW = 16
    music = next(it for it in p[10] if it[6] == 1003)
    for it in p[10]:
        if it[7] == 128 and it[6] not in (1, 2) and it[3] > music[3]:
            it[3] += OST_ROW
    p[5] += OST_ROW
    p[10].append([0x50210003, 0, music[2] + 12, music[3] + 14, music[4] - 12, 60, 1005, 0x85, '', b''])
    # 1004 is a full-page mode, not a skip; patches/skip.c: Ctrl skip of unread text
    ff = next(it for it in p[10] if it[6] == 1004)
    if english:
        ff[8] = 'Full page for read text'
    w = ff[4]
    p[5] += OST_ROW
    p[10].append([0x50010003, 0, ff[2], ff[3] + 17, w, 10, 1007, 0x80,
                  'Skip unread text' if english else '未読文章もスキップ', b''])
    # patches/voice.c: the Renewal's voices
    p[5] += OST_ROW
    p[10].append([0x50010003, 0, ff[2], ff[3] + 17 + OST_ROW, w, 10, 1009, 0x80,
                  'Play voices' if english else 'ボイスを再生', b''])
    tree = _res_replace(tree, [5, 'MAX_DIALOG', 1041], (dialog_build(p), cp))
    tree = debug_resources(tree, cp, english, debug)
    return _res_serialize(tree, rva)


# ----------------------------------------------------------------------------- Debug menu
# patches/debug.c: menu ids, dialog names and control ids must match.
# Endings: bit of the op 7E ending mask -> scene; heroine from the names in the scene text.
DEBUG_ENDINGS = [(97, 'bad'), (99, 'Ruriko'), (100, 'Ruriko'), (94, 'bad'), (136, 'Saori'),
                 (137, 'Saori'), (171, 'Mizuho'), (172, 'Mizuho'), (93, 'Ruriko'), (95, 'Ruriko'),
                 (173, 'bad'), (191, 'bad'), (194, 'bad')]
# script variables used by the scenes (ops 3D-48): index -> where they are set
DEBUG_VARS = [(0, 'ending tier'), (1, 'scn103-104'), (64, 'scn022'), (65, 'scn030'),
              (66, 'scn031'), (67, 'scn035'), (68, 'scn054'), (69, 'scn093'), (70, 'scn095'),
              (71, 'scn101'), (72, 'scn130'), (73, 'unused'), (74, 'scn145-147'), (75, 'scn156')]
STATIC, EDIT, COMBO, BUTTON = 0x82, 0x81, 0x85, 0x80
S_STATIC, S_EDIT, S_COMBO = 0x50000000, 0x50812080, 0x50210003
S_CHECK, S_BUTTON, S_DEFBUTTON, S_GROUP = 0x50010003, 0x50010000, 0x50010001, 0x50000007


def _dialog(title, cx, cy, items):
    return dialog_build([0x80C800C0, 0, 0, 0, cx, cy, '', '', title, (8, 'MS Sans Serif'),
                         [[st, 0, x, y, w, h, i, cl, t, b''] for cl, st, x, y, w, h, i, t in items]])


def debug_resources(tree, cp, english=True, debug=True):
    """the Language menu, and with debug the Debug menu and its two dialogs"""
    mdata, mcp = res_find(tree, 4, 'MAX_MENU', 1041)
    items = menu_items(mdata)
    quit_ = items.pop()
    if debug:
        items += [(0x10, None, '&Debug'), (0, 0x9D00, '&Jump to scene...'),
                  (0x80, 0x9D01, '&Variables and flags...')]
    # patches/lang.c: 0x9D02 English, 0x9D03 Japanese; the current one is ticked (MF_CHECKED 8)
    if english:
        items += [(0x10, None, '&Language'), (8, 0x9D02, '&English'), (0x80, 0x9D03, '&Japanese')]
    else:
        items += [(0x10, None, '言語(&L)'), (0, 0x9D02, 'English(&E)'), (0x88, 0x9D03, '日本語(&J)')]
    items += [(0x80, quit_[1], quit_[2])]
    out = bytearray(mdata[:4])
    for fl, mid, t in items:
        out += struct.pack('<H', fl) + (struct.pack('<H', mid) if mid is not None else b'')
        out += t.encode('utf-16le') + b'\0\0'
    tree = _res_replace(tree, [4, 'MAX_MENU', 1041], (bytes(out), mcp))
    if not debug:
        return tree

    jump = _dialog('Jump to scene', 260, 68, [
        (STATIC, S_STATIC, 7, 9, 30, 10, 0xFFFF, 'Scene'),
        (COMBO, S_COMBO, 40, 7, 213, 200, 3000, ''),
        (STATIC, S_STATIC, 7, 29, 42, 10, 0xFFFF, 'Entry block'),
        (EDIT, S_EDIT, 50, 27, 24, 12, 3001, ''),
        (STATIC, S_STATIC, 80, 29, 170, 10, 0xFFFF, '1 = start; 2, 3 = other entry points'),
        (BUTTON, S_DEFBUTTON, 148, 47, 50, 14, 1, 'Jump'),
        (BUTTON, S_BUTTON, 203, 47, 50, 14, 2, 'Cancel')])
    rows = 14
    v = [(BUTTON, S_GROUP, 4, 3, 100, 20 + 13*rows, 0xFFFF, 'Variables')]
    for k, (i, where) in enumerate(DEBUG_VARS):
        v.append((STATIC, S_STATIC, 10, 16 + 13*k, 62, 10, 0xFFFF, 'v%d  (%s)' % (i, where)))
        v.append((EDIT, S_EDIT, 74, 14 + 13*k, 24, 12, 2000 + k, ''))
    v.append((BUTTON, S_GROUP, 108, 3, 110, 20 + 13*rows, 0xFFFF, 'Endings seen'))
    for k, (scn, who) in enumerate(DEBUG_ENDINGS):
        v.append((BUTTON, S_CHECK, 114, 15 + 13*k, 100, 10, 2100 + k, 'E%d  scn%03d  %s' % (k, scn, who)))
    v.append((BUTTON, S_CHECK, 114, 15 + 13*13, 100, 10, 2200, 'Unused flag (v0 = 3)'))
    v += [(BUTTON, S_GROUP, 222, 3, 104, 84, 0xFFFF, 'Read scenes and CGs'),
          (STATIC, S_STATIC, 228, 16, 94, 10, 2201, ''),
          (BUTTON, S_BUTTON, 228, 28, 44, 14, 2202, 'All'),
          (BUTTON, S_BUTTON, 276, 28, 44, 14, 2203, 'None'),
          (STATIC, S_STATIC, 228, 52, 94, 10, 2204, ''),
          (BUTTON, S_BUTTON, 228, 64, 44, 14, 2205, 'All'),
          (BUTTON, S_BUTTON, 276, 64, 44, 14, 2206, 'None'),
          (BUTTON, S_CHECK | 0x2000, 224, 94, 102, 30, 2207,
           'Also write endings, read scenes and CGs to the save slot'),
          (BUTTON, S_DEFBUTTON, 224, 20 + 13*rows - 14, 50, 14, 1, 'OK'),
          (BUTTON, S_BUTTON, 276, 20 + 13*rows - 14, 50, 14, 2, 'Cancel')]
    vars_ = _dialog('Variables and flags', 330, 26 + 13*rows, v)
    dlg = dict(res_find(tree, 5))
    dlg['DBG_JUMP'] = [(1041, (jump, cp))]
    dlg['DBG_VARS'] = [(1041, (vars_, cp))]
    named = sorted((k for k in dlg if isinstance(k, str)), key=str.upper)
    tree = [(n, [(k, dlg[k]) for k in named] + [(k, c) for k, c in dlg.items() if not isinstance(k, str)])
            if n == 5 else (n, c) for n, c in tree]
    return tree


def debug_scene_table(pak_names):
    """-> bytes for dbg_scene_table: u16 count, then u8 scene + label + NUL per scene"""
    import re, glob
    ends = {scn: 'E%d %s' % (k, who) for k, (scn, who) in enumerate(DEBUG_ENDINGS)}
    out = bytearray()
    scenes = sorted(int(n[3:6]) for n in pak_names if re.fullmatch(r'scn\d{3}\.dat', n))
    for s in scenes:
        first = ''
        tsv = os.path.join(MAPDIR, 'scn%03d.tsv' % s)
        if os.path.exists(tsv):
            for l in open(tsv, encoding='utf-8').read().splitlines()[1:]:
                f = l.split('\t')
                if len(f) > 4 and f[4].strip():
                    first = re.sub(r'<[^>]*>|[@\\]n?', ' ', f[4]); first = ' '.join(first.split())
                    break
        label = '%03d  %s%s' % (s, ('[%s]  ' % ends[s]) if s in ends else '', first)
        if len(label) > 60:
            label = label[:57] + '...'
        out += bytes([s]) + label.encode('cp1252', 'replace') + b'\0'
    return struct.pack('<H', len(scenes)) + bytes(out)

