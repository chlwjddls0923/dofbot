#!/usr/bin/env python3
"""
학습한 .pt → 파이5용 NCNN 모델 (손목 카메라 640x480)

  python export_ncnn.py --model runs/v5d_c4_rb/weights/best.pt --out ncnn_wrist_seg_v5d_c4_rb
  python export_ncnn.py --model runs/v5d_c4_rb/weights/best.pt --out ncnn_wrist_seg_v5d_c4_rb --check-image <손목 사진>.jpg

만드는 것: <out>/best.pt (원본 복사), <out>/480x640_ncnn_model/ (NCNN 은 변환할 때 입력 크기가 고정됨)
폴더 이름이 _ncnn_model 로 끝나야 ultralytics 가 NCNN 으로 인식함 (터렛에서 겪은 문제).
pnnx 가 DGX 에 설치되지 않으면 다른 PC 에서 변환. 결과(.param/.bin)는 어느 장비에서나 같음.
--check-image 는 사진 한 장만 본다. 여러 장·변형 사진으로 확인하려면 label/ncnn_parity.py.

파이에서 쓰기 (로봇 코드 auto_grasp.YoloDetector 와 같은 방법):
  NCNN 폴더는 metadata.yaml 의 task 로 열어야 함. 폴더만 주면 파이의 ultralytics 8.3.253 은 detect 로 열어
  seg 모델의 마스크 계수를 종류로 읽음 (종류 번호 17 등, label/records/pi_compat_v5d_c4_rb.md)
  m = YOLO('ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model', task='segment')
  r = m.predict(img_bgr, imgsz=(480, 640), conf=0.4)[0]   # r.boxes.xyxy, r.boxes.cls, r.boxes.conf, r.masks.xy
"""
import argparse
import os
import shutil
import tempfile
from pathlib import Path

# 상단 카메라용 736x960·960x1280 은 12/07 상단 카메라를 안 쓰기로 해서 뺌 (legacy 브랜치에 있음)
SIZES = {'480x640_ncnn_model': (480, 640)}


def ncnn_task(folder):
    """NCNN 폴더의 metadata.yaml 에 적힌 task (segment / detect). 없으면 None (ultralytics 가 정함)."""
    meta = os.path.join(folder, 'metadata.yaml')
    if not os.path.exists(meta):
        return None
    import yaml
    with open(meta) as f:
        return (yaml.safe_load(f) or {}).get('task')


def check(model, folder, sz, image):
    """.pt 와 NCNN 의 결과 상자를 나란히 출력 (변환 확인)."""
    from ultralytics import YOLO

    def fmt(r):
        return [[round(float(v), 1) for v in b] + [int(c), round(float(p), 3)]
                for b, c, p in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy())]
    task = ncnn_task(folder)
    pt = YOLO(model).predict(image, imgsz=sz, conf=0.25, device='cpu', verbose=False)[0]
    nc = YOLO(str(folder), task=task).predict(image, imgsz=sz, conf=0.25, verbose=False)[0]
    print(f'\n[{Path(folder).name}] task {task}  [x1, y1, x2, y2, 클래스, 신뢰도]  (종류가 같고 좌표가 몇 px 안쪽이면 정상)')
    print('  pt  :', fmt(pt))
    print('  ncnn:', fmt(nc))
    return pt, nc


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
        for name in a.sizes:
            check(a.model, out / name, SIZES[name], a.check_image)


if __name__ == '__main__':
    main()
