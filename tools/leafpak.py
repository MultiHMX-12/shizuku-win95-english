#!/usr/bin/env python3
"""Shizuku W95 (LVNS1) LEAFPACK: list / extract.  leafpak.py MAX_DATA.PAK [outdir]"""
import struct, sys, os

def guess_key(d, n):
    p = d[len(d) - 24*n:]
    k = [0]*11
    k[0] = p[11]; k[1] = (p[12]-0x0a) & 255; k[2], k[3], k[4] = p[13], p[14], p[15]
    k[5] = (p[38]-p[22]+k[0]) & 255; k[6] = (p[39]-p[23]+k[1]) & 255
    k[7] = (p[62]-p[46]+k[2]) & 255; k[8] = (p[63]-p[47]+k[3]) & 255
    k[9] = (p[20]-p[36]+k[3]) & 255; k[10] = (p[21]-p[37]+k[4]) & 255
    return bytes(k)

def dec(buf, key):
    return bytes((b - key[i % 11]) & 255 for i, b in enumerate(buf))

def enc(buf, key):
    return bytes((b + key[i % 11]) & 255 for i, b in enumerate(buf))

class Pak:
    def __init__(self, path):
        self.d = d = open(path, 'rb').read()
        assert d[:8] == b'LEAFPACK'
        n = struct.unpack_from('<H', d, 8)[0]
        self.key = guess_key(d, n)
        tbl = dec(d[len(d)-24*n:], self.key)
        self.files = []
        for i in range(n):
            e = tbl[i*24:i*24+24]
            nm = e[:8].decode('ascii').rstrip(' \0') + '.' + e[8:11].decode('ascii').rstrip(' \0')
            pos, ln, nxt = struct.unpack_from('<III', e, 12)
            self.files.append((nm.lower(), pos, ln))
        self.index = {f[0]: f for f in self.files}
    def get(self, name):
        _, pos, ln = self.index[name.lower()]
        return dec(self.d[pos:pos+ln], self.key)

def lzs2(src, size):
    """Leaf LZSS with inverted bits (xlvns leafpack_lzs2)."""
    ring = bytearray(0x1000); idx = 0xfee; out = bytearray(); p = 0; cnt = 0; flag = 0
    while len(out) < size:
        if cnt:
            cnt -= 1; flag = (flag << 1) & 255
        else:
            flag = ~src[p] & 255; p += 1; cnt = 7
        if flag & 0x80:
            c = ~src[p] & 255; p += 1
            out.append(c); ring[idx] = c; idx = (idx+1) & 0xfff
        else:
            lf = ~(src[p] | src[p+1] << 8) & 0xffff; p += 2
            li = lf >> 4
            for _ in range((lf & 15) + 3):
                c = ring[li]; out.append(c); ring[idx] = c
                li = (li+1) & 0xfff; idx = (idx+1) & 0xfff
    return bytes(out[:size])

def split_scn(raw):
    """scnNNN.dat -> (command_bytes, text_bytes), both decompressed."""
    ps = struct.unpack_from('<H', raw, 0)[0]*16
    pt = struct.unpack_from('<H', raw, 2)[0]*16
    return (lzs2(raw[ps+4:], struct.unpack_from('<I', raw, ps)[0]),
            lzs2(raw[pt+4:], struct.unpack_from('<I', raw, pt)[0]))

if __name__ == '__main__':
    pk = Pak(sys.argv[1])
    print(len(pk.files), 'files, key', pk.key.hex())
    if len(sys.argv) > 2:
        os.makedirs(sys.argv[2], exist_ok=True)
        for nm, _, _ in pk.files:
            open(os.path.join(sys.argv[2], nm), 'wb').write(pk.get(nm))


