#!/usr/bin/env python3
"""sdt.py - Shizuku Renewal scripts (sdt.pak SCNnnn.SDT, after kcap.py extract).

File: "L\\0F\\0", u32 file size, u32 ?, 255 x u32 block table (call targets, offset + 1),
then ops. An op is a u16 opcode (雫.exe FUN_004ac560):
  0x01-0x28  control ops, fixed layouts (CTRL below: jumps, variable maths, calls)
  0x40-0x11F engine ops (FUN_00475380); argument types per opcode from the table at
             0x4E3350 (17 bytes per op, 15 types; FUN_00475fd0 reads them):
     1,5,7  u8
     2      value: tag u8 (0 = variable, u32 index; 1 = u32; 2 = u8 length + expression)
     3      u8 length + bytes
     4      u16 length + bytes (text: Shift-JIS, <R漢字|かな> ruby, <Sn ..> size, \\k, \\n)
     6      u8 variable, u8 comparison, value (type 2)
     8,9    u16
  0x40 = background (args: effect, number/10, number%10, ...), see EXE FUN_00478f20.

  sdt.py dump FILE.SDT          ops, one per line
  sdt.py text FILE.SDT          text ops only
  sdt.py check DIR              every file parses to its end; opcode counts
  sdt.py roundtrip DIR          build() gives every file back byte-exact
"""
import os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.dirname(HERE))
import config
# the original 雫.exe (its op argument table)
EXE = config.get('renewal_exe') or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'renewal', 'SIZUKU_orig.exe')
HDR = 12 + 255 * 4
OPTAB_VA = 0x4E3350

# control ops -> size (or a function of the bytes)
CTRL = {1: 2, 2: 4, 3: 7, 4: 4, 5: 3, 6: 9, 7: 12, 8: 13, 9: 16, 0xA: 7, 0xB: 6,
        0x21: 2, 0x22: 2, 0x23: 3, 0x24: 2, 0x25: 4, 0x26: 4, 0x27: 2}
CTRL.update({k: 3 for k in range(0xC, 0x10)})
CTRL.update({k: (4 if k % 2 == 0 else 7) for k in range(0x10, 0x20)})

_types = None


def optypes():
    global _types
    if _types is None:
        d = open(EXE, 'rb').read()
        pe = struct.unpack_from('<I', d, 0x3C)[0]
        n = struct.unpack_from('<H', d, pe + 6)[0]; first = pe + 24 + struct.unpack_from('<H', d, pe + 20)[0]
        for i in range(n):
            vs, va, rs, ro = struct.unpack_from('<IIII', d, first + 40 * i + 8)
            if va <= OPTAB_VA - 0x400000 < va + vs:
                o = OPTAB_VA - 0x400000 - va + ro
        _types = {op: [t for t in d[o + (op - 0x40) * 17:o + (op - 0x40) * 17 + 15] if t]
                  for op in range(0x40, 0x120)}
        # the types list stops at the first 0 (FUN_00475fd0 returns there)
        for op, e in list(_types.items()):
            raw = d[o + (op - 0x40) * 17:o + (op - 0x40) * 17 + 15]
            _types[op] = list(raw[:raw.index(0)] if 0 in raw else raw)
    return _types


def value(d, p):
    tag = d[p]
    if tag == 2:
        n = d[p + 1]; return ('expr', d[p + 2:p + 2 + n].decode('ascii', 'replace')), p + 2 + n
    v = struct.unpack_from('<i', d, p + 1)[0]
    return (('var', v) if tag == 0 else v), p + 5


def args(d, p, types):
    out = []
    for t in types:
        if t in (1, 5, 7):
            out.append(d[p]); p += 1
        elif t == 2:
            v, p = value(d, p); out.append(v)
        elif t == 3:
            n = d[p]; out.append(d[p + 1:p + 1 + n]); p += 1 + n
        elif t == 4:
            n = struct.unpack_from('<H', d, p)[0]; out.append(d[p + 2:p + 2 + n]); p += 2 + n
        elif t == 6:
            var, cmp = d[p], d[p + 1]; v, p = value(d, p + 2); out.append(('cond', var, cmp, v))
        elif t in (8, 9):
            out.append(struct.unpack_from('<H', d, p)[0]); p += 2
        else:
            raise ValueError(f'arg type {t}')
    return out, p


def ops(d):
    """-> [(offset, opcode, args or raw bytes)]"""
    assert d[:4] == b'L\0F\0', 'not an SDT'
    assert struct.unpack_from('<I', d, 4)[0] == len(d)
    T = optypes(); p = HDR; out = []
    while p < len(d):
        op = struct.unpack_from('<H', d, p)[0]
        if op in CTRL:
            n = CTRL[op]; out.append((p, op, d[p + 2:p + n])); p += n
        elif op == 0x20:
            n = struct.unpack_from('<H', d, p + 3)[0]; out.append((p, op, d[p + 2:p + 5 + n])); p += 5 + n
        elif op == 0x28:
            n = d[p + 2]; out.append((p, op, d[p + 3:p + 3 + n])); p += 3 + n
        elif 0x40 <= op < 0x120:
            a, q = args(d, p + 2, T[op]); out.append((p, op, a)); p = q
        else:
            raise ValueError(f'unknown op {op:#x} at {p:#x}')
    if p != len(d):
        raise ValueError(f'ran past the end ({p:#x} > {len(d):#x})')
    return out


