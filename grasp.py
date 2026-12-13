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

from arm_ik import descent_plan, fk, ik, ik_fixed, lowest_reach, vertical_angle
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
SETTLE_S = 0.15       # 명령 시간 뒤 더 기다리는 시간 (12/11 0.35 → 0.15, 사용자 "모든 모터 속도 올려서 1개 1분 안")
PROBE_START_Z = 4.0   # 물체 높이를 모를 때 여기(책상 위 약 8cm)까지는 한 번에 내려가고 그 아래만 0.5cm씩 확인 (12/11 8cm부터 21단계 → 13단계)
TILT_DZ_MAX = 1.5     # 기울여 잡을 때(16cm 밖) 두 손가락 끝 높이 차 허용. 16cm 안은 수직이라 항상 수평
                      # 12/11: 0.6 → 0.2(사용자 "수평 아님") → 1.5(사용자 "16cm 넘으면 수평 아니어도 중간을 잡게")
                      # 12/12: 1.5 → 4.0 (사용자 "허용치 올려". 시험장 물건 방향을 정할 수 없음. 24cm 대각선 병이 3.6cm.
                      #   최대 45도 x 6cm 벌림이면 4.2cm 라 사실상 거의 다 시도)
                      # 12/12: 4.0 → 1.5 되돌림. 페트병 3.4cm·비닐 3.95cm 둘 다 손가락이 계획보다 앞에 떨어져 실패
                      #   (사용자 결정: 넘는 물체는 다시 시도하지 않고 건너뜀. 다음 단계로 끌어오기 동작 검토)
ROLL_DZ_MAX = 3.0     # 옆으로 누운 병(둥근 단면)을 기울여 잡을 때 두 손가락 높이 차 허용 (약 21cm, 기울기 30도까지)
                      # 병은 둥글어서 기운 채로 잡아도 됨: 낮은 손가락은 로봇 쪽 아래, 높은 손가락은 먼 쪽 위를 눌러 지름을 가로질러 쥠.
                      # 다만 기울면 두 손가락의 앞뒤 간격이 줄어 (6cm x cos 기울기) 30도를 넘으면 지름 4.5cm 병이 안 들어감.
                      # (12/12 4.0 일 때 실패한 2번은 높이 차보다 거리 계산이 4cm 멀었던 탓 → 지금은 로봇 쪽 가장자리 기준으로 계산)
APPROACH_ABOVE = 1.5  # 물체 높이를 알면 윗면보다 이만큼 위까지는 한 번에 내려감 (그 아래만 0.5cm씩 확인)
HOLD_EXTRA = 25       # 물체에 걸려 멈춘 각도보다 이만큼만 더 닫는 명령으로 쥐고 있음 (클수록 세게 쥠, 서보 소리·발열도 커짐)
                      # 12/12 사용자: "닫힐 때 드르르 소리". 닫기 170 명령인데 물체에 걸려 84 에서 멈추면 서보가 86도를 더 가려고
                      # 놓을 때까지(6~8초) 최대 힘으로 밂. 이 서보는 명령과 실제의 차이가 클수록 세게 미므로 (닫기 120 → 113 에서 멈추던
                      # 종이 뭉치가 170 명령에서는 84~107 까지 눌림) 차이를 25도로 줄이면 힘·소리가 줄어듦.
                      # 예전 종이(명령 120, 차이 5~7도)는 약해서 빠졌음 → 그보다는 3~4배 세게
REST_GRIP = 45        # 프로그램이 끝날 때 그리퍼를 이 각도로 (닫힌 채 끝나면 서보가 계속 밀고 있음)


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
    time.sleep(ms / 1000 + SETTLE_S)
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


def plan_descent(r, wrist=90, gap_cm=GAP_CM, dz_max=None):
    """내려가는 방법 (arm_ik.descent_plan): mode vertical / tilt / tilt_var / None.
    dz_max: 두 손가락 높이 차 허용 (없으면 TILT_DZ_MAX). 옆으로 누운 병처럼 둥근 단면은 더 크게 줌 (ROLL_DZ_MAX)."""
    return descent_plan(r, DESCEND_TOPS, MIN_Z, wrist, gap_cm, dz_max=dz_max or TILT_DZ_MAX)


def plan_vertical(r):
    """수직 고정으로 내려갈 수 있으면 (그리퍼 방향, 시작 높이), 아니면 (None, None)."""
    for t in DESCEND_TOPS:
        a4 = vertical_angle(r, t, MIN_Z)
        if a4 is not None:
            return a4, t
    return None, None


