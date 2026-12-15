#!/usr/bin/env python3
"""
DofBot 평면 기구학 (팔이 뻗은 방향의 거리 r, 높이 z, 단위 cm)
z 는 모델 기준 높이. 실제 판(우드락)은 모델 z 0 보다 약 0.9~2cm 아래 (거리마다 다름, table_floor.json 실측)

각도 규칙 (실제 관찰로 확인):
  2·3·4번이 모두 90이면 팔이 똑바로 위. 2번이 90보다 크면 뒤로 젖혀짐.
  각 링크의 수직 기준 각도(앞쪽 +): a2 = 90 - j2, a3 = a2 + (90 - j3), a4 = a3 + (90 - j4)
  a4 = 180 이면 그리퍼가 똑바로 아래를 봄.

  python3 arm_ik.py fk 120 0 1          # 관절 → 그리퍼 끝 위치
  python3 arm_ik.py ik 19 2.5           # 그리퍼 끝 위치 → 관절 (그리퍼가 최대한 아래를 보게)
"""
import math
import sys

# 관절별 허용 범위 (도). capture_sweep.Arm.write6 가 보낼 때 이 범위로 자르고, ik 는 이 안의 해만 돌려줌
LIMITS = {
    1: (30, 150),   # 바닥 회전
    2: (40, 150),   # 어깨
    3: (0, 120),    # 팔꿈치
    4: (0, 120),    # 손목 위아래
    5: (0, 180),    # 손목 회전
    6: (10, 170),   # 그리퍼 (작을수록 벌어짐, 클수록 닫힘)
}

H0 = 10.75    # 모델 z 0 ~ 어깨 축 높이 (실제 판까지는 table_floor.json 만큼 더)
L2 = 8.285    # 어깨 ~ 팔꿈치
L3 = 8.285    # 팔꿈치 ~ 손목
L4 = 17.375   # 손목 ~ 그리퍼 끝


def fk(j2, j3, j4):
    a2 = math.radians(90 - j2)
    a3 = a2 + math.radians(90 - j3)
    a4 = a3 + math.radians(90 - j4)
    r = L2 * math.sin(a2) + L3 * math.sin(a3) + L4 * math.sin(a4)
    z = H0 + L2 * math.cos(a2) + L3 * math.cos(a3) + L4 * math.cos(a4)
    return r, z, math.degrees(a4)


def ik(r, z, prefer_a4=180):
    """그리퍼 끝을 (r, z)에 두는 관절 각도. 그리퍼 각도 a4는 prefer_a4에 가장 가까운 것을 고름."""
    best = None
    for a4d in range(90, 231):                     # 그리퍼 방향 후보 (90=앞, 180=아래)
        a4 = math.radians(a4d)
        wr = r - L4 * math.sin(a4)                 # 손목 위치
        wz = z - L4 * math.cos(a4) - H0
        d2 = wr * wr + wz * wz
        c = (d2 - L2 * L2 - L3 * L3) / (2 * L2 * L3)
        if abs(c) > 1:
            continue
        for sgn in (1, -1):                        # 팔꿈치 위/아래
            q3 = sgn * math.acos(c)                 # a3 - a2
            # 수직 기준 각도로 풀기: 손목 = L2*(sin a2, cos a2) + L3*(sin a3, cos a3)
            phi = math.atan2(wr, wz)
            a2 = phi - math.atan2(L3 * math.sin(q3), L2 + L3 * math.cos(q3))
            a3 = a2 + q3
            j2 = 90 - math.degrees(a2)
            j3 = 90 - math.degrees(a3 - a2)
            j4 = 90 - math.degrees(a4 - a3)
            js = [round(j2), round(j3), round(j4)]
            ok = all(LIMITS[k][0] <= v <= LIMITS[k][1] for k, v in zip((2, 3, 4), js))
            if not ok:
                continue
            score = abs(a4d - prefer_a4)
            if best is None or score < best[0]:
                best = (score, js, a4d)
    return None if best is None else (best[1], best[2])


def ik_fixed(r, z, a4d):
    """그리퍼 방향을 a4d로 고정하고 끝을 (r, z)에 두는 관절 각도. 허용 범위 밖이면 None."""
    a4 = math.radians(a4d)
    wr = r - L4 * math.sin(a4)
    wz = z - L4 * math.cos(a4) - H0
    c = (wr * wr + wz * wz - L2 * L2 - L3 * L3) / (2 * L2 * L3)
    if abs(c) > 1:
        return None
    for sgn in (1, -1):
        q3 = sgn * math.acos(c)
        a2 = math.atan2(wr, wz) - math.atan2(L3 * math.sin(q3), L2 + L3 * math.cos(q3))
        a3 = a2 + q3
        js = [round(90 - math.degrees(a2)), round(90 - math.degrees(a3 - a2)), round(90 - math.degrees(a4 - a3))]
        if all(LIMITS[k][0] <= v <= LIMITS[k][1] for k, v in zip((2, 3, 4), js)):
            return js
    return None


def vertical_angle(r, z_top, z_bottom, max_tilt=8):
    """z_top~z_bottom 전 구간을 같은 그리퍼 방향으로 내려갈 수 있는 각도 중 수직(180)에 가장 가까운 것."""
    zs = [z_top - 0.5 * i for i in range(int((z_top - z_bottom) / 0.5) + 1)]
    for d in range(0, max_tilt + 1):
        for a in (180 - d, 180 + d):
            if all(ik_fixed(r, z, a) for z in zs):
                return a
    return None


