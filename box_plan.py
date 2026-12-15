"""잡을 점·방향 계산 — 실측 카메라 모델로 윤곽을 판 위 좌표로 바꿔 직접 계산 (auto_grasp.plan_grasp 가 씀).
12/13 Task 2 상자(종이팩·종이상자)용으로 만들었다가 같은 날 Task 1·2 모든 물체(비닐 제외, 세운 병·화면 아래 조각 제외)에 씀.
  box_plan:   길쭉한(상자 모양) 윤곽 → 짧은 쪽을 가로질러 닫고 긴 쪽 중간을 잡음. 길쭉하지 않으면 None
              (그때 plan_grasp 는 윤곽 전체를 판 위 좌표로 바꾼 가운데를 잡음: pix_to_ground)
  squat_plan: 키 큰 뭉툭한 물체(세운 컵): 로봇 쪽 가장자리 + 판 근처에서 잰 실제 반폭
12/13 사용자: "그리퍼가 회전했을 때 짧은 쪽을 잡아야 하고 긴 쪽의 중간을 잡는 게 가장 좋아"

기존 규칙(둥근 물체: 로봇 쪽 끝 + 반폭 / 긴 물체: 끝에서 5cm)이 처음 보는 큰 상자에서 틀린 이유:
  - 가까운 쪽 거리 표(calib_y_to_r.json 의 y 330 아래)는 컵 규칙에 맞춘 옛 값이라 실측보다 최대 3.3cm 가까움 → 그리퍼가 로봇 쪽으로 치우침
  - 화면보다 큰 물체는 로봇 쪽 끝이 화면 밖 → 짐작한 끝을 기준으로 잡아 긴 쪽 중간이 아닌 끝 근처
  - 윤곽에 윗면 + 로봇 쪽 옆면이 함께 들어가 폭·방향이 틀림

여기서는:
  1) 윤곽 다각형의 변(화면 테두리에 걸린 변 제외)을 판 위 방향으로 바꿔, 길이로 가중한 가장 많은 방향 = 긴 변 방향
  2) 닫는 방향 = 그 직각 (짧은 쪽을 가로지름)
  3) 긴 쪽: 보이는 부분의 중간
  4) 짧은 쪽: 로봇 쪽 가장자리(판에 닿은 변이라 거리가 정확) + min(윤곽 폭의 절반, 그리퍼 간격/2 - 0.5cm)
     (윗면은 높이만큼 멀리 보여 윤곽 폭이 실제보다 큼 → 가까운 손가락이 가장자리 0.5cm 밖에 내려오게)
카메라 모델: 손목 관절 + d·그리퍼 방향 + e·수직, 광축은 그리퍼보다 delta 도 앞, 초점 f px (실측 거리 표 + 1번 1도 17px 에 맞춤, 오차 0.02cm)"""
import json
import math
import os

import cv2
import numpy as np

from arm_ik import H0, L2, L3

HERE = os.path.dirname(os.path.abspath(__file__))
CAM = dict(d=-5.0, e=-2.5, delta=10.0, f=1604.0)
FRAME_W, FRAME_H = 640, 480
CAM_H_ABOVE = 27.7          # 관찰 자세에서 카메라의 판 위 높이(cm)
EDGE_PX = 4                 # 화면 테두리에서 이만큼 안의 점은 '화면에 잘린 점'
MIN_EDGE_CM = 2.0           # 이보다 짧은 변은 방향 계산에서 뺌
MIN_DOMINANT = 0.45         # 가장 많은 방향(±15도)의 변 길이가 전체의 이 비율 이상이어야 '상자 모양'
MIN_ELONG = 1.25            # 긴 쪽 / 짧은 쪽(가까운 손가락 규칙으로 줄인 폭) 이 이 이상이어야 적용
NEAR_OUT_CM = 0.5           # 가까운 손가락이 로봇 쪽 가장자리에서 이만큼 밖에 내려옴
BAND_CM = 1.2               # 짧은 쪽 폭을 재는 띠의 반폭 (긴 쪽 중간 ± 이만큼)
RADIAL_AXIS = 0.7           # 긴 변 방향의 앞뒤 성분이 이 이상이면 '앞뒤로 긴 모양' → 높이 때문에 늘어난 것인지 확인
TALL_H_MAX = 6.0            # 높이 짐작의 상한(cm): 판 근처 폭만큼 높다고 보되 이 이하
SQUAT_BAND_CM = 3.0         # 로봇 쪽 가장자리에서 이만큼까지의 띠에서 실제 폭을 잼 (판에 가까워 높이 영향이 작음)
SQUAT_MID_CM = 1.0          # 좌우 가운데 ± 이만큼에서 로봇 쪽 가장자리를 찾음
SQUAT_HALF_MAX = 0.5        # 반폭 상한 = 그리퍼 간격/2 + 이만큼
SQUAT_CUT_MAX = 0.5         # 화면 맨 아래 줄 폭 / 최대 폭 이 이 이상이면 '아래로 깊이 잘림' → 새 규칙을 쓰지 않음

