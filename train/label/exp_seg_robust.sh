#!/usr/bin/env bash
# exp_seg_robust.sh — 테스크 1(학습한 6종)을 어떤 환경에서도 잡는 모델 찾기 (records/robust_v5d.md)
#   cd train && setsid nohup bash label/exp_seg_robust.sh > logs/exp_seg_robust_v5d.out 2>&1 < /dev/null &
# 12/13 새벽 계획 변경: exp_seg_follow.sh 의 over2·over3·color 대신 이 스크립트를 돌린다.
#   이유: v5d_c4 가 노란 조명 60%, 잡음 72% 로 떨어졌다 (act_eval --perturb, 평가 환경 val, 원본 97.5%).
#   후보: rb  = c4 설정 + 사진 변형 증강 (train_robust.py: 색온도, 밝기, 잡음, 흐림, 압축, 그림자) + hsv_v 0.4→0.6
#         rbs = 같은 증강 + 더 큰 모델 (yolo11s-seg, COCO 가중치에서 시작)
#   평가: 행동 단위(val 전체·평가 환경) + 테스크 1 기준 + 조명·흐림 변형 + yolo val
# 데이터: dataset_seg_v5d_cls4 (c4 와 같음). 모두 150 epoch / patience 50, seed 0.
set -uo pipefail
source "$(dirname "$0")/../env.sh"
source "$(dirname "$0")/exp_config.sh"
DS="${DS3}_cls4"; B=${V}_c4
echo "설정: V=$V DS=$DS EPOCHS=$EPOCHS"

# 미리 재 두기 (학습과 같이 돌림): 데이터 양·seed 에 따라 변형 시험 점수가 달라지는지, conf 를 낮추면 찾는지
(
  MC=""
  for n in ${B}_sub25 ${B}_sub50 ${B}_sub75 $B ${B}_s1 ${B}_s2; do
    [ -f "$RUNS/$n/weights/best.pt" ] && MC="$MC --model $n:cls4:$RUNS/$n/weights/best.pt"
  done
  python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" \
    --perturb orig,warm,noise $MC --out "$LOGS/act_curve_stress.csv" 2> "$LOGS/act_curve_stress.err" \
    | sed -n '/테스크 1 기준/,$p' > "$LOGS/act_curve_stress.out"
  python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.25 --prefix "$ENVPFX" \
    --perturb orig,warm,noise,cool,motion,bright --model $B:cls4:$RUNS/$B/weights/best.pt --out "$LOGS/act_c4_conf25_stress.csv" \
    2> "$LOGS/act_c4_conf25_stress.err" | sed -n '/테스크 1 기준/,$p' > "$LOGS/act_c4_conf25_stress.out"
) &

run() {   # 이름 시작가중치 [train_robust.py 옵션]
  local name=$1 start=$2 extra=${3:-}
  [ -f "$RUNS/$name/weights/best.pt" ] && { echo "건너뜀: $name"; return; }
  echo "=== $name  $(date)"
  # hsv_v: BASE 의 0.4 를 뒤에 준 0.6 으로 덮어씀 (train_robust.py 는 같은 key 면 뒤 값을 씀)
  python label/train_robust.py --name $name --model "$start" --data "$DS/data.yaml" --project "$RUNS" $extra \
       epochs=$EPOCHS patience=$PATIENCE seed=0 $BASE hsv_v=0.6 > "$LOGS/$name.log" 2>&1
  grep -a -E "^ +all " "$LOGS/$name.log" | tail -1
}
run ${B}_rb  "$START"
# rb 가 끝나면 바로 변형 시험 (rbs 학습과 같이 돌림). c4 값은 logs/act_stress_c4_env.out 에 있음
[ -f "$RUNS/${B}_rb/weights/best.pt" ] && ( python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" \
    --perturb orig,dark,dark2,bright,lowcon,warm,cool,blur,motion,noise,jpeg,shadow --model ${B}_rb:cls4:$RUNS/${B}_rb/weights/best.pt \
    --out "$LOGS/act_stress_rb_env.csv" > "$LOGS/act_stress_rb_env.out" 2>&1 ) &
run ${B}_rbs "$ROOT/yolo11s-seg.pt"
# 12/13 05:55 추가 후보 rb2 (과다 노출·빛 얼룩 보강, records/robust_v5d.md 4-7·4-8). 그때는 손으로 돌렸고 rb 와 동률이라 rb 를 씀
# run ${B}_rb2 "$START" "--aug rb2"
wait

M=""
for n in $B ${B}_s1 ${B}_s2 ${B}_sub25 ${B}_sub50 ${B}_sub75 ${B}_rot90 ${B}_rb ${B}_rbs; do
  [ -f "$RUNS/$n/weights/best.pt" ] && M="$M --model $n:cls4:$RUNS/$n/weights/best.pt"
done
echo "=== 행동 단위 평가: val 전체 conf 0.4 $(date)"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 $M --out "$LOGS/act_robust_val.csv"
echo "=== 행동 단위 평가: val 평가 환경 ($ENVPFX) conf 0.4"
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" $M --out "$LOGS/act_robust_env.csv"
echo "=== 조명·흐림 변형 (val 평가 환경, conf 0.4) $(date)"
M2=""
for n in $B ${B}_s1 ${B}_rb ${B}_rbs; do
  [ -f "$RUNS/$n/weights/best.pt" ] && M2="$M2 --model $n:cls4:$RUNS/$n/weights/best.pt"
done
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 --prefix "$ENVPFX" \
  --perturb orig,dark,dark2,bright,lowcon,warm,cool,blur,motion,noise,jpeg,shadow $M2 --out "$LOGS/act_robust_stress.csv" \
  | sed -n '/테스크 1 기준/,$p'
echo "=== 조명·흐림 변형 (val 전체, conf 0.4) $(date)"
M3=""
for n in $B ${B}_rb ${B}_rbs; do
  [ -f "$RUNS/$n/weights/best.pt" ] && M3="$M3 --model $n:cls4:$RUNS/$n/weights/best.pt"
done
python label/act_eval.py --objects $OBJS --ds "$DS3" --split val --conf 0.4 \
  --perturb orig,bright,warm,cool,motion,noise $M3 --out "$LOGS/act_robust_stress_all.csv" \
  | sed -n '/테스크 1 기준/,$p'
echo "=== yolo val (val 499장)"
for n in ${B}_rb ${B}_rbs; do
  [ -f "$RUNS/$n/weights/best.pt" ] || continue
  echo "--- $n"
  yolo segment val model="$RUNS/$n/weights/best.pt" data="$DS/data.yaml" imgsz=640 batch=16 device=0 \
       project="$RUNS/eval" name=${n}_val exist_ok=True 2>&1 | grep -a -E "^ +(all|paper|vinyl|plastic|other) "
done
echo "=== 끝 $(date)"
