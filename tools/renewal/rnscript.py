#!/usr/bin/env python3
"""rnscript.py - the W95 English script (map/scnNNN.tsv) in the Renewal scripts.

The Renewal cuts the text finer than the W95: one SetMessage2 (0xC4, new page) or AddMessage2
(0xC8, appended to the page) op per voice clip, and inside an op the waits \\k split it into
parts. Each part is matched to the W95 row(s) holding its Japanese:
  - candidate rows by shared 4-character runs of normalised Japanese, among the W95 scenes that
    share most text with the Renewal file; ties go to the row that continues the previous match
  - the part's span inside the row's Japanese (difflib) tells which share of the row it covers.
A row covered by several parts has its English cut in as many pieces, at the break points
(W95 waits @ first, then sentence ends, then commas, then any space) nearest to the
Japanese proportions. Parts with no W95 row keep their Japanese (Renewal-only lines, scenes
200-203 the W95 English never had). SCN801 (the Renewal's new omake) has no W95 text: its
English is all in map/renewal_omake.tsv (work in progress: built only with --omake, left
out of the release installer).
Choices (SetSelectMes 0xCC) take the row's English without its "1. " number.
Text the Renewal rewrote (SCN195's tips) comes from map/renewal_script.tsv instead (file, op
offset, part).

English markup: W95 @ left inside a part -> \\k (wait), \\n kept, <i>..</i> dropped (the
Renewal font has no italic); < > | \\ ^ ~ escaped. Line breaks are the engine's (patches/vwf.c
word wrap); the Japanese \\n inside a part go.

  rnscript.py [--omake] [OUTDIR] -> OUTDIR/sdt/SCNnnn.SDT (loose, read before sdt.pak)
                                   default renewal/build; prints coverage
  rnscript.py --show SCN012     the parts of one file with their English
  rnscript.py --dump            the Japanese with no W95 row (Renewal-only lines, and all of
                                SCN801) as map/renewal_script.tsv and map/renewal_omake.tsv rows
                                with an empty EN, for a translation of your own (rows already
                                there keep their English; an empty EN keeps the Japanese)
  rnscript.py --dump --all      every part, matched or not: a translation of the Renewal alone
                                (no W95 game needed; these rows override the W95 English)
renewal/sdt/ is the game's sdt.pak (paths.ini renewal_game), extracted on first use.
"""
import collections, difflib, glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import sdt
from bgmap import norm

ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
try:
    import config
    MAPDIR = config.get('map') or os.path.join(ROOT, 'map')
except ImportError:
    MAPDIR = os.path.join(ROOT, 'map')
SDT_DIR = os.path.join(ROOT, 'renewal', 'sdt')
MAP = MAPDIR
SKIP = {'SCN801.SDT', '9999.SDT'}       # no W95 rows (szvoice.py skips them too)
OWN = {'SCN801.SDT'}                    # built from map/renewal_omake.tsv only
TEXT, ADD, SELECT = 0xC4, 0xC8, 0xCC
N = 4


def grams(s):
    return {s[i:i + N] for i in range(max(1, len(s) - N + 1))}


# ----------------------------------------------------------------------------- W95 rows
class Row:
    __slots__ = ('scene', 'idx', 'id', 'flag', 'jp', 'en', 'n')

    def __init__(self, scene, idx, rid, flag, jp, en):
        self.scene, self.idx, self.id, self.flag, self.jp, self.en = scene, idx, rid, flag, jp, en
        self.n = norm(jp.replace('\\n', '').replace('\\r', ''))


def sdt_files():
    """the Japanese SDT names in SDT_DIR (extracted from the game's sdt.pak if it is empty)"""
    if not os.path.isdir(SDT_DIR) or not os.listdir(SDT_DIR):
        import config, kcap
        d, ents = kcap.read(config.path('renewal_game', 'sdt.pak'))
        os.makedirs(SDT_DIR, exist_ok=True)
        for e in ents:
            open(os.path.join(SDT_DIR, e[0]), 'wb').write(kcap.get(d, e))
    return sorted(os.listdir(SDT_DIR))


def load_rows(blank=False):
    """the W95 rows with English (blank: all of them)"""
    rows = []
    for p in sorted(glob.glob(os.path.join(MAP, 'scn[0-9][0-9][0-9].tsv'))):
        sc = int(os.path.basename(p)[3:6])
        for i, ln in enumerate(open(p, encoding='utf-8').read().splitlines()[1:]):
            f = ln.split('\t')
            if len(f) >= 5 and (blank or f[4].strip()):
                rows.append(Row(sc, i, f[0], f[2], f[3], f[4]))
    return rows


