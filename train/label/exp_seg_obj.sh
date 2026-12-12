#!/usr/bin/env bash
# exp_seg_obj.sh — 라벨 체계만 바꿔서 비교 (records/exp_obj_design.md)
#   cd train && setsid nohup bash label/exp_seg_obj.sh > logs/exp_seg_obj.out 2>&1 < /dev/null &
# 데이터: dataset_seg_v5bv = v5b 1,634장 + 12/12 평가 환경 접은 비닐 사진 189장 (merge_single.py, 장면 5·12 val, 9·14 test)
#   체계별 데이터셋은 build_obj_dataset.py --objects label/objects_v5bv.csv 로 만듦 (사진은 하드링크)
# 세 모델 모두 v5a_base 에서 시작, 같은 사진·나눔·설정(exp_seg_v5.sh 의 BASE), 150 epoch / patience 50
#   v5bv_c3 : paper / vinyl / plastic (초코파이도 vinyl)
#   v5bv_c4 : paper / vinyl / plastic / other (초코파이 = other)
#   v5bv_o7 : 물건 7종
# (12/12 첫 시도 v5b_c4 는 폴더 심볼릭 링크 때문에 옛 3종 라벨을 읽어 무효 → logs/v5b_c4_wrong_labels.log)
set -uo pipefail
source "$(dirname "$0")/../env.sh"
BASE="imgsz=640 batch=16 workers=8 cache=ram device=0 seed=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"
START="$ROOT/runs/v5a_base/weights/best.pt"
OBJS="$ROOT/label/objects_v5bv.csv"

run() {   # 이름 데이터셋
  local name=$1 ds=$2
  [ -f "$ROOT/runs/$name/weights/best.pt" ] && { echo "건너뜀: $name (이미 있음)"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$START data="$ds/data.yaml" epochs=150 patience=50 $BASE \
       project="$ROOT/runs" name=$name exist_ok=True > "logs/$name.log" 2>&1
  grep -a -o "Scanning [^ ]*labels" "logs/$name.log" | sort -u      # 라벨을 맞는 폴더에서 읽었는지 기록
  yolo segment val model="$ROOT/runs/$name/weights/best.pt" data="$ds/data.yaml" split=val imgsz=640 batch=16 \
       project="$ROOT/runs/eval" name=${name}_val exist_ok=True 2>&1 | grep -E "^\s+(all|paper|vinyl|plastic|other|crumpled|juice|folded|orange|chocopie|yogurt|white)" | tail -8
}

run v5bv_c3 "$ROOT/dataset_seg_v5bv"
run v5bv_c4 "$ROOT/dataset_seg_v5bv_cls4"
run v5bv_o7 "$ROOT/dataset_seg_v5bv_obj7"
M="--model v5b_base:cls3:$ROOT/runs/v5b_base/weights/best.pt --model v5bv_c3:cls3:$ROOT/runs/v5bv_c3/weights/best.pt --model v5bv_c4:cls4:$ROOT/runs/v5bv_c4/weights/best.pt --model v5bv_o7:obj7:$ROOT/runs/v5bv_o7/weights/best.pt"
for c in 0.4 0.25; do
  echo "=== 행동 단위 평가: val 전체, conf $c $(date)"
  python label/act_eval.py --objects $OBJS --ds "$ROOT/dataset_seg_v5bv" --split val --conf $c $M --out logs/act_eval_v5bv_val_c$c.csv
done
echo "=== 행동 단위 평가: val 중 평가 환경 접은 비닐 사진만 (v1212b), conf 0.4"
python label/act_eval.py --objects $OBJS --ds "$ROOT/dataset_seg_v5bv" --split val --conf 0.4 --prefix v1212b $M --out logs/act_eval_v5bv_val_v1212b.csv
echo "=== 끝 $(date)"
