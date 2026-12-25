"""Run by the installer (installer.nsi) from the kit it unpacked into the player's Shizuku
(Windows 95) folder (_en_setup). Everything copyrighted comes from the player's own files:
  - SIZUKU.EXE and the font are xdelta patches of theirs (d/);
  - the English text comes from their PC-98 English patch (.hdi), with our edits
    (recipe.json, w/recipe.py), put into their MAX_DATA.PAK's scenes as MAX_EN.PAK;
  - the soundtracks from their CD (drive or image), their English patch's PC-98 music and their
    Shizuku Renewal (or its soundtrack album); the voices from their Renewal's voice.PAK.

    python install.py core ENG.HDI
    python install.py cd IMAGE|D:             (.mds or .cue, or the CD's drive)
    python install.py music ENG.HDI [RENEWAL_DIR|-] [OST_DIR|-]
    python install.py voices RENEWAL_DIR

The working folder is the game folder. Progress goes to _en_setup/progress.txt (UTF-16LE: the
bar's position 0-30000, the status line, then "END <exit code>"), the log to
english_patch.log. Exit 2: made, but the result differs from the release (another version of
the English patch); 1: failed."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, traceback

KIT = os.path.dirname(os.path.abspath(__file__))
GAME = os.getcwd()
W = os.path.join(KIT, 'w')
RT = os.path.join(KIT, 'rt')
sys.path.insert(0, W)
os.environ['PATH'] = RT + os.pathsep + os.environ.get('PATH', '')
os.environ['SHIZUKU_W95_GAME'] = GAME
os.environ['SHIZUKU_MAP'] = os.path.join(KIT, 'map')
os.environ['SHIZUKU_VGM2WAV'] = os.path.join(RT, 'vgm2wav.exe') if os.name == 'nt' else 'vgm2wav'
LOG = open(os.path.join(GAME, 'english_patch.log'), 'a', encoding='utf-8')
BACKUP = os.path.join(GAME, '_original')

if os.name == 'nt':                     # pythonw has no console: none for the tools either
    _popen = subprocess.Popen.__init__

    def _hidden(self, *a, **k):
        k['creationflags'] = k.get('creationflags', 0) | 0x08000000
        _popen(self, *a, **k)
    subprocess.Popen.__init__ = _hidden

_pos = 0


def progress(pos, msg, end=None):
    global _pos
    _pos = pos
    text = '%d\r\n%s\r\n%s\r\n' % (pos, msg, '' if end is None else 'END %d' % end)
    for i in range(200):                # the installer may be reading it (sharing violation)
        try:
            with open(os.path.join(KIT, 'progress.txt'), 'w', encoding='utf-16-le', newline='') as f:
                f.write(text)
            break
        except OSError:
            if end is None and i > 20:
                break                   # only a status line: skip it
            time.sleep(0.05)
    log(msg)


def log(msg):
    LOG.write(str(msg) + '\n'); LOG.flush()


def sha1(p):
    return hashlib.sha1(open(p, 'rb').read()).hexdigest()


def folder(p):
    """a folder argument: "D:" was "D:\\" (the installer drops a trailing backslash)"""
    return p + '\\' if len(p) == 2 and p[1] == ':' else p


def xdelta(src, patch, out):
    exe = os.path.join(RT, 'xdelta3.exe') if os.name == 'nt' else 'xdelta3'
    with tempfile.TemporaryDirectory(dir=KIT) as tmp:     # plain names: xdelta3 opens ANSI paths only
        shutil.copyfile(src, os.path.join(tmp, 'a'))
        shutil.copyfile(patch, os.path.join(tmp, 'p'))
        subprocess.run([exe, '-d', '-f', '-s', 'a', 'p', 'b'], check=True, capture_output=True, cwd=tmp)
        shutil.copyfile(os.path.join(tmp, 'b'), out)


def core(img):
    import recipe, szinsert, szfont
    from leafpak import Pak, write_pak
    rel = json.load(open(os.path.join(KIT, 'release.json')))
    progress(500, 'Checking the game files')
    exe = os.path.join(BACKUP, 'SIZUKU.EXE') if os.path.exists(os.path.join(BACKUP, 'SIZUKU.EXE')) else 'SIZUKU.EXE'
    for f, want in rel['original'].items():
        p = exe if f == 'SIZUKU.EXE' else f
        if not os.path.exists(p):
            raise SystemExit(f'{f} is missing: pick the folder Shizuku (Windows 95) is installed in.')
        if sha1(p) != want:
            raise SystemExit(f'{f} is not the original Windows 95 Shizuku file (another version, or already patched).')
    progress(1500, 'Reading the English patch')
    nbad = recipe.apply(img, os.path.join(KIT, 'recipe.json'), os.path.join(KIT, 'map'))
    if nbad:
        log(f'{nbad} blocks of this English patch differ from the version the recipe was made with')
    progress(4000, 'Patching SIZUKU.EXE and the font')
    os.makedirs(BACKUP, exist_ok=True)
    if exe == 'SIZUKU.EXE':
        shutil.copy2('SIZUKU.EXE', os.path.join(BACKUP, 'SIZUKU.EXE'))
    xdelta(os.path.join(BACKUP, 'SIZUKU.EXE'), os.path.join(KIT, 'd', 'SIZUKU.EXE.xd'), 'SIZUKU.EXE')
    pk = Pak('MAX_DATA.PAK')
    with tempfile.TemporaryDirectory() as tmp:
        a = os.path.join(tmp, 'knj'); b = os.path.join(tmp, 'knj.en')
        open(a, 'wb').write(pk.get('knj_all.knj'))
        xdelta(a, os.path.join(KIT, 'd', 'knj_all.knj.xd'), b)
        font = open(b, 'rb').read()
    widths = open(os.path.join(W, 'font_widths.bin'), 'rb').read()
    shutil.copy2(os.path.join(W, 'font_widths.bin'), 'font_widths.bin')
    enc = szinsert.Encoder(widths, szfont.charset())
    files = []; scenes = [f for f in pk.files if f[0].startswith('scn')]; done = 0
    for nm, pos, ln in pk.files:
        if nm.startswith('scn'):
            done += 1
            if done % 10 == 0:
                progress(5000 + 15000 * done // len(scenes), 'Writing the English text: scene %d / %d' % (done, len(scenes)))
            raw = pk.get(nm)
            new = szinsert.build_scene(raw, szinsert.read_map(int(nm[3:6])), enc)
            if new is not raw:
                files.append((nm, new, False)); continue
        elif nm == 'knj_all.knj':
            files.append((nm, font, False)); continue
        files.append((nm, pk.d[pos:pos+ln], True))
    write_pak('MAX_EN.PAK', files, pk.key)
    for f in ('_inmm.dll', '_inmmserv.exe'):
        shutil.copy2(os.path.join(RT, f), f)
    with open('Shizuku (English).cmd', 'w', newline='\r\n') as f:
        f.write('@echo off\nrem _inmmserv.exe (the CD music) has to run before the game\ncd /d "%~dp0"\n'
                'start "" _inmmserv.exe\nping -n 3 127.0.0.1 >nul\nstart "" SIZUKU.EXE\n')
    if not os.path.exists('_inmm.ini') and shutil.which('ffmpeg'):
        import szmusic
        szmusic.main(GAME, hdi='-', renewal='-', ost='-', exe=os.path.join(BACKUP, 'SIZUKU.EXE'), log=log)
    same = sha1('MAX_EN.PAK') == rel['english']['MAX_EN.PAK'] and sha1('SIZUKU.EXE') == rel['english']['SIZUKU.EXE']
    log('result: ' + ('identical to the release' if same else 'differs from the release'))
    return 0 if same else 2


def cd(image):
    import szcd
    progress(21000, 'CD soundtrack: reading the disc' + ('' if szcd.is_drive(image) else ' image'))
    szcd.main(GAME, image, log=lambda m: progress(_pos, 'CD soundtrack: ' + m))
    return 0


def music(img, renewal='-', ost='-'):
    import szmusic
    progress(24000, 'Soundtracks (PC-98, Renewal)')
    pak = os.path.join(folder(renewal), 'bgm.PAK') if renewal != '-' else '-'
    got = szmusic.main(GAME, hdi=img, renewal=pak, ost=folder(ost) if ost != '-' else '-',
                       exe=os.path.join(BACKUP, 'SIZUKU.EXE'), log=lambda m: progress(_pos, m))
    log(got)
    return 0


def voices(renewal):
    import szvoice
    progress(27000, 'Voices from Shizuku Renewal (a few minutes)')
    n, conv = szvoice.build_audio(GAME, os.path.join(folder(renewal), 'voice.PAK'))
    log(f'{n} voice clips ({conv} made)')
    return 0


def main(a):
    code = 1
    try:
        code = {'core': core, 'cd': cd, 'music': music, 'voices': voices}[a[0]](*a[1:])
        progress(30000, 'Done', code)
    except SystemExit as e:
        progress(_pos, str(e) if e.code not in (None, 0) and not isinstance(e.code, int) else 'Failed', 1)
    except Exception:
        log(traceback.format_exc())
        progress(_pos, 'Failed (see english_patch.log)', 1)
    LOG.close()
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
