#!/usr/bin/env python3
"""
변환 확인: 파이에 올릴 NCNN(480x640)이 평가에 쓴 .pt 와 같은 상자를 내는지 사진 여러 장으로 비교

  python label/ncnn_parity.py --pt runs/v5d_c4_rb/weights/best.pt --ncnn ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model \
      --ds dataset_seg_v5d --split val --prefix v1212b,s1212k [--perturb orig,warm,noise] [--conf 0.4]

NCNN 은 로봇 코드(auto_grasp.py YoloDetector)와 같은 방법으로 연다: metadata.yaml 의 task, imgsz=(480, 640).
NMS 는 ultralytics 기본(종류별)이다. 로봇은 12/13 오후부터 agnostic_nms=True(종류를 가리지 않고 겹친 상자 합침)라
로봇이 보는 상자 수와는 조금 다를 수 있다. .pt 와 NCNN 을 같은 NMS 로 비교하므로 변환 확인에는 영향 없음.
.pt 는 평가(act_eval.py)와 같이 imgsz=640.
변형(--perturb)은 act_eval.py 와 같은 사진·같은 seed (이름 순서 번호).
사진마다 상자를 짝짓는다 (같은 종류, IoU >= 0.9).
출력: 변형마다 상자 수(.pt / NCNN), 짝지어진 수, 신뢰도 차이(평균·최대), 어긋난 사진 목록
"""
import argparse
import os
import sys

import cv2
import numpy as np


def iou(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def boxes(r):
    return [(b, int(c), float(p)) for b, c, p in
            zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy())]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pt', required=True); ap.add_argument('--ncnn', required=True)
    ap.add_argument('--ds', required=True); ap.add_argument('--split', default='val')
    ap.add_argument('--prefix'); ap.add_argument('--perturb', default='orig')
    ap.add_argument('--conf', type=float, default=0.4)
    a = ap.parse_args()
    names = sorted(f[:-4] for f in os.listdir(f'{a.ds}/{a.split}/images'))
    if a.prefix: names = [n for n in names if n.startswith(tuple(a.prefix.split(',')))]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from stress_eval import ALL
    from ultralytics import YOLO
    task = 'detect'
    meta = os.path.join(a.ncnn, 'metadata.yaml')
    if os.path.isfile(meta):
        for line in open(meta):
            if line.startswith('task:'):
                task = line.split(':', 1)[1].strip()
    P, N = YOLO(a.pt), YOLO(a.ncnn, task=task)
    print(f'.pt {a.pt}\nNCNN {a.ncnn} (task {task})\n{a.split} {len(names)}장, conf {a.conf}')
    print('| 변형 | .pt 상자 | NCNN 상자 | 짝 (같은 종류, IoU ≥ 0.9) | 신뢰도 차이 평균 / 최대 | 어긋난 사진 |')
    print('|---|---:|---:|---:|---|---:|')
    for pt in a.perturb.split(','):
        npt = nnc = nm = 0; dconf = []; bad = []
        for i, n in enumerate(names):
            im = ALL[pt](cv2.imread(f'{a.ds}/{a.split}/images/{n}.jpg'), np.random.default_rng(i))
            bp = boxes(P.predict(im, imgsz=640, conf=a.conf, verbose=False)[0])
            bn = boxes(N.predict(im, imgsz=(480, 640), conf=a.conf, verbose=False)[0])
            used = set(); m = 0
            for b, c, p in bp:
                best = None
                for j, (b2, c2, p2) in enumerate(bn):
                    if j in used or c2 != c: continue
                    v = iou(b, b2)
                    if v >= 0.9 and (best is None or v > best[0]): best = (v, j, p2)
                if best:
                    used.add(best[1]); m += 1; dconf.append(abs(p - best[2]))
            npt += len(bp); nnc += len(bn); nm += m
            if m != len(bp) or m != len(bn):
                bad.append(f'{n} (.pt {len(bp)}, NCNN {len(bn)}, 짝 {m})')
        d = f'{np.mean(dconf):.4f} / {np.max(dconf):.4f}' if dconf else '-'
        print(f'| {pt} | {npt} | {nnc} | {nm} | {d} | {len(bad)} |')
        for s in bad[:12]:
            print(f'  - {pt}: {s}')


if __name__ == '__main__':
    main()