CHOICE_ROW = re.compile(r'^[１-９1-9][、.．]')   # a W95 choice-list line: a choice, not text


class Index:
    """rows + gram index. Blocks: a W95 row flagged 'align' was matched to its Japanese only
    roughly (its English may end a sentence early or late), so it is taken together with the
    row after it (unless either is a choice-list line or has no words, like 「！」): block[k] = first row of k's block, its Japanese and English joined."""
    def __init__(self, rows):
        self.rows = rows
        self.g = collections.defaultdict(list)
        for k, r in enumerate(rows):
            for x in grams(r.n):
                self.g[x].append(k)
        self.block = []; self.bn = {}; self.ben = {}
        for k, r in enumerate(rows):
            p = rows[k - 1] if k else None
            if (p and p.scene == r.scene and p.idx == r.idx - 1 and 'align' in p.flag
                    and not CHOICE_ROW.match(r.jp) and r.n and p.n):
                b = self.block[k - 1]
                self.bn[b] += r.n; self.ben[b] += ' ' + en_clean(r.en)
            else:
                b = k; self.bn[b] = r.n; self.ben[b] = en_clean(r.en)
            self.block.append(b)

    def votes(self, n):
        c = collections.Counter()
        for x in grams(n):
            for k in self.g.get(x, ()):
                c[k] += 1
        return c


# ----------------------------------------------------------------------------- Renewal parts
SEP = re.compile(r'\\k(?:\\n)*')


def split_parts(t):
    """op text -> [(content, separator)]; separator = the \\k... after it ('' at the end)"""
    out = []; p = 0
    for m in SEP.finditer(t):
        out.append((t[p:m.start()], m.group())); p = m.end()
    out.append((t[p:], ''))
    return out


def part_norm(c):
    c = re.sub(r'<R([^|>]*)\|[^>]*>', r'\1', c)         # ruby: the base text
    c = re.sub(r'<[SW]\d+|>', '', c)                     # speed / wait tags
    return norm(c.replace('\\n', ''))


# ----------------------------------------------------------------------------- English
def en_clean(s, choice=False):
    s = s.replace('<i>', '').replace('</i>', '')
    if choice:
        s = re.sub(r'^\s*\d+\.\s*', '', s)
    return s.strip()


BREAKS = [(re.compile(r'@\s*'), 0.0),
          (re.compile(r'(?<=[.!?]["\')])\s+|(?<=[.!?])\s+'), 0.02),
          (re.compile(r'(?<=\.\.\.)\s+|(?<=[,;:])\s+|\s+--\s*|--(?=\w)'), 0.12),
          (re.compile(r'\s+'), 0.35)]
DIST = 0.5          # weight of the distance from the Japanese proportion


def split_en(en, fracs, cues=None):
    """cut en at len(fracs) break points -> pieces. Cost of a cut: distance from the Japanese
    proportion, the break's own penalty, and the quote cues (open, close) of the parts it
    separates: the next part opens a 「 -> the English piece should start with a quote mark,
    the previous part closes a 」 -> the piece before should end with one. Best set of cuts by
    dynamic programming; a cut with no break left gives an empty piece."""
    k = len(fracs)
    cues = cues or [(False, False)] * k
    c = {}
    for rx, pen in BREAKS:
        for m in rx.finditer(en):
            if 0 < m.start() and m.end() < len(en):
                c.setdefault((m.start(), m.end()), pen)
    cands = [(a, b, pen) for (a, b), pen in sorted(c.items())]
    if not cands:
        return [en] + [''] * k
    L = len(re.sub(r'@', '', en)) or 1
    def cost(j, ci):
        a, b, pen = cands[ci]; q = 0.0
        op, cl = cues[j]
        after, before = en[b:], en[:a].rstrip()
        if op:
            q += -0.1 if after.startswith('"') else 0.15
        if cl:
            q += -0.1 if before.endswith('"') else 0.1
        return abs(a / L - fracs[j]) * DIST + pen + q
    m = len(cands); INF = float('inf')
    best = [[INF] * m for _ in range(k)]; back = [[-1] * m for _ in range(k)]
    for ci in range(m):
        best[0][ci] = cost(0, ci)
    for j in range(1, k):
        run = INF; arg = -1
        for ci in range(m):
            # previous cut strictly before ci, or the same break (an empty piece, +1)
            if ci and best[j - 1][ci - 1] < run:
                run = best[j - 1][ci - 1]; arg = ci - 1
            same = best[j - 1][ci] + 1.0
            v, a = (run, arg) if run <= same else (same, ci)
            best[j][ci] = v + cost(j, ci); back[j][ci] = a
    ci = min(range(m), key=lambda x: best[k - 1][x])
    picks = [ci]
    for j in range(k - 1, 0, -1):
        ci = back[j][ci]; picks.append(ci)
    picks.reverse()
    out = []; pos = 0
    for ci in picks:
        a, b, _ = cands[ci]
        if a < pos:
            out.append(''); continue
        out.append(en[pos:a]); pos = b
    out.append(en[pos:])
    return [p.strip() for p in out]


