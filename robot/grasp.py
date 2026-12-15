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
HOLD_EXTRA = 15       # 12/13 25 → 15: 음료팩(141→166)·컵(121→146)을 쥘 때 판에 닿을 때와 같은 소리 (사용자). 차이 20도 넘게 밀면 서보가 갈림
                      # 물체에 걸려 멈춘 각도보다 이만큼만 더 닫는 명령으로 쥐고 있음 (클수록 세게 쥠, 서보 소리·발열도 커짐)
                      # 12/12 사용자: "닫힐 때 드르르 소리". 닫기 170 명령인데 물체에 걸려 84 에서 멈추면 서보가 86도를 더 가려고
                      # 놓을 때까지(6~8초) 최대 힘으로 밂. 이 서보는 명령과 실제의 차이가 클수록 세게 미므로 (닫기 120 → 113 에서 멈추던
                      # 종이 뭉치가 170 명령에서는 84~107 까지 눌림) 차이를 25도로 줄이면 힘·소리가 줄어듦.
                      # 예전 종이(명령 120, 차이 5~7도)는 약해서 빠졌음 → 그보다는 3~4배 세게
REST_GRIP = 45        # 프로그램이 끝날 때 그리퍼를 이 각도로 (닫힌 채 끝나면 서보가 계속 밀고 있음)
# 12/13 사용자: 비닐을 잡을 때 "드르르륵". 기록: 닫기 170 명령에 99~108 에서 걸려 60도 넘는 차이로 1~1.5초 최대 힘으로 밂
#   (0.95초 기다린 뒤 0.25초마다 멈췄는지 보고 나서야 명령을 낮췄음) → 닫는 동안 0.04초마다 읽어 막히면 바로 낮춤
GRIP_CLOSE_MS = 800   # 닫기 명령 시간 (활짝 → 끝까지 약 0.8초)
GRIP_POLL_S = 0.04    # 닫는 동안 그리퍼 각도를 읽는 간격
GRIP_STALL_S = 0.12   # 이 시간 동안 GRIP_STALL_MOVE 도 미만으로 움직이면 물체에 걸린 것 (빈 그리퍼는 이 사이 약 24도 움직임)
GRIP_STALL_MOVE = 6   # 비닐처럼 눌리며 천천히 닫히는 것(초당 30도 안팎)도 걸린 것으로 봄 → 명령을 낮춘 뒤 HOLD_EXTRA 안에서만 더 눌림
GRIP_SETTLE_S = 0.25  # 걸린 뒤 이 시간 동안 1도 넘게 안 움직이면 멈춘 것 (잡힘 판정에 쓸 각도)
GRIP_FOLLOW_S = 2.0   # 걸린 뒤 눌리는 물체를 따라 닫는 최대 시간
GRIP_CATCH_DEG = 5    # 그리퍼가 명령의 이만큼 안까지 따라오면 명령을 (지금 각도 + hold) 로 다시 올림

# 12/13 책상 높이 실측 (tools/probe_table.py → table_floor.json): 모델 높이로 책상이 거리마다 -2.3 ~ -3.5 (코드는 -4 로 가정)
#   → MIN_Z(-5) 까지 내려가면 책상을 1~2.5cm 밀어붙임. 표가 있으면 '책상 - FLOOR_MARGIN' 보다 낮게는 명령하지 않음
TABLE_FLOOR_FILE = os.path.join(HERE, 'table_floor.json')
FLOOR_MARGIN = 0.2    # (12/13 오후부터 안 씀: 바닥 한계는 책상 + GRIP_CLEAR) 책상보다 이만큼 아래까지만 명령 (12/13 0.5 → 0.2: 판을 누르면 로봇 몸통이 들리거나(고정이 떨어짐)
                      #   붙어 있으면 관절 서보가 판을 밀며 드르륵. 판 높이를 실측했으니 눌러서 닿음을 확인할 필요 없음)
