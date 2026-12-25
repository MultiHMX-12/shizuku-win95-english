#!/usr/bin/env python3
"""szexe.py - patch SIZUKU.EXE (W95) for the English build.

Adds a .vwf section (patches/vwf.c + vwf.S, then the per-code width table) and writes the
hooks of patches/vwf_sites.S over the game's text drawers.
CD music: the WINMM.dll import becomes _INMM.dll and each imported name gets a leading "_"
(_inmm.dll plays the CD/NN.flac tracks listed in _inmm.ini instead of CD audio).
No disc check: patches/nocd_sites.S.
Debug menu (scene jump, variables and flags): patches/debug.c (debug_sites.S).
Window size kept in sizuku.ini: patches/window.c.
Skip text with Ctrl (+ unread) in the settings dialog: patches/skip.c.
Mouse wheel / Page Up-Down / arrows open and scroll the log: patches/backlog.c (backlog_sites.S).
Soundtrack choice in the settings dialog: patches/ost.c (ost_sites.S; _inmm.ini from szmusic.py).
Page breaks inside a text block (English longer than a page): patches/page.c (page_sites.S).
Voices: patches/voice.c, from the text codes szinsert.py adds (szvoice.py); the drawer hooks
in vwf.S hand them over; a PCM sound right before a voice (voice.S, voice_sites.S) is left out
while voices play.
English/Japanese (patches/lang.c, Language menu): the English build reads max_en.pak; the
.vwf section holds lang_table, the original bytes of every English-only change, which
lang_init writes back at start-up in Japanese, and the resource directory then points at
.rsrc3 (the Japanese menu/dialog) instead of .rsrc2.

  szexe.py IN.EXE OUT.EXE --widths widths.bin
"""
import argparse, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cpatch, szexetext, szinsert, szfont

IMAGE_BASE = 0x400000
SEC_NAME = b'.vwf\0\0\0\0'
SEC_SIZE = 0x10000
CODE_OFF, TABLE_OFF, SCENES_OFF, LANG_OFF = 0x40, 0x4000, 0x5000, 0xC000
PAK_NAME = 0x413BE0          # "max_data.pak"
NCODE = 0xA00

OST = {
    0x404741: bytes.fromhex('8a90283b4100'),
    0x407BCE: bytes.fromhex('68e0ad4000'),
    0x4029F4: bytes.fromhex('e867210000'),
}

DEBUG = {
    0x4067AF: bytes.fromhex('e8cc590000'),
    0x40C817: bytes.fromhex('e864f9ffff'),
    0x4072D6: bytes.fromhex('c744242870744000'),
}

MUSICMODE = {
    0x40EE9F: bytes.fromhex('8d4836'),
    0x40EEA9: bytes.fromhex('682a020000'),
    0x40EEAF: bytes.fromhex('68f0000000'),
    0x40EEED: bytes.fromhex('68f0000000'),
    0x40EFCE: bytes.fromhex('6a60'),
    0x40EFEA: bytes.fromhex('6a60'),
    0x40F01F: bytes.fromhex('6a60'),
    0x40F03B: bytes.fromhex('6a60'),
    0x40EF10: bytes.fromhex('e87b5fffff'),
    0x40EF3A: bytes.fromhex('e8515fffff'),
    0x40EFE5: bytes.fromhex('6882000000'),
    0x40F036: bytes.fromhex('68e6000000'),
}

VOICE = {
    0x405691: bytes.fromhex('e8eaf1ffff'),
}
SKIP = {
    0x4040E4: bytes.fromhex('e887830000'),
    0x404446: bytes.fromhex('e825800000'),
    0x40C1E9: bytes.fromhex('e882020000'),
}

PAGE = {
    0x40D83F: bytes.fromhex('e95ce6ffff'),
    0x40D5F3: bytes.fromhex('66391dc4bd4100'),
    0x405A17: bytes.fromhex('66890de8aa4100'),
}

