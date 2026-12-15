# 코드 정리 기록 (12/15)

사용자 요청: "현재 파일을 레거시 브랜치로 두고 메인에는 보완한 코드로 하자. 실물 측정 없이 할 수 있는 것들만 우선 진행해"

- 로봇은 12/15 반납했다. 그래서 이번 정리는 **로봇 없이 같은 동작임을 보이거나, 로봇 없이 고친 결과를 확인할 수 있는 것**만 했다.
- 근거는 같은 날 한 코드 점검(`records/code_audit_20261215.md`, 항목 222개)이다.
- main 코드는 파이에 올리지 않았고, 로봇에서 돌려 보지도 않았다.

## 1. 브랜치

| 브랜치 | 커밋 | 내용 |
|---|---|---|
| `legacy` | 020f240 | 12/14 평가 때 쓴 코드 + 코드 점검 기록. 이 뒤로는 바꾸지 않음 |
| `main` | legacy 뒤 커밋들 (아래 표) | 정리한 코드 |
| `pi` | main 에서 갈라짐 (6장) | 파이에서 실행하는 파일만. 사용자가 기본 브랜치로 정함 (12/16) |

## 2. main 커밋

| 커밋 | 종류 | 내용 |
|---|---|---|
| e70600e | 정리 (동작 같음) | 쓰지 않는 인자·분기를 지움: h_hint, recheck, 늘 True 인 스위치 5개, plan_vertical, release, grasp.py 단독 실행 명령 |
| 469289e | 정리 (동작 같음) | 초기 개발 파일 7개를 지움. `detect_yolo.py` → `wrist_cam.py`(카메라 열기만), `LIMITS` → `arm_ik.py`, fg/sheet 마스크는 필요할 때만 계산, `place.py` 단독 실행 명령을 지움 |
| dd22899 | **동작 변경** | `claude_cls`: 예상 밖 오류(응답 형식 등)도 YOLO 종류로 대신하고 계속함. legacy 는 실행 전체가 멈춤 |
| 90b1cb5 | **동작 변경** | `run_wrist_task`: Task 2 에서 Claude 가 종류를 바꿔 다시 계획한 뒤에도 '옆 물체와 가까워도 시도'를 적용함 |
| e902a45 | **동작 변경** | `place`: `bins.json` 이 없거나 종류별 base·r·drop_z 가 빠졌으면 시작할 때 멈춤. legacy 는 옛 예시 위치(1번 150, 거리 25)에 조용히 놓음 |
| 9b8d51f | 속도 (동작 같음) | `auto_grasp`: 같은 사진의 YOLO 결과를 최근 4장 기억 |
| 1e75b6c | 도구 | `robot/tools`: 경로를 파일 위치 기준으로 바꿈(예전에는 복구용 폴더 `~/choi/dofbot` 고정). 사용 예를 `dofbot_task2` 로, 필요한 폴더를 만듦. `compare_models.py` 삭제 |
| 4f7ae37 | 학습 | `train`: README 를 다시 씀. `export_ncnn` 은 480x640 만 만들고 seg 확인을 고침. `offline_plan` 은 YOLO 전용으로, `stress_eval --only` 를 고침. `compare_rule_yolo.py` 와 pnnx 시험 파일 삭제 |
| c4972e9 | 보고서 | `report`: 그림·문서 생성 스크립트의 경로와 인자를 저장소 기준으로 바꿈. `old_single_column.html` 삭제 |
| 47fcff1 | 시뮬레이션 | `sim/offline_equiv` 추가. `check_mujoco` 를 지금 코드에 맞춤 (처음 커밋부터 컴파일되지 않던 것도 고침) |
| d3d080e | 주석 | 판 높이 주석을 지금 `table_floor.json`(자 실측)과 맞춤 |
| 99a258e | 문서 | README(브랜치·바뀐 것·남긴 것), `.gitignore` 에 최종 모델 예외 |
| 083e50b | 주석·정리 (동작 같음) | 옛 주석·설명을 지금 코드와 맞춤, `descent_plan` 의 옛 기본값을 뺌, `capture_sweep` 의 카메라 경로·크기를 `wrist_cam` 에서 가져옴 (3-5) |
| (6장과 같은 커밋) | 정리 | `report/` 삭제 (보고서·발표 제출 끝, 6장) |

