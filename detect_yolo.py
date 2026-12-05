#!/usr/bin/env python3
"""
1단계: YOLO로 책상 위 물체 검출

  python3 detect_yolo.py             # 화면에 실시간 표시 (모니터가 있을 때), q로 종료
  python3 detect_yolo.py --once      # 한 장만 찍어 검출 → results/latest.jpg, latest.json 저장
  python3 detect_yolo.py --nogui     # 화면 없이 계속 검출, 결과를 터미널에 출력하고
                                     # results/latest.jpg를 1초마다 덮어씀

다른 단계에서 불러 쓰기:
  from detect_yolo import open_camera, Detector
  cam = open_camera(); det = Detector()
  ok, frame = cam.read(); dets = det.detect(frame)   # [Detection, ...]
"""
import argparse
import json
import os
import subprocess
import time
from dataclasses import dataclass, asdict, field

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

# ================= 설정 =================
CAM_PATH = '/dev/v4l/by-id/usb-Sonix_Technology_Co.__Ltd._USB_2.0_Camera-video-index0'
FRAME_W, FRAME_H = 640, 480
# 카메라 기본 설정. Yahboom 앱이 brightness=30, contrast=50으로 바꿔 둬서 화면이 하얗게 날아감 → 기본값으로 되돌림
CAM_CONTROLS = {'brightness': 0, 'contrast': 32, 'saturation': 55, 'gamma': 90,
                'gain': 0, 'power_line_frequency': 2, 'backlight_compensation': 1}

MODEL_PATH = os.path.join(HERE, 'models', 'yolov8n.pt')
CONF = 0.25          # 이 값보다 확신이 낮은 검출은 버림
IMGSZ = 640
MAX_AREA = 0.5       # 화면의 50%보다 큰 박스는 버림 (팔 자체나 책상 전체가 잡히는 경우)
MIN_AREA = 0.002     # 너무 작은 박스(노이즈)는 버림
# 물체로 보지 않을 COCO 클래스 (사람, 가구 등)
IGNORE = {'person', 'chair', 'couch', 'bed', 'dining table', 'tv', 'laptop', 'refrigerator'}
RESULT_DIR = os.path.join(HERE, 'results')
# ========================================


@dataclass
class Detection:
    x1: int
    y1: int
    x2: int
    y2: int
    conf: float
    yolo_class: str          # YOLO(COCO)가 붙인 이름. 종이/비닐 같은 건 COCO에 없어서 참고용
    cx: int = 0              # 박스 중심 (팔을 움직일 때 쓰는 좌표)
    cy: int = 0
    crop: np.ndarray = field(default=None, repr=False)   # 분류 단계에 넘길 잘라낸 이미지

    def to_dict(self):
        d = asdict(self)
        d.pop('crop')
        return d


def apply_camera_controls(path=CAM_PATH, controls=CAM_CONTROLS):
    arg = ','.join(f'{k}={v}' for k, v in controls.items())
    r = subprocess.run(['v4l2-ctl', '-d', path, '--set-ctrl', arg], capture_output=True, text=True)
    if r.returncode != 0:
        print('카메라 설정 실패:', r.stderr.strip())


def open_camera(path=CAM_PATH, controls=True):
    if controls:
        apply_camera_controls(path)
    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if not cap.isOpened():
        raise SystemExit('카메라를 열 수 없음. 다른 프로그램(ffplay, Docker 컨테이너)이 쓰고 있는지 확인:\n'
                         '  docker stop vibrant_kepler')
    for _ in range(5):          # 처음 몇 장은 노출이 안 맞아서 버림
        cap.read()
    return cap


class Detector:
    def __init__(self, model_path=MODEL_PATH, conf=CONF):
        from ultralytics import YOLO
        self.model = YOLO(model_path)
        self.conf = conf

    def detect(self, frame):
        h, w = frame.shape[:2]
        res = self.model.predict(frame, conf=self.conf, imgsz=IMGSZ, agnostic_nms=True, verbose=False)[0]
        out = []
        for box, conf, c in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy(),
                                res.boxes.cls.cpu().numpy()):
            name = res.names[int(c)]
            x1, y1, x2, y2 = [int(v) for v in box]
            area = (x2 - x1) * (y2 - y1) / (w * h)
            if name in IGNORE or not (MIN_AREA <= area <= MAX_AREA):
                continue
            out.append(Detection(x1, y1, x2, y2, float(conf), name, (x1 + x2) // 2, (y1 + y2) // 2,
                                 frame[y1:y2, x1:x2].copy()))
        out.sort(key=lambda d: -d.conf)
        return out


def draw(frame, dets, fps=None):
    v = frame.copy()
    for i, d in enumerate(dets):
        cv2.rectangle(v, (d.x1, d.y1), (d.x2, d.y2), (0, 255, 0), 2)
        cv2.circle(v, (d.cx, d.cy), 4, (0, 0, 255), -1)
        cv2.putText(v, f'#{i} {d.yolo_class} {d.conf:.2f}', (d.x1, max(15, d.y1 - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
    if fps:
        cv2.putText(v, f'{fps:.1f} fps', (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
    return v


def save_result(frame, dets):
    os.makedirs(RESULT_DIR, exist_ok=True)
    cv2.imwrite(os.path.join(RESULT_DIR, 'latest_raw.jpg'), frame)
    cv2.imwrite(os.path.join(RESULT_DIR, 'latest.jpg'), draw(frame, dets))
    with open(os.path.join(RESULT_DIR, 'latest.json'), 'w') as f:
        json.dump({'time': time.time(), 'frame_size': [frame.shape[1], frame.shape[0]],
                   'detections': [d.to_dict() for d in dets]}, f, indent=1, ensure_ascii=False)


def print_dets(dets):
    if not dets:
        print('검출 없음')
    for i, d in enumerate(dets):
        print(f'  #{i} {d.yolo_class:12s} conf={d.conf:.2f} center=({d.cx},{d.cy}) '
              f'box=({d.x1},{d.y1})-({d.x2},{d.y2})')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--once', action='store_true', help='한 장만 검출하고 저장')
    ap.add_argument('--nogui', action='store_true', help='화면 없이 반복 검출')
    ap.add_argument('--conf', type=float, default=CONF)
    ap.add_argument('--no-cam-settings', action='store_true', help='카메라 설정을 바꾸지 않음')
    args = ap.parse_args()

    cam = open_camera(controls=not args.no_cam_settings)
    det = Detector(conf=args.conf)

    if args.once:
        ok, frame = cam.read()
        if not ok:
            raise SystemExit('프레임 읽기 실패')
        dets = det.detect(frame)
        save_result(frame, dets)
        print_dets(dets)
        print('저장:', os.path.join(RESULT_DIR, 'latest.jpg'))
        cam.release()
        return

    gui = not args.nogui and bool(os.environ.get('DISPLAY'))
    last_save, fps = 0, None
    try:
        while True:
            t0 = time.time()
            ok, frame = cam.read()
            if not ok:
                print('프레임 읽기 실패')
                time.sleep(0.5)
                continue
            dets = det.detect(frame)
            fps = 1 / (time.time() - t0)
            if gui:
                cv2.imshow('detect', draw(frame, dets, fps))
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            elif time.time() - last_save > 1:
                save_result(frame, dets)
                print(f'--- {fps:.1f} fps, {len(dets)}개')
                print_dets(dets)
                last_save = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        cam.release()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