FINGER_DROP = [(10, 0.0), (50, 1.0), (130, 3.1), (150, 3.1), (165, 3.5), (170, 3.6)]
# 12/13 사용자 자 실측 (results/board_manual_20261213.json): 그리퍼를 닫으면 손끝이 호를 그리며 내려옴.
#   활짝(10) 기준 내려온 양 cm. 50 → 1.0, 130 → 3.1, 150 → 3.0, 165 → 3.5 (150 은 130 이상으로 맞춤, 170 은 늘린 값)
#   그래서 '판 + 0.3' 에서 벌린 채 닫으면 손끝이 판을 3cm 넘게 파고들어 갈렸음 → 닫을 높이에 이만큼 더함
BACKOFF_SETTLE_S = 0.3  # 물체에 닿아 올린 뒤 닫기 전에 더 기다림 (명령 0.2초 + 0.15초 만에 닫으면 덜 올라온 채 닫힘)
LEVEL_CLEAR = 0.5     # 손끝 높이 유지(level)로 닫을 때 벌린 손끝과 판 사이 (닫는 내내 이 높이)
LEVEL_SLOW = 1.3      # level 로 닫을 때는 팔이 따라 올라오게 닫는 시간을 이만큼 늘림
LEVEL_LEAD_S = 0.06   # 팔은 그리퍼보다 이만큼 앞선 각도 기준으로 올림 (늦으면 손끝이 판에 끌림)
LEVEL_CMD_MS = 80     # level 로 닫을 때 한 단계 명령 시간 (명령 간격 약 50ms)
GRIP_CLEAR = 0.3      # 그리퍼를 닫는 높이는 항상 '책상 + 이만큼' 이상 (12/13 빈 우드락 시험: 판 -0.5 에서 닫으면 손가락이 판에
                      #   끌려 75도에서 막히고 몸통이 들림, 판 +0.14 에서는 끝까지 닫힘. 과자봉지 2번 실패도 같은 원인)


class Unreachable(Exception):
    pass


LATERAL_CM = 1.0      # 그리퍼 끝이 계산보다 항상 오른쪽으로 약 1cm 감 (12/11 색종이 3곳을 눈으로 맞출 때 모두 왼쪽 1~2cm 보정)
                      # → 1번을 왼쪽(+)으로 이만큼 더 돌림. 각도로는 거리마다 다름 (27.5cm 2.1도, 15cm 3.8도)


def lateral_deg(r):
    """좌우 보정 LATERAL_CM 을 거리 r 에서의 1번 각도로."""
    return math.degrees(LATERAL_CM / max(r, 5.0))


def joints5(base, r, z, wrist, a4=None):
    """1~5번 관절 각도 (보내지 않음). a4를 주면 그리퍼 방향을 그 각도로 고정, 없으면 수직에 가장 가까운 각도."""
    if a4 is None:
        res = ik(r, z)
        js = res[0] if res else None
    else:
        js = ik_fixed(r, z, a4)
    if js is None:
        raise Unreachable(f'닿을 수 없는 위치 r={r} z={z} a4={a4}')
    return [base + lateral_deg(r), *js, wrist]


def send(arm, base, r, z, wrist, grip, ms, a4=None):
    """명령만 보내고 바로 돌아옴 (기다리지 않음)."""
    return arm.write6([*joints5(base, r, z, wrist, a4), grip], ms)


def move(arm, base, r, z, wrist, grip, ms, a4=None):
    """a4를 주면 그리퍼 방향을 그 각도로 고정, 없으면 수직에 가장 가까운 각도."""
    cmd = send(arm, base, r, z, wrist, grip, ms, a4)
    time.sleep(ms / 1000 + SETTLE_S)
    return cmd, arm.read6()


_TABLE = None


def table_floor(r):
    """table_floor.json 의 거리별 책상 높이(명령 기준)를 선형 보간. 표가 없으면 None.
    표 범위 밖은 끝값 (가장 가까운 측정점)."""
    global _TABLE
    if _TABLE is None:
        try:
            with open(TABLE_FLOOR_FILE) as f:
                d = json.load(f)
            _TABLE = sorted(zip(d['r'], d['z']))
        except (OSError, ValueError, KeyError):
            _TABLE = []
    if not _TABLE:
        return None
    if r <= _TABLE[0][0]:
        return _TABLE[0][1]
    for (r0, z0), (r1, z1) in zip(_TABLE, _TABLE[1:]):
        if r <= r1:
            return z0 + (z1 - z0) * (r - r0) / (r1 - r0)
    return _TABLE[-1][1]