지운 파일은 모두 `legacy` 브랜치에 있다. 지운 파일 목록:

- robot/: run_task, board, capture_dataset, scan_detect, jog_arm, arm_step, cam_test, tools/compare_models
- train/: label/compare_rule_yolo, NCNN 폴더의 model_ncnn.py
- report/: final_report_src/old_single_column.html

## 3. 확인 방법과 결과

### 3-1. 서보 명령 기록 비교 (`sim/offline_equiv`)

`run_wrist_task.run()` 을 그대로 돌리고, 바깥 입출력만 가짜로 바꾼다.

- 서보: 명령을 기록함. 그리퍼는 정한 각도에서 막히고, 팔은 판 위 정한 높이에서 막힘.
- 카메라: 12/11 손목 사진을 이어 붙인 가상 판.
- 시계: 가상 시계.
- Claude: 상자 좌표로 정해지는 가짜 답.

이렇게 legacy 와 main 의 기록(서보 쓰기·읽기, sleep, 카메라, Claude 질문, 놓기)을 비교했다. 자세한 방법은 `sim/offline_equiv/README.md`.

| 시나리오 | 결과 | 기록 길이 | legacy 와 | YOLO 호출 (9b8d51f 전 → 후) |
|---|---|---|---|---|
| t1_empty | 30라운드에서 멈춤 (빈손) | 7318 | 같음 | 317 → 303 |
| t1_hold | 4개 놓고 끝 | 1176 | 같음 | 39 → 39 |
| t1_block | 4개 놓고 끝 | 1137 | 같음 | 41 → 40 |
| t1_hold2 | 5개 놓고 끝 | 1288 | 같음 | 46 → 43 |
| t2_hold | 4개 놓고 끝 | 1242 | 같음 | 41 → 39 |
| t2_block | 30라운드에서 멈춤 | 5374 | 같음 | 314 → 312 |
| t2_hold2 | 5개 놓고 끝 | 1080 | 같음 | 44 → 43 |
| t2_relabel | 30라운드에서 멈춤 | legacy 5243, main 6801 | **다름 (의도)** | 188 → 177 |

- result.json 의 차이는 지운 키(h_hint, h_used, h_assumed)뿐이다. t2_hold 에서는 지운 '두 손가락 수평으로 당김' 메모 한 줄도 빠졌다. 이 메모를 만든 계산은 결과를 쓰지 않던 코드다.
- t2_relabel 차이의 원인은 90b1cb5 다.
  - legacy: 3라운드에서 plastic → paper 로 바뀐 뒤 '옆 물체와 너무 가까움 (여유 3.9 cm)'으로 건너뜀.
  - main: '다시 시도: 옆 물체와 가까워도 시도' 메모를 남기고 잡으러 감.
- 주요 커밋(e70600e, 469289e, 90b1cb5, 9b8d51f) 뒤마다 다시 돌렸다. 마지막 확인은 지금 main(model_ncnn.py 삭제 뒤)이다.

### 3-2. 단위 시험 (`sim/offline_equiv/unit`)

| 시험 | legacy | main |
|---|---|---|
| lazy_masks: 사진 40장 × 가짜 상자 240개 (seg 61, rule 37, box 142) | 결과 파일 | 같은 파일 (cmp) |
| bins_check: plan_place 54가지 | 결과 파일 | 같은 파일 (cmp) |
| bins_check: vinyl drop_z 없음 | 진행 | 멈춤 ("bins.json 의 vinyl: drop_z 값이 없음") |
| bins_check: bins.json 없음 | 1번 150, 거리 25 로 진행 | 멈춤 ("수거 위치 파일이 없음 … 실측한 bins.json 이 필요함") |
| claude_fallback: 응답 처리 중 ValueError | 예외로 멈춤 | (None, 'ValueError: …', 사진) 을 돌려줌 → YOLO 종류로 대신 |
| claude_fallback: 정상 응답 | plastic | plastic |

`relabel_skip.py` 는 t2_relabel 에 쓸 사진을 찾는 도구다.

- 찾은 사진: `results__look_b090.jpg`. plastic 을 확신도 0.93 으로 찾은 사진이다.
- 이 물체를 paper·vinyl 로 바꾸면 옆 물체 때문에 건너뛴다 (여유 0.0 cm).
- 확신도 0.93 은 Claude 에 묻는 기준(0.93 미만)에 걸리지 않는다. 그래서 시나리오에서는 `sure_conf` 1.01 로 늘 묻게 했다.

