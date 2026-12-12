#!/usr/bin/env python3
"""
모델 없이(규칙만으로) 책상 위 물체를 찾아서 잡기

11/27~11/30에 Claude가 사진을 보며 손으로 한 과정을 그대로 규칙으로 옮긴 것.
  ① 관찰 자세 [1번, 120, 0, 1]에서 1번을 45~135도로 돌리며 물체 찾기 (책상 색과 다른 영역 + 윤곽선)
  ② 가장 가까운 물체를 화면 가운데로 (1번 1도 ≈ 화면 17px)
  ③ 화면 y 위치 → 거리 r (기준점 표, 보정으로 늘릴 수 있음)
  ④ 최소 외접 사각형으로 짧은 변 방향 → 손목 = 90 + 짧은 변 각도, 폭 → 그리퍼 닫는 각도
     벌리는 폭 = 물체 폭 + 양쪽 1cm, 단 옆 물체에 손가락이 닿지 않는 만큼까지만 (안 되면 다른 물체)
  ⑤ grasp.py: 8cm부터 닿는지 확인하며 내려가다가 수직 고정 → 닿으면 닫고 들어올리기
  ⑥ 잡혔는지 확인: 그리퍼가 덜 닫혔거나, 팔을 10도 돌려도 물체가 화면 같은 자리에 남으면 성공
  ⑦ 실패하면 다시 찾아서 한 번 더 (높은 물체였으면 거리 보정)

실행:
  python3 auto_grasp.py                    # 찾기 → 잡기 → 확인 (실패하면 1번 더)
  python3 auto_grasp.py --place-back       # 잡은 뒤 그 자리에 다시 내려놓기
  python3 auto_grasp.py --base 110         # 둘러보지 않고 1번 110 방향만 보기
  python3 auto_grasp.py --close-px 21      # 물체가 하나뿐이고 흰 물체가 조각나서 보일 때
  python3 auto_grasp.py --plan-only        # 찾고 계산만 하고 잡지 않음 (처음 시험할 때 추천)
  python3 auto_grasp.py --image a.jpg      # 로봇 없이: 관찰 자세에서 찍은 사진 한 장으로 계산만
  python3 auto_grasp.py --model train/ncnn_wrist_v4/480x640_ncnn_model   # 물체 고르기를 YOLO로 (종류도 표시)
  python3 auto_grasp.py --model ... --image a.jpg --base 90                # 로봇 없이 YOLO로 계산만
  python3 auto_grasp.py calib 13.0         # 거리 보정: 납작한 물체를 로봇 중심에서 13.0cm에 두고 실행
결과: results/auto/ep_날짜시간/ (둘러본 사진, 목표 표시 사진, 확인 사진, result.json)
      results/auto_grasp_log.jsonl (시도마다 한 줄)
"""
import argparse
import json
import math
import os
import time
from datetime import datetime

import cv2
import numpy as np

from grasp import plan_descent

HERE = os.path.dirname(os.path.abspath(__file__))
CALIB_FILE = os.path.join(HERE, 'calib_y_to_r.json')
OUT_DIR = os.path.join(HERE, 'results', 'auto')

# ================= 설정 (근거는 대화 기록 11/27~11/30) =================
OBS = (120, 0, 1)            # 관찰 자세 2·3·4번. 그리퍼 끝은 약 12cm 앞, 7cm 높이
OBS_WRIST, OBS_GRIP = 90, 10
SCAN_BASES = list(range(45, 136, 15))   # 135도 넘으면 다른 책상이 보임
BASE_RANGE = (30, 150)       # capture_sweep.LIMITS[1]
FRAME_W, FRAME_H = 640, 480
PX_PER_DEG = 17.0            # 1번 1도 ≈ 화면 17px (11/27 스캔)
CENTER_TOL_PX = 15
CENTER_ITERS = 3

# 관찰 자세에서 화면 y(px) → 로봇 회전축에서 거리 r(cm). 납작한 물체 기준
#   (458, 12.5) USB 성공 11/27 / (400, 15.0) 종이 상자 성공 11/27 / (286, 20.7) USB 위치(사용자 관찰)
# calib_y_to_r.json에 기준점이 2개 이상 있으면 그것을 대신 씀
Y_TO_R = [(286, 20.7), (400, 15.0), (458, 12.5)]
# 높이 h인 물체의 윗면은 실제보다 멀리 계산됨 → r = r_평면 - (r_평면 - CAM_R) * h / CAM_Z
# (종이: 화면 가운데 y=240, 높이 약 4cm, 실제 18cm로 맞춘 값)
CAM_R, CAM_Z = 6.0, 13.0
R_MAX = 16.0                 # 그리퍼를 수직으로 세워 내릴 수 있는 가장 먼 거리 (그 밖은 기울여 잡기, grasp.plan_descent)
TABLE_Z = -4.0               # 모델 높이에서 책상 (처짐·링크 오차로 -4 ~ -4.5)
PX_PER_CM_K = 635.0          # 화면 px/cm ≈ K / r  (USB 2cm ≈ 100px @ r 12.5)
NARROW_CM, MAX_WIDTH_CM = 3.0, 6.5   # 그리퍼 최대로 벌리면 약 6cm
CLOSE_NARROW, CLOSE_NORMAL = 165, 120
STALL_DEG = 4                # 닫기 명령보다 이만큼 덜 닫히면 무언가 잡음 (단단한 물체만)
ELONGATED = 1.3              # 긴 변/짧은 변 비율이 이보다 크면 '긴 물체' (끝부분 잡기 규칙 적용)
WRIST_RATIO = 1.1            # 이보다 크면 손목을 짧은 변에 맞춤. 둥근 물체는 돌려도 손해 없어서 낮게
                             # (11/27 흰 상자는 일부만 검출돼 비율 1.16 → 1.3 기준이면 손목 90으로 틀림)