def finger_drop(g):
    """그리퍼 각도 g 에서 손끝이 활짝(10)일 때보다 내려온 양 (cm), FINGER_DROP 선형 보간"""
    pts = FINGER_DROP
    if g <= pts[0][0]:
        return pts[0][1]
    for (g0, d0), (g1, d1) in zip(pts, pts[1:]):
        if g <= g1:
            return d0 + (d1 - d0) * (g - g0) / (g1 - g0)
    return pts[-1][1]


def close_grip(arm, q5, close, log=print, hold=None, settle_hold=None, level=None, relax=None):
    """그리퍼를 닫으면서 0.04초마다 각도를 읽어, 물체에 걸려 GRIP_STALL_S 동안 거의 안 움직이면
    바로 명령을 (걸린 각도 + hold) 로 낮춤. 끝까지 밀며 서보가 최대 힘으로 버티는 시간을 1~1.5초 → 약 0.15초로.
    q5: 1~5번 관절 각도 (지금 자세 그대로, joints5 또는 read6()[:5])
    돌려줌: (보낸 첫 명령, 닫는 중 걸린 각도 또는 None, 멈춘 뒤 각도, 최종 명령값, 기록)"""
    if hold is None and settle_hold is not None:
        hold = settle_hold + 3              # 12/13 단단한 물체: 처음부터 +15 로 밀면 멈출 때까지 소리 (142329 세운 야구르트) → 조금만
    hold = HOLD_EXTRA if hold is None else hold
    g_start = arm.read_joint(6)
    # 덜 벌린 채(옆 물체) 닫을 때도 같은 속도(활짝 10 → 170 을 0.8초)로 닫히게 시간을 줄임
    # (닫는 거리가 짧은데 0.8초를 주면 천천히 닫혀 걸린 것으로 잘못 볼 수 있음)
    span = abs(close - g_start) if g_start is not None else 160
    ms = int(max(250, GRIP_CLOSE_MS * min(span, 160) / 160))
    if level is None:
        cmd = arm.write6([*q5, close], ms)
        close = cmd[5]                          # 관절 범위로 잘린 값
    else:
        # level: 그리퍼를 조금씩 닫으면서, 그 각도에서 손끝이 내려온 만큼 팔을 올린 자세를 같이 보냄 (손끝 높이 유지)
        ms = int(ms * LEVEL_SLOW)
        g_from = g_start if g_start is not None else 10
        cmd = [*q5, close]
    t0 = time.time()
    hist, stalled = [], None
    while time.time() - t0 < ms / 1000 + 0.4:
        if level is not None:
            frac = min(1.0, (time.time() - t0 + LEVEL_LEAD_S) / (ms / 1000))
            g_cmd = int(round(g_from + (close - g_from) * frac))
            q5 = level(g_cmd)
            arm.write6([*q5, g_cmd], LEVEL_CMD_MS)
        time.sleep(GRIP_POLL_S)
        g = arm.read_joint(6)
        if g is None:
            continue
        t = time.time() - t0
        hist.append((round(t, 3), g))
        if g >= close - 3:                      # 끝까지 닫힘 (빈손이거나 아주 얇은 물체)
            break
        old = [h for h in hist if h[0] <= t - GRIP_STALL_S]
        if t >= 0.2 and old and g - old[-1][1] < GRIP_STALL_MOVE:
            stalled = g
            break
    final = close
    if level is not None and stalled is not None:
        q5 = level(stalled)                     # 걸린 각도 기준 높이로 (명령이 앞서간 만큼 더 올라가 있었음)
    if stalled is not None and stalled + hold < close:
        final = int(stalled + hold)
        arm.write6([*q5, final], 100)
        log(f'닫다가 {stalled}도에서 걸림 ({hist[-1][0]:.2f}초) → 명령 {close} → {final} 로 낮춤 (+{hold})')
    elif level is not None:
        arm.write6([*q5, final], 100)
    # 눌리는 물체는 낮춘 명령 쪽으로 계속 닫힘 → 명령에 따라붙으면 (지금 각도 + hold) 로 다시 올려 줌 (close 까지).
    #   12/13 사용자: 힘없는 투명 비닐은 끝까지 닫혀야 잡힘 (run1 2라운드: 107 에서 걸린 뒤 132 로 낮춤 → 들어올리다 빠짐).
    #   명령과 실제의 차이는 늘 hold 이하라 끝까지 밀어도 최대 힘으로 갈지 않음. 단단한 물체는 안 닫히므로 걸린 각도 + hold 에 머묾
    g0 = hist[-1][1] if hist else None
    g_ref = g0                                                 # 마지막으로 움직였다고 본 각도 (천천히 눌려도 쌓이면 움직임)
    t1, t_move = time.time(), time.time()
    while time.time() - t1 < GRIP_FOLLOW_S:
        time.sleep(GRIP_POLL_S)
        g1 = arm.read_joint(6)
        if g1 is None:
            continue
        now = time.time()
        if g_ref is None or abs(g1 - g_ref) > 1:
            t_move, g_ref = now, g1
        g0 = g1
        if final < close and g1 >= final - GRIP_CATCH_DEG:
            final = int(min(close, g1 + hold))
            if level is not None:
                q5 = level(g1)                  # 눌려 더 닫힌 만큼 손끝이 내려옴 → 팔도 따라 올림
            arm.write6([*q5, final], 100)
            hist.append((round(now - t0, 3), g1, final))      # (시각, 각도, 새 명령)
            t_move, g_ref = now, g1
        elif now - t_move >= GRIP_SETTLE_S:
            break                                              # 이만큼 안 움직이면 멈춘 것
    if stalled is not None and final > int(stalled + hold):
        log(f'눌리는 물체라 따라 닫음: 명령 → {final}, 그리퍼 {g0}')
    # 12/13 run_20261213_135034 컵: 132 에서 걸림 → 명령 147, 멈춘 뒤 139 → 단단한 컵을 8도 계속 밀어 소리 (사용자).
    #   단단한 물체(settle_hold 지정)는 멈춘 뒤 (멈춘 각도 + settle_hold) 로 명령을 낮춤
    if settle_hold is not None and stalled is not None and g0 is not None and final > g0 + settle_hold:
        final = int(g0 + settle_hold)
        arm.write6([*q5, final], 100)
        log(f'단단한 물체: 멈춘 각도 {g0} + {settle_hold} = 명령 {final} 로 낮춤 (소리 줄이기)')
    # relax: 종이·비닐도 다 눌린 뒤(멈춘 뒤)에는 (멈춘 각도 + relax) 로 낮춤. 단단한 물체(settle_hold)와 달리 잡힘 판정 방식은 그대로
    if relax is not None and settle_hold is None and stalled is not None and g0 is not None and final > g0 + relax:
        final = int(g0 + relax)
        arm.write6([*q5, final], 100)
        log(f'쥔 뒤 명령을 멈춘 각도 {g0} + {relax} = {final} 로 낮춤 (들어올리는 동안 소리 줄이기)')
    return cmd, stalled, g0, final, hist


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
          open_angle=GRIP_OPEN, gap_cm=GAP_CM, known_top=None, log=print, recheck=None, dz_max=None, grip_up=0.0, settle_hold=None,
          contact_close=None, clear=None, level=False, relax=None):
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
            log(f'이 거리에서는 모델 높이 {floor}cm까지만 내려갈 수 있음')
    tf = table_floor(r)
    tdz, grip_min = 0, None
    if tf is not None:
        # 기울여 잡을 때 손목이 90이 아니면 낮은 손가락이 그리퍼 중심보다 dz/2 아래 → 그만큼 위에서 멈춤
        tdz = (p['dz'] or 0) / 2 if not from_top and mode in ('tilt', 'forced_tilt') and p.get('dz') else 0
        clr = GRIP_CLEAR if clear is None else clear       # clear: 닿는 순간 손끝과 판 사이 (음수면 판을 그만큼 누름)
        drop = finger_drop(close) - finger_drop(open_angle)   # 벌린 각도 → 닫기 명령까지 손끝이 내려오는 양
        # contact_close: 물체 폭에 닿을 것으로 보는 그리퍼 각도. 손끝은 처음 닫힐 때 대부분 내려오고(10→101 에서 2.3cm, 간격은 6.0→5.5)
        #   그 뒤엔 옆으로 좁아짐 → 닫기 명령(170) 기준이면 폭 있는 물체에 닿는 순간 손끝이 판 위 1~2cm 에 떠서 윗부분만 집거나 위로 지나감
        #   (12/13 학습 안 한 담배갑 5.5x2.2cm: 닿을 때 아래 손가락 1.6cm·위 손가락 2.8cm → 빈손 4번). 닿는 순간 손끝이 판 + GRIP_CLEAR 가 되게 함
        if level:
            # 12/13 사용자: "완전히 내려가서 그리퍼를 닫으면서 아주 조금 올라오는 건? 올라오는 높이는 그리퍼가 닫힐 때 차이로 계산"
            clr, drop = LEVEL_CLEAR, 0.0
            log(f'닫는 동안 손끝이 내려오는 만큼 팔을 올려 손끝 높이를 유지 → 벌린 손끝을 판 위 {clr}cm 까지 내림')
        elif contact_close is not None and contact_close < close:
            drop0 = drop
            drop = finger_drop(contact_close) - finger_drop(open_angle)
            log(f'물체 폭에 닿는 각도 {contact_close} 기준: 손끝 내려옴 {drop0:.1f} → {drop:.1f}cm (닿는 순간 손끝이 판 위 {clr}cm)')
        grip_min = round(tf + tdz + clr + drop + grip_up, 2)   # 다 닫혀도 손끝이 판 + GRIP_CLEAR 에서 멈춤 (+ 누운 컵은 grip_up)
        if grip_up:
            log(f'누운 컵: {grip_up}cm 높여 잡음 (손끝이 컵 가운데 높이보다 조금 위에서 닿게)')
        # 12/13: 판을 눌러서 닿음을 확인하지 않음. 바닥 한계 = 판 + GRIP_CLEAR (예전: 판 - FLOOR_MARGIN)
        #   우드락 닫기 시험(results/foam_test_20261213_124650.json, 같은 잡는 높이 -3.04):
        #   ① 판을 눌러 '닿음'으로 본 뒤 0.46cm 올려 닫음 → 88도에서 걸려 갈리는 소리 (사용자 확인)
        #   ②③ 판을 누르지 않고 내려왔다가 같은 높이에서 닫음 → 166~167 까지 깨끗하게 닫힘
        #   눌렸던 팔은 올려도 기어 유격만큼 덜 올라가 손가락이 판에 붙은 채 닫힘. 처음 코드(main)는 판을 이렇게 누르지 않았음
        #   (12/12 저녁 base_dz 로 닿음 판정이 둔해져 더 깊이 누름)
        if grip_min > floor:
            log(f'책상 높이 {tf:.2f}cm (실측) + 여유 {clr} + 닫힐 때 손끝 내려옴 {drop:.1f} → {grip_min}cm 보다 낮게는 안 내려감')
            floor = grip_min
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
    while z > floor + 1e-6:
        prev, z = z, round(max(z - STEP_Z, floor), 2)   # 마지막 단계는 바닥 한계에 딱 맞춤 (0.5 간격이 넘지 않게)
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
            contact = prev                      # 처음 막힌 높이 (한 단계 위)
            break
    grip_a4 = a4 if fixed else None
    if recheck is not None and contact is not None:
        alt = recheck(contact)
        if alt is not None:
            log(f'닿은 높이 {contact:.1f}cm 로 잡을 자리를 다시 계산: 거리 {r} → {alt["r"]}cm, 1번 {b} → {alt["base"]}')
            res = grasp(arm, alt['base'], alt['r'], alt['wrist'], alt['close'], grip=grip, safe=True,
                        open_angle=alt['open'], gap_cm=alt['gap_cm'], known_top=contact, log=log,
                        dz_max=alt.get('dz_max'), level=level, relax=relax)
            res['first_contact'] = {'base': b, 'r': r, 'wrist': w, 'contact_z': contact}
            return res
    if contact is None:
        # 최저 높이까지 왔으면 책상에 닿은 것으로 보고 그 자리에서 잡음
        log(f'최저 높이 {floor}cm 도달 → 그 자리에서 잡음')
        grip_z = z
    else:
        log(f'닿음: 모델 높이 {contact:.1f}cm')
        grip_z = contact + BACKOFF_Z            # 닿은 높이보다 조금 위
    if grip_min is not None and grip_z < grip_min:
        log(f'잡는 높이 {grip_z:.2f} → {grip_min}cm (책상 {tf:.2f} + {GRIP_CLEAR}: 손가락이 판에 끌리지 않게)')
        grip_z = grip_min
    if grip_a4 is not None and grip_z > top:
        grip_a4 = None                          # 방향 고정은 top 아래에서만 풀림 → 그 위에서 닿았으면 고정하지 않고 잡음
        #   (12/12: 2.5cm 에서 닿고 2.8cm 를 166도 고정으로 가려다 '닿을 수 없는 위치' → 물체를 못 잡는 것으로 처리했음)
    if abs(grip_z - z) > 1e-6:
        move(arm, b, r, grip_z, w, open_angle, 200, grip_a4)
        time.sleep(BACKOFF_SETTLE_S)            # 막혔다 올라갈 때 팔이 다 올라온 뒤 닫음 (처음 코드는 0.35초 기다렸음)

    res = {'base': b, 'r': r, 'wrist': w, 'mode': mode, 'open': open_angle, 'close': close, 'contact_z': contact, 'grip_z': grip_z,
           'a4': grip_a4, 'grip_real': None, 'lifted': None, 'lift_real': None}
    if not grip:
        log('잡지 않고 멈춤 (--no-grip)')
        return res
    # 닫는 동안 그리퍼를 계속 읽어 물체에 걸리면 바로 명령을 낮춤 (close_grip). 눌리는 물체(비닐·종이)는
    # 낮춘 명령 안에서 조금 더 닫히므로 멈출 때까지 본 뒤 들어올림 (12/12 과자 봉지: 덜 쥔 채로 들어올리다 놓침)
    lvl = None
    if level and contact is not None:
        # 손가락이 물체 위에 닿았음 (그리퍼보다 넓은 물체 등) → 손끝 높이를 유지하면 윗면 위에서 미끄러지기만 함
        #   (run_20261213_180230 우유팩 5번). 예전처럼 닫으면서 손끝이 내려가 물체를 누르며 쥐게 함
        log('물체 위에 닿음 → 팔을 올리지 않고 닫음 (닫으며 손끝이 내려가 쥠)')
    if level and contact is None:
        last = [joints5(b, r, grip_z, w, grip_a4)]

        def lvl(g):
            """그리퍼 각도 g 일 때 손끝이 grip_z 높이에 그대로 있도록 올린 1~5번 관절 (못 가는 높이면 마지막 자세 그대로)."""
            zz = round(grip_z + finger_drop(max(g, open_angle)) - finger_drop(open_angle), 2)
            for a in ((grip_a4, None) if grip_a4 is not None else (None,)):
                try:
                    last[0] = joints5(b, r, zz, w, a)
                    break
                except Unreachable:
                    continue
            return last[0]
    cmd, stalled, g0, close, hist = close_grip(arm, joints5(b, r, grip_z, w, grip_a4), close, log, settle_hold=settle_hold, level=lvl, relax=relax)
    log(f'닫기: 그리퍼 cmd={cmd[5]}' + (f' 걸림 {stalled}' if stalled is not None else ' 끝까지 닫힘')
        + f' → 멈춘 뒤 {g0} (명령 {close})')
    res['grip_real'] = g0
    res['settle'] = bool(settle_hold is not None and stalled is not None)
    res['close_cmd'] = cmd[5]
    res['grip_stall'] = stalled
    res['grip_trace'] = hist
    res['close'] = close                        # 이후 들어올리기·옮기기·잡힘 판정은 이 값 기준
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


