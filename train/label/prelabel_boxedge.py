"""find polygons with long axis-aligned straight edges away from the image border
(= mask bleed cut by the detection box). usage: prelabel_boxedge.py dir index.csv"""
import sys, json, csv, glob, os
import numpy as np
d, idxf = sys.argv[1:3]
idx = {r['file'][:-4]: int(r['no']) for r in csv.DictReader(open(idxf, encoding='utf-8-sig'))}
hits = []
for jp in glob.glob(os.path.join(d, '*.json')):
    J = json.load(open(jp))
    W, H = J['imageWidth'], J['imageHeight']
    for k, s in enumerate(J['shapes']):
        p = np.array(s['points'], float)
        q = np.roll(p, -1, 0)
        tot = 0
        for a, b in zip(p, q):
            dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
            L = max(dx, dy)
            if L < 30:
                continue
            x0, y0 = p.min(0); x1, y1 = p.max(0)
            if dx <= 2:  # vertical, on own bbox side, not image border
                x = a[0]
                if 3 < x < W - 4 and (abs(x - x0) < 3 or abs(x - x1) < 3):
                    tot += L
            elif dy <= 2:
                y = a[1]
                if 3 < y < H - 4 and (abs(y - y0) < 3 or abs(y - y1) < 3):
                    tot += L
        if tot >= 40:
            hits.append((idx.get(os.path.basename(jp)[:-5], -1), k + 1, s['label'][:2], int(tot)))
hits.sort()
print(len(hits), 'shapes,', len({h[0] for h in hits}), 'images')
print(' '.join(f'#{n}:{k}{l}({t})' for n, k, l, t in hits))
