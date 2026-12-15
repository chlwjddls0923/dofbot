#!/home/pi/choi/.venv-yolo11/bin/python
"""
책상 높이 실측 (12/13 사용자 제안: "그리퍼가 책상에 닿아있을 때 모터 각도를 실측해서 그 범위를 안 넘어가게").
빈 책상 여러 곳에서 0.2cm씩 내려가다 닿으면 바로 멈추고 올라옴. 닿았을 때 실제 관절 각도로 계산한 손가락 끝 높이 = 책상 높이.
  ssh dofbot /home/pi/choi/dofbot_task2/tools/probe_table.py              # 1번 90, 거리 10~22cm
  ssh dofbot /home/pi/choi/dofbot_task2/tools/probe_table.py --r 12 16 --bases 60 90
결과는 results/table_probe_*.json 에만 씀 (table_floor.json 은 만들지 않음). 멈추기: ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py

기록용 (12/13 오전 방식, 최종 실행에는 안 씀):
  판을 눌러서 닿음을 재는 방식이라 몸통이 들려 1~1.6cm 낮게 재졌음 (results/table_probe_20261213_122523.json).
  12/13 오후부터 table_floor.json 은 사용자 자 실측 값이고, grasp.py 의 바닥 한계는 '판 + GRIP_CLEAR(0.3cm)' 임
  (예전 '책상 - FLOOR_MARGIN' 방식은 안 씀). 이 도구는 지금도 바닥 한계 MIN_Z(-5) 까지 판을 누르며 내려가니 다시 돌릴 때 주의.
"""
import argparse, os, sys, json, math, time
from datetime import datetime
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # tools/ 의 상위 = robot/ (예전: ~/choi/dofbot 복구용 폴더 고정)
sys.path.insert(0, HERE)
import grasp as G
import auto_grasp as ag
from run_wrist_task import obj_xy, default_model

R_LIST = (10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0)
B_LIST = (90,)        # 12/13 첫 측정: 1번 60/90/120 차이 0.15cm 이하 → 거리만 잼
START_Z = -0.5        # 여기까지는 한 번에. 처음 BIAS_N 단계는 허공이어야 함 (각도 읽기 치우침을 잼)
STEP = 0.2            # 지금 잡기는 0.5
BIAS_N = 4            # 처음 이만큼 단계의 떠있음 중앙값 = 각도 읽기 치우침 (보통 0~0.35, 1도)
HIT_DZ = 0.5          # 치우침을 뺀 떠있음이 이만큼 이상 두 번 연속이면 책상에 막힌 것
                      # (12/13 첫 측정은 0.4 이고 치우침을 첫 단계 하나로만 빼서, 1도 흔들림(0.2~0.3) 두 번에 '닿음' →
                      #  r 16 이 -2.33 으로 나왔으나 run1 에서는 같은 거리에서 -3.5 까지 내려갔음)
CLEAR_CM = 8.0        # 물체에서 이만큼 안의 자리는 건너뜀


