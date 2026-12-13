"""몸통 바로 앞(관찰 자세 화면 아래 끝 15.3cm 보다 안쪽) 물체 잡기 시험.
12/13 사용자: "로봇 몸통의 바로 앞에는 못 봐?" + 기본자세 그리퍼 바로 아래 병 사진 → "지금 그대로 잡아봐"
- 관찰 자세는 이미 가장 숙인 자세이고 카메라 세로 시야가 17도라 화면이 15.3~28.2cm 만 보임
- 몸통 앞 보기 자세 NEAR_POSE (2·3·4번 108·0·0): 그리퍼를 더 세워 화면 약 11~21cm, 그리퍼 끝은 r 10.7 판 위 약 6.5cm
- 이 자세는 카메라 기울기가 달라 거리 표를 옮겨 쓸 수 없음 → 카메라 모델(실측 거리 표 + 1번 1도 17px 로 맞춤,
  오차 0.02cm)로 윤곽 점마다 판 위 위치를 계산해 가운데·긴 축 방향을 구하고 grasp() 로 잡음
사용: python near_grab.py [--bases 90] [--plan-only]"""
import argparse
import math
import time

import numpy as np

import auto_grasp as ag
from arm_ik import H0, L2, L3, L4

NEAR_POSE = (108, 0, 0)
NEAR_GRIP = 150                     # 둘러볼 때 그리퍼를 거의 닫아 손가락 폭을 줄임 (물체에 덜 닿게)
CAM = dict(d=-5.0, e=-2.5, delta=10.0, f=1604.0)   # 카메라 = 손목 관절 + d·그리퍼 방향 + e·수직, 광축은 그리퍼보다 delta 도 앞
H_MID = {'plastic': 3.0, 'paper': 2.0, 'vinyl': 0.5}   # 윤곽 점을 이 높이의 평면에 투영 (물체 높이의 절반쯤)
R_MAX = 22.0


def cam_pose(joints):
    j2, j3, j4 = joints
    a2 = math.radians(90 - j2)
    a3 = a2 + math.radians(90 - j3)
    a4 = a3 + math.radians(90 - j4)
    J4 = np.array([L2 * math.sin(a2) + L3 * math.sin(a3), H0 + L2 * math.cos(a2) + L3 * math.cos(a3)])
    u = np.array([math.sin(a4), math.cos(a4)])
    n = np.array([-u[1], u[0]])
    P = J4 + CAM['d'] * u + CAM['e'] * n
    return P, a4 - math.radians(CAM['delta'])


def pix_to_ground(px, py, joints, h=0.0):
    """화면 점(배열 가능) → 판 위(높이 h) 점의 (앞 거리 x, 오른쪽 s) cm. 오른쪽 = 1번 각도가 작아지는 쪽."""
    P, ang = cam_pose(joints)
    f = CAM['f']
    px, py = np.asarray(px, float), np.asarray(py, float)
    rx = math.sin(ang) + (py - 240) / f * math.cos(ang)
    rs = (px - 320) / f
    rz = math.cos(ang) - (py - 240) / f * math.sin(ang)
    r = np.full(px.shape, max(P[0], 5.0))
    for _ in range(4):                               # 판 높이가 거리마다 조금 달라 몇 번 고침
        zt = np.array([ag.table_at(float(v)) for v in np.atleast_1d(r).ravel()]).reshape(r.shape) + h
        t = (zt - P[1]) / rz
        x, s = P[0] + t * rx, t * rs
        r = np.hypot(x, s)
    return x, s


