#!/usr/bin/env python3
"""
스트레스 시험: val(또는 test) 사진을 조명·색온도·흐림·잡음·그림자 등으로 일부러 바꿔서 점수가 얼마나 떨어지는지

  python stress_eval.py --model runs/v4_n150/weights/best.pt --data dataset_wrist_v4b/data.yaml --out stress/v4_n150
  python stress_eval.py --model runs/m200_ft/weights/best.pt --data dataset_seg_m200/data.yaml --out stress/m200_ft
  (--split test 는 최종 모델을 정한 뒤 한 번만. 모델·설정 고르기는 val 로)

바꾸는 방법 (같은 사진은 매번 똑같이 바뀌게 seed 고정):
  dark 0.5배 / dark2 0.3배 / bright 1.5배 / lowcon 대비 60%
  warm 노란 조명 / cool 푸른 조명 / blur 흐림 / motion 가로 흔들림 / noise 잡음 / jpeg 품질 35 / shadow 팔 그림자
결과: out/stress.csv, 표 출력 (원본 대비 mAP50, mAP50-95, recall 하락). seg 모델이면 마스크 점수도
"""
import argparse
import csv
import glob
import os
import shutil

import cv2
import numpy as np
import yaml


def gain(img, b, g, r):
    return np.clip(img.astype(np.float32) * np.array([b, g, r], np.float32), 0, 255).astype(np.uint8)


def shadow(img, rng):
    """화면을 가로지르는 넓은 띠 모양 그림자 (팔 그림자 흉내), 그 부분을 0.5배."""
    h, w = img.shape[:2]
    x0, x1 = rng.integers(0, w, 2)
    wid = rng.integers(w // 6, w // 3)
    poly = np.array([[x0, 0], [x0 + wid, 0], [x1 + wid, h], [x1, h]], np.int32)
    m = np.zeros((h, w), np.uint8)
    cv2.fillPoly(m, [poly], 1)
    m = cv2.GaussianBlur(m.astype(np.float32), (31, 31), 0)[..., None]
    return np.clip(img * (1 - 0.5 * m), 0, 255).astype(np.uint8)


def motion(img, k=11):
    ker = np.zeros((k, k), np.float32)
    ker[k // 2] = 1.0 / k
    return cv2.filter2D(img, -1, ker)


def jpeg(img, q=35):
    return cv2.imdecode(cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, q])[1], cv2.IMREAD_COLOR)


PERTURB = {
    'orig': lambda im, rng: im,
    'dark': lambda im, rng: gain(im, .5, .5, .5),
    'dark2': lambda im, rng: gain(im, .3, .3, .3),
    'bright': lambda im, rng: gain(im, 1.5, 1.5, 1.5),
    'lowcon': lambda im, rng: np.clip(0.6 * im + 0.4 * im.mean(), 0, 255).astype(np.uint8),
    'warm': lambda im, rng: gain(im, .75, .95, 1.15),
    'cool': lambda im, rng: gain(im, 1.2, 1.0, .8),
    'blur': lambda im, rng: cv2.GaussianBlur(im, (9, 9), 0),
    'motion': lambda im, rng: motion(im),
    'noise': lambda im, rng: np.clip(im + rng.normal(0, 12, im.shape), 0, 255).astype(np.uint8),
    'jpeg': lambda im, rng: jpeg(im),
    'shadow': lambda im, rng: shadow(im, rng),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--data', required=True, help='YOLO data.yaml')
    ap.add_argument('--split', default='val')
    ap.add_argument('--out', required=True)
    ap.add_argument('--only', help='쉼표로 일부만 (예: orig,dark,warm)')
    ap.add_argument('--conf', type=float, default=0.001, help='mAP 계산용 (ultralytics 기본)')
    a = ap.parse_args()
    from ultralytics import YOLO
    d = yaml.safe_load(open(a.data))
    root = d.get('path', os.path.dirname(a.data))
    img_dir = os.path.join(root, d[a.split])
    lab_dir = img_dir.replace(os.sep + 'images', os.sep + 'labels')
    imgs = sorted(glob.glob(os.path.join(img_dir, '*.jpg')))
    names = [n for n in PERTURB if not a.only or n in a.only.split(',')]
    model = YOLO(a.model)
    seg = model.task == 'segment'
    work = os.path.join(a.out, 'imgs')
    rows = []
    for n in names:
        di, dl = os.path.join(work, n, 'images'), os.path.join(work, n, 'labels')
        if os.path.exists(os.path.join(work, n)):
            shutil.rmtree(os.path.join(work, n))
        os.makedirs(di)
        shutil.copytree(lab_dir, dl)
        for i, p in enumerate(imgs):
            rng = np.random.default_rng(i)
            cv2.imwrite(os.path.join(di, os.path.basename(p)), PERTURB[n](cv2.imread(p), rng))
        yml = os.path.join(work, n, 'data.yaml')
        with open(yml, 'w') as f:
            yaml.safe_dump({'path': os.path.abspath(os.path.join(work, n)), 'train': 'images', 'val': 'images',
                            'names': d['names']}, f, allow_unicode=True)
        m = model.val(data=yml, split='val', imgsz=640, batch=16, conf=a.conf, verbose=False, plots=False,
                      project=os.path.abspath(os.path.join(a.out, 'val')), name=n, exist_ok=True)
        r = {'name': n, 'box_map50': m.box.map50, 'box_map': m.box.map, 'box_p': m.box.mp, 'box_r': m.box.mr}
        if seg:
            r.update({'mask_map50': m.seg.map50, 'mask_map': m.seg.map})
        rows.append(r)
    base = rows[0] if rows[0]['name'] == 'orig' else None
    keys = [k for k in rows[0] if k != 'name']
    with open(os.path.join(a.out, 'stress.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['name'] + keys)
        w.writeheader()
        w.writerows([{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rows])
    print(f'{a.model}  {a.split} {len(imgs)}장' + ('  (seg)' if seg else ''))
    print('변화      ' + '  '.join(f'{k:>10}' for k in keys))
    for r in rows:
        cells = []
        for k in keys:
            s = f'{r[k]:.3f}'
            if base and r is not base:
                s += f'({100 * (r[k] - base[k]):+.0f})'
            cells.append(f'{s:>10}')
        print(f"{r['name']:8}  " + '  '.join(cells))
    shutil.rmtree(work)


if __name__ == '__main__':
    main()
