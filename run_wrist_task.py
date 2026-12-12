#!/usr/bin/env python3
"""
시험 과제 전체, 손목 카메라만 (상단 카메라 안 씀, 12/07 결정)
  둘러보기(YOLO) → 가장 가까운 물체 → 잡기 → 잡혔는지 확인 → 종류별 수거 위치(bins.json)에 놓기 → 반복

  python3 run_wrist_task.py --model train/ncnn_wrist_v4/480x640_ncnn_model             # 물체를 전부 치움
  python3 run_wrist_task.py --model ... --plan-only     # 처음 시험: 찾고 계획만 출력, 팔은 둘러보기만
  python3 run_wrist_task.py --model ... --once          # 하나만 옮기고 끝
  python3 run_wrist_task.py --model ... --force-cls paper   # 구겨진 종이는 그리퍼보다 넓게 재져도 눌러 잡기 시도

물체 하나마다 (auto_grasp.py 함수를 그대로 씀):
  1) 관찰 자세 [1번, 120, 0, 1]에서 1번 45~135도를 돌며 YOLO로 물체 찾기 (find_and_center)
     - 수거 위치 색종이 위(± BIN_MARGIN_CM)에 있는 물체 = 이미 놓은 물체 → 무시
     - 같은 자리에서 MAX_TRY 번 실패했거나 잡을 수 없다고 나온 물체 → 무시
  2) 가장 가까운 물체를 화면 가운데로 → 잡기 계획 (YOLO 상자 안 윤곽으로 손목 각도·폭, choose_plan)
  3) grasp → check_held (그리퍼 덜 닫힘 또는 팔을 돌려도 제자리)
  4) 잡혔으면 YOLO 종류의 수거 위치에 놓기 (place.py). 못 잡았으면 그리퍼 열고 다시 둘러보기
  두 번 연속 둘러봐도 잡을 물체가 없으면 끝. 단계별 시간을 출력하고 물체 하나가 TIME_LIMIT 를 넘으면 경고.
결과: results/wrist_task/run_날짜시간/ (둘러본 사진, 목표 표시 사진, 확인 사진, result.json)
      results/wrist_task_log.jsonl (실행마다 한 줄)
"""
import argparse
import json
import math
import os
import time
from datetime import datetime

import auto_grasp as ag
from auto_grasp import (FRAME_W, MAX_ATTEMPTS, PX_PER_DEG, SCAN_BASES, TABLE_Z, Episode, Robot, YoloDetector,
                        check_held, choose_plan, describe, draw_plan, find_and_center, find_objects, load_table,
                        plan_grasp, y_to_r)

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_TRY = MAX_ATTEMPTS        # 같은 자리 물체를 이만큼 실패하면 포기
SAME_SPOT_CM = 3.0            # 손목 카메라 거리 추정 오차를 생각해 상단 카메라(2cm)보다 넉넉히
BIN_MARGIN_CM = 2.0           # 색종이 가장자리 밖으로 이만큼까지도 '이미 놓은 물체'
MAX_ROUNDS = 20               # 무한 반복 방지 (물체 6개 x 실패 포함)
TIME_LIMIT = 60.0
# 모델 종류 이름 → 수거 위치(bins.json) 이름. 3종 모델(paper/vinyl/plastic)은 그대로, 7종 모델은 아래처럼 바꿈
TO_BIN = {'crumpled_paper': 'paper', 'juice_carton': 'paper', 'folded_vinyl': 'vinyl', 'orange_snack': 'vinyl',
          'yogurt_bottle': 'plastic', 'white_cup': 'plastic'}
SKIP_CLS = {'other', 'chocopie'}   # 잡지 않는 물체 (초코파이, 12/12 결정). 목표로 고르지 않지만 옆 물체로는 계속 따짐


def bin_of(name):
    return TO_BIN.get(name, name)


class TaskLog(Episode):
    def __init__(self):
        self.dir = os.path.join(HERE, 'results', 'wrist_task', datetime.now().strftime('run_%Y%m%d_%H%M%S'))
        os.makedirs(self.dir, exist_ok=True)
        self.data = {'start': time.time(), 'objects': []}

    def finish(self, outcome):
        self.data['outcome'] = outcome
        self.data['end'] = time.time()
        with open(os.path.join(self.dir, 'result.json'), 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1, default=str)
        with open(os.path.join(HERE, 'results', 'wrist_task_log.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'run': os.path.basename(self.dir), 'outcome': outcome,
                                'objects': self.data['objects']}, ensure_ascii=False, default=str) + '\n')


