# 최종 모델(v5d_c4_rb)과 로봇 코드의 호환성 점검 (2026-12-13, 파이 5)

팔은 움직이지 않았다. 로봇 코드의 검출 함수(`auto_grasp.YoloDetector`, `detect_objects_yolo`)만 파이에서 불러 사진 40장을 돌렸다.

## 1. 로봇 코드가 세 벌 있다
| 위치 | 상태 | 비고 |
|---|---|---|
| GitHub `main` (= 파이 `~/choi/dofbot` 커밋 c01b416) | 12/11까지 | `bins.json` 실측값 포함 |
| 맥 `feat/wrist-seg-manual` | 9a10c4c에서 갈라짐, `main`의 c01b416·fc86958 등 5개가 없음 | 로봇 코드 수정 1건(0103a6b): NCNN task를 `metadata.yaml`에서 읽기, `other`·`chocopie`는 잡지 않음 |
| 파이 `~/choi/dofbot` 작업본 | **커밋 안 됨**, 5개 파일 +1001/−182줄, 마지막 수정 12/12 21:08 KST(파이 시계 20:08) | 실제로 로봇이 쓰는 코드. 12/12 실물 시험 반영. 0103a6b의 수정은 없음 |

- `~/choi/dofbot_claude`는 git이 아닌 사본이다(12/12 20:37 KST 복사, `--claude` 실물 시험용). 파이 시계는 한국보다 1시간 늦다. 바뀐 이유는 `pi_code_history_1211_1212.md`.

## 2. 파이 환경
- 가상환경 `~/choi/.venv-yolo11`: ultralytics 8.3.253, torch 2.1.2, OpenCV 4.8.1. **`ncnn` 패키지는 없다.**
- 그래서 `run_wrist_task.py`는 기본 모델 `models/ncnn_wrist_seg_v5d_c3`의 `best.pt`를 PyTorch로 돌린다(`default_model()`).
- 모델은 DGX의 ultralytics 8.4.227로 학습·변환했다(파이와 버전이 다름).
- 우리 모델은 파이 `~/choi/dofbot/models/ncnn_wrist_seg_v5d_c4_rb/`에 넣었다(`best.pt`, `480x640_ncnn_model`, md5는 DGX와 같음, git 제외 폴더).

## 3. 시험 결과 (평가 환경 val 40장, conf 0.4)
DGX 기준은 같은 사진을 DGX에서 `best.pt`(8.4.227)로 돌린 결과다(상자 58개). 짝은 같은 종류이면서 상자 겹침(IoU)이 0.9 이상인 것이다.

| 방식 (파이) | 상자 | DGX와 짝 | 신뢰도 차이 최대 | 추론 중앙값 | 로봇 물체 dict |
|---|---:|---:|---:|---:|---|
| rb `best.pt` (지금 로봇 방식) | 57 | 57 | 0.0008 | **797ms** | 57개, 윤곽은 모델 마스크 55·규칙 2 |
| rb NCNN, task 지정 안 함 (로봇 코드 그대로) | | | | | **실패**: detect로 열려 `KeyError: 17` |
| rb NCNN, `task='segment'` | 58 | **58** | 0.0049 | **109ms** | 58개, 모델 마스크 56·규칙 2 |
| c3 `best.pt` (참고) | 58 | | | 678ms | 58개 |
| c3 NCNN, `task='segment'` (참고) | 57 | | | 103ms | 57개 |

- NCNN은 `pip install --target /tmp/rbtest/pylib ncnn`(PyPI 1.0.20261020)으로 임시 폴더에만 깔아서 시험했다. 가상환경은 바꾸지 않았다.
- ultralytics 8.3.253 소스에는 "ARM64용 PyPI ncnn이 고장"이라며 git 소스에서 빌드해 설치하는 줄이 있다(`autobackend.py` 548~549행). 이 모델에서는 PyPI 판이 DGX와 같은 결과를 냈다.
- 파이 `.pt`는 `v1212__015_f0120`의 종이 상자(DGX 0.94)를 conf 0.25에서도 내놓지 않았다. 40장 중 이것 하나만 다르고, 큰 상자(10만 px 넘는 것) 20개는 모두 찾았다. 같은 사진을 NCNN은 찾는다.

## 4. 작동을 막는 문제
1. **시작하자마자 멈춘다.** `run_wrist_task.py` 139~141행은 모델의 모든 종류가 `bins.json`에 있어야 시작한다. 우리 모델의 `other`(초코파이)가 없어서 `bins.json 에 수거 위치가 없는 종류: ['other']`로 끝난다.
   - 검사를 넘기더라도 `other`로 잡힌 물체는 `place()`의 `bins[cls]`에서 멈춘다.
   - 테스크 1에는 초코파이가 나오지 않는다(12/13 사용자 설명). 그리고 `other` 오답은 대부분 접은 비닐이다(`robust_v5d.md`). 그래서 테스크 1에서는 `other`를 vinyl로 보는 것이 맞다.
2. **NCNN을 쓰면 분할 모델을 검출 모델로 연다.** `YoloDetector`가 `YOLO(path)`로만 열어서, 파이의 ultralytics가 task를 detect로 짐작한다. 마스크 계수를 종류로 읽어 없는 종류 번호(17 등)가 나온다.
   - 지금은 `ncnn`이 없어 `.pt`로 돌기 때문에 드러나지 않았다. 누가 `pip install ncnn`을 하면 지금 쓰는 c3 모델도 같은 이유로 멈춘다.
   - 맥 브랜치의 0103a6b에 고친 코드(`metadata.yaml`의 task로 열기)가 있지만 파이 작업본에는 없다.

## 5. 문제없는 것
- 종류 이름(paper / vinyl / plastic), 신뢰도 기준 0.4, 입력 크기(NCNN 폴더면 480×640), 마스크 윤곽 사용이 모델과 맞는다.
- 종류별 설정(`CLOSE_BY_CLS`, `DEFAULT_H`)은 이름으로 찾고, 없는 이름은 건너뛰거나(`in` 검사) 기본값을 쓴다.
- 잡힘 확인(`stay_px`)은 종류와 상관없이 상자만 본다.
- 하드웨어는 `Robot()`을 만들 때만 켜진다(`import`만으로는 팔·카메라를 건드리지 않음).

## 6. 고치는 방법 (로봇 코드, 사용자 승인 전이라 아직 안 함)
- `auto_grasp.YoloDetector`:
  - NCNN 폴더면 `metadata.yaml`의 task로 연다(0103a6b와 같음).
  - 종류 이름에서 `other`를 `vinyl`로 바꾼다(`self.names`).
  - 이 두 가지로 4절의 문제 두 개가 모두 풀린다.
- 가상환경에 `pip install ncnn`을 한다. 그러면 기본 모델이 NCNN으로 바뀌어 사진 한 장 추론이 0.8초에서 0.11초가 된다. 물체 하나에 추론을 10~12번(둘러보기 7장, 가운데 맞추기, 확인) 하므로 8초쯤 줄어든다(추정)(12/11 실물 시험에서 물체 하나 34~52초).
- 실행: `~/choi/.venv-yolo11/bin/python run_wrist_task.py --model models/ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model`

## 파일
- 파이 `/tmp/rbtest/`: `pi_test.py`(시험 스크립트), `imgs/`(사진 40장), `ref_dgx.json`, `pred_*.json`, `pylib/`(임시 ncnn)
- DGX `/data/dofbot/tmp/ref_pred.py`, `/data/dofbot/tmp/pitest/`
