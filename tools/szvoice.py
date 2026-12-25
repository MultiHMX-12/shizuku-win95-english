#!/usr/bin/env python3
"""szvoice.py - the Renewal's voices for the W95 game.

The Renewal plays a voice (op 0x70, its 4th argument = voice number) right before the text
op it belongs to. rnscript.py already knows which W95 row (map/scnNNN.tsv) each Renewal text
part comes from, so every voiced op gives (W95 scene, row) and, inside the row, the \\p
segment its text starts at. The W95 English marks those segments with @, so the voice is
anchored at the start of that @-segment. Voices landing on the same segment are joined into
one clip (played back to back).

  table()              -> {scene: {row id: [(EN segment, clip)]}}  (szinsert.py)
  build_audio(outdir)  -> outdir/VOICE/NNNN.WAV, IMA ADPCM 22 kHz mono (PlaySound plays it
                          with Windows' own codec); clips < 7000 are single voices (the
                          voice number), 7000+ are joined ones
Voices come from the Renewal install's voice.PAK ("LAC": u32 count, 40-byte entries: name
XOR 0xFF [32], size, offset; Vorbis files NNNN_CCC.OGG, CCC = character).
"""
import collections, concurrent.futures, difflib, functools, os, re, struct, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'renewal')]

ROOT = os.path.normpath(os.path.join(HERE, '..'))
import config
PAK = config.path('renewal_game', 'voice.PAK')
VOICE_OP = 0x70
JOINED = 7000                   # first clip number of joined voices; marker codes end at 0x7FFE
MAX_CLIP = 0x1FFE


def pak_index(path=PAK):
    d = open(path, 'rb').read()
    assert d[:4] == b'LAC\0', 'not a LAC pack'
    out = {}
    for i in range(struct.unpack_from('<I', d, 4)[0]):
        o = 8 + 40 * i
        name = bytes(x ^ 0xFF for x in d[o:o + 32]).split(b'\0')[0].split(b'\xff')[0].decode()
        size, off = struct.unpack_from('<II', d, o + 32)
        out[int(name[:4])] = (off, size)
    return d, out


def _segments(jp):
    """W95 JP of a row -> its \\p segments, normalised"""
    import rnscript as R
    return [R.norm(s.replace('\\n', '').replace('\\r', '')) for s in jp.split('\\p')]


def _seg_of(segs, n, start):
    """segment (from start on) where the Renewal text n begins"""
    best, bi = 0.0, start
    for j in range(start, len(segs)):
        if not segs[j]:
            continue
        if n[:6] and n[:6] in segs[j]:
            return j
        r = difflib.SequenceMatcher(None, segs[j], n[:len(segs[j]) + 4], autojunk=False).ratio()
        if r > best:
            best, bi = r, j
    return bi


DATA = os.path.join(HERE, 'data', 'voices.json')


# clips moved to another row: (scene, from row, clip) -> to row (at its first segment).
# Ohta's scream lands after "EEEEK!"; on it, it stands in for the game's PCM scream (voice.c)
MOVES = {(4, 'd34', 45): 'd33'}


def moved(t):
    for (sc, src, clip), dst in MOVES.items():
        rows = t.get(sc, {})
        marks = [m for m in rows.get(src, []) if m[1] != clip]
        if len(marks) == len(rows.get(src, [])):
            continue
        if marks:
            rows[src] = marks
        else:
            rows.pop(src)
        rows[dst] = [(0, clip)] + [m for m in rows.get(dst, []) if m[0] != 0]
    return t


@functools.lru_cache(None)
def table():
    """the table as tools/data/voices.json has it (szvoice.py save), else computed"""
    if os.path.exists(DATA) and not os.environ.get('SHIZUKU_VOICES_FRESH'):
        import json
        d = json.load(open(DATA, encoding='utf-8'))
        t = {int(sc): {rid: [tuple(m) for m in marks] for rid, marks in rows.items()} for sc, rows in d['marks'].items()}
        return moved(t), {int(c): tuple(vv) for c, vv in d['joined'].items()}
    t, j = compute()
    return moved(t), j


