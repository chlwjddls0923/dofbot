#!/usr/bin/env bash
# exp_seg_follow.sh — 라벨 체계 비교 뒤 후속 실험 (records/exp_follow_design.md)
#   cd train && SCH=cls4 TAG=c4 setsid nohup bash label/exp_seg_follow.sh > logs/exp_seg_follow.out 2>&1 < /dev/null &
# SCH: 고른 체계 (cls3 / cls4 / obj7), TAG: 모델 이름 꼬리 (c3 / c4 / o7), EVAL_SCH: act_eval 체계 (기본 SCH)
# 설정(데이터셋 이름, 평가 환경 접두어, 결과 폴더)은 exp_config.sh. 기준 모델 ${V}_$TAG 는 exp_seg_obj.sh 가 만든 것
# 모두 v5a_base 에서 시작, BASE 설정 같음, $EPOCHS epoch / patience $PATIENCE. 바꾸는 것만 다름
# 12/13 03:50 계획 변경: over2·over3(비닐 사진 반복)·color(색온도 데이터셋)는 돌리지 않고 exp_seg_robust.sh 로 넘어감
#   (records/robust_v5d.md 2절, results_follow.md). 그래서 아래 학습 줄을 주석으로 두고, 평가는 있는 모델만 넣는다.
set -uo pipefail
source "$(dirname "$0")/../env.sh"
source "$(dirname "$0")/exp_config.sh"
SCH=${SCH:?}; TAG=${TAG:?}; EVAL_SCH=${EVAL_SCH:-$SCH}
if [ "$SCH" = cls3 ]; then DS="$DS3"; else DS="${DS3}_$SCH"; fi
VAR="$ROOT/variants_${V}_$SCH"
echo "설정: V=$V SCH=$SCH TAG=$TAG EPOCHS=$EPOCHS RUNS=$RUNS"

SP=""; for p in $SINGLES; do SP="$SP --single-pred $p"; done
python label/make_variants.py --ds "$DS" --objects $OBJS --split-json "$ROOT/dataset_seg_v5b/split.json" $SP --out "$VAR"

run() {   # 이름 data.yaml seed
  local name=$1 data=$2 seed=$3
  [ -f "$RUNS/$name/weights/best.pt" ] && { echo "건너뜀: $name"; return; }
  echo "=== $name  $(date)"
  yolo segment train model=$START data="$data" epochs=$EPOCHS patience=$PATIENCE seed=$seed $BASE \
       project="$RUNS" name=$name exist_ok=True > "$LOGS/$name.log" 2>&1
  grep -a -o "Scanning [^ ]*labels" "$LOGS/$name.log" | sort -u
}
B=${V}_${TAG}
run ${B}_s1     "$DS/data.yaml" 1          # seed 반복
run ${B}_s2     "$DS/data.yaml" 2
run ${B}_sub25  "$VAR/sub25.yaml" 0        # 서브샘플링 (학습 곡선)
run ${B}_sub50  "$VAR/sub50.yaml" 0
run ${B}_sub75  "$VAR/sub75.yaml" 0
# run ${B}_over2  "$VAR/over2.yaml" 0        # 주황 봉지·접은 비닐 사진 반복 (돌리지 않음)
# run ${B}_over3  "$VAR/over3.yaml" 0
# run ${B}_color  "$VAR/color_ds/data.yaml" 0  # 색온도 변화 (돌리지 않음, rb 증강이 대신함)

M=""
for n in $B ${B}_s1 ${B}_s2 ${B}_sub25 ${B}_sub50 ${B}_sub75; do
  [ -f "$RUNS/$n/weights/best.pt" ] && M="$M --model $n:$EVAL_SCH:$RUNS/$n/weights/best.pt"
done
echo "=== 행동 단위 평가: val 전체 conf 0.4 $(date)"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 $M --out "$LOGS/act_follow_${B}_val.csv"
echo "=== 행동 단위 평가: val 평가 환경 사진 ($ENVPFX) conf 0.4"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" $M --out "$LOGS/act_follow_${B}_env.csv"
echo "=== 종류별 mAP (val)"
for n in ${B}_s1 ${B}_s2 ${B}_sub25 ${B}_sub50 ${B}_sub75; do
  [ -f "$RUNS/$n/weights/best.pt" ] || continue
  echo "--- $n"
  yolo segment val model="$RUNS/$n/weights/best.pt" data="$DS/data.yaml" split=val imgsz=640 batch=16 \
       project="$RUNS/eval" name=${n}_val exist_ok=True 2>&1 | grep -E "^\s+all" | tail -1
done
echo "=== 스트레스 시험 (val, 조명·흐림 등) $(date)"
python label/stress_eval.py --model "$RUNS/${V}_c3/weights/best.pt" --data "$DS3/data.yaml" --out "$STRESS/${V}_c3" 2>&1 | tail -14
for n in $B; do
  [ "$n" = "${V}_c3" ] && continue
  python label/stress_eval.py --model "$RUNS/$n/weights/best.pt" --data "$DS/data.yaml" --out "$STRESS/$n" 2>&1 | tail -14
done
echo "=== 끝 $(date)"
