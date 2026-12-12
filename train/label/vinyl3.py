"""vinyl3.py <dataset_dir> <objs.csv> <out_dir>
빨강 계열 비닐(col>=0.02)을 초코파이 봉지와 구긴 주황 과자 봉지로 나누는 값: org = 채도 높은 픽셀 중 주황·금색(H 8-30) 비율.
결과: out/vinyl3.csv, org 순 시트 out/org_NN.jpg"""
import sys, os, csv, cv2, numpy as np
ds, oc, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
R = [r for r in csv.DictReader(open(oc)) if r['cls'] == 'vinyl' and float(r['col']) >= 0.02]
C = []; rows = []
for r in R:
    im = cv2.imread(f"{ds}/{r['split']}/images/{r['name']}.jpg"); h, w = im.shape[:2]
    l = open(f"{ds}/{r['split']}/labels/{r['name']}.txt").read().split('\n')[int(r['idx'])].split()
    p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
    m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); H, S, V = (hsv[..., i][m > 0] for i in range(3))
    hi = (S > 90) & (V > 60)
    org = float(((H >= 8) & (H <= 30))[hi].mean()) if hi.any() else 0.0
    r = dict(r, org=round(org, 3)); rows.append(r)
    x, y, bw, bh = cv2.boundingRect(p); t = im[y:y + bh, x:x + bw].copy(); cm = m[y:y + bh, x:x + bw]
    t[cm == 0] = (t[cm == 0] * .3).astype(np.uint8); t = cv2.resize(t, (128, 96))
    cv2.putText(t, f'{org:.2f}', (2, 11), 0, .38, (0, 255, 255), 1); C.append((org, t))
with open(f'{out}/vinyl3.csv', 'w', newline='') as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
C.sort(key=lambda t: t[0])
for s in range(0, len(C), 100):
    T = [t for _, t in C[s:s + 100]]; T += [np.zeros_like(T[0])] * (100 - len(T))
    cv2.imwrite(f'{out}/org_{s // 100 + 1:02d}.jpg', np.vstack([np.hstack(T[k:k + 10]) for k in range(0, 100, 10)]), [cv2.IMWRITE_JPEG_QUALITY, 72])
K = np.array([k for k, _ in C]); print(len(K), np.histogram(K, bins=[0, .05, .1, .15, .2, .3, .4, .5, .7, 1.01])[0])
