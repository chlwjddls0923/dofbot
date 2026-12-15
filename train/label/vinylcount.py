"""vinylcount.py <dataset_dir> <out_dir>
비닐(class 1) 마스크마다 색을 재서 투명 비닐 후보를 찾는다.
red = 마스크 안에서 채도 높은 빨강·주황 픽셀 비율 (초코파이·과자 봉지는 높고 투명 비닐은 낮음)
결과: out/vinyl.csv, red 순으로 정렬한 잘라낸 그림 시트 out/s_XX.jpg"""
import sys, os, glob, csv, cv2, numpy as np
ds, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
rows = []; crops = []
for sp in ('train', 'val', 'test'):
    for lp in sorted(glob.glob(f'{ds}/{sp}/labels/*.txt')):
        L = [l.split() for l in open(lp) if l.strip()]
        V = [(k, l) for k, l in enumerate(L) if l[0] == '1']
        if not V: continue
        name = os.path.basename(lp)[:-4]
        im = cv2.imread(f'{ds}/{sp}/images/{name}.jpg'); h, w = im.shape[:2]
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        for k, l in V:
            p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
            m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1); a = int(m.sum())
            if a < 50: continue
            H, S, Vv = hsv[..., 0][m > 0], hsv[..., 1][m > 0], hsv[..., 2][m > 0]
            red = float((((H < 20) | (H > 165)) & (S > 110) & (Vv > 60)).mean())
            sat = float(S.mean())
            x, y, bw, bh = cv2.boundingRect(p)
            rows.append(dict(split=sp, name=name, idx=k, area=a, red=round(red, 3), sat=round(sat, 1), x=x, y=y, w=bw, h=bh))
            c = im[y:y + bh, x:x + bw].copy()
            cm = m[y:y + bh, x:x + bw]
            c[cm == 0] = (c[cm == 0] * 0.3).astype(np.uint8)
            c = cv2.resize(c, (160, 120))
            cv2.putText(c, f'{red:.2f} {sp[:2]}', (2, 12), 0, .4, (0, 255, 255), 1)
            crops.append((red, c))
with open(f'{out}/vinyl.csv', 'w', newline='') as f:
    wr = csv.DictWriter(f, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
crops.sort(key=lambda t: t[0])
for s in range(0, min(len(crops), 480), 80):   # 빨강 적은 쪽부터 6장(480개)
    T = [c for _, c in crops[s:s + 80]]; T += [np.zeros_like(T[0])] * (80 - len(T))
    cv2.imwrite(f'{out}/s_{s // 80 + 1:02d}.jpg', np.vstack([np.hstack(T[r:r + 10]) for r in range(0, 80, 10)]), [cv2.IMWRITE_JPEG_QUALITY, 75])
R = np.array([r['red'] for r in rows])
print('비닐 물체', len(R), '/ 이미지', len({(r['split'], r['name']) for r in rows}))
for t in (0.03, 0.05, 0.1, 0.2, 0.3): print(f'red<{t}:', int((R < t).sum()))
print(np.histogram(R, bins=[0, .02, .05, .1, .15, .2, .3, .4, .6, 1])[0])
