#!/usr/bin/env python3
"""
잡은 물체를 종류별 수거 위치(색종이)에 놓기

  python3 place.py --check            # 로봇 없이: bins.json 의 위치마다 팔이 닿는지, 놓는 높이, 예상 시간
  python3 place.py paper              # 시험: 지금 그리퍼에 든 물체를 paper 위치에 놓기 (results/step_state.json 기준)
  python3 place.py paper --grip-z -3  # 잡은 높이를 알려 주면 그만큼 낮게 놓음

다른 코드에서:
  from place import load_bins, place
  place(arm, res, 'paper', load_bins())        # res = grasp.grasp() 결과

순서: (잡은 자리에서 들어올린 상태) → 1번만 수거 위치 방향으로 돌림 → 수거 위치 위로 뻗음
     → 물체 바닥이 색종이 위 약 2cm가 되는 높이로 내림 → 그리퍼 열기 → 위로 빠짐
놓는 높이: 잡은 높이(grip_z)는 손가락 끝 높이라, 물체 바닥은 대략 책상까지 내려와 있음.
          그래서 grip_z + 2cm 에서 열면 물체가 색종이 위 약 2cm에서 떨어짐.

bins.json (로봇 기준 좌표, 실측해서 채우기. 없으면 아래 기본값 = 예시):
  {"paper": {"base": 150, "r": 25, "color": "blue", "side": 10, "rot": 0}, ...}   (board.py 도 같은 파일)
  base: 1번 각도 (30~150), r: 로봇 중심에서 색종이 중심까지 거리 (cm, 약 27cm까지 닿음)
  drop_z (선택): 그리퍼를 여는 모델 높이 (cm). 있으면 잡은 높이로 계산하지 않고 이 값을 씀.
         먼 곳(27cm)은 팔이 많이 처져 계산보다 낮게 내려감 → 실측으로 정함 (12/11: 모델 2에서 판에 닿음, 4가 판 위 약 1.5~2cm)
  base 는 grasp.move 의 좌우 보정(LATERAL_CM) 전 값. 실제 명령 = base + lateral_deg(r)
"""
import argparse
import json
import os
import time

from arm_ik import ik
from grasp import HOVER_Z, MIN_Z, SETTLE_S, Unreachable, hover_z, move

HERE = os.path.dirname(os.path.abspath(__file__))
BINS_FILE = os.path.join(HERE, 'bins.json')
# 예시 위치 (시험장 그림: 파랑 왼쪽 위, 초록 오른쪽, 빨강 앞). 실제 배치를 정하면 bins.json 으로
DEFAULT_BINS = {
    'paper':   {'base': 150, 'r': 25, 'color': 'blue',  'side': 10.0},
    'vinyl':   {'base': 30,  'r': 25, 'color': 'green', 'side': 10.0},
    'plastic': {'base': 90,  'r': 27, 'color': 'red',   'side': 10.0},
}
DROP_ABOVE = 2.0       # 잡은 높이보다 이만큼 위에서 놓음 (cm)
DROP_OPEN = 60         # 놓을 때 그리퍼 각도 (수거 위치엔 옆 물체가 없으니 넉넉히, 10이 최대)
BASE_MS_PER_DEG = 8    # 1번을 돌릴 때 1도당 시간 (ms). 12/11 12 → 8 (속도 올림)
CARRY_Z = 13.0         # 나르는 높이 (모델 cm, 판 위 약 14cm). 12/13 사용자: "옮길 때 다른 물체를 건드려 원래 위치에서 달라져"
                       #   (예전: 잡은 거리의 hover_z = 8cm, 판 위 약 9cm 에서 1번을 돌림 → 매달린 물체가 옆 물체를 침)
CARRY_R = 18.0         # 이 거리로 와서 1번을 돌림 (팔이 가장 높이 올라가는 거리: 18cm 에서 13cm 까지)
CARRY_MIN_A4 = 120     # 나를 때 그리퍼 방향이 이보다 눕지 않게 (180 = 아래, 90 = 앞)


def load_bins():
    if os.path.exists(BINS_FILE):
        with open(BINS_FILE, encoding='utf-8') as f:
            return json.load(f)
    return DEFAULT_BINS


