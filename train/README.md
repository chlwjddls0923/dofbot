# train — 손목 카메라 쓰레기 분할 모델 학습 (DGX)

손목 카메라(640×480) 사진으로 쓰레기를 찾고 종류를 나누는 **YOLO11n-seg** 를 학습하고, 파이5용 NCNN 으로 변환합니다.
학습은 배정받은 DGX(x86_64, A100 MIG, 드라이버 535 = CUDA 12.2)에서 했습니다. **공용 서버는 `/data` 아래만 유지**되므로
저장소를 `/data` 아래에 둡니다 (실제 위치 `/data/dofbot/repo`, 라벨링 작업 폴더 `/data/dofbot/labeling`).

처음 계획은 상단 카메라(1280×960)와 손목 카메라를 같이 쓰는 3클래스 detect 였지만, 12/07 에 상단 카메라를 쓰지 않기로 했습니다.
그 계획 때 만든 `train.sh`(detect 학습, imgsz 960)와 `eval.py`(상단/손목 카메라별 상자 점수)는 최종 모델에 쓰지 않았습니다.
최종 학습은 `label/exp_seg_robust.sh`, 평가는 `label/act_eval.py` 와 `yolo segment val` 로 했습니다 (아래 3절).

## 최종 모델: `ncnn_wrist_seg_v5d_c4_rb/`

| | |
|---|---|
| 모델 | YOLO11n-seg, 종류 4개: 0 paper / 1 vinyl / 2 plastic / 3 other(초코파이). 로봇은 other 를 vinyl 로 바꿔 씀 (`robot/run_wrist_task.py` `TASK1_NAME_MAP`) |
| 파일 | `best.pt` (DGX `runs/v5d_c4_rb/weights/best.pt`, md5 `1b4bbc4b…`), `480x640_ncnn_model/` (`model.ncnn.param`·`.bin`(md5 `74856ceb…`)·`metadata.yaml`, task `segment`, 입력 480×640 고정) |
| 학습 | `dataset_seg_v5d_cls4` (3,791장: train 2,919 / val 499 / test 373), `v5a_base` 에서 시작, 사진 변형 증강 rb (`label/train_robust.py`), 150 epoch · patience 50 설정 |
| 결과 | test(선택 뒤 한 번): 원본 474/493, 평가 환경 변형 33종 합계 96.6% (`label/records/robust_v5d.md` 5·6절) |
| 로봇에서 | `robot/models/` 로 복사해서 씀 (최상위 `README.md`). NCNN 폴더는 `metadata.yaml` 의 task 로 열어야 함 (아래 4절) |

git 에 들어 있는 모델은 이것 하나입니다 (`.gitignore` 의 `train/ncnn_*/`, `*.pt` 에 걸리지만 예외로 넣음).
이 폴더의 다른 `ncnn_*/` 폴더(`ncnn_wrist_v4`, `ncnn_wrist_seg_v5d_c3` 등)는 비교용으로 받아 둔 것이고 git 밖입니다.

## 1. 흐름 (최종 모델이 나온 순서)

```
[파이] capture_sweep.py 사진·영상 ─▶ [DGX] label/ 예비 라벨 → 사람 검수 → 데이터셋 ─▶ 학습(seg) ─▶ export_ncnn ─▶ [파이] robot/models/
```