### 3-3. 정적 확인

- 저장소의 모든 .py 에서 robot 모듈의 없어진 이름을 쓰는 곳을 AST 로 찾았다: 0개. 남아 있던 compare_rule_yolo.py 는 지웠다.
- robot/·tools/·train/·report/ 의 바뀐 .py 는 py_compile 을 통과했다. .js 는 `node --check`, .sh 는 `bash -n` 을 통과했다.
- `arm_ik.py` 명령:
  - 인자 없음 → 사용법 출력.
  - `fk 120 0 1` → r 12.0, z 7.2, 방향 149.
  - `ik 15 8` → 96, 23, 1.
- `train/label/offline_plan.py --help` 동작. 예전에는 import 단계에서 깨졌다.

### 3-4. MuJoCo (`sim/check_mujoco.py`)

- 지금 main 코드의 자세를 그대로 읽어 확인했다: 관찰 자세, 7~31 cm 잡기 경로, 놓기.
- 결과: 책상 아래 0, 자기 충돌 0, 닿을 수 없음 0.
- 관절 범위 경고 21개: 1번 150 에서 좌우 보정(`LATERAL_CM`)을 더하면 명령이 150 을 넘어 잘린다 (예: 158.2 → 150). 코드를 바꿔서 생긴 것이 아니라 원래 있던 동작이다.
- 기구학만 보는 시뮬레이션이다. 카메라, 물체, 잡기 물리는 없다.

### 3-5. 결과가 바뀌지 않는 추가 정리 (12/15 밤)

사용자 질문: "결과가 달라지는 거 뺴고 더 고칠 수 있는게 있어?" → 주석·설명과 결과가 같은 코드 정리만 하기로 함 (사용자 "ㅇㅇ").

고친 것:

| 파일 | 내용 |
|---|---|
| `auto_grasp.py` | 주석·설명만: `STALL_DEG`(기록용이 아니라 '빈손이면 손목 90도 돌림' 판단에도 씀), `TABLE_Z`(table_floor.json 이 없을 때만 씀), `NEAR_Y`·`NEAR_Y_CENTER`(R_KEEP_MAX 때문에 실제로 걸러내는 물체가 없음), `DEFAULT_H`(recheck 는 legacy 에만), `GRIP_GAP`, `BASE_RANGE`, `find_objects`, `check_held`(12/13 '더 닫아 보기' 단계 추가) |
| `auto_grasp.py` | `pick_target`: 사진 목록을 `(1번, 사진, 앞 보기 자세인가)` 로 바로 풀어 씀. 목록을 만드는 곳이 하나뿐이고 늘 세 값이라 동작 같음 |
| `auto_grasp.py` | `CLOSE_NORMAL`·`MAX_WIDTH_CM`: 주석만 붙임. 최종 닫기 값·계획에는 영향이 없지만, 지우면 result.json 메모('닫기 120 → 150', '그리퍼보다 넓음')가 바뀌어서 지우지 않음 |
| `grasp.py` | 주석만: `MIN_Z`(옛 바닥 한계, 판정에는 아직 씀), `PROBE_START_Z`(모델 4cm = 판 위 약 5~6cm), `close_grip` 이 돌려주는 첫 명령 |
| `arm_ik.py` | 설명의 높이 기준(모델 z, 실제 판은 약 0.9~2cm 아래). `descent_plan` 의 옛 기본값(손목 90, 6.0cm, 0.6cm)을 빼고 부르는 곳이 넘기게 함. 부르는 곳은 `grasp.plan_descent` 하나이고 늘 값을 넘김 |
| `capture_sweep.py` | 머리말에 최종 실행도 이 파일의 `Arm`·`I2C_BUS`·`ARM_LIB_DIR` 를 쓴다고 적음. 카메라 경로·크기를 `wrist_cam` 에서 가져옴(값 같음). 카메라 오류 문구를 지금 경로 방식에 맞춤 |
| `README.md` | `place_calib.py` 설명을 고침 (수거 위치 실측 → 거리 보정 확인) |

확인 (모두 같음):