def plan_near(o, b, joints=NEAR_POSE):
    ys, xs = np.nonzero(o['mask'])
    if len(xs) > 4000:
        k = np.random.default_rng(0).choice(len(xs), 4000, replace=False)
        xs, ys = xs[k], ys[k]
    h = H_MID.get(o['name'], 2.0)
    x, s = pix_to_ground(xs, ys, joints, h)
    c = np.array([x.mean(), s.mean()])
    pts = np.stack([x, s], 1) - c
    w, v = np.linalg.eigh(np.cov(pts.T))
    ax = v[:, 1]                                     # 긴 축 (x, s)
    t = pts @ ax
    length, width = t.max() - t.min(), 4 * math.sqrt(max(w[0], 1e-6))
    pa, pb = c + t.min() * ax, c + t.max() * ax
    if pa[1] > pb[1]:
        pa, pb = pb, pa                              # pa = 왼쪽 끝, pb = 오른쪽 끝
    alpha = math.degrees(math.atan2(pa[0] - pb[0], pb[1] - pa[1]))   # 0 = 로봇 앞에 가로, + = 오른쪽 끝이 가까움
    notes = []
    if o.get('touches_bottom'):                      # 로봇 쪽이 화면 아래로 잘림 → 잡을 곳을 조금 로봇 쪽으로
        c = c - np.array([1.0, 0.0])
        notes.append('로봇 쪽이 화면 아래로 잘림 → 1cm 로봇 쪽')
    r = float(math.hypot(*c))
    if r < ag.R_MIN_GRASP:
        notes.append(f'{r:.1f}cm → 가장 가까이 잡는 {ag.R_MIN_GRASP}cm')
        c = c * (ag.R_MIN_GRASP / r)
        r = ag.R_MIN_GRASP
    bo = b - math.degrees(math.atan2(c[1], c[0]))
    al = alpha + (bo - b)                            # 잡을 1번 방향 기준으로 다시 잰 축 방향
    wrist = int(round(al)) % 180 if length / max(width, 0.1) >= 1.3 and o['name'] != 'vinyl' else 90
    return dict(base=int(round(bo)), r=round(r, 1), wrist=wrist, alpha=round(al, 1), length=round(length, 1),
                width=round(width, 1), notes=notes, h=h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bases', type=int, nargs='*', default=[90])
    ap.add_argument('--plan-only', action='store_true')
    ap.add_argument('--check', action='store_true', help='로봇 없이 카메라 모델만 확인 (관찰 자세 거리 표와 비교)')
    a = ap.parse_args()
    if a.check:
        tab = ag.load_table()
        for y in (0, 100, 240, 400, 458, 479):
            x, s = pix_to_ground([320], [y], ag.OBS)
            xn, _ = pix_to_ground([320], [y], NEAR_POSE)
            print(f'y={y:3d}: 관찰 자세 모델 {x[0]:5.1f} (표 {ag.y_to_r(y, tab):5.1f})  몸통 앞 자세 {xn[0]:5.1f}')
        return
    import run_wrist_task as R
    from grasp import GRIP_OPEN, grasp
    from place import load_bins, place
    ag.DETECTOR = R.YoloDetector(R.default_model(), ag.YOLO_CONF)
    ag.NAME_MAP.update(R.TASK1_NAME_MAP)
    bins = load_bins()
    robot = ag.Robot()
    ep = ag.Episode()
    home = [90, *ag.OBS, ag.OBS_WRIST, ag.OBS_GRIP]
    try:
        best = None
        for b in a.bases:
            robot.go([b, *NEAR_POSE, ag.OBS_WRIST, NEAR_GRIP], 1500)
            img = robot.frame()
            ep.save(f'near_b{b:03d}.jpg', img)
            objs = ag.find_objects(img, 0)
            for o in objs:
                print(f'  몸통 앞 1번 {b}: {ag.describe(o)}')
                if best is None or abs(o['cx'] - 320) < abs(best[1]['cx'] - 320):
                    best = (b, o, img)
        if best is None:
            print('몸통 앞에 물체 없음')
            return
        b, o, img = best
        p = plan_near(o, b)
        print(f"계획: {o['name']} 1번 {p['base']}, 거리 {p['r']}cm, 손목 {p['wrist']} (축 {p['alpha']}도, 길이 {p['length']} 폭 {p['width']}cm,"
              f" 높이 {p['h']}cm 평면으로 계산) {' / '.join(p['notes'])}")
        if not (ag.R_MIN_GRASP <= p['r'] <= R_MAX):
            print(f'거리 {p["r"]}cm 가 잡는 범위 밖 → 멈춤')
            return
        if a.plan_only:
            return
        cls = o['name']
        t0 = time.time()
        res = grasp(robot.arm, p['base'], p['r'], p['wrist'], 170, safe=True, open_angle=GRIP_OPEN,
                    gap_cm=ag.grip_gap(GRIP_OPEN), log=lambda s: print('  ' + s),
                    settle_hold=R.RIGID_SETTLE_HOLD if cls == 'plastic' else None)
        robot.cur = res['lifted']
        res['cls'] = cls
        ok, why, _ = ag.check_held(robot, res, ep, 1)
        print(('잡힘: ' if ok else '못 잡음: ') + why)
        if ok:
            robot.cur = place(robot.arm, res, cls, bins, log=lambda s: print('  ' + s))
            print(f'{cls} 놓음 {time.time() - t0:.1f}s')
        else:
            q = list(robot.cur)
            q[5] = GRIP_OPEN
            robot.go(q, 500)
    finally:
        robot.go(home, 1500)
        print('기본자세로 돌아감')
        robot.close()


if __name__ == '__main__':
    main()
