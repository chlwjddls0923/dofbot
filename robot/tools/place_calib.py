#!/home/pi/choi/.venv-yolo11/bin/python
"""물건을 아는 자리에 내려놓고 관찰 자세에서 찍어, 사진으로 계산한 거리와 실제 거리를 비교 (역계산 보정용).

12/13 사용자 제안: "그리퍼를 벌리면 내가 물건을 끼워줄게. 팔이 바닥에 물건을 두고 그 위치를 역계산".
  1. 놓을 자리 바로 위(판 위 약 14cm)에서 그리퍼를 아래로 향하고 벌림 → 사람이 물건을 끼움
  2. 신호 파일(/tmp/rbtest/calib_go)이 생기면 쥐고, 그 자리에서 곧게 내려가 판 위 0.3cm 에서 놓음
     (--drop-h: 손끝에서 물건 바닥까지 cm. 누운 컵 가운데를 끼우면 2.5). 닿으면 그 자리에서 놓음
  3. 4cm 올라간 뒤 관찰 자세(같은 1번 각도)에서 찍고, 사진 계산 값(먼 쪽 변, 앞쪽 변, 무게중심, 계획)을 실제 거리와 비교
거리는 모두 모델 좌표 (잡을 때도 같은 모델로 가므로 팔이 덜 나가는 치우침은 저절로 상쇄)

쓰는 법: place_calib.py cup_tan:14:0:2.5 cup_tan:18:0:2.5 ...   (이름:거리:손목:손끝~바닥cm, 1번은 --base)
  신호 주기 (맥에서): ssh dofbot touch /tmp/rbtest/calib_go   (기다리는 중이면 /tmp/rbtest/calib_waiting 이 있음)
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import cv2
import numpy as np

import auto_grasp as ag
from grasp import close_grip, finger_drop, joints5, lift_by_block, move, table_floor
from run_wrist_task import EDGE_KEEP_PX, TASK1_NAME_MAP, default_model

GO = '/tmp/rbtest/calib_go'
WAITING = '/tmp/rbtest/calib_waiting'
LOAD_Z = 12.0          # 끼우는 높이 (모델 z, 판 위 약 14cm)
STEP = 0.5
CONTACT_DZ = 0.4
OUT = os.path.join(HERE, 'results', 'place_calib')


def say(t):
    print(t, flush=True)


def wait_go(timeout=900):
    if os.path.exists(GO):
        os.remove(GO)
    t0 = time.time()
    while not os.path.exists(GO):
        if time.time() - t0 > timeout:
            raise SystemExit('신호를 15분 동안 못 받음 → 끝냄')
        time.sleep(0.3)
    os.remove(GO)


def col_rows(mask, px):
    cols = mask[:, max(0, int(px) - 12):int(px) + 13]
    ys = np.nonzero(cols.any(axis=1))[0]
    return (int(ys.min()), int(ys.max())) if len(ys) else (None, None)


def analyze(img, base, r_known, table, tag, run_dir):
    objs = ag.find_objects(img, ag.NEAR_Y_CENTER)
    objs = [o for o in objs if abs(o['cx'] - ag.FRAME_W / 2) < EDGE_KEEP_PX or not ag.at_edge(o)]
    if not objs:
        return {'found': False}
    target = min(objs, key=lambda o: abs(o['cx'] - ag.FRAME_W / 2))
    obj, plan = ag.choose_plan(objs, base, table, first=target)
    mask = target['mask']
    top, bot = col_rows(mask, ag.FRAME_W / 2)
    ys, xs = np.nonzero(mask)
    cy = float(ys.mean()) if len(ys) else None
    out = {'found': True, 'name': target.get('name'), 'conf': round(float(target.get('conf', target.get('score', 0)) or 0), 2),
           'far_y': top, 'near_y': bot, 'cy': round(cy, 1) if cy is not None else None,
           'far_r': round(ag.y_to_r(top, table), 2) if top is not None else None,
           'near_r': round(ag.y_to_r(bot, table), 2) if bot is not None else None,
           'cy_r': round(ag.y_to_r(cy, table), 2) if cy is not None else None,
           'touches_bottom': bool(target.get('touches_bottom')),
           'known_y': round(float(ag.r_to_y(r_known, table)), 1)}
    if plan is not None:
        out.update({'plan_r': plan.get('r'), 'plan_wrist': plan.get('wrist'), 'plan_skip': plan.get('skip'),
                    'notes': plan.get('notes')})
    vis = ag.draw_plan(img, obj, plan) if obj is not None else img.copy()
    ky = int(round(out['known_y']))
    cv2.line(vis, (0, ky), (ag.FRAME_W - 1, ky), (0, 165, 255), 1)
    cv2.putText(vis, f'known r {r_known} (board level)', (10, max(15, ky - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1)
    cv2.imwrite(os.path.join(run_dir, f'{tag}_plan.jpg'), vis)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('trials', nargs='+', help='이름:거리:손목:손끝~바닥cm')
    ap.add_argument('--base', type=float, default=90.0)
    args = ap.parse_args()
    trials = []
    for t in args.trials:
        name, r, w, dh = t.split(':')
        trials.append((name, float(r), int(w), float(dh)))

    ag.DETECTOR = ag.YoloDetector(default_model())
    ag.NAME_MAP.update(TASK1_NAME_MAP)
    table = ag.load_table()
    run_dir = os.path.join(OUT, datetime.now().strftime('run_%Y%m%d_%H%M%S'))
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(os.path.dirname(GO), exist_ok=True)     # /tmp 는 재부팅 때 비워짐. 없으면 팔을 벌린 채 세운 뒤 WAITING 파일을 만들다 멈춤
    robot = ag.Robot()
    arm = robot.arm
    b = args.base
    results = []
    try:
        for i, (name, r, w, dh) in enumerate(trials, 1):
            tag = f'{i}_{name}_r{r:g}'
            move(arm, b, r, LOAD_Z, w, 10, 900)
            say(f'[{i}/{len(trials)}] {name}: 거리 {r}cm, 손목 {w} — 그리퍼 벌림. 물건을 끼우면 신호 주세요 (손끝~바닥 {dh}cm)')
            open(WAITING, 'w').close()                 # 기다리는 중 표시 (맥에서 확인용)
            wait_go()
            if os.path.exists(WAITING):
                os.remove(WAITING)
            q5 = joints5(b, r, LOAD_Z, w)
            _, stalled, g0, final, _ = close_grip(arm, q5, 150, log=say, settle_hold=5)
            g = g0 if g0 is not None else final
            say(f'  쥠: 걸림 {stalled}, 멈춘 뒤 {g0}, 명령 {final}')
            tf = table_floor(r)
            z_target = round(tf + dh + 0.3 + finger_drop(g), 2)    # 물건 바닥이 판 위 0.3cm
            contact, hits, base_dz = None, 0, None
            z = min(LOAD_Z, z_target + 2.0)            # 2cm 위까지는 한 번에, 그 아래는 0.5cm 씩 닿는지 보며
            move(arm, b, r, z, w, final, 700)
            # 닿음 판정은 grasp.grasp(CONTACT_DZ 0.5)·probe_table(STEP 0.2, 치우침 중앙값, HIT_DZ 0.5)과 따로 둔 같은 방식 (기준값만 다름)
            while z > z_target + 1e-6:
                prev, z = z, round(max(z - STEP, z_target), 2)
                cmd, real = move(arm, b, r, z, w, final, 250)
                dz = lift_by_block(cmd, real)
                if base_dz is None:
                    base_dz = max(0.0, dz)
                hits = hits + 1 if dz - base_dz >= CONTACT_DZ else 0
                say(f'    z={z:5.2f} 떠있음={dz:+.1f}')
                if hits >= 2:
                    contact = prev
                    break
            rel_z = contact if contact is not None else z
            if contact is not None:
                move(arm, b, r, contact, w, final, 300)
            arm.write6([*joints5(b, r, rel_z, w), max(10, g - 40)], 300)   # 살짝만 벌려 놓음 (물건을 치지 않게)
            time.sleep(0.6)
            say(f'  놓음: z {rel_z} (목표 {z_target}, 닿음 {contact})')
            move(arm, b, r, rel_z + 4.0, w, 10, 600)
            img = robot.look(b, 900)
            cv2.imwrite(os.path.join(run_dir, f'{tag}_raw.jpg'), img)
            res = analyze(img, b, r, table, tag, run_dir)
            rec = {'trial': i, 'name': name, 'base': b, 'r_known': r, 'wrist': w, 'drop_h': dh, 'grip': g,
                   'release_z': rel_z, 'contact': contact, **res}
            results.append(rec)
            with open(os.path.join(run_dir, 'calib.jsonl'), 'a') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            if res.get('found'):
                say(f"  결과: 실제 {r} | 계획 {res.get('plan_r')} (손목 {res.get('plan_wrist')}) | 먼 쪽 변 y{res['far_y']}→{res['far_r']}"
                    f" | 앞쪽 변 y{res['near_y']}→{res['near_r']}{' (화면 아래 잘림)' if res['touches_bottom'] else ''}"
                    f" | 무게중심 y{res['cy']}→{res['cy_r']} | 실제 자리 y{res['known_y']}")
            else:
                say('  결과: 사진에서 물체를 못 찾음')
        say(f'끝. 기록: {run_dir}')
    finally:
        robot.close()


if __name__ == '__main__':
    main()