- 서보 명령 기록 (3-1 의 8개 시나리오): 고치기 전 main(99a258e)과 비교해 8개 모두 기록과 result.json 이 같음. legacy 와의 비교는 3-1 과 같음 (7개 같음, t2_relabel 은 의도한 차이). YOLO 호출 수도 3-1 의 '후'와 같음.
- 단위 시험: lazy_masks 결과 파일이 고치기 전 main 과 같음(cmp). bins_check·claude_fallback 출력도 3-2 와 같음.
- MuJoCo: `check_mujoco.py` 출력 전체가 고치기 전과 같음(cmp).
- `arm_ik.py` 명령: `fk 120 0 1`, `ik 15 8` 결과 같음.
- 모든 robot 모듈 import 와 py_compile 통과. `capture_sweep.CAM_INDEX` 가 `wrist_cam.CAM_PATH` 와 같고 640×480.

## 4. 실물 시험이 필요해서 남긴 것

괄호 안은 `records/code_audit_20261215.md` 의 항목 번호.

| 항목 | 내용 | 남긴 이유 |
|---|---|---|
| 앞 보기 (1장 1번, A1·A3) | 긴 물체의 먼 끝을 다시 찍어 합친 윤곽이 box_plan·가운데 계산에 쓰이지 않음. 물체당 약 1초 | 합친 윤곽을 쓰게 하든 단계를 빼든 잡는 점이 바뀜 |
| `MIN_Z` −5 cm (1장 3번, A5) | 수직/기울임/못 잡음 판정에 옛 바닥 한계 사용 | 실측 판으로 바꾸면 132개 조합 중 63개의 판정이 바뀜. 평가 때 검증된 판정이라 주석만 고침 |
| 옛 화면 축척·거리 표 (1장 4번, A11·A23·A31·A82) | 옆 여유, 벌림 줄이기, 플라스틱 닫기, 고르는 순서, '이미 놓은 물체', 비닐 당기기 한계에 쓰임. 가까운 쪽에서 카메라 모델과 최대 3.7 cm 차이 | 지금 동작이 이 값에 맞춰져 있음 |
| 판 높이 표 24 cm 까지 (1장 6번, A60) | 24~31 cm 는 끝값(−0.88)으로 고정 | 판을 다시 재야 함 |
| 대기 시간 (1장 7번, A40·A45·A97) | 탐침 하강 0.5 cm 마다 0.35초, 놓기 경유점 0.15초와 쓰지 않는 서보 6개 읽기, 잡힘 확인 뒤 0.7초 복귀 | 읽기·대기가 서보가 움직일 시간을 겸함. 줄이면 실제 동작이 달라질 수 있음 |
| 끝날 때 14칸 두 바퀴 (A52) | 실행당 약 9초 | 사용자 지시로 넣었고, 다시 찾을 기회 역할도 함 |
| 둘러보기 순서·첫 화면 이동 (A91·A92) | '이동 → 사진 → YOLO' 를 칸마다 차례로, 라운드 첫 화면 1.2초 이동 | 구조가 바뀌고 서보 명령 순서가 달라짐 |
| 손목 돌려 다시 시도 (A22) | box_plan 이 손목을 정한 물체에서는 rot 이 무시됨 | 고치면 다시 시도할 때 손목이 바뀜 |
| 세운 병 옆 잡기 (A42) | 가능 판정(`side_reachable`)과 실제 동작(`grasp_side`)의 자세 찾기가 다름 | 고치면 옆 잡기를 고르는 경우가 바뀜 |
| `CAM_H_ABOVE` 27.7 (A103) | 카메라 모델 높이(약 26.5 cm)와 다름. 영향은 0.1 cm 미만으로 추정 | 계획 거리가 바뀜 |
| `NEAR_Y`·`NEAR_Y_CENTER` (A9·A72) | find_objects 의 min() 때문에 걸러내는 일은 없음. '1 cm 더' 표시와 캐시 키로만 쓰임 | 값을 바꾸면 거리 한계가 바뀜. 같은 사진 YOLO 재사용은 9b8d51f 로 따로 해결함 |
| plan_grasp 의 예전 규칙 계산 (A10·A21) | 대부분 box_plan 결과로 덮어씀 | 옆으로 누운 컵 등 일부 손목 값과 메모가 여기서 나옴. 떼어 내면 계획 값이 바뀔 수 있음 |
| 1번 150 + 좌우 보정 | MuJoCo 관절 범위 경고 21개 | 둘러보기 끝(150) 근처 물체의 1번 각도가 잘림. 실제 영향은 실물에서 봐야 함 |
| 시작 때 모델 적재와 Claude 준비를 차례로 (3장) | 약 1~3초 | 동작은 같지만 효과는 파이에서 재야 앎 |