STAND_BACK_CM = 3.5      # 목 높이에서 이만큼 뒤(로봇 쪽)에서 앞으로 밀고 들어감
STAND_TIP_PAST = 0.5     # 다 닫힌 손끝이 병 축보다 이만큼 앞
STAND_TIP_BELOW = 0.5    # 다 닫힌 손끝이 목 가운데보다 이만큼 아래 (손가락 안쪽 면이 목을 감쌈)
STAND_CONTACT_G = 154    # 목 지름 2.3cm 에 닿는 그리퍼 각도 (GRIP_GAP 표: 157 → 2.0cm)
SIDE_A4S = (150, 145, 155, 140, 135)   # 그리퍼 방향 (180 = 수직 아래). 이 높이·거리에서 되는 것 중 앞쪽부터


def side_reachable(r_axis, neck_h):
    """grasp_side 의 잡는 자세(벌린 손끝)가 팔에 닿는가 (팔 안 움직임). 계획 단계에서 거리를 당길 때 씀."""
    drop = finger_drop(STAND_CONTACT_G)
    for a4 in SIDE_A4S:
        down, fwd = -math.cos(math.radians(a4)), math.sin(math.radians(a4))
        r_o = r_axis + STAND_TIP_PAST - drop * fwd
        z_o = table_floor(r_o) + neck_h - STAND_TIP_BELOW + drop * down
        if ik_fixed(r_o, z_o, a4) is not None and ik(r_o, z_o + 5.0) is not None:
            return True
    return False