def en_markup(s):
    s = re.sub(r'([<>|^~])', r'\\\1', s.replace('\\n', '\0'))
    s = s.replace('\0', '\\n')
    s = re.sub(r'\s*@\s*', r'\\k ', s).strip()
    return s


PUNCT = {'「': '"', '」': '"', '『': '"', '』': '"', '…': '...', '―': '--', '－': '-', '！': '!',
         '？': '?', '、': ',', '。': '.', '　': '', '（': '(', '）': ')', 'ー': '-', '～': '\\~'}


def jp_punct(c):
    """a part with no words (「…」, ……): its ASCII look"""
    c = re.sub(r'\\n', '', c)
    c = re.sub(r'「+', '「', re.sub(r'」+', '」', c))     # 「「「！！！」」」 (several speakers): one pair
    return ''.join(PUNCT.get(ch, ch) for ch in c)


def piece_near(piece, p):
    return any(u[0] == p for u in piece)


# ----------------------------------------------------------------------------- matching
def file_scenes(index, parts):
    """W95 scenes sharing most text with the file, best first"""
    c = collections.Counter()
    for n in parts:
        for k, v in index.votes(n).items():
            c[index.rows[k].scene] += v
    if not c:
        return []
    top = c.most_common(1)[0][1]
    return [s for s, v in c.most_common() if v >= top * 0.1]


def match_part(index, n, scenes, last, home=None, near=None, used=()):
    """-> [row index] covering the part, in order. near: {scene: last row matched there}, to
    pick the closest of rows that tie; used: rows already matched (a repeated line takes the
    next copy)"""
    if len(n) < 2:
        return []
    v = index.votes(n)
    v = {k: c for k, c in v.items() if index.rows[k].scene in scenes}
    if not v:
        return []
    ng = max(1, len(grams(n)))
    best = max(v.values())
    if best < max(2, ng * 0.35):
        return []
    rank = {s: i for i, s in enumerate(scenes)}
    def key(k):
        r = index.rows[k]
        cont = 0
        if last is not None:
            lr = index.rows[last]
            cont = 1 if (r.scene == lr.scene and 0 <= r.idx - lr.idx <= 10) else 0
        dist = 9999
        if near and r.scene in near and len(n) <= 8:   # short parts: rows after the last match first
            dist = k - near[r.scene] if k > near[r.scene] else 1000 + near[r.scene] - k
        return (v[k] >= best * 0.8, r.scene == home, cont, v[k], -rank.get(r.scene, 99),
                k not in used, -dist)
    main = max(v, key=key)
    picked = [main]
    # a part made of two W95 rows: the neighbour rows with a good share of the grams too
    if v[main] < ng * 0.85:
        for k, c in v.items():
            r, m = index.rows[k], index.rows[main]
            if k != main and r.scene == m.scene and abs(r.idx - m.idx) == 1 and c >= ng * 0.4:
                picked.append(k)
    return sorted(picked, key=lambda k: index.rows[k].idx)


def span(n, row_n, start=0):
    """where the part n sits in the row's Japanese, looking from start on"""
    i = row_n.find(n, start)
    if i >= 0 and n:
        return i, i + len(n)
    sm = difflib.SequenceMatcher(None, row_n[start:], n, autojunk=False)
    bl = [b for b in sm.get_matching_blocks() if b.size]
    if not bl:
        return start, start
    return start + bl[0].a, start + bl[-1].a + bl[-1].size


