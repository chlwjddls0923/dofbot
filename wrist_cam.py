#!/usr/bin/env python3
"""
손목 카메라(USB) 열기 — auto_grasp.Robot 이 씀

  from wrist_cam import open_camera
  cam = open_camera(); ok, frame = cam.read()      # 640x480 BGR

처음(11월)에는 detect_yolo.py 라는 이름으로 COCO YOLO 검출(1단계)까지 들어 있었음.
물체 검출은 auto_grasp.YoloDetector(직접 학습한 seg 모델)로 바뀌어 카메라 부분만 남김 (예전 파일은 legacy 브랜치).
"""
import subprocess

import cv2

# ================= 설정 =================
CAM_PATH = '/dev/v4l/by-id/usb-Sonix_Technology_Co.__Ltd._USB_2.0_Camera-video-index0'
FRAME_W, FRAME_H = 640, 480
# 카메라 기본 설정. Yahboom 앱이 brightness=30, contrast=50으로 바꿔 둬서 화면이 하얗게 날아감 → 기본값으로 되돌림
CAM_CONTROLS = {'brightness': 0, 'contrast': 32, 'saturation': 55, 'gamma': 90,
                'gain': 0, 'power_line_frequency': 2, 'backlight_compensation': 1}
# ========================================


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
