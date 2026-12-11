#!/usr/bin/env python3
"""
닿을 때까지 내려가서 잡기

  python3 grasp.py BASE R WRIST            # 예: python3 grasp.py 123 15 58
  python3 grasp.py 123 15 58 --no-grip     # 닿는 곳까지만 내려가고 잡지 않음 (시험용)
  python3 grasp.py 63 13 90 --from-top     # 높이를 모르는 물체: 8cm부터 닿는지 확인하며 내려감 (수직 고정 안 함)
  python3 grasp.py 63 13 90 --safe         # 8cm부터 닿는지 확인하며 내려가다가, 수직 고정 높이부터는 수직으로
  python3 grasp.py 121 12.5 121 --open 120 # 덜 벌리고 내려감 (옆에 다른 물체가 있을 때)

순서: 물체 위 (r, 8cm)로 이동 → 그리퍼 열기
     → 그리퍼를 책상에 수직(±8도)으로 고정할 수 있는 높이로 이동 (두 손가락이 같은 높이로 닿게)
     → 방향을 유지한 채 0.5cm씩 내려가며 실제 각도로 막힘 확인 → 닫기 → 들어올리기
  수직으로 잡을 수 있는 거리는 약 10~16cm.
  그 밖(약 7~10cm, 16~24cm)은 손가락이 좌우로 닫힐 때(손목 90 근처)만 기울여서 잡음:
    기울기는 로봇 앞뒤로만 생기므로, 손가락이 좌우로 닫히면 두 손가락이 같은 높이로 닿음
    (손가락이 앞뒤로 닫히면 한 손가락만 먼저 닿아 물체를 밀어냄 = 11/27 USB 실패 원인)
  python3 grasp.py 60 20 90 --safe         # 20cm: 손목 90이라 기울여서 잡음
  python3 grasp.py 60 20 135               # 손목 135: 두 손가락 높이 차가 커서 멈추고 알려줌 (--allow-tilt 로 무시)

다른 코드에서 불러 쓰기 (auto_grasp.py):
  from grasp import grasp, release
  res = grasp(arm, base, r, wrist, close=120, safe=True)   # dict: contact_z, grip_z, grip_real, a4 ...
"""
import argparse
import json
import math
import os
import time

from arm_ik import descent_plan, fk, ik, ik_fixed, vertical_angle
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
GAP_CM = 6.0          # 최대로 벌렸을 때 손가락 간격 (기울여 잡을 때 손가락 높이 차 계산용, 실측 필요)
LIFT_Z = 8.0
APPROACH_ABOVE = 1.5  # 물체 높이를 알면 윗면보다 이만큼 위까지는 한 번에 내려감 (그 아래만 0.5cm씩 확인)


class Unreachable(Exception):
    pass


LATERAL_CM = 1.0      # 그리퍼 끝이 계산보다 항상 오른쪽으로 약 1cm 감 (12/11 색종이 3곳을 눈으로 맞출 때 모두 왼쪽 1~2cm 보정)
                      # → 1번을 왼쪽(+)으로 이만큼 더 돌림. 각도로는 거리마다 다름 (27.5cm 2.1도, 15cm 3.8도)


def lateral_deg(r):
    """좌우 보정 LATERAL_CM 을 거리 r 에서의 1번 각도로."""
    return math.degrees(LATERAL_CM / max(r, 5.0))


def move(arm, base, r, z, wrist, grip, ms, a4=None):
    """a4를 주면 그리퍼 방향을 그 각도로 고정, 없으면 수직에 가장 가까운 각도."""
    if a4 is None:
        res = ik(r, z)
        js = res[0] if res else None
    else:
        js = ik_fixed(r, z, a4)
    if js is None:
        raise Unreachable(f'닿을 수 없는 위치 r={r} z={z} a4={a4}')
    cmd = arm.write6([base + lateral_deg(r), *js, wrist, grip], ms)
    time.sleep(ms / 1000 + 0.35)
    return cmd, arm.read6()


def lift_by_block(cmd, real):
    """실제 각도로 계산한 그리퍼 끝 높이 - 명령 높이 (cm).
    물체에 막히면 팔이 덜 내려가서 +, 팔이 무게로 처지면 - (처짐은 닿음이 아님)."""
    rj = [c if r is None else r for c, r in zip(cmd[1:4], real[1:4])]
    return fk(*rj)[1] - fk(*cmd[1:4])[1]


def hover_z(r, want=HOVER_Z):
    """r에서 팔이 닿는 가장 높은 높이 (want 이하). 약 12.5cm보다 가까우면 8cm까지 못 올라감
    (r=10이면 약 3cm = 책상 위 7cm). 이전 코드는 항상 8cm로 가려다 가까운 물체에서 바로 멈췄음."""
    z = want
    while z >= MIN_Z:
        if ik(r, z):
            return z
        z -= 0.5
    raise Unreachable(f'거리 {r}cm: 팔이 닿지 않음')


