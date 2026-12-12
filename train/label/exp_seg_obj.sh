#!/usr/bin/env bash
# exp_seg_obj.sh — 라벨 체계만 바꿔서 비교 (records/exp_obj_design.md)
#   cd train && setsid nohup bash label/exp_seg_obj.sh > logs/exp_seg_obj.out 2>&1 < /dev/null &
# 세 모델 모두 v5a_base 에서 시작, 같은 사진·같은 나눔·같은 설정(exp_seg_v5.sh 의 BASE), 150 epoch / patience 50
#   v5b_base : cls3 (paper/vinyl/plastic, 초코파이도 vinyl)  ← 이미 있음
#   v5b_c4   : cls4 (paper/vinyl/plastic/other, 초코파이 = other)
#   v5b_o7   : obj7 (물건 7종)
# 데이터셋은 build_obj_dataset.py 로 만든 dataset_seg_v5b_cls4 / dataset_seg_v5b_obj7
set -uo pipefail
source "$(dirname "$0")/../env.sh"
BASE="imgsz=640 batch=16 workers=8 cache=ram device=0 seed=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"
START="$ROOT/runs/v5a_base/weights/best.pt"

run() {   # 이름 데이터셋
  local name=$1 ds=$2
  [ -f "$ROOT/runs/$name/weights/best.pt" ] && { echo "건너뜀: $name (이미 있음)"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$START data="$ds/data.yaml" epochs=150 patience=50 $BASE \
       project="$ROOT/runs" name=$name exist_ok=True > "logs/$name.log" 2>&1
  yolo segment val model="$ROOT/runs/$name/weights/best.pt" data="$ds/data.yaml" split=val imgsz=640 batch=16 \
       project="$ROOT/runs/eval" name=${name}_val exist_ok=True 2>&1 | grep -E "^\s+(all|paper|vinyl|plastic|other|crumpled|juice|folded|orange|chocopie|yogurt|white)" | tail -8
}

run v5b_c4 "$ROOT/dataset_seg_v5b_cls4"
run v5b_o7 "$ROOT/dataset_seg_v5b_obj7"
echo "=== 행동 단위 평가 (val, conf 0.4 = 로봇과 같은 값) $(date)"
python label/act_eval.py --objects /data/dofbot/labeling/objects_v5b.csv --ds "$ROOT/dataset_seg_v5b" --split val --conf 0.4 \
  --model v5b_base:cls3:"$ROOT/runs/v5b_base/weights/best.pt" \
  --model v5b_c4:cls4:"$ROOT/runs/v5b_c4/weights/best.pt" \
  --model v5b_o7:obj7:"$ROOT/runs/v5b_o7/weights/best.pt" --out logs/act_eval_val_c04.csv
python label/act_eval.py --objects /data/dofbot/labeling/objects_v5b.csv --ds "$ROOT/dataset_seg_v5b" --split val --conf 0.25 \
  --model v5b_base:cls3:"$ROOT/runs/v5b_base/weights/best.pt" \
  --model v5b_c4:cls4:"$ROOT/runs/v5b_c4/weights/best.pt" \
  --model v5b_o7:obj7:"$ROOT/runs/v5b_o7/weights/best.pt" --out logs/act_eval_val_c025.csv
echo "=== 끝 $(date)"