def obj_xy(o, base, table):
    """손목 사진 속 물체 → 로봇 좌표 XY (cm, 납작한 물체 기준 대략값). 1번 90 = 정면 = +y."""
    b = base - (o['cx'] - FRAME_W / 2) / PX_PER_DEG
    r = y_to_r(o['cy'], table)
    return r * math.cos(math.radians(b)), r * math.sin(math.radians(b))


def in_bin(xy, bins):
    for name, p in bins.items():
        cx, cy = p['r'] * math.cos(math.radians(p['base'])), p['r'] * math.sin(math.radians(p['base']))
        t = -math.radians(p.get('rot', 0))
        dx, dy = xy[0] - cx, xy[1] - cy
        u, v = dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)
        half = p['side'] / 2 + BIN_MARGIN_CM
        if abs(u) <= half and abs(v) <= half:
            return name
    return None


class Spots:
    """자리별 실패 기록: 같은 종류가 SAME_SPOT_CM 안에 있으면 같은 물체로 봄."""
    def __init__(self):
        self.items = []                       # {'cls', 'xy', 'n', 'h_hint'}

    def find(self, cls, xy):
        near = [s for s in self.items if s['cls'] == cls and math.dist(s['xy'], xy) < SAME_SPOT_CM]
        return min(near, key=lambda s: math.dist(s['xy'], xy)) if near else None

    def fail(self, cls, xy, n=1, h_hint=None):
        s = self.find(cls, xy)
        if s is None:
            s = {'cls': cls, 'xy': xy, 'n': 0, 'h_hint': 0.0}
            self.items.append(s)
        s['n'] += n
        s['xy'] = xy
        if h_hint is not None:
            s['h_hint'] = h_hint
        return s


