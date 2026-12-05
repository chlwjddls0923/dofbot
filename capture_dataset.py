#!/usr/bin/env python3
"""
YOLO 학습 사진 찍기: 상단 + 손목 카메라로 장면 폴더에 저장하고, 물체 하나뿐인 장면은 라벨까지 자동으로

  python3 capture_dataset.py                       # 상단(CSI) + 손목(USB) + 팔
  python3 capture_dataset.py --no-wrist            # 상단 카메라만 (팔 안 움직임)
  python3 capture_dataset.py --top-dev 0           # 상단 카메라가 USB(/dev/video0)일 때
  python3 capture_dataset.py label raw             # 이미 찍은 폴더에 자동 라벨 다시 붙이기

터미널에서 입력 (OpenCV 창 키 입력은 포커스 문제로 안 먹은 적이 있어서 터미널 입력을 씀):
  bg                 빈 보드 배경 찍기 (처음에 한 번, 카메라나 조명이 바뀌면 다시) → 빈 보드 장면으로도 저장
  paper              물체 하나 장면: paper 를 놓고 Enter → 사진 + 자동 라벨
  paper vinyl        여러 개 장면: 사진만 (라벨은 review.csv 보고 LabelImg 로)
  (그냥 Enter)       직전과 같은 물체로 한 장면 더 (물체 위치·방향만 바꾸고)
  q                  끝

저장 (train/build_dataset.py 입력 형식):
  raw/scene_0012/top.jpg, top.txt, wrist_b045.jpg, wrist_b045.txt, ..., scene.json
  raw/review.csv      ← 사람이 라벨을 확인·추가해야 할 사진 목록

자동 라벨 (물체 하나 장면만):
  상단: 빈 보드 배경과의 차이 → 덩어리가 정확히 1개일 때만 박스. 팔은 사진마다 같은 접은 자세(PARK)
  손목: auto_grasp.detect_objects 덩어리가 정확히 1개일 때만 박스 (0개면 물체가 화면 밖일 수 있어 사람 확인)
  애매하면 라벨을 쓰지 않고 review.csv 에 남김 → build_dataset.py 가 라벨 없는 사진은 건너뜀
"""
import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ['paper', 'vinyl', 'plastic']          # train/build_dataset.py 와 같은 순서 (클래스 번호)
TOP_SIZE = (1280, 960)
WRIST_BASES = [45, 60, 75, 90, 105, 120, 135]  # auto_grasp 둘러보기와 같은 방향
OBS = (120, 0, 1, 90, 10)                      # 관찰 자세 2~6번
PARK = [90, 150, 120, 100, 90, 10]             # 상단 사진 찍을 때 팔: 뒤로 접어 보드를 가리지 않게 (계산상 앞으로 0cm, 높이 15cm)
BG_THR = 30                                    # 배경과 색 차이 (Lab)
TOP_MIN_AREA = 600                             # 상단 1280x960에서 약 23px/cm → USB(1.5x5cm)가 약 4000px


# ---------------- 카메라 ----------------
class TopCamera:
    """상단 카메라. 기본은 CSI(OV5647, picamera2) 1280x960, --top-dev 를 주면 USB."""

    def __init__(self, dev=None):
        self.cap = self.picam = None
        if dev is not None:
            self.cap = cv2.VideoCapture(int(dev) if str(dev).isdigit() else dev)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, TOP_SIZE[0])
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, TOP_SIZE[1])
            return
        from picamera2 import Picamera2
        self.picam = Picamera2()
        self.picam.configure(self.picam.create_preview_configuration(main={'size': TOP_SIZE, 'format': 'RGB888'}))
        self.picam.start()
        time.sleep(2.0)                                    # 자동 노출·화이트밸런스가 자리 잡을 때까지
        md = self.picam.capture_metadata()                 # 그 값으로 잠금 → 사진마다 색이 같게 (배경 차이·색종이 찾기용)
        self.picam.set_controls({'AeEnable': False, 'AwbEnable': False,
                                 'ExposureTime': md['ExposureTime'], 'AnalogueGain': md['AnalogueGain'],
                                 'ColourGains': md['ColourGains']})
        time.sleep(0.5)

    def read(self):
        if self.picam is not None:
            return self.picam.capture_array()              # 'RGB888' 은 메모리상 BGR (터렛 colorlab/camera.py 참고)
        for _ in range(5):
            ok, f = self.cap.read()
        return f if ok else None

    def close(self):
        if self.picam is not None:
            self.picam.stop()
        if self.cap is not None:
            self.cap.release()


