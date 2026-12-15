#!/usr/bin/env python3
"""
손목 카메라 녹화 영상 → 학습용 프레임 (비슷한 장면은 빼기)

  python frames_from_video.py --videos video_1211/session_20261211_192519/videos --out video_1211/frames \
      --prefix v1211 --step 15 --diff 15

- 영상마다 --step 프레임 간격으로 후보를 뽑는다 (30fps 에서 15 → 초당 2장)
- 기본값 15/15 는 데이터셋(v5b·v5c·v5d)에 실제로 쓴 값 (records/v5b_new_data_review.md: 6/9 는 1,466장, 15/15 는 645장)
- 후보를 64x48 흑백으로 줄여, 마지막으로 남긴 프레임과의 평균 밝기 차가 --diff 이상일 때만 남긴다
  (팔이 멈춘 동안 같은 장면이 쌓이지 않게)
- 흐린 프레임(라플라시안 분산 < --min-sharp)은 뺀다
- 파일 이름: <prefix>__<영상번호 3자리>_f<프레임 4자리>.jpg  예) v1211__007_f0123.jpg
- out/frames.csv: 남긴 프레임마다 영상, 프레임 번호, 자세(phase, pose_idx, m1, m2), 선명도, 차이
"""
import argparse
import csv
import glob
import os

import cv2
import numpy as np


def small(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, (64, 48), interpolation=cv2.INTER_AREA).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--videos', required=True, help='mp4 와 같은 이름의 프레임 csv 가 있는 폴더')
    ap.add_argument('--out', required=True)
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--step', type=int, default=15)
    ap.add_argument('--diff', type=float, default=15.0)
    ap.add_argument('--min-sharp', type=float, default=40.0)
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit(f'이미 있음: {a.out}')
    os.makedirs(a.out)
    rows = []
    for vp in sorted(glob.glob(os.path.join(a.videos, '*.mp4'))):
        vid = os.path.basename(vp)[:3]
        meta = {}
        cp = vp[:-4] + '.csv'
        if os.path.exists(cp):
            for r in csv.DictReader(open(cp)):
                meta[int(r['frame'])] = r
        cap = cv2.VideoCapture(vp)
        last, fi, kept = None, -1, 0
        while True:
            ok, img = cap.read()
            if not ok:
                break
            fi += 1
            if fi % a.step:
                continue
            sharp = cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
            if sharp < a.min_sharp:
                continue
            s = small(img)
            d = 999.0 if last is None else float(np.abs(s - last).mean())
            if d < a.diff:
                continue
            last = s
            name = f'{a.prefix}__{vid}_f{fi:04d}'
            cv2.imwrite(os.path.join(a.out, name + '.jpg'), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            m = meta.get(fi, {})
            rows.append({'name': name, 'video': vid, 'frame': fi, 'phase': m.get('phase', ''),
                         'pose_idx': m.get('pose_idx', ''), 'm1': m.get('cmd_m1', ''), 'm2': m.get('cmd_m2', ''),
                         'sharp': round(sharp, 1), 'diff': round(d, 1)})
            kept += 1
        print(f'{vid}: 프레임 {fi + 1} → {kept}장')
    with open(os.path.join(a.out, 'frames.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f'합계 {len(rows)}장')


if __name__ == '__main__':
    main()
