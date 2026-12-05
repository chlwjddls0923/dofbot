#!/usr/bin/env python3
"""
학습한 .pt → 파이5용 NCNN 모델 (입력 크기별)

  python export_ncnn.py --model runs/dofbot3/weights/best.pt --out ncnn_dofbot3
  python export_ncnn.py --model runs/dofbot3/weights/best.pt --out ncnn_dofbot3 --check-image dataset/val/images/<사진>.jpg

만드는 것 (NCNN 은 변환할 때 입력 크기가 고정됨):
  736x960_ncnn_model    상단 카메라 1280x960 사진을 학습 크기(960)로 줄여서 검출  ← 기본
  960x1280_ncnn_model   상단 카메라 원본 크기 (작은 물체가 안 잡힐 때, 약 2배 느림)
  480x640_ncnn_model    손목 카메라 640x480 (대비책: 상단 카메라가 안 될 때)
폴더 이름이 _ncnn_model 로 끝나야 ultralytics 가 NCNN 으로 인식함 (터렛에서 겪은 문제).
pnnx 가 DGX(aarch64)에 설치되지 않으면 x86 PC 에서 변환. 결과(.param/.bin)는 어느 장비에서나 같음.

파이에서 쓰기:
  from ultralytics import YOLO
  m = YOLO('ncnn_dofbot3/736x960_ncnn_model', task='detect')
  r = m.predict(img_bgr, imgsz=(736, 960), conf=0.25)[0]   # r.boxes.xyxy, r.boxes.cls, r.boxes.conf
"""
import argparse
import shutil
import tempfile
from pathlib import Path

SIZES = {'736x960_ncnn_model': (736, 960), '960x1280_ncnn_model': (960, 1280), '480x640_ncnn_model': (480, 640)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--sizes', nargs='*', default=list(SIZES), help='만들 것만 고르기')
    ap.add_argument('--check-image', help='주면 .pt 와 NCNN 결과 박스를 나란히 출력 (변환 확인)')
    a = ap.parse_args()
    from ultralytics import YOLO

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(a.model, out / 'best.pt')
    for name in a.sizes:
        sz = SIZES[name]
        with tempfile.TemporaryDirectory() as td:          # 원본 옆에 export 폴더가 생기지 않게 복사본으로
            w = Path(td) / 'model.pt'
            shutil.copyfile(a.model, w)
            res = YOLO(str(w)).export(format='ncnn', imgsz=list(sz), device='cpu')
            if (out / name).exists():
                shutil.rmtree(out / name)
            shutil.move(res, out / name)
        print('만듦:', out / name)

    if a.check_image:
        def fmt(r):
            return [[round(float(v), 1) for v in b] + [int(c), round(float(p), 3)]
                    for b, c, p in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy())]
        for name in a.sizes:
            sz = SIZES[name]
            pt = YOLO(a.model).predict(a.check_image, imgsz=sz, conf=0.25, device='cpu', verbose=False)[0]
            nc = YOLO(str(out / name), task='detect').predict(a.check_image, imgsz=sz, conf=0.25, verbose=False)[0]
            print(f'\n[{name}]  [x1, y1, x2, y2, 클래스, 신뢰도]  (좌표가 1px 안쪽으로 같으면 정상)')
            print('  pt  :', fmt(pt))
            print('  ncnn:', fmt(nc))


if __name__ == '__main__':
    main()