GRIP_MARGIN_CM = 1.5         # 긴 물체의 끝을 잡을 때 끝에서 이만큼 안쪽
BOTTOM_PICK_Y = 455          # 화면 아래로 잘린 물체는 이 높이(로봇 쪽 끝 근처)를 잡음
DET_THR = 28                 # 책상 색과의 차이 기준 (Lab). 흰 물체를 못 찾으면 낮추기
MIN_AREA = 2500
CLOSE_PX = 11                # 윤곽 잇기 크기. 21이면 흰 상자가 안 갈라지지만 0.6cm 간격 물체가 합쳐짐
NEAR_Y = 300                 # 물체 아래끝이 이보다 위(먼 곳)면 무시 (책상 밖 배경 제거)
# 그리퍼 각도 → 두 손가락 사이 간격(cm). 작을수록 넓게 벌어짐
#   (101, 5.5) 상자 5.5cm를 잡고 멈춘 각도 / (157, 2.0) USB 2cm를 잡고 멈춘 각도 (11/27)
#   (10, 6.0) "최대로 벌려도 약 6cm"는 추정값. (170, 0.5)도 추정. → 자로 재서 고칠 것
GRIP_GAP = [(10, 6.0), (101, 5.5), (157, 2.0), (170, 0.5)]
OPEN_MARGIN_CM = 1.0         # 물체 양쪽에 두는 여유 (내려가다 물체를 밀지 않게)
MIN_MARGIN_CM = 0.3          # 옆 물체 때문에 여유가 이보다 작아지면 그 물체는 건너뜀
FINGER_CM = 0.8              # 손가락 한 개 두께 (닫히는 방향). 추정값
NEIGHBOR_SAFE_CM = 0.5       # 손가락 바깥면과 옆 물체 사이에 남길 거리
FINGER_BAND_CM = 1.0         # 손가락 폭의 절반 (긴 변 방향으로 이만큼 범위의 옆 물체를 봄)
HOLD_IOU = 0.5
HOLD_X = (160, 480)          # 잡힌 물체로 볼 화면 x 범위
CHECK_ROT = 10               # 잡혔는지 확인할 때 1번을 돌리는 각도
MAX_ATTEMPTS = 2
# =====================================================================


# ---------- 거리 환산 ----------
def load_table():
    if os.path.exists(CALIB_FILE):
        with open(CALIB_FILE) as f:
            pts = [tuple(p) for p in json.load(f)]
        if len(pts) >= 2:
            return sorted(pts)
    return sorted(Y_TO_R)


def y_to_r(y, table):
    """화면 y → 거리. 표 사이는 직선으로 잇고, 표 밖은 끝 구간의 기울기로 연장."""
    ys = [p[0] for p in table]
    i = 0 if y < ys[0] else len(table) - 2 if y >= ys[-1] else max(j for j in range(len(ys) - 1) if ys[j] <= y)
    (y0, r0), (y1, r1) = table[i], table[i + 1]
    return r0 + (r1 - r0) * (y - y0) / (y1 - y0)


def correct_height(r_flat, h):
    return r_flat - (r_flat - CAM_R) * h / CAM_Z if h > 0 else r_flat


def px_per_cm(r):
    return PX_PER_CM_K / max(r, 5.0)


def grip_gap(angle):
    """그리퍼 각도 → 손가락 사이 간격(cm)."""
    a = [p[0] for p in GRIP_GAP]
    g = [p[1] for p in GRIP_GAP]
    return float(np.interp(angle, a, g))


def grip_angle(gap):
    """원하는 손가락 간격(cm) → 그리퍼 각도. 표 범위 밖이면 끝값."""
    a = [p[0] for p in GRIP_GAP][::-1]
    g = [p[1] for p in GRIP_GAP][::-1]
    return int(round(np.interp(gap, g, a)))


