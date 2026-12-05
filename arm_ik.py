#!/usr/bin/env python3
"""
DofBot 평면 기구학 (팔이 뻗은 방향의 거리 r, 탁자 위 높이 z, 단위 cm)

각도 규칙 (실제 관찰로 확인):
  2·3·4번이 모두 90이면 팔이 똑바로 위. 2번이 90보다 크면 뒤로 젖혀짐.
  각 링크의 수직 기준 각도(앞쪽 +): a2 = 90 - j2, a3 = a2 + (90 - j3), a4 = a3 + (90 - j4)
  a4 = 180 이면 그리퍼가 똑바로 아래를 봄.

  python3 arm_ik.py fk 120 0 1          # 관절 → 그리퍼 끝 위치
  python3 arm_ik.py ik 19 2.5           # 그리퍼 끝 위치 → 관절 (그리퍼가 최대한 아래를 보게)
"""
import math
import sys

from capture_sweep import LIMITS

H0 = 10.75    # 탁자 ~ 어깨 축 높이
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


if __name__ == '__main__':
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
