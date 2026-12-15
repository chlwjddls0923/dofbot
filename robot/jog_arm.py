#!/usr/bin/env python3
"""
키보드로 관절을 움직이며 카메라 화면 보기 + 각도 기록

  관절      +쪽  -쪽
  1 바닥     q    a     (q: 왼쪽, a: 오른쪽 — 카메라 기준)
  2 어깨     w    s
  3 팔꿈치   e    d
  4 손목     r    f
  5 손목회전 t    g
  6 그리퍼   y    h     (y: 열림, h: 닫힘)
  각 관절은 허용 범위 LIMITS를 넘으면 더 움직이지 않음

  [ / ] : 한 번에 움직이는 각도 줄이기 / 늘리기 (1, 2, 5, 10도)
  c     : 지금 각도와 사진 기록 → jog_poses.json, jog_snaps/
  z     : 관찰 자세로 이동
  v     : YOLO 검출 표시 켜기/끄기
  x     : 종료 (ESC도 가능)

실행:
  python3 jog_arm.py           # 모니터가 있으면 창으로 표시 (라즈베리파이 화면의 터미널에서 실행)
  python3 jog_arm.py --nogui   # 화면 없이 터미널 키 입력, 사진은 results/jog_latest.jpg에 계속 덮어씀
  python3 jog_arm.py --dry     # 로봇·카메라 없이 시험
"""
import argparse
import json
import os
import time
from datetime import datetime

import cv2

from capture_sweep import Arm, Keys, LIMITS, clamp

HERE = os.path.dirname(os.path.abspath(__file__))
REST = [90, 150, 0, 0, 90, 90]          # 관찰 자세 (책상을 내려다봄)
STEPS = [1, 2, 5, 10]
MOVE_MS_PER_DEG = 25                    # 1도당 이동 시간 (천천히)
MIN_MOVE_MS = 200
READ_EVERY_S = 0.5                      # 실제 각도를 읽는 간격
POSES_FILE = os.path.join(HERE, 'jog_poses.json')
SNAP_DIR = os.path.join(HERE, 'jog_snaps')
LATEST = os.path.join(HERE, 'results', 'jog_latest.jpg')
NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'wrist_rot', 'gripper']

# 키 → (관절 번호 0~5, 방향). 1번은 각도가 커질수록 왼쪽, 6번은 각도가 클수록 닫힘
JOG_KEYS = {
    'q': (0, +1), 'a': (0, -1),
    'w': (1, +1), 's': (1, -1),
    'e': (2, +1), 'd': (2, -1),
    'r': (3, +1), 'f': (3, -1),
    't': (4, +1), 'g': (4, -1),
    'y': (5, -1), 'h': (5, +1),
}
KEY_LABEL = ['q/a', 'w/s', 'e/d', 'r/f', 't/g', 'y/h']