def fill_short(index, units, assign, choices=()):
    """parts too short for the gram vote: a row after the previous match (up to the next
    match, or a few rows on) whose Japanese holds the part. choices: units that are
    choices, which never fall back to the previous row"""
    keys = [(p, i) for p, i, _ in units]
    nrm = {(p, i): n for p, i, n in units}
    for j, u in enumerate(keys):
        n = nrm[u]
        if u in assign or not n:
            continue
        prev = next((assign[keys[q]][-1] for q in range(j - 1, -1, -1) if keys[q] in assign), None)
        nxt = next((assign[keys[q]][0] for q in range(j + 1, len(keys)) if keys[q] in assign), None)
        if prev is None and nxt is None:
            continue
        if prev is not None:
            lo, hi = prev, prev + 12
            if nxt is not None and index.rows[nxt].scene == index.rows[prev].scene and prev <= nxt:
                hi = nxt
        else:
            lo, hi = nxt - 3, nxt
        ref = index.rows[prev if prev is not None else nxt]
        used = {k for ks in assign.values() for k in ks}
        if prev is not None:            # a word repeated in the previous row: its next copy
            took = sum(1 for q in keys[:j] if assign.get(q) == [prev] and nrm[q] == n)
            if 0 < took < index.rows[prev].n.count(n):
                used.discard(prev)
        cand = [k for k in range(max(0, lo), min(len(index.rows), hi + 1))
                if index.rows[k].scene == ref.scene and n in index.rows[k].n]
        # a row not used yet, the nearest
        cand.sort(key=lambda k: (k in used, k, index.rows[k].n != n))
        if cand:
            assign[u] = [cand[0]]
        else:
            if prev is not None and len(n) <= 8 and u not in choices:   # an exclamation of the same paragraph
                assign[u] = [prev]


def _punct(t):
    t = re.sub(r'\\[npr]|\{[^}]*\}|<[SW]\d+|>', '', t)
    return re.sub(r'[\s　]', '', t).replace('...', '…')


def fill_punct(index, units, assign, raw):
    """parts with no words (「！」, 「……」): an unused wordless W95 row between the
    neighbouring matches with the same punctuation"""
    keys = [(p, i) for p, i, _ in units]
    nrm = {(p, i): n for p, i, n in units}
    used = {k for ks in assign.values() for k in ks}
    for j, u in enumerate(keys):
        if u in assign or nrm[u] or not raw.get(u) or '「' not in raw[u] and not re.search('[！？]', raw[u]):
            continue
        prev = next((assign[keys[q]][-1] for q in range(j - 1, -1, -1) if keys[q] in assign), None)
        if prev is None:
            continue
        nxt = next((assign[keys[q]][0] for q in range(j + 1, len(keys)) if keys[q] in assign), prev + 4)
        if not prev < nxt <= prev + 8:
            nxt = prev + 4
        for k in range(prev + 1, min(nxt, len(index.rows))):
            r = index.rows[k]
            if r.scene == index.rows[prev].scene and not r.n and k not in used and _punct(r.jp) == _punct(raw[u]):
                assign[u] = [k]; used.add(k)
                break


def load_overrides():
    """map/renewal_script.tsv + renewal_omake.tsv: {file: {(op pos, part): English}}"""
    out = collections.defaultdict(dict)
    for name in ('renewal_script.tsv', 'renewal_omake.tsv'):
        path = os.path.join(MAPDIR, name)
        if not os.path.exists(path):          # the repo keeps the omake draft in WIP_Omake/
            path = os.path.join(ROOT, 'WIP_Omake', name)
        if not os.path.exists(path):
            continue
        for line in open(path, encoding='utf-8'):
            if line.startswith('#') or not line.strip():
                continue
            f, op, part, rid, jp, en = line.rstrip('\n').split('\t')
            if en.strip():                  # an empty EN keeps the Japanese
                out[f.upper()][(int(op, 16), int(part))] = en
    return out


