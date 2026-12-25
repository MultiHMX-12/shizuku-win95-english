#!/usr/bin/env python3
"""pmd98.py - the PC-98 version's music (HDI SIZUKU\\MUS\\SZ_FMnn.FM) rendered to VGM by the game's
own driver, SIZUKU\\PMD.COM
(the .FM files are the compiled PMD songs (.M), Leaf-LZSS packed: u32 size, then lzs2 data) (P.M.D. 4.8c, KAJA), run in an x86 emulator (unicorn).

The emulated PC-98 has a PC-9801-26K board (YM2203 at ports 188h/18Ah, 3.9936 MHz, INT0 = IRQ3 =
vector 0Bh): PMD installs itself (MS-DOS calls answered here), the song is copied to the
buffer INT 60h AH=06 gives and started with AH=00, then the YM2203 timers are run: at each
overflow the driver's interrupt handler is called. Every write to the chip goes to the VGM with
the time between them. The loop: PMD counts the song's loops (INT 60h AH=0Ah: AL, FFh = ended); the VGM loops
from the first count to the second. A song that ends (no loop) stops there.

Needs unicorn (pip install unicorn).

  pmd98.py HDI OUTDIR         -> OUTDIR/SZ_FMnn.vgm for every SZ_FM*.FM on the HDI
  pmd98.py PMD.COM SONG.FM OUT.vgm
"""
import os, struct, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from leafpak import lzs2
from unicorn import Uc, UcError, UC_ARCH_X86, UC_MODE_16, UC_HOOK_INTR, UC_HOOK_INSN, UC_HOOK_CODE
from unicorn.x86_const import *

CLOCK = 3993600
RATE = 44100
PSP = 0x1000
STUB = 0xF000                   # F000:0000 = the return address of the calls into PMD
MAX_SEC = 900