def drop_z(r, grip_z):
    """r에서 놓을 높이: grip_z + DROP_ABOVE 가 닿으면 그대로, 아니면 그 근처에서 닿는 높이."""
    want = round(min(grip_z + DROP_ABOVE, hover_z(r)) * 2) / 2    # 0.5cm 단위
    z = want
    while z <= HOVER_Z:                     # 먼 곳은 낮은 높이가 안 닿음 → 위로 올려 가며 찾기
        if ik(r, z):
            return z
        z += 0.5
    raise Unreachable(f'거리 {r}cm: 놓을 높이에 팔이 닿지 않음')


def carry_z(r, want=CARRY_Z):
    """r 에서 그리퍼가 CARRY_MIN_A4 보다 눕지 않고 올라가는 가장 높은 높이 (want 이하, 0.5cm 단위)."""
    z = want
    while z > HOVER_Z:
        s = ik(r, z)
        if s and s[1] >= CARRY_MIN_A4:
            return z
        z -= 0.5
    return hover_z(r)


def plan_place(res, b):
    """놓기 계획과 예상 시간(초).
    r: 놓는 거리 = drop_r (없으면 r). 12/13: r 은 색종이 가운데('이미 놓은 물체' 판단), 팔은 약 30.5cm 까지만 놓을 수 있어 drop_r 을 따로 둠
    drop_z: 그 거리에서 팔이 닿는 가장 낮은 높이 (drop_z 이상, 0.5cm 씩 올려 봄)"""
    r = b.get('drop_r', b['r'])
    zb = b['drop_z'] if 'drop_z' in b else drop_z(r, res['grip_z'])   # 실측 놓는 높이가 있으면 그것
    while ik(r, zb) is None:
        zb += 0.5
        if zb > CARRY_Z:
            raise Unreachable(f'놓는 거리 {r}cm 에 팔이 닿지 않음')
    carry = max(carry_z(r), zb)
    turn_ms = max(600, int(abs(b['base'] - res['base']) * BASE_MS_PER_DEG))
    steps = [500, 500, turn_ms, 700, 500, 400, 500]
    return {'r': r, 'drop_z': zb, 'carry_z': carry, 'turn_ms': turn_ms,
            'seconds': round(sum(s / 1000 + SETTLE_S for s in steps), 1)}


SHAKE_DEG = 25                   # 비닐을 놓을 때 손목을 좌우로 흔드는 각도
HOLD_SOFT, HOLD_HARD = 2, 4      # 나르는 동안 그리퍼 명령 = 실제 각도 + 이만큼 (비닐·종이 / 플라스틱)


