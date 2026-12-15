#!/usr/bin/env python3
"""물건별 검증: 라벨 박스마다 모델이 (IoU>=0.5) 찾았는지, 종류(3클래스)를 맞혔는지.

  python obj_eval.py --model best.pt --raw raw_v2 --tags tags_v2.json --split val [--conf 0.25] [--imgsz 640]
출력: 물건별 찾음(종류 맞음) / 종류 틀림 / 못 찾음, 그리고 헛검출(라벨 없는 곳에 박스) 수
12/07 v4 상자(detect) 모델 평가용 (exp_v4.sh). 물건 이름은 tag.py 의 v4 목록(tags_v4.json)
"""
import argparse, json, os
from collections import defaultdict
import cv2
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument('--model', required=True); ap.add_argument('--raw', required=True)
ap.add_argument('--tags', required=True); ap.add_argument('--split', default='val')
ap.add_argument('--conf', type=float, default=0.25); ap.add_argument('--imgsz', type=int, default=640)
ap.add_argument('--show', default='', help='틀린 것 목록(bad.json) 저장 폴더')
a = ap.parse_args()

tags = [t for t in json.load(open(a.tags)) if t['split'] == a.split]
by_img = defaultdict(list)
for t in tags: by_img[(t['scene'], t['file'])].append(t)
# 라벨 없는 사진(빈 사진)도 헛검출 세려고 포함
sp_scenes = sorted({t['scene'] for t in tags})
m = YOLO(a.model)


def iou(p, q):
    ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = ix * iy; ar = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    return i / (ar(p) + ar(q) - i + 1e-9)


res = defaultdict(lambda: [0, 0, 0])      # obj → [맞음, 종류틀림, 못찾음]
big = defaultdict(lambda: [0, 0, 0])      # 잘 보이는 물체만 (박스가 화면의 BIG 이상)
BIG = 0.03
fp, nimg, bad = 0, 0, []


def is_big(t):
    x1, y1, x2, y2 = t['box']
    return (x2 - x1) * (y2 - y1) >= BIG * 640 * 480
for s in sp_scenes:
    sd = os.path.join(a.raw, s)
    for f in sorted(x for x in os.listdir(sd) if x.endswith('.jpg')):
        img = cv2.imread(os.path.join(sd, f)); nimg += 1
        r = m.predict(img, imgsz=a.imgsz, conf=a.conf, verbose=False)[0]
        preds = [(int(c), float(p), b.tolist()) for c, p, b in zip(r.boxes.cls, r.boxes.conf, r.boxes.xyxy)]
        used = set()
        for t in by_img.get((s, f), []):
            best = max(((iou(t['box'], b), i) for i, (c, p, b) in enumerate(preds)), default=(0, -1))
            if best[0] >= 0.5:
                used.add(best[1])
                ok = preds[best[1]][0] == t['cls']
                res[t['obj']][0 if ok else 1] += 1
                if is_big(t): big[t['obj']][0 if ok else 1] += 1
                if not ok: bad.append((s, f, t, 'wrongcls:' + m.names[preds[best[1]][0]]))
            else:
                res[t['obj']][2] += 1; bad.append((s, f, t, 'missed'))
                if is_big(t): big[t['obj']][2] += 1
        # 헛검출: 어떤 라벨과도 IoU<0.3
        for i, (c, p, b) in enumerate(preds):
            if i in used: continue
            if all(iou(b, t['box']) < 0.3 for t in by_img.get((s, f), [])):
                fp += 1; bad.append((s, f, {'box': [int(v) for v in b], 'obj': 'FP', 'cls': c, 'id': -1}, 'fp %.2f' % p))

print('split=%s  사진 %d  conf=%.2f' % (a.split, nimg, a.conf))
print('%-9s %5s %8s %6s %6s' % ('물건', '맞음', '종류틀림', '못찾음', '정답률'))
tot = [0, 0, 0]
for o in ['ball', 'carton', 'chocopie', 'snack', 'bag', 'bottle']:
    v = res[o]; n = sum(v)
    if not n: continue
    tot = [x + y for x, y in zip(tot, v)]
    print('%-9s %5d %8d %6d %6.1f%%' % (o, v[0], v[1], v[2], 100 * v[0] / n))
print('%-9s %5d %8d %6d %6.1f%%' % ('전체', tot[0], tot[1], tot[2], 100 * tot[0] / max(1, sum(tot))))
print('헛검출', fp)
print('-- 잘 보이는 물체만 (박스 면적이 화면의 %d%% 이상) --' % (BIG * 100))
tb = [0, 0, 0]
for o in ['ball', 'carton', 'chocopie', 'snack', 'bag', 'bottle']:
    v = big[o]; n = sum(v)
    if not n: continue
    tb = [x + y for x, y in zip(tb, v)]
    print('%-9s %5d %8d %6d %6.1f%%' % (o, v[0], v[1], v[2], 100 * v[0] / n))
print('%-9s %5d %8d %6d %6.1f%%' % ('전체', tb[0], tb[1], tb[2], 100 * tb[0] / max(1, sum(tb))))
if a.show:
    os.makedirs(a.show, exist_ok=True)
    json.dump([{'scene': s, 'file': f, 'what': w, 'tag': t} for s, f, t, w in bad], open(os.path.join(a.show, 'bad.json'), 'w'), indent=1)