| 날짜 | 단계 | 스크립트 (`label/`) | 결과·기록 (`label/records/`) |
|---|---|---|---|
| 12/06~07 | 사진에 상자 라벨 (Grounding DINO) → 교차 모델 검수 → 장면 단위 split | `detect` `merge` `filter` `export` `folds` `mine` `apply`, `../build_dataset.py` | `raw_v4`, `split_v1.json`, v4 detect 모델 (`exp_v4.sh`, `results_v4.md`). seg 데이터셋은 이 장면 나눔을 그대로 이어받음 |
| 12/11 | 손으로 그린 다각형 200장 (X-AnyLabeling) | `manual_to_yolo.py`, `exp_seg_m200.sh` | `dataset_seg_m200`, `m200_ft` (`results_seg_m200.md`) |
| 12/11 | m200_ft 예비 라벨 879장 검수 → 수작업 199 + 예비 839 | `prelabel_seg` `prelabel_geomcheck` `prelabel_fix`, `exp_seg_v5.sh` | `dataset_seg_v5a`, **`v5a_base`** (이후 모든 학습의 시작 가중치) |
| 12/11 | 추가 사진·영상 596장 | `frames_from_video` `prelabel_seg` `prelabel_fix --fixes` | `dataset_seg_v5b`, `v5b_base` (`v5b_new_data_review.md`) |
| 12/12 | 평가 환경 세션(물건 하나짜리 3개, 영상 3개), 물건 이름 붙이기 | `single_prelabel` `merge_single`, `prelabel_autofix` `json_to_yolo` `objlabel` `merge_yolo` | `dataset_seg_v5d` 3,791장 + 물건 표 `objects_v5d.csv` (`video_1212vm_labels.md`) |
| 12/12 | 라벨 체계 비교 cls3 / cls4 / obj7 → **cls4** | `build_obj_dataset.py`, `exp_seg_obj.sh`, `act_eval.py` | `dataset_seg_v5d_cls4`, `v5d_c4` (`results_exp_obj.md`) |
| 12/12~13 | seed·데이터 양, 90° 회전 → 데이터보다 조명·잡음이 문제 | `exp_seg_follow.sh`, `exp_seg_rot90.sh`, `stress_eval.py` | `results_follow.md`, `rot90_v5d.md` |
| 12/13 | 사진 변형 증강 rb → **최종 `v5d_c4_rb`** | `exp_seg_robust.sh` → `train_robust.py` | `robust_v5d.md` |
| 12/13 | NCNN 변환과 확인 | `../export_ncnn.py`, `ncnn_parity.py` | `ncnn_wrist_seg_v5d_c4_rb/`, `pi_compat_v5d_c4_rb.md` |

스크립트마다 하는 일과 실행 예는 [`label/README.md`](label/README.md) 에 있습니다.

| 이 폴더 파일 | 역할 |
|---|---|
| `setup_dgx.sh` | 학습 venv: 장비에 맞는 torch(GB10 cu130 / A100 드라이버 535 cu121) + ultralytics 8.4.227 + albumentations 2.0.8 + ncnn·pnnx, GPU 확인 |
| `env.sh` | venv 켜기, 캐시를 이 폴더 안에 (공용 계정 보호). 모든 `.sh` 가 자동으로 읽음 |
| `export_ncnn.py` | .pt → 파이5용 NCNN (480×640). `--check-image` 로 .pt 와 상자 비교 |
| `build_dataset.py` | v4 단계: `raw_*/scene_*` 장면 폴더 → detect 데이터셋, 장면 단위 split (`split_v1.json` 을 만든 스크립트, seed 2). 상단/손목 카메라를 나누는 부분은 상단 카메라 계획 때 것 |
| `train.sh`, `eval.py` | 상단 카메라 계획 때 detect 학습·평가. 쓰지 않음 (위 설명) |

## 2. 환경 (처음 한 번)

```bash
# dofbot 저장소를 DGX /data 아래에 받은 뒤
cd dofbot/train
bash setup_dgx.sh
```

- 학습 venv(`train/venv`)는 ultralytics·albumentations 용입니다. Grounding DINO 라벨링 venv 는 따로입니다 (`label/README.md` 환경).
- albumentations 는 `label/train_robust.py` 가 씁니다. 깔려 있으면 ultralytics 기본 증강(Blur·MedianBlur·ToGray·CLAHE)도 켜지므로,
  12/11 이후(v5a_base 부터) 학습을 같게 하려면 꼭 있어야 합니다.

## 3. 최종 모델 다시 만들기

DGX 의 `/data/dofbot/repo/train` 에 아래 "저장소에 없는 것" 이 있어야 합니다.