def place(arm, res, cls, bins, log=print):
    """grasp() 결과(res)로 들고 있는 물체를 bins[cls] 위치에 놓고 그 위로 빠짐. 마지막 명령 각도를 돌려줌."""
    if cls not in bins:
        raise KeyError(f'수거 위치가 없는 종류: {cls} (bins: {list(bins)})')
    b = bins[cls]
    p = plan_place(res, b)
    w, c0 = res['wrist'], res['close']
    # 12/13 사용자: "들어 올려서 물체를 둘 때까지 소리 … 이동 과정에서도 요청 보낸 각도만큼 더 닫으려 해서"
    #   (task12_i 1라운드 비닐: 명령 169, 들어올린 뒤 실제 158 → 나르는 내내 11도를 더 밀며 소리)
    #   → 이동마다 그리퍼 실제 각도를 읽어 (실제 + HOLD_SOFT/HOLD_HARD) 로만 쥠. 닫기 명령(c0)보다 세게는 안 함.
    #   비닐처럼 나르는 중에도 눌려 더 닫히면 명령도 따라 올림 (줄이지는 않음 → 덜 쥐어 떨어뜨리지 않게)
    extra = HOLD_HARD if cls == 'plastic' else HOLD_SOFT
    st = {'c': None}

    def grip():
        try:
            g = arm.read_joint(6)
        except Exception:
            g = None
        if g is None and st['c'] is None:
            g = res.get('lift_real')
        if g is None:
            return st['c'] if st['c'] is not None else c0
        h = int(min(c0, g + extra))
        if st['c'] is None:
            if h != c0:
                log(f'나르는 동안 그리퍼: 지금 {g}도 → 명령 {c0} 대신 {h} (소리·부하 줄이기)')
            st['c'] = h
        elif h > st['c']:
            st['c'] = h                                      # 눌려 더 닫힘 → 따라감
        return st['c']
    log(f"{cls} → {b.get('color', '')} 수거 위치 (1번 {b['base']}, 색종이 가운데 {b['r']}cm, 놓는 곳 {p['r']}cm), 놓는 높이 {p['drop_z']}cm")
    move(arm, res['base'], res['r'], carry_z(res['r']), w, grip(), 500)      # 잡은 자리에서 위로
    zt = carry_z(CARRY_R)
    move(arm, res['base'], CARRY_R, zt, w, grip(), 500)                       # 높이 든 채 나르는 거리로
    move(arm, b['base'], CARRY_R, zt, w, grip(), p['turn_ms'])                # 높이 든 채 방향 돌림
    move(arm, b['base'], p['r'], p['carry_z'], w, grip(), 700)                # 수거 위치 위로
    move(arm, b['base'], p['r'], p['drop_z'], w, grip(), 500)                 # 내리기
    if st['c'] is not None and st['c'] != c0:
        log(f'나르는 동안 그리퍼 명령 {st["c"]} (닫기 명령 {c0})')
    cmd, _ = move(arm, b['base'], p['r'], p['drop_z'], w, DROP_OPEN, 400)     # 놓기
    log('그리퍼 열어 놓음')
    if cls == 'vinyl':
        # 12/13 사용자: 비닐이 그리퍼에 껴서 놓지 못함 → 활짝 벌리고 손목을 좌우로 흔들어 떨어뜨림
        for dw in (0, SHAKE_DEG, -SHAKE_DEG, SHAKE_DEG, -SHAKE_DEG, 0):
            move(arm, b['base'], p['r'], p['drop_z'], max(0, min(180, w + dw)), 10, 150)
        log('비닐: 활짝 벌리고 손목을 흔듦')
    cmd, _ = move(arm, b['base'], p['r'], p['carry_z'], w, DROP_OPEN, 500)    # 위로 빠짐
    return cmd


def check(bins):
    """로봇 없이 각 수거 위치에 닿는지와 예상 시간."""
    print(f'{"종류":8} {"색":6} {"1번":>4} {"거리":>5} {"나르는 높이":>9} {"놓는 높이(잡은 높이 -3 / -1 / 2)":>28} {"예상":>6}')
    for cls, b in bins.items():
        ok = 30 <= b['base'] <= 150
        try:
            zs = [b['drop_z']] * 3 if 'drop_z' in b else [drop_z(b['r'], g) for g in (-3.0, -1.0, 2.0)]
            p = plan_place({'base': 90, 'r': 15, 'grip_z': -3.0}, b)
            print(f"{cls:8} {b.get('color', ''):6} {b['base']:4} {b['r']:5} {p['carry_z']:9} "
                  f"{' / '.join(str(z) for z in zs):>28} {p['seconds']:5}s" + ('' if ok else '  ⚠️ 1번은 30~150만'))
        except Unreachable as e:
            print(f"{cls:8} {b.get('color', ''):6} {b['base']:4} {b['r']:5}  ❌ {e}")
    print('(예상 시간: 1번 90, 15cm에서 잡은 뒤 기준. 모델 높이에서 책상은 약 -4cm)')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cls', nargs='?', help='놓을 종류 (bins.json 의 이름)')
    ap.add_argument('--check', action='store_true', help='로봇 없이 위치·높이·시간만 계산')
    ap.add_argument('--grip-z', type=float, default=-3.0, help='잡은 높이 (모델 기준 cm)')
    a = ap.parse_args()
    bins = load_bins()
    if a.check or not a.cls:
        check(bins)
        return
    from capture_sweep import Arm
    from arm_ik import fk
    with open(os.path.join(HERE, 'results', 'step_state.json')) as f:
        q = json.load(f)                                   # grasp.py 가 들어올린 뒤 저장한 각도
    r, _, _ = fk(*q[1:4])
    res = {'base': q[0], 'r': round(r, 1), 'wrist': q[4], 'close': q[5], 'grip_z': a.grip_z}
    arm = Arm()
    t = time.time()
    place(arm, res, a.cls, bins)
    print(f'걸린 시간 {time.time() - t:.1f}s')


if __name__ == '__main__':
    main()
