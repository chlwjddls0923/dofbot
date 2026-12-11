#!/usr/bin/env python3
"""
seg 모델로 사진 폴더에 예비 다각형 라벨 붙이기 → X-AnyLabeling json (손 라벨과 같은 형식) + 검수 순서표

  python prelabel_seg.py --model runs/m200_ft/weights/best.pt --images relabel_1211/auto --out prelabel_v1 \
      --ref-det runs/v4_n150/weights/best.pt --raw raw_v4

out/ 에 사진(jpg)과 json 을 나란히 둠 → X-AnyLabeling 에서 폴더째 열어 고치면 됨
  - 모든 json 은 checked=false. 사람이 확인한 뒤 체크
  - shape 마다 score(모델 신뢰도)를 남김
  - 사진 description 에 검수할 이유를 적음
out/review.csv: 먼저 볼 사진 순서 (점수가 클수록 먼저)
  기준 박스와 비교 — dataset 사진은 사람이 검수한 raw_v4 박스, 나머지는 검출 모델(--ref-det)
  - 기준에는 있는데 seg 가 못 찾음 (miss, 3점) / seg 만 찾음 (extra, 2점) / 종류 다름 (cls, 3점)
  - 신뢰도 0.5 미만 물체 (low, 1점) / 마스크가 박스의 30% 미만 (thin, 1점) / 아무것도 못 찾음 (none, 2점)
"""
import argparse
import csv
import glob
import json
import os
import re
import shutil

import cv2
import numpy as np

NAMES = ['paper', 'vinyl', 'plastic']


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u else 0.0


def raw_index(raw):
    idx = {}
    if raw:
        for p in glob.glob(os.path.join(raw, 'scene_*', 'wrist_f*.jpg')):
            sc = p.split(os.sep)[-2]
            idx[(sc.split('_')[1], int(os.path.basename(p)[7:11]))] = p[:-4] + '.txt'
    return idx


def ref_from_raw(name, idx, w, h):
    m = re.match(r'dataset__session_(\d{8})_\d+__0*(\d+)$', name)
    if not m:
        return None
    txt = idx.get(('d' + m.group(1)[4:8], int(m.group(2))))
    if not txt:
        return None
    out = []
    for line in open(txt):
        c, cx, cy, bw, bh = line.split()
        cx, cy, bw, bh = float(cx) * w, float(cy) * h, float(bw) * w, float(bh) * h
        out.append((int(c), [cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2]))
    return out


def polygons(r, eps):
    """결과 → [(cls, conf, 점 목록, 박스)]. 마스크에서 가장 큰 윤곽을 줄여서 다각형으로."""
    out = []
    if r.masks is None:
        return out
    for xy, c, p, b in zip(r.masks.xy, r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy(),
                           r.boxes.xyxy.cpu().numpy()):
        if len(xy) < 3:
            continue
        cnt = cv2.approxPolyDP(xy.astype(np.float32).reshape(-1, 1, 2), eps, True).reshape(-1, 2)
        if len(cnt) < 3:
            continue
        out.append((int(c), float(p), cnt.tolist(), b.tolist()))
    return out


def area(pts):
    p = np.array(pts, np.float32)
    return float(cv2.contourArea(p)) if len(p) >= 3 else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--images', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--ref-det', help='기준 검출 모델 (raw_v4 에 없는 사진용)')
    ap.add_argument('--raw', help='raw_v4 (dataset 사진은 사람이 검수한 박스를 기준으로)')
    ap.add_argument('--conf', type=float, default=0.25)
    ap.add_argument('--eps', type=float, default=1.5, help='다각형 줄이기 (px)')
    a = ap.parse_args()
    from ultralytics import YOLO
    seg = YOLO(a.model)
    det = YOLO(a.ref_det) if a.ref_det else None
    idx = raw_index(a.raw)
    if os.path.exists(a.out):
        raise SystemExit(f'이미 있음: {a.out}')
    os.makedirs(a.out)
    rows = []
    for jp in sorted(glob.glob(os.path.join(a.images, '*.jpg'))):
        name = os.path.basename(jp)[:-4]
        img = cv2.imread(jp)
        h, w = img.shape[:2]
        r = seg.predict(img, imgsz=640, conf=a.conf, retina_masks=True, verbose=False)[0]
        preds = polygons(r, a.eps)
        ref, ref_src = ref_from_raw(name, idx, w, h), 'raw_v4'
        if ref is None and det is not None:
            d = det.predict(img, imgsz=640, conf=0.4, verbose=False)[0]
            ref = [(int(c), b.tolist()) for c, b in zip(d.boxes.cls.cpu().numpy(), d.boxes.xyxy.cpu().numpy())]
            ref_src = 'v4_det'
        why, score = [], 0
        if not preds:
            why.append('none')
            score += 2
        if ref is not None:
            used = set()
            for c, p, pts, b in preds:
                best = max(((iou(b, rb), j) for j, (rc, rb) in enumerate(ref) if j not in used), default=(0, -1))
                if best[0] >= 0.5:
                    used.add(best[1])
                    if ref[best[1]][0] != c:
                        why.append(f'cls {NAMES[ref[best[1]][0]]}->{NAMES[c]}')
                        score += 3
                else:
                    why.append(f'extra {NAMES[c]}')
                    score += 2
            for j, (rc, rb) in enumerate(ref):
                if j not in used:
                    why.append(f'miss {NAMES[rc]}')
                    score += 3
        for c, p, pts, b in preds:
            if p < 0.5:
                why.append(f'low {NAMES[c]} {p:.2f}')
                score += 1
            barea = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
            if area(pts) < 0.3 * barea:
                why.append(f'thin {NAMES[c]}')
                score += 1
        shapes = [{'label': NAMES[c], 'score': round(p, 3), 'points': [[float(x), float(y)] for x, y in pts],
                   'group_id': None, 'description': '', 'difficult': False, 'shape_type': 'polygon',
                   'flags': {}, 'attributes': {}, 'kie_linking': []} for c, p, pts, b in preds]
        doc = {'version': '4.3.4', 'flags': {}, 'checked': False, 'shapes': shapes,
               'imagePath': name + '.jpg', 'imageData': None, 'imageHeight': h, 'imageWidth': w,
               'description': '; '.join(why)}
        shutil.copyfile(jp, os.path.join(a.out, name + '.jpg'))
        with open(os.path.join(a.out, name + '.json'), 'w') as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        rows.append({'file': name + '.jpg', 'score': score, 'n': len(preds),
                     'classes': ';'.join(NAMES[c] for c, *_ in preds),
                     'min_conf': round(min((p for _, p, _, _ in preds), default=0), 2),
                     'ref': ref_src if ref is not None else '', 'why': '; '.join(why)})
    rows.sort(key=lambda x: (-x['score'], x['min_conf']))
    with open(os.path.join(a.out, 'review.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    n = len(rows)
    flagged = sum(r['score'] > 0 for r in rows)
    print(f'사진 {n}, 물체 {sum(r["n"] for r in rows)}, 검수 필요 표시 {flagged} ({100 * flagged / n:.0f}%)')
    from collections import Counter
    c = Counter(w.split()[0] for r in rows for w in r['why'].split('; ') if w)
    print('이유별:', dict(c))


if __name__ == '__main__':
    main()