def run(args):
    from grasp import Unreachable, grasp
    from place import load_bins, place
    ag.DETECTOR = YoloDetector(args.model, args.conf)
    bins = load_bins()
    table = load_table()
    force_cls = set(args.force_cls or [])
    missing = [n for n in ag.DETECTOR.names.values() if n not in SKIP_CLS and bin_of(n) not in bins]
    if missing:
        raise SystemExit(f'bins.json 에 수거 위치가 없는 종류: {missing}')
    spots = Spots()
    log = TaskLog()
    robot = Robot()
    moved, outcome, t_all, empty = 0, 'running', time.time(), 0

    def keep(o, base):
        if o.get('name') in SKIP_CLS:
            return False
        xy = obj_xy(o, base, table)
        if in_bin(xy, bins):
            return False
        s = spots.find(o.get('name'), xy)
        return s is None or s['n'] < MAX_TRY

    try:
        for k in range(1, MAX_ROUNDS + 1):
            t0 = time.time()
            print(f'[{k}] 둘러보기 (옮긴 물체 {moved}개)')
            found = find_and_center(robot, log, SCAN_BASES, k, keep)
            if found is None:
                empty += 1                                # 가운데로 맞추다 놓친 경우도 None → 한 번 더 둘러봄
                if empty >= 2:
                    outcome = 'done'
                    print('두 번 둘러봐도 잡을 물체 없음 → 끝')
                    break
                continue
            empty = 0
            base, obj, img = found
            seen = find_objects(img)
            objs = [o for o in seen if keep(o, base)]
            skipped = [o for o in seen if o.get('name') in SKIP_CLS and not in_bin(obj_xy(o, base, table), bins)]
            t_scan = time.time()
            xy0 = obj_xy(obj, base, table)
            s = spots.find(obj['name'], xy0)
            h_hint = s['h_hint'] if s else 0.0
            obj, plan = choose_plan(objs, base, table, h_hint, obstacles=skipped)
            if obj is None:
                print('  가운데로 맞춘 뒤 물체를 다시 못 찾음')
                continue
            cls = obj['name']
            xy = obj_xy(obj, base, table)
            if plan['skip'] and (cls in force_cls or bin_of(cls) in force_cls):
                others = [q for q in objs if q is not obj] + skipped
                plan = plan_grasp(obj, base, table, h_hint, True, others)
                plan['notes'].append(f'--force-cls {cls}: 넓거나 옆 물체와 가까워도 시도')
            log.save(f'try{k}_target.jpg', draw_plan(img, obj, plan))
            print(f"  {describe(obj)}")
            print(f"  계획: {cls} 1번 {plan['base']}, 거리 {plan['r']}cm, 손목 {plan['wrist']}, {plan['mode']}, "
                  f"벌림 {plan['open']}(약 {plan['gap_cm']}cm), 닫기 {plan['close']} (폭 약 {plan['width_cm']}cm)")
            for n in plan['notes']:
                print('  ' + n)
            rec = {'round': k, 'cls': cls, 'conf': obj['conf'], 'xy': [round(v, 1) for v in xy], 'plan': plan}
            log.data['objects'].append(rec)
            if args.plan_only:
                outcome = 'plan_only'
                print('  --plan-only: 잡지 않고 끝냄')
                break
            if plan['skip']:
                print('  잡지 않음: ' + plan['skip'])
                spots.fail(cls, xy, MAX_TRY)
                rec['result'] = 'skipped'
                continue
            t_plan = time.time()
            try:
                res = grasp(robot.arm, plan['base'], plan['r'], plan['wrist'], plan['close'], safe=True,
                            open_angle=plan['open'], gap_cm=plan['gap_cm'], log=lambda s: print('  ' + s))
            except Unreachable as e:
                print('  ' + str(e))
                spots.fail(cls, xy, MAX_TRY)
                rec['result'] = 'unreachable'
                robot.cur = None
                continue
            robot.cur = res['lifted']
            t_grasp = time.time()
            ok, why, chk = check_held(robot, res, log, k)
            t_check = time.time()
            rec.update({'grasp': res, 'check': chk})
            print(('  잡힘: ' if ok else '  못 잡음: ') + why)
            if not ok:
                q = list(robot.cur)
                q[5] = plan['open']                       # 옆 물체를 건드리지 않게 잡을 때만큼만 벌림
                robot.go(q, 800)
                hh = None
                if res['contact_z'] is not None and res['contact_z'] - TABLE_Z >= 2.0:
                    hh = res['contact_z'] - TABLE_Z
                    print(f'  책상보다 {hh:.1f}cm 위에서 닿음 → 다음엔 높은 물체로 보고 거리 계산')
                n = spots.fail(cls, xy, 1, hh)['n']
                rec['result'] = 'missed'
                print(f'  이 자리 실패 {n}/{MAX_TRY}')
                continue
            robot.cur = place(robot.arm, res, bin_of(cls), bins, log=lambda s: print('  ' + s))
            t_place = time.time()
            moved += 1
            sec = {'scan': round(t_scan - t0, 1), 'plan': round(t_plan - t_scan, 1), 'grasp': round(t_grasp - t_plan, 1),
                   'check': round(t_check - t_grasp, 1), 'place': round(t_place - t_check, 1), 'total': round(t_place - t0, 1)}
            rec.update({'result': 'placed', 'sec': sec})
            print(f"  {cls} 놓음. 시간: 찾기 {sec['scan']}s, 계획 {sec['plan']}s, 잡기 {sec['grasp']}s, "
                  f"확인 {sec['check']}s, 놓기 {sec['place']}s = {sec['total']}s"
                  + ('  ⚠️ 1분 넘음' if sec['total'] > TIME_LIMIT else ''))
            if args.once:
                outcome = 'once'
                break
        else:
            outcome = 'max_rounds'
            print(f'{MAX_ROUNDS}번 반복해서 멈춤')
    finally:
        robot.close()
        log.finish(outcome)
        left = [s for s in spots.items if s['n'] >= MAX_TRY]
        for s in left:
            print(f"  포기한 물체: {s['cls']} 대략 ({s['xy'][0]:.0f}, {s['xy'][1]:.0f})cm")
        print(f'결과: {outcome}, 옮긴 물체 {moved}개, 전체 {time.time() - t_all:.0f}s  기록: {log.dir}')


def main():
    ap = argparse.ArgumentParser(description='손목 카메라만으로 찾기 → 잡기 → 종류별로 놓기 반복')
    ap.add_argument('--model', required=True, help='YOLO 모델 (train/ncnn_wrist_v4/480x640_ncnn_model 또는 .pt)')
    ap.add_argument('--conf', type=float, default=ag.YOLO_CONF)
    ap.add_argument('--once', action='store_true', help='하나만 옮기고 끝')
    ap.add_argument('--plan-only', action='store_true', help='둘러보고 계획만 출력 (잡지 않음)')
    ap.add_argument('--force-cls', nargs='*', help='이 종류는 넓거나 옆 물체와 가까워도 잡기 시도 (예: paper)')
    run(ap.parse_args())


if __name__ == '__main__':
    main()
