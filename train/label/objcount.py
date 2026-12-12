"""objcount.py <dataset_dir> <out_dir>
종류(paper/vinyl/plastic)마다 마스크 색을 재서 물건(구긴 종이/주스팩, 초코파이/투명 비닐, 요구르트병/컵)을 나눌 값을 구한다.
  col = 채도 높은 픽셀 비율 (주스팩·초코파이 높음, 구긴 종이·투명 비닐 낮음)
  red = 채도 높은 빨강 픽셀 비율 (요구르트병 글씨, 초코파이)
결과: out/objs.csv, 종류마다 col(종이·비닐) / red(플라스틱) 순으로 정렬한 시트 out/<종류>_NN.jpg (한 장 100개)"""
import sys, os, glob, csv, cv2, numpy as np
ds, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
NM = {'0': 'paper', '1': 'vinyl', '2': 'plastic'}
rows = []; crops = {k: [] for k in NM.values()}
for sp in ('train', 'val', 'test'):
    for lp in sorted(glob.glob(f'{ds}/{sp}/labels/*.txt')):
        L = [l.split() for l in open(lp) if l.strip()]
        if not L: continue
        name = os.path.basename(lp)[:-4]
        im = cv2.imread(f'{ds}/{sp}/images/{name}.jpg'); h, w = im.shape[:2]
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        for k, l in enumerate(L):
            p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
            m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1)
            if m.sum() < 50: continue
            H, S, V = (hsv[..., i][m > 0] for i in range(3))
            hi = (S > 90) & (V > 60)
            col = float(hi.mean()); red = float((hi & ((H < 12) | (H > 165)) & (S > 110)).mean())
            c = NM[l[0]]; x, y, bw, bh = cv2.boundingRect(p)
            rows.append(dict(split=sp, name=name, idx=k, cls=c, col=round(col, 4), red=round(red, 4)))
            t = im[y:y + bh, x:x + bw].copy(); cm = m[y:y + bh, x:x + bw]; t[cm == 0] = (t[cm == 0] * .3).astype(np.uint8)
            t = cv2.resize(t, (128, 96)); key = red if c == 'plastic' else col
            cv2.putText(t, f'{key:.3f}', (2, 11), 0, .38, (0, 255, 255), 1)
            crops[c].append((key, t))
with open(f'{out}/objs.csv', 'w', newline='') as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
for c, C in crops.items():
    C.sort(key=lambda t: t[0])
    for s in range(0, len(C), 100):
        T = [t for _, t in C[s:s + 100]]; T += [np.zeros_like(T[0])] * (100 - len(T))
        cv2.imwrite(f'{out}/{c}_{s // 100 + 1:02d}.jpg', np.vstack([np.hstack(T[r:r + 10]) for r in range(0, 100, 10)]), [cv2.IMWRITE_JPEG_QUALITY, 72])
    K = np.array([k for k, _ in C])
    print(c, len(K), 'hist', np.histogram(K, bins=[0, .005, .01, .02, .05, .1, .2, .3, .5, 1])[0])