# ---------- 물체 찾기 (모델 없음) ----------
def detect_objects(img, thr=DET_THR):
    """책상 색과 다른 영역 + 윤곽선 → 구멍 메우기 → 덩어리별 볼록 껍질."""
    h, w = img.shape[:2]
    blur = cv2.GaussianBlur(img, (7, 7), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_BGR2LAB).astype(np.float32)
    ref = np.median(lab[h // 3:].reshape(-1, 3), axis=0)          # 화면 아래 2/3의 중앙값 = 책상 색
    d = lab - ref
    dist = np.sqrt((0.5 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)   # 밝기 차이는 절반만 (그림자, 조명)
    m = (dist > thr).astype(np.uint8)
    edges = cv2.Canny(cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY), 50, 130)
    m |= (edges > 0).astype(np.uint8)
    # 끊긴 윤곽 잇기. 크게 하면 흰 물체가 덜 갈라지지만, 1cm 안에 붙은 물체끼리 합쳐짐 (21 → 11로 줄임)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((CLOSE_PX, CLOSE_PX), np.uint8))
    if m[0, 0] == 0:                                              # 구멍 메우기 (흰 물체 안쪽)
        ff = m.copy()
        cv2.floodFill(ff, np.zeros((h + 2, w + 2), np.uint8), (0, 0), 1)
        m |= (1 - ff).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((11, 11), np.uint8))
    objs = []
    for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        area = cv2.contourArea(c)
        x, y, bw, bh = cv2.boundingRect(c)
        if area < MIN_AREA or area > 0.6 * h * w or y + bh < NEAR_Y:
            continue
        hull = cv2.convexHull(c)
        mask = np.zeros((h, w), np.uint8)
        cv2.drawContours(mask, [hull], -1, 1, -1)
        mo = cv2.moments(hull)
        objs.append({'hull': hull, 'mask': mask, 'area': float(area), 'bbox': (x, y, bw, bh),
                     'cx': mo['m10'] / mo['m00'], 'cy': mo['m01'] / mo['m00'],
                     'bottom': y + bh, 'touches_bottom': y + bh >= h - 2})
    return objs


# ---------- 물체 찾기 (YOLO, --model) ----------
# 손목 사진 test에서 규칙 방식은 흰 종이·투명 비닐을 절반 넘게 놓치고 색 시트를 물체로 봄
# (train/label/records/compare_v1.md). --model을 주면 물체 고르기는 YOLO, 각도·폭은 상자 안 윤곽으로.
DETECTOR = None
YOLO_CONF = 0.4
SHAPE_MIN_COVER = 0.35       # 상자 안 윤곽이 상자 면적의 이보다 작으면 다른 방법(GrabCut → 상자 자체)


class YoloDetector:
    def __init__(self, path, conf=YOLO_CONF):
        from ultralytics import YOLO
        # 분할(seg) 모델 NCNN을 task='detect'로 열면 마스크 계수를 종류로 읽어 엉뚱한 상자가 나옴 (12/12 확인)
        # → NCNN 폴더의 metadata.yaml에 적힌 task로 연다. 상자·종류·신뢰도만 쓰는 것은 같다
        task = 'detect'
        meta = os.path.join(path, 'metadata.yaml')
        if os.path.isfile(meta):
            for line in open(meta):
                if line.startswith('task:'):
                    task = line.split(':', 1)[1].strip()
        self.m = YOLO(path, task=task)
        self.conf = conf
        # NCNN은 변환할 때 입력 크기가 고정됨 (train/export_ncnn.py: 480x640_ncnn_model)
        self.imgsz = (480, 640) if 'ncnn' in path else 640
        self.names = self.m.names

    def __call__(self, img):
        r = self.m.predict(img, imgsz=self.imgsz, conf=self.conf, verbose=False)[0]
        return [(tuple(int(round(v)) for v in b), int(c), float(p)) for b, c, p in
                zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy())]


