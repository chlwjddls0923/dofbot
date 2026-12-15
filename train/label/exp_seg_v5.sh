#!/usr/bin/env bash
# exp_seg_v5.sh — 수작업 199장 + 검수한 예비 라벨 839장(dataset_seg_v5a)으로 yolo11n-seg 학습
#   cd train && setsid nohup bash label/exp_seg_v5.sh > logs/exp_seg_v5.out 2>&1 &
# 실험 순서는 records/train_design_v5.md:
#   v5a_base : 기준선. m200 과 같은 설정, 데이터만 늘림. m200_ft 에서 시작
#              (m200_ft 는 train 장면만 학습한 모델이라 val/test 누수 없음)
#   (다음 단계 A, +copy_paste, +albumentations 는 기준선 결과를 본 뒤 추가)
# 고르는 기준은 val 의 mask mAP50-95. test 는 마지막에 한 번만
# 참고: albumentations 2.0.8 이 설치된 뒤라 ultralytics 기본 Blur/MedianBlur/ToGray/CLAHE(p=0.01)가 켜져 있음
set -uo pipefail
source "$(dirname "$0")/../env.sh"
DS=$ROOT/dataset_seg_v5a
BASE="imgsz=640 batch=16 workers=8 cache=ram device=0 seed=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"

run() {   # 이름 시작모델 epochs patience [추가설정]
  local name=$1 model=$2 ep=$3 pat=$4 extra=${5:-}
  [ -f "$ROOT/runs/$name/weights/best.pt" ] && { echo "건너뜀: $name (이미 있음)"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$model data="$DS/data.yaml" epochs=$ep patience=$pat $BASE $extra \
       project="$ROOT/runs" name=$name exist_ok=True > "logs/$name.log" 2>&1
  yolo segment val model="$ROOT/runs/$name/weights/best.pt" data="$DS/data.yaml" split=val imgsz=640 batch=16 \
       project="$ROOT/runs/eval" name=${name}_val exist_ok=True 2>&1 | grep -E "all|paper|vinyl|plastic" | tail -4
}

run v5a_base "$ROOT/runs/m200_ft/weights/best.pt" 150 50
# 150 epoch 에서 best 가 126 epoch, 박스 점수는 끝까지 오름 → 이어서 더 학습.
# 처음부터 다시 높은 학습률로 시작하면 흔들리므로 auto(AdamW 0.00143)의 약 1/3 로 낮춤
run v5a_ext "$ROOT/runs/v5a_base/weights/best.pt" 150 50 "optimizer=AdamW lr0=0.0005 warmup_epochs=1"
# v5a_ext 는 이득 없음 → v5a_base 를 이어서 씀

# v5b: 12/11 사진 세션(피크닉 뺀 143장) + 녹화 영상 프레임(453장) 추가. 검수 records/fix_v5b_new.json
#   dataset_seg_v5b = v5a 1038장(같은 split) + 596장. val 에 사진 12바퀴·영상 005·015, test 에 14바퀴·영상 010·020
DS=$ROOT/dataset_seg_v5b
run v5b_base "$ROOT/runs/v5a_base/weights/best.pt" 150 50
# 비교: 두 모델을 옛 val(v5a) 과 새 val(v5b) 에서 모두 잼
for m in v5a_base v5b_base; do
  for d in v5a v5b; do
    echo "--- $m on dataset_seg_${d} val"
    yolo segment val model="$ROOT/runs/$m/weights/best.pt" data="$ROOT/dataset_seg_${d}/data.yaml" split=val imgsz=640 batch=16 \
         project="$ROOT/runs/eval" name=${m}_on_${d}_val exist_ok=True 2>&1 | grep -E "all|paper|vinyl|plastic" | tail -4
  done
done
echo "=== 끝 $(date)"