BACKLOG = {
    0x40671B: bytes.fromhex('f6c1407461'),
    0x403B89: bytes.fromhex('f60598ba41000474' '37'),
}

NOCD = {
    0x402797: bytes.fromhex('6683fe01743c'),
}

ORIGINAL = {
    0x405AE4: bytes.fromhex('66395c241e'),
    0x40618B: bytes.fromhex('6685c97431'),
    0x40647E: bytes.fromhex('6685c0741a'),
    0x405B24: bytes.fromhex('668305248a410018'),
    0x4061C1: bytes.fromhex('668305248a410018'),
    0x40649D: bytes.fromhex('668344241218'),
    0x40D6C2: bytes.fromhex('6685c97432'),
    0x40D6F9: bytes.fromhex('668305b66c410018'),
}


def sections(d):
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    n = struct.unpack_from('<H', d, pe + 6)[0]
    opt = struct.unpack_from('<H', d, pe + 20)[0]
    first = pe + 24 + opt
    out = []
    for i in range(n):
        o = first + 40*i
        name = bytes(d[o:o+8]); vs, va, rs, ro = struct.unpack_from('<IIII', d, o + 8)
        out.append((name, va, vs, ro, rs, o))
    return pe, first, out


def va_to_off(d, va):
    for name, sva, vs, ro, rs, _ in sections(d)[2]:
        if sva <= va - IMAGE_BASE < sva + max(vs, rs):
            return va - IMAGE_BASE - sva + ro
    raise ValueError(hex(va))