def overlay(frame, target, real, last, step, msg, dets):
    v = frame.copy()
    if dets:
        from detect_yolo import draw
        v = draw(v, dets)
    h = 22
    cv2.rectangle(v, (0, 0), (290, h * 7 + 10), (0, 0, 0), -1)
    cv2.putText(v, f'step={step}  [ ]   c:save z:home v:yolo', (6, h),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 0), 1)
    for i in range(6):
        lo, hi = LIMITS[i + 1]
        r = '-' if real[i] is None else real[i]
        txt = f'{KEY_LABEL[i]} {i + 1} {NAMES[i]:9s} {target[i]:3d} ({r}) [{lo}-{hi}]'
        color = (0, 255, 255) if i == last else (255, 255, 255)
        cv2.putText(v, txt, (6, h * (i + 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
    if msg:
        cv2.putText(v, msg, (8, v.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    return v


def record(target, real, frame):
    os.makedirs(SNAP_DIR, exist_ok=True)
    poses = []
    if os.path.exists(POSES_FILE):
        with open(POSES_FILE) as f:
            poses = json.load(f)
    name = datetime.now().strftime('%Y%m%d_%H%M%S') + '.jpg'
    if frame is not None:
        cv2.imwrite(os.path.join(SNAP_DIR, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    poses.append({'id': len(poses), 'time': datetime.now().isoformat(timespec='seconds'),
                  'cmd': target, 'real': real, 'image': f'jog_snaps/{name}'})
    with open(POSES_FILE, 'w') as f:
        json.dump(poses, f, indent=1)
    return len(poses) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--nogui', action='store_true')
    args = ap.parse_args()

    arm = Arm(args.dry)
    if args.dry:
        from scan_detect import FakeCam
        cam = FakeCam()
    else:
        from detect_yolo import open_camera
        cam = open_camera()
    gui = (not args.nogui) and bool(os.environ.get('DISPLAY'))
    keys = Keys(gui)

    real = arm.read6()
    # 읽지 못한 관절(3번은 0도 근처에서 자주 실패)은 관찰 자세 값으로 채움
    target = [clamp(i + 1, REST[i] if v is None else v) for i, v in enumerate(real)]
    arm.set_torque(True)
    arm.write6(target, 1000)       # 지금 자리에서 허용 범위 안으로만 맞춤 (거의 안 움직임)

    last, step_i = -1, 2
    msg, msg_t = '', 0
    det, dets = None, []
    last_read, last_save = 0, 0
    print(__doc__)
    print('시작 각도:', target)
    try:
        while True:
            ok, frame = cam.read()
            if not ok:
                frame = None
            now = time.time()
            if now - last_read > READ_EVERY_S:
                real = arm.read6()
                last_read = now
            if det is not None and frame is not None:
                dets = det.detect(frame)
            if now - msg_t > 2:
                msg = ''
            vis = overlay(frame, target, real, last, STEPS[step_i], msg, dets) if frame is not None else None
            if vis is not None and not gui and now - last_save > 0.5:
                os.makedirs(os.path.dirname(LATEST), exist_ok=True)
                cv2.imwrite(LATEST, vis)
                last_save = now

            key = keys.get(vis)
            if key is None:
                time.sleep(0.01 if gui else 0.05)
                continue

            if key in JOG_KEYS:
                i, sign = JOG_KEYS[key]
                last = i
                new = target[i] + sign * STEPS[step_i]
                lim = clamp(i + 1, new)
                if lim != new:
                    msg = f'joint {i + 1} limit {LIMITS[i + 1]}'   # 화면 글자는 영어만 (OpenCV는 한글 깨짐)
                    print(f'관절 {i + 1} 허용 범위 {LIMITS[i + 1]} 끝')
                if lim != target[i]:
                    ms = max(MIN_MOVE_MS, abs(lim - target[i]) * MOVE_MS_PER_DEG)
                    target[i] = lim
                    arm.write6(target, ms)
                    print('cmd', target)
            elif key == '[':
                step_i = max(0, step_i - 1)
                msg = f'step {STEPS[step_i]}'
            elif key == ']':
                step_i = min(len(STEPS) - 1, step_i + 1)
                msg = f'step {STEPS[step_i]}'
            elif key == 'c':
                real = arm.read6()
                n = record(list(target), real, frame)
                msg = f'saved #{n}'
                print(f'기록 #{n}: cmd={target} real={real} → {POSES_FILE}')
            elif key == 'z':
                target = [clamp(i + 1, v) for i, v in enumerate(REST)]
                arm.write6(target, 1500)
                msg = 'home pose'
                print('관찰 자세로 이동', target)
            elif key == 'v':
                if det is None:
                    from detect_yolo import Detector
                    det = Detector()
                    msg = 'YOLO on'
                else:
                    det, dets = None, []
                    msg = 'YOLO off'
                print(msg)
            elif key in ('x', '\x1b'):
                break
            msg_t = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        keys.close()
        cam.release()
        print('종료. 마지막 각도:', target)


if __name__ == '__main__':
    main()