## 5. 하지 않은 것

- 파이에 main 코드 올리기와 실물 시험 (로봇 반납).
- 원격 저장소에 올리기 (push 는 사용자가 직접 함).
  ```bash
  git push origin main
  git push origin legacy
  ```
- 원격의 feat/* 브랜치 삭제 (main 에 모두 병합됨). 사용자가 직접 지움.
- 결과는 같지만 하지 않은 것:
  - `side_clearance`·`cup_axis` 의 픽셀 반복 계산을 numpy 로 바꾸기. 계획 전체가 약 28 ms 라 효과가 작음.
  - `capture_sweep.py` 안의 녹화 도구 부분 정리. 학습용 촬영 도구라 최종 실행과 관계없음.
- 로봇 동작은 같고 기록 글자만 바뀌는 것: '둥근 병이라 3.0 cm까지 허용' 메모가 종이일 때도 나옴. 고치면 result.json 메모만 바뀜. 사용자가 고르지 않아 그대로 둠.
- 결과는 같아야 하지만 여기서 확인할 수 없는 것: 학습 스크립트의 겹치는 함수 합치기(비교할 데이터가 DGX 에만 있음), 파이 패키지 버전 목록(파이에서 확인해야 함).
- 파일이 없을 때 동작이 달라져서 뺀 것: 판 높이 파일 읽기를 하나로 합치기, `TABLE_Z`·3점 거리 표 대체값 정리.
- 재현에 필요한데 저장소에 없는 것은 그대로 없다: seg_v1_n150 을 만든 코드, index.csv 스크립트, calib_y_to_r.json·box_plan.CAM 을 맞춘 스크립트 (점검 4장).

## 6. 저장소 정리 (12/16)

사용자: "records랑 report폴더 지우면 안 돼?" → 내용을 설명한 뒤 "report만 지워".
사용자: "브랜치는 main, 레거시, PI 3개로 유지할거고, PI브랜치를 default로 할거야. pi브랜치는 실제 파이에서 작동하는 코드만 둘거야. 리드미도 성능 및 코드 작동 원리 위주로 작성해".

- `report/` 를 main 에서 지움 (73개 파일).
  - 로봇 실행과 관계없고 제출이 끝남. 마지막으로 있는 main 커밋은 083e50b (`git checkout 083e50b -- report`), `legacy` 에도 74개 파일이 있음.
  - 앞으로 작업 기록은 `records/` 에만 남김.
- `records/` 는 남김: main 정리의 근거이고 README 와 코드 주석(`grasp.py` MIN_Z, `claude_cls.py`)이 가리킴.
- `pi` 브랜치를 main 에서 만듦.
  - 코드는 사용자 선택으로 main 정리판(`robot/`). 평가 때 코드(legacy)가 아니라서 로봇에서 돌려 보지 않았음을 README 에 적음.
  - 파이 실행 폴더와 같은 구성: `robot/` 의 내용을 맨 위로, 최종 모델을 코드 기본 경로 `models/ncnn_wrist_seg_v5d_c4_rb/` 로. 코드는 바꾸지 않음.
  - README: 평가 결과, 물체당 시간, 모델 정확도, 파이 속도·메모리, Claude 응답 시간과 비용, 작동 원리 ①~⑦, 설치와 실행.
- 원격의 기본 브랜치 변경과 feat/* 브랜치 삭제는 push 뒤 사용자가 함.
- 저장소 위치: 맥 `~/Desktop/무제 폴더/피지컬AI/dofbot`(iCloud 동기화) → `~/dev/dofbot`.
  - 디스크가 차서 iCloud 가 파일 대부분과 .git 객체를 클라우드로만 남겨, git 이 내려받기를 기다리며 멈추고 `.git/index` 가 사라지는 일이 되풀이됨.
  - 모든 파일을 내려받으며 복사한 뒤 `git fsck --full` 통과, 작업 파일이 HEAD 와 같음을 확인함. 내려오지 않은 git 객체 1개(`train/label/merge.py` 의 blob)는 해시가 같은 작업 파일로 다시 만듦.

