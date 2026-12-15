# exp_config.sh — exp_seg_obj.sh / exp_seg_follow.sh / exp_seg_rot90.sh / exp_seg_robust.sh 가 같이 읽는 설정 (source 해서 씀)
# 최종 데이터가 정해지면 여기만 고친다. V·SINGLES·ENVPFX·EPOCHS·PATIENCE·RUNS·LOGS·STRESS 는 환경변수로 덮어쓸 수 있다.
# START·DS3·OBJS·BASE 는 덮어쓸 수 없다 (DS3·OBJS 는 V 를 따라 바뀜).
#   V       : 데이터셋 이름 꼬리. 3종 데이터셋 = $ROOT/dataset_seg_$V, 물건 표 = label/objects_$V.csv
#             (데이터셋과 objects_v5d.csv 는 DGX /data/dofbot/repo/train 에만 있고 git 에는 없음. train/README.md 참고)
#             체계별 데이터셋 = dataset_seg_${V}_cls4 / _obj7 (없으면 exp_seg_obj.sh 가 만듦)
#   SINGLES : 물건 하나짜리 세션의 pred.csv (장면 그룹을 알려 줌, make_variants.py 용)
#   ENVPFX  : 평가 환경 사진 이름 접두어 (act_eval.py --prefix, 쉼표로 구분)
#   EPOCHS / PATIENCE : 학습 길이. 스크립트 점검용 짧은 실행은 EPOCHS=1
#   RUNS / LOGS / STRESS : 결과 폴더. 점검용 실행은 따로 두어 진짜 실행과 섞이지 않게
V=${V:-v5d}
SINGLES=${SINGLES:-"/data/dofbot/labeling/vinyl_1212/pre/pred.csv /data/dofbot/labeling/saeukkang_1212/pre/pred.csv /data/dofbot/labeling/bongtu_1212/pre/pred.csv"}
ENVPFX=${ENVPFX:-v1212b,s1212k,b1212t,v1212__,n1212__,m1212__}
EPOCHS=${EPOCHS:-150}; PATIENCE=${PATIENCE:-50}
RUNS=${RUNS:-$ROOT/runs}; LOGS=${LOGS:-$ROOT/logs}; STRESS=${STRESS:-$ROOT/stress}
START="$ROOT/runs/v5a_base/weights/best.pt"
DS3="$ROOT/dataset_seg_$V"; OBJS="$ROOT/label/objects_$V.csv"
BASE="imgsz=640 batch=16 workers=8 cache=ram device=0 hsv_h=0.015 hsv_s=0.5 hsv_v=0.4 degrees=10 translate=0.1 scale=0.3 fliplr=0.5 flipud=0.0 mosaic=1.0 close_mosaic=10"
mkdir -p "$LOGS" "$STRESS"
