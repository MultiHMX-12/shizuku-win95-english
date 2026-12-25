#!/usr/bin/env python3
"""Rip the CD audio of the W95 disc (image or drive) to FLAC for _inmm.dll (tracks 2-26; track 1 is data).

  szcd.py OUTDIR [IMAGE|D:]   -> OUTDIR/CD/NN.flac (the _inmm.ini sets are written by szmusic.py)

D: a CD drive holding the disc (Windows: the drive's TOC + raw CDDA reads). IMAGE: .mds (its .mdf next to it; 2448-byte sectors = 2352 audio + 96 subchannel, track starts
from the MDS track blocks) or .cue (raw 2352-byte .bin sectors). Audio: 16-bit stereo 44.1 kHz.
"""
import os, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))
import config
MDS = config.get('w95_cd') or ''
SEC, AUD = 2448, 2352


def mds_tracks(mds):
    """-> [(track, file, offset, sectors, sector size)] of the audio tracks (.mds/.mdf)"""
    d = open(mds, 'rb').read()
    start, end, _, nblk, _, _, _, _, toff = struct.unpack_from('<iiHBBHHII', d, 0x58)
    mdf = os.path.splitext(mds)[0] + '.mdf'
    out = []
    for i in range(nblk):
        o = toff + i*0x50
        mode, point = d[o], d[o+4]
        if 1 <= point <= 99:
            out.append((point, mode, struct.unpack_from('<Q', d, o + 0x28)[0]))
    size = os.path.getsize(mdf); res = []
    for k, (no, mode, off) in enumerate(out):
        nxt = out[k+1][2] if k + 1 < len(out) else size
        if mode == 0xA9:                 # audio
            res.append((no, mdf, off, (nxt - off) // SEC, SEC))
    return res


def cue_tracks(cue):
    """-> the same for a .cue/.bin image (raw 2352-byte sectors, one or several .bin files)"""
    base = os.path.dirname(cue); cur = None; tr = []
    for ln in open(cue, encoding='latin-1').read().splitlines():
        w = ln.strip().split()
        if not w:
            continue
        if w[0].upper() == 'FILE':
            cur = os.path.join(base, ln.strip()[5:].rsplit(' ', 1)[0].strip().strip('"'))
        elif w[0].upper() == 'TRACK':
            tr.append([int(w[1]), cur, w[2].upper(), None])
        elif w[0].upper() == 'INDEX' and w[1] == '01':
            m, s_, f = map(int, w[2].split(':'))
            tr[-1][3] = (m * 60 + s_) * 75 + f
    res = []
    for k, (no, f, mode, lba) in enumerate(tr):
        nxt = tr[k+1] if k + 1 < len(tr) else None
        end = nxt[3] if nxt and nxt[1] == f else os.path.getsize(f) // AUD
        if mode == 'AUDIO':
            res.append((no, f, lba * AUD, end - lba, AUD))
    return res


# sectors of tracks 2-26 (each up to the next track's start), to recognise the disc
CD_SECTORS = (868, 12358, 10723, 10690, 9697, 6981, 11027, 11189, 12393, 9249, 5823, 14684, 7511,
              9054, 6322, 15012, 16896, 11833, 7968, 14745, 11872, 5789, 1048, 1349, 16400)


def is_drive(s):
    s = s.rstrip('\\/')
    return len(s) == 2 and s[1] == ':' and s[0].isalpha()


def _drive(drive):
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    h = k32.CreateFileW('\\\\.\\' + drive.rstrip('\\/'), 0x80000000, 3, None, 3, 0, None)
    if h in (None, wintypes.HANDLE(-1).value):
        raise OSError('%s: cannot open the drive (error %d)' % (drive, ctypes.get_last_error()))

    def ioctl(code, inb, size):
        out = ctypes.create_string_buffer(size); got = wintypes.DWORD()
        ok = k32.DeviceIoControl(wintypes.HANDLE(h), code, inb, len(inb) if inb else 0,
                                 out, size, ctypes.byref(got), None)
        return out.raw[:got.value] if ok else None
    return k32, h, ioctl


def drive_tracks(drive):
    """-> [(track, drive, lba, sectors, AUD)] of the audio tracks, from the drive's TOC"""
    k32, h, ioctl = _drive(drive)
    try:
        toc = ioctl(0x24000, None, 804)                  # IOCTL_CDROM_READ_TOC (MSF)
    finally:
        k32.CloseHandle(h)
    if not toc:
        raise OSError('%s: no disc in the drive (or not a CD)' % drive)
    first, last = toc[2], toc[3]
    ent = []
    for i in range(last - first + 2):                    # the tracks, then the lead-out
        o = 4 + i * 8
        ctl, no, m, s_, f = toc[o+1] & 15, toc[o+2], toc[o+5], toc[o+6], toc[o+7]
        ent.append((no, ctl, (m * 60 + s_) * 75 + f - 150))
    return [(no, drive, lba, ent[k+1][2] - lba, AUD)
            for k, (no, ctl, lba) in enumerate(ent[:-1]) if not ctl & 4]


def read_drive(drive, lba, nsec, step=20):
    """raw CDDA sectors (IOCTL_CDROM_RAW_READ), retried a few times sector by sector"""
    import struct as st
    k32, h, ioctl = _drive(drive)
    pcm = bytearray()
    try:
        while nsec:
            n = min(step, nsec)
            for tries in range(5):
                got = ioctl(0x2403E, st.pack('<qII', lba * 2048, n, 2), n * AUD)
                if got and len(got) == n * AUD:
                    break
                n = 1
            else:
                raise OSError('%s: cannot read sector %d' % (drive, lba))
            pcm += got; lba += n; nsec -= n
    finally:
        k32.CloseHandle(h)
    return bytes(pcm)


def tracks(image):
    if is_drive(image):
        return drive_tracks(image)
    return cue_tracks(image) if image.lower().endswith('.cue') else mds_tracks(image)


def check(trk, image):
    """SystemExit unless TRK (tracks()) is the Shizuku disc's audio"""
    lens = [t[3] for t in trk]
    if len(lens) != len(CD_SECTORS) or any(abs(a - b) > 300 for a, b in zip(lens, CD_SECTORS)):
        raise SystemExit('%s: %d audio tracks that do not match the Shizuku CD' % (image, len(lens)))


def main(outdir, image=None, log=print):
    """OUTDIR/CD/NN.flac for every audio track of the image (.mds or .cue) or drive (D:)"""
    image = image or MDS
    cd = os.path.join(outdir, 'CD'); os.makedirs(cd, exist_ok=True)
    if not is_drive(image) and not os.path.exists(image):
        have = sorted(f for f in os.listdir(cd) if f.endswith('.flac'))
        if have:
            return ['CD\\' + f for f in have]
    lines = []
    trk = tracks(image)
    check(trk, image)
    for no, path_, off, nsec, ss in trk:
        name = '%02d.flac' % no
        path = os.path.join(cd, name)
        lines.append('CD\\' + name)
        if os.path.exists(path):
            continue
        if is_drive(image):
            log('%s: reading' % name)
            pcm = read_drive(image, off, nsec)
        else:
            with open(path_, 'rb') as f:
                f.seek(off)
                pcm = b''.join(f.read(ss)[:AUD] for _ in range(nsec))
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 's16le', '-ar', '44100',
                        '-ac', '2', '-i', '-', '-c:a', 'flac', path], input=bytes(pcm), check=True)
        log('%s %.1fs' % (name, nsec / 75))
    return lines


if __name__ == '__main__':
    main(*sys.argv[1:])
