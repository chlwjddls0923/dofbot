#!/usr/bin/env python3
"""
로봇 없이 auto_grasp 잡기 계획을 라벨 있는 손목 사진 여러 장에서 시험 (규칙 방식 vs --model YOLO)

  python3 offline_plan.py --raw raw_v4 --split split_v1.json --repo <auto_grasp 폴더> \
      --model <best.pt 또는 480x640_ncnn_model> --sets test --pose p0 --out plan_v1

사진마다 auto_grasp.choose_plan 이 고른 물체와 계획을 보고 셈:
  고른 물체가 진짜 물체인가 (라벨 상자와 IoU 0.5 이상 / 규칙은 덩어리의 절반 이상이 라벨 위)
  YOLO 종류가 라벨과 같은가, 윤곽을 어떻게 구했나 (rule / grabcut / box)
  계획 결과: 잡음(수직/기울여) / 건너뜀(이유별)
  잰 폭 vs 라벨 상자 짧은 변 폭 (윤곽이 물체 일부만 잡으면 폭이 작게 나와 그리퍼가 덜 벌어짐)
주의: 데이터 사진 자세 p0 = [1번, 125, 0, 1]은 관찰 자세 [120, 0, 1]과 조금 달라서 거리 r은 참고값.
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter

import cv2
import numpy as np

from compare_rule_yolo import area, inter, iou, read_gt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', required=True)
    ap.add_argument('--split', required=True)
    ap.add_argument('--repo', required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--sets', default='test')
    ap.add_argument('--pose', default='p0')
    ap.add_argument('--out', default='plan')
    ap.add_argument('--save', type=int, default=24, help='표시 사진 저장 개수')
    args = ap.parse_args()
    sys.path.insert(0, args.repo)
    import auto_grasp as ag
    det = ag.YoloDetector(args.model)
    table = ag.load_table()
    split = json.load(open(args.split))
    scenes = [s for k in args.sets.split(',') for s in (split[k] if k in split else [])]
    os.makedirs(args.out, exist_ok=True)
    st = {m: Counter() for m in ('rule', 'yolo')}
    widths = {m: [] for m in ('rule', 'yolo')}
    rows = []
    saved = 0
    for sc in sorted(scenes):
        for jp in sorted(glob.glob(os.path.join(args.raw, sc, f'*_{args.pose}_*.jpg'))):
            img = cv2.imread(jp)
            h, w = img.shape[:2]
            base = int(re.search(r'_b(\d+)', jp).group(1))
            gt_all = read_gt(jp[:-4] + '.txt', w, h)
            row = {'file': os.path.relpath(jp, args.raw)}
            vis = []
            for m in ('rule', 'yolo'):
                ag.DETECTOR = det if m == 'yolo' else None
                objs = ag.find_objects(img)
                o, plan = ag.choose_plan(objs, base, table) if objs else (None, None)
                c = st[m]
                c['img'] += 1
                if o is None:
                    c['none'] += 1
                    vis.append(ag.draw_plan(img, None, None))
                    row[m] = None
                    continue
                x, y, bw, bh = o['bbox']
                bb = (x, y, x + bw, y + bh)
                best = max(((iou(bb, g), gc, g) for gc, g in gt_all), key=lambda t: t[0], default=(0, -1, None))
                real = best[0] >= 0.5 if m == 'yolo' else sum(inter(bb, g) for _, g in gt_all) >= 0.5 * area(bb)
                c['pick'] += 1
                c['pick_real'] += real
                if m == 'yolo':
                    c['cls_ok'] += real and best[1] == o['cls']
                    c['shape_' + o['shape']] += 1
                if plan['skip'] is None:
                    c['grasp_' + str(plan['mode'])] += 1
                else:
                    reason = ('wide' if '넓음' in plan['skip'] else 'neighbor' if '옆 물체' in plan['skip']
                              else 'reach')
                    c['skip_' + reason] += 1
                # 폭 비교: 라벨 상자(가장 많이 겹치는 것) 짧은 변 → cm
                g = max(gt_all, key=lambda t: inter(bb, t[1]))[1] if gt_all else None
                if g is not None and real and plan['skip'] is None:
                    gw = min(g[2] - g[0], g[3] - g[1]) / ag.px_per_cm(plan['r'])
                    widths[m].append((plan['width_cm'], round(gw, 1)))
                row[m] = {k: plan[k] for k in ('base', 'r', 'wrist', 'mode', 'width_cm', 'open', 'close', 'skip', 'cls', 'shape')}
                row[m]['real'] = bool(real)
                vis.append(ag.draw_plan(img, o, plan))
            rows.append(row)
            if saved < args.save and row['yolo'] and row['rule'] != row['yolo']:
                cv2.imwrite(os.path.join(args.out, os.path.basename(jp)), np.hstack(vis))
                saved += 1
    json.dump({'stats': {k: dict(v) for k, v in st.items()}, 'widths': widths, 'rows': rows},
              open(os.path.join(args.out, 'plans.json'), 'w'), ensure_ascii=False, indent=1)
    for m, c in st.items():
        print(f'== {m}: 사진 {c["img"]}, 물체 없음 {c["none"]}, 고름 {c["pick"]} (진짜 {c["pick_real"]}'
              + (f', 종류 맞음 {c["cls_ok"]}' if m == 'yolo' else '') + ')')
        print('   계획: ' + ', '.join(f'{k} {v}' for k, v in sorted(c.items()) if k.startswith(('grasp_', 'skip_'))))
        if m == 'yolo':
            print('   윤곽: ' + ', '.join(f'{k[6:]} {v}' for k, v in sorted(c.items()) if k.startswith('shape_')))
        ws = widths[m]
        if ws:
            under = sum(a < 0.7 * b for a, b in ws)
            print(f'   잡는 계획 {len(ws)}개 중 잰 폭이 라벨 폭의 70% 미만(물체 일부만 봄): {under}')


if __name__ == '__main__':
    main()