def compute():
    """from the Renewal scripts (rnscript.py's row assignment) and map/scnNNN.tsv"""
    import rnscript as R, sdt
    index = R.Index(R.load_rows()); over = R.load_overrides()
    rows = {(r.scene, r.idx): r for r in index.rows}
    found = collections.defaultdict(list)          # (scene, idx) -> [(voice, first part norm, file)]
    for f in sorted(os.listdir(R.SDT_DIR)):
        if f in R.SKIP:
            continue
        d = open(os.path.join(R.SDT_DIR, f), 'rb').read()
        tr = {}
        R.translate_file(d, index, R.home_scene(f), over.get(f.upper()), tr)
        home = R.home_scene(f)
        ops = sdt.ops(d)
        for i, (p, op, a) in enumerate(ops):
            if op not in (R.TEXT, R.ADD) or not i or ops[i - 1][1] != VOICE_OP:
                continue
            v = ops[i - 1][2][3]
            if not isinstance(v, int) or v <= 0:
                continue
            parts = R.split_parts(sdt.text_of(a))
            first = next((R.part_norm(c) for c, _ in parts if R.part_norm(c)), '')
            hit = [x for k in sorted(u for u in tr if u[0] == p) for x in tr[k]]
            hit = [x for x in hit if x[0] == home] or hit
            if not hit:
                continue
            key = hit[0]
            have = found[key]
            if have and have[0][2] != f:
                if key[0] != home:
                    continue                    # another file's row: keep the first file's voices
                if have[0][3] == key[0]:
                    continue
                have.clear()
            if v not in [x[0] for x in have]:
                have.append((v, first, f, home))
    out = collections.defaultdict(dict); joined = {}
    for key, vs in found.items():
        r = rows[key]
        segs = _segments(r.jp)
        nen = r.en.count('@') + 1
        per = collections.defaultdict(list); j = 0
        for v, first, _, _ in vs:
            j = _seg_of(segs, first, j)
            e = j if len(segs) == nen else min(nen - 1, j * nen // max(1, len(segs)))
            per[e].append(v)
        marks = []
        for e in sorted(per):
            vv = tuple(per[e])
            if len(vv) == 1:
                clip = vv[0]
            else:
                clip = joined.setdefault(vv, JOINED + len(joined))
            marks.append((e, clip))
        out[key[0]][r.id] = marks
    if JOINED + len(joined) > MAX_CLIP:
        sys.exit('too many joined clips')
    return dict(out), {c: vv for vv, c in joined.items()}


def clips():
    """-> {clip: (voice, ...)} for every clip the table uses"""
    t, joined = table()
    out = {}
    for rows in t.values():
        for marks in rows.values():
            for _, c in marks:
                out[c] = joined.get(c, (c,))
    return out


def inject(en, marks):
    """EN with {vN} at the start of the given @-segments"""
    segs = en.split('@')
    for e, c in sorted(marks, reverse=True):
        if e < len(segs):
            s = segs[e]; k = len(s) - len(s.lstrip(' '))
            segs[e] = s[:k] + '{v%d}' % c + s[k:]
    return '@'.join(segs)


def build_audio(outdir, path=PAK):
    """VOICE/NNNN.WAV for every clip (kept when already there)"""
    vd = os.path.join(outdir, 'VOICE')
    os.makedirs(vd, exist_ok=True)
    need = {c: vv for c, vv in clips().items() if not os.path.exists(os.path.join(vd, '%04d.WAV' % c))}
    if not need:
        return len(os.listdir(vd)), 0
    d, idx = pak_index(path)
    def one(item):
        c, vv = item
        with tempfile.TemporaryDirectory() as tmp:
            ins = []
            for v in vv:
                off, size = idx[v]
                p = os.path.join(tmp, '%d.ogg' % v)
                open(p, 'wb').write(d[off:off + size])
                ins += ['-i', p]
            filt = (['-filter_complex', ''.join('[%d:a]' % i for i in range(len(vv))) +
                     'concat=n=%d:v=0:a=1' % len(vv)] if len(vv) > 1 else [])
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y'] + ins + filt +
                           ['-c:a', 'adpcm_ima_wav', '-ar', '22050', '-ac', '1',
                            os.path.join(vd, '%04d.WAV' % c)], check=True)
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        list(ex.map(one, sorted(need.items())))
    return len(os.listdir(vd)), len(need)


def save():
    import json
    t, joined = compute()
    json.dump({'marks': {str(sc): rows for sc, rows in sorted(t.items())},
               'joined': {str(c): list(vv) for c, vv in sorted(joined.items())}},
              open(DATA, 'w', encoding='utf-8'), separators=(',', ':'))
    return t, joined


if __name__ == '__main__':
    if sys.argv[1:2] == ['save']:
        t, joined = save(); print('saved', DATA, len(t), 'scenes', len(joined), 'joined'); sys.exit()
    t, joined = table()
    print('scenes', len(t), 'rows', sum(len(r) for r in t.values()),
          'marks', sum(len(m) for r in t.values() for m in r.values()), 'joined clips', len(joined))
    if len(sys.argv) > 1:
        n = int(sys.argv[1])
        import rnscript as R
        rows = {r.id: r for r in R.load_rows() if r.scene == n}
        for rid, marks in sorted(t.get(n, {}).items(), key=lambda x: int(x[0][1:])):
            print(rid, marks, inject(rows[rid].en, marks)[:150])