class Pmd:
    def __init__(self, com):
        mu = self.mu = Uc(UC_ARCH_X86, UC_MODE_16)
        mu.mem_map(0, 0x110000)
        w16 = lambda a, v: mu.mem_write(a, struct.pack('<H', v))
        mu.mem_write(PSP * 16, b'\xcd\x20' + bytes(0xFE))
        w16(PSP * 16 + 2, 0xA000)
        w16(PSP * 16 + 0x2C, 0x0F00)
        mu.mem_write(PSP * 16 + 0x80, b'\x00\x0d')
        mu.mem_write(0x0F00 * 16, b'PATH=A:\\\x00\x00\x01\x00A:\\PMD.COM\x00')
        mu.mem_write(PSP * 16 + 0x100, com)
        mu.mem_write(0xFFF * 16, b'Z' + struct.pack('<HH', PSP, 0x9000))
        w16(0x80 * 16 + 0x14, 0); w16(0x80 * 16 + 0x16, 0x90)    # LoL+4: system file tables
        mu.mem_write(0x90 * 16, b'\xff\xff\xff\xff\x01\x00' + bytes(0x40))
        mu.mem_write(STUB * 16, b'\xf4')
        self.reg = [0] * 256; self.addr = 0; self.status = 0
        self.ta = self.tb = 0; self.ctl = 0
        self.log = None
        mu.hook_add(UC_HOOK_INTR, self._int)
        mu.hook_add(UC_HOOK_INSN, self._in, None, 1, 0, UC_X86_INS_IN)
        mu.hook_add(UC_HOOK_INSN, self._out, None, 1, 0, UC_X86_INS_OUT)
        # the CPU-speed measure counts timer interrupts over a busy loop: none here, so give
        # it a count (only the wait between chip writes depends on it)
        mu.hook_add(UC_HOOK_CODE, lambda mu, a, s, u: mu.reg_write(UC_X86_REG_BX, 0x40),
                    None, PSP * 16 + 0x4FF8, PSP * 16 + 0x4FF8)
        for r in (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS):
            mu.reg_write(r, PSP)
        mu.reg_write(UC_X86_REG_SP, 0xFFFE)
        self.done = False
        mu.emu_start(0x100, 0, count=5_000_000)
        if not self.done:
            raise RuntimeError('PMD did not stay resident')

    # MS-DOS, as much as PMD.COM asks at start-up
    def _int(self, mu, n, ud):
        R = mu.reg_write; G = mu.reg_read
        ah = G(UC_X86_REG_AH); al = G(UC_X86_REG_AL)
        clc = lambda: R(UC_X86_REG_EFLAGS, G(UC_X86_REG_EFLAGS) & ~1)
        if n == 0x21:
            if ah == 0x30:
                R(UC_X86_REG_AX, 0x0005)
            elif ah == 0x52:
                R(UC_X86_REG_ES, 0x80); R(UC_X86_REG_BX, 0x10)
            elif ah == 0x35:
                o, s = struct.unpack('<HH', mu.mem_read(al * 4, 4))
                R(UC_X86_REG_BX, o); R(UC_X86_REG_ES, s)
            elif ah == 0x25:
                mu.mem_write(al * 4, struct.pack('<HH', G(UC_X86_REG_DX), G(UC_X86_REG_DS)))
            elif ah in (0x02, 0x09, 0x49, 0x4A):
                clc()
            elif ah == 0x31:
                self.done = True; mu.emu_stop()
            elif ah == 0x4C:
                mu.emu_stop()
            else:
                raise RuntimeError(f'INT 21h AH={ah:02x}')
        elif n == 0x20:
            mu.emu_stop()
        else:
            raise RuntimeError(f'INT {n:02x}h')

    def _in(self, mu, port, size, ud):
        if port == 0x188:
            return self.status
        if port == 0x18A:
            if self.addr < 0x10:
                return self.reg[self.addr]
            return 0 if self.addr == 0xFF else 0xFF
        if port & 0xFF == 0x88:
            return 0
        return 0xFF

    def _out(self, mu, port, size, val, ud):
        val &= 0xFF
        if port == 0x188:
            self.addr = val
        elif port == 0x18A:
            a = self.addr
            self.reg[a] = val
            if a == 0x24: self.ta = (self.ta & 3) | val << 2
            elif a == 0x25: self.ta = (self.ta & ~3) | (val & 3)
            elif a == 0x26: self.tb = val
            elif a == 0x27:
                if val & 0x10: self.status &= ~1
                if val & 0x20: self.status &= ~2
                if (val & 1) and not (self.ctl & 1): self.next_a = None
                if (val & 2) and not (self.ctl & 2): self.next_b = None
                self.ctl = val
            if self.log is not None:
                self.log.append((self.t, a, val))

    def call(self, vec, **regs):
        mu = self.mu
        o, s = struct.unpack('<HH', mu.mem_read(vec * 4, 4))
        for k, v in regs.items():
            mu.reg_write(getattr(sys.modules[__name__], 'UC_X86_REG_' + k.upper()), v)
        mu.reg_write(UC_X86_REG_SS, 0x0E00); mu.reg_write(UC_X86_REG_SP, 0xFFF0)
        sp = 0xFFF0 - 6
        mu.mem_write(0x0E00 * 16 + sp, struct.pack('<HHH', 0, STUB, 0x0202))
        mu.reg_write(UC_X86_REG_SP, sp)
        mu.reg_write(UC_X86_REG_CS, s)
        mu.emu_start(o, STUB * 16, count=2_000_000)
        return {k: mu.reg_read(getattr(sys.modules[__name__], 'UC_X86_REG_' + k))
                for k in ('AX', 'BX', 'CX', 'DX', 'DS', 'ES')}

    def song(self, data):
        r = self.call(0x60, ax=0x0600)
        self.mu.mem_write(r['DS'] * 16 + r['DX'], data)
        self.t = 0; self.log = []; self.next_a = self.next_b = None
        self.call(0x60, ax=0x0000)

    def period(self, which):
        if which == 'a':
            return 72 * (1024 - self.ta) * RATE / CLOCK
        return 1152 * (256 - self.tb) * RATE / CLOCK

    def status_word(self):
        return self.call(0x60, ax=0x0A00)['AX']

    def run(self, seconds):
        """advance the timers, calling the handler at each overflow; yields after each call"""
        end = self.t + seconds * RATE
        while self.t < end:
            if self.ctl & 1 and self.next_a is None: self.next_a = self.t + self.period('a')
            if self.ctl & 2 and self.next_b is None: self.next_b = self.t + self.period('b')
            cand = [x for x in (self.next_a if self.ctl & 1 else None,
                                self.next_b if self.ctl & 2 else None) if x is not None]
            if not cand:
                return
            t = min(cand)
            self.t = t
            if self.ctl & 1 and self.next_a == t:
                if self.ctl & 4: self.status |= 1
                self.next_a = t + self.period('a')
            if self.ctl & 2 and self.next_b == t:
                if self.ctl & 8: self.status |= 2
                self.next_b = t + self.period('b')
            if self.status:
                self.call(0x0B)
                yield t


