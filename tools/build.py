#!/usr/bin/env python3
"""Full English build of Shizuku W95.

  build.py [--out W95/build] [--italic FONT.ttf]

Reads map/scnNNN.tsv (the translation; regenerate with szmap.py only if you want the
mapper's output back) and writes OUT/SIZUKU.EXE + OUT/MAX_EN.PAK (OUT/MAX_DATA.PAK = the
original Japanese pak, for the Language menu, patches/lang.c):
  * scnNNN.dat text blocks rebuilt with the English (szinsert.py), LZS-recompressed
  * knj_all.knj with the To Heart Latin glyphs + italics (szfont.py)
  * SIZUKU.EXE: English menus / messages / menu bar / settings dialog from map/exe.tsv
    (szexetext.py; the logo and other images stay Japanese), variable-width text
    (szexe.py, patches/vwf*), no disc check, and CD music through
    _inmm.dll (CD/NN.flac ripped once by szcd.py, _inmm.dll/_inmmserv.exe from To Heart)
  * soundtracks (szmusic.py): CD, PC-98 FM, Renewal OST in one _inmm.ini; picked in Settings
  * Debug menu (patches/debug.c): scene jump, script variables, endings/read scenes/CGs
    (left out with --release, and in the installer); scene 205 without the event images it
    shows (vis30-36), which no release has
  * Language menu (patches/lang.c): English or the original Japanese, restarts the game
  * launch.sh: starts _inmmserv.exe, then the game
  * VOICE/NNNN.WAV: the Renewal's voices (szvoice.py, from the Renewal install's voice.PAK)
Files that do not change keep their original bytes.
"""
import argparse, os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from leafpak import Pak, write_pak
import config, szfont, szinsert, szexe, szcd, szmusic, szvoice

ROOT = os.path.normpath(os.path.join(HERE, '..'))
GAME = config.get('w95_game')
INMM = config.get('inmm')
LAUNCH = """#!/usr/bin/env bash
# _inmmserv.exe has to be running before the game (race otherwise)
cd "$(dirname "$(readlink -f "$0")")" || exit 1
(wine _inmmserv.exe &)
sleep 3
wine SIZUKU.EXE "$@"
"""


def english_pak(path, release=True, italic=szfont.ITALIC_TTF):
    """PATH = MAX_EN.PAK (release: scene 205 as the game has it; else without its missing
    event images, so the Debug menu can play it) -> (font widths, scenes changed)"""
    font, widths = szfont.build(italic)
    enc = szinsert.Encoder(widths, szfont.charset())
    pk = Pak(os.path.join(GAME, 'MAX_DATA.PAK'))
    files = []; changed = 0
    for nm, pos, ln in pk.files:
        if nm.startswith('scn'):
            raw = pk.get(nm)
            if nm == 'scn205.dat' and not release:
                raw = szinsert.without_visuals(raw, {n for n, _, _ in pk.files})
            new = szinsert.build_scene(raw, szinsert.read_map(int(nm[3:6])), enc)
            if new is not raw:
                files.append((nm, new, False)); changed += 1; continue
        elif nm == 'knj_all.knj':
            files.append((nm, font, False)); continue
        files.append((nm, pk.d[pos:pos+ln], True))
    write_pak(path, files, pk.key)
    if enc.missing:
        print('missing glyphs (drawn as ?):', enc.missing)
    return widths, changed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=os.path.join(ROOT, 'W95', 'build'))
    ap.add_argument('--italic', default=szfont.ITALIC_TTF)
    ap.add_argument('--release', action='store_true', help='no Debug menu (what the installer ships)')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    widths, changed = english_pak(os.path.join(a.out, 'MAX_EN.PAK'), a.release, a.italic)
    pk = Pak(os.path.join(GAME, 'MAX_DATA.PAK'))
    shutil.copyfile(os.path.join(GAME, 'MAX_DATA.PAK'), os.path.join(a.out, 'MAX_DATA.PAK'))
    open(os.path.join(a.out, 'font_widths.bin'), 'wb').write(widths)
    n, _ = szexe.patch(os.path.join(GAME, 'SIZUKU.EXE'), os.path.join(a.out, 'SIZUKU.EXE'), widths,
                       scene_names=[nm for nm, _, _ in pk.files], debug=not a.release)
    for f in ('MAX_00.SAV', 'MAX_01.SAV', 'MAX_02.SAV'):
        if not os.path.exists(os.path.join(a.out, f)):
            shutil.copy2(os.path.join(GAME, f), a.out)
    szcd.main(a.out)
    szmusic.main(a.out)
    nv, conv = szvoice.build_audio(a.out)
    for f in ('_inmm.dll', '_inmmserv.exe'):
        if not os.path.exists(os.path.join(a.out, f)):
            shutil.copy2(os.path.join(INMM, f), a.out)
    sh = os.path.join(a.out, 'launch.sh')
    open(sh, 'w').write(LAUNCH); os.chmod(sh, 0o755)
    print(f'{a.out}: {changed} scenes in English, {n} EXE hooks, soundtracks cd/pc98/renewal via _inmm, '
          f'{nv} voice clips ({conv} converted)')


if __name__ == '__main__':
    main()