def sheet_mask(img):
    """책상 위 색 시트: 채도 높고 무늬 없는 빨강/초록/파랑 면 (train/label/filter.py와 같은 규칙)."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    hue = (h < 8) | (h > 170) | ((h > 40) & (h < 90)) | ((h > 95) & (h < 135))
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(g, (15, 15))
    sd = np.sqrt(np.maximum(cv2.blur(g * g, (15, 15)) - mu * mu, 0))
    m = (hue & (s > 110) & (v > 40) & (sd < 9)).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))


def hull_from_mask(m, min_area):
    pts = [c for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
           if cv2.contourArea(c) >= min_area]
    return cv2.convexHull(np.vstack(pts)) if pts else None


def box_shape(img, box, fg, sheet):
    """YOLO 상자 안에서 물체 윤곽(볼록 껍질). 상자 밖(시트, 옆 물체)은 보지 않음.
    ① 책상 색과 다른 곳 + 윤곽선 (detect_objects와 같은 규칙, 시트 제외)
    ② 흰 책상 위 흰 종이·투명 비닐처럼 ①이 일부만 찾으면 GrabCut
    ③ 그래도 안 되면 상자 자체 → (hull, 방법)"""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    barea = max(1, (x2 - x1) * (y2 - y1))
    inside = np.zeros((h, w), np.uint8)
    inside[y1:y2, x1:x2] = 1
    m = fg & inside & (1 - sheet)
    hull = hull_from_mask(m, 0.03 * barea)
    if hull is not None and cv2.contourArea(hull) >= SHAPE_MIN_COVER * barea:
        return hull, 'rule'
    # GrabCut: 상자 둘레 여백을 배경 예시로 씀. 속도 때문에 긴 변 160px로 줄여서
    pad = 15
    X1, Y1, X2, Y2 = max(0, x1 - pad), max(0, y1 - pad), min(w, x2 + pad), min(h, y2 + pad)
    crop = img[Y1:Y2, X1:X2]
    s = min(1.0, 160.0 / max(crop.shape[:2]))
    small = cv2.resize(crop, None, fx=s, fy=s) if s < 1 else crop
    rect = (int((x1 - X1) * s), int((y1 - Y1) * s), max(2, int((x2 - x1) * s)), max(2, int((y2 - y1) * s)))
    if rect[0] > 0 or rect[1] > 0 or X2 > x2 or Y2 > y2:                  # 배경 예시가 있어야 GrabCut이 됨
        gm = np.zeros(small.shape[:2], np.uint8)
        try:
            cv2.grabCut(small, gm, rect, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_RECT)
            g = ((gm == cv2.GC_FGD) | (gm == cv2.GC_PR_FGD)).astype(np.uint8)
            g = cv2.resize(g, (X2 - X1, Y2 - Y1), interpolation=cv2.INTER_NEAREST)
            full = np.zeros((h, w), np.uint8)
            full[Y1:Y2, X1:X2] = g
            hull = hull_from_mask(full & inside & (1 - sheet), 0.03 * barea)
            if hull is not None and cv2.contourArea(hull) >= SHAPE_MIN_COVER * barea:
                return hull, 'grabcut'
        except cv2.error:
            pass
    return np.array([[[x1, y1]], [[x2 - 1, y1]], [[x2 - 1, y2 - 1]], [[x1, y2 - 1]]], np.int32), 'box'


def fg_mask(img, thr=DET_THR):
    """detect_objects 앞부분과 같은 '책상과 다른 곳' 마스크 (구멍 메우기 전)."""
    h, w = img.shape[:2]
    blur = cv2.GaussianBlur(img, (7, 7), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_BGR2LAB).astype(np.float32)
    d = lab - np.median(lab[h // 3:].reshape(-1, 3), axis=0)
    dist = np.sqrt((0.5 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)
    m = (dist > thr).astype(np.uint8) | (cv2.Canny(cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY), 50, 130) > 0).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((CLOSE_PX, CLOSE_PX), np.uint8))


def detect_objects_yolo(img, det):
    """YOLO 상자 → detect_objects와 같은 모양의 dict (+ cls, name, conf, box, shape)."""
    h, w = img.shape[:2]
    boxes = [d for d in det(img) if d[0][3] >= NEAR_Y]                    # 책상 밖 배경 제거 (규칙 방식과 같은 기준)
    if not boxes:
        return []
    fg, sheet = fg_mask(img), sheet_mask(img)
    objs = []
    for (x1, y1, x2, y2), c, p in boxes:
        hull, src = box_shape(img, (x1, y1, x2, y2), fg, sheet)
        mask = np.zeros((h, w), np.uint8)
        cv2.drawContours(mask, [hull], -1, 1, -1)
        mo = cv2.moments(hull)
        if mo['m00'] <= 0:
            continue
        objs.append({'hull': hull, 'mask': mask, 'area': float(cv2.contourArea(hull)),
                     'bbox': (x1, y1, x2 - x1, y2 - y1), 'cx': mo['m10'] / mo['m00'], 'cy': mo['m01'] / mo['m00'],
                     'bottom': y2, 'touches_bottom': y2 >= h - 2,
                     'cls': c, 'name': det.names[c], 'conf': round(p, 2), 'box': (x1, y1, x2, y2), 'shape': src})
    return objs


def find_objects(img):
    """--model을 주면 YOLO, 아니면 규칙 방식."""
    return detect_objects_yolo(img, DETECTOR) if DETECTOR is not None else detect_objects(img)


def describe(o):
    s = f"물체 중심 ({o['cx']:.0f},{o['cy']:.0f}) 아래끝 y={o['bottom']}"
    return s + (f" {o['name']} {o['conf']:.2f} (윤곽: {o['shape']})" if 'name' in o else '')


def nearest(objs):
    """로봇에 가장 가까운(화면 아래쪽) 물체."""
    return max(objs, key=lambda o: (o['bottom'], o['area'])) if objs else None


# ---------- 잡기 계획 ----------
def rect_angles(hull):
    """최소 외접 사각형 → (긴 변 각도, 짧은 변 각도, 긴 변 px, 짧은 변 px). 각도는 화면 가로 기준, -90~90."""
    (cx, cy), (w, h), a = cv2.minAreaRect(hull)
    la = a if w >= h else a + 90
    la = ((la + 90) % 180) - 90
    sa = ((la + 180) % 180) - 90
    return la, sa, max(w, h), min(w, h)


def side_clearance(p, sa, la, others, scale):
    """잡을 지점 p에서 손가락이 닫히는 방향(짧은 변 방향) 양쪽으로, 가장 가까운 다른 물체까지 거리(cm).
    손가락 폭만큼(긴 변 방향 ±FINGER_BAND_CM) 띠 안을 봄. 화면 밖으로 나가면 그쪽은 막힌 것 없음으로 봄."""
    if not others:
        return float('inf'), float('inf')
    occ = np.zeros((FRAME_H, FRAME_W), np.uint8)
    for o in others:
        occ |= o['mask']
    u = np.array([math.cos(math.radians(sa)), math.sin(math.radians(sa))])
    v = np.array([math.cos(math.radians(la)), math.sin(math.radians(la))])
    band = int(FINGER_BAND_CM * scale)
    out = []
    for sgn in (1, -1):
        dist = float('inf')
        for t in range(0, int(10 * scale), 2):                  # 최대 10cm까지 봄
            hit = False
            for k in range(-band, band + 1, 3):
                x, y = p + sgn * t * u + k * v
                if 0 <= x < FRAME_W and 0 <= y < FRAME_H and occ[int(y), int(x)]:
                    hit = True
                    break
            if hit:
                dist = t / scale
                break
        out.append(dist)
    return out[0], out[1]


def plan_grasp(obj, base, table, h_hint=0.0, force=False, others=()):
    la, sa, long_px, short_px = rect_angles(obj['hull'])
    ratio = long_px / max(short_px, 1)
    mask = obj['mask']
    # 잡을 지점: 기본은 보이는 부분의 중심.
    # 화면 아래로 잘린 "긴" 물체만 로봇 쪽 끝 근처를 잡음 (11/27 USB 성공: 보이는 중심보다 아래)
    # 둥근 물체는 잘려도 보이는 중심이 실제 중심에 더 가까움 (11/27 컵: 중심 y≈356 → 실제 18cm)
    if obj['touches_bottom'] and ratio >= ELONGATED:
        xs = np.where(mask[BOTTOM_PICK_Y] > 0)[0]
        px, py = (float(xs.mean()) if len(xs) else obj['cx']), float(BOTTOM_PICK_Y)
    else:
        px, py = obj['cx'], obj['cy']
    r = correct_height(y_to_r(py, table), h_hint)
    notes = []
    # 너무 먼 긴 물체(병, 팩): 긴 축을 따라 로봇 쪽으로 옮겨서 끝부분을 잡음 (11/27 음료 팩, 11/30 병)
    if r > R_MAX and ratio >= ELONGATED:
        d = np.array([math.cos(math.radians(la)), math.sin(math.radians(la))])
        if d[1] < 0:
            d = -d
        p = np.array([px, py])
        while True:
            q = p + d * 5
            margin = GRIP_MARGIN_CM * px_per_cm(y_to_r(q[1], table))
            end = q + d * margin
            if not (0 <= end[0] < FRAME_W and 0 <= end[1] < FRAME_H) or mask[int(end[1]), int(end[0])] == 0:
                break
            p = q
            if correct_height(y_to_r(p[1], table), h_hint) <= R_MAX:
                break
        if p[1] != py:
            notes.append(f'긴 물체라 로봇 쪽 끝부분을 잡음 (y {py:.0f} → {p[1]:.0f})')
        px, py = float(p[0]), float(p[1])
        r = correct_height(y_to_r(py, table), h_hint)
    grasp_base = int(round(base - (px - FRAME_W / 2) / PX_PER_DEG))
    wrist = int(round(90 + sa)) if ratio >= WRIST_RATIO else 90
    wrist = max(0, min(180, wrist))
    width = short_px / px_per_cm(r)
    close = CLOSE_NARROW if width < NARROW_CM else CLOSE_NORMAL
    # 벌리는 폭: 물체 폭 + 양쪽 여유, 단 옆 물체에 손가락이 닿지 않는 만큼까지만
    cl = side_clearance(np.array([px, py]), sa, la, others, px_per_cm(r))
    room = 2 * (min(cl) - FINGER_CM - NEIGHBOR_SAFE_CM)          # 옆 물체 기준 최대 간격
    gap = min(width + 2 * OPEN_MARGIN_CM, grip_gap(10), room)
    open_angle = max(10, min(170, grip_angle(gap)))
    if close - open_angle < 20:                                  # 너무 조금 닫히지 않게
        close = min(170, open_angle + 40)
    if room < width + 2 * OPEN_MARGIN_CM:
        notes.append(f'옆 물체 때문에 덜 벌림 (양쪽 여유 {min(cl):.1f}cm → 간격 {gap:.1f}cm)')
    # 내려가는 방법: 수직(약 10~16cm), 아니면 손가락이 좌우로 닫힐 때만 기울여서 (arm_ik.descent_plan)
    dp = plan_descent(r, wrist, gap)
    long_cm = long_px / px_per_cm(r)
    grip_deg = sa                                                 # 손가락이 닫히는 화면 방향
    cl2 = side_clearance(np.array([px, py]), la, sa, others, px_per_cm(r))   # 긴 축 방향의 옆 물체
    room2 = 2 * (min(cl2) - FINGER_CM - NEIGHBOR_SAFE_CM)
    if dp['mode'] is None and long_cm + 2 * MIN_MARGIN_CM <= min(grip_gap(10), room2):
        # 짧은 변으로 잡으면 손가락이 앞뒤로 닫혀 기울기 때문에 못 잡음 → 긴 변이 그리퍼에 들어가면 긴 변으로
        w2 = max(0, min(180, int(round(90 + la))))
        g2 = min(long_cm + 2 * OPEN_MARGIN_CM, grip_gap(10), room2)
        dp2 = plan_descent(r, w2, g2)
        if dp2['mode'] is not None:
            notes.append(f'짧은 변은 기울기 때문에 안 돼서 긴 변({long_cm:.1f}cm)으로 잡음 (손목 {wrist} → {w2})')
            wrist, gap, width, dp, cl, room = w2, g2, long_cm, dp2, cl2, room2
            grip_deg = la
            open_angle = max(10, min(170, grip_angle(gap)))
            close = CLOSE_NARROW if width < NARROW_CM else CLOSE_NORMAL
            if close - open_angle < 20:
                close = min(170, open_angle + 40)
    if dp['mode'] in ('tilt', 'tilt_var'):
        notes.append(f"수직이 안 되는 거리 → 손가락이 좌우로 닫히게 {dp['tilt']}도 기울여 잡음 "
                     f"(두 손가락 높이 차 {dp['dz']}cm)")
    if dp['floor'] is not None and dp['floor'] > TABLE_Z + 0.5:
        notes.append(f"이 거리에서는 모델 높이 {dp['floor']}cm까지만 내려감 (책상 {TABLE_Z}) → 아주 납작한 물체는 놓칠 수 있음")
    skip = None
    if dp['mode'] is None:
        skip = f'거리 {r:.1f}cm 손목 {wrist}: {dp["why"]}'
    elif width > MAX_WIDTH_CM and not force:
        skip = f'폭 약 {width:.1f}cm: 그리퍼(최대 약 6cm)보다 넓음 (--force로 무시)'
    elif room < width + 2 * MIN_MARGIN_CM and not force:      # 옆 물체 때문에 손가락 들어갈 자리가 없음
        skip = f'옆 물체와 너무 가까움 (손가락이 들어갈 자리 부족, 여유 {min(cl):.1f}cm)'
    return {'base': grasp_base, 'r': round(r, 1), 'wrist': wrist, 'mode': dp['mode'], 'tilt': dp['tilt'],
            'open': open_angle, 'gap_cm': round(gap, 1),
            'clear_cm': [round(c, 1) if c != float('inf') else None for c in cl],
            'close': close, 'width_cm': round(width, 1),
            'long_deg': round(la), 'short_deg': round(sa), 'grip_deg': round(grip_deg), 'ratio': round(ratio, 2), 'point': (round(px), round(py)),
            'h_hint': h_hint, 'skip': skip, 'notes': notes,
            'cls': obj.get('name'), 'conf': obj.get('conf'), 'shape': obj.get('shape', 'rule')}


def choose_plan(objs, base, table, h_hint=0.0, force=False, obstacles=()):
    """가까운 물체부터 계획해 보고, 잡을 수 있는 첫 물체를 고름. 없으면 가장 가까운 물체의 계획(건너뛴 이유 포함).
    obstacles: 목표로 고르지는 않지만 옆 물체로는 따지는 것 (예: 잡지 않는 초코파이)."""
    order = sorted(objs, key=lambda o: (o['bottom'], o['area']), reverse=True)
    first = None
    for o in order:
        others = [q for q in objs if q is not o] + list(obstacles)
        plan = plan_grasp(o, base, table, h_hint, force, others)
        if first is None:
            first = (o, plan)
        if plan['skip'] is None:
            if o is not order[0]:
                plan['notes'].append(f"가장 가까운 물체는 건너뜀: {first[1]['skip']}")
            return o, plan
    return first if first else (None, None)


def draw_plan(img, obj, plan):
    vis = img.copy()
    if obj is not None:
        if 'box' in obj:
            x1, y1, x2, y2 = obj['box']
            cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 200, 255), 2)
            cv2.putText(vis, f"{obj['name']} {obj['conf']:.2f} [{obj['shape']}]", (x1 + 3, max(y1 - 6, 64)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)
        cv2.drawContours(vis, [obj['hull']], -1, (0, 255, 0), 2)
        box = cv2.boxPoints(cv2.minAreaRect(obj['hull'])).astype(int)
        cv2.drawContours(vis, [box], -1, (255, 200, 0), 1)
    cv2.line(vis, (FRAME_W // 2, 0), (FRAME_W // 2, FRAME_H), (255, 0, 255), 1)
    if plan:
        cv2.circle(vis, plan['point'], 6, (0, 0, 255), -1)
        txt = (f"base {plan['base']}  r {plan['r']}cm  wrist {plan['wrist']}  open {plan['open']}"
               f"({plan['gap_cm']}cm)  close {plan['close']}  w {plan['width_cm']}cm")
        g = math.radians(plan.get('grip_deg', plan['short_deg']))
        u = np.array([math.cos(g), math.sin(g)])
        half = plan['gap_cm'] / 2 * px_per_cm(plan['r'])
        p = np.array(plan['point'], float)
        for sgn in (1, -1):                                       # 벌린 손가락 위치 표시
            f = (p + sgn * half * u).astype(int)
            cv2.circle(vis, tuple(int(c) for c in f), 5, (255, 0, 0), -1)
        cv2.putText(vis, txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
        if plan['skip']:
            cv2.putText(vis, 'SKIP', (8, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    return vis


# ---------- 잡혔는지 확인 ----------
def hold_iou(img_a, img_b):
    """팔을 돌리기 전후 사진에서, 같은 자리에 겹쳐 남은 물체의 IoU 최댓값.
    책상 위 물체는 돌린 만큼(약 170px) 밀려나고, 그리퍼에 잡힌 물체는 카메라와 함께 움직여 제자리."""
    best = 0.0
    # 잡힌 물체는 그리퍼 위치(화면 가운데 아래)에 보임. 화면 구석에 늘 보이는 것(그리퍼 끝·케이블)은 제외
    # (11/27 스캔 사진 오른쪽 아래 구석 조각이 팔을 돌려도 제자리 → 잡힌 것으로 잘못 판정했었음)
    for a in [o for o in detect_objects(img_a) if HOLD_X[0] <= o['cx'] <= HOLD_X[1]]:
        for b in detect_objects(img_b):
            inter = int((a['mask'] & b['mask']).sum())
            union = int((a['mask'] | b['mask']).sum())
            best = max(best, inter / union if union else 0.0)
    return best


# ---------- 로봇 ----------
class Robot:
    def __init__(self):
        from capture_sweep import Arm
        from detect_yolo import open_camera
        self.arm = Arm()
        self.cam = open_camera()
        self.cur = None

    def go(self, q, ms=None):
        if ms is None:
            jump = max(abs(a - b) for a, b in zip(q, self.cur)) if self.cur else 60
            ms = max(600, int(jump * 25))
        self.cur = self.arm.write6(list(q), ms)
        time.sleep(ms / 1000 + 0.4)

    def look(self, base, ms=None):
        self.go([base, *OBS, OBS_WRIST, OBS_GRIP], ms)
        return self.frame()

    def frame(self):
        f = None
        for _ in range(5):                      # 이동 중에 쌓인 흔들린 프레임 버림
            ok, f = self.cam.read()
        if f is None:
            raise SystemExit('카메라 프레임 읽기 실패')
        return f

    def close(self):
        self.cam.release()


def clamp_base(b):
    return int(max(BASE_RANGE[0], min(BASE_RANGE[1], round(b))))


def find_and_center(robot, ep, bases, try_no, keep=None):
    """둘러보며 가장 가까운 물체를 찾고 화면 가운데로 맞춤 → (base, 물체, 사진).
    keep(물체, 1번 각도) → False면 그 물체는 무시 (run_wrist_task: 이미 수거 위치에 놓은 물체)."""
    def objects_at(img, b):
        return [o for o in find_objects(img) if keep is None or keep(o, b)]
    best = None
    for i, b in enumerate(bases):
        img = robot.look(b, 1500 if i == 0 else None)
        ep.save(f'try{try_no}_scan_b{b:03d}.jpg', img)
        o = nearest(objects_at(img, b))
        print(f'  1번 {b:3d}: ' + ('물체 없음' if o is None else describe(o)))
        if o is not None and (best is None or o['bottom'] > best[1]['bottom']):
            best = (b, o, img)
    if best is None:
        return None
    b, o, img = best
    for _ in range(CENTER_ITERS):
        dx = o['cx'] - FRAME_W / 2
        if abs(dx) <= CENTER_TOL_PX:
            break
        nb = clamp_base(b - dx / PX_PER_DEG)
        if nb == b:
            break
        expect = o['cx'] + (nb - b) * PX_PER_DEG
        img = robot.look(nb)
        objs = objects_at(img, nb)
        if not objs:
            print('  가운데로 맞추다가 물체를 놓침')
            return None
        o = min(objs, key=lambda q: abs(q['cx'] - expect) + abs(q['bottom'] - o['bottom']))
        b = nb
        print(f'  1번 {b} 로 맞춤: 물체 중심 x={o["cx"]:.0f}')
    return b, o, img


class Episode:
    def __init__(self):
        self.dir = os.path.join(OUT_DIR, datetime.now().strftime('ep_%Y%m%d_%H%M%S'))
        os.makedirs(self.dir, exist_ok=True)
        self.data = {'start': time.time(), 'tries': []}

    def save(self, name, img):
        cv2.imwrite(os.path.join(self.dir, name), img)

    def finish(self, outcome):
        self.data['outcome'] = outcome
        self.data['end'] = time.time()
        with open(os.path.join(self.dir, 'result.json'), 'w') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1, default=str)
        with open(os.path.join(HERE, 'results', 'auto_grasp_log.jsonl'), 'a') as f:
            f.write(json.dumps({'ep': os.path.basename(self.dir), 'outcome': outcome,
                                'tries': self.data['tries']}, ensure_ascii=False, default=str) + '\n')


def check_held(robot, res, ep, try_no):
    """그리퍼 각도와 사진 두 장(팔을 10도 돌리기 전후)으로 잡혔는지 판단."""
    stall = res['grip_real'] is not None and res['close'] - res['grip_real'] >= STALL_DEG
    q = list(robot.cur)
    a = robot.frame()
    q2 = list(q)
    q2[0] = q[0] + CHECK_ROT if q[0] + CHECK_ROT <= BASE_RANGE[1] else q[0] - CHECK_ROT
    robot.go(q2, 900)
    b = robot.frame()
    robot.go(q, 900)
    ep.save(f'try{try_no}_check_a.jpg', a)
    ep.save(f'try{try_no}_check_b.jpg', b)
    iou = hold_iou(a, b)
    ok = stall or iou >= HOLD_IOU
    why = f'그리퍼 cmd {res["close"]} real {res["grip_real"]} ({"덜 닫힘" if stall else "끝까지 닫힘"}), ' \
          f'돌려도 제자리에 남은 물체 IoU {iou:.2f}'
    return ok, why, {'stall': stall, 'iou': round(iou, 2)}


def run(args):
    from grasp import grasp, release, Unreachable
    table = load_table()
    ep = Episode()
    robot = Robot()
    outcome, h_hint = 'not_found', 0.0
    bases = [clamp_base(args.base)] if args.base is not None else SCAN_BASES
    try:
        for t in range(1, MAX_ATTEMPTS + 1):
            print(f'[{t}/{MAX_ATTEMPTS}] 물체 찾기')
            found = find_and_center(robot, ep, bases, t)
            if found is None:
                print('잡을 물체를 찾지 못함')
                outcome = 'not_found'
                break
            base, obj, img = found
            obj, plan = choose_plan(find_objects(img), base, table, h_hint, args.force)
            ep.save(f'try{t}_target.jpg', draw_plan(img, obj, plan))
            print(f"  계획: {plan['cls'] or ''} 1번 {plan['base']}, 거리 {plan['r']}cm, 손목 {plan['wrist']}, "
                  f"벌림 {plan['open']}(약 {plan['gap_cm']}cm), 닫기 {plan['close']} "
                  f"(폭 약 {plan['width_cm']}cm, 옆 여유 {plan['clear_cm']}cm, 긴변 {plan['long_deg']}도)")
            for n in plan['notes']:
                print('  ' + n)
            rec = {'try': t, 'plan': {k: v for k, v in plan.items()}}
            ep.data['tries'].append(rec)
            if plan['skip']:
                print('  잡지 않음: ' + plan['skip'])
                outcome = 'skipped'
                break
            if args.plan_only:
                print('  --plan-only: 잡지 않고 끝냄')
                outcome = 'plan_only'
                break
            try:
                res = grasp(robot.arm, plan['base'], plan['r'], plan['wrist'], plan['close'], safe=True,
                            open_angle=plan['open'], gap_cm=plan['gap_cm'], log=lambda s: print('  ' + s))
            except Unreachable as e:
                print('  ' + str(e))
                outcome = 'unreachable'
                break
            robot.cur = res['lifted']
            ok, why, chk = check_held(robot, res, ep, t)
            rec.update({'grasp': res, 'check': chk, 'ok': ok})
            print(('  성공: ' if ok else '  실패: ') + why)
            if ok:
                outcome = 'success'
                if args.place_back:
                    release(robot.arm, res, log=lambda s: print('  ' + s))
                    robot.cur = None
                    robot.look(plan['base'], 1200)
                break
            outcome = 'failed'
            # 실패: 그리퍼 열고 관찰 자세로. 책상보다 2cm 이상 위에서 닿았으면 높은 물체 → 다음 거리 계산에 반영
            q = list(robot.cur)
            q[5] = plan['open']                     # 옆 물체를 건드리지 않게 잡을 때만큼만 벌림
            robot.go(q, 800)
            if res['contact_z'] is not None and res['contact_z'] - TABLE_Z >= 2.0:
                h_hint = res['contact_z'] - TABLE_Z
                print(f'  책상보다 {h_hint:.1f}cm 위에서 닿음 → 높은 물체로 보고 거리를 다시 계산')
            bases = [plan['base']]                  # 다시 찾을 때는 같은 방향부터
    finally:
        robot.close()
        ep.finish(outcome)
        print(f'결과: {outcome}  기록: {ep.dir}')


def run_image(args):
    """로봇 없이 사진 한 장으로 검출과 계획만 (관찰 자세에서 찍은 사진이어야 함)."""
    img = cv2.imdecode(np.fromfile(args.image, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f'사진을 열 수 없음: {args.image}')
    objs = find_objects(img)
    base = args.base if args.base is not None else 90
    o, plan = choose_plan(objs, base, load_table(), 0.0, args.force)
    print(f'물체 {len(objs)}개' + ('' if o is None else f", 고른 물체 {describe(o)}"))
    if plan:
        print(json.dumps(plan, ensure_ascii=False))
    out = args.out or os.path.join(HERE, 'results', 'auto_plan.jpg')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    ok, buf = cv2.imencode('.jpg', draw_plan(img, o, plan))
    buf.tofile(out)
    print('표시한 사진:', out)


def run_calib(args):
    """납작한 물체를 거리 R(cm)에 두고, 관찰 자세에서 보이는 y를 기준점으로 저장."""
    robot = Robot()
    try:
        base = clamp_base(args.base if args.base is not None else 90)
        img = robot.look(base, 1500)
        o = nearest(find_objects(img))
        if o is None:
            raise SystemExit('물체를 찾지 못함. 화면 가운데 아래쪽에 납작한 물체를 두고 다시 실행')
        y = BOTTOM_PICK_Y if o['touches_bottom'] else o['cy']
        pts = []
        if os.path.exists(CALIB_FILE):
            with open(CALIB_FILE) as f:
                pts = [tuple(p) for p in json.load(f)]
        pts = [p for p in pts if abs(p[0] - y) > 8] + [(round(y), args.r)]
        with open(CALIB_FILE, 'w') as f:
            json.dump(sorted(pts), f)
        cv2.imwrite(os.path.join(HERE, 'results', 'calib_last.jpg'), draw_plan(img, o, None))
        print(f'기준점 저장: 화면 y={y:.0f} → {args.r}cm  (전체 {len(pts)}개: {sorted(pts)})')
        if len(pts) < 2:
            print('기준점이 2개 이상이어야 사용됨. 다른 거리(예: 12, 14, 16cm)에서도 실행')
    finally:
        robot.close()


def main():
    ap = argparse.ArgumentParser(description='모델 없이 물체 찾아서 잡기')
    ap.add_argument('cmd', nargs='?', default='grasp', choices=['grasp', 'calib'])
    ap.add_argument('r', nargs='?', type=float, help='calib: 물체까지 실제 거리 (cm)')
    ap.add_argument('--base', type=int, help='둘러보지 않고 이 1번 각도만 봄')
    ap.add_argument('--plan-only', action='store_true', help='찾고 계산만 하고 잡지 않음')
    ap.add_argument('--place-back', action='store_true', help='잡은 뒤 그 자리에 내려놓기')
    ap.add_argument('--force', action='store_true', help='그리퍼보다 넓거나 옆 물체와 가까워도 시도')
    ap.add_argument('--close-px', type=int, help=f'윤곽 잇기 크기 (기본 {CLOSE_PX}). 물체가 하나뿐이고 흰 물체가 갈라지면 21')
    ap.add_argument('--image', help='로봇 없이 이 사진으로 계산만')
    ap.add_argument('--out', help='--image 결과 사진 경로')
    ap.add_argument('--model', help='YOLO 모델 (예: train/ncnn_wrist_v4/480x640_ncnn_model 또는 .pt). '
                                    '주면 물체 고르기는 YOLO, 각도·폭은 상자 안 윤곽. 안 주면 규칙 방식')
    ap.add_argument('--conf', type=float, default=YOLO_CONF, help=f'YOLO 확신 기준 (기본 {YOLO_CONF})')
    args = ap.parse_args()
    if args.close_px:
        globals()['CLOSE_PX'] = args.close_px   # detect_objects가 읽는 모듈 값 교체
    if args.model:
        globals()['DETECTOR'] = YoloDetector(args.model, args.conf)
    if args.image:
        run_image(args)
    elif args.cmd == 'calib':
        if args.r is None:
            raise SystemExit('예: python3 auto_grasp.py calib 13.0')
        run_calib(args)
    else:
        run(args)


if __name__ == '__main__':
    main()
