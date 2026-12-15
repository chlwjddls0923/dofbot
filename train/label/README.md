# label — 손목 카메라 사진 자동 라벨 + 검수 (DGX)

`capture_sweep.py`로 찍은 사진에는 사진마다 종류(class)만 적혀 있고 박스가 없습니다.
이 폴더의 스크립트로 박스를 만들고, 교차 모델로 틀린 라벨을 찾아 고친 뒤 `train/raw/` 형식(`scene_*/wrist_*.jpg + .txt + scene.json`)으로 내보냅니다.

```
labels.csv + 사진 ─▶ detect (Grounding DINO) ─▶ merge ─▶ filter ─▶ export ─▶ raw_v1
raw_vN ─▶ folds ─▶ 교차 학습 2개 ─▶ mine (후보) ─▶ 사람 검수 ─▶ apply ─▶ raw_vN+1   (반복)
raw_vN ─▶ tag (val/test 물건 이름) ─▶ obj_eval (물건별 점수)
```

**최종 결과:** `v5d_c4_rb` (YOLO11n-seg, 4종), test(선택 뒤 한 번) 원본 474/493, 평가 환경 변형 33종 합계 96.6% → [`records/robust_v5d.md`](records/robust_v5d.md).
최종 모델까지의 순서, 다시 만드는 명령, 저장소에 없는 입력은 [`../README.md`](../README.md).
(12/07 v4 상자 모델: test 에서 잘 보이는 물체 97.3%, 종류 틀림 0 → [`records/results_v4.md`](records/results_v4.md). 위 그림은 이 v4 단계 흐름)