def grasp_side(arm, b, r_axis, neck_h, close=165, log=print, settle_hold=None):
    """12/13 사용자: 세운 병은 조금 뒤에서 목을 옆으로 잡아야 함 (위에서 내려가면 그리퍼에 걸려 넘어짐).
    그리퍼를 앞으로 기울인 채(손끝이 앞 아래) 목 높이에서 병 뒤 STAND_BACK_CM 부터 앞으로 밀고 들어가 좌우로 닫음.
    닫힐 때 손끝은 그리퍼 방향으로 finger_drop 만큼 나아가므로 벌린 손끝은 그만큼 뒤·위에 둠."""
    drop = finger_drop(STAND_CONTACT_G)
    found = None
    # 이 팔은 손끝 방향을 고정하면 닿는 범위가 좁음 (12/13 계산: 판 위 6~9cm 에서 수직에서 25~45도만) →
    # 잡는 자세를 먼저 정하고, 뒤에서 들어가는 자세는 방향 ±5도·뒤 거리 3.0~1.5cm 중 되는 것, 들어올리기는 방향 자유
    for a4 in SIDE_A4S:
        down, fwd = -math.cos(math.radians(a4)), math.sin(math.radians(a4))
        r_c, h_c = r_axis + STAND_TIP_PAST, neck_h - STAND_TIP_BELOW          # 다 닫힌 손끝 (판 위 높이)
        r_o, h_o = r_c - drop * fwd, h_c + drop * down                       # 벌린 손끝
        z_o = table_floor(r_o) + h_o
        if ik_fixed(r_o, z_o, a4) is None or ik(r_o, z_o + 5.0) is None:
            continue
        for back in (3.0, 2.5, 2.0, 1.5):
            r_s = r_o - back
            z_s = table_floor(r_s) + h_o
            a4s = next((a for a in (a4, a4 + 5, a4 - 5) if ik_fixed(r_s, z_s, a) is not None), None)
            if a4s is not None:
                found = (a4, r_o, z_o, h_o, h_c, r_s, z_s, a4s, back)
                break
        if found:
            break
    if found is None:
        raise Unreachable(f'세운 병 옆으로 잡기: 닿을 수 없음 (축 {r_axis:.1f}cm, 목 {neck_h}cm)')
    a4, r_o, z_o, h_o, h_c, r_s, z_s, a4s, back = found
    log(f'세운 병: 그리퍼 {a4}도, 축 {r_axis:.1f}cm · 목 {neck_h}cm → 뒤 {back}cm({r_s:.1f}cm, {a4s}도) 에서 {r_o:.1f}cm 로 밀고 들어감 '
        f'(벌린 손끝 판 위 {h_o:.1f}cm, 닫힌 손끝 약 {h_c:.1f}cm)')
    w = 90
    move(arm, b, r_s, z_s, w, GRIP_OPEN, 1000, a4s)
    move(arm, b, r_o, z_o, w, GRIP_OPEN, 1000, a4)
    cmd, stalled, g0, final, hist = close_grip(arm, joints5(b, r_o, z_o, w, a4), close, log, settle_hold=settle_hold)
    log(f'닫기: 그리퍼 cmd={cmd[5]}' + (f' 걸림 {stalled}' if stalled is not None else ' 끝까지 닫힘')
        + f' → 멈춘 뒤 {g0} (명령 {final})')
    lcmd, real = move(arm, b, r_o, z_o + 5.0, w, final, 900)
    log(f'들어올림: real={real}')
    return {'base': b, 'r': round(r_o, 2), 'wrist': w, 'mode': 'side', 'open': GRIP_OPEN, 'close': final,
            'settle': bool(settle_hold is not None and stalled is not None),
            'contact_z': None, 'grip_z': z_o, 'a4': a4, 'grip_real': g0, 'close_cmd': cmd[5], 'grip_stall': stalled,
            'grip_trace': hist, 'lifted': lcmd, 'lift_real': real[5]}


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