_FLOOR = None


def _floor(r):
    global _FLOOR
    if _FLOOR is None:
        p = os.path.join(HERE, 'table_floor.json')
        d = json.load(open(p)) if os.path.exists(p) else {'r': [9.0, 24.0], 'z': [-1.5, -1.5]}
        _FLOOR = (np.array(d['r'], float), np.array(d['z'], float))
    return np.interp(r, _FLOOR[0], _FLOOR[1])


def cam_pose(joints):
    j2, j3, j4 = joints
    a2 = math.radians(90 - j2)
    a3 = a2 + math.radians(90 - j3)
    a4 = a3 + math.radians(90 - j4)
    J4 = np.array([L2 * math.sin(a2) + L3 * math.sin(a3), H0 + L2 * math.cos(a2) + L3 * math.cos(a3)])
    u = np.array([math.sin(a4), math.cos(a4)])
    n = np.array([-u[1], u[0]])
    return J4 + CAM['d'] * u + CAM['e'] * n, a4 - math.radians(CAM['delta'])


def pix_to_ground(px, py, joints):
    """화면 점(배열) → 판 위 점 (앞 거리 x: 로봇 축에서, 오른쪽 s). 오른쪽 = 1번 각도가 작아지는 쪽."""
    P, ang = cam_pose(joints)
    f = CAM['f']
    px, py = np.asarray(px, float), np.asarray(py, float)
    rx = math.sin(ang) + (py - FRAME_H / 2) / f * math.cos(ang)
    rs = (px - FRAME_W / 2) / f
    rz = math.cos(ang) - (py - FRAME_H / 2) / f * math.sin(ang)
    r = np.full(px.shape, 18.0)
    for _ in range(3):
        t = (_floor(r) - P[1]) / rz
        x, s = P[0] + t * rx, t * rs
        r = np.hypot(x, s)
    return x, s


