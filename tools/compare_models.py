#!/usr/bin/env python3
"""YOLO 모델들을 같은 사진으로 비교 (찾은 수, 종류 맞은 수, 헛검출, 한 장 시간).

  ~/choi/.venv-yolo11/bin/python tools/compare_models.py ~/choi/models/best.pt 새모델.pt

정답: 12/11 Claude 가 표시한 둘러보기 사진 21장의 물체 30개
  사진  results/wrist_task/run_20261211_135214/try{1,2,3}_scan_b*.jpg
  답    results/claude_req/req_{001,006,009}.json
(results/ 는 git 에 안 올라감. 파이에만 있음)
"""
import collections
import json
import os
import sys
import time

import cv2
from ultralytics import YOLO

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(HERE, 'results', 'wrist_task', 'run_20261211_135214')
REQ = os.path.join(HERE, 'results', 'claude_req')
BASES = [45, 60, 75, 90, 105, 120, 135]
OURS = {'paper', 'vinyl', 'plastic'}
COCO_MAP = {'bottle': 'plastic', 'cup': 'plastic'}      # 학습 안 한 모델용


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u else 0


def main():
    gt = []
    for req, t in (('001', 1), ('006', 2), ('009', 3)):
        a = json.load(open(os.path.join(REQ, f'req_{req}.json')))
        for k, b in enumerate(BASES):
            gt.append((os.path.join(RUN, f'try{t}_scan_b{b:03d}.jpg'), [(d['box'], d['cls']) for d in a.get(str(k), [])]))
    for path in sys.argv[1:]:
        m = YOLO(os.path.expanduser(path))
        ours = set(m.names.values()) <= OURS
        st, labels, fp, missed, t0 = collections.Counter(), collections.Counter(), 0, [], time.time()
        for p, objs in gt:
            r = m.predict(cv2.imread(p), imgsz=640, conf=0.25, verbose=False)[0]
            dets = [([float(v) for v in b], m.names[int(c)]) for b, c in
                    zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy())]
            used = set()
            for box, cls in objs:
                near = box[3] >= 300                                # 작업 범위 (아래 끝 y >= 300)
                best = max(((iou(box, d[0]), i) for i, d in enumerate(dets)), default=(0, -1))
                st['gt'] += 1
                st['gt_near'] += near
                if best[0] >= 0.3:
                    used.add(best[1])
                    lab = dets[best[1]][1]
                    labels[f'{cls}→{lab}'] += 1
                    pred = lab if ours else COCO_MAP.get(lab)
                    st['found'] += 1
                    st['found_near'] += near
                    st['cls_ok'] += pred == cls
                    st['cls_ok_near'] += (pred == cls) and near
                else:
                    missed.append(f'{os.path.basename(p)} {cls}')
            fp += len(dets) - len(used)
        dt = (time.time() - t0) / len(gt)
        print(f"{path}: 찾음 {st['found']}/{st['gt']} (작업 범위 {st['found_near']}/{st['gt_near']}), "
              f"종류 맞음 {st['cls_ok']}/{st['gt']} (작업 범위 {st['cls_ok_near']}/{st['gt_near']}), 헛검출 {fp}, {dt:.2f}s/장")
        print('    붙인 이름:', dict(labels.most_common(8)))
        if missed:
            print('    못 찾은 것:', missed)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main()
