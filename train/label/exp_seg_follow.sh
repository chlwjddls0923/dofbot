#!/usr/bin/env bash
# exp_seg_follow.sh — 라벨 체계 비교 뒤 후속 실험 (records/exp_follow_design.md)
#   cd train && SCH=cls4 TAG=c4 setsid nohup bash label/exp_seg_follow.sh > logs/exp_seg_follow.out 2>&1 < /dev/null &
# SCH: 고른 체계 데이터셋 이름 (cls4 / obj7), TAG: 모델 이름 꼬리 (c4 / o7), EVAL_SCH: act_eval 체계 (cls4 / obj7)
# 모두 v5a_base 에서 시작, BASE 설정 같음, 150 epoch / patience 50. 바꾸는 것만 다름
set -uo pipefail
source "$(dirname "$0")/../env.sh"
SCH=${SCH:?}; TAG=${TAG:?}; EVAL_SCH=${EVAL_SCH:-$SCH}
BASE="imgsz=640 batch=16 workers=8 cache=ram device=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"
START="$ROOT/runs/v5a_base/weights/best.pt"
DS="$ROOT/dataset_seg_v5bv_$SCH"; V="$ROOT/variants_$SCH"; OBJS="$ROOT/label/objects_v5bv.csv"

python label/make_variants.py --ds "$DS" --objects $OBJS --split-json "$ROOT/dataset_seg_v5b/split.json" \
  --single-pred /data/dofbot/labeling/vinyl_1212/pre/pred.csv --out "$V"

run() {   # 이름 data.yaml seed
  local name=$1 data=$2 seed=$3
  [ -f "$ROOT/runs/$name/weights/best.pt" ] && { echo "건너뜀: $name"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$START data="$data" epochs=150 patience=50 seed=$seed $BASE \
       project="$ROOT/runs" name=$name exist_ok=True > "logs/$name.log" 2>&1
  grep -a -o "Scanning [^ ]*labels" "logs/$name.log" | sort -u
}
run v5bv_${TAG}_s1     "$DS/data.yaml" 1          # seed 반복
run v5bv_${TAG}_s2     "$DS/data.yaml" 2
run v5bv_${TAG}_sub25  "$V/sub25.yaml" 0          # 서브샘플링 (학습 곡선)
run v5bv_${TAG}_sub50  "$V/sub50.yaml" 0
run v5bv_${TAG}_sub75  "$V/sub75.yaml" 0
run v5bv_${TAG}_over2  "$V/over2.yaml" 0          # 주황 봉지·접은 비닐 사진 반복
run v5bv_${TAG}_over3  "$V/over3.yaml" 0
run v5bv_${TAG}_color  "$V/color_ds/data.yaml" 0  # 색온도 변화

M=""
for n in v5bv_${TAG} v5bv_${TAG}_s1 v5bv_${TAG}_s2 v5bv_${TAG}_sub25 v5bv_${TAG}_sub50 v5bv_${TAG}_sub75 v5bv_${TAG}_over2 v5bv_${TAG}_over3 v5bv_${TAG}_color; do
  M="$M --model $n:$EVAL_SCH:$ROOT/runs/$n/weights/best.pt"
done
echo "=== 행동 단위 평가: val 전체 conf 0.4 $(date)"
python label/act_eval.py --objects $OBJS --ds "$ROOT/dataset_seg_v5bv" --split val --conf 0.4 $M --out logs/act_follow_val.csv
echo "=== 행동 단위 평가: val 평가 환경 접은 비닐 (v1212b) conf 0.4"
python label/act_eval.py --objects $OBJS --ds "$ROOT/dataset_seg_v5bv" --split val --conf 0.4 --prefix v1212b $M --out logs/act_follow_v1212b.csv
echo "=== 종류별 mAP (val)"
for n in v5bv_${TAG}_s1 v5bv_${TAG}_s2 v5bv_${TAG}_sub25 v5bv_${TAG}_sub50 v5bv_${TAG}_sub75 v5bv_${TAG}_over2 v5bv_${TAG}_over3 v5bv_${TAG}_color; do
  echo "--- $n"
  yolo segment val model="$ROOT/runs/$n/weights/best.pt" data="$DS/data.yaml" split=val imgsz=640 batch=16 \
       project="$ROOT/runs/eval" name=${n}_val exist_ok=True 2>&1 | grep -E "^\s+all" | tail -1
done
echo "=== 스트레스 시험 (val, 조명·흐림 등) $(date)"
python label/stress_eval.py --model "$ROOT/runs/v5bv_c3/weights/best.pt" --data "$ROOT/dataset_seg_v5bv/data.yaml" --out stress/v5bv_c3 2>&1 | tail -14
for n in v5bv_${TAG} v5bv_${TAG}_color; do
  python label/stress_eval.py --model "$ROOT/runs/$n/weights/best.pt" --data "$DS/data.yaml" --out "stress/$n" 2>&1 | tail -14
done
echo "=== 끝 $(date)"
