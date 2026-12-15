"""allcount.py <out_dir> : 지금까지 모은 사진 전체의 물건별 개수 (라벨 있는 것은 라벨, 없는 것은 v5b_base 예측 마스크)
물건 나누기 (object_counts_v5b.md 와 같은 색 값):
  종이  col<0.10 → 구긴 종이, 아니면 주스팩
  플라스틱 red<0.005 → 흰 컵, 아니면 요구르트병
  비닐  col<0.03 → 투명 비닐, 아니면 org>=0.22 → 주황 봉지, 아니면 초코파이
결과: out/all.csv (물체마다 한 줄), 표 출력, 예측 비닐 시트 out/pv_NN.jpg (org 순)"""
import sys, os, glob, csv, collections, cv2, numpy as np
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
DS = '/data/dofbot/repo/train/dataset_seg_v5b'; LB = '/data/dofbot/labeling'
NM = {0: 'paper', 1: 'vinyl', 2: 'plastic'}

def feats(im, m):
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); H, S, V = (hsv[..., i][m > 0] for i in range(3))
    hi = (S > 90) & (V > 60)
    col = float(hi.mean()); red = float((hi & ((H < 12) | (H > 165)) & (S > 110)).mean())
    org = float(((H >= 8) & (H <= 30))[hi].mean()) if hi.any() else 0.0
    return col, red, org

def obj(c, col, red, org):
    if c == 'paper': return '구긴 종이' if col < .10 else '주스팩'
    if c == 'plastic': return '흰 컵' if red < .005 else '요구르트병'
    return '투명 비닐' if col < .03 else ('주황 봉지' if org >= .22 else '초코파이')

def source(n):
    if n.startswith('dataset__session_20261206') or 'session_20261206' in n: return '12/06 사진'
    if n.startswith('dataset__session_20261207') or 'session_20261207' in n: return '12/07 사진'
    if n.startswith('s1211b'): return '12/11 사진'
    if n.startswith('v1211'): return '12/11 영상'
    if n.startswith('v1212'): return '12/12 영상 (평가 환경)'
    return '기타 (로봇 실행 사진)'

rows = []; crops = []
# 1) 라벨 있는 것
for sp in ('train', 'val', 'test'):
    for lp in sorted(glob.glob(f'{DS}/{sp}/labels/*.txt')):
        n = os.path.basename(lp)[:-4]; im = cv2.imread(f'{DS}/{sp}/images/{n}.jpg'); h, w = im.shape[:2]
        L = [l.split() for l in open(lp) if l.strip()]
        rows.append(dict(src=source(n), name=n, how='라벨', cls='', obj='(이미지)'))
        for l in L:
            p = (np.array(l[1:], float).reshape(-1, 2) * [w, h]).astype(np.int32)
            m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [p], 1)
            if m.sum() < 50: continue
            c = NM[int(l[0])]; f = feats(im, m)
            rows.append(dict(src=source(n), name=n, how='라벨', cls=c, obj=obj(c, *f)))
# 2) 라벨 없는 것 → 예측
v5b = {os.path.basename(p)[:-4] for p in glob.glob(f'{DS}/*/images/*.jpg')}
todo = []
for p in glob.glob(f'{LB}/src/session_*/images/*.jpg'):
    s = p.split('/src/')[1].split('/')[0]; n = f'dataset__{s}__{os.path.basename(p)[:-4]}'
    if n not in v5b: todo.append((n, p))
for p in glob.glob(f'{LB}/v5b_new_pre/*.jpg'):
    n = os.path.basename(p)[:-4]
    if n not in v5b: todo.append((n, os.path.realpath(p)))
for p in sorted(glob.glob(f'{LB}/video_1212/frames/*.jpg')): todo.append((os.path.basename(p)[:-4], p))
from ultralytics import YOLO
M = YOLO('/data/dofbot/repo/train/runs/v5b_base/weights/best.pt')
for k in range(0, len(todo), 32):
    B = todo[k:k + 32]
    for (n, p), r in zip(B, M.predict([p for _, p in B], imgsz=640, conf=0.25, retina_masks=True, verbose=False)):
        im = cv2.imread(p)
        rows.append(dict(src=source(n), name=n, how='예측', cls='', obj='(이미지)'))
        if r.masks is None: continue
        for c, m in zip(r.boxes.cls.int().tolist(), r.masks.data.cpu().numpy()):
            m = (m > .5).astype(np.uint8)
            if m.sum() < 50: continue
            c = NM[c]; f = feats(im, m); o = obj(c, *f)
            rows.append(dict(src=source(n), name=n, how='예측', cls=c, obj=o))
            if c == 'vinyl' and n.startswith('v1212'):
                ys, xs = np.where(m); t = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
                cm = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]; t[cm == 0] = (t[cm == 0] * .3).astype(np.uint8)
                t = cv2.resize(t, (128, 96)); cv2.putText(t, f'{f[2]:.2f} {o[:2]}', (2, 11), 0, .38, (0, 255, 255), 1)
                crops.append((f[0] >= .03, f[2], t))
with open(f'{out}/all.csv', 'w', newline='') as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
crops.sort(key=lambda t: (t[0], t[1]))
for s in range(0, len(crops), 100):
    T = [t for *_, t in crops[s:s + 100]]; T += [np.zeros_like(T[0])] * (100 - len(T))
    cv2.imwrite(f'{out}/pv_{s // 100 + 1:02d}.jpg', np.vstack([np.hstack(T[r:r + 10]) for r in range(0, 100, 10)]), [cv2.IMWRITE_JPEG_QUALITY, 72])
OB = ['(이미지)', '구긴 종이', '주스팩', '투명 비닐', '초코파이', '주황 봉지', '요구르트병', '흰 컵']
T = collections.Counter((r['src'], r['how'], r['obj']) for r in rows)
keys = sorted({(r['src'], r['how']) for r in rows})
print('출처\t방법\t' + '\t'.join(OB))
for k in keys: print(f'{k[0]}\t{k[1]}\t' + '\t'.join(str(T[(k[0], k[1], o)]) for o in OB))
srcs = sorted({k[0] for k in keys})
for how in ('라벨', '예측'):
    print(f'합계 {how}\t\t' + '\t'.join(str(sum(T[(s, how, o)] for s in srcs)) for o in OB))
print('전체\t\t' + '\t'.join(str(sum(T[(k[0], k[1], o)] for k in keys)) for o in OB))
