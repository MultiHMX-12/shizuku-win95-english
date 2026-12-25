#!/usr/bin/env python3
"""PC-98 hard disk images (.hdi) of Shizuku: files and the English patch's script.

  hdi.py IMAGE ls [DIR]             list a folder (default SIZUKU)
  hdi.py IMAGE get PATH OUT         copy a file out (PATH like SIZUKU/SCN/SCN016.DAT)
  hdi.py IMAGE text N               the English of scene N, block by block (patched image)

Anex86 .hdi: a 4096-byte header (sector size, sectors, heads, cylinders), the PC-98
partition table in sector 1, then an MS-DOS FAT12/16 partition (here at cylinder 1).

The English patch draws its text with pre-shifted letter tiles (the PC-98 English patch's variable-width
font): each tile code is one letter at a sub-cell offset, "_ext" codes are the right half of
a wide letter (m, w, W), '|' is j, the italic (delusion) letters have their own codes.
tools/data/pc98_vwf.tsv names the letter of every code; O and 0 share their tiles.
"""
import os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from leafpak import lzs2
import sztext as S

VWF_TSV = os.path.join(HERE, 'data', 'pc98_vwf.tsv')


class Hdi:
    def __init__(self, path):
        self.f = open(path, 'rb')
        h = self._read(0, 32)
        hdr, _, ss, spt, heads, cyl = struct.unpack_from('<6I', h, 8)
        pt = self._read(hdr + ss, 16)                     # first partition entry
        start_cyl = struct.unpack_from('<H', pt, 10)[0]
        self.base = hdr + start_cyl * heads * spt * ss
        b = self._read(self.base, 64)
        self.bps, self.spc, res, nf, nroot, tot, _, spf = struct.unpack_from('<HBHBHHBH', b, 11)
        if not tot:
            tot = struct.unpack_from('<I', b, 32)[0]
        self.cs = self.bps * self.spc
        fat_off = self.base + res * self.bps
        self.fat = self._read(fat_off, spf * self.bps)
        self.root = fat_off + nf * spf * self.bps
        self.data = self.root + nroot * 32
        nclus = (tot * self.bps - (self.data - self.base)) // self.cs
        self.fat12 = nclus < 4085
        self.nroot = nroot

    def _read(self, off, n):
        self.f.seek(off); return self.f.read(n)

    def _next(self, c):
        if self.fat12:
            v = struct.unpack_from('<H', self.fat, c * 3 // 2)[0]
            v = v >> 4 if c & 1 else v & 0xFFF
            return None if v >= 0xFF8 else v
        v = struct.unpack_from('<H', self.fat, c * 2)[0]
        return None if v >= 0xFFF8 else v

    def _chain(self, c, size=None):
        out = bytearray()
        while c is not None and c >= 2:
            out += self._read(self.data + (c - 2) * self.cs, self.cs)
            c = self._next(c)
        return bytes(out[:size] if size is not None else out)

    def _entries(self, raw):
        for i in range(0, len(raw), 32):
            e = raw[i:i+32]
            if not e or e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] == 0x0F or e[11] & 8:
                continue
            name = e[:8].rstrip(b' ').decode('cp932', 'replace')
            ext = e[8:11].rstrip(b' ').decode('cp932', 'replace')
            yield (name + ('.' + ext if ext else '')), bool(e[11] & 0x10), \
                struct.unpack_from('<H', e, 26)[0], struct.unpack_from('<I', e, 28)[0]

    def listdir(self, path=''):
        raw = self._read(self.root, self.nroot * 32)
        for part in [p for p in re.split(r'[\\/]', path) if p]:
            for nm, isdir, c, _ in self._entries(raw):
                if isdir and nm.upper() == part.upper():
                    raw = self._chain(c); break
            else:
                raise FileNotFoundError(path)
        return [(nm, isdir, size) for nm, isdir, c, size in self._entries(raw) if nm not in ('.', '..')]

    def read(self, path):
        parts = [p for p in re.split(r'[\\/]', path) if p]
        raw = self._read(self.root, self.nroot * 32)
        for k, part in enumerate(parts):
            for nm, isdir, c, size in self._entries(raw):
                if nm.upper() == part.upper():
                    if k == len(parts) - 1:
                        return self._chain(c, size)
                    raw = self._chain(c); break
            else:
                raise FileNotFoundError(path)


def scn_blocks(raw):
    """SCNnnn.DAT -> its text blocks (decompressed)"""
    sp = raw[2] << 4
    return S.blocks(lzs2(raw[sp+4:], struct.unpack_from('<I', raw, sp)[0]))


_VWF = None
def vwf():
    global _VWF
    if _VWF is None:
        _VWF = {}
        for ln in open(VWF_TSV, encoding='utf-8').read().splitlines():
            if ln and not ln.startswith('#'):
                c, _, ch = ln.partition('\t')
                _VWF[int(c, 16)] = ch
    return _VWF


def block_text(b, seg=False):
    """one English block as plain text: '@' = wait, line breaks as spaces, <i>..</i> =
    italic, commands dropped; stops at the block end (what follows it is stale).
    seg: a page wait ({p}, the end of a text segment) is '\x1f' """
    m = vwf(); out = []; ital = False
    for t in S.tokens(b):
        if t[0] == 't':
            ch = m.get(t[1], '')
            it = ch.startswith('~')
            if it:
                ch = ch[1:]
            if ch and ch != ' ' and it != ital:
                out.append('<i>' if it else '</i>'); ital = it
            out.append(ch)
        elif t[1] == '0':
            out.append('@')
        elif t[1] == 'p' and seg:
            out.append('\x1f')
        elif t[1] in ('n', 'N'):
            out.append(' ')
        elif t[1] == 'e':
            break
    if ital:
        out.append('</i>')
    s = ''.join(out)
    s = re.sub(r'(?<=[A-Za-z\'])0|0(?=[A-Za-z])', 'O', s)       # O and 0 share their tiles
    s = re.sub(r' *<i> *', ' <i>', s); s = re.sub(r' *</i>', '</i>', s)
    return re.sub(r'  +', ' ', s.replace('@ ', '@ ')).strip()


def scene_texts(img, seg=False):
    """{scene: [block text, ...]} for every SIZUKU/SCN/SCNnnn.DAT of a patched image"""
    h = img if isinstance(img, Hdi) else Hdi(img)
    out = {}
    for nm, isdir, _ in h.listdir('SIZUKU/SCN'):
        m = re.fullmatch(r'SCN(\d{3})\.DAT', nm, re.I)
        if m and not isdir:
            out[int(m.group(1))] = [block_text(b, seg) for b in scn_blocks(h.read('SIZUKU/SCN/' + nm))]
    return out


def main(a):
    h = Hdi(a[0])
    if a[1] == 'ls':
        for nm, isdir, size in h.listdir(a[2] if len(a) > 2 else 'SIZUKU'):
            print(('%-12s <DIR>' % nm) if isdir else '%-12s %8d' % (nm, size))
    elif a[1] == 'get':
        open(a[3], 'wb').write(h.read(a[2]))
    elif a[1] == 'text':
        for i, t in enumerate(scn_blocks(h.read('SIZUKU/SCN/SCN%03d.DAT' % int(a[2])))):
            print('%3d %s' % (i, block_text(t)))


if __name__ == '__main__':
    main(sys.argv[1:])
