#!/usr/bin/env python3
"""bgmap.py - pair W95 backgrounds with Shizuku Renewal backgrounds through the scripts.

W95: text blocks carry BG / CHABG / BG2 commands (sztext tokens); the first two characters
of the argument (CHABG: after the 3-character sprite) are the background id (decimal), which the EXE table at 0x414710 (10 bytes
per id) turns into max_sNN.lfg (byte 0) and a colour tint (bytes 1-9): one picture, several
times of day.
Renewal (sdt.py): op 0x40 = background, args [effect, n // 10, n % 10, ...] (n % 10 = -1
-> 0); op 0x87 [time, filter] picks the time of day; the file is
bak.pak s{n // 10:03d}{time}{n % 10}.bmp.
Each W95 background change is matched to the next line of text, that line is looked up in
the Renewal scene with the same number, and the Renewal background showing at that line
gets a vote.

  bgmap.py              -> renewal/bg_votes.tsv (W95 id, file, Renewal picks with votes)
"""
import collections, glob, os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import sdt
import sztext as S
from leafpak import Pak, split_scn

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
W95 = os.path.join(ROOT, 'W95', 'SIZUKU')
SDT = os.path.join(ROOT, 'renewal', 'sdt')
BG_CMDS = {'BG', 'bg', 'CHABG', 'BG2', 'bg2'}


def norm(s):
    s = re.sub(r'<R([^|>]*)\|[^>]*>', r'\1', s)
    s = re.sub(r'<S\d|[<>]|\\[a-z]|\{[^}]*\}', '', s)
    return re.sub(r'[\s　、。…！？「」『』（）・―ー～〜!?.,]', '', s)


def w95_table():
    import szexe
    d = bytearray(open(os.path.join(W95, 'SIZUKU.EXE'), 'rb').read())
    o = szexe.va_to_off(d, 0x414710)
    return {i: d[o + 10 * i] for i in range(64)}


def w95_events(raw, font):
    """-> [(bg id, first text line after it)]"""
    _, text = split_scn(raw)
    out = []; pending = None; line = []
    for blk in S.blocks(text):
        for tk in S.tokens(blk):
            if tk[0] == 't':
                line.append(font.get(tk[1], ''))
            elif tk[1] in BG_CMDS:
                arg = tk[2].decode('latin1')
                pending = int(arg[3:5] if tk[1] == 'CHABG' else arg[:2])
            elif tk[1] in ('p', 'P', 'c', 'e', 'n', 'N'):
                if tk[1] in ('n', 'N'):
                    continue
                n = norm(''.join(line)); line = []
                if pending is not None and len(n) >= 6:
                    out.append((pending, n)); pending = None
    return out


def ren_lines(d):
    """-> [(norm line, bg number, time)]"""
    out = []; bg = None; tod = 0
    for _, op, a in sdt.ops(d):
        if op == 0x40:
            hi, lo = a[1], a[2]
            if isinstance(hi, int) and isinstance(lo, int) and hi >= 0:
                bg = hi * 10 + max(lo, 0)
        elif op == 0x87 and isinstance(a[0], int):
            tod = a[0] if a[0] >= 0 else 0
        elif op in (0xC4, 0xC8):
            for part in sdt.text_of(a).split('\\k'):
                n = norm(part)
                if len(n) >= 6:
                    out.append((n, bg, tod))
    return out


def main(a):
    font = S.load_font(); tab = w95_table()
    pk = Pak(os.path.join(W95, 'MAX_DATA.PAK'))
    votes = collections.defaultdict(collections.Counter); missed = collections.Counter()
    for nm, _, _ in pk.files:
        if not re.fullmatch(r'scn\d{3}\.dat', nm):
            continue
        sc = int(nm[3:6]); f = os.path.join(SDT, 'SCN%03d.SDT' % sc)
        if not os.path.exists(f):
            continue
        rl = ren_lines(open(f, 'rb').read())
        for bid, n in w95_events(pk.get(nm), font):
            key = n[:8]
            hit = next(((bg, t) for rn, bg, t in rl if key in rn or rn[:8] in n), None)
            if hit and hit[0] is not None:
                votes[bid][hit] += 1
            else:
                missed[bid] += 1
    rows = ['w95_id\tw95_file\trenewal (bg,time):votes\tunmatched']
    for bid in sorted(set(votes) | set(missed)):
        picks = ' '.join('s%03d%d%d:%d' % (bg // 10, t, bg % 10, v) for (bg, t), v in votes[bid].most_common(4))
        rows.append('%02d\tmax_s%02d\t%s\t%d' % (bid, tab.get(bid, 0), picks, missed[bid]))
    out = os.path.join(ROOT, 'renewal', 'bg_votes.tsv')
    open(out, 'w').write('\n'.join(rows) + '\n')
    print('\n'.join(rows))


if __name__ == '__main__':
    main(sys.argv[1:])
