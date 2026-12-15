#!/usr/bin/env python3
"""
한 번 움직이고 사진 찍기 (Claude가 한 단계씩 조작할 때 쓰는 도구)

  python3 arm_step.py                       # 움직이지 않고 지금 각도 + 사진
  python3 arm_step.py 90 150 0 0 90 90      # 6개 관절 각도로 이동 후 사진
  python3 arm_step.py 90 150 0 0 90 90 --ms 2000
  python3 arm_step.py --j 2=145 6=60        # 일부 관절만 바꿈 (나머지는 지금 각도 유지)

  사진: results/step.jpg (YOLO 박스 포함), results/step_raw.jpg
  기록: results/step_log.jsonl
"""
import argparse
import json
import os
import time

import cv2

from capture_sweep import Arm, LIMITS, clamp

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'results', 'step_state.json')   # 마지막 명령 각도 (3번처럼 읽기 실패하는 관절 대비)
MAX_JUMP = 30          # 한 번에 이 각도보다 크게 움직이려 하면 거부 (실수 방지)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('angles', nargs='*', type=int)
    ap.add_argument('--j', nargs='*', default=[], help='관절=각도, 예: 2=145')
    ap.add_argument('--ms', type=int, default=0, help='이동 시간 (기본: 1도당 30ms, 최소 500)')
    ap.add_argument('--force', action='store_true', help=f'{MAX_JUMP}도보다 큰 이동 허용')
    ap.add_argument('--noyolo', action='store_true')
    args = ap.parse_args()

    arm = Arm()
    real = arm.read6()
    last = None
    if os.path.exists(STATE):
        with open(STATE) as f:
            last = json.load(f)
    # 지금 각도: 읽은 값 우선, 실패한 관절은 마지막 명령 값
    cur = [v if v is not None else (last[i] if last else None) for i, v in enumerate(real)]

    target = None
    if args.angles:
        if len(args.angles) != 6:
            raise SystemExit('각도는 6개')
        target = list(args.angles)
    elif args.j:
        target = list(cur)
        for kv in args.j:
            k, v = kv.split('=')
            target[int(k) - 1] = int(v)

    if target is not None:
        if None in target:
            raise SystemExit(f'지금 각도를 모르는 관절이 있음: {cur}. 6개 각도를 모두 주세요')
        target = [clamp(i + 1, v) for i, v in enumerate(target)]
        jump = max(abs(t - c) for t, c in zip(target, cur) if c is not None)
        if jump > MAX_JUMP and not args.force:
            raise SystemExit(f'{jump}도 이동은 너무 큼 (최대 {MAX_JUMP}). --force로 허용')
        ms = args.ms or max(500, jump * 30)
        arm.set_torque(True)
        arm.write6(target, ms)
        with open(STATE, 'w') as f:
            json.dump(target, f)
        time.sleep(ms / 1000 + 0.5)
        real = arm.read6()

    from detect_yolo import open_camera, Detector, draw, print_dets
    cam = open_camera()
    ok, frame = False, None
    for _ in range(4):
        ok, frame = cam.read()
    cam.release()
    if not ok:
        raise SystemExit('프레임 읽기 실패')
    dets = [] if args.noyolo else Detector().detect(frame)
    vis = draw(frame, dets)
    h, w = frame.shape[:2]
    cv2.line(vis, (w // 2, 0), (w // 2, h), (255, 0, 255), 1)    # 화면 가운데 십자선
    cv2.line(vis, (0, h // 2), (w, h // 2), (255, 0, 255), 1)
    cv2.putText(vis, f'cmd={target or cur} real={real}', (5, h - 8), cv2.FONT_HERSHEY_SIMPLEX,
                0.45, (255, 255, 0), 1)
    cv2.imwrite(os.path.join(HERE, 'results', 'step_raw.jpg'), frame)
    cv2.imwrite(os.path.join(HERE, 'results', 'step.jpg'), vis)
    with open(os.path.join(HERE, 'results', 'step_log.jsonl'), 'a') as f:
        f.write(json.dumps({'time': time.time(), 'cmd': target, 'real': real,
                            'detections': [d.to_dict() for d in dets]}) + '\n')
    print('cmd ', target or '(이동 없음)')
    print('real', real)
    print_dets(dets)


if __name__ == '__main__':
    main()
