#!/usr/bin/env python3
"""
로봇 없이 auto_grasp 잡기 계획을 라벨 있는 손목 사진 여러 장에서 시험 (YOLO --model)

  python3 offline_plan.py --raw raw_v4 --split records/split_v1.json --repo ../../robot \
      --model ../ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model --sets test --pose p0 --out plan_v2

사진마다 auto_grasp.choose_plan 이 고른 물체와 계획을 보고 셈:
  고른 물체가 진짜 물체인가 (라벨 상자와 IoU 0.5 이상)
  종류가 라벨과 같은가 (이름으로 비교), 윤곽을 어떻게 구했나 (obj['shape'], seg 모델이면 seg)
  계획 결과: 잡음(mode 별) / 건너뜀(이유별: 거리 reach / 옆 물체 neighbor)
  잰 폭 vs 라벨 상자 짧은 변 폭 (윤곽이 물체 일부만 잡으면 폭이 작게 나와 그리퍼가 덜 벌어짐)
종류 이름은 로봇 실행(run_wrist_task.py)처럼 모델의 other 를 vinyl 로 바꿔서 계획한다 (TASK1_NAME_MAP).
라벨(raw_v4)은 3종(paper / vinyl / plastic)이고 초코파이도 vinyl 이다.
주의: 데이터 사진 자세 p0 = [1번, 125, 0, 1]은 관찰 자세 [120, 0, 1]과 조금 달라서 거리 r은 참고값.
12/08 기록(records/offline_plan_v1.md)은 규칙 방식 검출과 나란히 비교했다. 규칙 방식(detect_objects)은 main 의
로봇 코드에서 빠져서 지금은 YOLO 만 본다 (규칙 방식과 나란히 보던 이 파일의 옛 판은 legacy 브랜치).
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter

import cv2

NAMES3 = ['paper', 'vinyl', 'plastic']      # 라벨 종류 번호 (raw_v4)
NAME_MAP = {'other': 'vinyl'}              # robot/run_wrist_task.py TASK1_NAME_MAP 과 같게


def read_gt(txt, w, h):
    """YOLO 상자 라벨 → [(종류 번호, (x1, y1, x2, y2))] (화면 px)."""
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', required=True)
    ap.add_argument('--split', required=True)
    ap.add_argument('--repo', required=True, help='auto_grasp.py 가 있는 폴더 (저장소의 robot/)')
    ap.add_argument('--model', required=True)
    ap.add_argument('--sets', default='test')
    ap.add_argument('--pose', default='p0')
    ap.add_argument('--out', default='plan')
    ap.add_argument('--save', type=int, default=24, help='표시 사진 저장 개수')
    args = ap.parse_args()
    sys.path.insert(0, args.repo)
    import auto_grasp as ag
    ag.DETECTOR = ag.YoloDetector(args.model)
    ag.NAME_MAP.update(NAME_MAP)
    table = ag.load_table()
    split = json.load(open(args.split))
    scenes = [s for k in args.sets.split(',') for s in (split[k] if k in split else [])]
    os.makedirs(args.out, exist_ok=True)
    c = Counter()
    widths = []
    rows = []
    saved = 0
    for sc in sorted(scenes):
        for jp in sorted(glob.glob(os.path.join(args.raw, sc, f'*_{args.pose}_*.jpg'))):
            img = cv2.imread(jp)
            h, w = img.shape[:2]
            base = int(re.search(r'_b(\d+)', jp).group(1))
            gt_all = read_gt(jp[:-4] + '.txt', w, h)
            row = {'file': os.path.relpath(jp, args.raw)}
            objs = ag.find_objects(img)
            o, plan = ag.choose_plan(objs, base, table) if objs else (None, None)
            c['img'] += 1
            if o is None:
                c['none'] += 1
                row['yolo'] = None
                rows.append(row)
                continue
            x, y, bw, bh = o['bbox']
            bb = (x, y, x + bw, y + bh)
            best = max(((iou(bb, g), gc) for gc, g in gt_all), key=lambda t: t[0], default=(0, -1))
            real = best[0] >= 0.5
            c['pick'] += 1
            c['pick_real'] += real
            c['cls_ok'] += real and 0 <= best[1] < len(NAMES3) and NAMES3[best[1]] == o.get('name')
            c['shape_' + str(o.get('shape'))] += 1
            if plan['skip'] is None:
                c['grasp_' + str(plan['mode'])] += 1
            else:
                # 지금 plan_grasp 가 건너뛰는 이유는 두 가지뿐 (12/12 부터 폭으로는 건너뛰지 않음)
                c['skip_' + ('neighbor' if '옆 물체' in plan['skip'] else 'reach' if plan['skip'].startswith('거리')
                             else 'other')] += 1
            # 폭 비교: 라벨 상자(가장 많이 겹치는 것) 짧은 변 → cm
            g = max(gt_all, key=lambda t: inter(bb, t[1]))[1] if gt_all else None
            if g is not None and real and plan['skip'] is None:
                gw = min(g[2] - g[0], g[3] - g[1]) / ag.px_per_cm(plan['r'])
                widths.append((plan['width_cm'], round(gw, 1)))
            row['yolo'] = {k: plan.get(k) for k in ('base', 'r', 'wrist', 'mode', 'width_cm', 'open', 'close', 'skip', 'cls', 'shape')}
            row['yolo']['real'] = bool(real)
            rows.append(row)
            if saved < args.save:
                cv2.imwrite(os.path.join(args.out, os.path.basename(jp)), ag.draw_plan(img, o, plan))
                saved += 1
    json.dump({'stats': dict(c), 'widths': widths, 'rows': rows},
              open(os.path.join(args.out, 'plans.json'), 'w'), ensure_ascii=False, indent=1)
    print(f'== yolo: 사진 {c["img"]}, 물체 없음 {c["none"]}, 고름 {c["pick"]} (진짜 {c["pick_real"]}, 종류 맞음 {c["cls_ok"]})')
    print('   계획: ' + ', '.join(f'{k} {v}' for k, v in sorted(c.items()) if k.startswith(('grasp_', 'skip_'))))
    print('   윤곽: ' + ', '.join(f'{k[6:]} {v}' for k, v in sorted(c.items()) if k.startswith('shape_')))
    if widths:
        under = sum(a < 0.7 * b for a, b in widths)
        print(f'   잡는 계획 {len(widths)}개 중 잰 폭이 라벨 폭의 70% 미만(물체 일부만 봄): {under}')


if __name__ == '__main__':
    main()