def squat_plan(mask, view_base, joints, gap_cm=6.0):
    """키 큰 뭉툭한 물체(세운 컵 등): 로봇 쪽 가장자리(판에 닿은 곳이라 거리가 정확) + 판 근처에서 잰 실제 폭의 절반, 손가락은 좌우로.
    12/13 사용자 직접 실행(193420): 세운 컵을 5번 모두 컵보다 먼 곳(3~5cm)에서 닫음 — 카메라가 비스듬히 봐서 컵 윗부분이
    높이만큼 먼 곳에 찍히는데, 그 늘어난 모양을 '앞뒤로 긴 물체'로 보고 가운데를 잡았기 때문. 높이를 모르면 먼 쪽 끝은 믿을 수 없음.
    저장 사진 16장: 성공 3번은 이 값과 -0.3·-0.3·+1.3cm, 실패는 +1.9cm 이상 먼 곳."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 50:
        return None
    step = max(1, len(xs) // 8000)
    xs, ys = xs[::step], ys[::step]
    gx, gs = pix_to_ground(xs, ys, joints)
    s_lo, s_hi = np.percentile(gs, [1, 99])
    mid = np.abs(gs - (s_lo + s_hi) / 2) <= SQUAT_MID_CM
    if mid.sum() < 10:
        return None
    x_near = float(np.percentile(gx[mid], 1))
    band = gx <= x_near + SQUAT_BAND_CM
    b_lo, b_hi = np.percentile(gs[band], [1, 99])
    w_bot = float(b_hi - b_lo)
    half = min(w_bot / 2, gap_cm / 2 + SQUAT_HALF_MAX)
    xc, sc = x_near + half, float((b_lo + b_hi) / 2)
    r = float(math.hypot(xc, sc))
    dbase = -math.degrees(math.atan2(sc, xc))
    near_cut = bool(ys.max() >= FRAME_H - 1 - EDGE_PX)
    rows = mask.astype(bool).sum(axis=1)
    cut_ratio = float(rows[FRAME_H - 1 - EDGE_PX:].max()) / max(float(rows.max()), 1.0)
    k = int(np.argmin((gx - xc) ** 2 + (gs - sc) ** 2))
    notes = ['키 큰 뭉툭한 물체로 봄 (세운 컵 등)',                     # box_plan 이 이유를 붙여 바꿔 씀
             f'로봇 쪽 가장자리 {x_near:.1f}cm + 실제 반폭 {half:.1f}cm (판 근처 폭 {w_bot:.1f}cm) → 거리 {r:.1f}cm, 1번 {view_base + dbase:.1f}, 손가락은 좌우로 닫음 (손목 90)']
    if near_cut:
        notes.append('로봇 쪽 가장자리가 화면 아래로 잘림 → 보이는 끝을 가장자리로 봄 (실제는 더 가까울 수 있음)')
    return dict(r=round(r, 1), base=view_base + dbase, wrist=90, img_pt=(float(xs[k]), float(ys[k])), img_angle=-dbase,
                width=round(w_bot, 1), near_cut=near_cut, squat=True, cut_ratio=round(cut_ratio, 2), notes=notes)


def box_plan(mask, view_base, joints, gap_cm=6.0, tall=False):
    """상자 모양이면 dict(r, base, wrist, img_pt, img_angle, width, near_cut, notes), 아니면 None.
    tall: 앞뒤로 긴 모양이 높이 때문에 늘어난 것인지 확인 (플라스틱) → 그렇다면 squat_plan 결과(squat=True)."""
    m8 = mask.astype(np.uint8)
    cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    poly = cv2.approxPolyDP(c, 5.0, True)[:, 0, :].astype(float)
    if len(poly) < 3:
        return None

    def on_border(p):
        return p[0] <= EDGE_PX or p[0] >= FRAME_W - 1 - EDGE_PX or p[1] <= EDGE_PX or p[1] >= FRAME_H - 1 - EDGE_PX
    gx, gs = pix_to_ground(poly[:, 0], poly[:, 1], joints)
    edges = []
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        if on_border(poly[i]) and on_border(poly[j]):
            continue                                        # 화면 테두리를 따라가는 변 (물체의 변이 아님)
        dx, ds = gx[j] - gx[i], gs[j] - gs[i]
        ln = math.hypot(dx, ds)
        if ln < MIN_EDGE_CM:
            continue
        edges.append((math.degrees(math.atan2(dx, ds)) % 180.0, ln))   # 판 위 방향: 0 = 좌우, 90 = 앞뒤
    if not edges:
        return None
    total = sum(ln for _, ln in edges)

    def near(a, b, tol):
        d = abs(a - b) % 180
        return min(d, 180 - d) <= tol
    best = max(range(0, 180, 5), key=lambda a0: sum(ln for a, ln in edges if near(a, a0, 15)))
    w = sum(ln for a, ln in edges if near(a, best, 15))
    if w / total < MIN_DOMINANT:
        return None
    # 그 방향 근처 변들의 가중 평균 (180도 주기)
    sx = sum(ln * math.cos(math.radians(2 * a)) for a, ln in edges if near(a, best, 15))
    sy = sum(ln * math.sin(math.radians(2 * a)) for a, ln in edges if near(a, best, 15))
    phi = (math.degrees(math.atan2(sy, sx)) / 2) % 180.0                 # 긴 변 방향 (판 위)
    eL = np.array([math.sin(math.radians(phi)), math.cos(math.radians(phi))])     # (x, s)
    eA = np.array([eL[1], -eL[0]])                                            # 직각
    if eA[0] < 0:
        eA = -eA                                                              # 앞(로봇에서 먼 쪽)을 향하게

    ys, xs = np.nonzero(mask)
    step = max(1, len(xs) // 6000)
    xs, ys = xs[::step], ys[::step]
    px_, ps_ = pix_to_ground(xs, ys, joints)
    P = np.stack([px_, ps_], 1)
    t, a = P @ eL, P @ eA
    cut = (xs <= EDGE_PX) | (xs >= FRAME_W - 1 - EDGE_PX) | (ys <= EDGE_PX) | (ys >= FRAME_H - 1 - EDGE_PX)
    t_mid = (t.min() + t.max()) / 2
    band = np.abs(t - t_mid) <= BAND_CM
    if band.sum() < 20:
        return None
    a_lo, a_hi = float(a[band].min()), float(a[band].max())
    span = a_hi - a_lo
    near_cut = bool(cut[band][np.argsort(a[band])[:8]].any())               # 로봇 쪽 가장자리가 화면에 잘렸나
    radial = abs(eA[0])                                                      # 닫는 방향의 앞뒤 성분 (1 = 앞뒤로 닫음)
    # 앞뒤로 닫을 때는 윤곽 폭이 높이만큼 부풀어 있어 '로봇 쪽 가장자리 + (간격/2 - 0.5)', 좌우로 닫을 때는 부풀지 않으니 윤곽 폭의 가운데
    half = (1 - radial) * (span / 2) + radial * min(span / 2, gap_cm / 2 - NEAR_OUT_CM)
    length = float(t.max() - t.min())
    if length < MIN_ELONG * (2 * half):
        return None
    if tall and abs(eL[0]) >= RADIAL_AXIS:
        # 앞뒤로 긴 모양인데 높이 때문일 수 있음: 비스듬히 내려다봐서 윗부분이 높이만큼 먼 곳에 찍힘 (세운 컵: 4~6cm 늘어남)
        # 판 근처 폭만큼 높다고 보고(상한 TALL_H_MAX) 그만큼 뺀 길이가 길쭉하지 않으면 → 로봇 쪽 가장자리 기준 (squat_plan)
        # 단, 화면 아래로 깊이 잘린 물체(아래 줄 폭이 최대 폭의 절반 이상)는 로봇 쪽 가장자리를 모르고 실제로 긴 물체일 수 있어 그대로
        sq = squat_plan(mask, view_base, joints, gap_cm)
        if sq is not None and sq['cut_ratio'] < SQUAT_CUT_MAX:
            Pc, _ = cam_pose(joints)
            cam_h = float(Pc[1] - _floor(18.0))
            stretch = abs(eL[0]) * (float(P[:, 0].max()) - float(Pc[0])) * min(sq['width'], TALL_H_MAX) / cam_h
            if length - stretch < MIN_ELONG * (2 * half):
                sq['notes'][0] = (f'키 큰 뭉툭한 물체로 봄 (세운 컵 등): 앞뒤로 {length:.1f}cm 로 보이지만 높이 때문에 최대 {stretch:.1f}cm 늘어난 것일 수 있어'
                                  f' 길쭉하다고 볼 수 없음 (긴 변 방향 {phi:.0f}도)')
                return sq
    notes = []
    if near_cut:
        # 로봇 쪽 가장자리가 안 보임 → 먼 쪽 가장자리에서 (보이는 폭의 절반) 만큼 안쪽 (정확도 낮음)
        ac = a_lo + span / 2
        notes.append('로봇 쪽 가장자리가 화면에 잘림 → 보이는 폭의 가운데')
    else:
        ac = a_lo + half
    pc = t_mid * eL + ac * eA                                                # 판 위 잡는 점 (x, s)
    r = float(math.hypot(pc[0], pc[1]))
    dbase = -math.degrees(math.atan2(pc[1], pc[0]))                          # 오른쪽(s>0)이면 1번 각도가 작아짐
    theta = math.degrees(math.atan2(-eA[0], eA[1]))                          # 닫는 방향의 화면식 각도 (0 = 좌우, 아래쪽이 +)
    theta = ((theta + 90) % 180) - 90
    wrist = int(round(90 + theta + dbase)) % 180
    k = int(np.argmin((P[:, 0] - pc[0]) ** 2 + (P[:, 1] - pc[1]) ** 2))      # 그림용: 잡는 점에 가장 가까운 윤곽 안 화소
    cut_ends = bool(cut[np.argsort(t)[:8]].any() or cut[np.argsort(t)[-8:]].any())
    notes.insert(0, f"상자 모양: 긴 변 방향 {phi:.0f}도(판 위, 0=좌우·90=앞뒤), 길이 {length:.1f}cm{'(화면에 잘림)' if cut_ends else ''} → "
                    f"짧은 쪽을 가로질러 닫음 (손목 {wrist}), 긴 쪽은 보이는 부분의 중간")
    notes.insert(1, f"짧은 쪽: 로봇 쪽 가장자리 + {half:.1f}cm (윤곽 폭 {span:.1f}cm, 앞뒤 성분 {radial:.2f}) → 거리 {r:.1f}cm, 1번 {view_base + dbase:.1f}")
    return dict(r=round(r, 1), base=view_base + dbase, wrist=wrist, img_pt=(float(xs[k]), float(ys[k])), img_angle=theta,
                width=round(2 * half if not near_cut else span, 1), near_cut=near_cut, notes=notes)
