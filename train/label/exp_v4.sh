#!/usr/bin/env bash
# exp_v4.sh — 정리된 라벨(dataset_wrist_v4b)로 학습 설정 비교. val 로만 고르고 test 는 마지막에 한 번.
#   cd train && setsid nohup bash label/exp_v4.sh > logs/exp_v4.out 2>&1 &
# 각 실험이 끝나면 label/obj_eval.py 로 물건별 점수 (logs/exp_v4_<이름>.eval)
set -uo pipefail
source "$(dirname "$0")/../env.sh"
DATA=$ROOT/dataset_wrist_v4b/data.yaml
LAB=${LAB:-/data/dofbot/labeling}          # raw_v4, tags_v4.json 이 있는 곳
BASE="imgsz=640 batch=32 workers=8 cache=ram device=0 seed=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"

run() {   # 이름 모델 epochs patience [추가 설정...]
  local name=$1 model=$2 ep=$3 pat=$4; shift 4
  [ -f "$ROOT/runs/$name/weights/best.pt" ] && { echo "건너뜀: $name (이미 있음)"; return; }
  echo "=== $name  $(date)"
  yolo detect train model=$model data="$DATA" epochs=$ep patience=$pat $BASE "$@" \
       project="$ROOT/runs" name=$name exist_ok=True > "logs/$name.log" 2>&1
  python "$ROOT/label/obj_eval.py" --model "$ROOT/runs/$name/weights/best.pt" --raw "$LAB/raw_v4" \
       --tags "$LAB/tags/tags_v4.json" --split val > "logs/exp_v4_$name.eval" 2>&1
  tail -18 "logs/exp_v4_$name.eval"
}

run v4_n150     yolo11n.pt 150 40
run v4_n300     yolo11n.pt 300 100
run v4_n300_mix yolo11n.pt 300 100 mixup=0.1 copy_paste=0.0 erasing=0.4
run v4_s300     yolo11s.pt 300 100
echo "=== 끝 $(date)"