def finger_dz(a4d, wrist, gap_cm):
    """그리퍼가 수직(180)에서 기울었을 때 두 손가락 끝의 높이 차 (cm).
    기울기는 팔이 뻗은 방향(로봇 앞뒤)으로만 생김. 손가락이 닫히는 방향이
      앞뒤(손목 0 또는 180)면 높이 차 최대 → 한 손가락만 먼저 바닥에 닿음 (11/27 USB 실패 원인)
      좌우(손목 90, 접선 방향)면 높이 차 0 → 기울어져도 두 손가락이 같이 닿음
    (손목 90 = 화면 가로 방향으로 잡음. auto_grasp: wrist = 90 + 짧은 변 각도)"""
    return gap_cm * abs(math.sin(math.radians(a4d - 180))) * abs(math.sin(math.radians(wrist - 90)))


def lowest_reach(r, z_from, z_min, step=0.5):
    """z_from부터 step씩 내려가며 ik가 풀리는 가장 낮은 높이와 그 구간의 최대 기울기(도)."""
    z, low, tilt = z_from, None, 0
    while z >= z_min - 1e-9:
        res = ik(r, z)
        if res is None:
            break
        low, tilt = z, max(tilt, abs(res[1] - 180))
        z -= step
    return low, tilt


def descent_plan(r, tops, z_min, wrist, gap_cm, max_vertical_tilt=8, max_tilt=45, *, dz_max):
    """거리 r에서 내려가는 방법을 정함 → dict(mode, a4, top, floor, tilt, dz, why).
      vertical:  그리퍼를 수직(±8도) 한 방향으로 고정 (약 10~16cm)
      tilt:      수직은 안 되지만 한 방향(최대 45도 기울기)으로 고정 가능 + 손가락이 좌우로 닫혀 높이 차가 작음
      tilt_var:  한 방향 고정도 안 됨 (약 20cm 이상) → 높이마다 수직에 가장 가까운 각도. 손가락 높이 차가 작을 때만
      None:      못 잡음 (why에 이유)
    floor: 내려갈 수 있는 가장 낮은 높이 (tilt_var는 먼 거리에서 책상까지 못 내려갈 수 있음)
    wrist·gap_cm·dz_max 는 부르는 곳(grasp.plan_descent)이 늘 넘김. 예전 기본값(손목 90, 6.0cm, 0.6cm)은 12/11 이전 값이라 뺌"""
    for t in tops:
        a = vertical_angle(r, t, z_min, max_vertical_tilt)
        if a is not None:
            return {'mode': 'vertical', 'a4': a, 'top': t, 'floor': z_min, 'tilt': abs(a - 180), 'dz': 0.0, 'why': ''}
    why = []
    for t in tops:
        a = vertical_angle(r, t, z_min, max_tilt)
        if a is not None:
            dz = finger_dz(a, wrist, gap_cm)
            if dz <= dz_max:
                return {'mode': 'tilt', 'a4': a, 'top': t, 'floor': z_min, 'tilt': abs(a - 180), 'dz': round(dz, 2),
                        'why': ''}
            why.append(f'그리퍼가 {abs(a - 180)}도 기울어 두 손가락 높이 차 {dz:.1f}cm')
            break
    else:
        low, tilt = lowest_reach(r, tops[0], z_min)
        if low is None:
            return {'mode': None, 'a4': None, 'top': None, 'floor': None, 'tilt': None, 'dz': None,
                    'why': f'거리 {r}cm: 팔이 닿지 않음'}
        dz = finger_dz(180 + tilt, wrist, gap_cm)
        if dz <= dz_max:
            return {'mode': 'tilt_var', 'a4': None, 'top': tops[0], 'floor': low, 'tilt': tilt, 'dz': round(dz, 2),
                    'why': ''}
        why.append(f'그리퍼가 최대 {tilt}도 기울어 두 손가락 높이 차 {dz:.1f}cm')
    why.append(f'손목 {wrist}: 손가락이 좌우로 닫히도록(손목 90 근처) 물체가 놓여야 기울여 잡을 수 있음')
    return {'mode': None, 'a4': None, 'top': None, 'floor': None, 'tilt': None, 'dz': None, 'why': ', '.join(why)}


if __name__ == '__main__':
    if len(sys.argv) < 4 or sys.argv[1] not in ('fk', 'ik') or (sys.argv[1] == 'fk' and len(sys.argv) < 5):
        raise SystemExit('사용: python3 arm_ik.py fk J2 J3 J4  또는  python3 arm_ik.py ik R Z')
    if sys.argv[1] == 'fk':
        r, z, a4 = fk(*map(float, sys.argv[2:5]))
        print(f'그리퍼 끝: 앞으로 {r:.1f}cm, 높이 {z:.1f}cm, 방향 {a4:.0f}도 (180=똑바로 아래)')
    else:
        res = ik(float(sys.argv[2]), float(sys.argv[3]))
        if res is None:
            print('닿을 수 없음')
        else:
            (j2, j3, j4), a4 = res
            r, z, _ = fk(j2, j3, j4)
            print(f'관절 2,3,4 = {j2}, {j3}, {j4}  그리퍼 방향 {a4}도  (확인: r={r:.1f} z={z:.1f})')