def translate_file(d, index, home=None, override=None, trace=None, match=True, left=None):
    """left: a list that gets [(op pos, part, Japanese)] of the parts no W95 row covers"""
    ops = sdt.ops(d)
    units = []                      # (op pos, part no, norm)
    texts = {}; raw = {}
    for p, op, a in ops:
        if op in (TEXT, ADD):
            t = sdt.text_of(a); texts[p] = (op, t)
            for i, (c, sep) in enumerate(split_parts(t)):
                units.append((p, i, part_norm(c)))
                raw[(p, i)] = c.replace('\\n', '').strip('　 ')
        elif op == SELECT:
            t = a[0].decode('cp932'); texts[p] = (op, t)
            units.append((p, 0, part_norm(t)))
    scenes = file_scenes(index, [n for _, _, n in units if len(n) >= N]) if match else []
    assign = {}; last = None; near = {}; used = set()
    for p, i, n in (units if match else ()):
        ks = match_part(index, n, scenes, last, home, near, used)
        if ks:
            assign[(p, i)] = ks; last = ks[-1]; near[index.rows[last].scene] = last
            used.update(ks)
    if match:
        fill_short(index, units, assign, {(p, 0) for p in texts if texts[p][0] == SELECT})
        fill_punct(index, units, assign, raw)
    if left is not None:
        for p, i, n in units:
            if n and (p, i) not in assign:
                left.append((p, i, raw.get((p, i), texts[p][1])))
    # per block: its parts in script order, with where each sits in the block's Japanese
    by_blk = collections.defaultdict(list); pos = collections.Counter()
    piece = collections.defaultdict(list)
    for p, i, n in units:
        for k in assign.get((p, i), ()):
            if texts[p][0] == SELECT:
                r = index.rows[k]
                piece[(p, i)].append((r.scene, r.idx, en_clean(r.en, True)))
                continue
            bk = index.block[k]
            if any(u == (p, i) for _, _, u in by_blk[bk]):
                continue
            a, b = span(n, index.bn[bk], pos[bk])
            pos[bk] = b
            by_blk[bk].append((a, b, (p, i)))
    for bk, lst in by_blk.items():
        r = index.rows[bk]; en = index.ben[bk]
        L = len(index.bn[bk]) or 1
        if len(lst) == 1:
            pieces = [en]
        else:
            fr = [min(1.0, max(0.0, lst[j][1] / L)) for j in range(len(lst) - 1)]
            cues = []
            for j in range(len(lst) - 1):
                nxt, prv = raw.get(lst[j + 1][2], ''), raw.get(lst[j][2], '')
                cues.append((nxt.startswith(('「', '『')), prv.endswith(('」', '』'))))
            pieces = split_en(en, fr, cues)
        for (a, b, u), s in zip(lst, pieces):
            piece[u].append((r.scene, r.idx, s))
    for u in piece:
        piece[u].sort(key=lambda x: (x[0], x[1]))
    for u, en in (override or {}).items():
        piece[u] = [(0, 0, en)]
    if trace is not None:               # {(op pos, part): [(W95 scene, row)]} for szvoice.py
        trace.update({u: [(index.rows[k].scene, index.rows[k].idx) for k in ks]
                      for u, ks in assign.items() if u not in (override or {})})
    out = {}; stats = collections.Counter()
    prev_end_nl = True
    for p, op, a in ops:
        if p not in texts:
            continue
        kind, t = texts[p]
        if kind == SELECT:
            ps = piece.get((p, 0))
            stats['parts'] += 1
            if ps:
                stats['done'] += 1
                out[p] = en_markup(' '.join(s for _, _, s in ps if s)).encode('cp932')
            continue
        parts = split_parts(t); new = []; any_en = False; punct = False
        for i, (c, sep) in enumerate(parts):
            stats['parts'] += 1
            ps = piece.get((p, i))
            if not part_norm(c) and not ps:
                if any_en or piece_near(piece, p) or not match:     # SCN801: all English
                    punct = punct or jp_punct(c) != c
                    c = jp_punct(c)
                new.append(c + sep); stats['empty'] += 1; continue
            if not ps:
                new.append(c + sep); stats['jp'] += 1; continue
            stats['done'] += 1; any_en = True
            e = en_markup(' '.join(s for _, _, s in ps if s))
            m = re.match(r'^((?:<[SW]\d+)*)', c)
            pre = m.group(1)
            if pre and c.rstrip().endswith('>' * pre.count('<')):
                e = pre + ' ' + e + '>' * pre.count('<')
            if sep and not sep.endswith('\\n'):
                sep = sep + ' '
            new.append(e + sep)
        if any_en or punct:
            s = ''.join(new).rstrip(' ')   # the op ends on its \\k like the Japanese (the next op has the space)
            if kind == ADD and not prev_end_nl:
                s = ' ' + s
            out[p] = s.encode('cp932')
            prev_end_nl = s.endswith('\\n')
        else:
            prev_end_nl = t.endswith('\\n')
        if kind == TEXT:
            pass
    return out, stats, scenes