def plan_descent(r, wrist=90, gap_cm=GAP_CM):
    """내려가는 방법 (arm_ik.descent_plan): mode vertical / tilt / tilt_var / None."""
    return descent_plan(r, DESCEND_TOPS, MIN_Z, wrist, gap_cm)


def plan_vertical(r):
    """수직 고정으로 내려갈 수 있으면 (그리퍼 방향, 시작 높이), 아니면 (None, None)."""
    for t in DESCEND_TOPS:
        a4 = vertical_angle(r, t, MIN_Z)
        if a4 is not None:
            return a4, t
    return None, None


def grasp(arm, b, r, w, close=GRIP_CLOSE, grip=True, allow_tilt=False, from_top=False, safe=False,
          open_angle=GRIP_OPEN, gap_cm=GAP_CM, known_top=None, log=print):
    """물체 위로 가서 닿을 때까지 내려간 뒤 잡고 들어올림.

    from_top: 8cm부터 닿는지 확인하며 내려가고, 그리퍼는 높이마다 수직에 가장 가까운 각도 (11/30 과자 상자)
    safe:     8cm부터 닿는지 확인하며 내려가다가, 수직 고정이 되는 높이부터는 수직으로 (높이 모르는 물체 + 납작한 물체 둘 다)
    둘 다 아니면: 수직 고정 시작 높이까지 한 번에 내려간 뒤 확인 (11/27 방식)
    open_angle: 내려갈 때 그리퍼 각도 (작을수록 넓게 벌어짐, 10이 최대). 옆에 물체가 있으면 덜 벌림
    gap_cm: open_angle일 때 손가락 간격. 기울여 잡을 때 두 손가락 높이 차 계산에 씀
    known_top: 물체 윗면 높이(모델 기준 cm)를 알면 그 1.5cm 위까지 한 번에 내려감 (0.5cm씩 확인하는 단계를 줄여 약 8초 단축)
    """
    floor = MIN_Z
    if from_top:
        a4, top, mode = None, None, 'from_top'
    else:
        p = plan_descent(r, w, gap_cm)
        if p['mode'] is None and not allow_tilt:
            raise Unreachable(f'거리 {r}cm 손목 {w}: {p["why"]}. 물체를 옮기거나 --allow-tilt')
        a4, top, mode = p['a4'], p['top'], p['mode'] or 'forced_tilt'
        floor = p['floor'] if p['floor'] is not None else MIN_Z
        if mode in ('tilt', 'tilt_var'):
            log(f'수직이 안 되는 거리 → 손가락이 좌우로 닫히는 방향으로 기울여 잡음 '
                f'(최대 {p["tilt"]}도, 두 손가락 높이 차 {p["dz"]}cm)')
        if floor > MIN_Z:
            log(f'이 거리에서는 모델 높이 {floor}cm까지만 내려갈 수 있음 (책상 약 -4cm)')
    hz = hover_z(r)
    log(f'물체 위 {hz}cm로 이동' + ('' if hz == HOVER_Z else f' (가까워서 {HOVER_Z}cm까지 못 올라감)'))
    move(arm, b, r, hz, w, open_angle, 1500)
    z = hz
    probe = from_top or safe or a4 is None      # 위에서부터 닿는지 확인하며 내려가는 구간이 있는지
    if from_top:
        log(f'{hz}cm부터 닿는지 확인하며 내려감 (그리퍼 방향은 수직에 가장 가깝게)')
    elif a4 is None:
        log('높이마다 수직에 가장 가까운 각도로 내려감' if mode == 'tilt_var' else '경고: 그리퍼가 기울어진 채 내려감')
    elif not safe:
        log(f'그리퍼 방향 {a4}도로 고정, 높이 {top}cm에서 내려가기 시작')
        move(arm, b, r, top, w, open_angle, 1500, a4)
        z = top
    else:
        log(f'{hz}cm부터 닿는지 확인하며 내려가다가 {top}cm부터 그리퍼 {a4}도로 고정')

    contact, hits, fixed = None, 0, (a4 is not None and not probe)
    if known_top is not None and probe:
        z0 = max(floor, min(z, round((known_top + APPROACH_ABOVE) * 2) / 2))
        if z0 < z:
            fixed = a4 is not None and z0 <= top
            move(arm, b, r, z0, w, open_angle, 1000, a4 if fixed else None)
            log(f'물체 높이를 알아서 {z0}cm까지 한 번에 내려감')
            z = z0
    while z - STEP_Z >= floor:
        z -= STEP_Z
        if not fixed and a4 is not None and z <= top:
            fixed = True                        # 여기서부터 수직 고정
        cmd, real = move(arm, b, r, z, w, open_angle, 300, a4 if fixed else None)
        dz = lift_by_block(cmd, real)
        hits = hits + 1 if dz >= CONTACT_DZ else 0
        log(f'  z={z:5.1f}  cmd={cmd[1:4]} real={real[1:4]}  떠있음={dz:+.1f}cm')
        if hits >= 2:                           # 두 단계 연속이어야 닿음 (각도 읽기 1도 오차 무시)
            contact = z + STEP_Z                # 처음 막힌 높이
            break
    grip_a4 = a4 if fixed else None
    if contact is None:
        # 최저 높이까지 왔으면 책상에 닿은 것으로 보고 그 자리에서 잡음
        log(f'최저 높이 {floor}cm 도달 → 그 자리에서 잡음')
        grip_z = z
    else:
        log(f'닿음: 모델 높이 {contact:.1f}cm')
        grip_z = contact + BACKOFF_Z            # 닿은 높이보다 조금 위
        move(arm, b, r, grip_z, w, open_angle, 300, grip_a4)

    res = {'base': b, 'r': r, 'wrist': w, 'mode': mode, 'open': open_angle, 'close': close, 'contact_z': contact, 'grip_z': grip_z,
           'a4': grip_a4, 'grip_real': None, 'lifted': None}
    if not grip:
        log('잡지 않고 멈춤 (--no-grip)')
        return res
    cmd, real = move(arm, b, r, grip_z, w, close, 1500, grip_a4)
    res['grip_real'] = real[5]
    log(f'닫기: 그리퍼 cmd={cmd[5]} real={real[5]}')
    cmd, real = move(arm, b, r, hover_z(r, LIFT_Z), w, close, 1500)
    res['lifted'] = cmd
    log(f'들어올림: real={real}')
    os.makedirs(os.path.join(HERE, 'results'), exist_ok=True)
    with open(os.path.join(HERE, 'results', 'step_state.json'), 'w') as f:
        json.dump(cmd, f)
    with open(os.path.join(HERE, 'results', 'grasp_log.jsonl'), 'a') as f:
        f.write(json.dumps({'time': time.time(), 'base': b, 'r': r, 'wrist': w,
                            'contact_z': contact, 'grip_z': grip_z}) + '\n')
    return res


