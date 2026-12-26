#!/usr/bin/env python3
"""English text as a recipe over the player's own English patch (.hdi), so a release
carries only our edits.

  recipe.py make ENG.hdi OUT.json          (release: from map/scnNNN.tsv)
  recipe.py apply ENG.hdi RECIPE.json DIR  (install: writes DIR/scnNNN.tsv)

A text becomes a list of pieces: "ours" as it is, or [k, a, b] = characters a..b of block
text k (blocks[k] = [scene, block, crc32 of the block's text], hdi.block_text). Blocks are
found by 8-character runs they share with the text (the row's own block first), then aligned
with difflib; shared runs of 4 characters or more are copied, the rest is ours.
"""
import difflib, glob, json, os, sys, zlib
from collections import Counter, defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hdi

ROOT = os.path.normpath(os.path.join(HERE, '..'))
try:
    import config
    MAP = config.get('map') or os.path.join(ROOT, 'map')
except ImportError:                             # the installer's copy
    MAP = os.path.join(ROOT, 'map')
N, MIN = 8, 4


class Index:
    def __init__(self, texts):
        self.texts = texts                      # {(scene, block): text}
        self.grams = defaultdict(set)
        for k, s in texts.items():
            for p in range(max(len(s) - N + 1, 0)):
                self.grams[s[p:p+N]].add(k)
        self.used = {}

    def pieces(self, text, home=()):
        pieces = [text]
        for _ in range(6):
            best = None
            for pi, piece in enumerate(pieces):
                if not isinstance(piece, str) or len(piece) < MIN:
                    continue
                c = Counter(k for p in range(len(piece) - N + 1) for k in self.grams.get(piece[p:p+N], ()))
                cand = [k for k in home if k in self.texts] + [k for k, _ in c.most_common(3)]
                for k in dict.fromkeys(cand):
                    m = difflib.SequenceMatcher(None, piece, self.texts[k], autojunk=False)
                    blocks = [b for b in m.get_matching_blocks() if b.size >= MIN]
                    gain = sum(b.size for b in blocks)
                    if gain and (best is None or gain > best[0]):
                        best = (gain, pi, k, blocks)
            if not best:
                break
            _, pi, k, blocks = best
            piece, new, pos = pieces[pi], [], 0
            for b in blocks:
                if b.a > pos:
                    new.append(piece[pos:b.a])
                new.append([k, b.b, b.b + b.size])
                pos = b.a + b.size
            if pos < len(piece):
                new.append(piece[pos:])
            pieces[pi:pi+1] = new
        out = []
        for p in pieces:
            if isinstance(p, list):
                out.append([self.used.setdefault(p[0], len(self.used)), p[1], p[2]])
            elif p:
                out.append(p)
        return out

    def table(self):
        t = [None] * len(self.used)
        for k, i in self.used.items():
            t[i] = [k[0], k[1], zlib.crc32(self.texts[k].encode())]
        return t


def hdi_texts(path):
    """{(scene, block): text} of an English patch image; {} without one (path None or '-'):
    then a recipe carries all of its text"""
    if not path or path == '-' or not os.path.exists(path):
        return {}
    return {(sc, b): t for sc, bl in hdi.scene_texts(path).items() for b, t in enumerate(bl)}


def make(img, out):
    idx = Index(hdi_texts(img)); scenes = {}; tot = cop = 0
    for p in sorted(glob.glob(os.path.join(MAP, 'scn[0-9][0-9][0-9].tsv'))):
        n = int(os.path.basename(p)[3:6]); rows = []
        for ln in open(p, encoding='utf-8').read().splitlines()[1:]:
            f = ln.split('\t')
            if len(f) < 5:
                continue
            en = f[4]; home = []
            b = f[1].partition('.')[0]
            if b.isdigit():
                home = [(n, int(b))]
            pcs = idx.pieces(en, home) if en else []
            tot += len(en); cop += sum(q[2] - q[1] for q in pcs if isinstance(q, list))
            rows.append([f[0], f[1], f[2], pcs])
        scenes['%03d' % n] = rows
    json.dump({'blocks': idx.table(), 'scenes': scenes}, open(out, 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    print(f'recipe: {len(scenes)} scenes, {tot} characters, {cop / max(tot, 1):.1%} from the English patch, '
          f'{len(idx.used)} blocks, {os.path.getsize(out) / 1e6:.2f} MB')


def resolve(rec, texts):
    """-> (list of block texts by recipe index, number of blocks whose text differs)"""
    src = []; bad = 0
    for sc, b, crc in rec['blocks']:
        t = texts.get((sc, b), '')
        if zlib.crc32(t.encode()) != crc:
            bad += 1
        src.append(t)
    return src, bad


def text_of(pcs, src):
    return ''.join(p if isinstance(p, str) else src[p[0]][p[1]:p[2]] for p in pcs)


def apply(img, recipe, outdir):
    rec = json.load(open(recipe, encoding='utf-8'))
    src, bad = resolve(rec, hdi_texts(img))
    os.makedirs(outdir, exist_ok=True)
    for sc, rows in rec['scenes'].items():
        with open(os.path.join(outdir, 'scn%s.tsv' % sc), 'w', encoding='utf-8') as f:
            f.write('id\tref\tflag\tJP\tEN\n')
            for rid, ref, flag, pcs in rows:
                f.write('\t'.join((rid, ref, flag, '', text_of(pcs, src))) + '\n')
    return bad


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'make':
        make(a[1], a[2])
    else:
        print('blocks that differ from the release:', apply(a[1], a[2], a[3]))
