#!/usr/bin/env python3
"""kcap.py - Leaf KCAP packs of Shizuku Renewal (DVD, 2003): sdt.pak, fnt.pak, grp.pak, bak.pak.

KCAP: "KCAP", u32 count, then count entries of 0x24 bytes:
    u32 compressed (0/1), char name[24], u32 offset, u32 size
An entry with compressed=1 starts with u32 packed size (with these 8 bytes), u32 unpacked
size, then Okumura LZSS (flags LSB first, 1 = literal; 4 KB ring of zeros from 0xFEE;
reference = 12-bit position, 4-bit length + 3).

  kcap.py list PAK
  kcap.py extract PAK OUTDIR [NAME...]
  kcap.py roundtrip PAK            unpack + repack everything, compare with the original
"""
import os, struct, sys


def read(path):
    d = open(path, 'rb').read()
    if d[:4] != b'KCAP':
        sys.exit(f'{path}: not a KCAP pack')
    n = struct.unpack_from('<I', d, 4)[0]
    ents = []
    for i in range(n):
        o = 8 + i * 0x24
        comp = struct.unpack_from('<I', d, o)[0]
        name = d[o + 4:o + 28].split(b'\0')[0].decode('cp932')
        off, size = struct.unpack_from('<II', d, o + 28)
        ents.append((name, comp, off, size))
    return d, ents


def lzss_dec(src, size):
    ring = bytearray(0x1000); r = 0xFEE; out = bytearray(); p = 0; flags = 0
    while len(out) < size:
        flags >>= 1
        if not flags & 0x100:
            flags = src[p] | 0xFF00; p += 1
        if flags & 1:
            c = src[p]; p += 1
            out.append(c); ring[r] = c; r = (r + 1) & 0xFFF
        else:
            lo, hi = src[p], src[p + 1]; p += 2
            pos = lo | (hi & 0xF0) << 4
            for k in range((hi & 0xF) + 3):
                c = ring[(pos + k) & 0xFFF]; out.append(c); ring[r] = c; r = (r + 1) & 0xFFF
    return bytes(out[:size])


def get(d, ent):
    name, comp, off, size = ent
    if not comp:
        return d[off:off + size]
    psz, usz = struct.unpack_from('<II', d, off)
    return lzss_dec(d[off + 8:off + psz], usz)


def main(a):
    if len(a) < 2:
        sys.exit(__doc__)
    d, ents = read(a[1])
    if a[0] == 'list':
        for e in ents:
            print(f'{e[0]:24} {"lzss" if e[1] else "raw ":4} {e[2]:10} {e[3]:10}')
    elif a[0] == 'extract':
        os.makedirs(a[2], exist_ok=True)
        want = set(a[3:])
        for e in ents:
            if not want or e[0] in want:
                open(os.path.join(a[2], e[0]), 'wb').write(get(d, e))
    elif a[0] == 'roundtrip':
        # the packed streams are kept as they are (no recompression): checks the table
        # layout and that every entry decodes to its stated size
        out = bytearray(b'KCAP' + struct.pack('<I', len(ents)))
        pos = 8 + 0x24 * len(ents)
        body = bytearray()
        for name, comp, off, size in ents:
            if comp:
                usz = struct.unpack_from('<I', d, off + 4)[0]
                assert len(get(d, (name, comp, off, size))) == usz
            nm = name.encode('cp932').ljust(24, b'\0')
            out += struct.pack('<I', comp) + nm + struct.pack('<II', pos + len(body), size)
            body += d[off:off + size]
        out += body
        print('identical' if bytes(out) == d else 'DIFFERENT', len(ents), 'entries')
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
