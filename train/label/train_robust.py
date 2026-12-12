#!/usr/bin/env python3
"""
환경 변화에 강한 seg 학습: ultralytics 기본 증강 + albumentations 사진 변형(조명 색온도, 밝기, 잡음, 흐림, 압축, 그림자).
yolo CLI 로는 albumentations 목록을 넘길 수 없어서 Python API 로 학습한다 (hyp.augmentations).

  python label/train_robust.py --name v5d_c4_robust --model runs/v5a_base/weights/best.pt \
      --data dataset_seg_v5d_cls4/data.yaml --project runs -- epochs=150 patience=50 imgsz=640 batch=16 ...

왜: v5d_c4 의 조명·흐림 변형 시험(act_eval --perturb, 평가 환경 val)에서
  노란 조명 60%, 잡음 72%, 푸른 조명 86%, 흔들림 89%, 밝게 92% (원본 97.5%) — records/robust_v5d.md
변형은 평가에 쓰는 stress_eval.py 와 구현이 다르다 (PlanckianJitter 는 흑체 색온도, 잡음·흐림은 폭이 무작위).
그래도 같은 종류의 변화라서, 변형 시험 점수는 실제보다 좋게 나올 수 있다. 원본 점수와 로봇 시험을 같이 본다.
"""
import argparse

import albumentations as A


def robust_augs():
    return [
        A.PlanckianJitter(mode='blackbody', temperature_limit=(3000, 15000), sampling_method='uniform', p=0.5),
        A.RandomBrightnessContrast(brightness_limit=(-0.5, 0.4), contrast_limit=(-0.4, 0.3), p=0.5),
        A.RandomGamma(gamma_limit=(60, 160), p=0.2),
        A.OneOf([A.GaussNoise(std_range=(0.02, 0.09), p=1.0),
                 A.ISONoise(color_shift=(0.01, 0.05), intensity=(0.1, 0.6), p=1.0)], p=0.35),
        A.OneOf([A.MotionBlur(blur_limit=(3, 15), p=1.0),
                 A.GaussianBlur(blur_limit=(3, 9), p=1.0),
                 A.MedianBlur(blur_limit=5, p=1.0)], p=0.3),
        A.ImageCompression(quality_range=(25, 90), p=0.25),
        A.RandomShadow(shadow_roi=(0, 0, 1, 1), num_shadows_limit=(1, 2), shadow_dimension=4, p=0.15),
        A.CLAHE(p=0.05),
        A.ToGray(p=0.02),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', required=True); ap.add_argument('--model', required=True)
    ap.add_argument('--data', required=True); ap.add_argument('--project', required=True)
    ap.add_argument('--no-robust', action='store_true', help='albumentations 변형 없이 (비교용)')
    ap.add_argument('kv', nargs='*', help='yolo 설정 key=value')
    a = ap.parse_args()
    kw = {}
    for s in a.kv:
        k, v = s.split('=', 1)
        try: v = int(v)
        except ValueError:
            try: v = float(v)
            except ValueError: v = {'True': True, 'False': False}.get(v, v)
        kw[k] = v
    if not a.no_robust:
        kw['augmentations'] = robust_augs()
    from ultralytics import YOLO
    YOLO(a.model).train(data=a.data, project=a.project, name=a.name, exist_ok=True, **kw)


if __name__ == '__main__':
    main()