```bash
cd train && source env.sh
# rb(최종)와 rbs(큰 모델 비교)를 학습하고 행동 단위 평가·변형 시험까지
setsid nohup bash label/exp_seg_robust.sh > logs/exp_seg_robust_v5d.out 2>&1 < /dev/null &
# 변환 (pnnx 가 안 깔리면 다른 PC 에서. 결과는 같음)
python export_ncnn.py --model runs/v5d_c4_rb/weights/best.pt --out ncnn_wrist_seg_v5d_c4_rb
# 변환 확인: 평가 환경 val 사진에서 NCNN 과 .pt 의 상자가 같은지 (기록: 상자 1,500개 모두 일치)
python label/ncnn_parity.py --pt runs/v5d_c4_rb/weights/best.pt --ncnn ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model \
    --ds dataset_seg_v5d --split val --prefix v1212b,s1212k,b1212t,v1212__,n1212__,m1212__ --perturb orig,warm,noise,bright
```

설정(데이터셋 이름, 평가 환경 사진 접두어, epoch)은 `label/exp_config.sh` 에 모여 있습니다.

## 4. 파이에서 쓰기

```python
from ultralytics import YOLO
m = YOLO('ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model', task='segment')   # metadata.yaml 의 task
r = m.predict(img_bgr, imgsz=(480, 640), conf=0.4)[0]    # r.boxes.xyxy / cls / conf, r.masks.xy
```

- NCNN 폴더를 task 없이 열면 파이의 ultralytics 8.3.253 은 detect 로 열어, seg 출력의 마스크 계수를 종류로 읽습니다
  (없는 종류 번호 13·17·25, 신뢰도 1 초과: `label/records/interim_model_v5d_c3_ep82.md`, 파이에서 KeyError 17: `pi_compat_v5d_c4_rb.md`).
  로봇 코드 `auto_grasp.YoloDetector` 는 metadata.yaml 의 task 를 읽어 엽니다.
- 로봇은 종류를 가리지 않고 겹친 상자를 합칩니다 (`agnostic_nms=True`).

## 저장소에 없는 것

사진·데이터셋·학습 결과는 용량 때문에 git 밖(DGX)에 있습니다: `raw/`, `dataset*/`, `runs/`, `venv/`, `.cache/`, `logs/`, 최종 모델을 뺀 `ncnn_*/`.
그 밖에 **저장소만으로는 다시 만들 수 없는 것**:

| 무엇 | 어디에 쓰나 | 상태 |
|---|---|---|
| `runs/seg_v1_n150` (SAM 마스크로 학습한 첫 seg 모델) | 시작 가중치 사슬의 맨 앞: seg_v1_n150 → m200_ft → v5a_base → v5d_c4_rb | 학습 스크립트와 SAM 마스크 데이터셋은 커밋한 적이 없고, 학습 날짜·설정도 기록에 없음. DGX 의 가중치를 그대로 써야 함 |
| `dataset_seg_v5a` 를 만든 명령 | 수작업 199 + 예비 라벨 839 (`manual_to_yolo.py`) | 명령이 기록에 없음. `manual_to_yolo.py` 는 `raw_v4` 폴더(장면 이름 + 프레임 번호)도 읽음 |
| 검수 번호표 `index.csv` | `prelabel_fix.py`·`prelabel_autofix.py`·`prelabel_boxedge.py` 의 `--index`. `records/fix_*.json` 의 번호가 이 표의 no | 만든 스크립트는 맥에서 쓴 시트 스크립트라 저장소에 없음. 번호 규칙: m200ft 는 `prelabel_seg.py` 의 `review.csv` 순서, 그 뒤 세션(v5b_new, video_1212·1212v·1212m)은 예비 라벨 폴더의 json 이름순으로 1부터 (v5b_new 는 `fix_v5b_new_log.csv` 와 맞음). 번호→파일 표가 records 에 남은 것은 m200ft(`prelabel_m200ft_check.csv`)와 v5b_new(`fix_v5b_new_log.csv`)뿐 |
| `label/objects_v5d.csv` (물건 표, 약 6,000줄) | `exp_config.sh` 의 `OBJS`: act_eval·pose_check·build_obj_dataset·make_variants | DGX `train/label/` 에서 만들고(`merge_yolo.py --objects-out`) 커밋하지 않음. records 에는 v5b·v5bv 표만 있음 |
| `raw_v4`, `labels_clean.csv` | `raw_v4`: v4 상자 라벨, seg 데이터셋의 장면 나눔. `labels_clean.csv`: `label/detect.py` 입력(사진별 종류) | DGX `/data/dofbot/labeling`. `labels_clean.csv` 를 만든 코드는 저장소에 없음 |