| 파일 | 역할 | venv |
|---|---|---|
| `detect.py` | 글자 프롬프트로 박스 찾기. 클래스는 csv 값을 그대로 씀 (한 세션 안 물체는 같은 종류) | labeling |
| `merge.py` | 프롬프트를 바꿔 다시 돌린 결과 합치기 | labeling |
| `filter.py` | 색종이·화면 전체·겹친·아주 작은 박스 제거 | labeling |
| `export.py` | 장면 나누기(14자세 1묶음, 물체를 안 옮긴 묶음은 합침) + raw 형식 쓰기. `--fix` 로 사람 수정 반영 | labeling |
| `viz.py` | 확인용 묶음 그림 | labeling |
| `folds.py` | train+val 장면을 반으로 나눈 2-fold (test 장면은 절대 안 넣음) | 아무거나 |
| `mine.py` | 교차 모델 예측 vs 라벨 → 후보(miss / doubt / cls) + 그림 | train |
| `apply.py` | 검수에서 고른 후보만 새 raw 폴더에 반영 | labeling |
| `tag.py` | v4: val/test 박스에 물건 이름(ball, carton, chocopie, snack, bag, bottle) | labeling |
| `obj_eval.py` | v4: 물건별 찾음·종류 틀림·못 찾음, 헛검출 (`--show` 폴더에 틀린 것 목록 bad.json) | train |
| `offline_plan.py` | 로봇 없이 auto_grasp 잡기 계획 시험 (`--model` YOLO, `--repo ../../robot`). 12/08 의 규칙 방식 비교(`compare_rule_yolo.py`, 결과 `records/compare_v1.md`)는 규칙 방식 검출(`detect_objects`)이 main 의 `robot/auto_grasp.py` 에서 빠져 main 에서는 돌릴 수 없음. 그때 로봇 코드는 `legacy` 브랜치 | train |
| `manual_to_yolo.py` | X-AnyLabeling 수작업 다각형 json → YOLO seg 데이터셋 (기존 split 유지, 12/11 사진은 바퀴·영상은 영상 단위 묶음, `--test-groups`) | 아무거나 |
| `exp_seg_m200.sh` | 수작업 200장으로 yolo11n-seg 학습 (COCO 시작 vs seg v1 시작) | train |
| `exp_seg_v5.sh` | v5 학습: 수작업 199 + 검수 예비 라벨 839 (`dataset_seg_v5a`), 기준선 `v5a_base` / 12/11 새 데이터 596장 더한 `dataset_seg_v5b` 로 `v5b_base` | train |
| `prelabel_seg.py` | seg 모델로 예비 다각형 라벨 (X-AnyLabeling json) + 검수 순서표 `review.csv` | train |
| `prelabel_geomcheck.py` | 예비 라벨 숫자 검사: 가는 선·모서리 조각·색지 색·겹침 → csv | train |
| `prelabel_fix.py` | 검사 결과를 예비 라벨에 적용(제외·삭제·합치기·종류 바꾸기·가는 선 제거), 새 폴더로 출력. `--fixes` 로 목록 json 지정 (없으면 12/11 m200ft 목록) | train |
| `prelabel_autofix.py` | 규칙으로 `prelabel_fix.py` 수정 목록 만들기: 가시 정리, 중복 조각 지움(`--dup`), 엉킨 사진 뺌(`--tangle`), `--only vinyl`, 손으로 고른 `--exclude` | train |
| `objlabel.py` | 마스크 색으로 물건 이름 붙이기(구긴 종이·주스팩·접은 비닐·주황 봉지·초코파이·요구르트병·흰 컵) + 애매한 것 확인 시트 | train |
| `objsheet_all.py` | 물체 조각 전부를 자동 이름별로 모은 8×8 확인 시트 (`#id 종류`) | train |
| `build_obj_dataset.py` | 물건 이름으로 데이터셋 다시 만들기: `--scheme obj7 / cls4(초코파이=other) / cls3` | train |
| `single_prelabel.py` | 물건 하나짜리 세션 예비 라벨 (예측 마스크를 합쳐 그 물건으로) + 검수 시트 | train |
| `json_to_yolo.py` | 검수한 json → YOLO 모양, 영상 단위로 train/val/test | train |
| `merge_yolo.py` | 물체 여럿인 YOLO 데이터 + 물건 이름(auto.csv + 수정 목록)을 기존 데이터셋에 합침, 종류는 물건 이름에서 다시 정함 | train |
| `merge_single.py` | 그 세션을 검수 목록 반영해 기존 데이터셋에 장면 단위로 합침, 물건 표에 줄 추가 | train |
| `act_eval.py` | 행동 단위 평가: 물건마다 맞는 시트로 가는지 / 초코파이를 안 잡는지 / 헛것 (체계가 달라도 비교 가능). `--perturb` 변형 사진으로, 테스크 1 기준 표, 보이는 크기로 나눈 표(`--small`) | train |
| `pose_check.py` | 자세별 진단: 누운 요구르트병·세로 비닐·컵 등을 골라 물체마다 ok/low/wrong/miss, 사진 90° 돌림 비교, 조각 시트 | train |
| `video_rt_eval.py` | 실시간 검출 흉내: 영상 전 프레임 검출 → 이동 중/멈춤 비교, 앞뒤 ±k 프레임 따라가며 투표 vs 한 장 판정 | train |
| `make_rot90.py` | 비닐 있는 train 사진을 90° 돌려 더한 데이터셋 (마스크 좌표도 돌림, over2와 사진 수 같음) | train |
| `exp_seg_rot90.sh` | 90° 돌린 사진 학습 `v5d_c4_rot90` + 행동 평가 + 자세별 진단 | train |
| `exp_seg_obj.sh` | 라벨 체계 비교 실험 (`${V}_c3/c4/o7`, 체계별 데이터셋 없으면 만듦) | train |
| `exp_config.sh` | 네 실험 스크립트(`exp_seg_obj` / `_follow` / `_rot90` / `_robust`) 공통 설정: 데이터셋 이름 V, 평가 환경 접두어, epoch, 결과 폴더 (점검용 EPOCHS=1) | train |
| `make_variants.py` | 후속 실험용 train 목록·데이터셋 (장면 단위 서브샘플링, 주황 봉지·접은 비닐 사진 반복, 색온도 변화) | train |
| `exp_seg_follow.sh` | 후속 실험 실행 (`SCH=cls4 TAG=c4`): seed 1·2, 데이터 25·50·75%. over2·over3·color 는 계획을 바꿔 돌리지 않음 | train |
| `frames_from_video.py` | 손목 카메라 녹화 영상 → 학습용 프레임 (간격·차이 기준으로 비슷한 장면 빼기, 프레임별 자세 csv). 기본 `--step 15 --diff 15` = 실제로 쓴 값 | train |
| `prelabel_boxedge.py` | 예비 라벨에서 박스 경계에 잘린 직선 변(번짐) 찾기 | train |
| `stress_eval.py` | 조명·색온도·흐림·잡음·그림자로 바꾼 사진에서 점수 하락. 1차 12종(`PERTURB`) + 2차 21종(`PERTURB2`: 학습 증강에 없는 종류·더 센 것·겹친 것). 기본은 1차만, `--only` 로 2차 이름도 고름 | train |
| `train_robust.py` | 사진 변형 증강(albumentations)을 넣은 seg 학습. `--aug rb`(색온도·밝기·잡음·흐림·압축·그림자) / `--aug rb2`(+ 과다 노출·빛 얼룩) | train |
| `exp_seg_robust.sh` | 환경 변화에 강한 모델 실험: `v5d_c4_rb`(최종), `v5d_c4_rbs` 학습 + 행동 평가 + 변형 시험. rb2 학습 줄은 주석 | train |
| `ncnn_parity.py` | 변환 확인: NCNN(480×640, 로봇 코드와 같은 방법으로 엶)과 .pt의 상자·종류·신뢰도 비교 (NMS 는 기본값, 로봇은 agnostic) | train |