def probe(arm, b, r, log):
    """막히기 전에는 '명령 높이 + 떠있음 - 치우침'(실제 끝 높이)이 명령을 따라 내려가고,
    책상에 막히면 그 값이 더 내려가지 않음 → 막힌 두 단계의 평균 = 책상 높이 (명령 기준).
    (같은 '조금씩 내려가며 lift_by_block 로 닿음 판정'이 grasp.grasp(CONTACT_DZ 0.5, 첫 단계 기준)와
     place_calib(STEP 0.5, CONTACT_DZ 0.4)에도 따로 있음. 여기는 STEP 0.2, 처음 BIAS_N 단계 중앙값을 치우침으로 빼고 HIT_DZ 0.5)"""
    p = G.plan_descent(r, 90, G.GAP_CM)
    if p['mode'] is None:
        return {'skip': p['why']}
    a4, top = p['a4'], p['top']
    floor = p['floor'] if p['floor'] is not None else G.MIN_Z
    G.move(arm, b, r, G.hover_z(r), 90, G.GRIP_OPEN, 1000)
    z = max(floor, START_Z)
    fixed = a4 is not None and z <= top
    G.move(arm, b, r, z, 90, G.GRIP_OPEN, 700, a4 if fixed else None)
    bias, hits, steps = None, 0, []
    while z - STEP >= floor - 1e-6:
        z = round(z - STEP, 2)
        if a4 is not None and z <= top:
            fixed = True
        cmd, real = G.move(arm, b, r, z, 90, G.GRIP_OPEN, 150, a4 if fixed else None)
        dz = G.lift_by_block(cmd, real)
        steps.append({'z': z, 'cmd': cmd[1:4], 'real': real[1:4], 'dz': round(dz, 2)})
        if len(steps) < BIAS_N:
            continue
        if bias is None:
            ds = sorted(s['dz'] for s in steps)
            bias = ds[len(ds) // 2] if len(ds) % 2 else (ds[len(ds) // 2 - 1] + ds[len(ds) // 2]) / 2
            if any(s['dz'] - bias >= HIT_DZ for s in steps):
                log(f'  처음 {BIAS_N}단계 안에서 이미 막힘 → 이 자리는 시작 높이를 올려 다시 재야 함')
                break
            continue
        hits = hits + 1 if dz - bias >= HIT_DZ else 0
        if hits >= 2:
            break
    up = min(z + 1.5, G.hover_z(r))
    G.move(arm, b, r, up, 90, G.GRIP_OPEN, 300, a4 if fixed and up <= top else None)
    G.move(arm, b, r, G.hover_z(r), 90, G.GRIP_OPEN, 600)
    out = {'mode': p['mode'], 'a4': a4, 'floor': floor, 'bias': None if bias is None else round(bias, 2), 'steps': steps}
    for s in steps:
        s['tip'] = round(s['z'] + s['dz'] - (bias or 0), 2)     # 실제 끝 높이 (치우침 뺌)
    if hits >= 2:
        out['table_z'] = round((steps[-1]['tip'] + steps[-2]['tip']) / 2, 2)
        out['pressed_cmd_z'] = steps[-1]['z']
        log(f'  책상 높이 {out["table_z"]:+.2f}cm (치우침 {bias:+.2f}, 가장 낮은 명령 {steps[-1]["z"]}, {p["mode"]})')
    else:
        out['table_z'] = None
        log(f'  바닥 한계 {floor}cm 까지 안 닿음 ({p["mode"]})')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--r', type=float, nargs='+', default=list(R_LIST))
    ap.add_argument('--bases', type=int, nargs='+', default=list(B_LIST))
    args = ap.parse_args()
    robot = ag.Robot()
    ag.DETECTOR = ag.YoloDetector(default_model())
    table = ag.load_table()
    objs = []
    for b in ag.SCAN_BASES:
        img = robot.look(b)
        for o in ag.find_objects(img):
            xy = obj_xy(o, b, table)
            objs.append((o['name'], round(xy[0], 1), round(xy[1], 1)))
    print('책상 위 물체:', objs if objs else '없음', flush=True)
    res = {'start': datetime.now().isoformat(), 'objects': objs, 'points': []}
    try:
        for r in args.r:
            for b in args.bases:
                xy = (r * math.cos(math.radians(b)), r * math.sin(math.radians(b)))
                near = [o for o in objs if math.dist(xy, o[1:]) < CLEAR_CM]
                print(f'[r {r} 1번 {b}]', flush=True)
                if near:
                    print(f'  건너뜀: 물체 가까움 {near}', flush=True)
                    res['points'].append({'r': r, 'base': b, 'skip': f'물체 가까움 {near}'})
                    continue
                pt = probe(robot.arm, b, r, lambda s: print(s, flush=True))
                res['points'].append({'r': r, 'base': b, **pt})
    finally:
        robot.look(90)
        out = os.path.join(HERE, 'results', datetime.now().strftime('table_probe_%Y%m%d_%H%M%S.json'))
        os.makedirs(os.path.dirname(out), exist_ok=True)     # results/ 는 git 밖이라 새로 받은 폴더엔 없음
        json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
        print('기록:', out, flush=True)
        ok = [p for p in res['points'] if p.get('table_z') is not None]
        for p in ok:
            print(f"  r {p['r']:4.1f}  1번 {p['base']:3d}  책상 {p['table_z']:+.2f}cm  ({p['mode']})", flush=True)


if __name__ == '__main__':
    main()
