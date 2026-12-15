#!/usr/bin/env bash
# exp_seg_m200.sh — 손으로 그린 다각형 200장(dataset_seg_m200, manual_to_yolo.py)으로 yolo11n-seg 학습
#   cd train && setsid nohup bash label/exp_seg_m200.sh > logs/exp_seg_m200.out 2>&1 &
# 두 가지 시작점을 비교하고 val 의 mask mAP50-95 로 고름 (test 17장은 마지막에 한 번만):
#   m200_coco : COCO 로 학습된 yolo11n-seg.pt 에서 시작
#   m200_ft   : SAM 마스크로 학습한 seg_v1_n150 에서 시작 (train 장면만 학습한 모델이라 val/test 누수 없음)
# 설정은 seg_v1_n150 학습 때와 같음 (batch 16, A100 MIG 1g.10gb). 사진이 적어서 epoch 를 늘림
# seg_v1_n150 은 최종 모델 시작 가중치 사슬의 맨 앞(seg_v1_n150 → m200_ft → v5a_base → v5d_c4_rb)인데,
#   그 학습 스크립트(DGX 의 exp_seg_v1.sh)와 SAM 마스크 데이터셋은 git 에 올린 적이 없음 → DGX runs/ 의 가중치를 그대로 씀
set -uo pipefail
source "$(dirname "$0")/../env.sh"
DS=$ROOT/dataset_seg_m200
BASE="imgsz=640 batch=16 workers=8 cache=ram device=0 seed=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"

run() {   # 이름 시작모델 epochs patience
  local name=$1 model=$2 ep=$3 pat=$4
  [ -f "$ROOT/runs/$name/weights/best.pt" ] && { echo "건너뜀: $name (이미 있음)"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$model data="$DS/data.yaml" epochs=$ep patience=$pat $BASE \
       project="$ROOT/runs" name=$name exist_ok=True > "logs/$name.log" 2>&1
  yolo segment val model="$ROOT/runs/$name/weights/best.pt" data="$DS/data.yaml" split=val imgsz=640 batch=16 \
       project="$ROOT/runs/eval" name=${name}_val exist_ok=True 2>&1 | grep -E "all|paper|vinyl|plastic" | tail -4
}

run m200_coco yolo11n-seg.pt 300 100
run m200_ft   "$ROOT/runs/seg_v1_n150/weights/best.pt" 200 60
echo "=== 끝 $(date)"
