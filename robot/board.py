#!/usr/bin/env python3
"""
상단 카메라 사진 → 로봇 좌표: 보드에 붙인 색종이로 사진마다 다시 맞춤

  python3 board.py --image top.jpg                 # 색종이 찾기 + 좌표 변환 결과 사진 (board_check.jpg)
  python3 board.py --image top.jpg --click         # 자동으로 못 찾을 때: 색종이 중심을 직접 클릭 (파랑→초록→빨강)
  python3 board.py --image top.jpg --at 640 480    # 그 픽셀이 로봇 기준 어디인지 (1번 각도, 거리)

다른 코드에서:
  from board import Board
  bd = Board()                       # bins.json 의 색종이 위치·크기
  bd.update(img)                     # 사진마다: 색종이를 다시 찾아 변환 계산 (카메라가 움직여도 됨)
  base, r = bd.to_base_r(u, v, h=3)  # 화면 (u, v), 물체 높이 h cm → 1번 각도, 거리

왜 사진마다 맞추나: 상단 카메라가 조금씩 움직여도(좌우·높이·기울기) 색종이는 로봇과 같은 보드에 고정돼 있으므로,
  색종이가 화면 어디 있는지로 변환을 새로 구하면 됨. 조건: 로봇과 색종이가 보드에 고정, 색종이 4점 이상 보임.

방법:
  1) 색으로 파랑·초록·빨강 사각형 찾기 (정사각형 모양·크기·직전 위치로 같은 색 물체와 구분)
  2) 세 중심으로 대략적인 변환(어파인) → 꼭짓점 12개를 짝지음 → RANSAC 호모그래피 (가려진 꼭짓점은 빠짐)
  3) 같은 점들로 카메라 자세(solvePnP)도 구함 → 키 큰 물체 윗면의 비스듬함(시차) 보정, 카메라 높이 확인

로봇 좌표: 원점 = 1번 회전축 아래 책상, X = 1번 0도 방향, Y = 1번 90도(정면). 단위 cm
  1번 각도 = atan2(Y, X), 거리 r = sqrt(X² + Y²)   (auto_grasp: 화면 오른쪽 물체 → 1번 감소와 같은 방향)
"""
import argparse
import json
import math
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BINS_FILE = os.path.join(HERE, 'bins.json')

# 색종이 기본값 (예시: 반지름 23cm 호 바깥, place.py 와 같음). side: 한 변 cm, rot: 보드 위에서 돌아간 각도
# 실제 배치를 정하면 bins.json 에 base·r·color·side·rot 를 실측해서 (place.py 도 같은 파일을 읽음)
DEFAULT_PAPERS = {
    'paper':   {'base': 150, 'r': 25, 'color': 'blue',  'side': 10.0, 'rot': 0},
    'vinyl':   {'base': 30,  'r': 25, 'color': 'green', 'side': 10.0, 'rot': 0},
    'plastic': {'base': 90,  'r': 27, 'color': 'red',   'side': 10.0, 'rot': 0},
}
# HSV 범위 (OpenCV: H 0~179). 실제 사진으로 조정 필요 → --image 결과의 마스크를 보고 고치기
HSV = {
    'blue':  [((95, 80, 50), (130, 255, 255))],
    'green': [((40, 60, 40), (85, 255, 255))],
    'red':   [((0, 90, 50), (8, 255, 255)), ((170, 90, 50), (179, 255, 255))],
}
HFOV_DEG = 53.5          # OV5647 (라즈베리파이 카메라 v1) 가로 화각. 06_calibrate_lens.py 로 실측하면 교체
SQUARE_MIN_FILL = 0.75   # 윤곽 넓이 / 최소 외접 사각형 넓이 (정사각형이면 1, 가려지면 작아짐)
SQUARE_MAX_RATIO = 1.6   # 긴 변 / 짧은 변 (가려진 것도 어느 정도 허용)
MAX_JUMP = 0.25          # 직전 위치에서 화면 크기의 이 비율 이상 움직이면 다른 물체로 봄


