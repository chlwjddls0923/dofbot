#!/usr/bin/env bash
# train.sh — DofBot 물체 3클래스 YOLO 학습 (DGX)
#   ※ 12/06 상단 카메라 계획 때 것. 최종 모델(seg)은 이 파일로 학습하지 않음 → label/exp_seg_robust.sh (train/README.md)
#   EPOCHS=2 NAME=probe bash train.sh          # ① 2 epoch만: 메모리와 epoch당 시간 확인
#   bash train.sh                              # ② 본 학습 → runs/dofbot3/weights/best.pt
#   MODEL=yolo26n.pt NAME=y26 bash train.sh    # 다른 모델로 비교
#   IMGSZ=1280 NAME=s1280 bash train.sh        # 입력 크기 비교
#   AMP=False bash train.sh                    # GB10 에서 Xid/MMU 오류가 나면
#   터미널이 끊겨도 계속: setsid nohup bash train.sh > logs/run.out 2>&1 &   →  tail -f logs/dofbot3.log
#
# 설정 이유:
#   model  yolo11n  파이5 CPU에서 돌릴 가장 작은 모델 (터렛 r4와 같은 레시피로 시작)
#   imgsz  960      상단 카메라 1280x960 에서 물체가 약 23px/cm → 960으로 줄여도 USB 짧은 변 25px 이상.
#                   손목 카메라 640x480 사진은 확대되어 들어감
#   hsv_h  0.015    ⚠️ 터렛은 0.3(색 무시)이었지만, 여기는 색도 종류 구분의 단서라 작게 둠
#   scale  0.3      상단 카메라 높이가 조금씩 달라져도 되게 (0.7~1.3배)
#   degrees 10      물체가 여러 방향으로 놓임
#   flipud 0        손목 카메라는 위아래가 정해진 시점이라 뒤집지 않음
set -euo pipefail
source "$(dirname "$0")/env.sh"
DATA=${DATA:-$ROOT/dataset/data.yaml}
NAME=${NAME:-dofbot3}
[ -f "$DATA" ] || { echo "데이터셋 없음: $DATA  (먼저 python build_dataset.py --raw <촬영 폴더>)"; exit 1; }

yolo detect train model=${MODEL:-yolo11n.pt} data="$DATA" imgsz=${IMGSZ:-960} \
  epochs=${EPOCHS:-150} patience=${PATIENCE:-40} batch=${BATCH:-32} workers=${WORKERS:-8} \
  cache=ram device=${DEVICE:-0} seed=0 amp=${AMP:-True} \
  hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 \
  mosaic=1.0 close_mosaic=10 \
  project="$ROOT/runs" name="$NAME" exist_ok=True 2>&1 | tee "logs/$NAME.log"

echo "✅ 학습 끝: runs/$NAME/weights/best.pt  → 다음: python eval.py --model runs/$NAME/weights/best.pt"
