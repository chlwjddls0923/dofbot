#!/usr/bin/env python3
"""
규칙 방식(auto_grasp.detect_objects)과 YOLO를 라벨이 있는 손목 사진에서 비교

  python3 compare_rule_yolo.py --raw raw_v4 --split split_v1.json --model best.pt --repo ../.. --out cmp_v1
  (--sets test 로 test 장면만. YOLO는 train/val로 배웠으니 공정한 비교는 test)

보는 것 (auto_grasp와 같게 아래끝 y >= NEAR_Y 인 물체만 = 잡을 수 있는 구역):
  가짜   : 규칙 덩어리 중 라벨 물체 위에 있지 않은 것 (색 시트, 그림자, 그리퍼 끝 등)
           = 덩어리 사각형 면적의 50% 미만이 라벨 상자와 겹침
  놓침   : 구역 안 라벨 물체 중 어느 검출과도 맞지 않은 것
           (규칙: 덩어리가 라벨 상자의 50% 이상을 덮거나 IoU 0.3 이상 / YOLO: IoU 0.5 이상)
  합침   : 규칙 덩어리 하나가 라벨 물체 2개 이상을 덮음 (붙은 물체를 하나로 보고 잡으려 함)
  고른 것: 가장 가까운 물체(아래끝 y 최대)를 골랐을 때
           진짜 물체인가 / 라벨상 가장 가까운 물체와 같은가 / (YOLO) 종류가 맞는가
"""
import argparse
import glob
import json
import os
import sys
import types
from collections import Counter

import cv2
import numpy as np

NAMES = ['paper', 'vinyl', 'plastic']


def load_auto_grasp(repo):
    # auto_grasp가 grasp(→ arm_ik → capture_sweep → 시리얼)를 import 하므로 가짜 모듈로 막음
    sys.modules.setdefault('grasp', types.SimpleNamespace(plan_descent=None))
    sys.path.insert(0, repo)
    import auto_grasp
    return auto_grasp


def read_gt(txt, w, h):
    out = []
    if os.path.exists(txt):
        for line in open(txt):
            p = line.split()
            if len(p) != 5:
                continue
            c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
            out.append((c, ((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h)))
    return out


def inter(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def area(a):
    return max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])


def iou(a, b):
    i = inter(a, b)
    u = area(a) + area(b) - i
    return i / u if u else 0.0