def load_papers():
    if os.path.exists(BINS_FILE):
        with open(BINS_FILE, encoding='utf-8') as f:
            bins = json.load(f)
        return {k: {**DEFAULT_PAPERS.get(k, {}), **v} for k, v in bins.items()}
    return DEFAULT_PAPERS


def base_r_to_xy(base, r):
    t = math.radians(base)
    return r * math.cos(t), r * math.sin(t)


def xy_to_base_r(x, y):
    return math.degrees(math.atan2(y, x)), math.hypot(x, y)


def paper_corners_xy(p):
    """색종이 꼭짓점 4개의 로봇 좌표 (cm)."""
    cx, cy = base_r_to_xy(p['base'], p['r'])
    h, t = p['side'] / 2, math.radians(p.get('rot', 0))
    c, s = math.cos(t), math.sin(t)
    return np.array([[cx + c * dx - s * dy, cy + s * dx + c * dy] for dx, dy in ((-h, -h), (h, -h), (h, h), (-h, h))],
                    np.float32)


def color_mask(img, color):
    hsv = cv2.cvtColor(cv2.GaussianBlur(img, (5, 5), 0), cv2.COLOR_BGR2HSV)
    m = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in HSV[color]:
        m |= cv2.inRange(hsv, np.array(lo), np.array(hi))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))


