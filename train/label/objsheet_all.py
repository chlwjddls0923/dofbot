"""objsheet_all.py <dataset_dir> <auto.csv> <out_dir>
objlabel.py 가 이름을 붙인 물체를 확인 대상만이 아니라 전부, 자동 이름별로 모아 시트로 만든다 (8x8 = 64조각).
이름별로 모으면 다른 물건이 섞인 조각이 눈에 띈다. 결과: out/all_<이름>_NN.jpg (#id 와 종류 앞 2글자)"""
import sys, os, csv, cv2, numpy as np
ds, ac, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
R = list(csv.DictReader(open(ac))); G = {}
for r in R:
    G.setdefault(r['auto'], []).append(r)
for a, L in sorted(G.items()):
    T = []
    for r in L:
        im = cv2.imread(f"{ds}/{r['split']}/images/{r['name']}.jpg"); h, w = im.shape[:2]
        l = open(f"{ds}/{r['split']}/labels/{r['name']}.txt").read().split('\n')[int(r['idx'])].split()
        p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
        m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1)
        x, y, bw, bh = cv2.boundingRect(p); pad = 12
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(w, x + bw + pad), min(h, y + bh + pad)
        t = im[y0:y1, x0:x1].copy(); cm = m[y0:y1, x0:x1]; t[cm == 0] = (t[cm == 0] * .35).astype(np.uint8)
        s = 150 / max(t.shape[:2]); t = cv2.resize(t, (max(1, int(t.shape[1] * s)), max(1, int(t.shape[0] * s))))
        X = np.zeros((150, 150, 3), np.uint8); X[:t.shape[0], :t.shape[1]] = t
        cv2.rectangle(X, (0, 0), (150, 15), (0, 0, 0), -1)
        cv2.putText(X, f"#{r['id']} {r['cls'][:2]}", (2, 12), 0, .45, (0, 255, 255), 1)
        T.append(X)
    for s in range(0, len(T), 64):
        B = T[s:s + 64]; B += [np.zeros_like(B[0])] * (64 - len(B))
        cv2.imwrite(f'{out}/all_{a}_{s // 64 + 1:02d}.jpg', np.vstack([np.hstack(B[k:k + 8]) for k in range(0, 64, 8)]), [cv2.IMWRITE_JPEG_QUALITY, 78])
    print(a, len(L))
