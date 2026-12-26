#!/usr/bin/env python3
"""Soundtrack sets for _inmm: the W95 CD audio, the PC-98 FM soundtrack (SZ_FMnn songs
of a PC-98 image, Japanese or English, rendered by pmd98.py and vgm2wav to FLAC) and the Renewal soundtrack
(the Renewal's bgm.PAK: intro + loop twice + fade, to FLAC; or the OST album's MP3s as they are).

The game plays CD track table[bgm]+2 (FUN_004046a0, table at 0x413B28) and _inmm.ini lists one
file per audio track from track 2. _inmm.ini holds the three sets one after the other (26 tracks
each: CD, PC-98, Renewal - CD tracks 2-26, then the title menu teaser's slot as track 27, silent);
patches/ost.c adds 26 per set to the track number, chosen in the game's settings dialog.

Track mapping: PC-98 pieces matched to the CD tracks by audio (chroma + DTW, one-to-one; the
HDI songs then matched to those by chip writes and loop lengths); the
Renewal album shares the PC-98 titles, audio-confirmed except tracks 8, 9, 13, 14 (heavily
re-arranged, matched by title). Tracks without a counterpart fall back to the CD audio.

  szmusic.py OUTDIR      (OUTDIR/CD must already hold the CD rip, see szcd.py)
"""
import glob, os, shutil, struct, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config

ROOT = os.path.dirname(HERE)
VGM2WAV = config.get('vgm2wav') or 'vgm2wav'
# the title menu's "Coming soon" teaser slot (patches/ost.c plays track 27): silent
TEASER = 'SILENT.flac'

# CD track -> (PC-98 song SZ_FMnn, Renewal album track number); None = use the CD track
MAP = {
    2: (0, None),     # Leaf (jingle)
    3: (1, 3),        # Invitation to insanity
    4: (2, 2),        # Boredom
    5: (3, 5),        # Valley
    6: (4, 6),        # Smoking Walk -Theme of NAGASE-
    7: (5, 10),      # Held Aloft
    8: (6, 8),        # Friend -Theme of MIZUHO-
    9: (7, 7),        # sunny-side up -Theme of SAORI-
    10: (8, 9),      # When the World Changes -Theme of RURIKO-
    11: (9, 11),     # Unrest
    12: (10, 12),     # Chance Meeting
    13: (11, 13),     # Beyond the Fog
    14: (12, 17),     # Even When Everything is Gone
    15: (13, 16),     # BLUE HEAVEN
    16: (15, 1),       # Shizuku -Drops-
    17: (16, 19),     # MOON PHASE
    18: (17, 20),     # Step under the moonlight
    19: (18, 18),     # Lunar Eclipse
    20: (19, 14),     # Confrontation
    21: (20, 15),     # HEAT WAVE
    22: (21, 4),       # Insanity
    23: (22, 21),     # music box
    24: (23, None),   # music box (ending)
    25: (24, None),   # School Bell
    26: (None, None), # not in the game's BGM table
}


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def ffmpeg(*args):
    run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args])


def vgm_to_flac(src, dst):
    """two passes of the loop, then an 8 s fade (as the gamerips)"""
    wav = dst + '.wav'
    run([VGM2WAV, '--loops', '2', '--fade', '8', src, wav], capture_output=True)
    ffmpeg('-i', wav, '-c:a', 'flac', dst)
    os.remove(wav)


def lac_read(path):
    """Renewal LAC pack (bgm.PAK) -> [(name, data)]"""
    d = open(path, 'rb').read()
    n = struct.unpack_from('<I', d, 4)[0]; out = []
    for i in range(n):
        o = 8 + 40 * i
        name = bytes(255 - b for b in d[o:o + 32].split(b'\0')[0]).decode('cp932')
        size, off = struct.unpack_from('<II', d, o + 32)
        out.append((name, d[off:off + size]))
    return out


# W95 BGM number -> CD track (SIZUKU.EXE's table at 0x413B28, + 2); the Renewal numbers its BGM the same
BGM_TABLE = dict(enumerate([2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 2, 16, 17, 18, 19, 20, 21, 22, 23]))


def bgm_table(exe=None):
    return dict(BGM_TABLE)


def renewal_pieces(pak, exe):
    """CD track -> (intro ogg, loop ogg or None) from the Renewal's bgm.PAK (its BGM numbers
    are the W95 ones)"""
    files = dict(lac_read(pak)); out = {}
    for n, t in bgm_table(exe).items():
        if t in out:
            continue
        if 'BGM_%03d.OGG' % n in files:
            out[t] = (files['BGM_%03d.OGG' % n], None)
        elif 'BGM_%03d_A.OGG' % n in files:
            out[t] = (files['BGM_%03d_A.OGG' % n], files.get('BGM_%03d_B.OGG' % n))
    return out


