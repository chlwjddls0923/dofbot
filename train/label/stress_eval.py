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
--only 없이 돌리면 1차(PERTURB) 12종. --only 로는 2차(PERTURB2) 이름도 고를 수 있음 (예: --only orig,warm2,glare)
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


def motion(img, k=11, vert=False):
    ker = np.zeros((k, k), np.float32)
    if vert:
        ker[:, k // 2] = 1.0 / k
    else:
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
    'noise': lambda im, rng: noise(im, rng, 12),
    'jpeg': lambda im, rng: jpeg(im),
    'shadow': lambda im, rng: shadow(im, rng),
}


# ---- 2차 변형: 학습 증강(train_robust.py)에 없는 종류이거나, 더 세거나, 둘을 겹친 것 ----
# 1차 변형은 증강과 같은 종류라 점수가 좋게 나올 수 있어서, 처음 보는 변화에도 버티는지 따로 본다.
def gamma(img, g):
    return ((255 * (np.arange(256) / 255.0) ** g).astype(np.uint8))[img]


def sat(img, k):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * k, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


def vignette(img, edge=0.4):
    """가운데는 그대로, 모서리로 갈수록 어두워짐 (모서리 0.4배)."""
    h, w = img.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = (((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2) / 2
    return np.clip(img * (1 - (1 - edge) * r2)[..., None], 0, 255).astype(np.uint8)


def gradient(img, rng, lo=0.45, hi=1.35):
    """한쪽은 밝고 반대쪽은 어두운 조명 (창가, 스탠드). 방향은 사진마다 무작위."""
    h, w = img.shape[:2]
    th = rng.uniform(0, 2 * np.pi)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (x - w / 2) * np.cos(th) + (y - h / 2) * np.sin(th)
    t = (t - t.min()) / (t.max() - t.min())
    return np.clip(img * (lo + (hi - lo) * t)[..., None], 0, 255).astype(np.uint8)


def glare(img, rng, amp=140):
    """조명이 책상에 비친 밝은 얼룩 1~2개."""
    h, w = img.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    out = img.astype(np.float32)
    for _ in range(int(rng.integers(1, 3))):
        cx, cy, s = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(0.12, 0.25) * w
        out += amp * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * s * s))[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def lowres(img, k=0.5):
    h, w = img.shape[:2]
    small = cv2.resize(img, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def lowlight(img, rng, g=0.3, sigma=6):
    """어두운 곳에서 카메라가 감도를 올린 사진: 0.3배로 찍히고 잡음이 낀 뒤 다시 밝게 올림 (잡음도 같이 커짐)."""
    x = img.astype(np.float32) * g + rng.normal(0, sigma, img.shape)
    return np.clip(x / g * 0.8, 0, 255).astype(np.uint8)


def noise(img, rng, sigma):
    return np.clip(img + rng.normal(0, sigma, img.shape), 0, 255).astype(np.uint8)


PERTURB2 = {
    'warm2': lambda im, rng: gain(im, .6, .9, 1.25),        # 더 센 노란 조명 (B/R 0.48, 학습 범위 0.51 밖)
    'cool2': lambda im, rng: gain(im, 1.35, 1.0, .7),       # 더 센 푸른 조명 (B/R 1.93, 학습 범위 1.79 밖)
    'green': lambda im, rng: gain(im, .85, 1.1, .85),       # 형광등 초록빛
    'magenta': lambda im, rng: gain(im, 1.1, .85, 1.1),     # 자주빛
    'dark3': lambda im, rng: gain(im, .2, .2, .2),
    'bright125': lambda im, rng: gain(im, 1.25, 1.25, 1.25),
    'bright2': lambda im, rng: gain(im, 1.8, 1.8, 1.8),
    'gamma05': lambda im, rng: gamma(im, 0.5),              # 어두운 곳이 들뜸
    'gamma2': lambda im, rng: gamma(im, 2.0),               # 어두운 곳이 더 가라앉음
    'desat': lambda im, rng: sat(im, 0.3),
    'sat': lambda im, rng: sat(im, 1.7),
    'vignette': lambda im, rng: vignette(im),
    'gradient': lambda im, rng: gradient(im, rng),
    'glare': lambda im, rng: glare(im, rng),
    'lowres': lambda im, rng: lowres(im),
    'lowlight': lambda im, rng: lowlight(im, rng),
    'warmdark': lambda im, rng: gain(im, .375, .475, .575),  # 노란 조명 + 0.5배
    'warmnoise': lambda im, rng: noise(gain(im, .75, .95, 1.15), rng, 12),
    'motion_v': lambda im, rng: motion(im, 15, vert=True),
    'motion2': lambda im, rng: motion(im, 21),
    'noise2': lambda im, rng: noise(im, rng, 25),
}
ALL = {**PERTURB, **PERTURB2}   # act_eval.py --perturb 가 쓰는 표. 이 파일의 main 은 --only 가 없으면 1차(PERTURB)만 돌린다


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--data', required=True, help='YOLO data.yaml')
    ap.add_argument('--split', default='val')
    ap.add_argument('--out', required=True)
    ap.add_argument('--only', help='쉼표로 일부만 (예: orig,dark,warm). 2차 변형 이름도 됨 (예: orig,warm2,glare)')
    ap.add_argument('--conf', type=float, default=0.001, help='mAP 계산용 (ultralytics 기본)')
    a = ap.parse_args()
    from ultralytics import YOLO
    d = yaml.safe_load(open(a.data))
    root = d.get('path', os.path.dirname(a.data))
    img_dir = os.path.join(root, d[a.split])
    lab_dir = img_dir.replace(os.sep + 'images', os.sep + 'labels')
    imgs = sorted(glob.glob(os.path.join(img_dir, '*.jpg')))
    want = [n for n in (a.only or '').split(',') if n]
    bad = [n for n in want if n not in ALL]
    if a.only and (bad or not want):
        raise SystemExit(f'모르는 변형 이름: {bad or a.only!r}. 고를 수 있는 것: {",".join(ALL)}')
    names = [n for n in ALL if n in want] if want else list(PERTURB)     # 표 순서대로 (orig 가 있으면 맨 앞 = 기준)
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
            cv2.imwrite(os.path.join(di, os.path.basename(p)), ALL[n](cv2.imread(p), rng))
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
