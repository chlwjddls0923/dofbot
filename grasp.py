#!/usr/bin/env python3
"""
닿을 때까지 내려가서 잡기

  python3 grasp.py BASE R WRIST            # 예: python3 grasp.py 123 15 58
  python3 grasp.py 123 15 58 --no-grip     # 닿는 곳까지만 내려가고 잡지 않음 (시험용)

순서: 물체 위 (r, 8cm)로 이동 → 그리퍼 열기
     → 그리퍼를 책상에 수직(±8도)으로 고정할 수 있는 높이로 이동 (두 손가락이 같은 높이로 닿게)
     → 방향을 유지한 채 0.5cm씩 내려가며 실제 각도로 막힘 확인 → 닫기 → 들어올리기
  수직으로 잡을 수 있는 거리는 약 9~16cm. 더 멀면 멈추고 알려줌 (--allow-tilt 로 무시 가능)
"""
import argparse
import json
import os
import time

from arm_ik import fk, ik, ik_fixed, vertical_angle
from capture_sweep import Arm

HERE = os.path.dirname(os.path.abspath(__file__))
HOVER_Z = 8.0
STEP_Z = 0.5          # 한 번에 내려가는 높이 (cm)
MIN_Z = -5.0          # 모델 기준 이보다 낮게는 안 내려감 (모델에서 책상은 약 -4cm)
DESCEND_TOPS = (2.0, 1.0, 0.0, -1.0)   # 수직 내려가기를 시작할 높이 후보 (높은 것부터)
CONTACT_DZ = 0.5      # 실제 각도로 계산한 높이가 명령보다 이만큼 이상 높으면 물체/책상에 막힌 것
BACKOFF_Z = 0.3       # 닿은 뒤 이만큼 올리고 잡음
GRIP_OPEN = 10
GRIP_CLOSE = 120
LIFT_Z = 8.0


def move(arm, base, r, z, wrist, grip, ms, a4=None):
    """a4를 주면 그리퍼 방향을 그 각도로 고정, 없으면 수직에 가장 가까운 각도."""
    if a4 is None:
        res = ik(r, z)
        js = res[0] if res else None
    else:
        js = ik_fixed(r, z, a4)
    if js is None:
        raise SystemExit(f'닿을 수 없는 위치 r={r} z={z} a4={a4}')
    cmd = arm.write6([base, *js, wrist, grip], ms)
    time.sleep(ms / 1000 + 0.35)
    return cmd, arm.read6()


def lift_by_block(cmd, real):
    """실제 각도로 계산한 그리퍼 끝 높이 - 명령 높이 (cm).
    물체에 막히면 팔이 덜 내려가서 +, 팔이 무게로 처지면 - (처짐은 닿음이 아님)."""
    rj = [c if r is None else r for c, r in zip(cmd[1:4], real[1:4])]
    return fk(*rj)[1] - fk(*cmd[1:4])[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('base', type=int)
    ap.add_argument('r', type=float, help='로봇 중심에서 물체 중심까지 거리 (cm)')
    ap.add_argument('wrist', type=int, help='5번 손목 각도')
    ap.add_argument('--no-grip', action='store_true')
    ap.add_argument('--allow-tilt', action='store_true', help='수직이 안 되는 거리에서도 기울여서 시도')
    ap.add_argument('--close', type=int, default=GRIP_CLOSE, help='그리퍼 닫는 각도 (작은 물체는 160 이상)')
    args = ap.parse_args()

    b, r, w = args.base, args.r, args.wrist
    a4, top = None, None
    for t in DESCEND_TOPS:
        a4 = vertical_angle(r, t, MIN_Z)
        if a4 is not None:
            top = t
            break
    if a4 is None and not args.allow_tilt:
        raise SystemExit(f'거리 {r}cm에서는 그리퍼를 수직으로 내릴 수 없음 (약 9~16cm만 가능). '
                         '물체를 로봇 가까이 옮기거나 --allow-tilt')
    arm = Arm()
    print(f'물체 위 {HOVER_Z}cm로 이동')
    move(arm, b, r, HOVER_Z, w, GRIP_OPEN, 1500)
    if a4 is not None:
        print(f'그리퍼 방향 {a4}도로 고정, 높이 {top}cm에서 내려가기 시작')
        move(arm, b, r, top, w, GRIP_OPEN, 1500, a4)
        z = top
    else:
        print('경고: 그리퍼가 기울어진 채 내려감')
        z = HOVER_Z

    contact, hits = None, 0
    while z - STEP_Z >= MIN_Z:
        z -= STEP_Z
        cmd, real = move(arm, b, r, z, w, GRIP_OPEN, 300, a4)
        dz = lift_by_block(cmd, real)
        hits = hits + 1 if dz >= CONTACT_DZ else 0
        print(f'  z={z:5.1f}  cmd={cmd[1:4]} real={real[1:4]}  떠있음={dz:+.1f}cm')
        if hits >= 2:                      # 두 단계 연속이어야 닿음 (각도 읽기 1도 오차 무시)
            contact = z + STEP_Z           # 처음 막힌 높이
            break
    if contact is None:
        # 최저 높이까지 왔으면 책상에 닿은 것으로 보고 그 자리에서 잡음
        print(f'최저 높이 {MIN_Z}cm 도달 → 그 자리에서 잡음')
        grip_z = z
    else:
        print(f'닿음: 모델 높이 {contact:.1f}cm')
        grip_z = contact + BACKOFF_Z            # 닿은 높이보다 조금 위
        move(arm, b, r, grip_z, w, GRIP_OPEN, 300, a4)

    if args.no_grip:
        print('잡지 않고 멈춤 (--no-grip)')
        return
    cmd, real = move(arm, b, r, grip_z, w, args.close, 1500, a4)
    print(f'닫기: 그리퍼 cmd={cmd[5]} real={real[5]}')
    cmd, real = move(arm, b, r, LIFT_Z, w, args.close, 1500)
    print(f'들어올림: real={real}')
    with open(os.path.join(HERE, 'results', 'step_state.json'), 'w') as f:
        json.dump(cmd, f)
    with open(os.path.join(HERE, 'results', 'grasp_log.jsonl'), 'a') as f:
        f.write(json.dumps({'time': time.time(), 'base': b, 'r': r, 'wrist': w,
                            'contact_z': contact, 'grip_z': grip_z}) + '\n')


if __name__ == '__main__':
    main()