# control ops holding jump targets (u32, counted from the code start HDR): op -> positions
TARGETS = {6: (5,), 7: (8,), 8: (5, 9), 9: (8, 12), 0xA: (3,), 0xB: (2,)}
TEXT_OPS = (0xC4, 0xC8, 0xCC)           # first argument: text (type 4: u16 length, 3: u8)


def message(op, text, flag, page=None):
    """raw SetMessage2 (0xC4: text, flag, page id) / AddMessage2 (0xC8: text, flag) op"""
    b = struct.pack('<HH', op, len(text)) + text + bytes([flag])
    return b + struct.pack('<H', page) if op == 0xC4 else b


def build(d, texts=None, replace=None, insert=None):
    """Rebuild an SDT; texts = {op offset: new text bytes} for text ops, replace = {op offset:
    raw bytes of the op that takes its place}, insert = {op offset: [raw ops put after it]}.
    Jump targets and the block table (offset + 1) follow the moved ops. build(d) == d."""
    texts = texts or {}; replace = replace or {}; insert = insert or {}
    ops_ = ops(d)
    bounds = [p for p, _, _ in ops_] + [len(d)]
    out = bytearray(d[:HDR]); newpos = {}
    for i, (p, op, a) in enumerate(ops_):
        newpos[p] = len(out)
        raw = d[p:bounds[i + 1]]
        if p in replace:
            raw = replace[p]
        elif p in texts:
            assert op in TEXT_OPS
            t = texts[p]
            if optypes()[op][0] == 4:
                n = struct.unpack_from('<H', raw, 2)[0]
                raw = raw[:2] + struct.pack('<H', len(t)) + t + raw[4 + n:]
            else:
                if len(t) > 255:
                    raise ValueError(f'text at {p:#x}: {len(t)} bytes, at most 255 here')
                raw = raw[:2] + bytes([len(t)]) + t + raw[3 + raw[2]:]
        out += raw
        for extra in insert.get(p, ()):
            out += extra
    newpos[len(d)] = len(out)
    for p, op, a in ops_:
        for k in TARGETS.get(op, ()):
            q = newpos[p] + k
            old = struct.unpack_from('<I', out, q)[0] + HDR     # targets count from the code start
            if old not in newpos:
                raise ValueError(f'jump at {p:#x} to {old:#x}: not an op start')
            struct.pack_into('<I', out, q, newpos[old] - HDR)
    for i in range(255):
        v = struct.unpack_from('<I', out, 12 + 4 * i)[0]
        if v:                           # unused in the shipped scripts; assumed like the jumps
            struct.pack_into('<I', out, 12 + 4 * i, newpos[v - 1 + HDR] - HDR + 1)
    struct.pack_into('<I', out, 4, len(out))
    return bytes(out)


def blocks(d):
    return struct.unpack_from('<255I', d, 12)


def text_of(a):
    return a[0].decode('cp932', 'replace')


def main(a):
    if a[0] == 'roundtrip':
        bad = 0
        for f in sorted(os.listdir(a[1])):
            d = open(os.path.join(a[1], f), 'rb').read()
            if build(d) != d:
                bad += 1; print(f, 'DIFF')
            # growing every text by a byte must still give a parsable file with valid jumps
            t = {p: arg[0] + b' ' for p, op, arg in ops(d) if op in TEXT_OPS and len(arg[0]) < 255}
            e = build(d, t)
            assert len(ops(e)) == len(ops(d))
        print('roundtrip:', bad, 'different')
        return
    if a[0] == 'check':
        bad = 0; counts = {}
        files = sorted(os.listdir(a[1]))
        for f in files:
            try:
                for _, op, _ in ops(open(os.path.join(a[1], f), 'rb').read()):
                    counts[op] = counts.get(op, 0) + 1
            except (AssertionError, ValueError) as e:
                bad += 1; print(f, e)
        print(len(files) - bad, 'ok,', bad, 'bad;', len(counts), 'opcodes used')
        print(' '.join(f'{k:02x}:{v}' for k, v in sorted(counts.items())))
        return
    d = open(a[1], 'rb').read()
    for p, op, arg in ops(d):
        if a[0] == 'dump':
            print(f'{p:05x} {op:03x}', arg if not isinstance(arg, bytes) else arg.hex(' '))
        elif a[0] == 'text' and op in (0xC4, 0xC8):
            print(f'{p:05x} {op:03x}', text_of(arg))


if __name__ == '__main__':
    main(sys.argv[1:])