def rule_match(blob, g):
    """규칙 덩어리가 라벨 물체를 잡았다고 볼지: 라벨 상자의 50% 이상을 덮거나 IoU 0.3 이상."""
    return inter(blob, g) >= 0.5 * area(g) or iou(blob, g) >= 0.3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', required=True)
    ap.add_argument('--split', required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--repo', required=True, help='auto_grasp.py 가 있는 폴더')
    ap.add_argument('--sets', default='test,val,train')
    ap.add_argument('--conf', type=float, default=0.4)
    ap.add_argument('--out', default='cmp')
    args = ap.parse_args()

    ag = load_auto_grasp(args.repo)
    from ultralytics import YOLO
    model = YOLO(args.model)
    split = json.load(open(args.split))
    scene_set = {}
    for s in ('val', 'test'):
        for sc in split[s]:
            scene_set[sc] = s
    os.makedirs(args.out, exist_ok=True)
    want = args.sets.split(',')

    # 통계: (세트, 자세) 별
    st = {}
    examples = {'rule_fake': [], 'rule_pick_fake': [], 'yolo_pick_wrong': []}

    def S(key):
        return st.setdefault(key, Counter())

    for sd in sorted(glob.glob(os.path.join(args.raw, 'scene_*'))):
        sc = os.path.basename(sd)
        sset = scene_set.get(sc, 'train')
        if sset not in want:
            continue
        for jp in sorted(glob.glob(os.path.join(sd, '*.jpg'))):
            img = cv2.imread(jp)
            h, w = img.shape[:2]
            pose = 'p0' if '_p0_' in jp else 'p1'
            gt_all = read_gt(jp[:-4] + '.txt', w, h)
            gt = [(c, b) for c, b in gt_all if b[3] >= ag.NEAR_Y]        # 잡을 수 있는 구역 안 물체
            # 규칙
            blobs = ag.detect_objects(img)
            rb = [(o['bbox'][0], o['bbox'][1], o['bbox'][0] + o['bbox'][2], o['bbox'][1] + o['bbox'][3]) for o in blobs]
            # YOLO (같은 구역 조건)
            r = model.predict(img, imgsz=640, conf=args.conf, verbose=False)[0]
            yb = [(tuple(map(float, b)), int(c), float(p)) for b, c, p in
                  zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy())]
            yb = [d for d in yb if d[0][3] >= ag.NEAR_Y]
            for key in ((sset, pose), (sset, 'all')):
                c = S(key)
                c['img'] += 1
                c['gt'] += len(gt)
                c['img_with_gt'] += bool(gt)
                # 규칙: 가짜 / 합침 / 놓침
                for bb in rb:
                    on = sum(inter(bb, g) for _, g in gt_all)
                    if on < 0.5 * area(bb):
                        c['rule_fake'] += 1
                    if sum(rule_match(bb, g) for _, g in gt) >= 2:
                        c['rule_merge'] += 1
                c['rule_det'] += len(rb)
                c['rule_miss'] += sum(not any(rule_match(bb, g) for bb in rb) for _, g in gt)
                # YOLO: 가짜 / 놓침 / 종류
                c['yolo_det'] += len(yb)
                for b, cl, _ in yb:
                    best = max(((iou(b, g), gc) for gc, g in gt_all), default=(0, -1))
                    if best[0] < 0.5:
                        c['yolo_fake'] += 1
                    elif best[1] != cl:
                        c['yolo_wrongcls'] += 1
                c['yolo_miss'] += sum(not any(iou(b, g) >= 0.5 for b, _, _ in yb) for _, g in gt)
                # 가장 가까운 물체 고르기
                tgt = max(gt, key=lambda t: t[1][3]) if gt else None
                if blobs:
                    o = ag.nearest(blobs)
                    bb = (o['bbox'][0], o['bbox'][1], o['bbox'][0] + o['bbox'][2], o['bbox'][1] + o['bbox'][3])
                    c['rule_pick'] += 1
                    real = sum(inter(bb, g) for _, g in gt_all) >= 0.5 * area(bb)
                    c['rule_pick_real'] += real
                    if tgt is not None and rule_match(bb, tgt[1]):
                        c['rule_pick_target'] += 1
                    if key[1] == 'all' and not real and len(examples['rule_pick_fake']) < 400:
                        examples['rule_pick_fake'].append(os.path.relpath(jp, args.raw))
                if yb:
                    b, cl, _ = max(yb, key=lambda d: d[0][3])
                    c['yolo_pick'] += 1
                    best = max(((iou(b, g), gc) for gc, g in gt_all), default=(0, -1))
                    c['yolo_pick_real'] += best[0] >= 0.5
                    c['yolo_pick_cls'] += best[0] >= 0.5 and best[1] == cl
                    if tgt is not None and iou(b, tgt[1]) >= 0.5:
                        c['yolo_pick_target'] += 1
                    if key[1] == 'all' and not (best[0] >= 0.5 and best[1] == cl):
                        examples['yolo_pick_wrong'].append(os.path.relpath(jp, args.raw))
                c['gt_pick'] += tgt is not None

    res = {f'{k[0]}/{k[1]}': dict(v) for k, v in sorted(st.items())}
    json.dump({'stats': res, 'examples': examples, 'conf': args.conf}, open(os.path.join(args.out, 'stats.json'), 'w'),
              indent=1, ensure_ascii=False)

    def pct(a, b):
        return f'{a}/{b} ({100 * a / b:.0f}%)' if b else '-'
    for k, c in sorted(st.items()):
        print(f'== {k[0]} {k[1]}: 사진 {c["img"]}, 구역 안 라벨 물체 {c["gt"]} (물체 있는 사진 {c["img_with_gt"]})')
        print(f'  규칙: 검출 {c["rule_det"]}, 가짜 {pct(c["rule_fake"], c["rule_det"])}, '
              f'놓침 {pct(c["rule_miss"], c["gt"])}, 합침 {c["rule_merge"]}')
        print(f'        고른 물체가 진짜 {pct(c["rule_pick_real"], c["rule_pick"])}, '
              f'라벨상 가장 가까운 물체 {pct(c["rule_pick_target"], c["gt_pick"])}')
        print(f'  YOLO: 검출 {c["yolo_det"]}, 가짜 {pct(c["yolo_fake"], c["yolo_det"])}, 종류 틀림 {c["yolo_wrongcls"]}, '
              f'놓침 {pct(c["yolo_miss"], c["gt"])}')
        print(f'        고른 물체가 진짜 {pct(c["yolo_pick_real"], c["yolo_pick"])} (종류까지 맞음 {c["yolo_pick_cls"]}), '
              f'라벨상 가장 가까운 물체 {pct(c["yolo_pick_target"], c["gt_pick"])}')


if __name__ == '__main__':
    main()