def release(arm, res, log=print):
    """grasp()로 잡은 물체를 잡았던 자리에 내려놓고 8cm로 올라옴."""
    b, r, w = res['base'], res['r'], res['wrist']
    z = res['grip_z'] + 1.0                     # 잡은 높이보다 조금 위에서 놓음
    log(f'내려놓기: 높이 {z:.1f}cm')
    move(arm, b, r, hover_z(r), w, res['close'], 1500)
    move(arm, b, r, z, w, res['close'], 1500, res['a4'])
    opening = res.get('open', GRIP_OPEN)       # 잡을 때 벌렸던 만큼만 벌림 (옆 물체 보호)
    move(arm, b, r, z, w, opening, 800, res['a4'])
    move(arm, b, r, hover_z(r), w, opening, 1200)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('base', type=int)
    ap.add_argument('r', type=float, help='로봇 중심에서 물체 중심까지 거리 (cm)')
    ap.add_argument('wrist', type=int, help='5번 손목 각도')
    ap.add_argument('--no-grip', action='store_true')
    ap.add_argument('--allow-tilt', action='store_true', help='수직이 안 되는 거리에서도 기울여서 시도')
    ap.add_argument('--from-top', action='store_true', help='높이를 모르는 물체: 8cm부터 닿는지 확인하며 내려감 (수직 고정 안 함)')
    ap.add_argument('--safe', action='store_true', help='8cm부터 닿는지 확인하며 내려가다가 수직 고정 높이부터 수직으로')
    ap.add_argument('--close', type=int, default=GRIP_CLOSE, help='그리퍼 닫는 각도 (작은 물체는 160 이상)')
    ap.add_argument('--open', type=int, default=GRIP_OPEN, help='내려갈 때 그리퍼 각도 (10=최대로 벌림, 클수록 덜 벌림)')
    args = ap.parse_args()

    if not (args.from_top or args.allow_tilt):
        p = plan_descent(args.r, args.wrist)
        if p['mode'] is None:
            raise SystemExit(f'거리 {args.r}cm 손목 {args.wrist}: {p["why"]}. 물체를 옮기거나 --allow-tilt')
        print(f"내려가는 방법: {p['mode']} (기울기 {p['tilt']}도, 손가락 높이 차 {p['dz']}cm, 최저 {p['floor']}cm)")
    arm = Arm()
    try:
        grasp(arm, args.base, args.r, args.wrist, args.close, grip=not args.no_grip,
              allow_tilt=args.allow_tilt, from_top=args.from_top, safe=args.safe, open_angle=args.open)
    except Unreachable as e:
        raise SystemExit(str(e))


if __name__ == '__main__':
    main()