def find_square(img, color, prev=None, min_area=None):
    """그 색의 정사각형 후보 중 가장 그럴듯한 것 → {'center', 'corners'(4x2), 'area', 'fill'} 또는 None."""
    h, w = img.shape[:2]
    min_area = min_area or (w * h) * 0.002
    cs, _ = cv2.findContours(color_mask(img, color), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    for c in cs:
        a = cv2.contourArea(c)
        if a < min_area:
            continue
        rect = cv2.minAreaRect(c)
        (rx, ry), (rw, rh), _ = rect
        fill = a / max(rw * rh, 1)
        ratio = max(rw, rh) / max(min(rw, rh), 1)
        if fill < SQUARE_MIN_FILL or ratio > SQUARE_MAX_RATIO:
            continue
        if prev is not None and math.dist((rx, ry), prev) > MAX_JUMP * max(w, h):
            continue
        # 점수: 넓고, 정사각형에 가깝고, 직전 위치에 가까울수록
        score = a * fill / ratio
        if prev is not None:
            score /= 1 + math.dist((rx, ry), prev) / 50
        if best is None or score > best[0]:
            approx = cv2.approxPolyDP(cv2.convexHull(c), 0.02 * cv2.arcLength(c, True), True)
            corners = approx.reshape(-1, 2).astype(np.float32) if len(approx) == 4 else cv2.boxPoints(rect)
            best = (score, {'center': (float(rx), float(ry)), 'corners': corners, 'area': a, 'fill': round(fill, 2)})
    return None if best is None else best[1]


class Board:
    def __init__(self, papers=None, frame=(1280, 960), hfov=HFOV_DEG):
        self.papers = papers or load_papers()
        w, h = frame
        f = (w / 2) / math.tan(math.radians(hfov / 2))
        self.K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], np.float64)
        self.H = None            # 화면 → 책상(로봇 XY) 호모그래피
        self.rvec = self.tvec = None
        self.prev = {}           # 색종이별 직전 화면 위치
        self.found = {}
        self.n_points = 0

    def set_centers(self, centers):
        """사람이 클릭한 색종이 중심 {이름: (u, v)} → 다음 update 의 직전 위치로 씀."""
        self.prev.update(centers)

    def update(self, img):
        """색종이를 찾아 변환을 다시 계산. 성공하면 True (실패하면 직전 변환 유지)."""
        found = {}
        for name, p in self.papers.items():
            sq = find_square(img, p['color'], self.prev.get(name))
            if sq is not None:
                found[name] = sq
        self.found = found
        if len(found) < 3 and self.H is None:
            return False
        # 1) 중심으로 대략적인 변환: 3개면 어파인, 2개 이하면 직전 호모그래피
        names = list(found)
        if len(names) >= 3:
            src = np.array([found[n]['center'] for n in names[:3]], np.float32)
            dst = np.array([base_r_to_xy(self.papers[n]['base'], self.papers[n]['r']) for n in names[:3]], np.float32)
            A = cv2.getAffineTransform(dst, src)          # 로봇 XY → 화면 (꼭짓점 예측용)
            predict = lambda xy: (A[:, :2] @ xy.T).T + A[:, 2]
        else:
            Hinv = np.linalg.inv(self.H)
            predict = lambda xy: cv2.perspectiveTransform(xy.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
        # 2) 꼭짓점 짝짓기: 예측 위치에서 가장 가까운 검출 꼭짓점 (색종이 한 변의 1/3 안쪽만)
        img_pts, xy_pts = [], []
        H_img, W_img = img.shape[:2]
        for n in names:
            xy = paper_corners_xy(self.papers[n])
            pred = predict(xy)
            side_px = np.linalg.norm(pred[0] - pred[1])
            for k, q in enumerate(pred):
                d = np.linalg.norm(found[n]['corners'] - q, axis=1)
                j = int(np.argmin(d))
                cu, cv_ = found[n]['corners'][j]
                at_edge = min(cu, cv_, W_img - 1 - cu, H_img - 1 - cv_) < 4   # 화면 밖으로 잘린 꼭짓점은 가짜
                if d[j] < side_px / 3 and not at_edge:
                    img_pts.append(found[n]['corners'][j])
                    xy_pts.append(xy[k])
        self.n_points = len(img_pts)
        if self.n_points < 4:
            return False
        img_pts, xy_pts = np.array(img_pts, np.float32), np.array(xy_pts, np.float32)
        # 꼭짓점을 소수점 픽셀까지 다듬기 (카메라 자세 추정이 1px 오차에도 크게 흔들려서)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        img_pts = cv2.cornerSubPix(gray, img_pts.reshape(-1, 1, 2), (7, 7), (-1, -1),
                                   (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.01)).reshape(-1, 2)
        H, inl = cv2.findHomography(img_pts, xy_pts, cv2.RANSAC, 0.3)
        if H is None:
            return False
        self.H = H
        # 3) 카메라 자세 (책상 = z 0 평면)
        obj = np.hstack([xy_pts, np.zeros((len(xy_pts), 1), np.float32)])
        use = inl.ravel().astype(bool) if inl is not None and inl.sum() >= 4 else np.ones(len(obj), bool)
        # 평면 전용 풀이(IPPE): 기본(반복) 방식은 카메라가 거의 수직으로 내려다볼 때 엉뚱한 자세로 수렴함
        ok, self.rvec, self.tvec = cv2.solvePnP(obj[use], img_pts[use], self.K, None, flags=cv2.SOLVEPNP_IPPE)
        self.rvec, self.tvec = cv2.solvePnPRefineLM(obj[use], img_pts[use], self.K, None, self.rvec, self.tvec)
        for n in names:
            self.prev[n] = found[n]['center']
        return True

    def camera_xyz(self):
        """카메라 위치 (로봇 좌표, cm). 높이가 생각과 많이 다르면 화각(HFOV_DEG)이나 색종이 위치가 틀린 것."""
        R, _ = cv2.Rodrigues(self.rvec)
        return (-R.T @ self.tvec).ravel()

    def to_xy(self, u, v, h=0.0):
        """화면 (u, v) → 로봇 XY. h > 0 이면 그 높이의 면(물체 윗면)과 시선이 만나는 점 (시차 보정)."""
        if h == 0 or self.rvec is None:
            x, y = cv2.perspectiveTransform(np.array([[[u, v]]], np.float32), self.H).ravel()
            return float(x), float(y)
        R, _ = cv2.Rodrigues(self.rvec)
        cam = (-R.T @ self.tvec).ravel()
        ray = R.T @ (np.linalg.inv(self.K) @ np.array([u, v, 1.0]))
        s = (h - cam[2]) / ray[2]
        p = cam + s * ray
        return float(p[0]), float(p[1])

    def to_base_r(self, u, v, h=0.0):
        return xy_to_base_r(*self.to_xy(u, v, h))

    def to_pixel(self, x, y):
        q = cv2.perspectiveTransform(np.array([[[x, y]]], np.float32), np.linalg.inv(self.H)).ravel()
        return float(q[0]), float(q[1])

    def px_per_cm(self, x, y):
        """그 위치에서 1cm가 화면 몇 px인지 (상단 카메라용 최소 크기 등에 씀)."""
        a, b = np.array(self.to_pixel(x, y)), np.array(self.to_pixel(x + 1, y))
        return float(np.linalg.norm(a - b))

    def draw(self, img):
        vis = img.copy()
        for n, sq in self.found.items():
            cv2.polylines(vis, [sq['corners'].astype(int)], True, (255, 255, 255), 2)
            cv2.putText(vis, n, tuple(int(c) for c in sq['center']), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        if self.H is not None:
            for r in (10, 15, 20, 23):                        # 로봇 중심에서 같은 거리 호
                pts = [self.to_pixel(*base_r_to_xy(b, r)) for b in range(0, 181, 5)]
                cv2.polylines(vis, [np.array(pts, np.int32)], False, (0, 255, 255) if r == 23 else (0, 160, 255), 1)
            for b in (30, 60, 90, 120, 150):                  # 1번 각도 선
                pts = [self.to_pixel(*base_r_to_xy(b, r)) for r in (5, 25)]
                cv2.line(vis, tuple(map(int, pts[0])), tuple(map(int, pts[1])), (0, 160, 255), 1)
                cv2.putText(vis, str(b), tuple(map(int, pts[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 160, 255), 1)
            cv2.circle(vis, tuple(map(int, self.to_pixel(0, 0))), 6, (0, 0, 255), -1)
        return vis


def imread(p):
    return cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--image', required=True, help='상단 카메라 사진')
    ap.add_argument('--out', default='board_check.jpg')
    ap.add_argument('--click', action='store_true', help='색종이 중심을 직접 클릭해서 시작 (화면 필요)')
    ap.add_argument('--at', nargs=2, type=float, metavar=('U', 'V'), help='이 픽셀의 로봇 좌표')
    ap.add_argument('--h', type=float, default=0.0, help='--at 지점의 물체 높이 cm')
    a = ap.parse_args()
    img = imread(a.image)
    bd = Board(frame=(img.shape[1], img.shape[0]))
    if a.click:
        pts = {}
        names = list(bd.papers)
        def on(ev, x, y, *_):
            if ev == cv2.EVENT_LBUTTONDOWN and len(pts) < len(names):
                pts[names[len(pts)]] = (x, y)
                print(f'{names[len(pts) - 1]}: ({x}, {y})')
        cv2.namedWindow('click')
        cv2.setMouseCallback('click', on)
        print('클릭 순서:', ' → '.join(f"{n}({bd.papers[n]['color']})" for n in names))
        while len(pts) < len(names):
            cv2.imshow('click', img)
            if cv2.waitKey(30) == 27:
                return
        cv2.destroyAllWindows()
        bd.set_centers(pts)
    ok = bd.update(img)
    print('찾은 색종이:', {n: (round(s['center'][0]), round(s['center'][1]), s['fill']) for n, s in bd.found.items()})
    print('변환:', '성공' if ok else '실패', f'(꼭짓점 {bd.n_points}개)')
    if ok:
        cam = bd.camera_xyz()
        print(f'카메라 위치 추정: X {cam[0]:.1f}, Y {cam[1]:.1f}, 높이 {cam[2]:.1f}cm')
        print(f'화면 1cm ≈ {bd.px_per_cm(0, 15):.1f}px (로봇 정면 15cm)')
        if a.at:
            b, r = bd.to_base_r(*a.at, h=a.h)
            print(f'픽셀 {a.at} (높이 {a.h}cm) → 1번 {b:.1f}도, 거리 {r:.1f}cm')
        out = bd.draw(img)
        cv2.imencode('.jpg', out)[1].tofile(a.out)
        print('표시한 사진:', a.out)


if __name__ == '__main__':
    main()
