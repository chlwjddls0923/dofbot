"""Pre-label geometry/color sanity check (X-AnyLabeling JSON).
flags per shape: spike (thin protrusion), tiny_edge, sheet_color, dup (overlap with another shape)
usage: python prelabel_geomcheck.py <dir> <out.csv>
"""
import sys, json, glob, os, csv
import numpy as np, cv2

d, out = sys.argv[1], sys.argv[2]
K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
rows = []
for jp in sorted(glob.glob(os.path.join(d, '*.json'))):
    J = json.load(open(jp))
    H, W = J['imageHeight'], J['imageWidth']
    img = cv2.imread(jp[:-5] + '.jpg')
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    green = (h >= 65) & (h <= 95) & (s >= 90) & (v < 170)
    red = ((h <= 6) | (h >= 172)) & (s >= 170) & (v >= 90)
    blue = (h >= 105) & (h <= 130) & (s >= 120) & (v < 150)
    masks = []
    for k, sh in enumerate(J['shapes']):
        m = np.zeros((H, W), np.uint8)
        cv2.fillPoly(m, [np.array(sh['points'], np.int32)], 1)
        masks.append(m)
        area = int(m.sum())
        opened = cv2.morphologyEx(m, cv2.MORPH_OPEN, K)
        spike = int(m.sum() - opened.sum())
        ys, xs = np.nonzero(m)
        edge = len(xs) and (xs.min() <= 2 or ys.min() <= 2 or xs.max() >= W - 3 or ys.max() >= H - 3)
        mb = m.astype(bool)
        frac = {c: float(arr[mb].mean()) if area else 0 for c, arr in
                (('green', green), ('red', red), ('blue', blue))}
        sheet = max(frac, key=frac.get)
        flags = []
        if spike > 400 and spike / max(area, 1) > 0.04:
            flags.append(f'spike{spike}')
        if area < 0.006 * H * W and edge:
            flags.append('tiny_edge')
        if frac[sheet] > 0.5:
            flags.append(f'sheet_{sheet}{frac[sheet]:.2f}')
        rows.append(dict(file=os.path.basename(jp)[:-5], k=k + 1, label=sh['label'],
                         score=sh.get('score'), area=area, flags=flags))
    for i in range(len(masks)):
        for j in range(i + 1, len(masks)):
            inter = int((masks[i] & masks[j]).sum())
            small = min(masks[i].sum(), masks[j].sum())
            if small and inter / small > 0.3:
                for r in rows[-len(masks):]:
                    if r['k'] in (i + 1, j + 1):
                        r['flags'].append(f'dup{i+1}-{j+1}')
with open(out, 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['file', 'k', 'label', 'score', 'area', 'flags'])
    for r in rows:
        if r['flags']:
            w.writerow([r['file'], r['k'], r['label'], r['score'], r['area'], ';'.join(r['flags'])])
n = sum(1 for r in rows if r['flags'])
print('shapes', len(rows), 'flagged', n)
for key in ('spike', 'tiny_edge', 'sheet_', 'dup'):
    print(key, sum(1 for r in rows if any(x.startswith(key) for x in r['flags'])))