## 환경

```bash
# labeling venv: torch 2.5.1(cu121, 드라이버 535) + transformers 4.49 (5.x 는 torch 2.5 에서 안 됨)
uv venv --python 3.11 venv
uv pip install --python venv/bin/python "torch==2.5.1" "torchvision==0.20.1" "transformers==4.49.0" "accelerate<1.5" \
   opencv-python-headless pillow --extra-index-url https://download.pytorch.org/whl/cu121 --index-strategy unsafe-best-match
export HF_HOME=/data/cache/hf
```
`mine.py`, `obj_eval.py` 는 ultralytics 가 있는 `train/venv` 에서 (`source ../env.sh`).

## 실행 예 (2026-12-07 데이터)

```bash
python detect.py --csv src/session_20261207_152839/labels_clean.csv --out det/s1207.json --box-th 0.2
python detect.py ... --cls vinyl   --out det/s1207_vinyl2.json    # 프롬프트를 바꾼 뒤 클래스별로 다시
python detect.py ... --cls plastic --out det/s1207_plastic2.json
python merge.py det/s1207_m.json det/s1207.json det/s1207_vinyl2.json det/s1207_plastic2.json
python filter.py det/s1207_m.json src/session_20261207_152839 det/s1207_mf.json
python export.py det/s1207_mf.json src/session_20261207_152839 raw_v1b --tag d1207 --fix records/fix_s1207.json

python folds.py --raw raw_v1b --split records/split_v1.json --out folds_v1
# fold0/fold1 학습 (yolo11n, imgsz 640) 후
python mine.py --raw raw_v1b --folds folds_v1 --models fold0.pt fold1.pt --out mine_v1
python apply.py --raw raw_v1b --out raw_v2 --cands mine_v1/cands.json --accept <records/review.md 의 번호>
```

## 알게 된 것

- Grounding DINO 는 **문구가 하나면 한 물체만** 잡는 경향이 있음: `plastic bottle.` → `plastic bottle. plastic cup.` 으로 바꾸니 여러 병을 다 잡음
- vinyl 에는 과자 봉지와 **투명 비닐봉지**가 섞여 있음 → `transparent plastic bag.` 추가
- 빨강/초록/파랑 색종이(놓는 위치)를 `juice carton` 으로 잡음 → `filter.py` 색종이 규칙
- 빨간 우유팩처럼 보이는 것은 **주스팩 윗면** (유통기한 2027.06 인쇄)
- 교차 모델 후보는 대부분 화면 가장자리에 걸친 물체와, DINO 가 빈 바닥에 낸 화면 전체 박스였음

## 기록 (`records/`)

