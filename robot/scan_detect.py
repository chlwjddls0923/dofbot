#!/usr/bin/env python3
"""
팔을 허용 범위 안에서 좌우로 돌리며 자세마다 사진을 찍고 YOLO로 검출

  python3 scan_detect.py                 # 실제 로봇
  python3 scan_detect.py --tilts 0       # 높이(기울기) 단계 하나만 (처음 시험할 때 추천)
  python3 scan_detect.py --dry           # 로봇·카메라 없이 동작 시험
  Ctrl+C : 중지 (팔은 시작 자세로 돌아감)

결과: scans/scan_날짜시간/
  raw/    원본 사진        det/   박스 그린 사진
  detections.jsonl   자세마다 관절 각도 + 검출 결과 한 줄씩
  latest.jpg         가장 최근 사진 (Claude가 열어 볼 수 있음)
"""
import argparse
import json
import os
import time
from datetime import datetime

import cv2

from capture_sweep import Arm, LIMITS, clamp
from detect_yolo import Detector, draw, open_camera, print_dets

HERE = os.path.dirname(os.path.abspath(__file__))

# ================= 설정 =================
# 1번(바닥 회전) 스캔 범위. 30=카메라 기준 오른쪽 끝, 각도가 커질수록 왼쪽.
# 135도 이상은 다른 책상이 보여서 작업 범위(물체가 있는 책상)만 돈다
SCAN_BASE = (45, 120)
BASE_STEP = 15
# 높이(기울기) 단계: (2번 어깨, 3번 팔꿈치, 4번 손목). 지금 쉬는 자세 [150, 0, 0] 근처에서만 움직임.
# 처음엔 --tilts 0 으로 첫 단계만 돌려 보고, 책상에 닿지 않는지 확인한 뒤 늘릴 것
TILTS = [
    (150, 0, 0),
    (140, 10, 20),
    (130, 20, 30),
]
WRIST_ROT = 90       # 5번 손목 회전
GRIP = 90            # 6번 그리퍼 (열림)
FIRST_MOVE_MS = 2000 # 첫 자세로 갈 때
MOVE_MS = 800        # 자세 사이 (바닥만 15도 돌 때)
TILT_MOVE_MS = 1500  # 높이 단계가 바뀔 때
SETTLE_S = 0.5       # 도착 후 흔들림 멈출 때까지
# ========================================


def build_scan(tilt_idx):
    """높이 단계마다 좌→우, 다음 단계는 우→좌 (지그재그로 이동 거리 최소화)."""
    lo, hi = max(SCAN_BASE[0], LIMITS[1][0]), min(SCAN_BASE[1], LIMITS[1][1])
    bases = list(range(lo, hi + 1, BASE_STEP))
    if bases[-1] != hi:
        bases.append(hi)
    plan = []
    for n, ti in enumerate(tilt_idx):
        j2, j3, j4 = TILTS[ti]
        for b in (bases if n % 2 == 0 else bases[::-1]):
            q = [b, j2, j3, j4, WRIST_ROT, GRIP]
            plan.append((ti, [clamp(j + 1, v) for j, v in enumerate(q)]))
    return plan


class FakeCam:
    """--dry 용: 저장된 사진을 카메라 대신 돌려줌."""
    def __init__(self):
        p = os.path.join(HERE, 'results', 'latest_raw.jpg')
        self.img = cv2.imread(p) if os.path.exists(p) else None
        if self.img is None:
            import numpy as np
            self.img = np.full((480, 640, 3), 80, np.uint8)

    def read(self):
        return True, self.img.copy()

    def release(self):
        pass


def fresh_frame(cam, n=4):
    """이동 중에 버퍼에 쌓인 흔들린 프레임을 버리고 지금 장면을 가져옴."""
    ok, f = False, None
    for _ in range(n):
        ok, f = cam.read()
    return f if ok else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true', help='로봇·카메라 없이 시험')
    # 시험 결과 높이 단계 0만 책상을 내려다봄 (1은 방을 봄, 2는 더 위) → 기본은 0만
    ap.add_argument('--tilts', default='0',
                    help='사용할 높이 단계 번호, 예: 0 또는 0,1')
    ap.add_argument('--conf', type=float, default=0.25)
    args = ap.parse_args()
    tilt_idx = [int(x) for x in args.tilts.split(',')]

    plan = build_scan(tilt_idx)
    out = os.path.join(HERE, 'scans', datetime.now().strftime('scan_%Y%m%d_%H%M%S'))
    os.makedirs(os.path.join(out, 'raw'), exist_ok=True)
    os.makedirs(os.path.join(out, 'det'), exist_ok=True)

    arm = Arm(args.dry)
    cam = FakeCam() if args.dry else open_camera()
    det = Detector(conf=args.conf)

    start = arm.read6()
    if None in start:
        # 3번 관절은 0도 근처에서 읽기가 자주 실패함 → 읽지 못한 관절만 기본 쉬는 자세 값으로 채움
        rest = [90, *TILTS[0], WRIST_ROT, GRIP]
        start = [rest[i] if v is None else v for i, v in enumerate(start)]
        print('일부 관절 읽기 실패, 기본값으로 채움')
    print(f'시작 자세 {start}')
    print(f'촬영 {len(plan)}곳 (바닥 {SCAN_BASE[0]}~{SCAN_BASE[1]}도, {BASE_STEP}도 간격, '
          f'높이 단계 {tilt_idx}) → {out}')
    print('Ctrl+C로 중지')

    log = open(os.path.join(out, 'detections.jsonl'), 'w')
    total, t0 = 0, time.time()
    prev_tilt = None
    try:
        arm.set_torque(True)
        for k, (ti, q) in enumerate(plan):
            ms = FIRST_MOVE_MS if k == 0 else (TILT_MOVE_MS if ti != prev_tilt else MOVE_MS)
            prev_tilt = ti
            cmd = arm.write6(q, ms)
            time.sleep(ms / 1000 + (0 if args.dry else SETTLE_S))

            frame = fresh_frame(cam)
            if frame is None:
                print(f'[{k + 1}/{len(plan)}] 프레임 읽기 실패, 건너뜀')
                continue
            real = arm.read6()
            dets = det.detect(frame)
            total += len(dets)

            name = f'{k:03d}_t{ti}_b{cmd[0]:03d}.jpg'
            vis = draw(frame, dets)
            cv2.putText(vis, f'base={cmd[0]} tilt={ti}', (10, 470), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (255, 255, 0), 2)
            cv2.imwrite(os.path.join(out, 'raw', name), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            cv2.imwrite(os.path.join(out, 'det', name), vis, [cv2.IMWRITE_JPEG_QUALITY, 80])
            cv2.imwrite(os.path.join(out, 'latest.jpg'), vis)
            log.write(json.dumps({'idx': k, 'file': name, 'tilt': ti, 'cmd': cmd, 'real': real,
                                  'detections': [d.to_dict() for d in dets]}, ensure_ascii=False) + '\n')
            log.flush()

            print(f'[{k + 1}/{len(plan)}] base={cmd[0]:3d} tilt={ti}  검출 {len(dets)}개')
            if dets:
                print_dets(dets)
        print(f'완료: {len(plan)}곳, 검출 합계 {total}개, {time.time() - t0:.0f}초 → {out}')
    except KeyboardInterrupt:
        print('\n중지')
    finally:
        log.close()
        back = start
        print('시작 자세로 복귀:', back)
        arm.write6(back, FIRST_MOVE_MS)
        time.sleep(FIRST_MOVE_MS / 1000)
        cam.release()


if __name__ == '__main__':
    main()