# ----------------------------------------------------------------------------- pages
MAX_LINES, MAX_BYTES = 12, 960      # message box 26 x 12 (0x4E7AF8); page buffer 0x400 bytes
LIMIT = 26 * 28 - 28 + 1            # the text routine breaks a line at this x (vwf.S)
_W = None


def widths():
    global _W
    if _W is None:
        import kcap, rnfont
        d, ents = kcap.read(os.path.join(rnfont.GAME, 'fnt.pak')); E = {e[0]: e for e in ents}
        _W = rnfont.convert(kcap.get(d, E['font28.fd0']), kcap.get(d, E['font28.fk0']), 28)[2]
    return _W


def count_lines(t):
    """lines the page text takes, as the text routine + vwf.c lay it out"""
    W = widths()
    t = re.sub(r'<R([^|>]*)\|[^>]*>', r'\1', t)
    t = re.sub(r'<[A-Za-z]\d*', '', t).replace('>', '').replace('\\k', '')
    b = t.encode('cp932'); n = 1; x = 0; fresh = False; i = 0
    while i < len(b):
        if b[i:i + 2] == b'\\n':
            if not fresh:
                n += 1; x = 0
            fresh = False; i += 2; continue
        if b[i] == 0x5C:
            i += 1; continue
        c = b[i]
        if c >= 0x80 and not 0xA0 <= c < 0xE0:
            w = 28; i += 2
        else:
            if c == 0x20 and x:
                j = i + 1; ww = W[32]
                while j < len(b) and 0x20 < b[j] < 0x80 and b[j] not in b'\\<>|':
                    ww += W[b[j]]; j += 1
                if x + ww >= LIMIT:
                    n += 1; x = 0; fresh = True; i += 1; continue
            w = W.get(c, 14); i += 1
        x += w; fresh = False
        if x >= LIMIT:
            n += 1; x = 0; fresh = True
    return n


def paginate(d, texts):
    """split pages that would not fit: -> (texts, replace, insert) for sdt.build"""
    msgs = []                       # [op pos, op, text, flag, page id]
    for p, op, a in sdt.ops(d):
        if op in (TEXT, ADD):
            t = texts[p].decode('cp932') if p in texts else sdt.text_of(a)
            msgs.append([p, op, t, a[1], a[2] if op == TEXT else None])
    replace = {}; insert = collections.defaultdict(list); splits = 0
    def fits(t):
        return count_lines(t) <= MAX_LINES and len(t.encode('cp932')) <= MAX_BYTES
    k = 0
    while k < len(msgs):
        if msgs[k][1] != TEXT:
            k += 1; continue
        page_id = msgs[k][4]
        # the ops of this page
        e = k + 1
        while e < len(msgs) and msgs[e][1] == ADD:
            e += 1
        units = []                  # (message index, part index, text with separator)
        for m in range(k, e):
            for j, (c, sep) in enumerate(split_parts(msgs[m][2])):
                units.append((m, j, c + sep))
        page = ''; cut = None
        for u, (m, j, txt) in enumerate(units):
            add = ('\\k' if (j == 0 and m > k) else '') + txt
            if page and not fits(page + add):
                cut = u; break
            page += add
        if cut is None:
            k = e; continue
        m, j, _ = units[cut]
        splits += 1
        if j == 0:                  # an AddMessage starts the new page
            msgs[m - 1][3] = 2
            msgs[m][1] = TEXT; msgs[m][2] = msgs[m][2].lstrip(' '); msgs[m][4] = page_id
            k = m
        else:                       # cut inside an op: its rest goes to a new SetMessage
            parts = split_parts(msgs[m][2])
            head = ''.join(c + sp for c, sp in parts[:j]); rest = ''.join(c + sp for c, sp in parts[j:])
            new = [None, TEXT, rest.lstrip(' '), msgs[m][3], page_id]
            msgs[m][2] = head; msgs[m][3] = 2
            msgs.insert(m + 1, new + [msgs[m][0]])
            k = m + 1
    # back to ops
    out = dict(texts)
    for msg in msgs:
        p, op, t, flag, pid = msg[:5]
        tb = (t.replace('%', '%%') if op == TEXT else t).encode('cp932')
        if p is None:
            insert[msg[5]].append(sdt.message(TEXT, tb, flag, pid))
        else:
            replace[p] = sdt.message(op, tb, flag, pid)
            out.pop(p, None)
    return out, replace, dict(insert), splits