| 파일 | 내용 |
|---|---|
| `split_v1.json` | 고정 split. **test 7장면은 학습·검수 판단에 쓰지 않음** (마지막 평가에 한 번만) |
| `fix_s1206.json`, `fix_s1207.json` | 1차 사람 수정 (클래스 바꾸기·박스 지우기) |
| `review.md` | 교차 모델 후보 검수에서 받아들인 번호 |
| `tags_v4.json` | val/test 박스의 물건 이름 (물건별 검증용) |
| `results_v4.md` | 학습 설정 비교와 최종 test 점수, 모델 위치 |
| `compare_v1.md` | 규칙 방식 vs YOLO (손목 사진 test) |
| `offline_plan_v1.md` | auto_grasp 잡기 계획 로봇 없이 시험 |
| `manual_1211_review.md` | 12/11 수작업 다각형 200장 검토, seg 데이터셋 split 근거 |
| `split_m200.json` | 수작업 200장의 train/val/test (사진마다 근거) |
| `stress_v4_n150.md` | 스트레스 시험 기준선: 노란 조명에 매우 약함 |
| `train_design_v5.md` | 다양한 환경을 위한 학습 설계 (증강·촬영·검증·실험 순서) |
| `results_seg_m200.md` | 수작업 200장 seg 학습 (m200_ft 선택), 879장 예비 라벨과 검수 표시 |
| `prelabel_m200ft_check.md` (+`.csv`) | 예비 라벨 879장 전수 검사: 정상 774, 고칠 것 83, 반복 오류 7종 |
| `new_session_20261211_182349_check.md` | 추가 촬영 196장 확인: 피크닉 주스팩(잘못 넣음), 흰 컵, 비닐 없음, v5a_ext 결과 |
| `capture_plan_v5b.md` | 추가 촬영 목록(우선순위·양)과 근거: v5a_base 조명·흔들림 테스트(`stress_v5a_base.csv`) |
| `video_session_20261211_192519_check.md` | 손목 카메라 영상 20개(12,123프레임) 확인: 6종 모두 있음, 조명 변화 없음, 계획 대비 빠진 항목 |
| `v5b_new_data_review.md` (+`fix_v5b_new.json`, `fix_v5b_new_log.csv`) | 12/11 사진·영상 841장 검수: 596장 사용(피크닉·엉킨 마스크 제외), 컵 오분류 31장 수정, `dataset_seg_v5b` 구성, `v5b_base` 학습 |
| `results_seg_v5b.md` (+`v5b_vs_v5a_hard1/2.jpg`) | v5b_base 결과: val mAP는 v5a_base와 같음(편향 주의), 하얀 컵 오분류는 줄어 v5b_base 채택 |
| `video_session_20261212_141455_check.md` (+`video_1212_new_wrapper.jpg`) | 12/12 영상 20개 확인: 조명은 어제와 같음, 구긴 주황 과자 봉지가 새로 나옴, 투명 비닐 안 보임 |
| `object_counts_v5b.md` (+`objcount.py`, `vinyl3.py`) | v5b 물건별 마스크 수: 주황 과자 봉지 약 115, 투명 비닐 약 260, 초코파이 약 475 (대상 아님) |
| `object_counts_all.md` (+`allcount.py`) | 모은 데이터 전체 2,709장 물건별 수: 주황 봉지 약 345 (12/12 약 190), 투명 비닐 약 335 (평가 환경 0) |
| `object_labels_v5b.md` (+`objects_v5b.csv`, `objlabel_fix_v5b.json`) | v5b 마스크 2,558개에 물건 이름 (526개 눈으로 확인, 94개 수정), obj7·cls4 데이터셋 |
| `vinyl_session_20261212_150843.md` (+`fix_vinyl_1212.json`, `vinyl_1212_prelabel_sheet01.jpg`) | 평가 환경 접은 비닐 196장: 189장 사용(비닐 보임 113, 빈 사진 76), `dataset_seg_v5bv` |
| `saeukkang_session_20261212_153252.md` (+`fix_saeukkang_1212.json`, `saeukkang_1212_prelabel_sheet01.jpg`) | 평가 환경 새우깡 봉지 151장: 150장 사용(봉지 149), `dataset_seg_v5bvk` 1,973장, train 주황 봉지 103→219 |
| `bongtu_session_20261212_154558.md` (+`fix_bongtu_1212.json`, `bongtu_1212_prelabel_sheet01.jpg`) | 평가 환경 투명 비닐봉투 150장: 모두 사용(봉지 149), `dataset_seg_v5bvkt` 2,123장, train 접은 비닐 273→379 |
| `video_1212_labels.md` (+`fix_video_1212.json`, `objlabel_fix_video_1212.json`, 시트 예시 2장) | 12/12 평가 환경 영상 666프레임 검수 → 499장, 물건 이름(초코파이·새우깡은 모양으로 직접 가름), `dataset_seg_v5c` 2,622장 |
| `video_1212vm_labels.md` (+`fix_video_1212v/m.json`, `objlabel_fix_video_1212v/m.json`, 시트 예시 3장) | 12/12 마지막 두 영상(비닐 3종 628, 6종 681프레임): 규칙 자동 수정 + 조각 전수 확인 → 576+593장, `dataset_seg_v5d` 3,791장. 동시 학습이 더 느렸던 기록 |
| `interim_model_v5d_c3_ep82.md` | 시험용 모델: v5d_c3 82 epoch(평가 환경 잡을 물건 97.8%) → 학습 끝난 최종 c3로 바꿈(`ncnn_wrist_seg_v5d_c3_final`), NCNN 변환, seg NCNN을 detect로 열면 엉망 → `auto_grasp.py` 고침 |
| `exp_obj_design.md` | 실험 설계: 라벨 체계 cls3/cls4/obj7 비교, 행동 단위 평가(`act_eval.py`) |
| `results_exp_obj.md` | 라벨 체계 비교 결과(v5d): 초코파이 안 잡음 c3 0/62 → c4·o7 60/62, c4와 o7은 동점 → **cls4 선택**, 후속 실험 시작 |
| `pose_check_v5d.md` (+시트 3장) | 로봇 시험에서 놓친 자세를 val에서 진단: 뒤집힌 컵·누운 병은 잘 잡음, 세로 비닐(화면 끝)은 9/13, 90° 회전에 조금 약함 |
| `video_rt_eval_v5d.md` | 실시간 검출 흉내(val 영상 8개, 4,888프레임): 이동 중에도 검출 수·신뢰도 같음, 투표 효과 작음(95.3→95.9~97.4%, 너그러우면 헛것 3배), 일관된 오류는 그대로 |
| `rot90_v5d.md` | 비닐 사진 1,238장을 90° 돌려 추가(v5d_c4_rot90): val 정답·mAP 차이 없음, 세로 비닐 9/13 그대로 → c4 유지, rot90 NCNN은 로봇 비교용으로 받아 둠 |
| `results_follow.md` | 후속 실험 결과(seed 1·2, 데이터 25·50·75%): seed만으로 val 정답 733~738·헛것 10~18, 25%로도 732 → 평소 조건에서는 데이터 충분, 조명·잡음에는 데이터를 늘려도 그대로 → 증강(rb)으로 |
| `pi_compat_v5d_c4_rb.md` | 최종 모델과 파이 로봇 코드의 호환성 점검(팔 안 움직임, 사진 40장): 로봇 코드 세 벌(main / 맥 브랜치 / 파이의 커밋 안 된 작업본) 정리, 파이 `.pt` 797ms·NCNN 109ms(DGX와 상자 58개 일치), **작동을 막는 문제 2개**(`other`가 `bins.json`에 없어 시작 즉시 멈춤, NCNN을 detect로 열어 종류 번호가 깨짐) → 고치는 방법(승인 전) |
| `pi_code_history_1211_1212.md` | 파이 로봇 코드가 왜 바뀌었나(파이 Claude 대화 기록 5개 대조): 12/11 첫 실물 시험 지적, 12/12 저녁 잡기 규칙 대부분(잡힘 판정·둥근 물체·누운 병·컵·그리퍼 벌림), 같은 시각 `--claude` 시험 세션과 겹침, **파이 시계 1시간 늦음**, 작업본은 커밋 없이 파이에만 있음, 우리 모델용 수정(`other`, NCNN task)은 없음 |
| `robust_v5d.md` | 평가 방식(테스크 1·2) 정리, 테스크 1 기준 재집계, c4 조명·흐림 변형 시험(노란 조명 60%, 잡음 72%; 흰 컵·접은 비닐·구긴 종이가 약함) → 계획 변경: over2·over3·color 대신 사진 변형 증강 rb / rbs → 결과: 데이터를 늘려도·conf를 낮춰도 안 고쳐짐, rb는 12종 최저 192 → 298(노란 조명 192 → 309, 잡음 229 → 309, 원본 311 → 310), 2차 변형 21종(처음 보는 변화)에서도 rb는 19종이 94~97%, c4는 최저 19% / 틀리는 것은 화면의 2% 미만 조각뿐(2% 이상 290개는 모두 정답) / rb NCNN 확인(상자 1,500개 일치) / 남은 약점(과다 노출·빛 얼룩) 보강 rb2 추가 → rb2는 rb와 동률(33종 합계 10,110 대 10,093, 2% 이상 물건 9,474 대 9,473, 헛것은 61개 많음)이라 rb 유지, 과다 노출은 학습으로 안 풀림(자동 노출이 책상을 176쯤으로 맞춰 실제로는 드묾) → rbs(큰 모델)도 낫지 않고 2.2배 느림 → **최종 `v5d_c4_rb`** → test(선택 뒤 한 번): 원본 474/493(c4 475), 평가 환경 변형 33종 합계 rb 96.6% / c4 82.0%, 최저 rb 87.3% / c4 28.7% |
| `exp_follow_design.md` | 후속 실험 설계: seed 반복, 서브샘플링(학습 곡선), 적은 물건 반복, 색온도 증강, 스트레스 시험 |
| `capture_plan_v5c.md` | 평가 환경 추가 촬영: 접은 비닐 1순위, 주황 봉지+초코파이 붙이기 (낮은 높이·색지 위는 필요 없어 뺌) |

물건 수 세기 스크립트 `objcount.py`·`vinyl3.py`·`vinylcount.py`(`video_session_20261212_141455_check.md`)·`allcount.py` 는 그때 한 번 쓴 분석이라
그 시점 색 규칙 그대로 둡니다 (`objlabel.py` 규칙과 조금 다름). 데이터셋의 물건 이름은 `objlabel.py` 만 정합니다.