def ogg_to_flac(intro, loop, dst):
    """the intro, the loop twice, an 8 s fade on the second (one file, as _inmm loops it)"""
    with tempfile.TemporaryDirectory() as tmp:
        a = os.path.join(tmp, 'a.ogg'); open(a, 'wb').write(intro)
        if loop is None:
            ffmpeg('-i', a, '-c:a', 'flac', dst); return
        b = os.path.join(tmp, 'b.ogg'); open(b, 'wb').write(loop)
        dur = float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', b],
                        capture_output=True, text=True).stdout)
        ffmpeg('-i', a, '-i', b, '-i', b, '-filter_complex',
               '[1:a]atrim=0:%.3f,afade=t=out:st=%.3f:d=8[f];[0:a][2:a][f]concat=n=3:v=0:a=1' % (dur, max(dur - 8, 0)),
               '-c:a', 'flac', dst)


def _find(folder, pattern):
    hits = glob.glob(os.path.join(glob.escape(folder), pattern))
    return hits[0] if len(hits) == 1 else None


def write_ini(path, lines):
    open(path, 'w', newline='\r\n').write('\n'.join(lines) + '\n')


def main(outdir, hdi=None, renewal=None, ost=None, exe=None, log=print):
    """_inmm.ini with the sets: CD (OUTDIR/CD, szcd.py), PC-98 (from a PC-98 image,
    Japanese or English), Renewal (its bgm.PAK, or the OST album's MP3s "N. - title.mp3"); a set without its
    source falls back to the CD tracks"""
    hdi = hdi or config.pc98_hdi()
    if renewal is None:
        renewal = config.path('renewal_game', 'bgm.PAK')
    ost = ost or config.get('ost_dir')
    exe = exe or config.path('w95_game', 'SIZUKU.EXE')
    sets = {'cd': [], 'pc98': [], 'renewal': []}
    vgm = os.path.join(outdir, 'PC98', 'vgm')
    have98 = hdi and os.path.exists(hdi)
    need = {g for t, (g, _) in MAP.items() if g is not None and not os.path.exists(os.path.join(outdir, 'PC98', '%02d.flac' % t))}
    if have98 and need:
        import pmd98
        log('PC-98 soundtrack: rendering the songs from the PC-98 image')
        pmd98.from_hdi(hdi, vgm, need)
    ren = renewal_pieces(renewal, exe) if renewal and os.path.exists(renewal) else None
    if ren is None and not (ost and os.path.isdir(ost)):
        ost = None
    for t in sorted(MAP):
        cd = 'CD\\%02d.flac' % t
        sets['cd'].append(cd)
        g, r = MAP[t]
        if g is not None and have98:
            dst = os.path.join(outdir, 'PC98', '%02d.flac' % t)
            if not os.path.exists(dst):
                vgm_to_flac(os.path.join(vgm, 'SZ_FM%02d.vgm' % g), dst)
            sets['pc98'].append('PC98\\%02d.flac' % t)
        else:
            sets['pc98'].append(cd)
        name = None
        if ren is not None and t in ren and r:
            name = 'RENEWAL\\%02d.flac' % t
            dst = os.path.join(outdir, 'RENEWAL', '%02d.flac' % t)
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                ogg_to_flac(*ren[t], dst)
        elif ost and r and _find(ost, '%d. - *.mp3' % r):
            name = 'RENEWAL\\%02d.mp3' % t
            dst = os.path.join(outdir, 'RENEWAL', '%02d.mp3' % t)
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(_find(ost, '%d. - *.mp3' % r), dst)
        sets['renewal'].append(name or cd)
    if have98 and os.path.isdir(vgm):
        shutil.rmtree(vgm)
    silent = os.path.join(outdir, TEASER)
    if not os.path.exists(silent):
        ffmpeg('-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo', '-t', '1', '-c:a', 'flac', silent)
    for name in sets:
        sets[name].append(TEASER)
    write_ini(os.path.join(outdir, '_inmm.ini'), sets['cd'] + sets['pc98'] + sets['renewal'])
    return {k: sum(1 for x in v if not x.startswith('CD') and x != TEASER) for k, v in sets.items()}


if __name__ == '__main__':
    print(main(sys.argv[1]))
