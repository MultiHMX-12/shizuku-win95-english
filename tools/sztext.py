#!/usr/bin/env python3
"""Shizuku (LVNS1) script-block codec, shared by PC98 SCN and W95 scnNNN.dat text part."""
import os, struct
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
def load_font(path=os.path.join(DATA, 'jp_font.tsv')):
    """the game font's text code -> character (data/jp_font.tsv), for the mapping tools"""
    m = {}
    for ln in open(path, encoding='utf-8').read().splitlines():
        if ln and not ln.startswith('#'):
            k, _, c = ln.partition('\t')
            m[int(k, 16)] = c
    return m

def load_core():
    """byte code -> (name, argc, kind); 2-byte codes (4Dxx/50xx) keyed by int 0x4Dxx."""
    m = {}
    for ln in open(os.path.join(DATA, 'core.tsv'), encoding='utf-8').read().splitlines():
        if ln.startswith('#'):
            continue
        f = [x for x in ln.split(';')]
        if len(f) < 3 or f[0][:2] in ('80', '81', '82', '83', '84', '85', '86', '87', '88'):
            continue
        m[int(f[0], 16)] = (f[1], int(f[2]), f[3] if len(f) > 3 else '')
    return m

CORE = load_core()

def split(data):
    """decompressed script -> (list of block byte strings, trailing bytes)"""
    n = struct.unpack_from('<H', data)[0]
    offs = struct.unpack_from('<%dH' % (n + 1), data, 2)
    return [data[offs[i]:offs[i+1]] for i in range(n)], data[offs[n]:]

def blocks(data):
    return split(data)[0]

def build(blks, tail=b''):
    n = len(blks); pos = 2 + 2*(n+1); offs = []; body = b''
    for b in blks:
        offs.append(pos + len(body)); body += b
    offs.append(pos + len(body))
    return struct.pack('<H%dH' % (n+1), n, *offs) + body + tail

def tokens(b):
    """yield ('t', fontcode) / ('c', name, argbytes, raw)"""
    i = 0
    while i < len(b):
        c = b[i]
        if c & 0x80:
            yield ('t', (c << 8) | b[i+1], b[i:i+2]); i += 2; continue
        if c in (0x4D, 0x50) and i+1 < len(b) and ((c << 8) | b[i+1]) in CORE:
            k = (c << 8) | b[i+1]; nm, ac, _ = CORE[k]; raw = b[i:i+2+ac]
            yield ('c', nm, raw[2:], raw); i += 2 + ac; continue
        if c in CORE:
            nm, ac, _ = CORE[c]; raw = b[i:i+1+ac]
            yield ('c', nm, raw[1:], raw); i += 1 + ac; continue
        yield ('c', 'UNKNOWN', bytes([c]), bytes([c])); i += 1

SIMPLE = {'e': '\\e', 'N': '\\N', 'n': '\\n', 'c': '\\c', 'P': '\\P', 'p': '\\p', '0': '\\0'}

def render(b, font):
    out = []
    for t in tokens(b):
        if t[0] == 't':
            out.append(font.get(t[1], '{U:%04X}' % t[1]))
        elif t[1] in SIMPLE:
            out.append(SIMPLE[t[1]])
        elif t[2]:
            out.append('{%s:%s}' % (t[1], t[2].decode('latin1')))
        else:
            out.append('{%s}' % t[1])
    return ''.join(out)

def segments(b, font):
    """split a block into text segments: list of (jp_text, end_code).
    A segment ends at \\p+\\n (page wait + newline), \\c or \\e; commands are kept inline as {..}."""
    segs = []; cur = []; has_text = False
    toks = list(tokens(b))
    i = 0
    def flush(end):
        nonlocal cur, has_text
        if has_text:
            segs.append((''.join(cur), end))
        cur = []; has_text = False
    while i < len(toks):
        t = toks[i]
        if t[0] == 't':
            cur.append(font.get(t[1], '{U:%04X}' % t[1])); has_text = True
        else:
            nm = t[1]
            if nm in ('p', 'P') and i+1 < len(toks) and toks[i+1][0] == 'c' and toks[i+1][1] in ('n', 'N'):
                flush('\\p\\n'); i += 2; continue
            if nm in ('c', 'e'):
                flush('\\' + nm)
            elif nm in SIMPLE:
                if has_text: cur.append(SIMPLE[nm])
            elif has_text:
                cur.append('{%s:%s}' % (nm, t[2].decode('latin1')) if t[2] else '{%s}' % nm)
        i += 1
    flush('')
    return segs