# ---------------- 자동 라벨 ----------------
def blobs_vs_background(img, bg, min_area=TOP_MIN_AREA):
    """빈 보드 배경과 다른 덩어리들 → [(x, y, w, h)]."""
    a = cv2.cvtColor(cv2.GaussianBlur(img, (7, 7), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    b = cv2.cvtColor(cv2.GaussianBlur(bg, (7, 7), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    d = a - b
    dist = np.sqrt((0.5 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)   # 밝기 차이는 절반만 (그림자)
    m = (dist > BG_THR).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return [cv2.boundingRect(c) for c in cs if cv2.contourArea(c) >= min_area]


def blobs_wrist(img):
    from auto_grasp import detect_objects
    return [cv2.boundingRect(o['hull']) for o in detect_objects(img)]


def yolo_line(cls, box, shape):
    x, y, w, h = box
    H, W = shape[:2]
    return f'{cls} {(x + w / 2) / W:.6f} {(y + h / 2) / H:.6f} {w / W:.6f} {h / H:.6f}\n'


def label_scene(d, bg=None, review=None):
    """장면 폴더 하나에 자동 라벨. 물체 하나 장면만. 반환: (라벨 쓴 수, 확인 필요 수)."""
    meta = json.load(open(os.path.join(d, 'scene.json'), encoding='utf-8'))
    objs = meta.get('objects', [])
    done = todo = 0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith('.jpg'):
            continue
        img = cv2.imdecode(np.fromfile(os.path.join(d, fn), np.uint8), cv2.IMREAD_COLOR)
        txt = os.path.join(d, fn[:-4] + '.txt')
        if not objs:                                        # 빈 보드: 물체 없음 라벨
            open(txt, 'w').close()
            done += 1
            continue
        why = None
        if len(objs) > 1:
            why = f'물체 {len(objs)}개 장면 (박스 직접)'
        else:
            if fn.startswith('top'):
                if bg is None:
                    why = '배경(bg) 없음'
                    boxes = []
                else:
                    boxes = blobs_vs_background(img, bg)
            else:
                boxes = blobs_wrist(img)
            if why is None and len(boxes) == 1:
                with open(txt, 'w') as f:
                    f.write(yolo_line(NAMES.index(objs[0]), boxes[0], img.shape))
                done += 1
                continue
            why = why or f'덩어리 {len(boxes)}개 (1개가 아님)'
        todo += 1
        if review is not None:
            review.append([os.path.basename(d), fn, ' '.join(objs), why])
    return done, todo


def write_review(raw, rows):
    path = os.path.join(raw, 'review.csv')
    new = not os.path.exists(path)
    with open(path, 'a', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        if new:
            w.writerow(['scene', 'image', 'objects', 'why'])
        w.writerows(rows)


def relabel(raw):
    bg_path = os.path.join(raw, 'background_top.jpg')
    bg = cv2.imdecode(np.fromfile(bg_path, np.uint8), cv2.IMREAD_COLOR) if os.path.exists(bg_path) else None
    rows, tot = [], [0, 0]
    for s in sorted(os.listdir(raw)):
        d = os.path.join(raw, s)
        if os.path.isdir(d) and os.path.exists(os.path.join(d, 'scene.json')):
            a, b = label_scene(d, bg, rows)
            tot[0] += a
            tot[1] += b
    if os.path.exists(os.path.join(raw, 'review.csv')):
        os.remove(os.path.join(raw, 'review.csv'))
    write_review(raw, rows)
    print(f'자동 라벨 {tot[0]}장, 확인 필요 {tot[1]}장 → {raw}/review.csv')


# ---------------- 촬영 ----------------
def save(path, img):
    cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tofile(path)


def capture(args):
    raw = args.raw
    os.makedirs(raw, exist_ok=True)
    top = TopCamera(args.top_dev)
    arm = wrist = None
    if not args.no_wrist:
        from capture_sweep import Arm
        from detect_yolo import open_camera
        arm, wrist = Arm(), open_camera()
    bg_path = os.path.join(raw, 'background_top.jpg')
    bg = cv2.imdecode(np.fromfile(bg_path, np.uint8), cv2.IMREAD_COLOR) if os.path.exists(bg_path) else None
    n = max([int(s.split('_')[1]) for s in os.listdir(raw) if s.startswith('scene_')] + [0])
    last = None

    def park():
        if arm:
            arm.write6(PARK, 2000)                           # 관절 한계 근처라 천천히
            time.sleep(2.4)

    print('명령: bg / 물체 이름(들) / Enter(같은 물체 한 장 더) / q.  물체:', ', '.join(NAMES))
    park()
    try:
        while True:
            line = input(f'[{n + 1}] > ').strip().lower()
            if line == 'q':
                break
            if line == 'bg':
                park()
                bg = top.read()
                save(bg_path, bg)
                objs = []
                print('  빈 보드 배경 저장 (빈 보드 장면으로도 저장)')
            else:
                objs = line.split() if line else last
                if objs is None:
                    print('  물체 이름을 먼저 입력')
                    continue
                bad = [o for o in objs if o not in NAMES]
                if bad:
                    print('  모르는 이름:', bad)
                    continue
                last = objs
            n += 1
            d = os.path.join(raw, f'scene_{n:04d}')
            os.makedirs(d, exist_ok=True)
            park()
            save(os.path.join(d, 'top.jpg'), top.read())     # 상단 먼저 (팔이 가리지 않을 때)
            poses = {}
            if arm:
                for i, b in enumerate(WRIST_BASES):
                    q = [b, *OBS]
                    arm.write6(q, 1500 if i == 0 else 700)
                    time.sleep(1.9 if i == 0 else 1.1)
                    f = None
                    for _ in range(5):                           # 움직이는 동안 쌓인 흔들린 프레임 버림
                        _, f = wrist.read()
                    save(os.path.join(d, f'wrist_b{b:03d}.jpg'), f)
                    poses[f'b{b:03d}'] = q
                park()
            meta = {'scene': n, 'objects': objs, 'single_object': len(objs) == 1, 'wrist_poses': poses,
                    'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'note': args.note}
            with open(os.path.join(d, 'scene.json'), 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False, indent=1)
            rows = []
            a, b = label_scene(d, bg, rows)
            write_review(raw, rows)
            print(f'  저장 {d}: 자동 라벨 {a}장' + (f', 확인 필요 {b}장' if b else ''))
    finally:
        top.close()
        if wrist is not None:
            wrist.release()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', nargs='?', default='capture', choices=['capture', 'label'])
    ap.add_argument('raw', nargs='?', default=os.path.join(HERE, 'train', 'raw'))
    ap.add_argument('--no-wrist', action='store_true', help='상단 카메라만 (팔·손목 카메라 안 씀)')
    ap.add_argument('--top-dev', help='상단 카메라가 USB면 장치 번호나 경로')
    ap.add_argument('--note', default='', help='장면 기록에 남길 메모 (예: 카메라 높이 55cm)')
    a = ap.parse_args()
    if a.cmd == 'label':
        relabel(a.raw)
    else:
        capture(a)


if __name__ == '__main__':
    main()