def lzs2_compress(data):
    """Leaf LZSS encoder: Okumura LZSS.C (binary tree, N=4096 F=18 THRESHOLD=2, ring
    zero-filled, r=N-F) with every output byte inverted. Matches the game's own files."""
    N, F, TH, NIL = 4096, 18, 2, 4096
    text = bytearray(N + F - 1)
    lson = [NIL]*(N+1); rson = [NIL]*(N+257); dad = [NIL]*(N+1)
    st = {'ml': 0, 'mp': 0}

    def insert(r):
        cmp = 1; key = r; p = N + 1 + text[r]
        rson[r] = lson[r] = NIL; st['ml'] = 0
        while True:
            if cmp >= 0:
                if rson[p] != NIL: p = rson[p]
                else: rson[p] = r; dad[r] = p; return
            else:
                if lson[p] != NIL: p = lson[p]
                else: lson[p] = r; dad[r] = p; return
            i = 1
            while i < F:
                cmp = text[key+i] - text[p+i]
                if cmp: break
                i += 1
            if i > st['ml']:
                st['mp'] = p; st['ml'] = i
                if i >= F: break
        dad[r] = dad[p]; lson[r] = lson[p]; rson[r] = rson[p]
        dad[lson[p]] = r; dad[rson[p]] = r
        if rson[dad[p]] == p: rson[dad[p]] = r
        else: lson[dad[p]] = r
        dad[p] = NIL

    def delete(p):
        if dad[p] == NIL: return
        if rson[p] == NIL: q = lson[p]
        elif lson[p] == NIL: q = rson[p]
        else:
            q = lson[p]
            if rson[q] != NIL:
                while rson[q] != NIL: q = rson[q]
                rson[dad[q]] = lson[q]; dad[lson[q]] = dad[q]
                lson[q] = lson[p]; dad[lson[p]] = q
            rson[q] = rson[p]; dad[rson[p]] = q
        dad[q] = dad[p]
        if rson[dad[p]] == p: rson[dad[p]] = q
        else: lson[dad[p]] = q
        dad[p] = NIL

    out = bytearray(); code = bytearray([0]); mask = 1
    s_ = 0; r = N - F; src = 0; n = len(data)
    ln = 0
    while ln < F and src < n:
        text[r+ln] = data[src]; ln += 1; src += 1
    if ln == 0: return b''
    for i in range(1, F+1): insert(r - i)
    insert(r)
    while True:
        if st['ml'] > ln: st['ml'] = ln
        if st['ml'] <= TH:
            st['ml'] = 1; code[0] |= mask; code.append(text[r])
        else:
            v = ((st['mp'] & 0xfff) << 4) | (st['ml'] - (TH + 1))
            code += bytes((v & 255, v >> 8))
        mask <<= 1
        if mask == 0x100:
            out += code; code = bytearray([0]); mask = 1
        last = st['ml']; i = 0
        while i < last and src < n:
            delete(s_); c = data[src]; src += 1
            text[s_] = c
            if s_ < F - 1: text[s_ + N] = c
            s_ = (s_ + 1) & (N - 1); r = (r + 1) & (N - 1)
            insert(r); i += 1
        while i < last:
            i += 1; delete(s_)
            s_ = (s_ + 1) & (N - 1); r = (r + 1) & (N - 1)
            ln -= 1
            if ln: insert(r)
        if ln <= 0: break
    if len(code) > 1: out += code
    # flag bits are MSB-first in this format: reverse each flag byte's bit order
    res = bytearray(); p = 0
    while p < len(out):
        f = out[p]; rf = int('{:08b}'.format(f)[::-1], 2); res.append(~rf & 255); p += 1
        for k in range(8):
            if p >= len(out): break
            if f & (1 << k): res.append(~out[p] & 255); p += 1
            else: res += bytes((~out[p] & 255, ~out[p+1] & 255)); p += 2
    return bytes(res)


def write_pak(path, files, key):
    """files: list of (name, encrypted_or_plain_bytes, already_encrypted)"""
    n = len(files)
    body = bytearray(b'LEAFPACK' + struct.pack('<H', n)); tbl = bytearray()
    for name, data, is_enc in files:
        blob = data if is_enc else enc(data, key)
        stem, _, ext = name.upper().partition('.')
        pos = len(body); body += blob
        tbl += stem.ljust(8).encode() + ext.ljust(3).encode() + b'\0' + struct.pack('<III', pos, len(blob), pos + len(blob))
    open(path, 'wb').write(bytes(body) + enc(bytes(tbl), key))
