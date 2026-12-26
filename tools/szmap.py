#!/usr/bin/env python3
"""Shizuku JP->EN mapper.

W95 scnNNN.dat text blocks use the same codec and the same block numbering as the
PC98 SCN files, so the PC-98 English patch's script (SIZUKU\\SCN\\SCNnnn.DAT of its hard disk
image, paths.ini eng_hdi; tools/hdi.py decodes it) maps onto the W95 script block-for-block;
inside a block, JP and EN segments are aligned by length (1:1, merges and splits allowed).
EN segments end at the PC-98 text's page waits.

  szmap.py            -> writes map/scnNNN.tsv for every W95 scene + map/_summary.tsv
  szmap.py 4 101      -> only those scenes
  szmap.py --blank    -> JP only, EN left empty (also when paths.ini has no eng_hdi): for a
                         translation of your own; rows with an empty EN stay Japanese in the build
  The English is the PC-98 patch's, as a starting point: edit the EN column afterwards.
  Careful: this overwrites map/scnNNN.tsv (paths.ini map = another folder).

TSV columns: id  ref  flag  JP  EN
  id    d1, d2... per scene
  ref   block.seg (or block.a-b when several JP segments share one EN group)
  flag  ok      1:1 block, segment counts match
        align   block needed length alignment (check)
        jpchg   W95 JP text differs from PC98 JP (EN was made from PC98 text)
        new     no English source (W95-only scene / block)
  JP    W95 text; \\p = mid-line wait, \\n = line break
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from leafpak import Pak, split_scn, lzs2
import sztext as S

ROOT = os.path.normpath(os.path.join(HERE, '..'))
import config
PAK = config.path('w95_game', 'MAX_DATA.PAK')
PC98_JP = config.get('pc98_jp_scn') or os.path.join(ROOT, 'PC98', 'extracted', 'JP', 'SCN')   # optional
OUT = config.get('map') or os.path.join(ROOT, 'map')


def en_blocks(texts):
    """hdi block texts -> [[(segment, ''), ...] per block], segments end at the page waits"""
    out = []
    for t in texts:
        segs = [x.strip() for x in t.split('\x1f')]
        segs = [x[:-1].rstrip() if x.endswith('@') else x for x in segs]
        out.append([(x, '') for x in segs if x])
    return out

RATIO = 2.6  # EN chars per JP char, refined from 1:1 blocks at run time


def pc98_text(n):
    p = os.path.join(PC98_JP, 'SCN%03d.DAT' % n)
    if not os.path.exists(p):
        return None
    d = open(p, 'rb').read(); sp = d[2] << 4
    return lzs2(d[sp+4:], struct.unpack_from('<I', d, sp)[0])


def plain(s):
    """text used for comparisons: drop waits/breaks/commands"""
    out = []; i = 0
    while i < len(s):
        if s[i] == '\\':
            i += 2; continue
        if s[i] == '{':
            j = s.find('}', i); i = j + 1 if j > 0 else i + 1; continue
        out.append(s[i]); i += 1
    return ''.join(out)


def jlen(s):
    return max(1, len(plain(s)))


def elen(s):
    return max(1, len(s.replace('@', '')))


PATTERNS = [(1, 1, 0.0), (1, 2, 1.2), (2, 1, 1.2), (1, 3, 2.0), (3, 1, 2.0),
            (2, 2, 2.0), (1, 4, 2.8), (4, 1, 2.8), (1, 0, 4.0), (0, 1, 4.0)]


def align(js, es, ratio):
    """DP alignment of JP segments to EN segments -> list of (j_idx_list, e_idx_list)"""
    J, E = len(js), len(es)
    jl = [jlen(x) for x in js]; el = [elen(x) for x in es]
    INF = float('inf')
    cost = [[INF]*(E+1) for _ in range(J+1)]; back = [[None]*(E+1) for _ in range(J+1)]
    cost[0][0] = 0
    for i in range(J+1):
        for k in range(E+1):
            c0 = cost[i][k]
            if c0 == INF:
                continue
            for a, b, pen in PATTERNS:
                if i+a > J or k+b > E:
                    continue
                if a and b:
                    x = sum(jl[i:i+a]) * ratio; y = sum(el[k:k+b])
                    c = abs(x - y) / (x + y) * 10
                    # dialogue quote anchors
                    jq = js[i].lstrip('　').startswith(('「', '『'))
                    eq = es[k].lstrip().startswith(('"', '“', "'"))
                    if jq != eq:
                        c += 1.5
                else:
                    c = 0
                c += pen + c0
                if c < cost[i+a][k+b]:
                    cost[i+a][k+b] = c; back[i+a][k+b] = (a, b)
    out = []; i, k = J, E
    while i or k:
        a, b = back[i][k]
        out.append((list(range(i-a, i)), list(range(k-b, k)))); i -= a; k -= b
    return out[::-1]


def scene_rows(n, w_text, pc_text, en_blocks, font, ratio):
    wb = S.blocks(w_text)
    pb = S.blocks(pc_text) if pc_text else None
    rows = []
    for bi, blk in enumerate(wb):
        js = S.segments(blk, font)
        jt = [s[0] for s in js]
        es = [s[0] for s in en_blocks[bi]] if en_blocks and bi < len(en_blocks) else []
        jpchg = set()
        if pb and bi < len(pb) and pb[bi] != blk:
            ps = [plain(s[0]) for s in S.segments(pb[bi], font)]
            for si, s in enumerate(jt):
                if si >= len(ps) or plain(s) != ps[si]:
                    jpchg.add(si)
        if not jt:
            continue
        if not es:
            for si, s in enumerate(jt):
                rows.append(('%d.%d' % (bi, si), 'new', s, ''))
            continue
        if len(jt) == len(es):
            groups = [([i], [i]) for i in range(len(jt))]; base = 'ok'
        else:
            groups = align(jt, es, ratio); base = 'align'
            # JP segments left without EN join the neighbouring group
            merged = []
            for gj, ge in groups:
                if gj and not ge and merged and merged[-1][0]:
                    merged[-1] = (merged[-1][0] + gj, merged[-1][1])
                elif merged and merged[-1][0] and not merged[-1][1]:
                    merged[-1] = (merged[-1][0] + gj, ge)
                else:
                    merged.append((gj, ge))
            groups = merged
        lead = []
        for gj, ge in groups:
            if not gj:   # EN with no JP: attach to previous row (or the next, at the block's start)
                if rows and rows[-1][0].split('.')[0] == str(bi):
                    r = rows[-1]
                    rows[-1] = (r[0], r[1], r[2], '@ '.join([r[3]] + [es[e] for e in ge]).strip())
                else:
                    lead += ge
                continue
            ge = lead + ge; lead = []
            ref = '%d.%d' % (bi, gj[0]) if len(gj) == 1 else '%d.%d-%d' % (bi, gj[0], gj[-1])
            flag = base
            if any(j in jpchg for j in gj):
                flag += ',jpchg'
            if len(gj) == 1 and base == 'align':
                flag = 'ok'                     # EN page waits inside one JP segment
            rows.append((ref, flag, '\\r'.join(jt[j] for j in gj), '@ '.join(es[e] for e in ge)))
    return rows


def esc(s):
    return s.replace('\t', ' ').replace('\r\n', '\n').replace('\n', '\\N')


def main(argv):
    font = S.load_font()
    pk = Pak(PAK)
    scenes = sorted(int(nm[3:6]) for nm, _, _ in pk.files if nm.startswith('scn'))
    blank = '--blank' in argv or not config.get('eng_hdi')
    argv = [a for a in argv if a != '--blank']
    if argv:
        scenes = [int(a) for a in argv]
    if blank:
        eng = {}
    else:
        import hdi
        eng = hdi.scene_texts(config.get('eng_hdi'), seg=True)
    data = {}
    for n in scenes:
        _, wt = split_scn(pk.get('scn%03d.dat' % n))
        data[n] = (wt, pc98_text(n), en_blocks(eng[n]) if n in eng else None)
    # length ratio from 1:1 blocks
    sj = se = 0
    for n, (wt, _, eb) in data.items():
        if not eb:
            continue
        for bi, blk in enumerate(S.blocks(wt)):
            js = S.segments(blk, font)
            if bi < len(eb) and len(js) == len(eb[bi]):
                sj += sum(jlen(s[0]) for s in js); se += sum(elen(s[0]) for s in eb[bi])
    ratio = se / sj if sj else RATIO
    os.makedirs(OUT, exist_ok=True)
    summ = []
    for n in scenes:
        wt, pt, eb = data[n]
        rows = scene_rows(n, wt, pt, eb, font, ratio)
        with open(os.path.join(OUT, 'scn%03d.tsv' % n), 'w', encoding='utf-8', newline='\n') as f:
            f.write('id\tref\tflag\tJP\tEN\n')
            for i, (ref, flag, jp, en) in enumerate(rows, 1):
                f.write('d%d\t%s\t%s\t%s\t%s\n' % (i, ref, flag, esc(jp), esc(en)))
        c = {k: sum(1 for r in rows if r[1].split(',')[0] == k) for k in ('ok', 'align', 'new')}
        summ.append((n, len(rows), c['ok'], c['align'], c['new'], sum(1 for r in rows if 'jpchg' in r[1])))
    if not argv:
        with open(os.path.join(OUT, '_summary.tsv'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('scene\trows\tok\talign\tnew\tjpchg\n')
            for s in summ:
                f.write('scn%03d\t%d\t%d\t%d\t%d\t%d\n' % s)
    t = [sum(x[i] for x in summ) for i in range(1, 6)]
    print('ratio %.2f  rows %d  ok %d  align %d  new %d  jpchg %d' % (ratio, *t))


if __name__ == '__main__':
    main(sys.argv[1:])