def vgm(log, total, loop=None):
    """log [(time, reg, val)] -> VGM 1.51 bytes (YM2203)"""
    body = bytearray(); last = 0; loop_off = None
    def wait(n):
        while n > 0:
            k = min(n, 65535); body.extend(b'\x61' + struct.pack('<H', k)); n -= k
    for t, a, v in log:
        if loop is not None and loop_off is None and t >= loop:
            wait(round(loop) - last); last = round(loop); loop_off = len(body)
        wait(round(t) - last); last = max(last, round(t))
        body.extend(bytes((0x55, a, v)))
    if loop is not None and loop_off is None:
        wait(round(loop) - last); last = round(loop); loop_off = len(body)
    wait(round(total) - last)
    body.append(0x66)
    h = bytearray(0x80)
    h[0:4] = b'Vgm '
    struct.pack_into('<I', h, 0x04, 0x80 + len(body) - 4)
    struct.pack_into('<I', h, 0x08, 0x151)
    struct.pack_into('<I', h, 0x18, round(total))
    if loop is not None:
        struct.pack_into('<I', h, 0x1C, 0x80 + loop_off - 0x1C)
        struct.pack_into('<I', h, 0x20, round(total) - round(loop))
    struct.pack_into('<I', h, 0x34, 0x80 - 0x34)
    struct.pack_into('<I', h, 0x44, CLOCK)
    return bytes(h + body)


def unpack(fm):
    return lzs2(fm[4:], struct.unpack_from('<I', fm)[0])


def render(com, fm, debug=False):
    data = unpack(fm)
    p = Pmd(com)
    p.song(data)
    first = None; prev = None
    for t in p.run(MAX_SEC):
        s = p.status_word()
        if debug and s != prev:
            print(f'{t / RATE:8.2f}s status {s:04x}')
        loops = s & 0xFF
        if prev is not None and loops != prev & 0xFF:
            if loops == 0xFF:               # the song ended
                return vgm(p.log, t)
            if first is None:
                first = t
            else:           # loop from one pass before the first count, as gamerips do
                return vgm([x for x in p.log if x[0] < first], first, 2 * first - t)
        prev = s
    return vgm(p.log, p.t)


def from_hdi(img, outdir, songs=None):
    """OUTDIR/SZ_FMnn.vgm for the songs of the image (all, or the numbers in songs)"""
    import hdi
    os.makedirs(outdir, exist_ok=True)
    h = hdi.Hdi(img)
    com = h.read('SIZUKU/PMD.COM')
    for nm, isdir, _ in h.listdir('SIZUKU/MUS'):
        if isdir or not nm.upper().endswith('.FM'):
            continue
        if songs is not None and int(nm[5:7]) not in songs:
            continue
        out = os.path.join(outdir, nm[:-3].upper() + '.vgm')
        if not os.path.exists(out):
            open(out, 'wb').write(render(com, h.read('SIZUKU/MUS/' + nm)))


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2:
        from_hdi(*a)
    else:
        open(a[2], 'wb').write(render(open(a[0], 'rb').read(), open(a[1], 'rb').read(), debug=True))
