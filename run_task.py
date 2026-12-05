#!/usr/bin/env python3
"""
시험 과제 전체: 상단 카메라로 물체 찾기·분류(YOLO) → 잡기 → 종류별 색종이에 놓기 → 반복

  python3 run_task.py --model ncnn_dofbot3/736x960_ncnn_model          # 보드 위 물체를 전부 치움
  python3 run_task.py --model ... --once                               # 하나만
  python3 run_task.py --model ... --plan-only                          # 잡지 않고 계획·예상 시간만
  python3 run_task.py --model ... --no-refine                          # 손목 카메라 마무리 정렬 없이 상단만

물체 하나마다:
  1) 상단 사진 → board.update (색종이로 좌표 다시 맞춤) → YOLO 검출 (색종이 위 = 이미 놓은 물체는 제외)
  2) 물체 영역에서 윤곽 → 최소 외접 사각형 → 로봇 좌표의 중심·짧은 변 방향·폭 (물체 높이로 시차 보정)
  3) 1번 각도·거리·손목·벌림 계산, 내려가는 방법 (수직 / 기울여서, arm_ik.descent_plan)
  4) (기본) 손목 카메라로 마무리: 1번을 물체로 돌려 관찰 → auto_grasp 계획으로 손목·폭·거리 보정
  5) grasp (물체 높이를 아니까 윗면 1.5cm 위까지 한 번에) → place (종류별 색종이)
  6) 다음 상단 사진에서 그 자리에 물체가 남아 있으면 실패 → 다시 시도 (최대 MAX_TRY)
단계별 시간을 출력하고, 물체 하나가 TIME_LIMIT 를 넘으면 경고.

objects.json (없으면 아래 OBJECTS 기본값): {"paper": {"height": 4.0, "close": 120}, ...}
  height: 물체 높이 cm (실측), close: 닫는 각도 (얇은 물체는 160 이상)
"""
import argparse
import json
import math
import os
import time

import cv2
import numpy as np

from arm_ik import descent_plan  # noqa: F401  (grasp.plan_descent 가 씀)
from auto_grasp import (CLOSE_NARROW, CLOSE_NORMAL, MAX_WIDTH_CM, MIN_MARGIN_CM, NARROW_CM, OPEN_MARGIN_CM,
                        TABLE_Z, choose_plan, detect_objects, grip_angle, grip_gap, load_table)
from board import Board, paper_corners_xy, xy_to_base_r
from grasp import plan_descent

HERE = os.path.dirname(os.path.abspath(__file__))
OBJECTS = {                      # 물체를 정하면 실측해서 objects.json 으로
    'paper':   {'height': 4.0, 'close': 120},
    'vinyl':   {'height': 3.0, 'close': 150},
    'plastic': {'height': 5.0, 'close': 120},
}
CONF = 0.25
WORK_R = (5.0, 26.0)             # 이 거리 밖 검출은 무시 (보드 밖)
PAPER_MARGIN = 1.0               # 색종이 가장자리에서 이만큼 안쪽까지는 "이미 놓은 물체"
FINGER_BAND = 1.0                # 옆 물체 확인 띠 (손가락 폭 ±cm)
FINGER_CM, NEIGHBOR_SAFE_CM = 0.8, 0.5
SAME_SPOT_CM = 2.0               # 다음 사진에서 이 거리 안에 같은 종류가 있으면 못 집은 것
MAX_TRY = 2
TIME_LIMIT = 60.0
MODE_RANK = {'vertical': 0, 'tilt': 1, 'tilt_var': 2}


def load_objects():
    p = os.path.join(HERE, 'objects.json')
    return {**OBJECTS, **json.load(open(p, encoding='utf-8'))} if os.path.exists(p) else OBJECTS


# ---------------- 검출 ----------------
class YoloDetector:
    def __init__(self, path, imgsz=(736, 960)):
        from ultralytics import YOLO
        self.m, self.imgsz = YOLO(path, task='detect'), imgsz

    def __call__(self, img):
        r = self.m.predict(img, imgsz=self.imgsz, conf=CONF, verbose=False)[0]
        return [(r.names[int(c)], float(p), tuple(map(float, b)))
                for b, c, p in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy())]