def add_section(d, size, name=SEC_NAME, flags=0xE0000020):
    """append a section, -> its RVA"""
    pe, first, secs = sections(d)
    salign = struct.unpack_from('<I', d, pe + 24 + 32)[0]
    falign = struct.unpack_from('<I', d, pe + 24 + 36)[0]
    hdr_end = first + 40*(len(secs) + 1)
    if hdr_end > struct.unpack_from('<I', d, pe + 24 + 60)[0]:
        sys.exit('no room for another section header')
    last = max(secs, key=lambda s: s[1])
    rva = (last[1] + max(last[2], last[4]) + salign - 1) // salign * salign
    raw = (len(d) + falign - 1) // falign * falign
    d.extend(bytes(raw - len(d)))
    rsize = (size + falign - 1) // falign * falign
    o = first + 40*len(secs)
    d[o:o+40] = name.ljust(8, b'\0') + struct.pack('<IIIIIIHHI', size, rva, rsize, raw, 0, 0, 0, 0, flags)
    struct.pack_into('<H', d, pe + 6, len(secs) + 1)
    struct.pack_into('<I', d, pe + 24 + 56, (rva + size + salign - 1) // salign * salign)
    d.extend(bytes(rsize))
    return rva


def cstr(d, o):
    return bytes(d[o:d.index(0, o)])


def inmm_import(d):
    """WINMM.dll -> _INMM.dll, every by-name import "x" -> "_x"; -> number of functions"""
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    imp = struct.unpack_from('<I', d, pe + 24 + 104)[0]
    o = va_to_off(d, IMAGE_BASE + imp)
    while True:
        oft, _, _, name_rva, ft = struct.unpack_from('<IIIII', d, o)
        if not name_rva:
            sys.exit('no WINMM.dll import')
        no = va_to_off(d, IMAGE_BASE + name_rva)
        if cstr(d, no).upper() == b'WINMM.DLL':
            d[no:no + 9] = b'_INMM.dll'
            n = 0
            for t0 in {oft, ft} - {0}:
                t = va_to_off(d, IMAGE_BASE + t0)
                while True:
                    e = struct.unpack_from('<I', d, t)[0]
                    if not e:
                        break
                    if not e & 0x80000000:
                        h = va_to_off(d, IMAGE_BASE + e) + 2
                        if d[h] != ord('_'):
                            d[h] = ord('_'); n += 1
                    t += 4
            return n
        o += 20


def exe_text(d, widths, rows, debug=True):
    """English EXE strings (map/exe.tsv): .entxt section + repointed references, .rsrc2"""
    enc = szinsert.Encoder(widths, szfont.charset())
    refs = szexetext.relocs(d)
    blob, _ = szexetext.build_data(d, rows, enc, 0)
    rva = add_section(d, max(len(blob), 1), b'.entxt', 0xC0000040)
    blob, moved = szexetext.build_data(d, rows, enc, IMAGE_BASE + rva)
    o = va_to_off(d, IMAGE_BASE + rva); d[o:o+len(blob)] = blob
    n = szexetext.repoint(d, moved, refs)
    res = {}
    for en, nm in ((True, b'.rsrc2'), (False, b'.rsrc3')):
        probe = szexetext.build_rsrc(d, rows, 0, en, debug)
        rrva = add_section(d, len(probe), nm, 0x40000040)
        rs = szexetext.build_rsrc(d, rows, rrva, en, debug)
        o = va_to_off(d, IMAGE_BASE + rrva); d[o:o+len(rs)] = rs
        res[en] = (rrva, len(rs))
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    struct.pack_into('<II', d, pe + 24 + 96 + 16, *res[True])
    if enc.missing:
        print('EXE text, missing glyphs:', enc.missing)
    return len(moved), n, res[False]


def lang_table(d, common, nsec, jp_res):
    """original bytes of the English-only changes (bytes of the first nsec sections that
    differ from common, plus the resource directory entry) -> table for lang.c"""
    ranges = []
    for name, va, vs, ro, rs, _ in sections(d)[2][:nsec]:
        n = min(vs, rs); i = 0
        while i < n:
            if d[ro + i] == common[ro + i]:
                i += 1; continue
            j = i
            while j < n and (d[ro + j] != common[ro + j] or
                             any(d[ro + k] != common[ro + k] for k in range(j, min(j + 8, n)))):
                j += 1
            ranges.append((IMAGE_BASE + va + i, bytes(common[ro + i:ro + j])))
            i = j
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    ranges.append((IMAGE_BASE + pe + 24 + 96 + 16, struct.pack('<II', *jp_res)))
    head = struct.pack('<I', len(ranges)); blob = b''
    for va, b in ranges:
        head += struct.pack('<III', va, len(b), len(blob)); blob += b
    return head + blob, len(ranges)


def patch(src, dst, widths, inmm=True, rows=None, scene_names=None, debug=True):
    """debug=False: no Debug menu (release builds; patches/debug.c DEBUG_MENU=0)"""
    d = bytearray(open(src, 'rb').read())
    if any(s[0] == SEC_NAME for s in sections(d)[2]):
        sys.exit(f'{src} is already patched')
    if len(widths) != NCODE:
        sys.exit(f'width table: {len(widths)} bytes, expected {NCODE}')
    rva = add_section(d, SEC_SIZE)
    base = IMAGE_BASE + rva
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    entry = struct.unpack_from('<I', d, pe + 40)[0]
    code, syms = cpatch.build(['vwf.c', 'vwf.S', 'ost.c', 'ost.S', 'debug.c', 'lang.c', 'lang.S', 'window.c', 'musicmode.c', 'skip.c', 'backlog.c', 'backlog.S', 'voice.c', 'voice.S', 'page.c', 'page.S'], base + CODE_OFF,
                              defsyms={'width_table': base + TABLE_OFF,
                                       'dbg_scene_table': base + SCENES_OFF,
                                       'lang_table': base + LANG_OFF,
                                       'orig_entry': IMAGE_BASE + entry},
                              defines={'DEBUG_MENU': int(bool(debug))})
    if CODE_OFF + len(code) > TABLE_OFF:
        sys.exit('patch code overlaps the width table')
    so = va_to_off(d, base)
    d[so + CODE_OFF:so + CODE_OFF + len(code)] = code
    d[so + TABLE_OFF:so + TABLE_OFF + NCODE] = widths
    scenes = szexetext.debug_scene_table(scene_names or []) if debug else b'\0\0'
    if SCENES_OFF + len(scenes) > SEC_SIZE:
        sys.exit('debug scene list does not fit')
    d[so + SCENES_OFF:so + SCENES_OFF + len(scenes)] = scenes
    cpatch.apply_sites(d, 'ost_sites.S', OST, lambda a: va_to_off(d, a), src,
                       defines={'OST_HOOK': hex(syms['ost_hook']), 'SETTINGS_PROC': hex(syms['settings_proc']),
                                'OST_TEASER_MUSIC': hex(syms['ost_teaser_music'])})
    cpatch.apply_sites(d, 'debug_sites.S', DEBUG, lambda a: va_to_off(d, a), src,
                       defines={'DBG_RCLICK': hex(syms['dbg_rclick']), 'DBG_WNDPROC': hex(syms['dbg_wndproc'])})
    cpatch.apply_sites(d, 'nocd_sites.S', NOCD, lambda a: va_to_off(d, a), src)
    cpatch.apply_sites(d, 'skip_sites.S', SKIP, lambda a: va_to_off(d, a), src,
                       defines={'MENU_WRAP': hex(syms['menu_wrap'])})
    cpatch.apply_sites(d, 'voice_sites.S', VOICE, lambda a: va_to_off(d, a), src,
                       defines={'PCM_PLAY_HOOK': hex(syms['pcm_play_hook'])})
    cpatch.apply_sites(d, 'page_sites.S', PAGE, lambda a: va_to_off(d, a), src,
                       defines={k.upper(): hex(syms[k]) for k in ('page_wait_hook', 'page_skip_hook', 'page_instant_hook')})
    cpatch.apply_sites(d, 'backlog_sites.S', BACKLOG, lambda a: va_to_off(d, a), src,
                       defines={'BL_WAIT_HOOK': hex(syms['bl_wait_hook']), 'BL_DOWN_HOOK': hex(syms['bl_down_hook'])})
    if inmm:
        inmm_import(d)
    struct.pack_into('<I', d, pe + 40, syms['lang_entry'] - IMAGE_BASE)
    # everything above is in both languages, everything below only in English
    common = bytes(d); nsec = len(sections(d)[2])
    defs = {k.upper(): hex(syms[k]) for k in ('save1', 'save2', 'save3', 'save4', 'adv_x', 'adv_local', 'adv_t')}
    n = cpatch.apply_sites(d, 'vwf_sites.S', ORIGINAL, lambda a: va_to_off(d, a), src, defines=defs)
    cpatch.apply_sites(d, 'musicmode_sites.S', MUSICMODE, lambda a: va_to_off(d, a), src,
                       defines={'MM_NAME': hex(syms['mm_name']), 'MM_TITLE': hex(syms['mm_title'])})
    po = va_to_off(d, PAK_NAME)
    if d[po:po + 13] != b'max_data.pak\0':
        sys.exit('pak name not found')
    d[po:po + 13] = b'max_en.pak\0\0\0'
    if rows is None:
        rows = szexetext.read_tsv()
    if rows:
        ns, nr, jp_res = exe_text(d, widths, rows, debug)
        print(f'EXE text: {ns} strings moved, {nr} references repointed, menus/dialog rebuilt')
    else:
        sys.exit('no map/exe.tsv rows')
    lt, nl = lang_table(d, common, nsec - 1, jp_res)
    if len(lt) > SEC_SIZE - LANG_OFF:
        sys.exit(f'lang table: {len(lt)} bytes, no room')
    d[so + LANG_OFF:so + LANG_OFF + len(lt)] = lt
    print(f'Japanese: {nl} ranges, {len(lt)} bytes restored at start-up')
    open(dst, 'wb').write(d)
    return n, base


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input'); ap.add_argument('output'); ap.add_argument('--widths', required=True)
    a = ap.parse_args()
    n, base = patch(a.input, a.output, open(a.widths, 'rb').read())
    print(f'{a.output}: .vwf at {base:#x}, {n} hooks')