def home_scene(f):
    m = re.match(r'SCN(\d{3})', f.upper())
    return int(m.group(1)) if m else None


def build_all(outdir, omake=False):
    index = Index(load_rows())
    over = load_overrides()
    tot = collections.Counter(); rep = []
    os.makedirs(os.path.join(outdir, 'sdt'), exist_ok=True)
    for f in sdt_files():
        if f in SKIP and not (f in OWN and omake):
            if f in OWN and os.path.exists(os.path.join(outdir, 'sdt', f)):
                os.remove(os.path.join(outdir, 'sdt', f))       # a stale --omake build
            continue
        d = open(os.path.join(SDT_DIR, f), 'rb').read()
        texts, st, sc = translate_file(d, index, home_scene(f), over.get(f.upper()),
                                       match=f not in OWN)
        tot += st
        if texts:
            texts, rep_, ins, n = paginate(d, texts)
            tot['page splits'] += n
            open(os.path.join(outdir, 'sdt', f), 'wb').write(sdt.build(d, texts, rep_, ins))
        if st['jp']:
            rep.append(f'{f} {st["done"]}/{st["parts"]} jp {st["jp"]} scenes {sc[:3]}')
    return tot, rep


def dump(every=False):
    """--dump: map/renewal_script.tsv + renewal_omake.tsv with every part no W95 row covers
    (every: all parts)"""
    index = Index([] if every else load_rows(blank=True))
    heads = {'renewal_script.tsv': 'Renewal text that differs from the W95; replaces the matched '
                                   'English of that part',
             'renewal_omake.tsv': 'SCN801, the Renewal omake'}
    for name, head in heads.items():
        path = os.path.join(MAPDIR, name); have = {}
        top = '# file\top\tpart\tid\tJP\tEN    (rnscript.py: %s)\n' % head
        if os.path.exists(path):
            for line in open(path, encoding='utf-8'):
                if line.startswith('#'):
                    top = line
                if line.startswith('#') or not line.strip():
                    continue
                c = line.rstrip('\n').split('\t')
                have[(c[0].upper(), int(c[1], 16), int(c[2]))] = c
        rows = []
        for f in sdt_files():
            if f == '9999.SDT' or (f in OWN) != (name == 'renewal_omake.tsv'):
                continue
            left = []
            translate_file(open(os.path.join(SDT_DIR, f), 'rb').read(), index, home_scene(f),
                           match=f not in OWN and not every, left=left)
            for p, i, jp in left:
                old = have.pop((f.upper(), p, i), None)
                rows.append([f, '%05x' % p, str(i)] + (old[4:6] if old else [jp.replace('\t', ' '), '']))
        rows += [[c[0], c[1], c[2], c[4], c[5]] for c in have.values()]     # rows of yours kept
        rows.sort(key=lambda r: (r[0].upper(), int(r[1], 16), int(r[2])))
        with open(path, 'w', encoding='utf-8', newline='\n') as out:
            out.write(top)
            for n, r in enumerate(rows, 1):
                out.write('\t'.join(r[:3] + ['d%d' % n] + r[3:]) + '\n')
        print(name, len(rows), 'rows,', sum(1 for r in rows if not r[4]), 'without English')


def show(name):
    index = Index(load_rows())
    f = name.upper().replace('.SDT', '') + '.SDT'
    sdt_files()
    d = open(os.path.join(SDT_DIR, f), 'rb').read()
    texts, st, sc = translate_file(d, index, home_scene(name), load_overrides().get(f),
                                   match=f not in OWN)
    print('scenes', sc, dict(st))
    for p, op, a in sdt.ops(d):
        if op in (TEXT, ADD, SELECT):
            jp = sdt.text_of(a) if op != SELECT else a[0].decode('cp932')
            print('%05x %02x JP %s' % (p, op, jp))
            print('         EN %s' % (texts[p].decode('cp932') if p in texts else '-'))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--dump']:
        dump('--all' in sys.argv); sys.exit()
    if len(sys.argv) > 2 and sys.argv[1] == '--show':
        show(sys.argv[2]); sys.exit()
    a = [x for x in sys.argv[1:] if x != '--omake']
    tot, rep = build_all(a[0] if a else os.path.join(ROOT, 'renewal', 'build'), '--omake' in sys.argv)
    print('\n'.join(rep))
    print(dict(tot))