def object_rect(img, box):
    """검출 박스 안에서 물체 윤곽 → 최소 외접 사각형 ((cx, cy), (w, h), angle). 실패하면 박스 자체."""
    x1, y1, x2, y2 = box
    H, W = img.shape[:2]
    mx, my = 0.15 * (x2 - x1), 0.15 * (y2 - y1)
    a, b = int(max(0, x1 - mx)), int(max(0, y1 - my))
    c, d = int(min(W, x2 + mx)), int(min(H, y2 + my))
    crop = cv2.GaussianBlur(img[b:d, a:c], (5, 5), 0)
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    dd = lab - np.median(border, axis=0)                    # 박스 바깥 테두리 = 보드 색
    m = (np.sqrt((0.5 * dd[..., 0]) ** 2 + dd[..., 1] ** 2 + dd[..., 2] ** 2) > 28).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if cs:
        cmax = max(cs, key=cv2.contourArea)
        if cv2.contourArea(cmax) > 0.2 * (x2 - x1) * (y2 - y1):
            (cx, cy), wh, ang = cv2.minAreaRect(cmax)
            return (cx + a, cy + b), wh, ang
    return ((x1 + x2) / 2, (y1 + y2) / 2), (x2 - x1, y2 - y1), 0.0


def rect_in_robot(bd, rect, h):
    """화면 사각형 → 로봇 좌표: 중심 XY, 짧은 변 방향 ψ(도), 짧은·긴 변 길이 cm, 꼭짓점 XY."""
    (cx, cy), (w, hh), ang = rect
    t = math.radians(ang)
    ux, vx = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])   # 사각형의 w, h 방향
    c = np.array(bd.to_xy(cx, cy, h))
    pw = np.array(bd.to_xy(*(np.array([cx, cy]) + ux * w / 2), h)) - c
    ph = np.array(bd.to_xy(*(np.array([cx, cy]) + vx * hh / 2), h)) - c
    lw, lh = 2 * np.linalg.norm(pw), 2 * np.linalg.norm(ph)
    short_v = pw if lw <= lh else ph
    corners = [tuple(c + sx * pw + sy * ph) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return c, math.degrees(math.atan2(short_v[1], short_v[0])), min(lw, lh), max(lw, lh), corners


def clearance(c, psi, polys):
    """중심 c에서 ψ 방향 양쪽으로 손가락 띠(±FINGER_BAND) 안에서 가장 가까운 다른 물체까지 거리 (cm)."""
    u = np.array([math.cos(math.radians(psi)), math.sin(math.radians(psi))])
    n = np.array([-u[1], u[0]])
    out = []
    for sgn in (1, -1):
        dist = float('inf')
        for t in np.arange(0.2, 8.0, 0.2):
            for k in (-FINGER_BAND, 0, FINGER_BAND):
                q = c + sgn * t * u + k * n
                if any(cv2.pointPolygonTest(p, (float(q[0]), float(q[1])), False) >= 0 for p in polys):
                    dist = t
                    break
            if dist < float('inf'):
                break
        out.append(dist)
    return out


def plan_from_top(bd, img, dets, objects, bins):
    """상단 사진 검출 → 잡을 수 있는 계획들 (쉬운 것부터)."""
    paper_polys = []
    for p in bins.values():
        c = paper_corners_xy(p)
        cen = c.mean(axis=0)
        paper_polys.append(((c - cen) * (1 + 2 * PAPER_MARGIN / p['side']) + cen).astype(np.float32))
    cands = []
    for cls, conf, box in dets:
        if cls not in objects:
            continue
        h = objects[cls]['height']
        rect = object_rect(img, box)
        c, psi, short, long_, corners = rect_in_robot(bd, rect, h)
        base, r = xy_to_base_r(*c)
        if not (WORK_R[0] <= r <= WORK_R[1]) or not (30 <= base <= 150):
            continue
        if any(cv2.pointPolygonTest(pp, (float(c[0]), float(c[1])), False) >= 0 for pp in paper_polys):
            continue                                             # 색종이 위 = 이미 놓은 물체
        cands.append({'cls': cls, 'conf': conf, 'box': box, 'c': c, 'psi': psi, 'short': short, 'long': long_,
                      'poly': np.array(corners, np.float32), 'base': base, 'r': r, 'h': h})
    plans = []
    for o in cands:
        others = [q['poly'] for q in cands if q is not o]
        plans.append(make_plan(o, others, objects))
    plans.sort(key=lambda p: (p['skip'] is not None, MODE_RANK.get(p['mode'], 9), p['r']))
    return plans


def make_plan(o, others, objects):
    """로봇 좌표의 물체 하나 → 잡기 계획 (auto_grasp.plan_grasp 와 같은 규칙, 좌표만 로봇 기준)."""
    base, r = o['base'], o['r']
    ratio = o['long'] / max(o['short'], 0.1)
    psi = o['psi'] if ratio >= 1.1 else base + 90               # 둥근 물체: 손가락 좌우(손목 90)
    wrist = int(round((base - psi) % 180))                       # 손가락 방향 ψ → 손목 (손목 90 = 좌우로 닫힘)
    width = o['short']
    cl = clearance(o['c'], psi, others)
    room = 2 * (min(cl) - FINGER_CM - NEIGHBOR_SAFE_CM)
    gap = min(width + 2 * OPEN_MARGIN_CM, grip_gap(10), room)
    dp = plan_descent(r, wrist, gap)
    notes = []
    if dp['mode'] is None and o['long'] + 2 * MIN_MARGIN_CM <= grip_gap(10):
        psi2 = psi + 90
        w2 = int(round((base - psi2) % 180))
        cl2 = clearance(o['c'], psi2, others)
        room2 = 2 * (min(cl2) - FINGER_CM - NEIGHBOR_SAFE_CM)
        g2 = min(o['long'] + 2 * OPEN_MARGIN_CM, grip_gap(10), room2)
        dp2 = plan_descent(r, w2, g2)
        if dp2['mode'] is not None and room2 >= o['long'] + 2 * MIN_MARGIN_CM:
            notes.append(f'긴 변({o["long"]:.1f}cm)으로 잡음 (짧은 변은 기울기 때문에 안 됨)')
            psi, wrist, width, gap, dp, cl, room = psi2, w2, o['long'], g2, dp2, cl2, room2
    open_angle = max(10, min(170, grip_angle(gap)))
    close = objects[o['cls']].get('close', CLOSE_NARROW if width < NARROW_CM else CLOSE_NORMAL)
    close = max(close, min(170, open_angle + 20))
    skip = None
    if dp['mode'] is None:
        skip = dp['why']
    elif width > MAX_WIDTH_CM:
        skip = f'폭 {width:.1f}cm: 그리퍼보다 넓음'
    elif room < width + 2 * MIN_MARGIN_CM:
        skip = f'옆 물체와 너무 가까움 (여유 {min(cl):.1f}cm)'
    return {'cls': o['cls'], 'conf': round(o['conf'], 2), 'base': int(round(base)), 'r': round(r, 1),
            'wrist': wrist, 'mode': dp['mode'], 'tilt': dp['tilt'], 'open': open_angle, 'gap_cm': round(gap, 1),
            'close': close, 'width_cm': round(width, 1), 'height_cm': o['h'], 'xy': [round(float(v), 1) for v in o['c']],
            'clear_cm': [None if math.isinf(v) else round(v, 1) for v in cl], 'skip': skip, 'notes': notes}


def refine_with_wrist(robot, plan):
    """1번을 물체로 돌려 손목 카메라 관찰 → 화면 가운데 근처 물체로 손목·폭·거리 보정. 못 보면 그대로."""
    img = robot.look(plan['base'])
    o, wp = choose_plan(detect_objects(img), plan['base'], load_table(), plan['height_cm'])
    if o is None or wp is None or wp['skip'] or abs(o['cx'] - 320) > 80 or abs(wp['r'] - plan['r']) > 2.5:
        plan['notes'].append('손목 카메라 보정 안 함 (못 보거나 상단과 2.5cm 이상 다름)')
        return plan
    for k in ('base', 'r', 'wrist', 'mode', 'tilt', 'open', 'gap_cm', 'width_cm'):
        plan[k] = wp[k]
    plan['notes'].append('손목 카메라로 보정')
    return plan


# ---------------- 실행 ----------------
def run(top, detect, arm, bins, objects, robot=None, once=False, plan_only=False, log=print, clock=time.time):
    """robot: auto_grasp.Robot (손목 카메라 보정용, None 이면 상단만). 반환: 물체별 기록 리스트."""
    from grasp import Unreachable, grasp
    from place import place
    bd = Board(bins)
    records, failed_at, t_all = [], {}, clock()
    while True:
        t0 = clock()
        img = top()
        if not bd.update(img):
            log('색종이를 못 찾아 좌표 변환 실패 → 카메라·조명 확인 (board.py --image 로 점검)')
            break
        dets = detect(img)
        t_det = clock()
        plans = plan_from_top(bd, img, dets, objects, bins)
        # 직전 시도에서 못 집은 물체: 같은 자리 같은 종류가 또 보이면 시도 횟수 증가
        for p in plans:
            key = min(failed_at, key=lambda k: math.dist(k[1], p['xy']), default=None)
            p['try'] = failed_at[key] + 1 if key and key[0] == p['cls'] and math.dist(key[1], p['xy']) < SAME_SPOT_CM else 1
        todo = [p for p in plans if p['skip'] is None and p['try'] <= MAX_TRY]
        if not todo:
            for p in plans:
                log(f"  남은 물체 {p['cls']} ({p['xy']}): {p['skip'] or '시도 횟수 초과'}")
            log('잡을 물체 없음 → 끝')
            break
        p = todo[0]
        log(f"[{len(records) + 1}] {p['cls']} {p['conf']}  1번 {p['base']} 거리 {p['r']}cm 손목 {p['wrist']} "
            f"{p['mode']}  벌림 {p['open']}({p['gap_cm']}cm) 닫기 {p['close']}  (시도 {p['try']})")
        for n in p['notes']:
            log('  ' + n)
        if plan_only:
            records.append({'plan': p})
            break
        if robot is not None:
            p = refine_with_wrist(robot, p)
        t_plan = clock()
        try:
            res = grasp(arm, p['base'], p['r'], p['wrist'], p['close'], safe=True, open_angle=p['open'],
                        gap_cm=p['gap_cm'], known_top=TABLE_Z + p['height_cm'], log=lambda s: None)
        except Unreachable as e:
            log(f'  못 잡음: {e}')
            failed_at[(p['cls'], tuple(p['xy']))] = MAX_TRY
            continue
        t_grasp = clock()
        stall = res['grip_real'] is not None and p['close'] - res['grip_real'] >= 4
        place(arm, res, p['cls'], bins, log=lambda s: None)
        t_place = clock()
        failed_at[(p['cls'], tuple(p['xy']))] = p['try']
        rec = {'plan': p, 'stall': stall, 'sec': {'top+detect': round(t_det - t0, 1), 'plan': round(t_plan - t_det, 1),
                                                   'grasp': round(t_grasp - t_plan, 1), 'place': round(t_place - t_grasp, 1),
                                                   'total': round(t_place - t0, 1)}}
        records.append(rec)
        s = rec['sec']
        log(f"  시간: 찾기 {s['top+detect']}s, 계획 {s['plan']}s, 잡기 {s['grasp']}s, 놓기 {s['place']}s "
            f"= {s['total']}s" + ('  ⚠️ 1분 넘음' if s['total'] > TIME_LIMIT else ''))
        if once:
            break
    log(f'전체 {clock() - t_all:.1f}s, 옮긴 횟수 {len(records)}')
    return records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True, help='NCNN 폴더 (train/export_ncnn.py 결과) 또는 .pt')
    ap.add_argument('--top-dev', help='상단 카메라가 USB면 장치 번호')
    ap.add_argument('--once', action='store_true')
    ap.add_argument('--plan-only', action='store_true')
    ap.add_argument('--no-refine', action='store_true', help='손목 카메라 마무리 정렬 안 함')
    a = ap.parse_args()
    from capture_dataset import PARK, TopCamera
    from place import load_bins
    top = TopCamera(a.top_dev)
    det = YoloDetector(a.model)
    robot = None
    if a.no_refine:
        from capture_sweep import Arm
        arm = Arm()
    else:
        from auto_grasp import Robot
        robot = Robot()
        arm = robot.arm
    arm.write6(PARK, 2000)                                  # 첫 상단 사진: 팔을 접어서
    time.sleep(2.4)
    try:
        recs = run(top.read, det, arm, load_bins(), load_objects(), robot, a.once, a.plan_only)
    finally:
        top.close()
        if robot is not None:
            robot.close()
    os.makedirs(os.path.join(HERE, 'results'), exist_ok=True)
    with open(os.path.join(HERE, 'results', 'task_log.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'time': time.time(), 'records': recs}, ensure_ascii=False, default=str) + '\n')


if __name__ == '__main__':
    main()
