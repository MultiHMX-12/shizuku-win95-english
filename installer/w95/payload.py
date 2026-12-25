#!/usr/bin/env python3
"""The W95 English patch's payload (installer.nsi carries it), with no game data and none of
the English patch's text in it:
  kit/install.py, kit/w/            the build tools the install needs (tools/, a subset)
  kit/recipe.json                   the English as a recipe over the player's English patch
                                    (tools/recipe.py; map/scnNNN.tsv)
  kit/d/SIZUKU.EXE.xd               xdelta of the player's SIZUKU.EXE -> the English one
  kit/d/knj_all.knj.xd              xdelta of their font (MAX_DATA.PAK) -> the English one
  kit/release.json                  SHA-1s: the originals the patch is made for, the result
  uninst.nsh                        the uninstaller's file list

  payload.py BUILD_DIR OUT_DIR      (BUILD_DIR = tools/build.py's output, built first)
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)
import config, recipe
from leafpak import Pak

# what install.py imports (and their data)
KIT_TOOLS = ['config.py', 'leafpak.py', 'sztext.py', 'szinsert.py', 'szfont.py', 'szvoice.py', 'hdi.py',
             'recipe.py', 'szcd.py', 'szmusic.py', 'pmd98.py', 'data/core.tsv', 'data/pc98_vwf.tsv',
             'data/voices.json']
# the files the install writes in the game folder (removed by the uninstaller)
MADE = ['MAX_EN.PAK', 'font_widths.bin', '_inmm.dll', '_inmmserv.exe', '_inmm.ini', 'SILENT.flac',
        'Shizuku (English).cmd', 'english_patch.log']
MADE_DIRS = ['CD', 'PC98', 'RENEWAL', 'VOICE']


def sha1(p):
    return hashlib.sha1(open(p, 'rb').read()).hexdigest()


def xdelta(src, dst, out):
    subprocess.run(['xdelta3', '-e', '-9', '-f', '-s', src, dst, out], check=True)


def main(build, out):
    game = config.get('w95_game')
    kit = os.path.join(out, 'kit')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(kit, 'd')); os.makedirs(os.path.join(kit, 'w', 'data'))
    if not os.path.exists(os.path.join(TOOLS, 'data', 'voices.json')):
        import szvoice
        szvoice.save()               # the voice table for this map (needs Shizuku Renewal)
    for f in KIT_TOOLS:
        shutil.copy2(os.path.join(TOOLS, f), os.path.join(kit, 'w', f))
    shutil.copy2(os.path.join(HERE, 'install.py'), kit)
    shutil.copy2(os.path.join(build, 'font_widths.bin'), os.path.join(kit, 'w', 'font_widths.bin'))
    recipe.make(config.get('eng_hdi'), os.path.join(kit, 'recipe.json'))
    # the release EXE: the build's, without the Debug menu
    import szexe
    exe = os.path.join(out, 'SIZUKU.EXE')
    szexe.patch(os.path.join(game, 'SIZUKU.EXE'), exe, open(os.path.join(build, 'font_widths.bin'), 'rb').read(),
                scene_names=[nm for nm, _, _ in Pak(os.path.join(game, 'MAX_DATA.PAK')).files], debug=False)
    xdelta(os.path.join(game, 'SIZUKU.EXE'), exe, os.path.join(kit, 'd', 'SIZUKU.EXE.xd'))
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
        open(a, 'wb').write(Pak(os.path.join(game, 'MAX_DATA.PAK')).get('knj_all.knj'))
        open(b, 'wb').write(Pak(os.path.join(build, 'MAX_EN.PAK')).get('knj_all.knj'))
        xdelta(a, b, os.path.join(kit, 'd', 'knj_all.knj.xd'))
    import build as B                # the release MAX_EN.PAK (a debug build's scene 205 differs)
    pak = os.path.join(out, 'MAX_EN.PAK')
    B.english_pak(pak, release=True)
    rel = {'original': {f: sha1(os.path.join(game, f)) for f in ('SIZUKU.EXE', 'MAX_DATA.PAK')},
           'english': {'SIZUKU.EXE': sha1(exe), 'MAX_EN.PAK': sha1(pak)}}
    os.remove(exe); os.remove(pak)
    json.dump(rel, open(os.path.join(kit, 'release.json'), 'w'), indent=1)
    with open(os.path.join(out, 'uninst.nsh'), 'w') as f:
        f.write('; written by payload.py\n')
        f.write('IfFileExists "$INSTDIR\\_original\\SIZUKU.EXE" 0 +3\n'
                '  Delete "$INSTDIR\\SIZUKU.EXE"\n'
                '  Rename "$INSTDIR\\_original\\SIZUKU.EXE" "$INSTDIR\\SIZUKU.EXE"\n')
        f.write('RMDir "$INSTDIR\\_original"\n')
        for m in MADE:
            f.write('Delete "$INSTDIR\\%s"\n' % m)
        for m in MADE_DIRS:
            f.write('RMDir /r "$INSTDIR\\%s"\n' % m)
    print('payload:', out, sum(os.path.getsize(os.path.join(r, x)) for r, _, fs in os.walk(out) for x in fs) // 1024, 'KB')


if __name__ == '__main__':
    main(*sys.argv[1:])
