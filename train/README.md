# train — 물체 3클래스 YOLO 학습 (DGX)

상단 카메라(OV5647, 1280×960)와 손목 카메라(640×480)로 찍은 사진으로
물체 3개(종이 / 비닐 / 플라스틱)를 찾고 구분하는 YOLO를 학습하고, 파이5용 NCNN으로 변환합니다.
환경 설정과 변환 방식은 `auto_aim_turret/YOLO`에서 GB10으로 학습했던 방법을 따랐고,
지금 배정받은 DGX(x86_64, A100 MIG, 드라이버 535 = CUDA 12.2)에서도 돌도록 torch 빌드를 자동으로 고릅니다.
**공용 서버는 `/data` 아래만 유지**되므로 저장소를 `/data` 아래에 둡니다.

```
[파이] 촬영 → raw/scene_XXXX/  ─▶ [DGX] build_dataset → train → eval → export_ncnn ─▶ [파이] NCNN 검출
```

| 파일 | 역할 |
|---|---|
| `setup_dgx.sh` | venv + 장비에 맞는 torch(GB10 cu130 / A100 드라이버 535 cu121) + ultralytics 설치, GPU 확인 |
| `env.sh` | venv 켜기, 캐시를 이 폴더 안에 (공용 계정 보호). 모든 `.sh`가 자동으로 읽음 |
| `build_dataset.py` | 장면 폴더 → YOLO 데이터셋. **장면 단위**로 train/val/test 나누기 |
| `train.sh` | 학습 |
| `eval.py` | 전체·카메라별·클래스별 점수 |
| `export_ncnn.py` | 파이5용 NCNN 변환 (입력 크기별) |

## 1. 환경 (처음 한 번)

```bash
# dofbot 저장소를 DGX 개인 폴더에 받은 뒤
cd dofbot/train
bash setup_dgx.sh
```

## 2. 데이터 넣기

파이에서 찍은 장면 폴더들을 `train/raw/` 에 복사합니다.

```
raw/scene_0012/
  top.jpg          top.txt           ← 상단 카메라
  wrist_b045.jpg   wrist_b045.txt    ← 손목 카메라 (이름이 wrist 로 시작)
  scene.json       {"objects": ["paper", "vinyl"]}
```

- 라벨 txt: YOLO 형식 `클래스번호 cx cy w h` (0~1). **0=paper, 1=vinyl, 2=plastic**
  (이름을 바꾸려면 `build_dataset.py` 의 `NAMES` 또는 `--names`)
- 빈 txt = 물체 없는 사진. 빈 보드 장면은 `scene.json` 에 `"objects": []` 로 두면 txt 없이도 들어감
- txt 가 없거나 형식이 틀린 사진은 경고를 띄우고 건너뜀

## 3. 데이터셋 만들기

```bash
python build_dataset.py --raw raw --out dataset --dry-run   # 나눈 결과와 장수표만 보기
python build_dataset.py --raw raw --out dataset
```

- 같은 장면의 상단·손목 사진은 **모두 같은 split** 에 들어갑니다. 사진 단위로 나누면 비슷한 사진이
  train 과 val 양쪽에 들어가 점수가 부풀려지기 때문입니다.
- val·test 에 3클래스가 모두 들어가도록 섞는 seed 를 자동으로 찾습니다. 그래도 빠지면 경고가 나옵니다.
- 기본 비율: val 15% / test 10% (장면 수 기준)

## 4. 학습

```bash
EPOCHS=2 NAME=probe bash train.sh      # 먼저 2 epoch: 메모리·시간 확인
bash train.sh                          # 본 학습 → runs/dofbot3/weights/best.pt
setsid nohup bash train.sh > logs/run.out 2>&1 &   # 터미널이 끊겨도 계속
tail -f logs/dofbot3.log
```

| 설정 | 값 | 이유 |
|---|---|---|
| model | `yolo11n.pt` | 파이5 CPU용 가장 작은 모델. `MODEL=yolo26n.pt` 로 비교 가능 |
| imgsz | 960 | 상단 카메라에서 물체 약 23px/cm → 960으로 줄여도 USB 짧은 변 25px 이상. `IMGSZ=1280` 비교 가능 |
| epochs / patience | 150 / 40 | 데이터가 적어 조금 길게, 40번 연속 안 나아지면 멈춤 |
| batch | 32 | 메모리 부족하면 `BATCH=16` (`-1` 자동은 GB10 통합 메모리에서 과하게 잡혀 안 씀) |
| hsv_h | **0.015** | 터렛은 0.3(색 무시)이었지만, 여기는 **색도 종류를 구분하는 단서**라 작게 |
| scale | 0.3 | 상단 카메라 높이가 조금씩 달라져도 되게 |
| degrees | 10 | 물체가 여러 방향으로 놓임 |
| flipud | 0 | 손목 카메라는 위아래가 정해진 시점 |
| amp | True | GB10 에서 Xid/MMU 오류가 나면 `AMP=False` |

## 5. 평가

```bash
python eval.py --model runs/dofbot3/weights/best.pt                      # val 전체 + top/wrist 카메라별
python eval.py --model runs/dofbot3/weights/best.pt --compare runs/y26/weights/best.pt
python eval.py --model runs/dofbot3/weights/best.pt --final              # test: 마지막에 한 번만
```

- 모델끼리 비교는 **mAP50-95** 로 (mAP50 은 거의 항상 0.99 근처라 차이가 안 보임)
- 클래스별 R(찾은 비율)이 낮은 물체 → 그 물체 사진을 더 찍기
- `runs/eval/*/confusion_matrix.png` 에서 서로 헷갈리는 물체 확인
- 상단과 손목 점수 차이가 크면 모델을 카메라별로 나누는 것을 고려

## 6. 파이5용 변환

```bash
python export_ncnn.py --model runs/dofbot3/weights/best.pt --out ncnn_dofbot3 \
       --check-image dataset/val/images/<아무 사진>.jpg
```

| 폴더 | 용도 |
|---|---|
| `736x960_ncnn_model` | 상단 카메라, 학습 크기 (기본) |
| `960x1280_ncnn_model` | 상단 카메라 원본 크기 (작은 물체가 안 잡힐 때, 약 2배 느림) |
| `480x640_ncnn_model` | 손목 카메라 (대비책) |

- `--check-image`: .pt 와 NCNN 박스 좌표가 1px 안쪽으로 같으면 변환 정상
- `pnnx` 가 DGX 에 안 깔리면 x86 PC 에서 변환 (결과는 어느 장비에서나 같음)
- `ncnn_dofbot3/` 폴더를 파이로 복사 후:

```python
from ultralytics import YOLO
m = YOLO('ncnn_dofbot3/736x960_ncnn_model', task='detect')
r = m.predict(img_bgr, imgsz=(736, 960), conf=0.25)[0]    # r.boxes.xyxy / cls / conf
```

## git 에 안 올리는 것

`raw/`, `dataset/`, `runs/`, `ncnn_*/`, `venv/`, `.cache/`, `logs/` (사진·모델·환경은 용량이 커서 따로 옮김)