def grasp(arm, b, r, w, close=GRIP_CLOSE, grip=True, allow_tilt=False, from_top=False, safe=False,
          open_angle=GRIP_OPEN, gap_cm=GAP_CM, known_top=None, log=print, recheck=None, dz_max=None):
    """물체 위로 가서 닿을 때까지 내려간 뒤 잡고 들어올림.

    from_top: 8cm부터 닿는지 확인하며 내려가고, 그리퍼는 높이마다 수직에 가장 가까운 각도 (11/30 과자 상자)
    safe:     8cm부터 닿는지 확인하며 내려가다가, 수직 고정이 되는 높이부터는 수직으로 (높이 모르는 물체 + 납작한 물체 둘 다)
    둘 다 아니면: 수직 고정 시작 높이까지 한 번에 내려간 뒤 확인 (11/27 방식)
    open_angle: 내려갈 때 그리퍼 각도 (작을수록 넓게 벌어짐, 10이 최대). 옆에 물체가 있으면 덜 벌림
    gap_cm: open_angle일 때 손가락 간격. 기울여 잡을 때 두 손가락 높이 차 계산에 씀
    known_top: 물체 윗면 높이(모델 기준 cm)를 알면 그 1.5cm 위까지 한 번에 내려감 (0.5cm씩 확인하는 단계를 줄여 약 8초 단축)
    recheck: 닿은 높이(모델 기준 cm)를 받아, 잡을 자리를 바꿔야 하면 새 계획(dict: base, r, wrist, close, open, gap_cm)을,
             아니면 None 을 돌려주는 함수. 새 계획이 오면 닫지 않고 그 자리로 옮겨 다시 내려감 (한 번만)
             (12/12: 높이를 모르고 계산한 거리가 틀려 병의 먼 끝을 잡음 → 닿은 높이로 다시 계산)
    """
    floor = MIN_Z
    if from_top:
        a4, top, mode = None, None, 'from_top'
    else:
        p = plan_descent(r, w, gap_cm, dz_max)
        if p['mode'] is None and not allow_tilt:
            raise Unreachable(f'거리 {r}cm 손목 {w}: {p["why"]}. 물체를 옮기거나 --allow-tilt')
        a4, top, mode = p['a4'], p['top'], p['mode'] or 'forced_tilt'
        if p['floor'] is not None:
            floor = p['floor']
        else:                                   # forced_tilt: 팔이 닿는 가장 낮은 곳까지만 (중간에 Unreachable 로 멈추지 않게)
            floor = lowest_reach(r, DESCEND_TOPS[0], MIN_Z)[0]
            if floor is None:
                raise Unreachable(f'거리 {r}cm: 팔이 닿지 않음')
        if mode in ('tilt', 'tilt_var'):
            log(f'수직이 안 되는 거리 → 손가락이 좌우로 닫히는 방향으로 기울여 잡음 '
                f'(최대 {p["tilt"]}도, 두 손가락 높이 차 {p["dz"]}cm)')
        if floor > MIN_Z:
            log(f'이 거리에서는 모델 높이 {floor}cm까지만 내려갈 수 있음 (책상 약 -4cm)')
    hz = hover_z(r)
    log(f'물체 위 {hz}cm로 이동' + ('' if hz == HOVER_Z else f' (가까워서 {HOVER_Z}cm까지 못 올라감)'))
    move(arm, b, r, hz, w, open_angle, 1000)
    z = hz
    probe = from_top or safe or a4 is None      # 위에서부터 닿는지 확인하며 내려가는 구간이 있는지
    if from_top:
        log(f'{hz}cm부터 닿는지 확인하며 내려감 (그리퍼 방향은 수직에 가장 가깝게)')
    elif a4 is None:
        log('높이마다 수직에 가장 가까운 각도로 내려감' if mode == 'tilt_var' else '경고: 그리퍼가 기울어진 채 내려감')
    elif not safe:
        log(f'그리퍼 방향 {a4}도로 고정, 높이 {top}cm에서 내려가기 시작')
        move(arm, b, r, top, w, open_angle, 1000, a4)
        z = top
    else:
        log(f'{hz}cm부터 닿는지 확인하며 내려가다가 {top}cm부터 그리퍼 {a4}도로 고정')

    contact, hits, fixed = None, 0, (a4 is not None and not probe)
    base_dz = None                              # 첫 단계의 떠있음 값 (양수면 각도 읽기 치우침으로 보고 뺌)
    if probe:
        start = known_top + APPROACH_ABOVE if known_top is not None else PROBE_START_Z
        z0 = max(floor, min(z, round(start * 2) / 2))
        if z0 < z:
            fixed = a4 is not None and z0 <= top
            move(arm, b, r, z0, w, open_angle, 700, a4 if fixed else None)
            log(f'{z0}cm까지 한 번에 내려감' + (' (물체 높이를 앎)' if known_top is not None else ''))
            z = z0
    while z - STEP_Z >= floor:
        z -= STEP_Z
        if not fixed and a4 is not None and z <= top:
            fixed = True                        # 여기서부터 수직 고정
        cmd, real = move(arm, b, r, z, w, open_angle, 200, a4 if fixed else None)
        dz = lift_by_block(cmd, real)
        if base_dz is None:
            # 내려가기 시작하자마자 +0.5cm 로 읽히면 닿은 게 아니라 각도 읽기가 1도 치우친 것 → 그만큼 빼고 봄
            # (12/12 뒤집힌 컵: 처음부터 +0.4~0.6 으로 읽혀 책상 위 6.5cm 허공에서 '닿음'. 정말 닿았으면 다음 단계에서 더 커짐)
            base_dz = max(0.0, dz)
        hits = hits + 1 if dz - base_dz >= CONTACT_DZ else 0
        log(f'  z={z:5.1f}  cmd={cmd[1:4]} real={real[1:4]}  떠있음={dz:+.1f}cm')
        if hits >= 2:                           # 두 단계 연속이어야 닿음 (각도 읽기 1도 오차 무시)
            contact = z + STEP_Z                # 처음 막힌 높이
            break
    grip_a4 = a4 if fixed else None
    if recheck is not None and contact is not None:
        alt = recheck(contact)
        if alt is not None:
            log(f'닿은 높이 {contact:.1f}cm 로 잡을 자리를 다시 계산: 거리 {r} → {alt["r"]}cm, 1번 {b} → {alt["base"]}')
            res = grasp(arm, alt['base'], alt['r'], alt['wrist'], alt['close'], grip=grip, safe=True,
                        open_angle=alt['open'], gap_cm=alt['gap_cm'], known_top=contact, log=log,
                        dz_max=alt.get('dz_max'))
            res['first_contact'] = {'base': b, 'r': r, 'wrist': w, 'contact_z': contact}
            return res
    if contact is None:
        # 최저 높이까지 왔으면 책상에 닿은 것으로 보고 그 자리에서 잡음
        log(f'최저 높이 {floor}cm 도달 → 그 자리에서 잡음')
        grip_z = z
    else:
        log(f'닿음: 모델 높이 {contact:.1f}cm')
        grip_z = contact + BACKOFF_Z            # 닿은 높이보다 조금 위
        if grip_a4 is not None and grip_z > top:
            grip_a4 = None                      # 방향 고정은 top 아래에서만 풀림 → 그 위에서 닿았으면 고정하지 않고 잡음
            #   (12/12: 2.5cm 에서 닿고 2.8cm 를 166도 고정으로 가려다 '닿을 수 없는 위치' → 물체를 못 잡는 것으로 처리했음)
        move(arm, b, r, grip_z, w, open_angle, 200, grip_a4)

    res = {'base': b, 'r': r, 'wrist': w, 'mode': mode, 'open': open_angle, 'close': close, 'contact_z': contact, 'grip_z': grip_z,
           'a4': grip_a4, 'grip_real': None, 'lifted': None, 'lift_real': None}
    if not grip:
        log('잡지 않고 멈춤 (--no-grip)')
        return res
    cmd, real = move(arm, b, r, grip_z, w, close, 800, grip_a4)
    # 그리퍼가 멈출 때까지 기다린 뒤 들어올림. 눌리는 물체(비닐·종이)는 0.95초 뒤에도 아직 닫히는 중이라
    # 덜 쥔 채로 들어올리다 빠짐 (12/12 과자 봉지: 닫을 때 84 → 들어올리는 동안 169 까지 닫히며 놓침)
    g0 = real[5]
    for _ in range(6):
        time.sleep(0.25)
        g1 = arm.read6()[5]
        if g0 is None or g1 is None or abs(g1 - g0) <= 2:
            g0 = g1 if g1 is not None else g0
            break
        g0 = g1
    log(f'닫기: 그리퍼 cmd={cmd[5]} real={real[5]}' + (f' → 멈춘 뒤 {g0}' if g0 != real[5] else ''))
    res['grip_real'] = g0
    res['close_cmd'] = close
    if g0 is not None and g0 + HOLD_EXTRA < close:
        close = int(g0 + HOLD_EXTRA)            # 걸려 멈춘 자리 + HOLD_EXTRA 로 명령을 낮춰서 쥠 (끝까지 밀지 않음)
        move(arm, b, r, grip_z, w, close, 200, grip_a4)
        res['close'] = close                    # 이후 들어올리기·옮기기·잡힘 판정은 이 값 기준
        log(f'쥐는 명령을 {res["close_cmd"]} → {close} 로 낮춤 (멈춘 각도 {g0} + {HOLD_EXTRA})')
    cmd, real = move(arm, b, r, hover_z(r, LIFT_Z), w, close, 900)
    res['lifted'] = cmd
    res['lift_real'] = real[5]              # 들어올린 뒤 그리퍼 실제 각도 (잡힘 판정: 빈손이면 닫기 명령값 근처까지 닫힘)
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
