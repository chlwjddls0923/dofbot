#!/usr/bin/env python3
"""교차 모델 예측과 라벨을 비교해 검수 후보 뽑기 (train venv: ultralytics).

  python mine.py --raw raw_v1b --folds folds_v1 --models m0.pt m1.pt --out mine_v1
후보 종류:
  miss  : 모델이 conf>=MISS_CONF 로 찾았는데 라벨에 겹치는 박스가 없음 → 라벨 추가 후보
  doubt : 라벨이 있는데 어느 모델도 conf>=0.1 로 비슷한 자리를 못 찾음 → 잘못된 라벨 후보
  cls   : 같은 자리인데 모델이 conf>=0.5 로 다른 클래스라고 함 → 클래스 오류 후보
결과: out/cands.json, out/sheet_XXX.jpg (노랑 굵은 박스 = 후보, 얇은 박스 = 지금 라벨)
test 장면도 두 모델로 후보를 뽑는다 (folds.json 의 test, 두 모델 모두 test 로 학습하지 않음). 라벨 오류를 고치는 용도이고
모델·설정 고르기에는 쓰지 않음. 다만 모델 예측으로 찾은 후보를 받아들이면 v4 test 점수가 모델 쪽으로 조금 치우칠 수 있음
"""
import argparse, json, os
import cv2, numpy as np
from ultralytics import YOLO

NAMES = ['paper', 'vinyl', 'plastic']
COL = [(255, 200, 0), (0, 0, 255), (0, 255, 0)]
ap = argparse.ArgumentParser()
ap.add_argument('--raw', required=True); ap.add_argument('--folds', required=True)
ap.add_argument('--models', nargs=2, required=True); ap.add_argument('--out', required=True)
ap.add_argument('--miss-conf', type=float, default=0.3)
ap.add_argument('--imgsz', type=int, default=640)
a = ap.parse_args()

fj = json.load(open(os.path.join(a.folds, 'folds.json')))
jobs = {}                                    # 장면 → 예측에 쓸 모델 번호들
for k in (0, 1):
    for s in fj['heldout'][k]: jobs.setdefault(s, []).append(k)
for s in fj['test']: jobs[s] = [0, 1]
models = [YOLO(m) for m in a.models]


def iou(p, q):
    ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = ix * iy
    ar = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    return i / (ar(p) + ar(q) - i + 1e-9), i / (ar(p) + 1e-9)   # IoU, p 가 q 안에 든 비율


def read_lbl(p, W, H):
    out = []
    for ln in open(p).read().split('\n'):
        if not ln.strip(): continue
        c, cx, cy, w, h = ln.split(); c = int(c); cx, cy, w, h = map(float, (cx, cy, w, h))
        out.append((c, [(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H]))
    return out


cands = []
for s in sorted(jobs):
    sd = os.path.join(a.raw, s)
    for f in sorted(x for x in os.listdir(sd) if x.endswith('.jpg')):
        img = cv2.imread(os.path.join(sd, f)); H, W = img.shape[:2]
        lbl = read_lbl(os.path.join(sd, f[:-4] + '.txt'), W, H)
        preds = []
        for k in jobs[s]:
            r = models[k].predict(img, imgsz=a.imgsz, conf=0.1, verbose=False)[0]
            preds += [(int(c), float(p), b.tolist()) for c, p, b in zip(r.boxes.cls, r.boxes.conf, r.boxes.xyxy)]
        # miss / cls
        seen = []
        for c, p, b in sorted(preds, key=lambda x: -x[1]):
            if p < a.miss_conf: continue
            if any(iou(b, q)[0] > 0.5 for q in seen): continue
            seen.append(b)
            best = max([(iou(b, lb)[0], max(iou(b, lb)[1], iou(lb, b)[1]), lc) for lc, lb in lbl], default=(0, 0, -1))
            if best[0] < 0.3 and best[1] < 0.7:
                cands.append({'type': 'miss', 'scene': s, 'file': f, 'cls': c, 'conf': round(p, 2), 'box': [round(v, 1) for v in b]})
            elif best[0] >= 0.5 and best[2] != c and p >= 0.5:
                cands.append({'type': 'cls', 'scene': s, 'file': f, 'cls': c, 'old': best[2], 'conf': round(p, 2), 'box': [round(v, 1) for v in b]})
        # doubt
        for i, (lc, lb) in enumerate(lbl):
            if not any(iou(lb, b)[0] > 0.3 or iou(lb, b)[1] > 0.7 for c, p, b in preds):
                cands.append({'type': 'doubt', 'scene': s, 'file': f, 'cls': lc, 'idx': i, 'conf': 0, 'box': [round(v, 1) for v in lb]})
os.makedirs(a.out, exist_ok=True)
for i, c in enumerate(cands): c['id'] = i
json.dump(cands, open(os.path.join(a.out, 'cands.json'), 'w'), indent=1)
print('cands', len(cands), {t: sum(1 for c in cands if c['type'] == t) for t in ('miss', 'doubt', 'cls')})

# 확인용 그림
tiles = []
for c in cands:
    sd = os.path.join(a.raw, c['scene']); img = cv2.imread(os.path.join(sd, c['file'])); H, W = img.shape[:2]
    for lc, lb in read_lbl(os.path.join(sd, c['file'][:-4] + '.txt'), W, H):
        x1, y1, x2, y2 = map(int, lb); cv2.rectangle(img, (x1, y1), (x2, y2), COL[lc], 2)
    x1, y1, x2, y2 = map(int, c['box']); cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 255), 6)
    t = cv2.resize(img, (320, 240))
    bar = np.zeros((22, 320, 3), np.uint8)
    txt = 'c%d %s %s' % (c['id'], c['type'], NAMES[c['cls']]) + (' <-%s' % NAMES[c['old']] if c['type'] == 'cls' else '') + (' %.2f' % c['conf'] if c['conf'] else '')
    cv2.putText(bar, txt, (4, 16), 0, 0.5, (0, 255, 255), 1)
    tiles.append(np.vstack([bar, t]))
for n, s in enumerate(range(0, len(tiles), 30)):
    t = tiles[s:s + 30]
    while len(t) % 6: t.append(np.zeros_like(t[0]))
    cv2.imwrite(os.path.join(a.out, 'sheet_%03d.jpg' % n), np.vstack([np.hstack(t[i:i + 6]) for i in range(0, len(t), 6)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
print('sheets', n + 1 if tiles else 0)
