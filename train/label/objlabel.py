"""objlabel.py <dataset_dir> <out_dir>
v5b 라벨의 마스크마다 물건 이름을 붙인다 (색 규칙 → 애매한 것은 시트로 사람이 확인).
물건: PA 구긴 종이, JC 주스팩, TV 투명(접은) 비닐, CP 초코파이, OR 주황 봉지, YB 요구르트병, CU 흰 컵
색 값 (마스크 안):
  col   채도 높은 픽셀 비율          red  채도 높은 빨강 비율
  org   채도 높은 픽셀 중 주황·금색   cream 연한 크림색 비율 (초코파이 뒷면)
  dark  아주 어두운 비율 (초코파이 가장자리 밤색)
결과: out/auto.csv (id, split, name, idx, cls, 색 값, auto, review), 확인 시트 out/rv_<종류>_NN.jpg (#id 와 자동 이름)"""
import sys, os, glob, csv, cv2, numpy as np
ds, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
NM = {'0': 'paper', '1': 'vinyl', '2': 'plastic'}

def feats(im, m):
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); H, S, V = (hsv[..., i][m > 0].astype(int) for i in range(3))
    hi = (S > 90) & (V > 60)
    return dict(col=hi.mean(), red=(hi & ((H < 12) | (H > 165)) & (S > 110)).mean(),
                org=((H >= 8) & (H <= 30))[hi].mean() if hi.any() else 0.0,
                cream=((H >= 12) & (H <= 35) & (S >= 30) & (S <= 90) & (V > 140)).mean(),
                dark=((V < 70) & ((H < 12) | (H > 160)) & (S > 60)).mean())

def rule(c, f):
    if c == 'paper':
        return ('PA' if f['col'] < .10 else 'JC'), .035 <= f['col'] <= .30
    if c == 'plastic':
        return ('CU' if f['red'] < .005 else 'YB'), .0003 <= f['red'] <= .02
    if f['col'] < .03:
        rv = f['cream'] > .10 or f['dark'] > .03
        return ('CP' if rv and f['cream'] > .25 else 'TV'), rv
    if f['col'] < .06: return 'CP', True
    o = 'OR' if f['org'] >= .22 else 'CP'
    return o, f['org'] >= .07   # .45 넘는 것도 초코파이 크림색 뒷면이 섞여 있어 모두 확인

rows = []; tiles = {}
for sp in ('train', 'val', 'test'):
    for lp in sorted(glob.glob(f'{ds}/{sp}/labels/*.txt')):
        n = os.path.basename(lp)[:-4]; im = None
        for k, l in enumerate(open(lp).read().split('\n')):
            l = l.split()
            if not l: continue
            if im is None: im = cv2.imread(f'{ds}/{sp}/images/{n}.jpg'); h, w = im.shape[:2]
            p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
            m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1)
            c = NM[l[0]]; f = feats(im, m) if m.sum() >= 30 else dict(col=0, red=0, org=0, cream=0, dark=0)
            a, rv = rule(c, f); i = len(rows)
            rows.append(dict(id=i, split=sp, name=n, idx=k, cls=c, **{q: round(float(v), 4) for q, v in f.items()}, auto=a, review=int(rv)))
            if rv:
                x, y, bw, bh = cv2.boundingRect(p); pad = 12
                x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(w, x + bw + pad), min(h, y + bh + pad)
                t = im[y0:y1, x0:x1].copy(); cm = m[y0:y1, x0:x1]; t[cm == 0] = (t[cm == 0] * .35).astype(np.uint8)
                s = 150 / max(t.shape[:2]); t = cv2.resize(t, (max(1, int(t.shape[1] * s)), max(1, int(t.shape[0] * s))))
                T = np.zeros((150, 150, 3), np.uint8); T[:t.shape[0], :t.shape[1]] = t
                cv2.rectangle(T, (0, 0), (150, 15), (0, 0, 0), -1)
                cv2.putText(T, f'#{i} {a}', (2, 12), 0, .45, (0, 255, 255), 1)
                key = f['org'] if c == 'vinyl' else (f['col'] if c == 'paper' else f['red'])
                tiles.setdefault(c, []).append((key, T))
with open(f'{out}/auto.csv', 'w', newline='') as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
for c, L in tiles.items():
    L.sort(key=lambda t: t[0])
    for s in range(0, len(L), 64):
        T = [t for _, t in L[s:s + 64]]; T += [np.zeros_like(T[0])] * (64 - len(T))
        cv2.imwrite(f'{out}/rv_{c}_{s // 64 + 1:02d}.jpg', np.vstack([np.hstack(T[r:r + 8]) for r in range(0, 64, 8)]), [cv2.IMWRITE_JPEG_QUALITY, 78])
import collections
print('전체', len(rows), '확인할 것', sum(r['review'] for r in rows))
print(collections.Counter((r['cls'], r['auto']) for r in rows))
print('확인 대상', collections.Counter(r['cls'] for r in rows if r['review']))
