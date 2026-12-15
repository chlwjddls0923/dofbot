# 코드 점검 기록 (12/15)

사용자 요청: "main에 있는 모든 코드 확인해서 사용되지 않는 코드는 없는지, 이전에 사용하던 함수 또는 코드 일부가 현재 사용하는데 남아있지는 않는지, 불필요한 코드 또는 최적화 관점에서 문제가 없는지 모든 파일 확인해"

## 방법
- 대상: main(219ac7f)의 코드 파일 전체. .py 82개, .sh 13개, .js 4개, .swift 2개, 약 13,500줄. 설정 json 3개와 .gitignore, README도 함께 봤습니다.
- 정적 분석: 모든 .py를 컴파일했고, 이름 기준으로 쓰이지 않는 최상위 정의를 찾았습니다.
- 찾기: 코드를 12묶음으로 나눴습니다. auto_grasp 3개, run_wrist_task, grasp+arm_ik, box_plan+place+claude_cls+detect_yolo, capture_sweep, 도구+초기 코드, train 2개, sim+report, 실행 성능입니다. 검토자 12명이 각 묶음을 끝까지 읽었습니다. 검토자는 저장소 전체에서 호출처를 grep으로 찾고, 최종 진입점(run_wrist_task.py, Task 1 / --task2)에서 그 코드에 실제로 닿는지 따라갔습니다.
- 검증: 묶음마다 다른 검증자가 각 후보를 반박하려고 다시 확인했습니다. 평가 때 실제로 돌린 로봇 코드(robot/ 핵심 9개 모듈)에 대한 중간·높음 후보는 두 번째 검증자가 한 번 더 봤습니다. 이때 기준은 "지우거나 바꾸면 Task 1·2 동작이 달라지는가"였습니다.
- 누락 점검: 마지막 검토자가 빠진 파일과 관점을 찾아 7개를 더했습니다.
- 결과: 후보 222개. 판정은 확인 165개, 부분적으로 맞음 57개, 반박 0개입니다. 심각도는 높음 14개, 중간 77개, 낮음 131개입니다. 같은 문제를 여러 검토자가 따로 보고한 것이 섞여 있어서, 아래 요약에서 합쳤습니다.
- 저장소 파일과 git 상태는 바꾸지 않았습니다. 하드웨어 대체 모듈로 불러오기와 합성 입력 계산만 했습니다.
- 확인하지 못한 것:
  - 파이의 실행 기록(results/)이 저장소 밖에 있어, 일부 경로(앞 보기, recheck)가 평가 중 실제로 몇 번 실행됐는지는 모릅니다.
  - 파이 dofbot_task2 폴더의 실제 구성은 ssh가 필요해 확인하지 못했습니다.

## 1. 고치면 로봇 동작이 바뀌는 것 (실물 재시험 필요)

| # | 위치 | 내용 | 판단 |
|---|---|---|---|
| 1 | auto_grasp.py:482 merge_far_view, run_wrist_task.py:339-351 | **앞 보기 결과가 잡는 거리·잡는 점에 쓰이지 않습니다.** 긴 물체의 먼 끝이 화면 위로 잘리면 팔을 앞으로 옮겨 다시 찍고 SIFT로 윤곽을 합칩니다. 그런데 9aaca57(box_plan 도입) 뒤로 box_plan과 가운데 계산은 `obj['mask']`(합치기 전 윤곽)만 씁니다. 합친 윤곽은 손목·닫기 각도·width_cm·mid 같은 부수 값에만 남습니다. 이 과정에 물체당 약 1초(팔 이동, 촬영, YOLO, SIFT)가 듭니다. | 원래 목적(먼 끝까지 보고 진짜 가운데 잡기)은 사라지고 비용만 남았습니다. 고치는 방법은 둘입니다. 합친 다각형을 box_plan에 넘기거나, 앞 보기 단계를 빼고 재시험합니다. |
| 2 | run_wrist_task.py:386 | **Task 2에서 Claude가 종류를 바꿔 다시 계획하면 '옆 물체가 있어도 시도(forced)' 처리가 빠질 수 있습니다.** 같은 물체에서 두 번 나오면 실패 횟수가 GIVE_UP_N(4)에 닿아 그 물체를 남긴 채 끝날 수 있습니다. | 실제 결함입니다. 다시 계획한 뒤 첫 계획과 같은 후처리를 적용하면 됩니다. |
| 3 | grasp.py:37 MIN_Z, plan_descent | **옛 바닥 한계 −5 cm가 아직 수직/기울임/못 잡음 판정에 쓰입니다.** 실측 바닥 기준으로 바꾸면 132개 조합 중 63개의 판정이 달라집니다. 실제 잡는 높이는 판 + 0.3 cm로 따로 막혀 있습니다. | 평가 때 검증된 보수적 판정이라 그대로 두고, 주석만 고치는 것을 권장합니다. |
| 4 | auto_grasp.py:201 px_per_cm, calib_y_to_r.json | **옛 화면 축척(635/r)과 옛 거리 표가 일부 판단에 쓰입니다.** 옆 여유, 벌림 줄이기, 플라스틱 닫기 각도, 물체 고르는 순서, '이미 놓은 물체' 판단, 비닐 당기기 한계가 여기에 해당합니다. 로봇 가까운 쪽에서는 카메라 모델과 최대 3.7 cm 다릅니다. | 지울 코드가 아니라 정확도 문제입니다. 지금 동작이 이 값에 맞춰져 있어 바꾸면 재시험이 필요합니다. |
| 5 | claude_cls.py:95 | **SDK 예외 일부만 잡습니다.** 그 밖의 예외(예: 응답 파싱 오류)가 나면 'YOLO 종류로 대신함'으로 넘어가지 않고 실행 전체가 멈춥니다. | Task 2 안전성 문제입니다. 마지막에 `except Exception`을 하나 더하면 됩니다. |
| 6 | table_floor.json | **판 높이 표가 24 cm까지만 있습니다.** 12/13 오후부터 31 cm까지 잡도록 바뀌어, 24~27.7 cm는 끝값(−0.88)으로 고정됩니다. | 차이는 최대 약 0.3 cm로 추정됩니다. 실패 기록은 없습니다. |
| 7 | grasp.py:378, place.py:132, auto_grasp.py:1540 | **대기 시간을 줄일 여지가 있습니다.** 탐침 하강은 0.5 cm마다 0.35초를 쉬고, 놓기에서는 경유점마다 0.15초를 쉽니다. 잡힘 확인 뒤에는 원위치로 0.7초 돌아갑니다. | 모두 사용자 지적이나 실패 때문에 넣은 대기입니다. 줄이려면 실물 시험이 필요합니다. |

## 2. 지워도 로봇 동작이 같은 것 (안 쓰는 코드, 옛 코드 잔재)

### run_wrist_task.py
- **Claude 비동기 질문 잔재:** ThreadPoolExecutor는 만들지만 submit이 없어 fut가 항상 None입니다(201-210, 364, 456, 481). late_result, TASK2_LATE_WAIT_S, known(자리별 답 재사용) 목록도 함께 죽은 코드입니다.
- **실패한 손목 각도 피하기:** 라운드마다 `ag.AVOID_WRIST`와 `s['wrist_fail']`에 값을 넣지만 아무도 읽지 않습니다(331, 471). 주석과 달리 기능은 꺼져 있습니다.
- **--claude 경로:** Claude가 검출까지 하던 12/11~12 방식입니다. ClaudeDetector, find_and_center의 prefill이 여기에 속합니다. GrabCut·규칙 윤곽(box_shape)과 hold_iou도 이 모드에서만 쓰입니다.
- **--force-cls:** 이제 노트 문구만 바꾸고 동작에는 영향이 없습니다. 지우면 records의 옛 명령이 argparse 오류를 냅니다.
- **recheck(닿은 높이로 다시 계획)와 h_hint:**
  - box_plan 도입 뒤로 새 계획을 돌려주지 못합니다(RECHECK_DH·DR, replan, grasp.py:394-402 재귀).
  - 그런데도 실패 뒤 "다음엔 높은 물체로 보고 거리 계산"이라고 출력합니다.
  - 정리하면 바뀌는 것은 출력과 result.json의 h_hint·h_used 필드뿐입니다.
  - 주의: plan_grasp에 h_hint를 위치 인자로 넘기는 곳이 4곳입니다(351·362·386·420). 인자만 지우면 force 값이 밀립니다.
- **기타:** SKIP_CLS(초코파이 건너뛰기 잔재, 빈 set), SCAN_ROWS=False 분기와 scan_order, 쓰지 않는 import SCAN_BASES·TABLE_Z, 상단 카메라 기준 주석, 모듈 docstring의 옛 설명.

### auto_grasp.py
- **부르는 곳이 없는 것:**
  - chord_dirs, wrist_diff
  - 그 안에서만 쓰는 ground_scale, CAM_FIT_F/R/H
  - Task 2 방향별 폭 상수 6개: CHORD_FIT_CM, CHORD_KEEP_CM, AVOID_DEG, BOX_RATIO, BIG_OVER_CM, BOX_H
  - R_MAX, 모듈 수준 nearest
- **규칙 기반 검출:** detect_objects, MIN_AREA, hold_iou는 --claude와 auto_grasp 단독 CLI에서만 닿습니다.
- **plan_grasp 776~998줄의 옛 거리·잡는 점 계산:** BOX_WRIST=True라 결과(r, px, py)가 항상 덮어써집니다. 다만 일부 중간값(px, r_bottom)은 anchored와 soft_edge 계산에 쓰입니다. 지울 때는 항목별로 골라야 합니다. 둥근 물체 거리 계산(820-852)과 컵 거리 계산이 대상입니다.
- **늘 True인 전환 플래그의 False 분기:** box_mid(늘 False), cup_axis를 계산한 뒤 box_plan이 손목을 덮어쓰는 경우, near_edge_line 두 번 계산, box_plan import 두 번.
- **NEAR_Y(245)·NEAR_Y_CENTER(215):** `min()` 때문에 실제로 아무것도 걸러내지 않고, 검출 캐시 키로만 쓰입니다.
- **옛 값:** Y_TO_R(3점 표, 파일이 있으면 안 씀), TABLE_Z=−4.0, CLOSE_NORMAL·MAX_WIDTH_CM(최종 값에 영향 없음).
- **단독 CLI(run, run_calib, run_image):** 최종 run_wrist_task와 어긋난 옛 1물체 루프입니다. `calib` 명령은 최종 실행이 읽는 거리 표에 옛 방식 점을 섞어 넣습니다.
- **오래된 설명:** 파일 맨 위 설명이 '모델 없이(규칙만으로)'입니다. 'Task 2 (12/13)' 주석도 실제로는 Task 1에도 적용되는 코드에 붙어 있습니다.

### grasp.py, arm_ik.py
- **12/06부터 부르는 곳이 없는 것:** plan_vertical과, 이 함수 때문에만 있는 vertical_angle import. STAND_BACK_CM은 처음부터 쓰이지 않았습니다.
- **FLOOR_MARGIN:** 주석에 '안 씀'이라고 적힌 그대로이고, 관련 주석도 옛 내용입니다.
- **최종 실행에서 닿지 않는 인자·분기:**
  - clear 인자: level에 항상 덮입니다.
  - from_top, allow_tilt, safe=False, grip=False: grasp.py CLI 전용입니다.
  - release(): 옛 CLI 전용입니다.
- **아무도 읽지 않는 로그:** grasp_log.jsonl
- **그 밖:**
  - 'forced_tilt' 조건은 늘 0입니다.
  - descent_plan 기본값(dz_max=0.6)은 옛 값이고 늘 덮어씁니다.
  - arm_ik CLI는 인자가 없으면 IndexError가 납니다.
  - 순수 계산 모듈인 arm_ik가 LIMITS 하나 때문에 capture_sweep을 import합니다.

### box_plan.py, place.py, detect_yolo.py, capture_sweep.py
- **box_plan:**
  - DIR_BIN과 import L4는 쓰지 않습니다. why 인자는 늘 빈 값이고, 반환 키 span·length·phi는 아무도 읽지 않습니다.
  - CAM_H_ABOVE=27.7이 카메라 모델이 주는 높이(약 26.5 cm)와 다릅니다.
  - 파일 머리 설명이 'Task 2, 상자 전용'인데, 실제로는 Task 1·2 모든 물체 계획의 중심입니다.
- **place:**
  - drop_z·DROP_ABOVE는 bins.json에 drop_z가 있어 쓰이지 않습니다.
  - bins.json이 없으면 DEFAULT_BINS의 옛 예시 위치에 경고 없이 놓습니다. 파일이 없으면 멈추게 하는 편이 안전합니다.
- **detect_yolo:** 최종 실행은 open_camera만 씁니다. COCO yolov8n 검출 부분은 초기 코드만 씁니다.
- **capture_sweep:**
  - 최종 실행이 쓰는 것은 약 60줄(Arm, LIMITS, clamp)뿐이고, 나머지 약 580줄은 녹화 도구입니다.
  - Arm.torque_on 속성은 값을 넣기만 하고 읽지 않습니다. WRIST_ANGLES=[90]인데 반복문이 남아 있습니다. 녹화 도구를 켜기만 해도 빈 폴더가 생깁니다.
  - LIMITS 주석('처음에는 좁게')은 임시 값처럼 읽히지만 실제로는 최종 관절 범위입니다.
- **같은 일을 하는 코드가 여러 곳:**
  - 같은 파일을 두 모듈이 따로 읽습니다. table_floor.json은 grasp와 box_plan이(파일이 없을 때 기본값도 서로 다름), calib_y_to_r.json은 auto_grasp 안 두 곳이 읽습니다.
  - 손목 카메라를 여는 코드가 세 곳에 있습니다.
  - BASE_RANGE와 LIMITS 값을 다른 파일에 숫자로 다시 적었습니다.

## 3. 성능 (파이 5 기준)
- 실측: 물체 1개 15~20초 중 대부분이 팔 이동입니다. 검출은 평균 145 ms, 계획은 평균 28 ms입니다(report_material §6-27).
- 계산 코드 최적화의 효과는 작습니다. 의미가 있는 것은 팔 이동과 대기입니다.

| 항목 | 줄어드는 시간(추정) | 동작 변화 |
|---|---|---|
| 앞 보기 단계 (1장 1번) | 해당 물체당 약 1초 | 있음 |
| 끝날 때 14칸을 두 바퀴 돎 (run_wrist_task.py:269) | 실행당 약 9초 | 있음. 사용자 지시로 넣은 것이고 다시 검출할 기회 역할도 함 |
| 탐침 하강 대기 0.35초/0.5 cm | 비닐 위주 물체당 약 1.4초 | 있음 (닿음 판정) |
| 잡힘 확인 뒤 복귀 0.7초 | 잡힌 경우만 | 못 잡은 경우는 복귀가 필요 |
| 놓을 때 서보 6개 읽기(read6) | 물체당 0.2~0.3초 | 없음 |
| 같은 사진에 YOLO 다시 돌림 (캐시 키 near_y, 캐시가 한 장만 기억) | 가끔 약 0.15초 | 없음 |
| seg 모델인데 매번 fg_mask·sheet_mask 계산 | 장당 수십 ms | 없음 |
| 둘러보기 '이동 → 사진 → YOLO'를 차례로, 라운드 첫 화면 1.2초 이동 | 수 초 | 구조 변경 |
| 시작 때 모델 적재와 Claude 준비를 차례로 | 약 1~3초 | 없음 |

계획 단계의 Python 픽셀 반복문(side_clearance, cup_axis)은 무겁지만 실측(28 ms) 대비 고칠 가치는 거의 없습니다.

## 4. 깨진 도구·스크립트 (최종 로봇 실행과 무관)
- **robot/tools/stop_robot.py:92 (높음):** sys.path와 로그 경로가 `~/choi/dofbot`(복구용 폴더)에 고정돼 있습니다. 본 코드(dofbot_task2)가 아닌 복구용 모듈로 팔을 멈추고, 기록도 그쪽에 남습니다. 복구용 폴더를 지우거나 저장소를 다른 곳에 받으면 비상 정지가 ModuleNotFoundError로 실패합니다. probe_table.py와 grip_test.py도 같은 문제가 있습니다. 파일 위치 기준(HERE)으로 바꾸면 됩니다.
- **robot/tools/place_calib.py:** 신호 폴더 /tmp/rbtest를 만들지 않습니다. 재부팅 뒤에는 팔을 움직인 다음 FileNotFoundError가 납니다.
- **robot/tools/compare_models.py:** 최종 모델(4종 seg)로는 깨지거나 '종류 맞음'이 늘 0으로 나옵니다. 12/11 --claude 정답에 묶인 옛 도구입니다.
- **train/setup_dgx.sh:** albumentations를 설치하지 않아, 새 환경에서 최종 모델 학습(train_robust.py)이 실패합니다.
- **train/export_ncnn.py --check-image:** NCNN을 task='detect'로 열어 seg 모델 확인 결과가 엉터리로 나옵니다(KeyError 17과 같은 원인).
- **train/label/compare_rule_yolo.py, offline_plan.py:** 지금 auto_grasp와 맞지 않아 실행되지 않습니다. stress_eval.py는 --only에 2차 변형 이름만 주면 IndexError가 납니다. filter.py의 'plastic cup'은 mixed 세션에서 paper로 분류됩니다(잠재 결함).
- **재현에 필요한데 저장소에 없는 것:**
  - 시작 가중치 사슬 맨 앞인 seg_v1_n150을 만든 코드
  - 검수 번호표 index.csv를 만드는 스크립트
  - calib_y_to_r.json과 box_plan.CAM을 맞춘 스크립트와 근거 파일
- **sim/check_mujoco.py:** 처음 커밋부터 NUL 바이트와 f-string 안의 실제 줄바꿈 때문에 컴파일되지 않습니다. 시뮬레이션 자세도 옛 책상 높이, 상단 카메라 PARK, 옛 수거 위치 기준입니다.
- **report 스크립트:**
  - clean_fig3, fig_cup_replay_mac, mem_bench, claude_models_evalset는 import 경로와 파이 절대경로 때문에 저장소에서 그대로 실행되지 않습니다.
  - make_history.py는 이전 세션의 임시 폴더에 출력합니다.
  - deck2.js는 이 맥의 절대경로와 선언되지 않은 패키지에 의존합니다.
  - deck.js는 v1 결과물을 만드는 보관용입니다.
- **초기 개발 코드(run_task, board 등):** API는 맞지만 상단 카메라와 옛 모델이 없어 실행할 수 없습니다. capture_dataset의 기본 저장 폴더는 robot/ 이동 뒤 robot/train/raw로 바뀌었고, 이 경로는 .gitignore에 없습니다.

## 5. 저장소 전반
- .gitignore의 `train/ncnn_*/`·`*.pt`가 올린 최종 모델을 가립니다. 이미 추적 중이라 지금은 문제가 없지만, 모델을 바꾸면 git add가 되지 않습니다.
- 파이 실행 환경의 의존성 목록(requirements)이 없습니다.
- 기록상 파이 dofbot_task2는 ~/choi/dofbot의 git worktree이고, models는 그쪽으로 걸린 링크일 가능성이 있습니다. 확인하지 못했고, README의 '같은 구성·복사' 설명과 다를 수 있습니다.
- 실행 기록 시각이 섞여 있습니다. 결과 폴더 이름은 파이 시계(UTC+8), 정지 기록만 한국 시간입니다.
- train/README가 상단 카메라 3종 detect 계획 그대로입니다.

---

## 부록: 항목 전체 (222개)

각 항목은 검토자가 처음 적은 내용이고, 그 아래 "검증 보정"은 검증자가 고치거나 보탠 내용입니다. 두 내용이 다르면 검증 보정이 맞습니다.

### A. robot 최종 실행 모듈과 설정 json — 140개 (높음 6, 중간 54, 낮음 80)

#### A1. 앞 보기(merge_far_view) 결과가 최종 잡기 계획에 거의 들어가지 않아, 팔 이동·사진·SIFT 비용만 남음

- 위치: robot/auto_grasp.py:482 `merge_far_view`
- 심각도: 높음 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: run_wrist_task.py:342-351 에서 needs_far_view(obj)(auto_grasp.py:474)가 참이면 robot.go([base,*FWD,...]) → robot.frame() → merge_far_view → plan_grasp(merged) 순서로 실행됨. 그런데 merge_far_view:522 의 `dict(obj, hull=합친 윤곽, whole=..., far_view=True, ratio0=...)` 는 hull 만 바꾸고 'mask' 는 원래 잘린 마스크를 그대로 둠. plan_grasp:738 `mask = obj['mask']` 이고, 최종 r·손목·1번을 정하는 box_plan 호출(1059 `_bp.box_plan(mask, ...)`)과 그 대체 경로(1074 `np.nonzero(mask)`)는 mask 만 봄. 그래서 먼 끝 정보는 쓰이지 않고, 합친 hull 은 rect_angles 비율, whole→mid 플래그, notes 에만 영향을 줌. 재현: 12/11 저장 사진 쌍(raw+fwd, scratchpad/relabel·manual_1211) 5쌍 중 합치기에 성공한 4쌍 모두 base·r·wrist·mode·open·close·dz_max 가 똑같았고, 1쌍(140224 try2)에서 'mid' 만 False→True 로 바뀜. 나머지 1쌍은 대응점이 부족해 합치기 실패. 맥에서 merge_far_view 1회는 약 115ms(YOLO+SIFT 1500)이고, 여기에 FWD 자세 이동(관절 최대 25도 → go() 400ms+0.2s)과 프레임 5장 읽기가 더 붙음.
- 실행 영향: 최종 Task1/Task2 에서 지나감. 가까운 줄 사진에서 먼 끝이 화면 위로 잘린 긴 물체(긴 변/짧은 변 ≥ ELONGATED 1.3)가 나올 때마다 실행됨. 지워도 r·1번·손목은 같게 나옴. 예외는 box_plan 이 None 을 돌려주고 비율이 1.3~1.4 라 long_obj 가 바뀌는 드문 경우의 손목, 그리고 'mid' 플래그(run_wrist_task:473 컵 손목 90도 회전 판단에 쓰임)뿐. 물체 하나당 약 1초 이상 줄어듦.
- 제안: (1) run_wrist_task.py:339-351 블록과 needs_far_view·merge_far_view·FAR_MIN_MATCH·ELONGATED·FWD 앞 보기 이동을 지우는 쪽을 권장함. (2) 먼 끝을 정말 쓰려면 box_plan 이 합친 다각형(화면 밖 좌표 포함)을 받아 pix_to_ground 하도록 바꿔야 함. 지금 상태로는 이동·계산만 하고 결과를 버림.
- 검증 보정: 핵심 주장은 맞음. merge_far_view:522 는 `dict(obj, hull=..., whole=..., far_view=True, ratio0=...)` 로 hull 만 바꾸고 mask 는 그대로 둠. plan_grasp 의 최종 r·1번·img_pt 는 box_plan(mask)(1059-1063)이나 np.nonzero(mask)(1074-1084)에서 오고, 둘 다 mask 만 씀. 실제 사진으로 다시 돌려 봄(scratchpad/audit/v3/far_all.py, 12/11 raw+fwd 쌍 5개). 1쌍은 대응점이 9개라 합치기 실패. bp 경로 3쌍은 ratio 값만 바뀜. 140224 try2(plastic, box_plan None)에서는 mid False→True, h_assumed False→True, h_used 0→3.5, clear_cm 7.4→7.8 과 기록용 각도만 바뀜. base·r·wrist·open·close·width 는 5쌍 모두 같음. FWD=(95,17,9), OBS=(120,0,1) 이라 관절이 최대 25도 움직이고, 그러면 go()가 400ms+0.2s 걸린다는 것도 맞음. 다만 '예외는 long_obj 가 바뀌는 경우의 손목과 mid 뿐'이라는 말은 빠진 게 있음. 합친 hull 은 rect_angles(736)의 la·sa·long_px·short_px 와 ratio0(745)을 거쳐 다음에도 들어감: long_obj, 컵 분기(817 `if not long_obj`) 실행 여부, 그에 따른 grip_up(1194, grasp 에 넘어가는 실제 값), paper 의 dz_max(1113), stand 판정(1019 의 sa·long_obj, 1010 의 short_px), squat 일 때 예전 손목 유지 여부(1065 w_old), box_plan 이 None 일 때 side_clearance 방향과 그에 따른 open(1090·1097), 그리고 width_cm 를 거쳐 contact_close(run_wrist_task:123). h_assumed 는 실패 경로의 hh=0.5(run_wrist_task:467-469)에도 쓰임. 이 실행은 가까운 줄에서 위가 잘린 긴 물체에만 일어나므로 severity high 는 과함. medium 정도가 맞음.
- 2차 검증 보정: 맞는 부분: merge_far_view:522 `dict(obj, hull=..., whole=..., far_view=True, ratio0=...)`는 hull만 바꾸고 'mask'는 그대로 둡니다. plan_grasp:738 `mask = obj['mask']`에서 box_plan(1059)과 대체 경로(1074)는 mask만 봅니다. 그래서 box_plan 결과로 정하는 r·1번·손목은 대부분 같습니다. 이 단계는 Task1/Task2 최종 경로(run_wrist_task.py:342-351)에 있고, FWD 이동(25도 → go() 400ms + 0.2s), 프레임 5장, SIFT가 붙어 비용도 실제로 듭니다. 틀린 부분: '지워도 r·1번·손목은 같고 예외는 long_obj 손목과 mid뿐'은 너무 강한 주장입니다. hull에서 나온 값(rect_angles의 la/sa/short_px/long_px, whole→mid)이 box_plan 밖에서도 쓰이기 때문입니다. (1) 세운 병 판정: 1019의 `abs(sa) <= STAND_SA_MAX`, 1010의 `w_st = short_px/px_per_cm`. (2) box_dir가 없을 때(세운 병·비닐 등) 폭: 1091 `width = short_px/px_per_cm(r)`. 이 값이 close(1095), 그리고 run_wrist_task:118-124 contact_close를 거쳐 grasp의 멈추는 높이까지 갑니다. (3) 옆 여유 방향: 1090 grip_dir/across = (sa, la), 1130 cl2. 이것이 open·gap·skip을 바꿉니다. (4) 플라스틱의 anchored→dz_max: 954-975, 1110. (5) 긴 변 대체 경로: 1132-1144의 la, long_px. (6) mid: run_wrist_task:418(recheck 문)과 473(플라스틱 손목 90도 회전 판단). 직접 실험(scratchpad/audit/verif/v3.py·v3b.py): 먼 끝이 잘린 합성 물체에 전체 윤곽을 합친 hull을 주고 비교했습니다. 플라스틱 '세운 병' 판정 경우 258건은 모두 mid·h_used가 달라졌고, width_cm 20건, open/gap 5건, close 2건, skip 1건이 바뀌었습니다. box_dir 경우 376건 중 3건은 세운 병 판정 자체가 뒤집혀 r 22.8→16.7cm, mode tilt_var→side, 손목 115→90으로 계획 전체가 달라졌고, dz_max 5.0→3.0도 있었습니다. 종이(box_plan 경로) 436건은 변화가 0건이었습니다. 저장 사진 5쌍 실험 결과와도 모순되지는 않습니다. 다만 드문 경우 동작이 바뀝니다.

#### A2. AVOID_WRIST(실패한 손목 각도 피하기)는 값을 넣기만 하고 아무도 읽지 않아 기능이 꺼져 있음

- 위치: robot/auto_grasp.py:682 `AVOID_WRIST`
- 심각도: 높음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: grep -rnw AVOID_WRIST 결과: auto_grasp.py:682 정의, run_wrist_task.py:331 `ag.AVOID_WRIST = s.get('wrist_fail')`, report/final_report_src/clean_fig3.py:18·fig_cup_replay_mac.py:18 에서 None 대입. 값을 읽는 곳은 0곳(box_plan.py 포함). wrist_fail 은 run_wrist_task.py:331·471 두 곳에만 있음. git log -S AVOID_WRIST: eaf3dbf 에서 들어왔고, git show 9aaca57(12/13 18:39, box_plan 도입)에서 plan_grasp 의 `retry = AVOID_WRIST is not None and wrist_diff(wrist_est, AVOID_WRIST) < AVOID_DEG ...` 줄이 지워짐. 그런데 report/report_material.md:606·625 는 이 기능을 '실패한 손목 각도 피하기'로 설명함.
- 실행 영향: Task 1·2 에서 시도할 때마다 run_wrist_task.py:331 이 값을 넣지만 plan_grasp·box_plan 은 읽지 않아 계획에 영향이 없음. 지워도 동작은 같음. 주석 '이 자리에서 실패한 손목 각도는 피함'과 달리 최종 코드는 실패한 손목 각도로 다시 시도할 수 있음.
- 제안: auto_grasp.py:682, run_wrist_task.py:331·471(wrist_fail), 보고서 그림 스크립트 2곳의 대입을 지우고, 보고서·README 에서 최종 기능처럼 설명하지 않기. 이 기능이 다시 필요하면 box_plan 결과 손목이 실패한 각도와 20도 안일 때 다른 방향을 고르는 코드를 새로 넣어야 함.

#### A3. box_plan·가운데 계산이 obj['mask'] 만 써서 앞 보기(merge_far_view)로 합친 윤곽이 무시됨

- 위치: robot/auto_grasp.py:1059 `box_plan / merge_far_view`
- 심각도: 높음 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: merge_far_view(auto_grasp.py:522)는 `dict(obj, hull=합친 윤곽, whole, far_view, ratio0)` 처럼 hull 만 바꾸고 mask 는 원래 사진 것을 그대로 둠. plan_grasp 는 1059 `_bp.box_plan(mask, ...)`, 1074 `np.nonzero(mask)` 로 mask 만 써서 거리·1번·손목을 정함. hull 은 rect_angles·폭·옆 여유·표시에만 쓰임. 실험 /private/tmp/claude-501/s/750809471502/scratchpad/audit/pg_far.py: needs_far_view 가 True 인 긴 물체 12개(종이·플라스틱·비닐)에서 hull 만 화면 위로 150px 늘린 합친 물체와 원래 물체의 r·base·wrist·point 가 12/12 같음. width_cm·close·mid 만 일부 달랐음.
- 실행 영향: run_wrist_task.py:342-351 은 needs_far_view 이면 팔을 앞 보기 자세로 옮겨 사진을 찍고 YOLO·SIFT 로 합친 뒤 다시 계획함. 그런데 잡는 거리·방향은 합치기 전과 같음. 최종 실행에서 팔 이동, 촬영, 추론(YOLO 약 0.75초, auto_grasp.py:450 주석) 시간만 들고, 12/11 에 만든 '먼 끝까지 보고 진짜 중간을 잡기'는 9aaca57 이후 동작하지 않음.
- 제안: 합친 hull 을 box_plan 에 넘기기(화면 밖 좌표가 있으니 mask 대신 다각형을 받게 하기). 효과가 필요 없으면 run_wrist_task 의 앞 보기 단계를 빼서 시간을 줄이기.
- 검증 보정: merge_far_view(522)는 hull 만 바꾸고 mask 는 그대로 둠. plan_grasp 의 최종 r·base·point 는 box_plan(mask)(1059), np.nonzero(mask)(1074), 세운 병·조각 분기(mask)에서 나오므로 합친 윤곽이 거리와 잡는 점에 쓰이지 않는다는 핵심은 맞음. pg_far.py 를 다시 돌린 결과 12/12 에서 r·base·wrist·point 가 같았음. 다만 '잡는 거리·방향은 같고 시간만 든다'는 결론은 과함. 같은 실행에서 plastic 한 건의 close 가 165→150 으로 바뀌었고 width_cm·mid 도 달라짐. hull 에서 나오는 la·sa·ratio 는 long_obj 를 거쳐 grip_up(1194, plastic), 가운데 경로(bp None, 비닐 외)의 wrist_est(771), 긴 변으로 바꿔 잡기(1132, long_cm·la), 옆 여유 cl2(1130)에도 들어감.
- 2차 검증 보정: 핵심은 맞다. merge_far_view(522)는 hull·whole·far_view·ratio0 만 바꾸고 mask 는 그대로 둔다. box_plan(1059)과 가운데 계산(1074)은 mask 만 써서 거리·1번·잡는 점은 합치기 전과 같다. 맞는 검증 실험 v2/far2.py 를 돌렸다. needs_far_view True 인 합성 긴 물체 2433개(종이·플라스틱·비닐, 타원·불규칙)에서 hull 만 늘려 비교했더니 r·base·point 는 모두 같았다. 하지만 '방향도 같다'는 늘 맞지는 않다. 손목이 달라진 경우가 7개 있었다. 플라스틱 box/squat 6개는 합친 hull 때문에 long_obj 가 바뀌어 w_old 가 0·180 근처(173 등)에서 벗어났고, 그래서 SQUAT_KEEP_WRIST 유지가 풀려 손목이 173→90 으로 바뀌었다. 종이 가운데 경로 1개는 90→96 이었다. 또 가운데 경로에서는 hull 에서 구한 short_px 로 width_cm 이 달라진다. 이 값은 close(플라스틱)와 run_wrist_task.contact_close(115-124, 잡을 때 멈추는 높이 계산), mid(recheck 조건)를 바꾼다.

#### A4. h_hint(닿은 높이)가 최종 거리에 반영되지 않아 recheck 다시 계획과 높이 학습이 동작하지 않음

- 위치: robot/auto_grasp.py:1071 `h_hint`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: h_hint 는 760-761(h)과 794·801·807·991·996·998 의 거리 계산에만 들어감. 이 r 은 1025(세운 병), 1043(화면 아래 조각), 1062(box_plan), 1083(윤곽 가운데)에서 항상 다시 정해짐. box_plan 경로는 1071 에서 `h, h_assumed, mid = 0.0, False, False` 로 지우고, 가운데 경로(1074-1084)는 h 대신 DEFAULT_H 의 절반을 씀. 실험 /private/tmp/claude-501/s/750809471502/scratchpad/audit/pg_hh2.py: 무작위 합성 윤곽 580개 × rot 2가지 × h_hint(0 대 2·4·7)로 만든 3480쌍 모두 r·base·wrist·point·mode·open·close·skip·dz_max 가 같음(diff 0). run_wrist_task.py:414-424 recheck 는 plan['mid'] 가 False(box_plan 경로)이면 바로 None 을 돌려줌. True(가운데 경로, 합성 계획 1160개 중 326개)이면 plan_grasp 를 다시 부르지만 r 이 같아서 421 에서 None.
- 실행 영향: 최종 Task 1·2 에서 grasp.py:394-402 '닿은 높이로 잡을 자리를 다시 계산'은 일어날 수 없음. 실패 뒤 run_wrist_task.py:462-470 이 hh 를 기록하고 '다음엔 높은 물체로/납작한 물체로 보고 거리 계산'이라고 출력하지만 다음 계획은 그대로임. recheck 가 plan_grasp 를 한 번 더 부르는 시간만 듬(파이 평균 28ms, report_material.md:818).
- 제안: 높이 보정을 살리려면 h_hint 를 box_plan 과 가운데 계산(1079-1080 의 h_c)에 넘기기. 살리지 않을 거면 h_hint 인자, recheck, spots 의 h_hint 기록, 관련 출력 문구를 정리하기.

#### A5. 옛 바닥 한계 MIN_Z(-5cm)가 아직 '수직/기울임/못 잡음' 판정에 쓰여 최종 계획을 바꾼다

- 위치: robot/grasp.py:276 `MIN_Z / plan_descent`
- 심각도: 높음 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: grasp.py:37 `MIN_Z = -5.0  # (모델에서 책상은 약 -4cm)`. 그런데 table_floor.json 실측값은 r 9~24cm 에서 z -2.02 ~ -0.88 이다. 실제 바닥 한계는 grasp.py:340 grip_min = 책상 + clr + drop 이고, 실행 중에는 floor 가 항상 grip_min 으로 바뀐다(349~351). 계산해 보면 최저 높이는 level 일 때 -1.5 ~ -0.4, plastic 일 때 +1.4 ~ +2.5 이다. 그런데도 grasp.py:276 plan_descent 는 `descent_plan(r, DESCEND_TOPS, MIN_Z, ...)` 를 부르고, arm_ik.py:120/125 vertical_angle 은 top 에서 -5cm 까지 모든 높이에서 같은 각도가 풀려야 'vertical'/'tilt' 로 본다. 134 lowest_reach 도 -5 까지 기울기를 잰다. plan_descent 는 auto_grasp.py:774,969,1115,1121,1136,1147,1155 의 계획 단계와 grasp.py:307 의 실행 단계에서 모두 불린다. 스텁으로 비교했다(/private/tmp/claude-501/s/750809471502/scratchpad/audit/minz_check2.py, 결과는 minz_check2.txt). z_min 을 책상 실측값(0.5 단위로 내림)으로 바꾸면 r 7~28.5cm × 손목 90/45/0 의 132개 조합 중 63개에서 판정이 달라진다. 예: r 16.5~17.0 은 MIN_Z 로 'tilt 12~13도'인데 실측 바닥으로는 'vertical 7~8도'. 손목 45, r 19.5~20.0 은 MIN_Z 로 None(건너뜀 또는 LAST_DZ_MAX 마지막 수단)인데 실측 바닥으로는 'tilt dz 1.31~1.45'(허용 1.5 안). 손목 0, r 7.0 도 None 에서 tilt 로 바뀐다. 손목 90, r 21~25 는 'tilt_var' 에서 고정 'tilt' 로 바뀐다. 이 밖에 MIN_Z 를 쓰는 곳: 266 hover_z 하한(영향 없음), 303 floor 초기값(곧 grip_min 으로 덮임), 314 forced_tilt(CLI 전용), 320~321 '모델 높이 {floor}cm까지만' 로그(tilt_var 에서 실제 바닥과 다른 값을 알림), 282 plan_vertical(죽은 함수). place.py:31 은 MIN_Z 를 import 하지만 place.py 안에서는 쓰지 않는다(grep 결과 31줄뿐). README:207 '시작 높이부터 -5cm까지' 와 grasp.py 14줄 '수직 약 10~16cm' 도 이 옛 기준으로 쓴 설명이다.
- 실행 영향: Task 1·2 둘 다 지나간다. 모든 물체의 plan_grasp(auto_grasp)와 grasp() 시작에서 이 판정으로 그리퍼 기울기, 수직 여부, 건너뛸지(mode None → skip 또는 마지막 수단)가 정해진다. 값을 바꾸면 위 63개 조합의 계획이 바뀌므로 동작이 달라진다. 평가 때 쓴 동작과 달라지므로 로봇으로 다시 시험해야 한다.
- 제안: plan_descent 의 z_min 을 MIN_Z 대신 책상 실측 기준(예: math.floor(table_floor(r)*2)/2, 표가 없을 때만 MIN_Z)으로 넘기는 방안을 검토한다. 바꾸지 않는다면 37줄 주석('책상 약 -4cm')과 14줄·README 의 '10~16cm' 를 '판정은 옛 -5cm 기준으로 보수적임'으로 고친다. place.py:31 의 MIN_Z import 는 지운다.
- 검증 보정: 핵심 주장은 재현됨. grasp.py:276 plan_descent 가 descent_plan(r, DESCEND_TOPS, MIN_Z, ...) 을 부르고, arm_ik.py:120/125 vertical_angle 과 134 lowest_reach 가 -5 까지 검사함. minz_check2.txt 결과(diff 63)도 확인: r16.5~17 w90 tilt12~13 → vertical7~8, w45 r19.5~20 None → tilt dz1.31~1.45, w0 r7.0 None → tilt, w90 r21~25 tilt_var → tilt. plan_descent 는 auto_grasp.py:774,969,1115,1121,1136,1147,1155 와 grasp.py:307 에서 불림. place.py 안의 MIN_Z 는 31줄 import 에만 나오고, 다른 파일이 place.MIN_Z 를 쓰지도 않음. 다만 틀리거나 빠진 점이 있음. (1) MIN_Z 는 죽은 값이 아님. table_floor.json 이 없을 때의 바닥(303), hover_z 하한(266), tools/probe_table.py:36 `floor = p['floor'] if ... else G.MIN_Z` 에서 씀. 마지막 것은 후보에서 빠졌음. (2) '실행 중 floor 가 항상 grip_min 으로 바뀐다'는 틀림. 스텁 계산에서 tilt_var r≥26.5 는 lowest_reach 바닥(0.5~1.5)이 level grip_min(-0.38)보다 높아 349줄 조건이 거짓이고 floor 가 그대로 남음. (3) README 위치는 207 이 아니라 210줄이고, 273줄 '-5cm(모델상 책상 약 -4cm)' 도 같은 옛 기준임. (4) 고장이 아니라 보수적인 판정이고 12/14 평가는 이 값으로 했음. 그래서 'high' 는 과함.
- 2차 검증 보정: 사실관계는 맞다. grasp.py:276 plan_descent 는 descent_plan(r, DESCEND_TOPS, MIN_Z, ...) 를 부르고, 호출하는 곳은 auto_grasp.py:774,969,1115,1121,1136,1147,1155 와 grasp.py:307 이다. 스텁으로 다시 돌려 봐도 r 7~28.5 × 손목 90/45/0 에서 mode·tilt 가 다른 조합은 63개였다. 다만 이건 안 쓰는 코드나 남은 찌꺼기가 아니다. 평가 때 실제로 돈 판정 기준이고, 지우거나 바꾸면 그 63개 조합의 계획이 달라진다. 바꾼 쪽이 늘 나은 것도 아니다. r=12.5 손목 90 은 MIN_Z 일 때 a4 178·top 1.0 인데, 실측 바닥을 쓰면 a4 175·top 2.0 으로 오히려 더 기운다. 제안대로 plan_descent 를 통째로 바꾸면 도구도 영향을 받는다. robot/tools/probe_table.py:32,36 이 G.plan_descent 와 G.MIN_Z 로 책상 아래까지 내려가며 책상 높이를 재는데, z_min 이 '기존 책상 추정값을 0.5 단위로 내린 값'(예: r 22 에서 -1.5)이 되면 같은 값을 다시 재는 셈이 되어 그보다 낮은 책상은 잴 수 없다. table_floor.json 이 없을 때는 grasp.py:303 의 floor=MIN_Z 가 그대로 바닥 한계로 쓰이므로 MIN_Z 자체도 대체값으로 살아 있다. 320~321 로그는 tilt_var 에서 팔이 닿는 최저 높이(lowest_reach)를 알리는 말이라 틀린 정보가 아니고, 그 뒤 350 에서 grip_min 으로 다시 알린다. 정리하면 확실히 정리할 것은 두 가지다. 첫째, place.py:31 의 MIN_Z import 는 place.py 안에서 31줄 말고는 안 나와서 안 쓰인다. 둘째, grasp.py:37 의 '책상 약 -4cm', 75줄의 '-2.3 ~ -3.5', 14줄·README:207/218 의 '-5cm/10~16cm' 같은 옛 주석·설명이다.

#### A6. 닿은 높이로 다시 계획(recheck)해 grasp 를 다시 부를 때 settle_hold·contact_close·clear·grip_up 이 빠진다

- 위치: robot/grasp.py:398 `grasp (recheck 재귀 호출)`
- 심각도: 높음 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: grasp.py:398-400 의 재귀 호출은 `grasp(arm, alt['base'], alt['r'], alt['wrist'], alt['close'], grip=grip, safe=True, open_angle=alt['open'], gap_cm=alt['gap_cm'], known_top=contact, log=log, dz_max=alt.get('dz_max'), level=level, relax=relax)` 이다. 바깥 호출(run_wrist_task.py:431-437)이 넘긴 settle_hold(plastic 은 RIGID_SETTLE_HOLD=5), contact_close, clear, grip_up 은 넘기지 않는다. git 이력을 보면 level(d35f1fe)과 relax(29799b7)는 추가할 때 재귀 호출에도 넣었는데, 그보다 먼저 들어온 settle_hold(3803ff2, 12/13 14:27)와 contact_close(6643f07, 17:16)는 재귀 호출에 넣지 않았다. recheck 는 run_wrist_task.py:414-424 에서 plan['mid'](전체가 보이는 긴 물체)이고 닿은 높이가 가정 높이(DEFAULT_H plastic 3.5)보다 1.5cm 이상 높을 때 실행된다. 그래서 누운 플라스틱 병에서 일어날 수 있다. 빠졌을 때 결과는 셋이다. ① close_grip 의 hold 가 settle_hold+3=8 이 아니라 HOLD_EXTRA=15 가 되고 멈춘 뒤 낮추기(243-246)도 하지 않는다. 12/13 컵 '드르륵' 소리를 고친 내용이 이 경로에서는 빠진다. ② res['settle']=False 가 되어 check_held(auto_grasp.py:1516)의 '더 닫아 보기' 판정을 건너뛴다. ③ contact_close 가 없으니 grip_min 을 닫기 명령 기준 drop 으로 계산한다. 손끝이 판 위 1~2cm 에서 닿는 12/13 담배갑 문제가 다시 생길 수 있다. grip_up 은 recheck 대상(긴 물체)에서 늘 0 이고 clear 는 level 에 덮여 원래 효과가 없으므로(별도 항목) 실제로 문제가 되는 것은 settle_hold 와 contact_close 이다.
- 실행 영향: Task 1·2 의 recheck 경로(긴 플라스틱 물체가 예상보다 높게 닿을 때)에서만 지나간다. 고치면 그 경우의 쥐는 힘, 잡힘 판정, 잡는 높이가 바깥 호출과 같아진다.
- 제안: 재귀 호출에 settle_hold=settle_hold, contact_close=contact_close(또는 run_wrist_task 쪽 recheck 가 새 계획 기준 값을 alt 에 넣어 주기), grip_up=alt.get('grip_up', 0.0) 를 함께 넘긴다. 아니면 바깥 호출의 kwargs 를 그대로 다시 넘기는 구조로 바꿔 앞으로 인자를 추가할 때 빠뜨리지 않게 한다.
- 2차 검증 보정: 빠진 인자는 확인했다. grasp.py:398-400 재귀 호출은 level·relax 는 넘기지만 settle_hold·contact_close·clear·grip_up 은 넘기지 않는다. 바깥 호출 run_wrist_task.py:431-437 은 이 넷을 모두 넘긴다. git log -S 로 보면 settle_hold 는 3803ff2(12/13 14:27), clear 는 538af6f(17:55), level 은 d35f1fe(18:01), relax 는 29799b7(18:43)에서 들어왔다. 그러나 '실행하면 깨진다(broken)'는 아니다. 예외는 나지 않고, 그 경우에 동작이 바깥 호출과 달라질 뿐이다. 영향 범위도 후보 설명보다 좁다. 종이·비닐은 재귀 호출에서도 결과가 같다. settle_hold 는 원래 None 이고, contact_close 는 level=True 라 336 elif 에 닿지 않거나 비닐이면 None 이며, level·relax 는 넘긴다. 결국 플라스틱만 해당한다. 플라스틱에서도 recheck 는 plan['mid'] 가 True 여야 하는데, BOX_WRIST=True(auto_grasp.py:680)라서 box_plan 이 결과를 내면 1071줄에서 mid=False 가 된다. box_mid 는 1054줄에서 False 로 정한 뒤 다시 True 가 되는 곳이 없다. 따라서 '길쭉하고 전체가 보이는 플라스틱 + box_plan 이 None + 닿은 높이가 1.5cm 이상 높음 + 거리 차 1cm 이상'일 때만 지나간다. grip_up 은 mid 가 long_obj 일 때만 참이고 1194줄 grip_up 은 not long_obj 일 때만 붙으므로 늘 0 이라 문제가 아니다. clear 도 level 에 덮이므로 문제가 아니다. ② 잡힘 판정에 주는 영향도 작다. settle 이 없으면 hold=15 로 쥐어서 명령과 실제 차이가 HELD_DEG=4 보다 커지기 쉽고, 그러면 check_held 의 첫 판정(그리퍼 각도 차)으로 잡힘이 나온다. 실제로 의미가 있는 차이는 둘이다. 더 세게 쥐는 것(+15 유지, 소리)과, contact_close 가 빠져 grip_min 이 닫기 명령(150) 기준으로 약 1.5~2cm 높아지는 것이다. records/·report 에서 이 경로('잡을 자리를 다시 계산')가 실제로 지나간 기록은 찾지 못했다.

#### A7. 파일 맨 위 설명이 '모델 없이(규칙만으로)' 단독 실행 기준이라 지금 역할과 다름

- 위치: robot/auto_grasp.py:2
- 심각도: 중간 · 분류: 정리 · 판정: 확인
- 근거: 3 '모델 없이(규칙만으로) 책상 위 물체를 찾아서 잡기', 6 '책상 색과 다른 영역 + 윤곽선', 8 '기준점 표', 9 '최소 외접 사각형 짧은 변 → 손목'(최종은 box_plan), 23-24 `--model train/ncnn_wrist_v4/480x640_ncnn_model`: 옛 detect 모델이고 git 에 없음(git ls-files train | grep ncnn_wrist_v4 → 0개), robot/ 에서 실행하면 상대경로도 맞지 않음. 1681 --model help 도 같은 옛 경로. 26 'results/auto/ep_...' 의 OUT_DIR(44)는 Episode.__init__ 1477 에서만 쓰이는데, run_wrist_task 의 TaskLog(86-90)가 __init__·finish 를 덮어써서 최종에서는 안 쓰임. README:51 은 이 파일을 'YOLO로 물체·윤곽 찾기, 카메라 모델, 잡기 계획'이라고 소개함.
- 실행 영향: 설명뿐이라 동작에는 영향 없음.
- 제안: 최종 역할(run_wrist_task 가 쓰는 함수 모음)과 흐름(YOLO seg → plan_grasp/box_plan → grasp)을 중심으로 다시 씀. 단독 실행(main/run/run_image/run_calib, OUT_DIR)을 남길지 정하고, 남기면 예시 경로를 고침.

#### A8. SCAN_ROWS 가 늘 True 라 scan_order 와 'False 일 때' 분기가 죽은 코드

- 위치: robot/auto_grasp.py:58 `SCAN_ROWS`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: SCAN_ROWS=True(58)이고 저장소 어디에서도 다시 대입하지 않음(ag.X= / globals 대입 grep 에 없음). scan_order(1312)는 run_wrist_task.py:265 `ag.scan_cycle(scan_view) if ag.SCAN_ROWS else ag.scan_order(...)` 의 else 에서만 불리고 다른 호출은 없음. 죽은 분기: scan_path 1328-1329, view_name 1345 의 else, run_wrist_task.py:269·284 `(1 if ag.SCAN_ROWS else 2)`·286 의 '두 번' 문구. 주석 56-57 에도 'False 면 예전처럼 한 줄'이라고 적혀 있음.
- 실행 영향: 최종 실행은 scan_cycle 만 씀. 스위치와 else 쪽을 지워도 같음.
- 제안: SCAN_ROWS 상수와 scan_order, 관련 삼항식·문구를 정리.

#### A9. NEAR_Y(245)·NEAR_Y_CENTER(215) 값이 find_objects 의 min() 때문에 최종 실행에서 아무것도 걸러내지 않음

- 위치: robot/auto_grasp.py:145 `NEAR_Y`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: find_objects 456-457: `near_y = min(near_y, int(r_to_y(lim - dr, _TAB[0])))`. 지금 calib_y_to_r.json(7점)으로 계산하면 가까운 줄(dr=0)은 r_to_y(31)=-88, r_to_y(32)=-119, 먼 줄(dr=FWD_DR 3.93)은 35, 3 이 나옴(ag_probe.py). 모두 245/215 보다 작아서 항상 이 값이 쓰임. 최종 경로의 검출은 모두 find_objects 를 거침(1370, 1411, 486, run_wrist_task.py:301·322). 그래서 이 두 상수가 하는 일은 (1) lim 에 +1cm 를 붙일지 고르는 표시(456), (2) 캐시 키(458)뿐임. 주석 145-151 의 '아래끝이 245 보다 위면 무시', '가운데 맞출 때 215 까지 봄'은 지금 동작과 다름(R_KEEP_MAX 주석 147-149 도 NEAR_Y 가 옛 표 기준이라고 적음). 245 가 실제로 효과를 내는 곳은 hold_iou→detect_objects 기본값(--claude 경로)과 train/label/compare_rule_yolo.py:110·118 뿐.
- 실행 영향: 최종 실행에서 지나가지만 숫자 자체는 효과가 없음. 값을 바꿔도 동작은 같음. 단, 두 값이 같아지면 lim +1cm 구분과 캐시 동작이 달라짐.
- 제안: near_y 인자를 '가운데 맞추기인가' 플래그로 바꾸고, 판 밖 한계는 R_KEEP_MAX 하나로 설명. 주석 145-151 정리.

#### A10. box_plan 이전 '예전 규칙' 거리 계산과 그 상수들은 최종 r 에 쓰이지 않고 notes 문자열에만 남음 (간접적으로 죽은 코드)

- 위치: robot/auto_grasp.py:197 `correct_height`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 부분적으로 맞음
- 근거: plan_grasp 는 776~998줄에서 r·px·py 를 계산함. 그런데 1055 `if BOX_WRIST and stand is None and not sliver:` 안에서 1062 `r, wrist_est, box_base = bp['r'], ...`·1063 `px, py = bp['img_pt']`, 또는 1083 `r, box_base = r_v, ...`·1084 로 항상 다시 씀. 세운 병은 1025, 화면 아래 조각은 1043·1045 에서 다시 씀. BOX_WRIST(680)는 True 상수이고 저장소 어디에서도 바뀌지 않음(grep → 680, 1055). 그래서 다음은 거리 값과 notes 에만 영향을 줌: correct_height(197, 쓰는 곳 794·801·807·842·883·920·940·941·991·996·998 모두 덮어쓰기 이전), CAM_R(72: 198·934), ROUND_FWD_CM(92: 832·848), SIZE_PX_PER_CM·HALF_MAX_CM(114·115: 831), CUT_MAX_PX(137: 829), GRIP_MARGIN_CM(139: 986), END_INSET_CM(140: 792·801·814), BOTTOM_PICK_Y(141, plan_grasp 안에서는 785. 그 밖에는 단독 run_calib 1654), CUP_R(123), CUP_FAR_EDGE(124), CUP_REACH_ADD(125), CUP_CENTER_H(133), CUP_TOP_H(135), CUP_HALF_CM(136), CUP_LEN(609). 실험(scratchpad/audit/ag_probe6·7.py): 저장 사진의 물체 71개(plastic 33·paper 28·vinyl 10)에서 위 상수 15개를 터무니없는 값으로 바꾸고 correct_height 를 항등함수로 바꿔도(h_hint 0/2.5, rot False/True) base·r·wrist·mode·tilt·stand·open·gap_cm·close·width·dz_max·skip·grip_up·point 가 하나도 바뀌지 않음. 같은 이유로 DEFAULT_H 주석(104-108, '중간 높이 가정 → recheck')에 적힌 역할도 사라짐. DEFAULT_H 가 실제로 쓰이는 곳은 1079 의 높이 절반 보정뿐이고, recheck(run_wrist_task:414-424)가 다시 계산해도 r 이 바뀌지 않음. cup_axis(617)는 손목 결정이 일부 살아 있음(CUP_AXIS_SIDES=False 로 하면 2개 달라짐). 하지만 거리 쪽(CUP_LEN·half_r)은 죽어 있음.
- 실행 영향: 최종 실행에서 plan_grasp 를 부를 때마다 지나감. END_INSET 반복은 최대 2×1000회 y_to_r 를 부르고, 당기기 반복은 매번 plan_descent 를 부름. 하지만 결과는 notes 의 '예전 규칙 Xcm' 표시에만 남음. 지워도 잡는 동작은 같고 출력 notes 만 달라짐.
- 제안: 776~998줄의 거리 계산을 걷어내고, 실제로 남는 값(wrist_est, anchored→dz_max, soft_edge, long_obj, mid)만 계산하도록 정리. 위 상수들과 correct_height·CAM_R 를 삭제. DEFAULT_H 주석은 1079 용도에 맞게 고쳐 씀.
- 2차 검증 보정: 맞는 부분: BOX_WRIST=True(680)는 저장소 어디에서도 다시 대입되지 않습니다. `ag.X =` grep 결과는 DETECTOR·VIEW_DR·AVOID_WRIST·NAME_MAP뿐입니다. 그래서 r·px·py는 1062-1063(box_plan), 1083-1084(대체), 1025(세운 병), 1043-1045(조각)에서 항상 다시 쓰입니다. 직접 실험(scratchpad/audit/verif/v2.py, 합성 물체 2938개, h_hint 0과 3)에서 다음 변경은 계획 필드(base·r·wrist·mode·tilt·stand·open·gap·close·width·dz_max·skip·grip_up·point·mid·h_used)를 하나도 바꾸지 않았습니다. - CAM_R=-20, CUT_MAX_PX=500, ROUND_FWD_CM=9, GRIP_MARGIN_CM=9, BOTTOM_PICK_Y=380 - CUP_LEN·CUP_R·CUP_HALF_CM·CUP_TOP_H·CUP_CENTER_H·CUP_REACH_ADD - correct_height를 항등함수로 바꿈 틀린 부분: END_INSET_CM은 '거리와 notes에만' 영향을 주지 않습니다. 긴 물체(화면 밖으로 잘림)에서 787-803의 걷기 루프가 px를 정합니다. 954-975는 그 px 열(`mask[:, px-12:px+13]`)의 아래 끝이 보이는지로 anchored를 정합니다. anchored는 1110 `dz_max = ROLL_DZ_MAX if anchored and plastic`으로 이어져 grasp(dz_max=...)에 넘어갑니다. 실험에서 END_INSET_CM=1로 바꾸면 화면 아래에 닿은 플라스틱 긴 물체 95개(h_hint 3이면 83개)에서 dz_max가 3.0→None으로 바뀌었습니다. 같은 루프 안의 correct_height(794·801)·px_per_cm(800)·BOTTOM_PICK_Y(785)도 이론상 같은 경로로 px에 영향을 줍니다(실험에서는 변화 없음). 또 DEFAULT_H는 1079뿐 아니라 761(h_assumed·h_used)에서도 쓰입니다. 이 값은 run_wrist_task:418(recheck 문턱)과 467-469(실패 시 h_hint 0.5)에 쓰이지만, 실제 동작 변화는 찾지 못했습니다.

#### A11. 옛 거리 모델(화면 y→거리 표, 635/r 배율)이 카메라 모델과 나란히 최종 계산에 아직 쓰임

- 위치: robot/auto_grasp.py:201 `px_per_cm`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 직접 계산: 관찰 자세 화면 y=100/200/300/400/460 에서 box_plan.pix_to_ground 의 가로 배율은 43.1/45.4/47.4/49.5/50.8 px/cm 인데, px_per_cm(y_to_r(y)) 는 25.4/28.6/32.7/42.3/51.2 로 1.70/1.59/1.45/1.17/0.99 배 작음. ground_scale 독스트링 694 에도 '1.4~1.6배 작음'이라고 적혀 있음. 거리 표도 y=460 에서 12.4cm(카메라 모델 15.8cm), y=400 에서 15.0cm(17.1cm)로 차이가 남. box_plan.py:5 에도 '가까운 쪽 최대 3.3cm 가까움'이라고 적혀 있음. 그런데 최종 경로에서 px_per_cm 은 1091 width(box_dir 없을 때: 비닐, 상자 모양이 아닌 물체), 1097·1130 side_clearance 의 px→cm 환산(옆 여유가 실제보다 최대 1.7배 크게 나와 덜 조심함), 1010 세운 병 폭 w_st(STAND_MAX_W 8.3 문턱이 이 배율 기준), 596 near_edge_line·667 cup_axis 각도 환산에 쓰임. PX_PER_CM_K 를 1000 으로 바꾸면 71개 중 33개 계획(width·wrist)이 바뀜. 즉 살아 있는 값임. y_to_r/load_table 표는 find_objects 457 판 밖 한계, est_r 1355 고르는 순서, run_wrist_task.py:105 obj_xy(색종이 위 판정·실패 자리 기록), 세운 병 r_near 1008, 조각 r_top 1042, 비닐 soft_edge 830·958 에 쓰임. README:63 도 '카메라 모델 이전의 보정, 일부 계산에 남아 있음'이라고 적고 있음.
- 실행 영향: 최종 실행에서 지나가고 결과에 영향을 줌. 바꾸면 동작이 달라지므로 문턱(STAND_MAX_W 등)도 함께 다시 맞춰야 함.
- 제안: 당장 지울 대상은 아님. 주석에 '옛 모델이 아직 쓰임'을 분명히 적어 둘 것. 정리할 때는 px_per_cm 을 pix_to_ground 기반 배율로 바꾸고, 세운 병·조각 거리를 카메라 모델로 계산한 뒤 문턱을 다시 맞춤. 우선 side_clearance 의 cm 환산부터 실제 배율로 바꾸면 옆 물체 판단이 안전한 쪽으로 감.

#### A12. 규칙 기반 물체 찾기 detect_objects(와 MIN_AREA)는 최종 Task 1/2 에서 불리지 않음

- 위치: robot/auto_grasp.py:220 `detect_objects`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: auto_grasp 안의 호출은 find_objects 461(DETECTOR is None 일 때만. run_wrist_task.py:185 에서 항상 YoloDetector 나 ClaudeDetector 로 정함)과 hold_iou 1256·1257(check_held 1544 에서 YoloDetector 가 아닐 때, 즉 --claude 일 때만)뿐. 외부 호출: run_task.py:33·196, capture_dataset.py:98, train/label/compare_rule_yolo.py:112, train/label/offline_plan.py:60(DETECTOR=None 규칙 모드). 모두 README 상 초기 코드이거나 연구 스크립트. MIN_AREA(143)는 242 에서만, DET_THR·CLOSE_PX 는 detect_objects 와 fg_mask 에서만 쓰임. auto_grasp 단독 실행 main 1678·1686 --close-px 도 이 규칙 방식용.
- 실행 영향: 최종 실행에서는 지나가지 않음. 지워도 Task1/2 동작은 같음. 대신 run_task.py, capture_dataset.py, compare_rule_yolo.py, offline_plan.py(규칙 모드), auto_grasp 단독 실행(--model 없이)이 깨짐.
- 제안: 기록으로 둘 거면 legacy 모듈(예: robot/legacy_rule.py)로 옮기고 그 스크립트들이 거기서 import 하게 함. auto_grasp 에서는 제거.

#### A13. Claude 가 검출까지 하던 --claude 방식(ClaudeDetector)과 딸린 코드가 남아 있음

- 위치: robot/auto_grasp.py:293 `ClaudeDetector`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: grep ClaudeDetector: 정의 293, run_wrist_task.py:42 import, 185 `ClaudeDetector() if args.claude`, 537 `--claude` 인자. 이 방식은 사람이나 Claude 세션이 results/claude_req/req_NNN.json 답을 써 줘야 하고 최대 900초를 기다림(299, 327-329). Task 2 는 claude_cls.ClaudeClassifier(분류만, run_wrist_task.py:189-193)로 바뀜. 딸린 코드: find_and_center 1376 `hasattr(DETECTOR, 'prefill')` 와 1392-1393 prefill 호출, check_held 1556-1558 hold_iou 경로, hold_iou(1250), HOLD_IOU(163), HOLD_X(164), detect_objects. 덧붙여 hold_iou 1256-1257 은 a 물체마다 detect_objects(img_b) 를 다시 계산하는 비효율도 있음.
- 실행 영향: Task1(인자 없음)과 Task2(--task2)에서는 args.claude 가 False 라 지나가지 않음. 지워도 최종 동작은 같음.
- 제안: run_wrist_task 의 --claude 인자와 175-187 분기, ClaudeDetector, prefill 분기, hold_iou·HOLD_IOU·HOLD_X 를 함께 삭제. check_held 에는 stay_px 경로만 남김.

#### A14. 상자만 주던 검출 모델 시절의 윤곽 대체 경로(상자 안 규칙 → GrabCut → 상자 자체)가 남아 있음

- 위치: robot/auto_grasp.py:369 `box_shape`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: grep: box_shape 는 433 한 곳에서만, hull_from_mask(363)는 380·398, fg_mask(406)·sheet_mask(351)는 423 에서만 불림(sheet_mask 는 train/label/filter.py:16 에 같은 규칙이 따로 있음). SHAPE_MIN_COVER(260)는 381·399. 최종 모델 metadata.yaml 은 task: segment 라 r.masks 가 늘 있고 poly 도 있음(57/57 seg). README:96 도 최종은 'YOLO11n-seg 가 상자와 윤곽을 함께 줌'이라고 적음. 이 경로를 타는 경우는 seg 다각형이 3점 미만이거나 면적이 10% 미만인 드문 경우, 또는 --model 로 detect 전용 .pt 를 줄 때(run_wrist_task.py:11 '예전 검출 모델')뿐. fg_mask(406-414)는 detect_objects(222-232) 앞부분을 복사한 중복 코드이고, 독스트링 407 에도 그렇게 적혀 있음. 주석 254-256·260 도 GrabCut 시절 설명.
- 실행 영향: 최종 실행에서는 사실상 지나가지 않음(fg/sheet 를 미리 계산하는 부분만 지나감). 지워도 seg 윤곽이 비는 드문 경우의 처리만 달라짐.
- 제안: 대체 경로는 '상자 자체'(403)만 남기고 GrabCut·규칙 윤곽·sheet_mask·fg_mask·hull_from_mask·SHAPE_MIN_COVER 를 삭제.
- 검증 보정: grep 결과: box_shape 는 433, hull_from_mask 는 380·398, fg_mask·sheet_mask 는 423 에서만 불림. fg_mask(406-414)가 detect_objects(222-232)를 복사한 것도 맞음. 최종 seg 모델에서는 거의 안 타는 대체 경로라는 판단도 맞음. 하지만 이 경로를 타는 경우를 '드문 seg 실패 또는 detect 전용 .pt'뿐이라고 한 것은 빠진 게 있음. ClaudeDetector.ask 는 늘 poly=None 을 돌려주므로(337) --claude 모드에서는 모든 물체가 box_shape(규칙→GrabCut→상자)로 윤곽을 얻음. 또 ultralytics 는 빈 마스크에 masks.xy 를 (0,2) 배열로 줄 수 있어 len(poly)<3 경우도 생김. 최종 Task1/2 에는 영향이 없음.

#### A15. seg 모델인데도 사진마다 fg_mask·sheet_mask 를 미리 계산함 (box_shape 대체 경로에서만 필요)

- 위치: robot/auto_grasp.py:423 `detect_objects_yolo`
- 심각도: 중간 · 분류: 성능 · 판정: 확인
- 근거: 423 `fg, sheet = fg_mask(img), sheet_mask(img)` 는 물체가 있으면 항상 실행됨. 하지만 두 마스크는 433 box_shape 에서만 쓰이고, box_shape 는 seg 윤곽이 없거나(427) 윤곽이 상자의 10% 미만일 때(430)만 불림. 저장 사진 39장의 57개 물체가 모두 shape='seg' 였음(box_shape 0회, ag_probe2.py). 맥 측정(ag_probe9.py, 30장): YOLO 28.6ms, detect_objects_yolo 34.6ms 중 fg+sheet 가 5.9ms(17%). fg_mask 는 GaussianBlur·Lab 변환·화면 2/3 np.median·Canny·morph close 를 하고, sheet_mask 는 HSV·blur 2번·morph open 을 함.
- 실행 영향: 최종 실행에서 둘러보기 사진(라운드당 최대 14장), 가운데 맞추기 사진, 앞 보기 사진마다 지나감. 필요할 때만 계산하도록 바꿔도 결과는 같음.
- 제안: box_shape 가 필요한 물체가 생길 때만 fg/sheet 를 계산(lazy). 아래 box_shape 정리와 같이 하면 더 단순해짐.

#### A16. 검출할 때마다 전체 화면 규칙 마스크 두 개를 계산함 (seg 윤곽만 쓰는 경우에도)

- 위치: robot/auto_grasp.py:423 `detect_objects_yolo (fg_mask, sheet_mask)`
- 심각도: 중간 · 분류: 성능 · 판정: 확인
- 근거: 423행은 상자가 하나라도 있으면 fg_mask(가우시안·LAB·전체 중앙값·Canny·닫기 11x11)와 sheet_mask(HSV·blur 15x15 두 번·열기)를 계산함. 두 값은 433행 box_shape에만 넘어가고, box_shape는 poly가 없거나 윤곽이 상자의 10% 미만일 때만 불림. 최종 seg 모델로 맥에서 저장 사진 30장을 돌리니 물체 39개가 모두 'seg'였음(/private/tmp/claude-501/s/750809471502/scratchpad/audit/perf/bench_post.py). 파이 기록(train/label/records/pi_compat_v5d_c4_rb.md:27)은 모델 마스크 56개, 규칙 2개. 맥 시간: fg_mask 5.0ms + sheet_mask 1.2ms. YOLO 29.9ms, find_objects 34.6ms이므로 후처리가 거의 전부 이 둘임. 파이에서는 find_objects 145ms(§6-27)와 NCNN 추론 109ms(pi_compat)의 차이 약 30~36ms가 주로 이 계산으로 보임. 가짜 검출기 시험(cache_miss.py)에서도 seg 윤곽만 쓰는데 fg_mask가 호출마다 계산됨
- 실행 영향: Task 1·2의 모든 검출(둘러보기 칸, 가운데 맞추기, 가까운 줄·앞 보기 사진)이 지나감. 확인 사진의 stay_px는 지나지 않음. 필요할 때만 계산해도 결과는 같음
- 제안: poly가 없을 때 처음 한 번만 fg/sheet를 계산하는 지연 계산으로 바꿈. 파이 기준 검출 한 번에 약 25~35ms(약 20%)가 줄어 14칸 한 바퀴에 약 0.4초, 물체 1개에 약 0.1~0.2초(약 1%). 효과는 작지만 동작이 바뀌지 않아 확실함

#### A17. 검출 캐시가 near_y 를 키로 써서 같은 사진에 YOLO 를 다시 돌림 (캐시도 두 겹)

- 위치: robot/auto_grasp.py:458 `_LAST_FIND`
- 심각도: 중간 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: find_objects 458 `if _LAST_FIND[0] is img and _LAST_FIND[1] == near_y`. YOLO 결과는 near_y 와 상관없는데(near_y 는 420 에서 상자를 거르는 데만 쓰임) 캐시 키에 들어감. 둘러보기는 NEAR_Y 로 부름(objects_at 1373 기본값 → detect 1370). 목표가 이미 가운데라(|dx|≤CENTER_TOL_PX 15, 1420) 돌리지 않고 1442 에서 그 사진을 돌려주거나, 1436 에서 둘러본 사진으로 계획하면 run_wrist_task.py:322 가 같은 사진을 NEAR_Y_CENTER 로 다시 부름. 이때 near_y 가 -88≠-119 라 YOLO 와 fg/sheet 마스크를 다시 계산함. 실험(ag_probe2.py): 같은 사진에 find_objects(NEAR_Y) 다음 find_objects(NEAR_Y_CENTER) → 검출기 2번 호출, 물체 수 같음. find_and_center 1365 에도 따로 cache(키에 near_y 포함)가 있어 캐시가 두 겹임.
- 실행 영향: 최종 실행에서 해당하는 라운드마다 YOLO 1회(파이 NCNN 약 109ms)와 후처리가 낭비됨. 고쳐도 결과는 같음.
- 제안: 사진별로 거르기 전 결과를 캐시(id(img) 키, 사진 참조도 함께 보관)하고 near_y 필터는 매번 따로 적용. find_and_center 의 cache 와 하나로 합침.
- 검증 보정: near_y 가 캐시 키에 들어가 있어서(458) 같은 사진도 NEAR_Y(-88)와 NEAR_Y_CENTER(-119) 호출이 서로 맞지 않는다는 점은 맞음. near_y 는 음수라 420 필터도 아무것도 거르지 않으므로 결과는 같은데 YOLO·fg·sheet 를 다시 계산함. find_and_center 의 cache(1365-1371)와 캐시가 두 겹인 것도 맞음. 하지만 1436 경우를 같은 원인으로 본 것은 틀림. 그 경로에서는 match() 가 이미 img2(그리고 반만 돌린 사진)에 find_objects 를 불러 _LAST_FIND[0] 이 img2 로 바뀌어 있음. 그래서 run_wrist_task.py:322 에서 img 가 캐시에 없는 것은 키 때문이 아니라 _LAST_FIND 가 사진을 한 장만 기억하기 때문임. 키 때문에 생기는 낭비는 '처음부터 가운데(|dx|≤15)'인 경우뿐이고, 회전 뒤 match 로 찾은 경우는 마지막 호출이 같은 사진·NEAR_Y_CENTER 라 캐시에 남아 있음. 결과는 같고 낭비는 라운드당 많아야 YOLO 1회 정도로 작음.
- 2차 검증 보정: 핵심은 맞습니다. 가짜 검출기로 실험(scratchpad/audit/verif/v5.py)하면 같은 사진에 find_objects(NEAR_Y) 다음 find_objects(NEAR_Y_CENTER)를 부를 때 검출기가 2번 불립니다. near_y가 -88≠-119라 458의 캐시가 맞지 않기 때문이고, dr=0이면 두 값 모두 아무 상자도 거르지 않으니 결과는 같습니다. find_and_center 1365의 지역 cache와 _LAST_FIND가 두 겹인 것도 맞습니다. 다만 1436 경로의 원인은 다르게 적혀 있습니다. 1436은 match()(1411)가 돌린 사진 img2를 검출한 뒤, 원래 둘러본 사진 img를 돌려줍니다. 그래서 _LAST_FIND[0]은 img2이고, near_y가 같아도 캐시가 맞지 않습니다(한 칸짜리 캐시 문제). 실험에서도 다른 사진을 한 번 넣으면 같은 near_y라도 다시 계산했습니다. near_y 키 때문에 생기는 낭비는 돌리지 않고 1442로 끝나는 경우(|dx|≤15 또는 nb==b)뿐입니다. 먼 줄 사진(near_y 35 대 3)에서도 같습니다. 돌려서 맞춘 경우는 match가 NEAR_Y_CENTER로 이미 계산해 322에서 캐시가 맞습니다. 낭비량은 해당 라운드당 YOLO 1회(파이 약 109ms)와 fg/sheet 계산 정도로 작습니다.

#### A18. box_plan 카메라 모델과 겹치는 옛 카메라 상수·ground_scale 이 죽은 chord_dirs 안에서만 쓰임 (간접적으로 죽은 코드)

- 위치: robot/auto_grasp.py:683 `CAM_FIT_F / CAM_FIT_R / CAM_FIT_H / ground_scale`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep 'ground_scale|CAM_FIT_' 결과: CAM_FIT_F/R/H 는 683줄 정의와 ground_scale(692~696) 안에서만, ground_scale 은 chord_dirs(699, 701줄) 안에서만 쓰임. chord_dirs 는 저장소 어디에서도 부르지 않음(unref.txt 의 UNUSED, grep 'chord_dirs' 도 정의 한 줄뿐, getattr 동적 호출 없음). 그래서 이름 기준 분석에 안 잡힌 ground_scale 과 CAM_FIT_* 도 실제로는 죽은 코드. 값도 box_plan 과 중복: CAM_FIT_F 1604.0 = box_plan.CAM['f'], CAM_FIT_H 27.7 = box_plan.CAM_H_ABOVE, CAM_FIT_R -1.7 ≈ box_plan.cam_pose(OBS) 의 카메라 x -1.69.
- 실행 영향: 최종 실행에서 지나가지 않음. 지워도 동작 같음.
- 제안: chord_dirs 와 함께 ground_scale, CAM_FIT_F/R/H(그리고 같은 블록의 CHORD_FIT_CM 등 unref 상수)를 지우기. 카메라 모델은 box_plan.CAM 한 곳만 남기기.

#### A19. Task 2 방향별 폭 방식의 상수 6개가 정의만 남음

- 위치: robot/auto_grasp.py:684 `CHORD_FIT_CM, CHORD_KEEP_CM, AVOID_DEG, BOX_RATIO, BIG_OVER_CM, BOX_H`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 전체 저장소 grep -rnw 결과 6개 모두 auto_grasp.py:684-689 정의 줄에만 나옴. unref.txt 도 UNUSED. git: eaf3dbf 에서 plan_grasp 의 방향별 폭 선택에 쓰였고(eaf3dbf:auto_grasp.py:1051 `cur_len > gmax - CHORD_KEEP_CM and best[1] <= gmax + CHORD_FIT_CM`), 8d739c9·9aaca57 에서 쓰는 줄이 지워짐. 9aaca57 diff 에 `-hb = h_hint if h_hint > 0 else BOX_H`, `-big = best[1] > grip_gap(10) + BIG_OVER_CM`, `-if best[1] <= BOX_RATIO * cur[1]` 가 있음. BOX_H 주석의 'recheck' 설명도 지금 코드와 맞지 않음.
- 실행 영향: 최종 실행에서 읽히지 않음. 지워도 동작은 같음.
- 제안: 684-689줄을 지우기. 679줄 '각진 물체의 손목 방향' 절 머리말도 box_plan 을 가리키도록 고치기.

#### A20. chord_dirs·wrist_diff 는 부르는 곳이 없고, ground_scale·CAM_FIT_* 는 그 안에서만 쓰여 간접적으로 죽은 코드

- 위치: robot/auto_grasp.py:699 `chord_dirs, ground_scale, wrist_diff, CAM_FIT_F/CAM_FIT_R/CAM_FIT_H`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 전체 저장소 grep -rnw 결과: chord_dirs 는 699 정의뿐, wrist_diff 는 729 정의뿐, ground_scale 은 692 정의와 701(chord_dirs 안)뿐, CAM_FIT_F/R/H 는 683 정의와 695-696(ground_scale 안)뿐. getattr 나 문자열로 부르는 곳도 없음. unref.txt 에도 chord_dirs·wrist_diff 가 UNUSED 로 나옴. git log -S 'def chord_dirs' → eaf3dbf 에서 추가됐고, git show 9aaca57 에서 plan_grasp 의 `ch = chord_dirs(...)`·`wrist_diff(...)` 호출이 지워짐. 실측 카메라 값(f 1604, 높이 27.7)은 box_plan.py:26 CAM·:28 CAM_H_ABOVE 와 중복.
- 실행 영향: 최종 실행에서 불리지 않음. 지워도 동작은 같음.
- 제안: 683줄과 692-731줄을 지우기. ground_scale docstring 에 있는 'px_per_cm(635/r)는 1.4~1.6배 작음' 설명은 px_per_cm 주석으로 옮기기. 아래 px_per_cm 항목을 고칠 때 box_plan.pix_to_ground 를 쓰면 이 함수들은 필요 없음.

#### A21. plan_grasp 776~998줄의 옛 거리·잡는 점 계산 결과가 항상 덮어써짐 (BOX_WRIST=True)

- 위치: robot/auto_grasp.py:776 `plan_grasp`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 776-998 에서 구한 r·px·py 는 1025(세운 병), 1043-1045(조각), 1062-1063(box_plan), 1083-1084(윤곽 가운데) 중 하나가 반드시 다시 정함. BOX_WRIST 는 680 에서 True 이고 어디서도 바꾸지 않음(grep -rnw BOX_WRIST → 680, 1055 뿐). 실험 /private/tmp/claude-501/s/750809471502/scratchpad/audit/ag_nan.py·pg_nan.py: 999줄 앞에 `r = px = py = nan` 을 넣은 복사본과 원본을 비교. 합성 윤곽 580개 × h_hint 2 × rot 2 = 2320 계획(세운 병 140, box_plan 584)에서 notes 를 뺀 결과가 모두 같음(diff 0). 결과에 남는 것은 wrist_est(컵 규칙), anchored(1110 dz_max), soft_edge(1116·1152), notes 뿐. 그래서 효과가 없는 것은 다음과 같음. 긴 물체 끝 찾기 776-803(inside, END_INSET_CM, BOTTOM_PICK_Y), 둥근 물체 820-852(SIZE_PX_PER_CM, HALF_MAX_CM, ROUND_FWD_CM, CUT_MAX_PX), 컵 거리 876-906·917-948(CUP_LEN, CUP_HALF_CM, CUP_REACH_ADD, CUP_TOP_H, CUP_FAR_EDGE, CUP_CENTER_H, CUP_R, CAM_R), 누운 긴 물체 957-974(969 plan_descent), 당기기 루프 976-998(reachable(), GRIP_MARGIN_CM). 이 상수들은 grep 상 이 줄들에서만 쓰임(BOTTOM_PICK_Y 만 run_calib 1654 에도 있음). 920-945 의 note_c·CUP_TOP_H 값은 이 블록 안에서도 늘 다시 대입됨. 남은 notes 는 최종 값과 어긋남. 예: 합성 컵에서 '컵: 곧은 가장자리 규칙 거리 17.3cm 그대로' 다음에 '가운데 … → 16.8cm', box 계획에서 '옆으로 누운 긴 물체: … = 18.6cm' 다음에 '거리 18.9cm'.
- 실행 영향: Task 1·2 의 모든 계획에서 실행되지만 거리와 잡는 점은 버려짐. wrist_est·anchored·soft_edge 계산만 남기고 지워도 계획은 같음. run_wrist_task.py:394-395 가 어긋난 notes 를 출력하고 result.json 에 저장해서 분석할 때 오해를 부름. CPU 낭비는 작음(맥 기준 계획당 1ms 미만).
- 제안: wrist_est·anchored·soft_edge 를 정하는 부분만 남기고 거리 계산, 당기기 루프, 관련 상수를 지우기. 당장 지우지 않는다면 box_plan·가운데 경로에서 앞의 거리 notes 에 '(예전 규칙, 안 씀)'을 붙이고 상수 주석에 '최종 계획에 영향 없음'을 적기.
- 검증 보정: 999줄에 오는 r·px·py 가 네 최종 분기에서 모두 덮어써진다는 핵심은 맞음. 세운 병과 조각은 서로 배타적이고(touches_bottom 조건), 둘 다 아니면 box 또는 가운데로 감. 그러나 NaN 실험은 999줄에 넣은 것이라, 776-803 이 효과가 없다는 증거는 되지 못함. 776-805 의 px 는 955줄 `cols = mask[:, int(px)-12:int(px)+13]` 에 쓰이고, 이 결과가 anchored(975 → 1110 plastic dz_max)와 비닐 soft_edge(962)를 정함. 둥근 물체의 r_bottom(820·830)도 soft_edge(836)에 쓰임. 확인 실험 /private/tmp/claude-501/s/750809471502/scratchpad/audit/v2/pg_px.py: 806 앞에서 px,py 를 obj['cx'],obj['cy'] 로 바꾼 복사본은 합성 580개 계획에서 diff 0 이라 실제 영향은 거의 없음. 하지만 그냥 지우면 long_obj 경로에서 px 가 정의되지 않아 NameError 가 남. 상수 목록은 grep 으로 확인했고 맞음. 덧붙이면 correct_height()(197-198)도 이 죽은 구간에서만 불려 간접적으로 죽은 코드이고, CAM_R 은 여기와 934 에서만 쓰임. CAM_Z 는 1172 에서 살아 있음.
- 2차 검증 보정: 핵심 주장은 맞다. 776-998 의 r·px·py 는 네 경로(1025/1043-1045/1062-1063/1083-1084)가 모두 다시 정하고, BOX_WRIST 는 늘 True 다. 999줄 앞에서 r=px=py=nan 으로 바꾼 ag_nan 과 원본을 비교한 결과도 notes 를 빼면 같았다. 그런데 지울 수 있다고 든 목록이 너무 넓다. 776-805 에서 정한 px 는 955-957 에서 `cols = mask[:, px±12]` 로 쓰여 그 열의 로봇 쪽 가장자리를 찾는다. 이것이 anchored(975)와 비닐의 soft_edge(962)를 정한다. anchored 는 1110 의 dz_max(플라스틱, grasp 에 넘김)로, soft_edge 는 1116·1152 의 당기기 한계로 이어진다. 실험 v2/ag_px.py 에서 779줄 `elif long_obj:` 를 끄고 px=obj['cx'] 로 바꾼 복사본을 원본과 비교했다. 합성 1436개 중 화면 아래에 닿은 긴 플라스틱 1개에서 dz_max 가 None→3.0 으로 바뀌었다. 같은 식으로 830의 r_bottom 은 836 soft_edge 에 쓰인다. 'CAM_R 은 이 줄에서만 쓰임'도 정확하지 않다. CAM_R 은 correct_height(198)에서도 쓰인다. 다만 correct_height 를 부르는 곳이 모두 이 범위 안이어서 함께 죽은 코드가 된다.

#### A22. rot(손목 90도 돌려 다시 시도)가 box_plan 이 손목을 정한 물체에서는 무시됨

- 위치: robot/auto_grasp.py:1062 `rot`
- 심각도: 중간 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: rot 은 861·893·902-907·911·914 의 컵 규칙(둥근 플라스틱)에서만 wrist_est 를 바꿈. 1062 에서 box_plan 이 손목을 정하면 이 값을 덮어씀(1065 squat 이고 w_old ≤ 25 일 때만 남김). 실험 /private/tmp/claude-501/s/750809471502/scratchpad/audit/pg_rot.py: 합성 플라스틱 윤곽에서 box_plan 이 정한 비squat 69/69, squat 이고 긴 것 10/10 은 rot True/False 손목이 같았음. box_plan 이 안 맞은 둥근 컵은 38/39 가 달라짐.
- 실행 영향: run_wrist_task.py:472-477 은 플라스틱이 빈손이면 '다음엔 손목을 90도 돌려서 잡아 봄'을 출력하고 s['rot'] 를 뒤집음. 하지만 병처럼 box_plan 으로 계획되는 물체는 같은 손목으로 다시 시도함.
- 제안: box_plan 경로에서도 rot 이면 손목을 bp['wrist']+90 으로 돌리기. 아니면 rot 설정 조건과 출력 문구를 box_plan 이 아닌 경로(box_dir False)로 좁히기.
- 검증 보정: rot 은 `if not long_obj:` 안의 컵 블록(861·893·902-907·911·914)에서만 쓰임. 그래서 긴 플라스틱(병)은 box_plan 과 상관없이 원래부터 rot 의 영향을 받지 않음. pg_rot.py 를 다시 돌린 결과는 box/long 67, center/long 46 이 같았고, center/long 3건만 달랐는데 이 3건은 cut_wide 때문에 둥근 물체로 본 경우임. 둥근 플라스틱 중 box_plan 이 squat 이 아닌 계획을 낸 경우(box/round 2/2)에는 rot 이 무시되어 주장이 맞음. 반면 squat 이면 rot 일 때 w_old=0 이라 1065 에서 손목 0 이 유지되어 rot 이 동작함(box/squat/round 2/2 다름). 가운데 경로(38/39)에서도 동작함. 어느 경우든 r 은 rot 과 상관없이 같음.
- 2차 검증 보정: box_plan 이 squat 이 아닌 계획을 낸 물체에서는 rot 이 무시되는 것이 맞다. rot 은 861·893·902-907·911·914 의 컵 규칙(long_obj 아님)에서만 wrist_est 를 바꾸고 1062 에서 bp['wrist'] 로 덮어써진다. pg_rot.py 를 다시 돌리니 box/long 67, box/round 2, box/squat/long 10 은 손목이 같았다. 다만 근거에서 빠진 것이 있다. 같은 출력에 box/squat/round wrist_diff 2 가 있었다. 둥근 플라스틱 223개로 따로 돌린 v2/rot2.py 에서는 193개가 rot 에 따라 손목이 달랐다. rot 이면 907 에서 wrist_est=0 이 되고, 1065 의 SQUAT_KEEP_WRIST(≤25) 조건으로 0 이 그대로 남기 때문이다. 대부분은 rot 없이도 0 근처(4·6·170 등)여서 차이가 몇 도뿐이지만, 1개는 90→0 으로 실제로 90도 돌았다. 그래서 'box_plan 이 손목을 정한 물체에서는 무시'라는 말은 squat 경로에는 맞지 않는다.

#### A23. 부정확하다고 주석에 적힌 옛 화면 축척 px_per_cm(635/r)이 최종 계획의 옆 여유·폭 계산에 여전히 쓰임

- 위치: robot/auto_grasp.py:1097 `px_per_cm (side_clearance·width·long_cm·draw_plan)`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 693-694 와 1011 주석은 'px_per_cm 의 635/거리는 실제보다 1.4~1.6배 작다'고 적음. 그런데 plan_grasp 는 1091 width, 1097·1130 side_clearance 축척, 1128 long_cm, 1010 w_st 에, draw_plan 은 1238 손가락 표시에 이 값을 씀. 실험 /private/tmp/claude-501/s/750809471502/scratchpad/audit/scale_cmp.py: 거리 15/18/21/24/27cm 에서 px_per_cm 은 42.3/35.3/30.2/26.5/23.5, 실측 카메라 모델(box_plan.pix_to_ground)은 49.5/48.3/46.4/44.0/41.5 px/cm 로 비율 1.17/1.37/1.53/1.66/1.77. 11/27 USB 기준(83줄 주석)으로 정한 상수.
- 실행 영향: 최종 Task 1·2 에서 실제로 쓰임(죽은 코드 아님). 옆 물체까지 거리 cl 이 최대 1.8배 크게 나와서 room(1098)이 커짐. 그 결과 옆 물체 때문에 벌림을 줄이는 것(1102)이 덜 되고, box_plan 이 아닌 물체는 폭(1091)이 크게 나와 닫기 각도(1095)와 '옆 물체와 너무 가까움' 판정(1180)이 달라짐. try*_target.jpg 의 손가락 표시도 실제보다 좁게 그려짐. 다만 STAND_MAX_W(130) 같은 기준은 이 축척으로 맞춘 값임.
- 제안: 옆 여유와 폭을 box_plan.pix_to_ground 를 쓰는 판 위 좌표 축척으로 바꾸기. 바꾸면 STAND_MAX_W 등 이 축척으로 맞춘 기준도 다시 맞춰야 함. 당장 바꾸지 않으면 px_per_cm 주석에 오차와 쓰이는 곳을 적어 두기.
- 검증 보정: px_per_cm(201-202, 635/(r-VIEW_DR))이 1010·1091·1097·1128·1130·1238 에서 쓰이는 것을 확인함. 이 밖에 near_edge_line 596 과 cup_axis 667 에서도 쓰임. scale_cmp.py 를 다시 돌린 결과 표 거리 15/18/21/24/27cm 에서 비율 1.17/1.37/1.53/1.66/1.77 로 주장과 같음. 1097 에 들어가는 r 은 최종 모델 거리라서 그 기준 비율은 대략 1.33~1.78 임. 다만 영향 설명 일부가 과함. 1180 의 '옆 물체와 너무 가까움' skip 은 mode 가 있을 때만 생기는데, run_wrist_task.py:359-363 이 이 경우 항상 force=True 로 다시 계획함. force 이면 room 을 무시하므로(1102·1180) 최종 결과는 plan_grasp 한 번 더 부르는 것뿐임. 닫기 각도도 CLOSE_BY_CLS(paper·vinyl 170, plastic 150)가 덮어써서 width 가 영향을 주는 것은 plastic 의 165 대 150 뿐임.
- 2차 검증 보정: 죽은 코드가 아니고 최종 경로에서 쓰인다는 점은 맞다. px_per_cm 은 1010·1091·1097·1128·1130·1238 에서 쓰인다. 오차 수치도 scale_cmp.py 를 다시 돌려 확인했다. 표 거리 15/18/21/24/27cm 에서 비율이 1.17/1.37/1.53/1.66/1.77 이다. 그런데 표 거리 11·13cm(화면 y 446 아래)에서는 0.89·1.03 이라 '항상 1.4~1.8배'는 아니다. 영향 설명도 일부 정확하지 않다. 첫째, close 는 1167-1169 의 CLOSE_BY_CLS 가 덮어쓴다(paper·vinyl 170, plastic 최소 150). 그래서 width 축척이 close 를 바꾸는 것은 box 가 아닌 경로의 플라스틱(165 대 150)뿐이다. 둘째, 1180 의 '옆 물체와 너무 가까움' skip 은 run_wrist_task.py:359-363 이 mode 가 있으면 force=True 로 다시 계획한다(벌림 최대). 그래서 최종 효과는 '덜 벌림 여부'와 choose_plan 의 물체 순서 쪽이다. 셋째, 근거에서 빠진 영향이 있다. width_cm 은 run_wrist_task.contact_close(115-124)로 넘어가 grasp 가 멈추는 높이를 계산하는 데 쓰인다(box 가 아닌 종이·플라스틱, width_true_cm 이 없을 때).

#### A24. 규칙 검출로 잡힘을 확인하는 hold_iou는 --claude와 모델 없는 CLI에서만 닿는 옛 경로이고 오판 기록이 있음

- 위치: robot/auto_grasp.py:1250 `hold_iou`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: hold_iou는 check_held 1556에서만 부릅니다(grep). 그 분기는 1544의 isinstance(DETECTOR, YoloDetector)가 거짓일 때만 탑니다. 그런 경우는 run_wrist_task.py:185의 --claude(ClaudeDetector)이거나, auto_grasp CLI를 --model 없이 실행했을 때(DETECTOR=None, 257)뿐입니다. hold_iou는 규칙 검출 detect_objects(220)를 씁니다. records/field_test_20261212_claude.md:76-80에는 --claude 모드에서 흰 반투명 용기를 못 찾아 IoU 0.00 → '빈손'으로 보고 쥔 물체를 놓은 기록과 '고칠 것 (아직 안 함)'이 있습니다. records/status_and_plan_20261211.md:97에도 '성공해도 0.00~0.03'으로 적혀 있습니다. HOLD_IOU(163)·HOLD_X(164)는 이 함수에서만 씁니다.
- 실행 영향: Task 1·2에서는 DETECTOR가 늘 YoloDetector라 stay_px(1545) 분기만 탑니다. 1556-1558과 hold_iou를 지워도 최종 동작은 같습니다.
- 제안: --claude/ClaudeDetector와 함께 hold_iou·HOLD_IOU·HOLD_X와 1556-1558 분기를 지웁니다. 남긴다면 YoloDetector가 아닐 때는 사진 판정 대신 경고를 내고 잡힌 것으로 보게 합니다.

#### A25. scan_order와 SCAN_ROWS=False 분기는 상수가 고정이라 최종 실행에서 닿지 않음(간접적으로 죽은 코드)

- 위치: robot/auto_grasp.py:1312 `scan_order`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: SCAN_ROWS = True(58)이고 다른 대입이 없습니다. 전체 grep에서 58 말고는 읽기만 하고, 동적 대입도 없습니다(globals()는 1686·1688의 CLOSE_PX·DETECTOR뿐, setattr 없음). scan_order를 부르는 곳은 run_wrist_task.py:265의 `ag.scan_cycle(...) if ag.SCAN_ROWS else ag.scan_order(...)` 중 else 쪽뿐이라 실제로는 닿지 않습니다. unref.txt는 이름 기준이라 EXTERNAL-ONLY로만 분류해 이 점을 못 잡았습니다. 같은 이유로 최종 실행에서 안 쓰이는 곳은 다음과 같습니다: scan_path 1328-1329, view_name 1345의 else, scan_cycle 1340의 `and SCAN_ROWS`, run_wrist_task.py:269·284·286의 '한 줄 두 번' 분기. find_and_center 1364의 정수 각도→(b, False) 변환도 정수 목록이 scan_order와 CLI run(1567, 1620)에서만 오므로 마찬가지입니다.
- 실행 영향: Task 1·2는 늘 scan_cycle(ㄹ 두 줄 14칸)만 씁니다. 지워도 동작은 같습니다.
- 제안: '예전처럼 한 줄' 둘러보기를 다시 쓸 계획이 없으면 scan_order와 SCAN_ROWS 분기를 지우고, scan_path·view_name·scan_cycle을 ㄹ 경로만 만들도록 줄입니다.

#### A26. 잡힘 확인 사진 뒤에 원위치로 돌아오는 0.7초는, 잡힌 경우 필요 없음

- 위치: robot/auto_grasp.py:1540 `check_held (사진 확인 경로)`
- 심각도: 중간 · 분류: 성능 · 판정: 확인
- 근거: 1534-1545행 순서: frame a → go(q2,500)(0.5+0.2초) → frame b → go(q,500)(0.7초, 원위치) → 사진 저장 → stay_px(YOLO 두 번, 파이 약 0.22초). 모두 차례로 실행됨. 잡혔으면 run_wrist_task.py:491 place()의 첫 이동(place.py:132)이 어차피 res['base'], res['r'] 위 carry_z로 가므로 원위치 복귀는 중복임. place는 robot.cur를 쓰지 않음. 실측 '확인' 평균은 1.1·0.7·1.0초(§6-27). 그리퍼가 끝까지 닫힌 종이·비닐일 때 이 경로를 탐
- 실행 영향: Task 1·2에서 그리퍼 각도로 판정하지 못한 물체마다 지나감. 순서를 바꾸면 팔 동작이 조금 달라짐
- 제안: b를 찍은 직후 stay_px를 계산함. 잡혔으면 복귀하지 않고(robot.cur=q2) place가 바로 옮기게 하고, 못 잡았으면 지금처럼 돌아와서 그리퍼를 엶. a의 YOLO는 q2로 도는 동안 스레드에서 돌림. 사진 확인 한 번에 약 0.8초, 물체 평균으로 약 0.4초

#### A27. auto_grasp.py 단독 실행 잡기(run)는 최종 run_wrist_task와 어긋난 옛 1물체 루프

- 위치: robot/auto_grasp.py:1561 `run`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: run은 main(1696)에서만 부릅니다. 다른 파일의 ag.* 사용 목록에 run이 없습니다(grep 'ag\.[A-Za-z_]+'). 어긋나는 점은 다음과 같습니다. (1) 1595-1596의 grasp 호출에는 dz_max·grip_up·settle_hold·contact_close·clear·level·relax·recheck가 없습니다. run_wrist_task.py:431-437은 이 인자를 모두 넘깁니다. (2) plan_grasp가 LAST_DZ_MAX 5.0·ROLL_DZ_MAX 3.0으로 세운 계획(auto_grasp.py:1110-1158)도 grasp 안에서 dz_max=None이면 TILT_DZ_MAX 1.5로 다시 계산되어(grasp.py:307-309, 273-276) Unreachable이 납니다. (3) 세운 병 계획 plan['stand'](1027, 1186-1187에서 skip을 지움)를 무시하고 위에서 수직으로 내려갑니다. 12/13 141018·141523에서 병을 넘어뜨린 방식입니다. (4) Task 1의 other→vinyl NAME_MAP(run_wrist_task.py:66,187)이 없습니다. (5) res['cls']를 넣지 않아 check_held의 soft_none(1550)이 늘 False입니다. (6) --model이 없으면 DETECTOR=None이라 규칙 검출 detect_objects(220)를 씁니다. 단독 실행 사용 기록은 README.md:284-316과 records/status_and_plan_20261211.md(12/11)에만 있고, 12/12 이후 기록에는 없습니다(grep 'auto_grasp\.py (--|calib)').
- 실행 영향: Task 1과 --task2는 이 함수를 지나가지 않습니다. run_wrist_task.run이 find_and_center·check_held 등만 가져다 씁니다. 지워도 최종 동작은 같습니다. 다만 단독으로 실행하면 최종 실행과 다른 결과(세운 병 넘어뜨림, 'unreachable')가 나와 시험 도구로 오해할 수 있습니다.
- 제안: run()과 main의 grasp 모드를 지우고, 하나만 시험할 때는 run_wrist_task.py --once / --plan-only(541-542)를 쓰도록 안내합니다. README 6장도 고칩니다. 남긴다면 run_wrist_task의 grasp 인자 구성을 함수로 빼서 같이 쓰게 합니다.

#### A28. calib 하위 명령이 최종 실행이 읽는 거리 표 파일을 옛 방식으로 덮어씀

- 위치: robot/auto_grasp.py:1645 `run_calib`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: run_calib(1656-1661)은 CALIB_FILE(43: robot/calib_y_to_r.json)을 읽고, 새 y와 8px 안에 있는 점을 지운 뒤 새 점을 넣어 저장합니다. 이 파일은 load_table(171-177)을 통해 최종 실행이 읽는 거리 표입니다. 읽는 곳은 run_wrist_task.py:195, find_objects의 _TAB(454-457), est_r(1351-1355)입니다. 지금 파일의 7점은 12/13에 '손끝 아래 표시 7개'로 다시 잰 것으로, 먼 곳만 새 표이고 가까운 곳은 일부러 옛 표를 남긴 조합입니다(report/report_material.md:400-436). calib은 --model이 없으면 규칙 검출 nearest(find_objects(img))(1651)를 쓰고, 물체 중심 cy(1654)로 한 점씩 섞어 넣습니다. README.md:61도 이 파일을 '카메라 모델 이전의 보정'이라고 적습니다. results/ 폴더가 없으면 1662의 imwrite는 알림 없이 실패합니다. 부르는 곳은 main 1691-1694 하나입니다.
- 실행 영향: 최종 실행은 이 코드를 지나가지 않습니다. 하지만 누가 실행하면 Task 1·2의 거리 계산(est_r, run_wrist_task.obj_xy, plan_grasp의 y_to_r)이 바로 바뀝니다.
- 제안: calib 하위 명령을 지웁니다. 남긴다면 별도 파일(예: calib_y_to_r.new.json)에 쓰고, 사람이 확인한 뒤 바꾸게 합니다.

#### A29. box_plan 머리 설명이 'Task 2, 상자 모양 전용'이라 적혀 있지만 실제로는 Task 1·2 모든 물체 계획의 중심

- 위치: robot/box_plan.py:1
- 심각도: 중간 · 분류: 정리 · 판정: 확인
- 근거: box_plan.py:1 '"""Task 2: 상자 모양(종이팩·종이상자) 물체 전용 잡기 계획'. 그러나 auto_grasp.py:680 BOX_WRIST = True 이고 1055줄 `if BOX_WRIST and stand is None and not sliver:` 에 Task 구분이 없음(grep -i task2 auto_grasp.py → 결과 없음). 그래서 Task 1 에서도 비닐이 아닌 모든 물체에 box_plan.box_plan(1059), 그 밖의 물체(비닐 포함)에 pix_to_ground·cam_pose·CAM_H_ABOVE(1076~1080), 세운 병 폭 계산에 pix_to_ground(1014)를 씀. 또 squat_plan(세운 컵)도 이 파일에 있음. git log: 9aaca57 에서 '종이 상자류 전용'으로 만들었다가 09ef113 에서 '모든 물체를 가운데 기준으로'로 넓혔는데 머리 설명은 그대로. 118줄 box_plan docstring 의 반환 설명도 squat_plan dict(squat, cut_ratio) 가능성을 빠뜨림.
- 실행 영향: 설명만의 문제. 동작 변화 없음. 다만 'Task 2 전용'으로 읽고 고치면 Task 1 까지 바뀜.
- 제안: 머리 설명을 '손목 카메라 모델(cam_pose, pix_to_ground)과 윤곽 기반 잡기 계획(길쭉한 물체 box_plan, 키 큰 뭉툭한 물체 squat_plan). Task 1·2 공통' 으로 고치고, box_plan docstring 에 squat 반환을 적기.

#### A30. table_floor.json 을 grasp.table_floor 와 box_plan._floor 가 따로 읽고, 파일이 없을 때 대체값이 서로 다름

- 위치: robot/box_plan.py:46 `_floor`
- 심각도: 중간 · 분류: 중복 · 판정: 확인
- 근거: grep 'table_floor' 결과 이 파일을 읽는 곳은 grasp.py:77·131~151(TABLE_FLOOR_FILE, 전역 _TABLE 캐시, 없거나 깨지면 None)과 box_plan.py:46~52(전역 _FLOOR 캐시, 없으면 {'r':[9,24],'z':[-1.5,-1.5]}) 두 곳. auto_grasp.table_at(77~82)은 grasp.table_floor 가 None 이면 TABLE_Z=-4.0 을 씀 → 파일이 없으면 box_plan 은 판을 -1.5, auto_grasp 는 -4.0 으로 봐 2.5cm 어긋나고, grasp.py:480·498·503(grasp_side)은 `table_floor(r_o) + ...` 에서 None 덧셈 TypeError. 지금은 파일이 git 에 들어 있어(git ls-files 로 확인) 두 함수 값이 r=5,9,12,20,24,30 에서 모두 같음을 계산으로 확인(-2.02, -2.02, -1.842, -1.240, -0.88, -0.88). 또 box_plan.py:50 `json.load(open(p))` 는 파일을 명시적으로 닫지 않음.
- 실행 영향: 최종 실행에서 두 함수 모두 지나가지만(각 한 번만 읽고 캐시), 파일이 있는 한 결과는 같음. 정리해도 동작은 그대로.
- 제안: 판 높이 표를 읽는 함수를 하나로 합치기(예: 하드웨어 import 가 없는 arm_ik 나 작은 공용 모듈에 np.interp 버전 하나, 파일이 없으면 None 대신 분명한 오류). box_plan 은 그 함수를 쓰게 하고 -1.5 대체값은 지우기.

#### A31. 옛 거리 표(calib_y_to_r.json)와 카메라 모델(box_plan)이 로봇 가까운 쪽에서 최대 3.7cm 다른데, 표가 아직 여러 최종 판단에 쓰임

- 위치: robot/calib_y_to_r.json:1 `y_to_r / r_to_y (auto_grasp)`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: box_plan.py:5 docstring 이 직접 '가까운 쪽 거리 표(calib_y_to_r.json 의 y 330 아래)는 컵 규칙에 맞춘 옛 값이라 실측보다 최대 3.3cm 가까움'이라고 적음(README:61 도 '카메라 모델 이전의 보정, 일부 계산에 남아 있음'). 관찰 자세 OBS=(120,0,1)에서 화면 가운데 열(x=320)로 box_plan.pix_to_ground 와 auto_grasp.y_to_r(표)를 정적으로 계산해 비교함(로봇 없이 /private/tmp/claude-501/s/750809471502/scratchpad/audit/bp_check.py): y=330 표 18.50 / 모델 18.80, y=360 17.00/18.07(-1.07), y=400 15.00/17.13(-2.13), y=430 13.71/16.45(-2.74), y=458 12.50/15.82(-3.32), y=479 11.59/15.35(-3.75). y 40~252 에서는 차이 0.3cm 이하. 그런데 이 표는 최종 실행에서 계속 쓰임: run_wrist_task.py:105 obj_xy(→ in_bin '이미 놓은 물체', Spots 같은 자리 판단), auto_grasp.py:1355 est_r(가장 가까운 물체 순서), auto_grasp.py:457 find_objects 의 near_y 한계(r_to_y), auto_grasp.py:1008 세운 병 거리 r_near, auto_grasp.py:1042 화면 아래 조각 r_top. 그 밖의 물체는 표로 구한 r 을 1055~1084줄에서 box_plan 카메라 모델 값으로 덮어씀.
- 실행 영향: Task 1·2 모두 지나감. 특히 로봇 가까이(화면 y 360 아래쪽) 선 세운 병(옆 잡기)과 화면 아래 조각의 거리, 물체 고르는 순서가 표 값으로 정해짐. 표를 카메라 모델로 바꾸면 동작이 달라지므로(세운 병은 12/13 이 표 기준으로 STAND_REACH_ADD 등을 맞춤) 바로 바꾸면 안 됨.
- 제안: 당장은 코드를 바꾸지 말고, 저장 사진(results/wrist_task 의 try*_raw.jpg)으로 세운 병·조각 계획을 두 거리 모델로 다시 계산해 비교한 뒤 하나로 통일할지 정하기. 최소한 auto_grasp 의 y_to_r 근처에 '가까운 쪽은 카메라 모델보다 최대 3.7cm 가깝게 나옴, 세운 병·조각·순서 판단에 씀'을 적어 두기.
- 검증 보정: 수치와 사용처는 맞음. bp_check.py 를 다시 돌리니 y=330 18.50/18.80, 360 17.00/18.07, 400 15.00/17.13, 430 13.71/16.45, 458 12.50/15.82, 479 11.59/15.35 로 똑같이 나옴(y=40 은 -0.32 라 '0.3 이하'보다 조금 큼). 표가 쓰이는 곳(run_wrist_task.py:105 obj_xy, auto_grasp.py:457 near_y, 1008 r_near, 1042 r_top, 1355 est_r)도 맞음. 하지만 '남은 옛 코드(legacy remnant)'로 보는 것과 근거 하나는 바로잡아야 함. (1) auto_grasp.py:1053 주석에 '세운 병(옆에서 잡기)·화면 아래 조각은 그대로'라고 적혀 있어서, 표를 쓰는 건 잊고 남긴 게 아니라 일부러 남긴 두 번째 거리 모델임. (2) STAND_REACH_ADD(129줄)는 '팔이 모델보다 0.2~0.5cm 덜 나감'을 자로 잰 팔 보정값임(CUP_REACH_ADD 와 같음). 표에 맞춘 값이 아님. (3) 표는 보고한 곳 말고도 더 쓰임: 비닐 가장자리 soft_edge(958줄 r_edge), 당겨 잡을 때 r_to_y 로 화면 좌표를 다시 구하는 곳(1125·1159줄), plan_grasp 앞부분의 예전 규칙(594~998줄, box_plan 이 None 이 아니면 덮어써짐). 코드를 당장 바꾸지 말고 저장 사진으로 비교하자는 제안은 안전함.

#### A32. 최종 실행이 읽는 거리 표(calib_y_to_r.json)와 카메라 모델(box_plan.CAM)을 만든 스크립트, 그리고 설정값의 근거 파일이 저장소에 없음

- 위치: robot/calib_y_to_r.json:1 `CALIB_FILE, box_plan.CAM`
- 심각도: 중간 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: report_material.md:400·408 에 따르면 지금 7점 표는 파이 /tmp/rbtest 의 far_calib.py(§6-16)로 잰 값입니다. :445 에서 보듯 먼 쪽은 새 측정값, 가까운 쪽은 옛 표를 섞어 손으로 만들었습니다. 그런데 git grep 과 git log --all -- '*far_calib*' 모두 결과가 0건입니다. 저장소 안에서 이 파일을 쓰는 코드는 옛 방식인 auto_grasp.run_calib(auto_grasp.py:1645-1661)뿐입니다(이 항목은 auto_grasp_3 이 이미 보고함). box_plan.py:26 CAM=dict(d=-5.0,e=-2.5,delta=10.0,f=1604.0) 은 '실측 거리 표 + 1번 1도 17px 에 맞춤'(box_plan.py:16, report_material.md:514)인데, 맞춤 코드(least_squares·curve_fit·lstsq)는 git grep 결과 0건입니다. 코드 주석과 설정이 근거로 드는 실측 파일 results/board_manual_20261213.json(grasp.py:81, table_floor.json:4), results/foam_test_20261213_124650.json(grasp.py:344), results/table_probe_20261213_122523.json(table_floor.json:5)은 모두 .gitignore:8 'results/' 에 걸려 저장소에 없습니다. 파이 /tmp 는 재부팅하면 지워진다고 적혀 있습니다(build_full.js:399).
- 실행 영향: Task 1·2 는 매 라운드 이 표(run_wrist_task.py:195 load_table → obj_xy·in_bin, auto_grasp._TAB)와 CAM(plan_grasp 의 box_plan)을 지나갑니다. 지금 동작은 바뀌지 않습니다. 다만 판·카메라·로봇 위치가 바뀌면 다시 잴 도구가 저장소에 없습니다. 저장소에 있는 calib 명령을 쓰면 오히려 옛 방식으로 덮어씁니다.
- 제안: 파이(또는 맥 사본)에 남아 있다면 far_calib.py 와 카메라 모델 맞춤 스크립트를 robot/tools/ 로 가져옵니다. 근거 json 세 개는 report/evidence/raw/ 에 복사합니다. 남아 있지 않다면 report_material §6-16 의 측정값 표를 json 으로 두고 CAM 을 다시 맞추는 짧은 스크립트를 만듭니다.
- 검증 보정: 핵심 주장은 확인했습니다. far_calib 는 저장소에서 report/report_material.md:400,408 과 build_full.js:236 의 글로만 나오고 코드 파일은 없습니다. box_plan.py:26 CAM 을 맞춘 코드도 없습니다. least_squares·curve_fit·lstsq 는 0건이고, polyfit 은 auto_grasp.py:591,651 의 다른 용도뿐입니다. 근거 json 세 개(grasp.py:81,344, table_floor.json:4-5)는 git ls-files 에 없고 로컬 폴더에서도 찾지 못했습니다. .gitignore:8 'results/' 에 걸려 있습니다. 실행 경로에 있다는 점도 맞습니다. run_wrist_task.py:195 table=load_table() 이 CALIB_FILE 을 읽고, auto_grasp.py:1012,1056 이 plan_grasp 안에서 box_plan.pix_to_ground·box_plan 을 부릅니다. 다만 '저장소의 calib 명령을 쓰면 옛 방식으로 덮어씀'은 과장입니다. run_calib(auto_grasp.py:1645-1665, 'auto_grasp.py calib R' 로 :1694 에서 실행)는 표 전체를 바꾸지 않습니다. 새 y 와 8px 안의 점만 빼고 (y, R) 한 점을 더합니다. 그래서 문제는 덮어쓰기가 아니라, 측정 방법이 다른 점이 표에 섞인다는 것입니다. 또한 이 항목은 안 쓰는 코드가 아니라 '재측정 도구와 근거 자료가 빠졌다'는 재현성 문제여서 요청 범위의 가장자리에 있습니다.

#### A33. 최종 실행이 쓰는 건 약 60줄뿐이고, 나머지 약 580줄은 녹화 도구인데 파일 설명은 녹화 스크립트로만 되어 있음

- 위치: robot/capture_sweep.py:2 `Arm, LIMITS, clamp`
- 심각도: 중간 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: 전체 저장소에서 `from capture_sweep import` 는 11곳 (grep). 최종 경로에서는 다음 세 곳만 지남. arm_ik.py:16 `from capture_sweep import LIMITS` (모듈 로드 때), grasp.py:32 `from capture_sweep import Arm` (모듈 로드 때), auto_grasp.py:1267 Robot.__init__ 안의 `from capture_sweep import Arm`. run_wrist_task.py 는 직접 import 하지 않음. 최종 경로가 부르는 Arm 메서드는 write6 (auto_grasp.py:1277,1523,1528, grasp.py:120,179,193,211~250, run_wrist_task.py:517), read_joint (grasp.py:173,195,223, place.py:116, auto_grasp.py:1525), read6 (grasp.py:127, run_wrist_task.py:514) 세 개뿐이고, 여기에 clamp(91-93), LIMITS(64-71), I2C_BUS·ARM_LIB_DIR(51-52)이 더해짐. 최종 경로가 안 쓰는 것은 다음과 같음. Arm.set_torque(139-143: 이 파일 main/sweep/jog, 그리고 scan_detect.py:122, arm_step.py:64, jog_arm.py:113 에서만 부름), dry 분기, HOME(61). Camera(146), WebView(180), Keys(266: 이 파일 밖에서는 jog_arm.py:33 만 씀), Recorder(317), load_poses·save_poses·build_plan·overlay·sweep·photo_sweep·JOG_STEPS·jog·main(414-645). 녹화용 상수 50,53-60,76-87 도 안 씀. 그런데 모듈 docstring(2-30)은 '자동 녹화 스크립트' 키 설명만 하고, 다른 파일이 공통 서보 모듈로 import 한다는 말이 없음 (README.md:56 에만 그렇게 적혀 있음).
- 실행 영향: 최종 실행(Task 1·2 모두)은 Arm 생성(dry=False)과 write6/read_joint/read6, LIMITS·clamp 를 반드시 지남. 녹화 부분(146-645)은 지나가지 않으므로 Arm·LIMITS·clamp 를 별도 파일로 옮겨도 동작은 같음. 반대로 녹화 도구를 고친다며 LIMITS나 Arm 을 건드리면 최종 잡기 동작이 바뀜.
- 제안: Arm, LIMITS, clamp, I2C_BUS, ARM_LIB_DIR 를 robot/arm_dev.py 같은 작은 모듈로 떼어 내고, arm_ik·grasp·auto_grasp·place·tools 는 그 모듈을 import 하게 바꿀 것. capture_sweep 은 그 모듈에서 가져와 녹화만 맡게 함. 당장 옮기지 않는다면 docstring 맨 위에 '이 파일의 Arm/LIMITS/clamp 는 최종 실행이 공통으로 씀 (arm_ik.py:16, grasp.py:32, auto_grasp.py:1267)'이라고 적어 둘 것.
- 2차 검증 보정: 사실 관계는 다시 확인해도 모두 맞음. (1) `from capture_sweep import` 는 저장소 전체에서 11곳(scan_detect:23, capture_dataset:183, jog_arm:33, grasp:32, arm_step:20, arm_ik:16, place:176, run_task:282, tools/stop_robot:94, auto_grasp:1267, tools/grip_test:17)이고, `import capture_sweep`, `capture_sweep.X =` 같은 대입, getattr, sys.modules 조작은 없음(auto_grasp.py:60 의 `# capture_sweep.LIMITS[1]` 주석만 나옴). (2) run_wrist_task.py 는 capture_sweep 을 직접 import 하지 않음. 대신 run_wrist_task:41 `import auto_grasp` → auto_grasp:39 `from arm_ik import ...` → arm_ik:16 `from capture_sweep import LIMITS` 를 거쳐 모듈을 불러오는 시점에 로드됨. 또 auto_grasp:1267-1269 Robot.__init__ 에서 `Arm()` 을 dry=False 로 만듦. (3) 최종 경로가 부르는 메서드는 write6(auto_grasp:1277,1523,1528 / grasp:120,179,193,211-250 / run_wrist_task:517), read_joint(grasp:173,195,223 / place:116 / auto_grasp:1525, check_held 는 auto_grasp:1602 에서 부름), read6(grasp:127 move / run_wrist_task:514) 이렇게 셋뿐임. set_torque 를 부르는 곳은 capture_sweep 안(459,495,534,590,606)과 scan_detect:122, jog_arm:113, arm_step:64 뿐이고, torque_on 속성은 다른 파일에서 읽지 않음. (4) Camera·WebView·Recorder·load_poses~main 은 다른 파일에서 import 하지 않고, Keys 는 jog_arm:33 만 씀. (5) 모듈 docstring(2-30)에는 녹화 키 설명만 있고 공통 모듈이라는 말이 없음. 다만 고칠 점이 셋 있음. 첫째, 'HOME(61), 녹화 상수 60 안 씀'은 최종 경로 기준으로만 맞음. Arm.__init__ 의 dry 분기(capture_sweep.py:103-104 `self.cur = list(HOME)`)가 HOME 을 쓰고, HOME 은 GRIP_OPEN(60)에 기대며, Arm(dry) 는 capture_sweep:556, jog_arm:100, scan_detect:103 에서 씀. 둘째, '녹화 부분은 지나가지 않음'은 실행 기준으로 맞지만, import 때 모듈 최상위의 http.server·select·queue·csv import 와 클래스 정의는 실행됨. 측정(python -X importtime, Mac)해 보니 capture_sweep 이 더하는 시간은 약 18ms(그중 http.server 15ms)였고, cv2/numpy 는 auto_grasp 가 먼저 불러와서 추가 비용이 없음. 한 번만 드는 비용이라 평가 동작에는 영향이 없음. 셋째, 동작에 영향이 없는 구조·문서 문제이므로 severity medium 은 과함(low 가 맞음).

#### A34. LIMITS 주석 '처음에는 좁게 두고, 직접 확인하면서 넓힐 것'은 임시 값처럼 읽히지만, 실제로는 최종 IK 의 관절 범위임

- 위치: robot/capture_sweep.py:63 `LIMITS`
- 심각도: 중간 · 분류: 정리 · 판정: 확인
- 근거: 주석과 값 모두 첫 커밋 5dc9757(12/05)부터 바뀐 적이 없음 (`git show 5dc9757:capture_sweep.py` 46-53줄과 같음). 이 값은 지금 arm_ik.py:54(ik)와 arm_ik.py:76(ik_fixed)에서 2·3·4번 관절이 닿을 수 있는지 판정하는 데 쓰이고, Arm.write6 의 clamp(117)로 1~6번 명령을 자르는 데도 쓰임. README.md:142 에는 '관절 허용 범위 (capture_sweep.LIMITS): 2번 40~150, 3번 0~120, 4번 0~120' 으로 최종 값처럼 적혀 있음.
- 실행 영향: 최종 실행이 지나감. 값을 바꾸면 IK 해의 존재 여부가 달라져서 잡기 계획, 닿을 수 없음(Unreachable) 판정, 관찰 자세(OBS=(120,0,1): 3번이 하한 0)가 모두 달라짐. 주석만 고치면 동작은 같음.
- 제안: 주석을 '최종 실행의 관절 범위: arm_ik 의 IK 판정과 write6 의 명령 자르기에 씀. 바꾸면 잡기 계획이 달라짐' 으로 바꿀 것.

#### A35. detect_yolo.py 는 최종 실행에서 카메라 열기만 쓰이고, 검출 부분은 초기 COCO yolov8n 코드

- 위치: robot/detect_yolo.py:3 `Detector / Detection / draw / save_result / print_dets / main`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: grep 'detect_yolo' 결과 최종 경로에서 부르는 곳은 auto_grasp.py:1268 `from detect_yolo import open_camera`(Robot.__init__) 하나. 실제 검출은 auto_grasp.YoloDetector(263줄, seg NCNN)가 함. Detector(MODEL_PATH=models/yolov8n.pt, COCO IGNORE 목록 40줄), Detection(crop: '분류 단계에 넘길 잘라낸 이미지' — 없어진 분류 단계), draw, save_result, print_dets, main 은 README 에서 '초기 개발 코드'로 적은 scan_detect.py:24, arm_step.py:71, jog_arm.py:61·105·177 과 자기 CLI 에서만 쓰임. 머리 설명 3줄 '1단계: YOLO로 책상 위 물체 검출', README.md:57 'YOLO 모델 열기·검출 공통 함수'는 최종 구조와 다름. 깨짐 여부: 레거시 호출(Detector(conf=..), .detect(), draw(frame, dets), print_dets(dets), open_camera())은 지금 시그니처와 맞아 API 는 안 깨짐. 다만 models/yolov8n.pt 는 .gitignore(models/, *.pt) 때문에 저장소에 없음.
- 실행 영향: 최종 실행은 open_camera → apply_camera_controls(v4l2-ctl 한 번)만 지나감. ultralytics 는 Detector 안에서만 import 하므로 모듈 import 비용도 작음. 검출 부분을 옮기거나 지워도 run_wrist_task 동작은 같음(레거시 스크립트만 영향).
- 제안: open_camera·apply_camera_controls·CAM_PATH·CAM_CONTROLS 를 camera.py 같은 작은 모듈로 떼거나, 최소한 머리 설명과 README:57 을 '최종 실행은 open_camera 만 씀, Detector 는 초기 COCO 검출(레거시 스크립트용)'으로 고치기.

#### A36. detect_yolo 의 COCO yolov8n 검출기 부분은 초기 개발 코드(scan_detect·jog_arm·arm_step)에서만 쓰임

- 위치: robot/detect_yolo.py:85 `Detector, draw, print_dets, Detection, save_result, MODEL_PATH, IGNORE`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: git grep 'Detector(|print_dets|from detect_yolo|draw(': Detector 는 arm_step.py:79, jog_arm.py:178, scan_detect.py:105 와 detect_yolo 자기 main(:146)에서만, draw 는 jog_arm.py:61·arm_step.py:71·scan_detect.py:24, print_dets 는 arm_step·scan_detect 에서만 부름. 최종 경로는 auto_grasp.py:1268 `from detect_yolo import open_camera` 하나뿐(YOLO 는 auto_grasp.YoloDetector 가 엶). MODEL_PATH(:34)=models/yolov8n.pt(COCO), IGNORE(:40) COCO 클래스 → 옛 방식. README.md:57 은 detect_yolo 를 'YOLO 모델 열기·검출 공통 함수'라고 적어 오해를 부름.
- 실행 영향: 최종 실행은 open_camera·apply_camera_controls·CAM_PATH·FRAME_W/H 만 지남. Detector 등을 지워도 Task 1/2 동작은 같음(초기 코드 세 파일만 깨짐).
- 제안: 초기 코드를 정리할 때 Detector·draw·print_dets·save_result·Detection·main 을 함께 정리하고, README 설명을 '손목 카메라 열기(open_camera)'로 고침. (detect_yolo.py 자체 분석은 다른 담당 범위)

#### A37. FLOOR_MARGIN 은 주석에 적힌 대로 안 쓰고, 이를 설명하는 주석들도 옛 내용이다

- 위치: robot/grasp.py:78 `FLOOR_MARGIN`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep 'FLOOR_MARGIN' 하면 grasp.py:76(주석), 78(정의), 343(주석 '예전: 판 - FLOOR_MARGIN')에만 나오고 읽는 코드는 없다. 이력: f9ff8b6(12/13 12:05)에서 `tfl = round(tf + tdz - FLOOR_MARGIN, 2)` 로 쓰다가 0c419d7(13:23)에서 `grip_min = tf + tdz + GRIP_CLEAR + drop` 으로 바뀌었다. 75-76줄 주석 '표가 있으면 책상 - FLOOR_MARGIN 보다 낮게는 명령하지 않음' 은 지금 동작(책상 + GRIP_CLEAR + 손끝 내려옴)과 반대이다. robot/tools/probe_table.py:7 docstring 'grasp.py 가 책상 - 0.5cm 보다 낮게는 명령하지 않음' 도 같은 옛 내용이다.
- 실행 영향: 최종 실행에서 지나가지 않는다. 지워도 동작은 같다.
- 제안: FLOOR_MARGIN 정의를 지운다. 75-76줄 주석은 '바닥 한계 = 책상 실측 + GRIP_CLEAR(또는 LEVEL_CLEAR) + 닫힐 때 손끝 내려옴' 으로 고친다. probe_table.py:7 도 같이 고친다.

#### A38. plan_vertical 은 12/06 부터 아무도 부르지 않는 옛 함수이고, vertical_angle import 도 이 함수 때문에만 있다

- 위치: robot/grasp.py:279 `plan_vertical`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 저장소 전체를 grep 'plan_vertical' 하면 grasp.py:279 정의와 README.md:213 표 제목에만 나온다. 마지막 호출은 19f1084(12/06 '기울여 잡기·물체 높이 반영')에서 `plan_vertical(r)` → `plan_descent(r, w, gap_cm)` 로 바뀌며 사라졌다. grasp.py:31 의 `vertical_angle` import 는 282줄(plan_vertical 안)에서만 쓴다. arm_ik 안의 vertical_angle 은 descent_plan 이 계속 쓴다.
- 실행 영향: 최종 실행에서 지나가지 않는다. 지워도 동작은 같다.
- 제안: plan_vertical 을 지우고 grasp.py:31 import 에서 vertical_angle 을 뺀다. README.md:213 '`grasp.plan_vertical`' 은 'arm_ik.vertical_angle/descent_plan' 으로 고친다.

#### A39. clear 인자(BOX_CLEAR_CM)는 level 에 항상 덮여 최종 실행에서 효과가 없다

- 위치: robot/grasp.py:327 `clear (grasp 인자)`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grasp.py:327 에서 `clr = GRIP_CLEAR if clear is None else clear` 로 정한 값을 332-334 `if level: clr, drop = LEVEL_CLEAR, 0.0` 가 무조건 덮어쓴다. run_wrist_task.py:435 는 clear 를 `plan.get('box_dir') and cls == 'paper'` 일 때만 넘긴다. 같은 호출의 436 level 은 `LEVEL_CLOSE(=True, 110줄) and cls in ('paper','vinyl') and not plan.get('grip_up')` 이다. grip_up 은 auto_grasp.py:1194 에서 plastic 에만 0 이 아닌 값이 붙으므로 paper 는 언제나 level=True 이다. 따라서 clear 가 None 이 아닌 경우는 언제나 level 이 켜져 있다. 이력을 보면 clear 는 538af6f(12/13 17:55), level 은 d35f1fe(18:01)에서 들어왔다. 6분 뒤 들어온 level 이 clear 를 덮은 것이다. 같은 이유로 run_wrist_task 가 paper 에 대해 계산하는 contact_close 도 336 `elif` 에 닿지 않는다. contact_close 는 plastic 에서만 효과가 있다. 재귀 호출(398)에는 clear 를 넘기지도 않는다.
- 실행 영향: Task 1·2 의 grasp 호출에 인자로 넘어가기는 하지만 결과에는 영향이 없다. 지워도 동작은 같다.
- 제안: clear 인자, 327줄 분기, run_wrist_task.py:111 BOX_CLEAR_CM 과 435줄을 지운다. 각진 종이를 더 낮게 잡는 동작이 정말 필요하면 level 분기 안에서 LEVEL_CLEAR 를 조절하도록 다시 설계한다.

#### A40. 잡기 단계에서 시간이 가장 많이 드는 곳은 탐침 하강임: 0.5cm씩 내려갈 때마다 0.35초를 쉼

- 위치: robot/grasp.py:378 `grasp (PROBE_START_Z, STEP_Z, SETTLE_S)`
- 심각도: 중간 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: grasp.py:46 PROBE_START_Z=4.0, :36 STEP_Z=0.5. 하강 루프(:378-392)는 단계마다 move(...,200)를 부르고, move(:123-127)는 sleep(0.2+SETTLE_S 0.15)을 한 뒤 read6을 함. run_wrist_task.py:431-437은 safe=True로 부르면서 known_top을 넘기지 않음. git grep 'known_top' 결과는 grasp.py:289/298/371/376과 recheck 재귀(:398)뿐임. 하드웨어 없이 dry 팔로 모의(/private/tmp/claude-501/s/750809471502/scratchpad/audit/perf/sim_grasp_time.py, 접촉 없음): 종이·비닐(level, r=18)은 바닥 -0.93(판 -1.43 + 0.5)까지 10단계, grasp 대기 합 7.87초 중 탐침이 3.5초. r=14는 11단계 8.22초, 플라스틱은 5단계 5.12초. 실측 '잡기' 평균은 5.5초(163945), 8.0초(193420·194635)로(report_material §6-27) 탐침이 잡기 시간의 약 40~45%를 차지함
- 실행 영향: Task 1·2에서 위에서 잡는 모든 물체가 이 경로를 지남(세운 병 grasp_side는 제외). 값을 바꾸면 팔 동작이 달라지므로 실물 시험이 필요함
- 제안: (1) 첫 시도에서도 known_top을 넘김: table_at(r) + 종류별 높이 추정(DEFAULT_H 또는 box_plan 높이). 인자는 이미 있음. 비닐(2cm)은 약 4단계, 1.5초가 줄어듦. 종이(4cm)는 지금 시작 높이와 거의 같아 이득이 없음. (2) 예상 윗면 + 1.5cm까지는 1cm 단계로, 그 아래만 0.5cm로 내려감. (3) SETTLE_S 단축은 실제 각도가 늦게 따라와 '닿음'을 잘못 판정할 위험이 있으니 측정한 뒤에만 함
- 2차 검증 보정: 경로와 숫자는 맞음. run_wrist_task.py:431-437 은 safe=True 로 부르고 known_top 을 넘기지 않음. 그래서 grasp.py:371 에서 시작 높이는 PROBE_START_Z=4.0 이고, 378-392 루프는 0.5cm 내려갈 때마다 move(...,200) 을 부름. move 는 0.2+0.15초를 쉰 뒤 read6 을 함. sim_grasp_time.py 를 다시 돌려도 결과가 같았음(비닐·종이 r=18 은 10단계 7.87s, r=14 는 11단계 8.22s, 플라스틱은 5단계 5.12s). git grep known_top 결과에는 후보가 빠뜨린 robot/run_task.py:245(옛 코드)도 있음. 고칠 점은 세 가지임. (a) 163945 실행(잡기 5.5s)은 d35f1fe(level 닫기, 바닥 한계 판+0.5) 이전 코드임. 그때는 바닥 한계가 판+0.3+손끝 내려옴(약 3.5)으로 약 판+3.8 이어서, r=18 에서 탐침이 약 4단계였음(audit/grasp_c4fb93e.py:301). 탐침이 10단계로 늘어난 것은 level 도입 때문임. 따라서 '40~45%'는 최종 코드 실행(193420·194635, 8.0s)에만 맞음. (b) 제안 (1)로 얻는 시간은 비닐(DEFAULT_H 2.0, auto_grasp.py:109) 약 4단계 1.4s, 플라스틱 약 1단계, 종이 0 뿐임. (c) 위험이 있음. DEFAULT_H 는 잰 값이 아니라 가정값임. 시작 높이가 실제 윗면보다 낮으면 z0 까지 가는 700ms 이동(375행)에는 닿음 확인이 없음. 첫 단계에서 이미 눌려 있으면 base_dz(384-388행)가 그 값을 '각도 읽기 치우침'으로 흡수해 닿음 판정이 2단계 이상 늦어짐. 닿음 여부는 level 닫기 방식을 바꾸기도 함(428-431행). 제안 (2)의 1cm 단계는 '2단계 연속' 판정 때문에 최대 2cm 넘게 누를 수 있음.

#### A41. 닿은 높이로 다시 계획(recheck)할 때 settle_hold·contact_close·clear·grip_up이 전달되지 않음

- 위치: robot/grasp.py:398 `grasp (recheck 재귀 호출)`
- 심각도: 중간 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: 398-400행 재귀 호출은 grip, safe, open_angle, gap_cm, known_top, log, dz_max, level, relax만 넘김. 시그니처(:288-290)의 settle_hold, contact_close, clear, grip_up은 빠짐. run_wrist_task.py:431-437은 플라스틱에 settle_hold=5와 contact_close, 각진 종이에 clear, 누운 컵에 grip_up을 넘김. plan_grasp의 새 계획에도 'grip_up' 키가 있음. 빠지면 플라스틱은 close_grip 여유가 15(원래 8)가 되고 res['settle']=False가 되어, check_held의 '더 닫아 보기'(auto_grasp.py:1516) 대신 사진 확인으로 감. contact_close가 없어 닫는 높이 바닥도 달라짐(예: 손끝 내려옴 2.76 → 3.1cm)
- 실행 영향: recheck가 일어날 때만 지나감: plan['mid']가 True(box_plan이 None인 긴 물체 전체)이고 계획 높이보다 1.5cm 이상 높게 닿을 때. 최종 실행에서는 드묾. 비닐은 빠지는 값이 모두 None/0이라 영향이 없고, 종이 level 모드는 contact_close를 쓰지 않음
- 제안: 재귀 호출에 settle_hold=settle_hold, clear=clear, grip_up=alt.get('grip_up', 0.0)을 넘기고, contact_close는 새 계획으로 다시 계산해 넘김. 또는 recheck가 (계획, 잡기 인자)를 함께 돌려주게 함
- 검증 보정: grasp.py:398-400의 재귀 호출에 settle_hold·contact_close·clear·grip_up이 빠진 것은 사실임. 그러나 최종 코드에서는 이 재귀가 실제로 실행되지 않음. plan_grasp의 BOX_WRIST 구간(auto_grasp.py:1055-1084)이 r을 h와 무관한 값으로 덮어쓰기 때문임: box_plan이 계획하면 h=0·mid=False가 되고, 아니면 r_v를 고정 높이(DEFAULT_H/2)로 계산함. 그래서 recheck의 p2['r']는 늘 plan['r']와 같고, run_wrist_task.py:421에서 None을 돌려줌. 합성 윤곽 27개 × 닿은 높이 2~8cm로 시험(audit/rwt_recheck.py)한 결과 recheck_moves=0, h_hint_changes=0이었음. 게다가 clear는 종이가 늘 level=True라서 grasp.py:332-334가 clr를 LEVEL_CLEAR로 덮어써 첫 호출에서도 효과가 없음. grip_up은 mid=True(긴 물체)일 때 늘 0임(auto_grasp.py:1194).
- 2차 검증 보정: grasp.py:398-400 재귀 호출에서 settle_hold·contact_close·clear·grip_up 이 빠진 것은 사실임. 하지만 최종 코드에서는 이 재귀에 사실상 닿지 않음. plan_grasp 의 최종 r 은 BOX_WRIST 분기(auto_grasp.py:1054-1083)에서 다시 정해짐: box_plan 이 있으면 bp['r'], 없으면 DEFAULT_H 로 보정한 윤곽 가운데 r_v. 이 값은 h_hint 와 상관이 없음. 그래서 recheck(run_wrist_task.py:420)가 닿은 높이로 다시 계획해도 p2['r']==plan['r'] 이고, 421행에서 늘 None 을 돌려줌. audit/rwt_recheck.py 를 다시 돌린 결과(합성 윤곽 27개 × 높이 4개, mid=True 9개): h_hint 로 계획이 바뀐 경우 0, recheck 로 자리를 옮긴 경우 0. 설령 닿더라도 clear 는 box_dir 종이(mid=False)에만, grip_up 은 짧은 플라스틱(long_obj 아님 → mid=False)에만 값이 있어 빠져도 상관없음. 영향이 생길 수 있는 것은 플라스틱의 settle_hold·contact_close 뿐임. 따라서 Task 1·2 동작에는 영향이 없는 잠재 결함임.

#### A42. side_reachable 이 grasp_side 의 자세 찾기를 복사했는데 '뒤에서 들어가는 자세' 확인이 빠져 두 판정이 어긋난다

- 위치: robot/grasp.py:474 `side_reachable / grasp_side`
- 심각도: 중간 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: grasp.py:474-483 side_reachable 은 grasp_side 494-500 과 같은 식(drop, r_o, z_o, ik_fixed, ik(+5))을 따로 쓴다. 하지만 grasp_side 501-507 의 '뒤 3.0~1.5cm 에서 a4±5 로 풀리는가' 검사는 빠져 있다. grasp_side 를 그대로 옮긴 함수와 비교했다(/private/tmp/claude-501/s/750809471502/scratchpad/audit/side_check.py). STAND_NECK_H=5.5(auto_grasp.py:128)에서 r_axis 13.2·13.4cm 는 side_reachable=True 인데 grasp_side 는 자세를 못 찾아 Unreachable 이 된다. neck 6~9cm 이면 13.6~15.0cm 에서 같은 어긋남이 생긴다. auto_grasp.py:1028-1032 는 side_reachable 이 False 일 때만 0.5/1.0cm 당겨 보므로 이 구간에서는 당기지 않고 grasp_side 가 실패한다. 그러면 run_wrist_task.py:438-443 이 그 자리를 'never' 로 표시하고 NEVER_RECHECK_ROUNDS(5) 라운드 동안 건너뛴다.
- 실행 영향: Task 1·2 에서 세운 병(stand)이 축 약 13.2~13.4cm 에 있을 때만 영향이 있다(좁은 구간). 고치면 그 경우 당겨서 잡거나 계획 단계에서 미리 다른 방법을 고른다.
- 제안: 자세 찾기를 `_side_pose(r_axis, neck_h)` 하나로 묶어 found 튜플 또는 None 을 돌려주게 한다. side_reachable 은 `_side_pose(...) is not None`, grasp_side 는 그 결과를 쓰게 한다.
- 검증 보정: 어긋남 자체는 직접 확인함. 가짜 move 로 grasp_side 를 실제로 불러 봤더니(audit/side_verify2.py) neck 5.5 에서 r_axis 13.1~13.5 는 side_reachable=True 인데 grasp_side 는 Unreachable 이었고, 13.55 부터는 둘 다 됨. 그런데 이 구간은 '너무 가까워서' 뒤에서 들어가는 자세(r_s = r_o - 1.5~3.0)가 안 풀리는 경우임. 13.0 이하는 side_reachable 과 grasp_side 가 둘 다 안 됨(11.0~13.05 모두 False/Unreachable). 그러므로 side_reachable 을 고쳐 False 가 되더라도, auto_grasp.py:1028-1036 은 로봇 쪽으로 0.5/1.0cm 더 당기는 것만 시도하고 그 자리도 안 됨. stand 는 그대로 남고 skip 은 1189-1190 에서 None 이 되어 결국 grasp_side 가 Unreachable → 'never' 로 끝남. '고치면 당겨서 잡거나 다른 방법을 고른다'는 영향 설명은 틀림. 또 최종 경로의 neck_h 는 늘 STAND_NECK_H=5.5(auto_grasp.py:1027)이므로 neck 6~9 구간은 관계없음.
- 2차 검증 보정: 중복과 판정 어긋남은 확인했다. side_reachable(474-483)은 grasp_side(494-500)의 첫 단계만 복사했고 501-507 의 '뒤 3.0~1.5cm 에서 a4±5' 검사가 없다. 실제 grasp_side 를 arm=None 으로 불러 0.05cm 간격으로 돌려 보았다(arm 을 쓰기 전에 Unreachable 이 나는지만 확인). STAND_NECK_H=5.5(실제로 쓰이는 유일한 값, auto_grasp.py:128)에서 r_axis 13.1~13.5 는 side_reachable=True 인데 grasp_side 는 Unreachable 이었다. 13.05 이하는 둘 다 실패했고 13.55 이상은 둘 다 성공했다. 그런데 후보가 쓴 '고치면 당겨서 잡거나 미리 다른 방법을 고른다'는 틀리다. auto_grasp.py:1028-1037 의 당기기는 r_axis - 0.5/1.0, 즉 로봇 쪽(12.1~13.0)으로만 움직이는데, 그 구간은 원래 side_reachable 로도 이미 False 이고 grasp_side 도 실패한다. 당길 곳을 못 찾아도 stand 는 그대로 남아 있어서(1185 skip=None, mode 'side') run_wrist_task.py:426-429 가 grasp_side 를 부르고, 결국 똑같이 Unreachable 이 나서 never 로 표시된다(438-443). 따라서 side_reachable 을 고쳐도 Task 1·2 동작은 바뀌지 않는다. 먼 쪽(27~28cm, 당기기가 실제로 쓰이는 곳)에서는 두 판정에 차이가 없었다.

#### A43. bins.json 이 없으면 옛 예시 위치(1번 150/30/90, 거리 25/25/27)로 조용히 놓음

- 위치: robot/place.py:36 `DEFAULT_BINS`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: place.py:36~40 DEFAULT_BINS 는 board.py:38~42 DEFAULT_PAPERS(상단 카메라 시절 예시)와 같은 값. load_bins(50~54)는 파일이 없으면 경고 없이 이 값을 돌려줌. 실제 bins.json 은 1번 136.9/42.9/87.9, 거리 30.5/30.0/32.8, drop_r 29.0/28.75/29.0, rot 있음 → 위치가 10~13도·3~8cm 다름. README.md:333 도 '없으면 place.py 기본값'이라 적음. bins.json 은 git ls-files 로 저장소에 들어 있음을 확인.
- 실행 영향: bins.json 이 있으니 최종 실행에서는 안 쓰임. 파이 폴더에서 bins.json 이 빠지면 오류 없이 엉뚱한 곳(색종이 밖)에 놓고, run_wrist_task.in_bin 의 '이미 놓은 물체' 판단도 틀어짐.
- 제안: DEFAULT_BINS 를 지우고 파일이 없으면 SystemExit('bins.json 없음')으로 멈추기. README:333 도 고치기.

#### A44. '잡은 높이 + 2cm 에서 놓기' 계산이 지금 bins.json 에서는 한 번도 쓰이지 않음

- 위치: robot/place.py:57 `drop_z / DROP_ABOVE / --grip-z`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: plan_place(84줄)는 `b['drop_z'] if 'drop_z' in b else drop_z(r, res['grip_z'])` 인데 bins.json 의 paper·vinyl·plastic 세 곳 모두 "drop_z": 4.0 이 있음. 하드웨어 없이 plan_place 를 불러 확인: 세 곳 모두 drop_z 4.0, check() 출력 '놓는 높이(잡은 높이 -3 / -1 / 2)' 열도 4.0 / 4.0 / 4.0. grep 'drop_z(' 결과 함수 drop_z 를 부르는 곳은 place.py:84(위 분기), 157(check 의 같은 분기)뿐. 따라서 drop_z(), DROP_ABOVE(41), CLI 인자 --grip-z(170, 잡은 높이로 낮게 놓는다는 설명 7줄)는 효과가 없고, 머리 설명 13~16줄('물체 바닥이 색종이 위 약 2cm… grip_z + 2cm 에서 열면')은 실제 방식(실측 고정 높이 4.0)과 다름.
- 실행 영향: 최종 실행(place)은 bins.json 의 drop_z 4.0 분기만 지나감. 지우거나 바꿔도 지금 설정에서는 동작 같음(bins.json 에서 drop_z 를 빼면 다시 쓰이게 됨).
- 제안: drop_z 를 bins.json 필수 값으로 보고 drop_z()/DROP_ABOVE/--grip-z 를 지우거나, 남길 거면 '실측 drop_z 가 없을 때만'이라고 머리 설명을 고치기. 13~16줄 순서 설명에 CARRY_R(18cm)로 당겨 돌리는 단계와 drop_r 도 적기.

#### A45. 놓기에서는 공중 경유점마다 0.15초를 쉬고, 쓰지 않는 서보 6개 읽기(read6)를 함

- 위치: robot/place.py:132 `place / grasp.move (SETTLE_S, read6)`
- 심각도: 중간 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: grasp.move(:123-127)는 늘 sleep(ms/1000+0.15) 뒤에 arm.read6()을 함. read6은 read_joint 6번이고, capture_sweep.py:126 주석상 하나에 3~5ms이며 실패하면 10ms씩 쉬고 다시 시도함. place.py:132-147의 이동 7번은 반환값을 버림('cmd, _ =' 또는 받지 않음). 비닐 흔들기(:144-145)는 150ms 이동 6번마다 0.15초 대기와 read6이 붙음. grasp.py:354·363·375·417도 반환값을 쓰지 않음. dry 모의(sim_grasp_time.py): 종이 놓기 4.75초 중 대기 7×0.15=1.05초, read6 7번(비닐은 흔들기를 더해 13번). 실측 '놓기'는 5.0~6.0초
- 실행 영향: Task 1·2에서 놓는 모든 물체가 지나감. read6 생략은 동작이 같음. 대기를 줄이면 이동이 이어져 매달린 물체의 흔들림이 달라질 수 있음
- 제안: move에 read=True 인자를 두고 place·hover 이동에서는 끔(물체당 약 0.2~0.3초). 공중 경유점(132-136행)과 비닐 흔들기는 SETTLE_S 없이 send만 하고 ms만큼 기다림(물체당 약 0.6초, 비닐은 약 1초 더). 흔들림은 실물로 확인할 것
- 2차 검증 보정: read6 부분은 맞음. grasp.move(123-127)는 늘 read6 을 함. place.py:132-147 은 반환값을 쓰지 않음(140행 cmd 는 147행에서 덮이고 147행 cmd 만 돌려줌). grasp.py:354·375·417 도 반환값을 쓰지 않음(363 은 safe=False 일 때만이라 최종 경로가 아님). read_joint 는 한 번에 3~5ms 라(capture_sweep.py:126) read6 생략은 동작이 같고 물체당 약 0.2~0.3초가 줄어듦. 반면 SETTLE_S 생략은 동작을 바꿈. 비닐 흔들기(place.py:144-145)는 150ms 동안 손목을 ±25도 움직이는데, 0.15초 대기를 빼면 다 가기 전에 반대로 꺾여 흔드는 폭이 줄 수 있음. 이 흔들기는 12/13 '비닐이 그리퍼에 껴서 놓지 못함'을 고친 동작임. 공중 경유점(132-136)은 '옮길 때 다른 물체를 건드림'(CARRY_Z 주석 44-45행) 때문에 넣은 것이라, 높이에 다 오르기 전에 돌기 시작하면 다시 부딪칠 수 있음.

#### A46. 모듈 docstring 의 동작 설명 여러 곳이 최종 코드와 다름

- 위치: robot/run_wrist_task.py:20 `모듈 docstring`
- 심각도: 중간 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: 20줄 '관찰 자세에서 1번 45~135도를 돌며': 실제로는 ag.scan_cycle(SCAN_ROWS=True, auto_grasp.py:58, 1325-1341)이 먼 줄(앞 보기 자세) 135→45 와 가까운 줄 45→135, 14칸을 ㄹ 모양으로 둘러봄. 24줄 '다시 시도하지 않음': 실제로는 NEVER_RECHECK_ROUNDS(54)=5 라운드 뒤 다시 계획하고, 물체가 없으면 never 를 지우고 다시 시도(276-283). 27줄 recheck 설명: 위 recheck 항목대로 효과 없음. 29줄 '두 번 연속 둘러봐도 없으면 끝': 실제로는 ㄹ 한 바퀴에 없으면 끝(284)이고, 중간 칸에서 시작했으면 왼쪽 위부터 한 번 더(269-273), 건너뛴 물체가 남으면 더 시도(277). 16줄 '사진에 상자를 그려 Claude 에 보내고': 실제로는 확신도 0.93(TASK2_SURE_CONF) 이상이면 묻지 않음(370-372). 10줄 --force-cls 설명은 위 항목대로 틀림, 11줄은 옛 검출 모델 best.pt 예시.
- 실행 영향: 실행에는 영향이 없음. 최종 진입점의 유일한 사용 설명이라 읽는 사람을 잘못 이끔.
- 제안: ㄹ 둘러보기, 끝내는 조건, 건너뛴 물체 다시 시도, 0.93 라우팅에 맞게 docstring 을 다시 쓰고 recheck·force-cls·best.pt 예시를 지움.
- 검증 보정: 다른 줄들은 맞습니다. 20줄은 실제로 ag.scan_cycle 이 먼 줄과 가까운 줄 14칸을 ㄹ 모양으로 돕니다. 24줄과 달리 NEVER_RECHECK_ROUNDS=5 뒤에, 또는 276-283 에서 다시 시도합니다. 27줄 recheck 는 효과가 없습니다(idx 1). 16줄과 달리 0.93 이상이면 Claude 에 묻지 않습니다(370-372). 10줄 --force-cls 설명도 틀립니다. 그런데 29줄 '두 번 연속 둘러봐도 물체가 없으면 끝'은 흔한 경우에 맞습니다. 물체를 하나라도 찾으면 292 에서 scan_view 가 정해지고, 다음 라운드는 그 칸부터 한 바퀴, 없으면 269-273 에서 왼쪽 위부터 한 바퀴를 더 돈 뒤 끝냅니다. 즉 ㄹ 한 바퀴를 두 번 연속 돌아도 없어야 끝납니다. 한 바퀴만 돌고 끝나는 것은 시작부터 물체가 없을 때뿐입니다. 11줄 `--model ~/choi/models/best.pt` 도 '예전 검출 모델'이라고 적혀 있고, --model 사용법으로는 지금도 맞습니다. 틀린 설명이라기보다 오래된 예시입니다. 덧붙여 22줄은 GIVE_UP_N=4 영구 포기를 빠뜨렸고, 22줄의 '옆 물체 기준은 무시'는 이제 다시 시도할 때만이 아니라 항상 그렇습니다.
- 2차 검증 보정: 대부분 맞습니다. 20줄: 실제로는 SCAN_ROWS=True(auto_grasp.py:58)라서 먼 줄(FWD 자세) 135→45 와 가까운 줄 45→135, 14칸을 ㄹ 모양으로 둘러봅니다(SCAN_BASES 45..135 15도 간격 7개, scan_path 1325-1330). 24줄: 실제로는 NEVER_RECHECK_ROUNDS=5 가 지나면 다시 계획하고, 물체가 없으면 never 를 지우고 다시 시도합니다(276-283). 27줄: recheck 는 효과가 없습니다(후보 1). 16줄: 실제로는 0.93 이상이면 Claude 에 묻지 않습니다(370-372). 10줄 --force-cls 는 후보 5대로 옛 설명입니다. 29줄에 대한 증거('실제로는 ㄹ 한 바퀴에 없으면 끝')만 일부 과장입니다. 물체를 하나라도 찾으면 292 에서 scan_view 가 정해집니다. 그 뒤 빈 라운드는 269-273 에서 왼쪽 위부터 한 바퀴를 더 돈 뒤에야 284 에서 끝나므로, 흔한 경우에는 docstring 대로 '두 번 연속 둘러봐도 없으면 끝'과 같습니다. 처음부터 물체가 없을 때만 한 바퀴로 끝납니다.

#### A47. Claude 비동기 질문(pool.submit) 잔재: executor 는 만들지만 submit 이 없어 fut 가 항상 None

- 위치: robot/run_wrist_task.py:201 `pool / fut / late_result / TASK2_LATE_WAIT_S / ThreadPoolExecutor`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 34 `from concurrent.futures import ThreadPoolExecutor`, 201 `pool = ThreadPoolExecutor(max_workers=2) if cls_api is not None else None`. 파일 안에서 `pool` 이 나오는 곳은 201 한 곳이고 submit 은 없음. 364 `yolo_cls, api, fut = cls, None, None` 뒤로 fut 에 다른 값을 넣는 곳이 없어서 456 `if fut is not None and fut.done()` 과 481 `if fut is not None` 은 항상 거짓임. 따라서 late_result(204-209), TASK2_LATE_WAIT_S(73), 457-459, 482-490 은 실행되지 않음. `git log -S "pool.submit"`: 73b8474 에서 `fut = pool.submit(cls_api, img.copy(), box)` 를 넣었고, 8d739c9 에서 그 줄만 지움(확신도 0.93 이상이면 Claude 를 아예 부르지 않게 바뀜). 481 주석 '확신도가 높아 기다리지 않고 잡은 물체: 그 사이 온 Claude 답으로 칸을 정함'은 지금 동작(370-372)과 반대임.
- 실행 영향: --task2 실행마다 executor 객체만 생기고(스레드는 submit 할 때 만들어지므로 실제로는 생기지 않음) 분기는 모두 건너뜀. Task 1 은 pool=None. 지워도 동작이 같음.
- 제안: ThreadPoolExecutor import, pool, late_result, TASK2_LATE_WAIT_S, fut 변수, 456-459 블록, 481-490 블록을 모두 삭제.

#### A48. Task 2 의 'Claude 에 잡는 동안 물어 두기' 병렬 코드가 통째로 죽어 있음 (claude_cls 사용처)

- 위치: robot/run_wrist_task.py:201 `pool / fut / late_result / known / TASK2_LATE_WAIT_S`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: run_wrist_task.py:201 에서 `pool = ThreadPoolExecutor(max_workers=2)` 를 만들지만, 파일 전체를 grep 하면 `submit` 이 한 번도 나오지 않음. `fut` 는 364줄 `yolo_cls, api, fut = cls, None, None` 에서만 값이 들어가고 다른 대입이 없어서 항상 None. 그래서 456~459줄(`if fut is not None and fut.done()` → known.append), 481~490줄(`if fut is not None:` → late_result(fut, TASK2_LATE_WAIT_S)), late_result 함수(204~209), known 목록(202, 495줄의 필터만 있고 읽는 곳 없음), 상수 TASK2_LATE_WAIT_S(73), import ThreadPoolExecutor(34)가 모두 실행되지 않음. `git log -S 'pool.submit'` 결과 73b8474 에서 추가했고 8d739c9('자리별 답 재사용 삭제, 0.93 미만이면 매번 Claude')에서 submit 을 지웠는데 나머지가 남은 것. 481줄 주석 '확신도가 높아 기다리지 않고 잡은 물체: 그 사이 온 Claude 답으로 칸을 정함'도 지금 동작(0.93 이상이면 아예 묻지 않음, 370~372줄)과 다름. 담당 파일 밖이지만 claude_cls.ClaudeClassifier 를 부르는 유일한 최종 경로라 함께 보고함.
- 실행 영향: Task 2(--task2)에서 pool 객체만 만들어지고(스레드는 submit 전에는 안 생김) 나머지 분기는 지나가지 않음. 지워도 Task 1·Task 2 동작은 같음.
- 제안: pool, ThreadPoolExecutor import, late_result, known, TASK2_LATE_WAIT_S, 그리고 fut 를 보는 두 분기(456~459, 481~490)와 495줄을 지우고, 364줄은 `yolo_cls, api = cls, None` 으로 줄이기. 파일 맨 위 설명(14~17줄)에 'YOLO 확신도 0.93 이상이면 Claude 에 묻지 않음'을 적어 두기.

#### A49. Task 2에서 '잡는 동안 Claude에 묻기'용 비동기 코드가 통째로 죽어 있음

- 위치: robot/run_wrist_task.py:201 `pool, late_result, known, fut, TASK2_LATE_WAIT_S, ThreadPoolExecutor`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: fut는 364행에서 None으로만 정해지고, 저장소 어디에도 pool.submit이 없음(git grep 'pool.submit' 결과 0건). git log -S 'pool.submit'으로 찾아보면 8d739c9 커밋이 'fut = pool.submit(cls_api, img.copy(), box)'와 known 재사용을 지웠고, 둘레 코드만 남음. 그래서 456-459행(못 잡았을 때 known에 넣기), 481-490행(늦은 답으로 칸 정하기)은 실행되지 않음. 495행은 늘 빈 목록을 다시 거르는 일만 함. 34행 import, 73행 TASK2_LATE_WAIT_S, 201-209행 pool·late_result도 쓰이지 않음. 481행 주석('확신도가 높아 기다리지 않고 잡은 물체: 그 사이 온 Claude 답으로')은 370-372행(0.93 이상이면 아예 묻지 않음)과 맞지 않음
- 실행 영향: Task 1에서는 cls_api가 None이라 pool도 None. Task 2에서는 ThreadPoolExecutor 객체만 만들어지고 submit이 없어 스레드도 생기지 않음. 지워도 동작은 같음
- 제안: ThreadPoolExecutor import, TASK2_LATE_WAIT_S, pool, known, late_result, fut와 456-459·481-490·495행을 지움. 비동기를 되살려도 이득은 작음: 종류가 잡는 계획을 바꾸므로(383-386행) 잡기 전에 답이 있어야 함. 겹칠 수 있는 구간은 가운데 맞추기 이동(0.6~1.3초)뿐이고, 그러면 180230처럼 다른 물체에 답이 붙을 위험이 있음

#### A50. 본 코드 폴더(dofbot_task2)가 '복구용' 폴더(~/choi/dofbot)에 git worktree 와 models 링크로 묶여 있어, README 의 '같은 내용·복사' 설명과 다름

- 위치: robot/run_wrist_task.py:201 `DEFAULT_MODEL`
- 심각도: 중간 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: README.md:9,19 는 '~/choi/dofbot_task2 = robot/', README.md:14 는 'cp -r ../train/ncnn_wrist_seg_v5d_c4_rb models/' 로 모델을 복사한다고 적습니다. 실제 파이 상태는 기록상 다릅니다. report_material.md:562 는 'dofbot_task2 (git worktree, 브랜치 feat/task2 … 모델 폴더는 링크)', build_full.js:335 는 'models는 폴더 1을 가리키는 링크', pi_compat_v5d_c4_rb.md §2 는 '우리 모델은 파이 ~/choi/dofbot/models/ncnn_wrist_seg_v5d_c4_rb/ 에 넣었다'고 적었습니다. 그러면 DEFAULT_MODEL(run_wrist_task.py:61)이 가리키는 dofbot_task2/models 는 ~/choi/dofbot 아래를 따라가고, worktree 의 .git 도 ~/choi/dofbot/.git 에 있습니다. tools 가 ~/choi/dofbot 을 쓰는 문제(stop_robot.py:92 등)는 이미 보고됐고, 이 항목은 모델·git 이 묶여 있다는 새 근거입니다.
- 실행 영향: 지금은 Task 1·2 모두 정상입니다. 그러나 '복구용'으로 보고 ~/choi/dofbot 을 지우거나 옮기면, dofbot_task2 는 run_wrist_task.py:178 에서 '모델이 없음'으로 바로 멈추고 git 도 쓸 수 없게 됩니다.
- 제안: 파이에서 dofbot_task2/models 를 링크가 아닌 실제 복사본으로 바꾸고(README.md:14 대로), dofbot_task2 를 독립된 clone 으로 바꾸거나 README·메모에 '~/choi/dofbot 을 지우면 안 됨'을 적습니다. ssh 로 확인하지 못했으므로 먼저 파이에서 ls -l models, cat .git 으로 확인합니다.
- 검증 보정: 기록상 근거는 있습니다. report_material.md:562 에 '~/choi/dofbot_task2 (git worktree, 브랜치 feat/task2, 모델 폴더는 링크)', build_full.js:335 에 'models는 폴더 1을 가리키는 링크', pi_compat_v5d_c4_rb.md:18 에 '파이 ~/choi/dofbot/models/ncnn_wrist_seg_v5d_c4_rb/ 에 넣었다'고 적혀 있습니다. '폴더 1'은 report_material.md:562 의 'Task 1 폴더 ~/choi/dofbot' 으로 읽는 것이 자연스럽습니다. 링크가 끊기면 run_wrist_task.py:178-179 에서 SystemExit('모델이 없음') 으로 멈추는 것도 맞습니다. 하지만 바로잡을 점이 있습니다. 모두 12/13 기록이고 파이에서 확인하지 않았습니다. 12/15 robot/ 재편과 main 병합 뒤에도 파이 상태가 같은지는 모릅니다. 후보가 적은 줄 번호 201 은 ThreadPoolExecutor 줄이고, DEFAULT_MODEL 은 run_wrist_task.py:61 입니다. README.md:14 의 cp 명령은 새로 설치할 때의 안내일 뿐, 지금 파이 상태를 적은 문장이 아닙니다. 그래서 'README 와 다름'은 README.md:9,19 의 '같은 구성' 정도에만 해당합니다. 사용자 요청 범위(안 쓰는 코드, 잔재, 최적화) 밖의 운영 주의사항입니다.

#### A51. known(자리별 Claude 답 재사용) 목록: 넣는 곳은 죽은 분기뿐이고 읽는 곳이 없음

- 위치: robot/run_wrist_task.py:202 `known`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 202 `known = []` 의 주석은 '같은 물체를 다시 시도할 때 다시 묻지 않음'. 값을 넣는 곳은 459(fut 가 None 이 아닐 때만 실행되는 죽은 분기) 하나이고, 495 는 거르기만 함. 읽어서 쓰는 곳은 없음. 8d739c9 에서 `next(((lab, ...) for q, lab in known if math.dist(q, xy) < SAME_SPOT_CM), ...)` 가 지워졌고, 369 주석에도 '자리별로 받은 답을 다시 쓰던 것은 뺌 (180230: 우유팩의 답 paper 가 같은 자리에 온 비닐봉지에 붙어 종이 칸으로 감)'이라고 적혀 있음.
- 실행 영향: 495 가 물체를 놓을 때마다 빈 목록을 거르기만 함. 영향 없음. 지워도 동작이 같음.
- 제안: 202, 459, 495 줄을 삭제(위 fut 정리와 함께).

#### A52. 끝날 때 같은 14칸을 두 바퀴 돎: 실행마다 약 9초 중복

- 위치: robot/run_wrist_task.py:269 `run (scan_view 초기화 후 한 바퀴 더)`
- 심각도: 중간 · 분류: 성능 · 판정: 확인
- 근거: run_wrist_task.py:266-273: found가 None이고 scan_view가 있으면 scan_view=None으로 바꾸고 continue해서 scan_cycle(None)을 한 바퀴 더 돎. scan_cycle(start)(auto_grasp.py:1333-1341)는 path[i:]+path[:i]이므로 첫 바퀴도 같은 14칸 전체임. 274행 주석도 'ㄹ 한 바퀴가 판 대부분을 두 번씩 봄 → 한 바퀴에 없으면 끝'이라고 적혀 있음. 실측: report_material.md:510 '마지막 두 바퀴 각 14칸 8.9·9.1초'(run_20261213_163945, 전체 114초) → 그중 한 바퀴(약 9초, 실행 시간의 약 8%)는 덮는 범위가 겹침. 이 동작은 사용자 지시임(report_material.md:452, 457 '왼쪽 위부터 ㄹ 모양으로 하고 기본자세로')
- 실행 영향: Task 1·2의 모든 실행 끝에서 지나감. 건너뛴 물체가 남아 있으면(276-283행) 한 바퀴씩 더 돎
- 제안: 사용자와 정할 일. 확인 바퀴를 없애거나, 마지막 바퀴만 왼쪽 위부터 돌게 순서를 바꾸는 방안이 있음. 유지한다면 아래 '둘러보기 직렬 처리' 개선으로 바퀴당 시간을 줄이는 편이 안전함

#### A53. ag.AVOID_WRIST·s['wrist_fail']: 값을 쓰기만 하고 읽는 곳이 없음 ('실패한 손목 각도 피하기'가 동작하지 않음)

- 위치: robot/run_wrist_task.py:331 `AVOID_WRIST / wrist_fail`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: run_wrist_task.py:331 `ag.AVOID_WRIST = s.get('wrist_fail') if s else None`, :471 `s['wrist_fail'] = plan['wrist']`. `grep -rn "AVOID_WRIST\|wrist_fail" --include=*.py .` 결과: auto_grasp.py:682 에는 정의(`AVOID_WRIST = None`)만 있고, 그 밖에는 run_wrist_task.py:331·471 과 report/final_report_src/clean_fig3.py:18, fig_cup_replay_mac.py:18 의 `ag.AVOID_WRIST = None` 대입뿐이라 읽는 곳이 하나도 없음. getattr 나 문자열로 부르는 곳도 없음. `git log -S AVOID_WRIST` 로 보면 eaf3dbf 에서 plan_grasp 가 읽도록 넣었고(`retry = AVOID_WRIST is not None and wrist_diff(...)`), 9aaca57 에서 box_plan 을 도입하면서 이 읽는 줄과 chord_dirs 호출이 삭제됨. 그래서 unref.txt 의 AVOID_DEG·CHORD_FIT_CM·CHORD_KEEP_CM·BOX_RATIO·BIG_OVER_CM·BOX_H·chord_dirs·wrist_diff 도 같은 이유로 함께 죽은 코드가 됨.
- 실행 영향: Task 1·2 모두 라운드마다 331 을 실행하고, 못 잡으면 471 도 실행함. 하지만 plan_grasp 가 이 값을 읽지 않아 계획은 그대로임. 지워도 동작이 같음. 331 주석 'Task 2: 이 자리에서 실패한 손목 각도는 피함'은 사실과 다름.
- 제안: 331·471 줄을 지우고 auto_grasp.py 의 AVOID_WRIST(682), 684~689 상수, chord_dirs·wrist_diff, report 스크립트 두 곳의 대입도 함께 정리. 실패한 손목 각도를 피하는 기능이 다시 필요하면 box_plan 에 인자로 넘기도록 새로 구현.

#### A54. '실패한 손목 각도 피하기'는 매 라운드 값만 넣고 아무 데서도 읽지 않음 (box_mid도 늘 False)

- 위치: robot/run_wrist_task.py:331 `AVOID_WRIST, wrist_fail, box_mid`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: git grep -n AVOID_WRIST robot/ 결과는 auto_grasp.py:682(정의)와 run_wrist_task.py:331(대입)뿐이고, plan_grasp에서 읽는 곳이 없음. 9aaca57(box_plan 도입) 커밋 diff에서 'retry = AVOID_WRIST is not None and wrist_diff(...)', chord_dirs 호출, 'box_mid = True'가 지워짐. 그래서 run_wrist_task.py:471 s['wrist_fail']=plan['wrist']는 이 대입에만 쓰이고, auto_grasp.py:1054의 box_mid는 False로만 정해져 1195행 'mid': bool(mid or box_mid)는 mid와 같음. 331행 주석 'Task 2: 이 자리에서 실패한 손목 각도는 피함', 682행 주석, 689행 BOX_H 주석('다시 계산 (recheck)'), report_material.md:606 설명은 지금 코드와 다름. 따라서 box_plan으로 계획한 물체(mid=False)는 recheck도 일어나지 않음
- 실행 영향: Task 1·2에서 라운드마다 ag.AVOID_WRIST를 정하지만 계획에 영향이 없음. 지워도 동작은 같음
- 제안: 331행 대입, 682행 AVOID_WRIST, 471행 wrist_fail, box_mid를 지우고 unref.txt의 chord_dirs·wrist_diff·CHORD_*·AVOID_DEG·BOX_RATIO·BIG_OVER_CM·BOX_H도 같이 정리함. 기능이 필요하면 box_plan 안에 다시 넣음. 보고서 문장도 확인할 것

#### A55. Task 2 에서 Claude 가 종류를 바꿔 다시 계획하면 '옆 물체 있어도 시도' 처리가 빠질 수 있음

- 위치: robot/run_wrist_task.py:386 `forced (Task 2 재계획)`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: 359-363 은 옆 물체 때문에 skip 된 계획을 force=True 로 다시 만듦. 그런데 그 뒤 364-386 에서 Claude 가 다른 종류를 답하면 `plan_grasp(obj, base, tbl, h_hint, forced, others, rot=rot)` 로 앞 계획 기준의 forced 를 그대로 넘김. 앞 계획이 skip 이 아니었으면 forced=False 이고, 새 종류 계획이 옆 물체 때문에 skip(auto_grasp.py:1180 `... and not force`)이면 402 에서 '잡지 않음'이 되고 spots.fail(MAX_TRY) 로 뒤로 미뤄짐. 종류에 따라 잡는 점과 닫는 방향이 달라지므로(비닐은 box_plan 을 안 씀 1059, 플라스틱은 tall) 옆 여유도 달라질 수 있음. 363 에서 붙인 노트도 새 계획에서는 사라짐.
- 실행 영향: --task2 에서 YOLO 확신도 0.93 미만, Claude 답이 YOLO 와 다름, 새 계획만 옆 물체 때문에 skip 인 경우에만 생김(드묾). 이때 사용자 정책('모두 잡아야 돼', 359 주석)과 달리 그 라운드를 건너뜀.
- 제안: 359-363 의 강제 재계획을 Claude 블록 뒤로 옮기거나, 386 에서 다시 계획한 뒤 `plan['skip'] and plan['mode'] is not None` 이면 force=True 로 한 번 더 계획.

#### A56. recheck(닿은 높이로 다시 계획)가 box_plan 도입 뒤로 새 계획을 돌려줄 수 없음 (간접적으로 죽은 코드)

- 위치: robot/run_wrist_task.py:414 `recheck / replan / RECHECK_DH / RECHECK_DR`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: recheck(414-424)는 plan['mid'] 가 참이고 다시 계산한 r 이 1.0cm 넘게 달라야 p2 를 돌려줌. 그런데 plan_grasp 는 BOX_WRIST=True(auto_grasp.py:680) 때문에 세운 병·화면 아래 조각이 아니면 r 을 box_plan 결과(1062, 호출 인자는 mask, base, jv, grip_gap, tall 뿐이고 높이 없음)나 윤곽의 판 위 가운데 r_v(1074-1083, 높이는 DEFAULT_H 고정)로 덮어씀. 그래서 h_hint(=hc)가 r 에 들어가지 않음. 세운 병은 grasp_side(426-429)로 가서 recheck 를 쓰지 않고, 조각은 mid=False(1046). box_mid 는 1054 에서 False 로만 정해지고 True 로 바꾸는 줄이 없음(9aaca57 에서 `h, h_assumed, box_mid = hb, not h_hint > 0, True` 삭제). 합성 윤곽 27개(종이·플라스틱·비닐 × 긴·둥근 모양)로 recheck 를 그대로 흉내 내 hc 2~8cm 를 넣어 봄. mid=True 인 9개를 포함해도 자리를 옮기는 경우는 0이었음(/private/tmp/claude-501/s/750809471502/scratchpad/audit/rwt_recheck.py).
- 실행 영향: grasp() 는 물체에 닿을 때 recheck 를 부름(grasp.py:394). mid=True(긴 비닐 등)면 plan_grasp 를 한 번 더 계산하지만(맥에서 약 1ms) 결과는 항상 None 임. replan 은 늘 빈 목록이라 445-447 과 rec['plan2'] 는 실행되지 않음. 지워도 동작이 같음.
- 제안: recheck 함수, replan, RECHECK_DH/RECHECK_DR, grasp() 호출의 recheck= 인자를 지우고 docstring 27줄과 auto_grasp.py:106 주석도 고침. 높이로 다시 계획하는 기능이 필요하면 box_plan 이 높이를 받도록 바꾼 뒤 되살림.

#### A57. 실패 뒤 잰 높이(h_hint)가 다음 계획에 영향이 없는데 '다음엔 높은/납작한 물체로 보고 거리 계산'이라고 출력함

- 위치: robot/run_wrist_task.py:463 `h_hint (Spots)`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: Spots 의 'h_hint'(147, 163, 167-168), 330 `h_hint = s['h_hint']` 를 choose_plan·plan_grasp 에 넘김. 463-470 에서 hh 를 정하고 '다음엔 높은 물체로 보고 거리 계산' 또는 '다음엔 납작한 물체로 보고 거리 계산'을 출력. plan_grasp 안에서 h(=h_hint)는 794-801(긴 물체 끝에서 안쪽)과 979-998(로봇 쪽으로 당기기) 계산에만 쓰이고, 그 r 은 1055-1084 에서 덮어씀. box_plan 경로는 h=0.0 으로 다시 둠(1071). 합성 윤곽 27개에 h_hint 를 0.5, 2, 4, 6 으로 넣어 봐도 r·손목·1번 각도가 바뀐 경우는 0(rwt_recheck.py 의 h_hint_changes=0). 같은 스크립트에서 rot 는 2개 경우에서 계획을 바꿔, rot 기능은 아직 살아 있음.
- 실행 영향: 최종 실행에서 못 잡을 때마다 463-470 이 실행되고 위 문구가 출력되지만 다음 계획은 같음. 실행 기록을 보고 '높이를 반영했다'고 오해하게 함. 지워도 로봇 동작은 같음.
- 제안: Spots 의 h_hint 와 463-470 블록, 330 의 h_hint 전달을 지움. 닿은 높이는 rec['grasp'] 에 이미 남으니 기록용으로는 충분함. 높이 반영이 필요하면 box_plan 이 높이를 받도록 바꿈.

#### A58. --claude(Claude 가 검출까지 하는 12/11~12 방식)가 최종 코드에 남아 있음

- 위치: robot/run_wrist_task.py:537 `--claude / ClaudeDetector`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 175-187, 211, 537 의 args.claude 분기. ClaudeDetector(auto_grasp.py:293-348)는 사진을 results/claude_req 에 쓰고, 대화 중인 Claude Code 세션이 req_NNN.json 답을 써 줄 때까지 최대 900초 기다림. 이 경로만을 위해 남은 코드: find_and_center 1376·1392-1393(prefill, early 끔), check_held 1544 의 else 쪽 hold_iou(1250)와 규칙 검출 detect_objects. records/field_test_20261212_claude.md:76-80 에 '잡힘 확인이 반투명·흰 물체를 놓침'이 '아직 안 함'으로 기록되어 있고, report/report_material.md:99 에는 '사람이 대화창을 지켜야 하고 느려서 명령 한 줄 실행에 못 씀 → YOLO 검출 + Claude 분류로 나눔'이라고 적혀 있음. 또 ClaudeDetector.__call__ 은 pre 항목을 pop 하므로, 322·301·merge_far_view 에서 find_objects 캐시가 빗나가면 같은 사진도 Claude 요청이 새로 나감.
- 실행 영향: 최종 실행(인자 없음 / --task2)에서는 args.claude=False 라 지나가지 않음. 지워도 Task 1·2 동작은 같음.
- 제안: --claude 인자, ClaudeDetector, find_and_center 의 prefill 분기, check_held 의 hold_iou 분기를 삭제. 기록이 필요하면 별도 레거시 파일로 옮김.
- 검증 보정: --claude 가 최종 실행(인자 없음 / --task2)에서 닿지 않고, 지워도 Task 1·2 동작이 같다는 것은 맞습니다. prefill 분기(auto_grasp.py:1376, 1392-1393)도 prefill 메서드를 가진 ClaudeDetector 일 때만 실행됩니다. 캐시가 빗나가면 Claude 요청이 새로 나간다는 지적도 맞습니다. __call__ 이 pre 를 pop 하기 때문입니다. 하지만 'check_held 의 hold_iou 분기와 규칙 검출 detect_objects 는 이 경로만을 위해 남았다'는 말은 틀립니다. auto_grasp.py 자체 CLI 는 --model 없이 실행하면 DETECTOR 가 None 이고, run() 1602 → check_held → 1556 hold_iou 로 이 분기를 씁니다. detect_objects 는 find_objects 의 규칙 방식 대체 경로(461), capture_dataset.py:98, run_task.py:196, train/label/compare_rule_yolo.py:112 에서도 씁니다. 또 tools/compare_models.py:22 가 ClaudeDetector 가 남긴 results/claude_req 답 파일을 읽습니다. 클래스를 지워도 이 도구는 깨지지 않지만, 쓰이는 기록 데이터가 있습니다.
- 2차 검증 보정: 핵심 주장은 맞습니다. --claude 와 ClaudeDetector 는 최종 실행(인자 없음 / --task2)에서 지나가지 않고, ClaudeDetector 를 만드는 곳도 run_wrist_task.py:185 하나입니다. find_and_center 의 prefill 분기(1376, 1392-1393)도 ClaudeDetector 에만 있는 prefill 속성을 기준으로 하므로 --claude 전용이 맞습니다. 하지만 증거의 '이 경로만을 위해 남은 코드: check_held 의 hold_iou 와 규칙 검출 detect_objects' 부분은 틀립니다. check_held 의 else 쪽(1556 hold_iou)은 auto_grasp.py 자체 CLI 가 --model 없이 돌 때(DETECTOR=None, 1602 check_held 호출)도 씁니다. detect_objects 는 find_objects(461)가 DETECTOR=None 일 때 쓰고, train/label/offline_plan.py:60-61('rule' 비교), run_task.py:196, capture_dataset.py:99 도 부릅니다.

#### A59. --force-cls 옵션은 이제 노트 문구만 바꾸고 동작에는 영향이 없음

- 위치: robot/run_wrist_task.py:543 `--force-cls / force_cls`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: force_cls 는 196 에서 만들어 363 의 노트 문구(`'--force-cls ' + cls if cls in force_cls else '다시 시도'`)에만 쓰임. 6bab354 에서 359 조건 `(cls in force_cls or retry)` 가 빠져, 옆 물체 때문에 건너뛰면 항상 force=True 로 다시 계획함. 폭 때문에 건너뛰는 규칙도 plan_grasp 1174-1177 에서 노트만 남기고 없어짐. 그래서 docstring 10줄 '구겨진 종이는 그리퍼보다 넓게 재져도 눌러 잡기 시도', help 543줄 '처음부터 잡기 시도', README.md:336 모두 옛 설명임. 원래는 12/11 best.pt(윤곽 없는 검출 모델) 시절 폭 오측정을 우회하던 옵션(records/status_and_plan_20261211.md:56, 127).
- 실행 영향: 최종 실행 명령에는 쓰지 않음. 옵션을 줘도 계획·동작은 같고 노트 한 줄만 바뀜.
- 제안: --force-cls 와 force_cls 를 지우고 363 노트를 '다시 시도: 옆 물체와 가까워도 시도'로 고정. docstring 10줄과 README:336 도 정리.

#### A60. 판 높이 표는 24cm 까지인데, 12/13 오후부터 31cm 까지 잡게 바뀌어 24cm 넘는 곳은 끝값(-0.88)으로 고정됨

- 위치: robot/table_floor.json:2 `table_floor, _floor`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: table_floor.json 의 r 은 [9, 11, 16, 21.3, 24]이고 24 는 '기울기로 늘린 값'입니다(note). 마지막 수정은 0c419d7(12-13 13:23)입니다. 그 뒤 6bab354(12-13 16:17)에서 판 밖 기준을 R_KEEP_MAX=31.0 으로 넓혔습니다(auto_grasp.py:147). 그 결과 실제로 24.5cm(주스팩, report_material.md:464), 27.7cm(요구르트병, :472), 27.8cm(종이, :386)에서도 잡았습니다. grasp.table_floor 는 '표 범위 밖은 끝값'(grasp.py:133-151)이고, box_plan._floor 도 np.interp 라 끝값을 그대로 씁니다(box_plan.py:46-52, 카메라 광선과 판이 만나는 계산 :76). 측정값은 거리가 멀수록 높아집니다(21.3→24 에서 0.089cm/cm). 이 기울기로 늘리면 27.7cm 의 판은 약 -0.55 인데 코드는 -0.88 로 봅니다. 차이 약 0.33cm 는 grip_min = tf + … + clr 계산(grasp.py:340)의 GRIP_CLEAR=0.3(grasp.py:89) 여유와 같은 크기입니다. 12/13 시험에서는 이 정도 차이로 '판 -0.5 에서 끌림, +0.14 에서 정상'이 갈렸습니다(grasp.py:89-90). far_calib 에서도 27cm 만은 판 위 2.5cm 로 따로 다룬 기록이 있습니다(report_material.md:409).
- 실행 영향: Task 1·2 에서 24cm 넘는 물체를 잡을 때마다 지나갑니다. 닫는 높이가 계산보다 최대 약 0.3~0.6cm(24~31cm) 낮아져, 손끝이 판에 끌리는 쪽으로 치우칠 수 있습니다. 실제 판 높이를 재지 않았으므로 정확한 방향과 크기는 추정입니다.
- 제안: 24~30cm 에서 2~3곳을 자로 더 재서 table_floor.json 에 넣습니다. 재기 전에는 grasp.table_floor·box_plan._floor 가 끝 구간 기울기로 늘려 쓰게 하거나, 최소한 표 범위 밖이면 로그를 남깁니다.
- 검증 보정: 메커니즘은 맞습니다. table_floor.json 의 r 은 [9,11,16,21.3,24] 이고, note 에 따르면 9·24 는 기울기로 늘린 값입니다. grasp.table_floor(grasp.py:133-151)와 box_plan._floor(np.interp, box_plan.py:46-52)는 표 범위 밖에서 끝값 -0.88 을 그대로 씁니다. R_KEEP_MAX=31.0(auto_grasp.py:147)은 6bab354(12-13 16:17)에서 들어왔고, 표의 마지막 수정은 0c419d7(13:23)입니다. grip_min(grasp.py:340)이 reach floor 보다 크면 floor 로 쓰입니다(:349-351, :410-412). 그런데 스텁으로 grasp 를 import 해 계산해 보니 영향 범위가 주장보다 좁습니다. lowest_reach 는 r=25 에서 -1.5, 26 에서 -0.5, 27 에서 +1.0, 27.7 에서 +2.0 이고, 28 이상에서는 None(닿지 않음)입니다. 따라서 '24~31cm 에서 최대 0.6cm'는 성립하지 않습니다. 실제로 영향을 받는 곳은 24~27.7cm 이고 차이는 최대 약 0.33cm 입니다(21.3→24 기울기 0.089 로 늘렸을 때). 그 밖에도 짚을 점이 있습니다. 실측은 21.3 까지뿐이라 24 자체도 추정값이고, 판이 그 기울기대로 올라간다는 근거는 없습니다. report_material.md:409 의 '27cm 는 2.5cm'는 판 높이가 아니라 팔이 닿는 한계 때문입니다(lowest_reach(27)=+1.0). 24.5·27.7·27.8cm 잡기는 모두 성공했으므로, 끌림이 실제로 관찰된 적은 없습니다. 분류도 legacy_remnant 가 아니라 측정 범위가 모자란 데이터 문제입니다.

#### A61. 순수 계산 모듈 arm_ik 가 LIMITS 하나 때문에 카메라·웹 도구 capture_sweep 을 import 한다

- 위치: robot/arm_ik.py:16 `LIMITS import`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: arm_ik.py:16 `from capture_sweep import LIMITS`. capture_sweep.py:32-46 은 모듈을 불러올 때 cv2, numpy, http.server, threading, select 등을 함께 import 한다. arm_ik 를 import 하는 곳은 grasp, place, box_plan(→ report/final_report_src/clean_fig3.py, fig_cup_replay_mac.py), tools/stop_robot.py 이다. train/label/compare_rule_yolo.py:32 주석도 'auto_grasp가 grasp(→ arm_ik → capture_sweep → 시리얼)를 import 하므로 가짜 모듈로 막음' 이라고 이 의존 때문에 우회한 사실을 적어 두었다.
- 실행 영향: 파이의 최종 실행은 어차피 cv2 를 불러오므로 시간 영향은 거의 없다. 동작은 같다.
- 제안: LIMITS 를 작은 설정 모듈(예: limits.py)로 옮기고 capture_sweep 과 arm_ik 가 모두 그것을 import 하게 한다.
- 검증 보정: arm_ik.py:16 이 LIMITS 하나 때문에 capture_sweep 을 import 하고, capture_sweep 이 cv2·numpy·http.server 등을 불러오는 것은 맞음. -X importtime 으로 재 보면 arm_ik import 에 약 53ms 가 걸리고 대부분이 cv2 임. 하지만 근거 일부가 부정확함. (1) capture_sweep 은 import 할 때 시리얼을 건드리지 않음. Arm_Lib 는 Arm 생성자 안(106-108)에서만 불러옴. (2) grasp.py:32 가 `from capture_sweep import Arm` 으로 직접 import 하고 auto_grasp·place·run_wrist_task 가 모두 grasp 를 거치므로, arm_ik 만 떼어도 최종 경로나 report 스크립트의 import 사슬에서 capture_sweep 이 빠지지 않음. 이득을 보는 것은 arm_ik 와 box_plan 만 따로 쓰는 경우뿐임. (3) compare_rule_yolo.py:32-33 의 우회는 grasp 를 가짜 모듈로 바꾼 것이고 arm_ik 의존 때문이 아님. 게다가 SimpleNamespace(plan_descent=None) 에는 ROLL_DZ_MAX·side_reachable 이 없어서 auto_grasp.py:40 의 from-import 가 지금은 ImportError 로 깨질 것으로 보임.

#### A62. descent_plan 기본값 dz_max=0.6·gap_cm=6.0 은 옛 값이고 최종 경로에서는 늘 덮어쓴다

- 위치: robot/arm_ik.py:112 `descent_plan 기본값`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: arm_ik.py:112 `def descent_plan(r, tops, z_min, wrist=90, gap_cm=6.0, max_vertical_tilt=8, max_tilt=45, dz_max=0.6)`. 0.6 은 README:102 에 적힌 12/11 이전 허용치이다(지금은 TILT_DZ_MAX 1.5, ROLL_DZ_MAX 3.0, LAST_DZ_MAX). 저장소에서 descent_plan 을 직접 부르는 곳은 grasp.py:276(dz_max 를 늘 넘김)과 sim/check_mujoco.py:154(dz_max 를 넘기지 않아 0.6 이 되지만, 이 파일은 원래 컴파일이 안 됨)이다. run_task.py:31 은 `# noqa: F401` 로 import 만 한다. gap_cm 6.0 은 grasp.GAP_CM 과 같은 값을 따로 적어 둔 것이다. max_vertical_tilt·max_tilt·lowest_reach 의 step 은 아무도 바꿔 넘기지 않는다.
- 실행 영향: 최종 실행에서는 grasp.plan_descent 가 값을 모두 넘기므로 기본값을 쓰지 않는다. 바꿔도 동작은 같다.
- 제안: dz_max 와 gap_cm 을 기본값 없는 필수 인자로 바꾸거나 grasp.TILT_DZ_MAX/GAP_CM 과 맞춘다. run_task.py:31 의 쓰지 않는 import 도 정리한다.

#### A63. arm_ik.py CLI 는 인자가 없으면 IndexError 가 나고, 'fk' 가 아닌 모든 입력을 ik 로 처리한다

- 위치: robot/arm_ik.py:148 `__main__`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: arm_ik.py:148 `if sys.argv[1] == 'fk':` 는 인자 없이 실행하면 IndexError 를 낸다. else 분기(151)는 'ik' 인지 확인하지 않는다. docstring 10-11 과 README:167,201 이 CLI 사용법을 안내한다.
- 실행 영향: 최종 실행에서 지나가지 않는다(직접 실행할 때만).
- 제안: argparse 로 'fk'/'ik' 하위 명령을 받거나, 인자 개수를 검사해 사용법을 출력한다.

#### A64. BASE_RANGE 는 capture_sweep.LIMITS[1] 을 손으로 베낀 값

- 위치: robot/auto_grasp.py:60 `BASE_RANGE`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: 60 `BASE_RANGE = (30, 150)  # capture_sweep.LIMITS[1]`. capture_sweep.py:65 `1: (30, 150)`. clamp_base 1305 와 check_held 1537 에서 쓰임.
- 실행 영향: 지금은 값이 같아 영향 없음. LIMITS 를 바꾸면 어긋남.
- 제안: `from capture_sweep import LIMITS; BASE_RANGE = LIMITS[1]` 로 바꿈(arm_ik.py:16 도 이미 같은 방식).

#### A65. 3점 거리 표 Y_TO_R 는 calib_y_to_r.json(7점)이 있어 쓰이지 않는 대체값

- 위치: robot/auto_grasp.py:69 `Y_TO_R`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: load_table 172-177 은 파일에 2점 이상 있으면 그것을 씀. robot/calib_y_to_r.json 은 git 에 있고 7점임. Y_TO_R 의 다른 언급은 792 주석('세로는 Y_TO_R 로 원근 반영')뿐이고, 실제 코드는 table 인자를 씀. 주석 66-68 도 11/27 3점 표 설명이고, 모듈 독스트링 8 도 같음.
- 실행 영향: 최종 실행에서 안 쓰임.
- 제안: Y_TO_R 와 3점 표 주석을 삭제하고, 파일이 없으면 에러로 멈추게 함.

#### A66. calib_y_to_r.json 을 한 실행에서 두 번 읽고 두 벌 보관, 없을 때 쓰는 3점 표는 옛 값

- 위치: robot/auto_grasp.py:69 `Y_TO_R / load_table / _TAB`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: run_wrist_task.py:195 `table = load_table()` 로 한 번, auto_grasp.py:454~455(find_objects)·1353~1354(est_r)에서 `_TAB.append(load_table())` 로 또 한 번 읽어 따로 보관. load_table(171~177)은 파일이 없거나 점이 2개 미만이면 Y_TO_R=[(286,20.7),(400,15.0),(458,12.5)](69줄, 11/27 USB·종이상자로 잡은 3점 표)를 씀. calib_y_to_r.json 은 git 에 들어 있고 7점이라 이 대체값은 최종 실행에서 안 쓰임.
- 실행 영향: 읽기는 실행당 두 번뿐이라 시간 영향 없음. Y_TO_R 은 지나가지 않음.
- 제안: load_table 결과를 모듈 안에서 한 번만 캐시해 run_wrist_task 도 그걸 쓰게 하고, Y_TO_R 대체 표는 지우고 파일이 없으면 오류로 멈추기.

#### A67. R_MAX 는 어디서도 쓰이지 않음 (이미 알려진 사항)

- 위치: robot/auto_grasp.py:73 `R_MAX`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep: 정의 73 말고는 records/status_and_plan_20261211.md:257 문서에만 나옴. 주석에도 '참고용. 실제 판단은 grasp.plan_descent'라고 적혀 있음.
- 실행 영향: 영향 없음.
- 제안: 삭제.

#### A68. TABLE_Z=-4.0 은 옛 바닥 값이고, table_at 독스트링 숫자도 지금 table_floor.json 과 다름

- 위치: robot/auto_grasp.py:74 `TABLE_Z`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: table_at(77-82)은 파일이 있으면 grasp.table_floor 값을 씀. table_floor.json 은 r 9/11/16/21.3/24 → z -2.02/-1.90/-1.61/-1.12/-0.88 인데, 독스트링 78 은 '10cm -3.5 ~ 18cm 부터 -2.1'이라고 적음. json note 에 '판을 눌러서 1~1.6cm 낮게 재졌던 예전 탐침값'이라고 나온 값임. 파일이 없을 때 대체값은 -4.0(2~3cm 낮음)인데, box_plan._floor(50)은 같은 파일이 없으면 -1.5 를 씀. 같은 파일을 두 곳에서 따로 읽고 대체값도 서로 다름. 함수 안 `from grasp import table_floor`(80)는 40줄에서 이미 grasp 를 import 하므로 위로 올릴 수 있음.
- 실행 영향: 파일이 있으면 TABLE_Z 는 안 쓰여 지금 동작에는 영향 없음.
- 제안: 독스트링 숫자를 고치고, 대체값을 하나로 통일하거나 파일이 없으면 멈추게 함. table_floor import 를 맨 위로.

#### A69. CLOSE_NORMAL(120)과 MAX_WIDTH_CM 은 최종 계획 값에 영향이 없음

- 위치: robot/auto_grasp.py:85 `CLOSE_NORMAL`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 최종 종류는 paper/vinyl/plastic 뿐임(모델 names + NAME_MAP other→vinyl, claude_cls.LABELS). CLOSE_BY_CLS(88)가 셋 모두를 150 이상으로 올리므로(1167-1169) 120 은 끝까지 남지 않음. MAX_WIDTH_CM(84)은 1174 notes 한 곳에서만 쓰임. 실험: CLOSE_NORMAL=60 → 0개, MAX_WIDTH_CM=0.5 → 0개 달라짐. 반면 CLOSE_NARROW·NARROW_CM 은 plastic 에서 살아 있음(10개·22개 달라짐). 외부: run_task.py:32(초기 코드)가 import 함. README 표도 최종은 '걸림 감지 뒤 명령 = 걸린 각도 + 5~6°'라고 적음.
- 실행 영향: 최종 실행에서 지나가지만 결과에 영향이 없음.
- 제안: close 초기값을 CLOSE_BY_CLS 기준으로 단순화하고 MAX_WIDTH_CM 은 notes 용이라고 밝히거나 삭제. run_task.py 를 남기면 그쪽 import 도 같이 정리.

#### A70. 실제 동작과 맞지 않는 오래된 주석들 (STALL_DEG '기록용', GRIP_GAP TODO, find_objects 독스트링 등)

- 위치: robot/auto_grasp.py:95 `STALL_DEG`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 95 STALL_DEG '(기록용)' → 실제로는 run_wrist_task.py:474 에서 컵 손목 90도 회전(s['rot']) 판단에 씀. 154-156 GRIP_GAP '추정값 → 자로 재서 고칠 것' TODO 가 남아 있음. 254-256 '--model을 주면 물체 고르기는 YOLO' → 최종은 항상 YOLO. 450 find_objects 독스트링 '--model을 주면 YOLO, 아니면 규칙 방식 ... (YOLO 0.75s 절약)' → 최종은 NCNN 109ms(run_wrist_task.py:59). 454 에서 쓰는 _TAB 이 1348 에 정의돼 있어 읽기 어려움. 또 load_table 이 run_wrist_task.py:195 와 _TAB(455, 1354) 두 곳에서 같은 파일을 따로 읽음.
- 실행 영향: 영향 없음(설명과 아주 작은 중복 읽기).
- 제안: 주석을 지금 동작에 맞게 고치고, _TAB 을 find_objects 위로 옮기거나 load_table 결과를 캐시해 한 번만 읽음.

#### A71. 항상 True 인 기능 스위치들의 'False(예전 규칙)' 분기가 남아 있음

- 위치: robot/auto_grasp.py:118 `CUP_CENTER`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 대입하는 곳이 없음(grep). 대상: CUP_CENTER(118: 908·1194), CUP_FAR_EDGE(124: 929), STAND_SIDE(126: 1003), CUP_AXIS_SIDES(607: 861). 실험(71개 물체): CUP_CENTER=False → 19개, STAND_SIDE=False → 2개, CUP_AXIS_SIDES=False → 2개 계획이 달라짐. 즉 True 분기는 살아 있고 False 분기는 안 쓰임. CUP_FAR_EDGE 는 True 분기도 거리만 바꾸므로 False 로 해도 0개 달라짐(위의 '예전 규칙 거리' 항목). 주석 118 'False 면 예전 규칙'.
- 실행 영향: 최종 실행은 True 분기만 지나감. 스위치를 없애고 True 분기만 남겨도 같음.
- 제안: 스위치 상수와 False 분기, '예전 규칙' 문구를 제거.

#### A72. 옛 바닥 한계 NEAR_Y(245)·NEAR_Y_CENTER(215)는 실제로 걸러내지 않고 캐시 키로만 남아 같은 사진을 다시 검출하게 함

- 위치: robot/auto_grasp.py:457 `find_objects (NEAR_Y, NEAR_Y_CENTER, _LAST_FIND)`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 456-457행은 near_y=min(near_y, r_to_y(R_KEEP_MAX(+1)-dr))임. 계산해 보면(/private/tmp/claude-501/s/750809471502/scratchpad/audit/perf/neary.py) 가까운 줄은 245→-88, 215→-119, 먼 줄은 35, 3으로, 상수 245/215가 쓰이는 경우가 없음. 147-149행 주석도 NEAR_Y가 옛 거리표 기준이라고 적음. 지금은 +1cm 표시와 캐시 키 역할만 함. 그런데 near_y가 다르면 _LAST_FIND가 같은 사진이라도 놓쳐 YOLO를 다시 돌림. 가짜 검출기 시험(cache_miss.py)에서 같은 사진 3번 호출에 YOLO가 2번 돌았음. 실제로는 run_wrist_task.py:322가 가운데 맞추기 없이 돌아온 둘러보기 사진(|dx|≤15px, nb==b, auto_grasp.py:1436 반환, 309행 가까운 줄 불일치)을 다시 검출함. 450행 docstring의 'YOLO 0.75s 절약'은 .pt 시절 값이고 NCNN은 약 0.11초
- 실행 영향: Task 1·2에서 위 경우마다 파이 기준 약 145ms가 더 들고, 드묾. 145·150행 주석이 오해를 부름
- 제안: 사진별로 걸러내기 전 YOLO 결과(det(img))를 캐시하고 near_y는 그 뒤에 적용함. NEAR_Y/NEAR_Y_CENTER는 '둘러보기/가운데 맞추기' 표시로 바꾸고 주석과 0.75s 문구를 고침

#### A73. 모듈 수준 nearest 는 최종에서 안 쓰이고, find_and_center 안의 같은 이름 함수에 가려짐

- 위치: robot/auto_grasp.py:532 `nearest`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep: 호출은 1651 run_calib(단독 실행 calib)과 train/label/compare_rule_yolo.py:145 뿐. find_and_center 1408 에 다른 nearest 가 따로 정의되어 있어 1412·1414 는 그쪽을 씀.
- 실행 영향: 최종 실행에서는 지나가지 않음.
- 제안: 단독 calib 를 안 쓰면 삭제. 남기면 이름을 바꿔 가려지지 않게 함.

#### A74. side_clearance 가 화소 단위 파이썬 반복으로 옆 물체를 찾아 느림

- 위치: robot/auto_grasp.py:547 `side_clearance`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 561-567 이중 반복: t 는 0~10cm(2px 간격), k 는 ±band(3px 간격), 양쪽 방향. 매 단계마다 작은 numpy 배열을 새로 만듦. 맥 측정(ag_probe3.py, 옆 물체가 멀어 안 닿는 경우): r 12/15/20cm 에서 호출 1번에 24.1/16.3/9.2ms. plan_grasp 마다 2번(1097·1130) 불리고, plan_grasp 는 라운드당 1~4번 불림(choose_plan, 앞 보기·Claude 종류·force 재계획, 내려가는 도중 recheck). others 가 비어 있으면 550 에서 바로 끝남.
- 실행 영향: 최종 실행에서 옆 물체가 있으면 지나감. 결과를 같게 유지하면서 벡터화할 수 있음.
- 제안: 띠 안의 점들을 numpy 로 한꺼번에 만들어 occ 를 인덱싱하고 첫 hit 의 t 를 구함. 또는 occ 에 거리 변환(distanceTransform)을 쓰거나 띠 영역만 잘라 계산.

#### A75. box_plan 이 손목을 덮어써도 cup_axis(36방향 Python 루프)를 먼저 계산함

- 위치: robot/auto_grasp.py:861 `cup_axis`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 861 에서 둥근 플라스틱마다 cup_axis 를 부르는데, 1062 에서 box_plan 이 손목을 정하면 결과를 버림(squat 이고 w_old ≤ 25 일 때만 씀). 맥 프로파일(pg_prof.py, pg_hhint.py): cup_axis 한 번에 약 7ms, plan_grasp 평균은 약 3ms. 파이 plan_grasp 는 평균 28ms, 최대 79ms(report_material.md:818).
- 실행 영향: 최종 실행에서 플라스틱 계획마다 수 ms~수십 ms 를 씀. YOLO(약 0.75초)와 팔 이동에 비하면 작음.
- 제안: box_plan 을 먼저 계산하고, bp 가 None 이거나 squat 일 때만 cup_axis·컵 규칙을 계산하기.

#### A76. 둥근 플라스틱이면 같은 인자로 near_edge_line 을 두 번 계산함

- 위치: robot/auto_grasp.py:1004 `near_edge_line`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: 859 `edge = near_edge_line(mask, obj['cx'], table)`(둥근 플라스틱)와 1004 `e2 = near_edge_line(mask, obj['cx'], table)`(플라스틱, 화면 아래에 안 닿음)가 같은 인자. 화면 아래에 안 닿는 둥근 플라스틱이면 두 번 다 실행됨. 743 rows_ 와 825 rows 의 mask.sum(axis=1)도 중복.
- 실행 영향: 결과는 같고 시간 낭비만 조금 있음(프로파일에서 계획당 0.03ms 정도).
- 제안: 한 번 구한 값을 다시 쓰기.

#### A77. 'Task 2 (12/13)' 주석과 달리 box_plan 블록은 Task 1 에도 늘 적용됨

- 위치: robot/auto_grasp.py:1047 `BOX_WRIST 블록 주석`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 679 '# ---- Task 2 (12/13): 각진 물체의 손목 방향 ----'과 1047 '# Task 2 (12/13): 모든 물체를 가운데 기준으로 잡음' 주석이 있음. 그러나 plan_grasp 에는 task 구분이 없음(auto_grasp.py 에서 grep task2 → 0건, run_wrist_task 도 BOX_WRIST 를 바꾸지 않음). box_plan.py:1 docstring '종이팩·종이상자 물체 전용'과 달리 1059 에서 비닐을 뺀 모든 종이·플라스틱에 적용됨.
- 실행 영향: 동작 영향 없음. 읽는 사람이 Task 1 은 옛 규칙을 쓴다고 오해할 수 있음.
- 제안: 주석을 'Task 1·2 공통 (12/13 도입)'으로 고치고, box_plan.py docstring 의 '전용'도 고치기.

#### A78. box_mid 는 늘 False 라서 'mid' 계산에 의미가 없음

- 위치: robot/auto_grasp.py:1054 `box_mid`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep -n box_mid 결과 1054 `box_mid = False` 초기화와 1195 `'mid': bool(mid or box_mid)` 뿐이고 True 로 바꾸는 곳이 없음. 8d739c9/9aaca57 에서 방향별 폭 방식이 빠진 뒤 남은 변수.
- 실행 영향: 영향 없음.
- 제안: box_mid 를 지우고 'mid': bool(mid) 로 쓰기.

#### A79. 늘 True 인 전환 플래그 5개 때문에 False 분기는 도달할 수 없음

- 위치: robot/auto_grasp.py:1055 `BOX_WRIST, CUP_AXIS_SIDES, CUP_CENTER, CUP_FAR_EDGE, STAND_SIDE`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: grep 결과 BOX_WRIST(680), CUP_AXIS_SIDES(607), CUP_CENTER(118), CUP_FAR_EDGE(124), STAND_SIDE(126)는 정의 외에 조건문(1055, 861, 908·1194, 929, 1003)에서만 읽힘. `ag.이름 =` 대입이나 getattr 는 저장소 어디에도 없음. 118줄 'False 면 예전 규칙' 주석은 틀림. CUP_CENTER 를 False 로 바꿔도 거리는 1055 BOX_WRIST 블록이 덮어씀.
- 실행 영향: 최종 실행은 늘 True 분기로 감. 플래그를 지우고 True 분기만 남겨도 동작은 같음.
- 제안: 플래그를 지우고 조건을 단순하게 만들기. BOX_WRIST 를 지우면 위 776~998 정리와 같이 하기.

#### A80. plan_grasp 안에서 box_plan 을 두 번 import 하고 촬영 자세(jv)를 두 번 계산함

- 위치: robot/auto_grasp.py:1056 `_bp (import box_plan)`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 1012 와 1056 에 `import box_plan as _bp` 가 있고, 1014 와 1057 에 `FWD if VIEW_DR else OBS` 가 있음. box_plan 은 늘 쓰이는 필수 모듈(1059·1076)이고 함수 안 import 는 부를 때마다 sys.modules 를 찾음.
- 실행 영향: 동작 영향 없음. 비용도 아주 작음.
- 제안: 파일 맨 위에서 import box_plan 을 한 번 하고, jv 는 함수 앞부분에서 한 번만 구하기.

#### A81. 계획 단계의 Python 픽셀 루프는 무겁지만, 실측 대비 고칠 가치는 거의 없음

- 위치: robot/auto_grasp.py:1130 `side_clearance, cup_axis, near_edge_line`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 맥 프로파일(prof_plan.py, 사진 9장·물체 18개): choose_plan 평균 30.9ms 중 side_clearance가 45%(:547-572 이중 Python 루프), cup_axis가 42%(:631-654, np.nonzero 약 7천 번). 1130행 cl2(긴 축 방향 옆 물체)는 1132행 조건(long_obj and not soft and dp['mode'] is None)일 때만 쓰는데 늘 계산함. 플라스틱은 near_edge_line을 859행과 1004행에서 같은 인자로 두 번 계산함. 파이 실측: plan_grasp 평균 28ms, Task 1 '계획' 0.0초(§6-27)
- 실행 영향: Task 1·2의 계획마다 지나가지만 물체 1개 15.2초의 1% 미만임
- 제안: cl2를 조건 안으로 옮기고 near_edge_line 결과를 재사용하는 정도만 권함. 벡터화는 효과가 작아 우선순위가 낮음

#### A82. 비닐 당기기 한계 soft_edge 는 옛 거리 표(y_to_r)인데 비교하는 r 은 실측 카메라 모델 거리

- 위치: robot/auto_grasp.py:1152 `soft_edge`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: soft_edge 는 836(r_bottom = y_to_r)과 962(r_edge = y_to_r)에서 calib_y_to_r.json 표로 구함. 1116-1127·1151-1161 루프는 이 값을 box_plan.pix_to_ground 로 구한 r(1078-1083)과 비교함. scale_cmp.py 비교: 표 13→모델 16.1, 15→17.1, 18→18.6, 21→20.9, 24→24.0cm. box_plan.py:5 docstring 도 '가까운 쪽 거리 표는 실측보다 최대 3.3cm 가까움'이라고 적음.
- 실행 영향: 최종 실행에서 쓰임. 당기기는 팔이 안 닿는 먼 물체(r 가 대략 24cm 넘음)에서만 일어나고 그 거리에서는 두 값이 0.3cm 안으로 같아서 실제 영향은 작음. 가까운 곳에서는 최대 약 3cm 어긋날 수 있음.
- 제안: soft_edge 도 pix_to_ground 로 구한 로봇 쪽 가장자리로 바꿔서 같은 좌표계로 비교하기.

#### A83. '둥근 병이라 3.0cm 까지 허용' 문구가 종이에도, 마지막 수단(5.0cm)일 때도 나옴

- 위치: robot/auto_grasp.py:1164 `plan_grasp notes (dz_max)`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 1163-1164 는 `dz_max and dp['dz'] > 1.5` 이기만 하면 ROLL_DZ_MAX(3.0) 값으로 '둥근 병이라'를 붙임. 그런데 dz_max 는 1113-1114 에서 종이에도 ROLL_DZ_MAX 가 되고, 1150·1158 에서는 LAST_DZ_MAX(5.0)가 됨. 합성 종이 상자 계획 출력에서 '(두 손가락 높이 차 1.8cm, 둥근 병이라 3.0cm 까지 허용)'을 확인함.
- 실행 영향: 동작 영향 없음. 로그 문구만 틀림.
- 제안: 문구에 실제 dz_max 값과 이유(종류)를 넣기.

#### A84. draw_plan 의 grip_deg 대체값은 쓰이지 않는 옛 계획용

- 위치: robot/auto_grasp.py:1236 `draw_plan`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 1236 `plan.get('grip_deg', plan['short_deg'])` 가 있지만 plan_grasp 는 1193 에서 늘 grip_deg 를 넣음. 1223 `if 'box' in obj` 가 False 인 경우는 규칙 기반 detect_objects 물체뿐임(YOLO 물체는 442 에서 box 를 넣음).
- 실행 영향: 동작 영향 없음.
- 제안: plan['grip_deg'] 를 바로 쓰기. 규칙 검출 경로를 지울 때 'box' 검사도 정리하기.

#### A85. hold_iou 는 규칙 기반 detect_objects 를 쓰는 옛 확인 방식이고, --claude 일 때만 닿음

- 위치: robot/auto_grasp.py:1250 `hold_iou`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: hold_iou 는 1256-1257 에서 detect_objects(Lab 색 차이 규칙 검출)를 씀. grep 결과 부르는 곳은 check_held 안 1556 하나뿐이고, 1543 `if isinstance(DETECTOR, YoloDetector)` 가 아닐 때만 실행됨. run_wrist_task.py:185 에서 DETECTOR 는 args.claude 가 아니면 YoloDetector.
- 실행 영향: 최종 Task 1·2(YOLO)에서는 실행되지 않음. --claude(ClaudeDetector)로 실행하면 규칙 검출로 잡힘을 판정함.
- 제안: --claude 경로를 정리할 때 같이 지우거나, 이 경로가 옛 방식이라고 주석에 적기.
- 검증 보정: hold_iou 는 check_held 1556 에서만 불리고, 1544 `isinstance(DETECTOR, YoloDetector)` 가 False 일 때만 실행됨. ClaudeDetector 는 YoloDetector 를 상속하지 않으므로 run_wrist_task --claude 에서 실행된다는 설명은 맞음. 다만 auto_grasp.py 자체 명령줄(main → run → check_held)에서도 --model 없이 실행하면 DETECTOR 가 None 이라 규칙 검출 경로로 실행됨. 그리고 지우면 check_held 1556 이 NameError 를 냄.

#### A86. 사진 한 장마다 카메라 프레임을 5장 읽어 버림(측정 필요)

- 위치: robot/auto_grasp.py:1294 `Robot.frame`
- 심각도: 낮음 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: frame()은 매번 cam.read()를 5번 합니다(1294-1295). open_camera는 CAP_PROP_BUFFERSIZE=1을 설정하고(detect_yolo.py:76), look은 이동 뒤 이미 LOOK_SETTLE_S 0.1초를 기다립니다(1287, 1308). 30fps 기준으로 한 번 읽는 데 최대 약 33ms라, 추가 4장이 최대 약 0.13초입니다. 한 라운드에 둘러보기 최대 14칸, 가운데 맞추기 최대 3~6번, 확인 사진 2장에서 부릅니다. 비교하면 capture_sweep.Camera.fresh는 4장을 읽습니다. 버퍼 1이 V4L2 드라이버에서 실제로 지켜지는지는 확인하지 못했습니다.
- 실행 영향: Task 1·2의 모든 look·frame이 지나가는 경로입니다. 줄이면 라운드마다 최대 1~2초를 아낄 수 있지만, 흔들린 사진이 나올 위험이 있습니다.
- 제안: 파이에서 2~3장으로 줄여 저장 사진이 흔들리는지 확인한 뒤 정합니다. 측정 없이 바꾸지는 않습니다.
- 검증 보정: 사실 부분은 맞습니다. frame은 cam.read()를 5번 하고(1294-1295), open_camera는 CAP_PROP_BUFFERSIZE=1을 설정합니다(detect_yolo.py:76). capture_sweep.Camera.fresh는 4번 읽습니다(capture_sweep.py:171). look은 12/13부터 LOOK_SETTLE_S 0.1초만 기다립니다(1287, 1308). 그런데 '버림 = 낭비'라고 보기는 어렵습니다. 1294 주석대로 이 5번 읽기는 이동 중 흔들린 프레임을 버리는 역할입니다. 버퍼가 실제로 1장이면 뒤쪽 읽기는 새 프레임을 기다리는 시간, 곧 추가 안정 시간이 됩니다. 그래서 읽는 횟수를 줄이면 settle을 줄이는 것과 같아 흔들린 사진이 나올 위험이 그대로 따라옵니다. 또 find_and_center는 early=True라 물체를 찾은 칸에서 멈추므로 보통 14칸을 다 돌지 않습니다. '라운드마다 최대 1~2초'는 물체가 없는 한 바퀴에서만 나오는 상한입니다. V4L2가 버퍼 1장을 실제로 지키는지, 카메라 fps(open_camera는 FPS를 설정하지 않음)는 이 정적 분석으로 확인할 수 없습니다. 측정 전에는 바꾸지 말자는 제안의 결론은 맞습니다.

#### A87. 상수 정의 위치·주석·의미 없는 strip 같은 사소한 정리

- 위치: robot/auto_grasp.py:1308 `LOOK_MS_MIN`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: LOOK_MS_MIN·LOOK_MS_PER_DEG·LOOK_SETTLE_S(1308)는 이를 쓰는 Robot.look(1287)보다 아래에 정의돼 있습니다. _TAB(1348)도 처음 쓰는 find_objects(454-457)보다 약 900줄 아래에 있습니다. 실행 시점에 전역을 찾으므로 동작은 됩니다. 1308 주석의 '예전 go 기본 400ms·15ms/도·0.2초'는 틀린 표현입니다. go 기본값(1276, settle=0.2 1273)은 지금도 run_wrist_task.py:343 등 look이 아닌 이동에 그대로 쓰입니다. view_name(...).strip()(1388, 1390, 1393)은 view_name이 앞뒤 공백을 만들지 않아('먼 줄 1번  45', stub import로 확인) 아무 일도 하지 않습니다. match 안의 nearest(1408)는 모듈 함수 nearest(532, run_calib 1651이 씀)와 이름이 같습니다. frame의 ok(1295)와 run_image의 ok(1640)는 쓰지 않습니다.
- 실행 영향: 동작 영향은 없습니다.
- 제안: 상수를 파일 위 설정 블록(46-166)으로 옮기고, 1308 주석을 'look 전용(일반 go는 400ms·15ms/도·0.2초)'으로 고칩니다. strip은 지우고, 안쪽 함수 이름은 near_expect처럼 바꿉니다.
- 검증 보정: 대부분 맞습니다. LOOK_*(1308)는 Robot.look(1287)보다, _TAB(1348)는 find_objects(454-457)보다 아래에 정의돼 있지만, 실행할 때 전역을 찾으므로 동작은 됩니다. view_name은 stub으로 확인하니 '가까운 줄 1번  45'처럼 앞뒤 공백이 없어 .strip()(1388, 1390, 1393)은 아무 일도 하지 않습니다. match 안의 nearest(1408)는 모듈 함수 nearest(532)를 가립니다. frame의 ok(1295)와 run_image의 ok(1640)는 쓰이지 않습니다. 그러나 '1308 주석이 틀린 표현'이라는 부분은 지나칩니다. 주석 '둘러보기 이동 (예전 go 기본 400ms·15ms/도·0.2초)'은 look이 예전에는 go 기본값을 썼다는 뜻입니다. look docstring(1282-1283)의 '한 칸 0.9초 → 약 0.6초'와도 맞습니다. go 기본값이 지금도 다른 이동에 쓰인다는 사실과 어긋나지 않으니, 틀렸다기보다 짧아서 헷갈릴 수 있는 정도입니다.

#### A88. 한 줄 둘러보기(scan_order)와 SCAN_ROWS=False 분기는 실행되지 않음

- 위치: robot/auto_grasp.py:1312 `scan_order (SCAN_ROWS=False 분기)`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 부분적으로 맞음
- 근거: 58행 SCAN_ROWS=True는 상수이고, git grep 'SCAN_ROWS'에 다른 곳에서 대입하는 줄이 없음. scan_order는 run_wrist_task.py:265의 else 분기에서만 불리고 그 분기는 실행되지 않음. 284·286행의 else 값, scan_path 1328-1329, view_name 1345의 else, find_and_center 1364의 정수 목록 호환도 같음
- 실행 영향: Task 1·2에서 지나가지 않음
- 제안: scan_order와 SCAN_ROWS 분기를 지우거나, 기록용이면 주석으로 표시함
- 검증 보정: SCAN_ROWS=True(auto_grasp.py:58)를 다른 곳에서 바꾸지 않고, scan_order는 run_wrist_task.py:265의 else에서만 불리므로 실행되지 않음. 284·286행 else, scan_path 1328-1329, view_name 1345 else도 실행되지 않음. 그러나 find_and_center 1364의 정수 목록 호환은 auto_grasp.py 자체 CLI가 씀: run() 1567행 bases = SCAN_BASES(정수 목록) → 1571행 find_and_center(robot, ep, bases, t).

#### A89. 같은 거리 표 파일을 두 곳에서 따로 읽어 두 벌로 보관

- 위치: robot/auto_grasp.py:1348 `_TAB`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: auto_grasp는 _TAB 캐시(1348-1355, 454-455)에 load_table()을 한 번 담습니다. run_wrist_task.py:195의 table = load_table()도 같은 calib_y_to_r.json을 다시 읽어 따로 들고 있습니다. CLI run(1563)과 run_image(1634)도 각자 읽습니다.
- 실행 영향: Task 1·2에서 프로세스마다 작은 JSON을 한 번 더 읽는 정도라 영향은 아주 작습니다. 다만 두 벌이 생겨 한쪽만 바뀔 여지가 있습니다.
- 제안: auto_grasp에 table() 하나(_TAB 사용)를 두고 run_wrist_task도 그것을 쓰게 합니다.

#### A90. find_and_center 안의 Claude 인식(--claude) 전용 prefill 분기

- 위치: robot/auto_grasp.py:1376 `find_and_center`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 1376의 `early = early and not hasattr(DETECTOR, 'prefill')`과 1392-1393의 DETECTOR.prefill(...)이 해당합니다. prefill은 ClaudeDetector(340)에만 있고 YoloDetector에는 없습니다(stub으로 import해 hasattr(ag.YoloDetector,'prefill') == False 확인). ClaudeDetector는 run_wrist_task.py:185의 --claude에서만 만들어집니다. report/report_material.md:99는 이 방식을 '이전 시도 ... 명령 한 줄 실행에 못 씀 → YOLO 검출 + Claude 분류로 나눔'으로 정리합니다.
- 실행 영향: Task 1·2에서는 hasattr가 거짓이라 두 곳 모두 아무 일도 하지 않습니다. 지워도 같습니다.
- 제안: --claude와 ClaudeDetector를 지울 때 같이 지웁니다(1364의 정수 각도 변환도 함께).
- 검증 보정: 1376과 1392-1393은 ClaudeDetector에만 있는 prefill(340)에 기대는 분기가 맞습니다. stub으로 import해 보니 hasattr(YoloDetector,'prefill')은 False, hasattr(ClaudeDetector,'prefill')은 True입니다. ClaudeDetector는 run_wrist_task.py:185의 --claude에서만 만들어지므로 Task 1과 --task2에서는 두 곳 모두 아무 일도 하지 않습니다. report/report_material.md:99도 확인했습니다. 그러나 제안의 괄호 부분 '1364의 정수 각도 변환도 함께'는 틀렸습니다. 1364 변환은 --claude와 관계가 없습니다. CLI run(1567 SCAN_BASES, 1620 [plan['base']])과 scan_order가 넘기는 정수 목록 때문에 있는 것입니다. --claude로 실행해도 run_wrist_task는 scan_cycle의 튜플을 넘깁니다. CLI run을 남긴 채 1364를 지우면 1377의 `for i, (b, fwd) in enumerate(views)`에서 정수를 풀다가 TypeError가 납니다.

#### A91. 둘러보기에서 '이동 → 사진 → YOLO'를 칸마다 차례로 해서 YOLO 도는 동안 팔이 멈춰 있음

- 위치: robot/auto_grasp.py:1377 `find_and_center (둘러보기 루프)`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 1377-1391행: 칸마다 robot.look이 이동이 끝날 때까지 sleep하고, frame, ep.save, objects_at(YOLO 약 0.145초)를 한 뒤 다음 칸으로 감. 계산(scan_time.py): ㄹ 14칸의 이동+대기 합은 6.16초이고, 실측 한 바퀴 8.9~9.1초(report_material.md:510)이므로 칸당 약 0.2초가 사진·YOLO·저장임
- 실행 영향: Task 1·2의 모든 라운드와 끝날 때의 두 바퀴(28칸)가 지나감
- 제안: 사진을 찍은 즉시 다음 칸 write6을 보내고, 팔이 도는 동안 현재 사진을 검출한 뒤 남은 시간만 기다림. 물체를 찾으면 가운데 맞추기가 어차피 jump 기준으로 이동하므로 손해는 최소 이동 280ms 안임. 바퀴당 약 1.9초, 실행 끝의 두 바퀴에서 약 4초가 줄어듦

#### A92. 라운드 첫 화면은 팔이 바로 옆에 있어도 늘 1.2초 이동함

- 위치: robot/auto_grasp.py:1378 `find_and_center (첫 화면 1000ms 고정)`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 1378행 robot.look(b, 1000 if i == 0 else None)은 ms를 주면 go(q,1000)과 기본 settle 0.2를 써서 LOOK_MS 규칙(:1287)을 건너뜀. 계산(first_look.py): 놓은 뒤에는 관절이 54~94도 바뀌어 규칙대로도 0.65~1.13초로 비슷함. 하지만 팔을 크게 움직이지 않고 continue하는 라운드(놓침·색종이 위·건너뜀: run_wrist_task.py:312-321, 334-338, 402-410) 다음에는 관찰 자세 근처라 옆 칸 10도 → 0.38초면 됨
- 실행 영향: Task 1·2에서 놓지 못한 라운드 뒤 첫 화면마다 약 0.8초가 더 듦
- 제안: robot.cur를 알면 None(관절 변화 기준)을 쓰고, cur가 None(Unreachable 뒤)일 때만 1000ms를 씀

#### A93. 가운데 맞추기 없이 끝나면 run_wrist_task가 같은 사진에 YOLO를 한 번 더 돌림

- 위치: robot/auto_grasp.py:1420 `find_and_center`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: find_and_center는 세 경우에 둘러보기 사진 img를 그대로 돌려줍니다: 이미 가운데인 경우(1420-1421), nb==b인 경우(1423-1424), 가운데로 돌리면 못 찾는 경우(1436). 이 사진은 NEAR_Y 기준으로만 검출됐습니다(objects_at 1373, 함수 안의 로컬 cache 1365-1371은 함수 밖에서 못 씀). 바로 뒤 run_wrist_task.py:322가 find_objects(img, NEAR_Y_CENTER, ...)를 다시 부르는데, find_objects의 캐시 _LAST_FIND(458)는 사진과 near_y가 둘 다 같아야 맞습니다. 그래서 detect_objects_yolo(YOLO + fg_mask + sheet_mask)를 다시 돌립니다. pick_target이 마지막에 검출한 사진이 목표 사진이 아니면 캐시가 이미 덮여 있기도 합니다. stub import로 지금 표를 계산하면 가까운 줄 near_y는 둘러보기 -88, 가운데 -119입니다. 둘 다 어떤 상자도 거르지 않으므로 결과가 같아, 순수한 중복입니다.
- 실행 영향: Task 1·2 경로입니다. 위 경우마다 YOLO 1회(run_wrist_task.py:59 주석 기준 파이 NCNN 약 109ms)와 Lab/HSV 마스크 계산 시간이 낭비됩니다. 결과는 같습니다.
- 제안: find_objects의 캐시를 사진별 YOLO 원결과(det(img))로 두고 near_y 거르기는 그 뒤에 합니다. 또는 find_and_center가 NEAR_Y_CENTER 기준 물체 목록을 같이 돌려주게 해서 322에서 다시 씁니다.

#### A94. pick_target docstring의 입력·반환 모양이 실제와 다르고, len(shot) 검사는 늘 참

- 위치: robot/auto_grasp.py:1446 `pick_target`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: docstring은 입력을 '[(1번, 사진)]', 반환을 '(1번, 물체, 사진)'이라고 적습니다. 실제 입력은 find_and_center 1380의 shots.append((b, img, fwd))로 만든 3-튜플이고, 반환은 1471의 (b, o, img, fwd) 4-튜플입니다(1399에서 4개로 언패킹). 1455의 `shot[2] if len(shot) > 2 else False`는 shot이 늘 3개라 else가 안 쓰입니다. 부르는 곳은 1396 하나뿐입니다(grep).
- 실행 영향: 동작 영향은 없습니다.
- 제안: docstring을 고치고 `for b, img, fwd in shots:`로 씁니다.

#### A95. Episode는 최종 실행에서 save()만 물려받고 __init__·finish는 CLI 전용

- 위치: robot/auto_grasp.py:1475 `Episode`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: run_wrist_task.TaskLog(run_wrist_task.py:86-99)가 __init__과 finish를 둘 다 덮어써서, Episode에서 물려받는 것은 save(1481)뿐입니다. Episode.__init__(OUT_DIR=results/auto)과 finish(results/auto_grasp_log.jsonl, open에 encoding 지정 없음 1487·1489)는 CLI run(1564, 1623)에서만 쓰입니다.
- 실행 영향: Task 1·2는 Episode.save만 씁니다(find_and_center 1379, check_held 1541-1542). 나머지를 지워도 같습니다.
- 제안: CLI run을 지우면 Episode를 save만 있는 작은 기반 클래스로 줄이거나, TaskLog를 독립 클래스로 만듭니다.

#### A96. check_held docstring에 12/13에 넣은 '더 닫아 보기' 단계가 빠짐

- 위치: robot/auto_grasp.py:1507 `check_held`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: docstring은 ① 덜 닫힘 → 잡힘, ② 끝까지 닫힘 → 10도 돌려 사진 비교만 설명합니다. 실제로는 1516-1533에 res['settle'](플라스틱을 멈춘 각도+5로 쥘 때)이면 SQUEEZE_DEG만큼 더 닫아 막히는지 보는 단계가 ②보다 먼저 있습니다. ②에서 YoloDetector가 아니면 hold_iou로 간다는 것(1556)도 적혀 있지 않습니다. stall(1512)은 기록에만 씁니다.
- 실행 영향: 동작 영향은 없습니다.
- 제안: docstring에 ①→(settle이면 더 닫아 보기)→② 순서와 각 결과의 'by' 값(grip/squeeze/photo)을 적습니다.

#### A97. 사진으로 잡힘을 확인한 뒤 제자리로 돌아가는 이동(약 0.7초)과 순차 YOLO 2회

- 위치: robot/auto_grasp.py:1540 `check_held`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 1538에서 go(q2, 500)으로 돌리고 frame을 찍은 뒤, 1540에서 다시 go(q, 500)으로 돌아옵니다. Robot.go는 ms/1000 + settle 0.2초를 기다립니다(1278). 그다음에야 stay_px가 YOLO를 두 번 돌립니다(1500). 성공하면 다음 동작인 place()의 첫 이동이 move(arm, res['base'], res['r'], carry_z(res['r']), ..., 500)(robot/place.py place 함수 첫 move)이라 어차피 잡은 1번 각도로 갑니다. 실패하면 run_wrist_task.py:460-462가 robot.cur 기준으로 그리퍼만 벌립니다. 이 사진 확인은 비닐·종이가 끝까지 닫힐 때마다 일어나고, report/report_material.md:450에 '약 2초'로 적혀 있습니다.
- 실행 영향: Task 1·2에서 비닐·종이가 끝까지 닫힐 때 지나가는 경로입니다. 복귀 이동을 빼거나 YOLO를 이동 중에 돌리면 한 번에 0.5~0.9초쯤 줄어듭니다. 판정 결과는 같습니다.
- 제안: 복귀 이동을 빼고 robot.cur=q2로 두거나, 복귀를 기다리는 동안 stay_px의 YOLO를 돌립니다(첫 사진 a는 q2로 가는 동안). 10도 옆에서 place를 시작해도 괜찮은지는 사용자가 확인해야 합니다.

#### A98. 규칙 기반 검출(detect_objects·hold_iou)은 최종 실행에서 닿지 않는데, 모듈 docstring은 아직 '모델 없이(규칙만으로)'라고 함

- 위치: robot/auto_grasp.py:1556 `hold_iou, detect_objects (규칙 검출)`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: run_wrist_task.py:185는 --claude가 아니면 늘 YoloDetector라서 check_held 1544행 isinstance(DETECTOR, YoloDetector)가 참임. 그래서 1556-1558행 hold_iou(→detect_objects 1256-1257)와 find_objects 461행 규칙 분기(DETECTOR is None)는 --claude나 auto_grasp.py 단독 실행에서만 지남. git grep 'detect_objects(' 결과: auto_grasp.py:461/1256/1257, capture_dataset.py:99, run_task.py:196(초기 코드). HOLD_IOU(163)·HOLD_X(164)도 여기서만 쓰임. 모듈 docstring 2-27행은 옛 규칙 흐름과 CLI를 설명함. box_shape의 GrabCut 대체 경로는 파이에서 58개 중 2개에 쓰였으므로 살아 있는 코드임
- 실행 영향: Task 1·2에서 지나가지 않음. 지워도 최종 실행은 같음
- 제안: hold_iou·detect_objects와 auto_grasp의 run/run_image/run_calib CLI를 legacy 파일로 옮기거나 '초기 코드'라고 표시하고, docstring을 최종 역할(YOLO 검출 후처리·계획·확인 함수 모음)로 고침
- 검증 보정: Task 1·2 기본 실행에서 check_held는 isinstance(DETECTOR, YoloDetector)가 참이라 hold_iou에 닿지 않고, docstring(2-27행)이 옛 규칙 흐름이라는 점은 맞음. 그러나 다른 사용처가 있음. train/label/compare_rule_yolo.py:112(ag.detect_objects), train/label/offline_plan.py:60-61(DETECTOR=None → find_objects 461행 규칙 분기), robot/capture_dataset.py:98-99, robot/run_task.py:33/196, auto_grasp.py 자체 CLI.

#### A99. CLI 시도 횟수 상수 MAX_ATTEMPTS가 최종 실행의 '같은 자리 실패 기준'으로 쓰임

- 위치: robot/auto_grasp.py:1569 `MAX_ATTEMPTS`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: MAX_ATTEMPTS = 2(166)는 CLI run의 시도 횟수입니다(1569-1570). 그런데 run_wrist_task.py:42에서 import하고 47에서 MAX_TRY = MAX_ATTEMPTS로 받아, 실패한 물체를 뒤로 미루는 기준(253, 355, 404, 440, 479, 530)으로 씁니다.
- 실행 영향: Task 1·2에서 이 값이 쓰입니다. 지금은 문제가 없지만, CLI 때문에 값을 바꾸면 최종 동작도 바뀝니다.
- 제안: run_wrist_task.py에 MAX_TRY = 2를 직접 두고 import 목록에서 MAX_ATTEMPTS를 뺍니다. CLI run을 지우면 MAX_ATTEMPTS도 지웁니다.

#### A100. --image 사진 계산이 최종 실행 설정을 반영하지 않아 재현 도구로 부정확하고, 다른 재현 스크립트와 중복

- 위치: robot/auto_grasp.py:1627 `run_image`
- 심각도: 낮음 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: run_image는 Task 1의 NAME_MAP other→vinyl(run_wrist_task.py:66,187)을 적용하지 않습니다. find_objects(img)(1632)는 dr=0이라 먼 줄 사진(try*_scan_f*.jpg)의 VIEW_DR을 줄 방법이 없습니다. choose_plan에 first=도 없고 AVOID_WRIST도 정하지 않습니다. 그래서 실제 실행 때와 다른 계획이 나올 수 있습니다. 실제 계획 재현은 report/final_report_src/clean_fig3.py:4-27과 fig_cup_replay_mac.py:7-20이 NAME_MAP·VIEW_DR·AVOID_WRIST를 맞춰서 따로 하고, 여러 장 평가는 train/label/offline_plan.py가 합니다. 이 사용법은 README.md:289,316과 records/status_and_plan_20261211.md(12/11)에만 나옵니다.
- 실행 영향: 최종 실행과 관계없습니다(main에서만 부름).
- 제안: 지우거나, 남긴다면 run_wrist_task의 설정(NAME_MAP, 먼 줄 여부 --fwd 옵션→VIEW_DR·dr, NEAR_Y_CENTER)을 똑같이 맞춥니다.
- 검증 보정: run_image는 main 1690에서만 부릅니다. stub으로 실행해 보니 규칙 방식과 best.pt 둘 다 깨지지 않고 계획과 그림을 냅니다. 최종 실행과 다르다는 지적은 맞습니다. main은 NAME_MAP을 바꾸지 않습니다. find_objects(img)(1632)는 dr=0이고 NEAR_Y를 쓰며, keep(색종이 위)과 EDGE_KEEP_PX 필터가 없습니다. run_wrist_task.py:322·325와 달리 choose_plan에 first=도 없어 가장 가까운 물체를 고릅니다. 먼 줄 사진에 VIEW_DR/dr를 줄 방법도 없습니다. 하지만 두 가지는 지나칩니다. ① AVOID_WRIST는 모듈 기본값이 None(682)이고, run_wrist_task도 처음 시도하는 물체에서는 None입니다. 그래서 첫 시도 사진을 다시 계산할 때는 차이가 없고, 다시 시도한 경우만 다릅니다. ② clean_fig3.py는 ROOT='/home/pi/...' 경로와 보고서 Fig.3 전용 조건을, fig_cup_replay_mac.py는 그림 한 장의 조건을 코드에 박아 두었습니다. train/label/offline_plan.py는 라벨 세트를 한꺼번에 평가하는 도구입니다. 셋 다 '사진 한 장 다시 계산'을 범용으로 대신하지는 못하므로 '중복'이라고 보기는 약합니다. run_wrist_task.py:388이 try_raw.jpg를 '계산 바꾼 뒤 다시 돌려볼 때' 쓰려고 저장하고, records/status_and_plan_20261211.md:280이 그 용도로 run_image를 쓴 기록이 있습니다.

#### A101. CLI 설명과 --model 예시가 옛 모델·옛 경로를 가리킴

- 위치: robot/auto_grasp.py:1671 `main`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: description은 '모델 없이 물체 찾아서 잡기'(1671)입니다. --model 도움말 예시 'train/ncnn_wrist_v4/480x640_ncnn_model'(1681)은 12/07 무렵의 3종 검출 모델입니다(train/label/records/results_v4.md). .gitignore의 'train/ncnn_*/' 때문에 git 밖에 있고, 파이 dofbot_task2(robot/ 내용)에는 train/이 없습니다. 12/15 robot/으로 옮긴 뒤에는 robot/에서 실행하면 상대 경로도 맞지 않습니다. --close-px(1678)는 규칙 검출용 값입니다(detect_objects 232, fg_mask 414). 모듈 docstring 3-25와 README.md:284-316도 '모델 없이(규칙만으로)'와 CLI 사용법 위주로 되어 있습니다.
- 실행 영향: 동작 영향은 없습니다(문서·도움말만 해당).
- 제안: CLI를 남기면 기본 모델을 run_wrist_task.default_model()로 하고, 예시를 models/ncnn_wrist_seg_v5d_c4_rb로 고칩니다. 모듈 docstring은 'run_wrist_task가 쓰는 찾기·계획·확인 함수 모음'으로 바꿉니다.

#### A102. box_plan 의 쓰지 않는 import L4

- 위치: robot/box_plan.py:23 `L4`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: box_plan.py:23 `from arm_ik import H0, L2, L3, L4` — ast 로 확인한 결과 H0·L2·L3 은 60줄 cam_pose 에서 쓰이지만 L4 는 파일 어디에도 안 나옴(grep 'L4' box_plan.py → import 줄만).
- 실행 영향: 동작 영향 없음.
- 제안: import 에서 L4 를 빼기.

#### A103. CAM_H_ABOVE=27.7 이 같은 파일의 카메라 모델이 주는 높이(약 26.5cm)와 다름

- 위치: robot/box_plan.py:28 `CAM_H_ABOVE`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: box_plan.py:28 'CAM_H_ABOVE = 27.7  # 관찰 자세에서 카메라의 판 위 높이'. 같은 파일 188줄은 높이를 `Pc[1] - _floor(18.0)` 로 직접 계산하는데, 정적 계산 결과 관찰 자세 26.49cm, 앞 보기 자세 26.53cm. 27.7 은 auto_grasp.py:683 CAM_FIT_H(옛 맞춤, 판 높이를 예전 탐침값으로 쓰던 때)와 같은 값. CAM_H_ABOVE 를 쓰는 곳은 grep 결과 auto_grasp.py:1080(길쭉하지 않은 물체의 '높이 절반' 보정) 하나.
- 실행 영향: 최종 실행에서 지나감(구긴 종이·비닐·둥근 컵 등 box_plan 이 None 인 물체). 분모가 약 4.6% 커서 보정이 0.03~0.07cm 덜 됨(거리 20cm, 높이 2~4cm 기준) — 실제 영향은 아주 작음.
- 제안: 상수 대신 cam_pose(jv)[0][1] - _floor(r) 로 계산해 쓰거나, 값을 26.5 로 맞추고 출처를 적기. 바꾸면 계획 거리가 수백 μm 수준으로 달라지니 정리 시 기록에 남기기.

#### A104. DIR_BIN 상수는 처음 만들 때부터 한 번도 안 쓰임

- 위치: robot/box_plan.py:31 `DIR_BIN`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep -rn 'DIR_BIN' 결과 box_plan.py:31 정의 한 줄뿐(unref.txt 에도 UNUSED). 실제 방향 찾기는 148줄 `range(0, 180, 5)` 와 ±15도 창이라 주석 '방향 히스토그램 칸(도)'과도 다름. git show 9aaca57:box_plan.py 에도 이미 같은 줄이 있음.
- 실행 영향: 지나가지 않음. 지워도 동작 같음.
- 제안: DIR_BIN 을 지우고, 필요하면 148줄의 5도 간격·15도 창을 이름 있는 상수로.

#### A105. table_floor.json을 두 모듈이 따로 읽고, 파일이 없을 때 기본값도 서로 다름

- 위치: robot/box_plan.py:46 `_floor / grasp.table_floor`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: box_plan.py:46-52의 _floor와 grasp.py:133-151의 table_floor가 같은 파일을 각자 캐시함. 파일이 없으면 grasp 쪽은 None을 돌려 auto_grasp.table_at이 TABLE_Z=-4.0을 쓰고, box_plan 쪽은 -1.5로 가정해 2.5cm 차이가 남. box_plan은 json.load(open(p))로 파일을 닫지 않음. 둘 다 프로세스당 한 번만 읽으므로 사이클마다 다시 읽지는 않음
- 실행 영향: 파일이 있는 지금은 결과가 같음. 파일이 빠지면 계획(box_plan)과 잡기(grasp) 높이가 어긋남
- 제안: box_plan._floor를 grasp.table_floor(또는 auto_grasp.table_at)로 바꿔 한 곳에서 읽게 함

#### A106. squat_plan 의 why 인자는 항상 빈 값이고, 그걸로 만든 첫 설명은 늘 덮어써짐

- 위치: robot/box_plan.py:82 `squat_plan(why=...)`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep 'squat_plan' 결과 부르는 곳은 box_plan.py:185 `squat_plan(mask, view_base, joints, gap_cm)` 한 곳뿐이라 why 는 항상 ''. 109줄 notes[0] f'…{why}' 는 squat 결과를 돌려줄 때(190~193줄) `sq['notes'][0] = …` 로 덮어써지고, 돌려주지 않으면 버려짐.
- 실행 영향: 키 큰 플라스틱 판단 때 지나가지만 결과에 영향 없음.
- 제안: why 인자를 지우고 notes[0] 을 squat_plan 에서 처음부터 비워 두거나, box_plan 이 이유 문자열을 why 로 넘기게 바꾸기(둘 중 하나).

#### A107. 반환 dict 의 span·length·phi 키는 아무도 읽지 않음

- 위치: robot/box_plan.py:212 `box_plan/squat_plan 반환 dict 의 span·length·phi`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep "'span'|'phi'|'length'" (robot, report, sim) 결과 읽는 곳 없음. auto_grasp.py:1062~1072 가 읽는 키는 r, wrist, base, img_pt, img_angle, width, squat, near_cut, notes, box_plan 내부(186·189)는 cut_ratio·width·notes 만. squat_plan(114)은 length=span=width 로 채우고 phi=0.0 을 넣는 자리 채우기 값. 값은 notes 문자열에는 들어가 기록됨.
- 실행 영향: 계산 비용 무시할 만함. 지워도 동작 같음.
- 제안: 쓰지 않는 키를 빼거나, 기록용으로 남길 거면 docstring(118줄)에 '기록용'이라 적기.

#### A108. import 할 때 부작용은 없음. 녹화용 표준 모듈(http.server 등)이 최종 실행에도 같이 로드되지만 실제 비용은 무시할 만함

- 위치: robot/capture_sweep.py:42 `http.server, queue, csv, select, argparse`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: 모듈 최상위에는 정의와 import 만 있음. Arm_Lib 은 Arm.__init__ 의 dry=False 분기(106-108)에서만 import 됨. 맥에서 stub 없이 `import run_wrist_task, auto_grasp, grasp, place, arm_ik, box_plan` 를 해 보니 성공했고, 'Arm_Lib' 와 'smbus' 는 sys.modules 에 없었으며 스레드 수도 1 그대로였음. 그러나 http.server, socketserver, queue, csv, select 는 로드되어 있었음. -X importtime 측정 결과, capture_sweep 단독 import 는 21~42ms 이고 그중 http.server 가 18~39ms. 하지만 최종 실행처럼 ultralytics 를 먼저 import 한 뒤에는 capture_sweep 이 더 쓰는 시간이 약 1.9ms 뿐 (http.client/email 은 ultralytics 가 이미 불러옴). 관련된 다른 파일의 잘못된 가정도 있음. train/label/compare_rule_yolo.py:32 주석 'grasp(→ arm_ik → capture_sweep → 시리얼)를 import 하므로 가짜 모듈로 막음' 은 틀림 (import 만으로는 시리얼을 안 건드림). report/final_report_src/fig_cup_replay_mac.py:3-5 의 Arm_Lib/smbus 가짜 모듈도 Robot() 을 만들지 않으니 필요 없음.
- 실행 영향: 최종 실행이 import 할 때 지나가지만, 하드웨어 초기화나 스레드 같은 전역 부작용은 없고 시간 손해도 파이에서 수 ms 수준으로 추정. 녹화용 import 를 빼거나 모듈을 나눠도 동작은 같음.
- 제안: 첫 번째 항목처럼 Arm/LIMITS 를 별도 모듈로 나누면 저절로 해결됨. 나누지 않는다면 그대로 둬도 무방함. compare_rule_yolo.py:32 주석과 fig_cup_replay_mac.py 의 불필요한 가짜 모듈은 정리 대상.
- 검증 보정: 핵심 결론은 맞음. yv python 으로 stub 없이 `import run_wrist_task, auto_grasp, grasp, place, arm_ik, box_plan` 을 하면 성공하고, sys.modules 에 Arm_Lib·smbus 는 없고 http.server·socketserver·queue·csv·select 는 있으며 스레드는 1개임. -X importtime 으로 재 보면 capture_sweep 단독일 때 http.server 누적이 약 15ms, ultralytics 를 먼저 불러온 뒤에는 http.server 1.6ms·capture_sweep 3.3ms 임. 첫 커밋 5dc9757 에서도 Arm_Lib import 는 Arm.__init__ 안(89줄)에 있었으므로, compare_rule_yolo.py:32 주석 '→ 시리얼' 은 처음부터 틀렸음. 바로잡을 점 두 가지. (1) 최종 실행에서 ultralytics 는 모듈을 불러올 때가 아니라 YoloDetector 를 만들 때 (run_wrist_task.py:185, auto_grasp.py:265) 늦게 import 됨. 그래서 실제 순서는 capture_sweep 이 먼저임. 같은 모듈은 한 번만 로드되므로 프로세스 전체로 보면 추가 비용이 수 ms 라는 결론은 같음. (2) compare_rule_yolo.py:33 의 가짜 모듈은 '필요 없음' 정도가 아니라 지금은 실행을 깨뜨림. sys.modules['grasp']=SimpleNamespace(plan_descent=None) 을 넣고 auto_grasp 를 import 하면 auto_grasp.py:40 `from grasp import ROLL_DZ_MAX, plan_descent, side_reachable` 에서 ImportError (cannot import name 'ROLL_DZ_MAX') 가 남 (직접 재현함). 사용 예 `--repo ../..` 도 파일을 robot/ 으로 옮긴 뒤로는 auto_grasp.py 가 없는 저장소 루트를 가리킴. fig_cup_replay_mac.py:3-5 의 Arm_Lib/smbus 가짜 모듈은 필요는 없지만 해롭지도 않음.

#### A109. 다른 파일과 이름은 같은데 값과 뜻이 다른 상수들 (GRIP_OPEN 90 대 10 등)

- 위치: robot/capture_sweep.py:60 `GRIP_OPEN, HOME, SETTLE_S, FRAME_W`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: capture_sweep.py:60 `GRIP_OPEN = 90  # 촬영 중 그리퍼 각도` 와 grasp.py:41 `GRIP_OPEN = 10` (최대로 벌림). capture_sweep.py:61 HOME=[90]*6 과 tools/stop_robot.py:97 HOME=[90,120,0,1,90,10] (관찰 자세). capture_sweep.py:59 SETTLE_S=0.4 와 grasp.py:45 SETTLE_S=0.15 (place.py:31 은 grasp 쪽을 import). FRAME_W, FRAME_H=640,480 은 capture_sweep.py:53, auto_grasp.py:61, detect_yolo.py:29, box_plan.py:27 네 곳에 각각 있음. grep 결과 capture_sweep 의 GRIP_OPEN/HOME/SETTLE_S/FRAME_W 를 import 하는 곳은 없음.
- 실행 영향: 지금은 서로 import 하지 않아 동작 문제는 없음. 최종 실행에서 capture_sweep.HOME 은 dry 분기(104)에서만 쓰여 지나가지 않음. 누군가 잘못된 쪽을 import 하면 그리퍼를 반만 벌리는 식의 오류가 날 수 있음.
- 제안: 녹화용 상수에 접두어를 붙일 것 (REC_GRIP, REC_HOME, REC_SETTLE_S). FRAME_W/H 는 detect_yolo 한 곳에서 import 해 쓸 것.

#### A110. LIMITS 값을 다른 파일에서 숫자로 다시 적어 둠 (바꾸면 어긋남)

- 위치: robot/capture_sweep.py:64 `LIMITS`
- 심각도: 낮음 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: auto_grasp.py:60 `BASE_RANGE = (30, 150)       # capture_sweep.LIMITS[1]` (주석이 스스로 사본이라고 밝힘). auto_grasp.py:1520, 1527 `min(170, ...)` 은 LIMITS[6][1]. place.py:145 `max(0, min(180, w + dw))` 는 LIMITS[5] 이고, write6 가 clamp(117)로 어차피 자름. grep 결과 LIMITS 를 직접 import 하는 곳은 arm_ik.py:16 과 레거시 scan_detect.py:23, jog_arm.py:33, arm_step.py:20 뿐.
- 실행 영향: 최종 실행이 지나감 (clamp_base, 꽉 쥐어 보기, 비닐 흔들기). 지금은 값이 같아서 동작 차이는 없음. LIMITS 를 바꾸면 이 사본들만 옛 값으로 남음.
- 제안: BASE_RANGE = LIMITS[1] 처럼 LIMITS 에서 가져다 쓰고, 170/180 은 LIMITS[6][1]/LIMITS[5] 를 쓰거나 write6 의 clamp 에 맡길 것.
- 검증 보정: auto_grasp.py:60 `BASE_RANGE = (30, 150)  # capture_sweep.LIMITS[1]` 는 맞고, BASE_RANGE 는 clamp_base (1305, 1422·1427 find_and_center) 와 check_held (1537) 에서 최종 경로로 쓰임. place.py:145 의 max(0, min(180, ...)) 도 맞음. 바로잡을 점이 있음. (1) 줄 번호: min(170, ...) 은 1520 이 아니라 1521 과 1527 임. (2) 사본이 더 있음: auto_grasp.py:1103, 1105, 1141, 1144 (max(10, min(170, ...)) = LIMITS[6]) 과 771, 915, 1134 (max(0, min(180, ...)) = LIMITS[5]). (3) 'write6 의 clamp 에 맡길 것' 은 위험함. check_held 1521 의 target 은 명령에만 쓰이지 않고 `blocked = g <= target - 3` (1526) 판정과 res['close'] 에도 쓰임. min(170) 을 빼고 clamp 에 맡기면 target 이 172 이상이 될 수 있음. 그러면 그리퍼가 170 까지 끝까지 닫혀도 blocked 가 참이 되어 빈손을 '쥐고 있음'으로 잘못 판정함. auto_grasp 1103-1144 의 open_angle/close 도 계획 값(plan['open'], plan['close'], grip_gap 계산과 로그)으로 저장되므로, 자르지 않으면 계획 값 자체가 달라짐.

#### A111. WRIST_ANGLES 가 [90] 하나뿐인데 build_plan 에 반복문이 그대로 남아 있음

- 위치: robot/capture_sweep.py:77 `WRIST_ANGLES`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 첫 커밋 5dc9757 에서는 `WRIST_ANGLES = [90, 45, 135]  # 5번 값 (카메라가 돌아간 사진)` 이었음. 지금은 `[90]` 이고 주석에도 '손목을 돌려도 카메라는 안 돌아서 한 가지만'(77)이라고 되어 있음. build_plan(432-435)의 `for w in WRIST_ANGLES:` 와 `q[4] = w` 는 늘 90 한 번만 돎. grep 결과 WRIST_ANGLES 는 이 파일 밖에서 안 씀.
- 실행 영향: 최종 실행은 지나가지 않음 (녹화 전용). 지워도 녹화 순서·결과는 같음 (dry 시험에서 build_plan(DEFAULT_POSES) 는 14곳).
- 제안: WRIST_ANGLES 와 안쪽 반복문을 없애고 q[4] = 90 으로 고정할 것.

#### A112. 기본 촬영 자세와 각도 간격이 12/6 테스트장(반지름 23cm 반원) 기준 그대로이고, 최종 관찰 자세와 다름

- 위치: robot/capture_sweep.py:79 `DEFAULT_POSES, YAW_OFFSETS`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 73-84줄 주석은 '테스트장: 로봇을 중심으로 한 반지름 23cm 반원', '12/6 테스트장에서 맞춤', '반원 경계 23cm 선, USB 12.5cm 기록으로 맞춤' 이라고 적혀 있음. DEFAULT_POSES 는 [90,125,0,1] / [90,105,0,1]. 평가와 최종 실행은 우드락 판에서 auto_grasp.py:47 OBS=(120,0,1) 과 FWD(auto_grasp.py:52)를 씀. DEFAULT_POSES 는 이 파일의 sweep/photo_sweep/jog(454, 490, 525, 530)에서만 쓰임 (외부 grep 결과 없음).
- 실행 영향: 최종 실행은 지나가지 않음. 지금 poses.json 없이 p/c 로 녹화하면 최종 관찰 자세가 아닌 12/6 자세로 찍힘.
- 제안: 녹화 도구를 다시 쓸 일이 있으면 DEFAULT_POSES 를 auto_grasp.OBS/FWD 에서 만들거나, 주석에 '12/6 테스트장 기준, 최종 관찰 자세와 다름' 이라고 적어 둘 것.
- 검증 보정: 주석(73-84)이 12/6 테스트장 기준이고, DEFAULT_POSES 가 최종 관찰 자세 OBS=(120,0,1)·그리퍼 10 과 다르며, 외부에서 쓰는 곳이 없다는 점은 맞음 (grep 결과 0건, poses.json 파일도 저장소에 없음). 그러나 이 값들은 '남은 흔적'이 아니라 실제 학습 데이터를 찍은 자세임. data/26.12.11/session_20261211_182349/labels.csv 의 cmd_m2,m3,m4,m6 를 세어 보면 '125,0,1,90' 98장과 '105,0,1,90' 98장이 나옴. 즉 12/11 세션도 DEFAULT_POSES 로 찍혔음. 낡은 것은 주석(12/6 테스트장 반원 23cm)뿐임. DEFAULT_POSES 를 OBS/FWD 로 바꾸면 앞으로 찍는 사진의 시점·그리퍼 모습이 기존 학습 데이터와 달라짐.

#### A113. Arm.lock 은 실제로 경합이 없고 read_joint 의 tries 인자는 아무도 넘기지 않음 (지울 필요는 없음)

- 위치: robot/capture_sweep.py:101 `Arm.lock, read_joint(tries)`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 이 파일의 WebView 스레드(243)는 view.jpg 와 keys 만 다루고 Arm 은 건드리지 않음. 최종 실행에서도 Arm 을 여러 스레드가 쓰지 않음. run_wrist_task.py:201 의 ThreadPoolExecutor(pool) 는 만들기만 하고 `\bpool\b` grep 결과 201줄 말고는 쓰는 곳이 없음 (run_wrist_task 담당 쪽에서 볼 것). tools/stop_robot.py 는 다른 프로세스라 이 락과 관계없음. `grep -rn 'tries='` 결과 read_joint 에 tries 를 넘기는 호출은 없음.
- 실행 영향: 최종 실행이 write6/read_joint 마다 락을 잡지만 경합이 없어서 비용은 거의 없음. 지우든 두든 동작은 같음.
- 제안: 방어용으로 남겨도 무방함. 다만 docstring 의 '락으로 충돌 방지'는 실제 경합 상황이 없다는 점을 알고 읽을 것. 정리한다면 tries 는 상수로 바꿔도 됨.

#### A114. Arm.torque_on 속성은 값을 넣기만 하고 어디서도 읽지 않음

- 위치: robot/capture_sweep.py:102 `Arm.torque_on`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: `grep -rn torque_on` 결과(.py/.md/.js 전체)는 capture_sweep.py:102(초기화)와 143(set_torque 안 대입) 두 줄뿐. 토크 상태는 main 의 st['torque'](568, 589, 458, 494, 533, 605)로 따로 관리함. ast 검사에서도 self 속성 가운데 저장만 되고 읽히지 않는 것은 torque_on 하나(jpg 는 view.jpg 로 읽음).
- 실행 영향: 최종 실행에서는 Arm.__init__ 의 102줄 대입만 지나감. 지워도 동작은 같음.
- 제안: 102줄과 143줄을 지울 것. 아니면 st['torque'] 대신 arm.torque_on 하나로 상태를 합칠 것.

#### A115. grasp.move 가 이동할 때마다 read6(서보 6개를 차례로 읽음)를 부르는데, 최종 경로 호출의 대부분이 그 결과를 버림

- 위치: robot/capture_sweep.py:136 `Arm.read6`
- 심각도: 낮음 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: read6 는 read_joint 를 6번 차례로 부름(137). read_joint docstring(126)에 한 번 읽는 데 '약 3~5ms'라고 적혀 있으니 한 번에 약 18~30ms가 걸리고, None 이 오면 10ms 쉬고 다시 읽기를 최대 3번 함(128-133). 524줄 주석에 따르면 0도 근처 관절은 읽기가 자주 실패함. grasp.py:127 의 move() 는 항상 `return cmd, arm.read6()`. 그런데 최종 경로에서 결과를 버리는 호출이 많음. grasp() 안 grasp.py:354, 363, 375, 417, grasp_side 의 516, 517 (run_wrist_task.py:427 에서 부름), place() 의 place.py:132, 134, 135, 136, 137, 140(`cmd, _`), 145(비닐 흔들기 6번), 147(`cmd, _`). real 을 실제로 쓰는 곳은 grasp.py:382(내려가며 닿음 확인), 454, 521 정도. 또 place.py:116 의 grip() 은 move 바로 전에 read_joint(6)을 따로 한 번 더 읽음.
- 실행 영향: 최종 실행이 지나감. 물체 하나를 옮길 때 버려지는 read6 가 약 10~17번이라, 대략 0.2~0.5초가 그냥 지나감 (평가 6분, 물체 6개 기준으로는 작은 몫). 결과를 쓰지 않는 호출에서만 읽기를 빼면 동작은 같음. 다만 시간 간격이 조금 줄어드는 것은 확인이 필요함.
- 제안: grasp.move 에 read=True 인자를 두고, 결과를 버리는 호출에서는 read=False 로 부를 것. 또는 send()+sleep 으로 바꿀 것. 비닐 흔들기(place.py:145)처럼 짧은 이동이 반복되는 곳부터 바꾸면 효과가 큼.
- 검증 보정: 사실 관계는 맞음. grasp.py:123-127 의 move() 는 항상 read6() 를 부르고 read6 는 read_joint 를 6번 차례로 부름 (capture_sweep.py:136-137). 결과를 버리는 호출은 grasp.py:354, 363, 375, 417, 516, 517 과 place.py:132-137, 140, 145(비닐이면 6번), 147 임. 결과를 쓰는 곳은 grasp.py:382, 454, 521 임. place.grip() (place.py:116) 은 바로 앞 move 가 읽은 real[5] 를 버리고 read_joint(6) 을 다시 읽음. 다만 '의미 있는 시간'이라고 보기는 어려움. 한 번 읽는 데 3~5ms 라는 값은 docstring 주석일 뿐이고 실측이 아님. 물체 하나에 버려지는 read6 는 약 8~16번이므로 0.2~0.4초 정도로 추정되고, 물체 하나 옮기는 데 드는 수십 초의 1% 안팎임. 게다가 SETTLE_S=0.15 (grasp.py:45) 는 move 뒤 read6 시간이 포함된 상태에서 사용자와 맞춘 값이라, 읽기를 빼면 다음 명령이 그만큼 일찍 나감. 최종 경로에 있는 것은 맞지만 이득은 거의 없고, 바꾸면 맞춰 둔 시간 간격이 변함.

#### A116. Camera 클래스가 detect_yolo.open_camera 와 같은 카메라를 다른 설정으로 여는 중복 코드이고, 오류 메시지가 경로를 '번호'로 부름

- 위치: robot/capture_sweep.py:146 `Camera, CAM_INDEX`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: capture_sweep.py:50 CAM_INDEX, detect_yolo.py:28 CAM_PATH, cam_test.py:3 CAM 이 모두 같은 '/dev/v4l/by-id/usb-Sonix_...-video-index0' 경로임. 최종 실행은 detect_yolo.open_camera(auto_grasp.py:1268-1270)로 카메라를 열고 열기 전에 apply_camera_controls(detect_yolo.py:65-69, CAM_CONTROLS brightness=0 등)를 적용함. capture_sweep.Camera(151-157)는 이 설정을 적용하지 않음. 157줄 메시지 '카메라 {CAM_INDEX}번을 열 수 없음. ls /dev/video* 로 번호 확인' 은 경로 문자열을 번호처럼 말함 (첫 커밋부터 값은 경로였음). Camera 는 이 파일의 main(556)에서만 씀 (grep 결과 외부 사용 없음).
- 실행 영향: 최종 실행은 지나가지 않음 (녹화 전용). 다른 프로그램이 카메라 설정을 바꿔 둔 상태에서 녹화하면 학습 사진 밝기가 최종 실행과 다를 수 있음.
- 제안: Camera 안에서 detect_yolo.open_camera() 를 쓰거나, 적어도 CAM_PATH 를 detect_yolo 에서 가져올 것. 157줄 메시지는 '카메라 {CAM_INDEX} 를 열 수 없음. ls /dev/v4l/by-id 로 확인' 으로 고칠 것.

#### A117. 녹화 도구를 켜기만 해도 빈 세션 폴더, videos/, videos.csv 가 생김

- 위치: robot/capture_sweep.py:327 `Recorder.__init__`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: main 이 시작하자마자 Recorder(args.out)를 만들고(567), __init__ 이 바로 session_*/videos/ 폴더를 만들고 videos.csv 에 머리줄을 씀(328-332). scratchpad 에서 dry 로 photo_sweep 만 했을 때도 out/session_.../videos.csv 가 생긴 것을 확인함. 영상을 안 찍고 끝내면 빈 세션이 남음.
- 실행 영향: 최종 실행은 지나가지 않음 (녹화 전용). 바꿔도 최종 동작은 같음.
- 제안: videos 폴더와 videos.csv 는 첫 start() 때 만들도록 미룰 것 (photo() 가 images/ 를 미루는 방식과 같게).

#### A118. sweep 과 photo_sweep 의 앞부분이 같고, '토크 켜기' 블록이 네 번 반복됨

- 위치: robot/capture_sweep.py:453 `sweep, photo_sweep`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: 454-460 과 490-496 은 기본 자세로 대체, build_plan, 토크 켜기가 거의 같은 코드임. `if not st['torque']: arm.set_torque(True); st['torque'] = True` 가 458-460, 494-496, 533-535, 605-607 에 네 번 나옴. 이동·대기·키 확인 반복문(465-478, 499-509)도 비슷함.
- 실행 영향: 최종 실행은 지나가지 않음 (녹화 전용). 합쳐도 녹화 동작은 같음.
- 제안: ensure_torque(arm, st) 와 plan_for(st) 도우미로 합칠 것. 녹화 도구를 더 고칠 일이 없으면 그대로 둬도 됨.

#### A119. Claude 분류 호출이 SDK 예외 일부만 잡아, 그 밖의 오류가 나면 'YOLO 종류로 대신함' 대신 실행 전체가 멈춤

- 위치: robot/claude_cls.py:95 `ClaudeClassifier.__call__`
- 심각도: 낮음 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: __call__ 은 AuthenticationError, RateLimitError, APIStatusError, APIConnectionError 네 가지만 잡습니다(claude_cls.py:95-106). 부르는 쪽(run_wrist_task.py:375 'label, info, shot = cls_api(img, box)')에는 try 가 없습니다. 하지만 모듈 설명(run_wrist_task.py:17)과 claude_cls 설명은 'API 가 실패하면 경고를 내고 YOLO 종류로 대신함'이라고 합니다. anthropic SDK 의 APIResponseValidationError 는 APIError 의 하위 클래스이지만 APIStatusError·APIConnectionError 의 하위가 아니어서 잡히지 않습니다. SDK 버전이 달라 output_config·fallbacks 인자를 모르면 TypeError 가 나는데(claude_cls.py:61-64), 이것도 잡히지 않습니다. warmup(:75)은 Exception 전체를 잡으므로, 시작할 때는 '준비 실패'만 찍고 넘어간 뒤 첫 물체에서 멈춥니다. (로컬에 anthropic 이 깔려 있지 않아 예외 계층은 SDK 구조 지식으로 판단함)
- 실행 영향: --task2 에서 YOLO 확신도가 0.93 미만인 물체마다 지나갑니다. 평소에는 영향이 없습니다. 위와 같은 오류가 나면 finally 블록(run_wrist_task.py:511)에서 그리퍼만 풀고 실행이 끝나므로, 남은 물체를 옮기지 못합니다.
- 제안: 마지막에 'except a.APIError' 와 'except Exception as e: info["err"] = type(e).__name__' 를 넣어 label=None 으로 돌려주거나, run_wrist_task.py:375 호출을 try 로 감쌉니다. 그러면 설명대로 YOLO 종류로 대신합니다.
- 검증 보정: 구조에 대한 지적은 맞습니다. __call__(claude_cls.py:95-106)은 AuthenticationError, RateLimitError, APIStatusError, APIConnectionError 네 가지만 잡습니다. 호출하는 run_wrist_task.py:375 는 try 로 감싸져 있지 않고, 바깥에는 :259 try / :511 finally 만 있습니다. 그래서 그 밖의 예외가 나면 그리퍼만 풀고 실행이 끝납니다. 하지만 든 예시 두 가지는 약합니다. (1) anthropic SDK 의 APIResponseValidationError 는 _strict_response_validation=True 일 때만 납니다. Anthropic() 의 기본값은 False 이고 claude_cls.py:57 도 이 값을 켜지 않으므로, 기본 설정에서는 사실상 나지 않습니다(로컬에 SDK 가 없어 SDK 구조 지식으로 판단). (2) TypeError 는 SDK 버전이 다를 때만 납니다. output_config·fallbacks 코드는 9dee62d(12-13 12:05)부터 있었고, 12/14 평가에서 파이의 anthropic 2.20.0 으로 Task 2 를 돌렸습니다(3/3, 5/6). 지금 환경에서는 생기지 않는 상황입니다. run_wrist_task.py:17 의 설명('API 가 실패하면(인터넷·키 문제) … YOLO 종류로 대신함')이 말하는 경우인 연결 실패와 키 오류는 실제로 잡힙니다. 덧붙일 점이 있습니다. 예전 비동기 경로인 late_result(run_wrist_task.py:204-209)는 except Exception 으로 모든 오류를 잡았습니다. 그러나 :364 에서 fut 가 늘 None 이라 이 경로는 죽어 있습니다. 동기 호출로 바꾸면서 넓게 잡던 처리도 함께 빠진 셈입니다.

#### A120. 같은 손목 카메라 경로와 열기 코드가 세 곳에 따로 있고, 옛 Docker 안내가 남아 있음

- 위치: robot/detect_yolo.py:28 `CAM_PATH / open_camera`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: grep 'Sonix' 결과 같은 장치 경로가 detect_yolo.py:28 CAM_PATH, capture_sweep.py:50 CAM_INDEX, cam_test.py:3 에 각각 있음. capture_sweep.Camera(144~157)는 같은 카메라를 열지만 CAM_CONTROLS(밝기·대비 등) 를 적용하지 않음. detect_yolo.py:78~79 오류 문구 'docker stop vibrant_kepler'는 Yahboom 기본 Docker 컨테이너 시절 안내. FRAME_W, FRAME_H = 640, 480 도 detect_yolo.py:29, box_plan.py:27, auto_grasp.py:61, capture_sweep.py:53 네 곳에 따로 정의.
- 실행 영향: 최종 실행은 detect_yolo.open_camera 하나만 씀. 정리해도 동작 같음.
- 제안: 카메라 경로·해상도·설정값을 한 모듈에 두고 capture_sweep 등은 그걸 import 하기. 오류 문구는 '다른 프로그램(ffplay 등)이 카메라를 쓰는지 확인' 정도로.

#### A121. 옛 책상 높이(-4cm)를 기준으로 쓴 주석과 docstring 이 남아 있다

- 위치: robot/grasp.py:46 `PROBE_START_Z / 모듈 docstring`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: grasp.py:46 PROBE_START_Z=4.0 주석 '(책상 위 약 8cm)' 는 책상을 -4 로 본 계산이다. 실측(table_floor.json -2.02~-0.88)으로는 책상 위 약 5~6cm 이다. 모듈 docstring 11-14 와 grasp() docstring 293-301 은 level·relax·settle_hold·contact_close·grip_up·clear·dz_max 를 설명하지 않고, 11/27·11/30 방식(from_top 과자 상자 등)만 설명한다. close_grip docstring 169 '보낸 첫 명령' 은 level 모드에서는 보내지 않은 [*q5, close] 를 돌려준다(185줄). arm_ik.py:3 '탁자 위 높이 z' 와 18 'H0 # 탁자 ~ 어깨 축 높이' 는 모델 z=0 이 실제 판보다 약 0.9~2cm 위라는 사실(table_floor.json)과 맞지 않아 헷갈린다.
- 실행 영향: 주석과 문서만 해당하고 동작은 같다.
- 제안: 주석을 실측 기준으로 고친다(예: 'PROBE_START_Z: 모델 4cm = 판 위 약 5~6cm'). grasp() docstring 에 최종 실행에서 쓰는 인자 설명을 더한다. arm_ik 의 z 는 '모델 기준(판은 table_floor.json)' 으로 적는다.

#### A122. from_top·allow_tilt(forced_tilt)·safe=False·grip=False 분기는 grasp.py CLI 에서만 쓰고 최종 실행에서는 닿지 않는다

- 위치: robot/grasp.py:304 `grasp(from_top, allow_tilt, safe=False, grip=False)`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 최종 호출 run_wrist_task.py:431 은 늘 safe=True 를 넘기고 from_top·allow_tilt·grip 은 기본값(False/False/True)이다. 재귀 호출 398 도 safe=True, grip=grip 이다. grep 결과 from_top/allow_tilt/no_grip 를 바꿔 넘기는 곳은 grasp.py:554-562 main(CLI)뿐이다. auto_grasp.py:1595 와 run_task.py:244 도 safe=True 만 넘긴다. 따라서 최종 경로에서 지나가지 않는 곳은 304-305·357-358(from_top, 11/30 과자 상자 방식), 308-316(forced_tilt, 그리고 이 분기에서만 쓰는 lowest_reach import), 361-364(safe=False: 수직 시작 높이까지 한 번에), 422-424(--no-grip) 이다. probe = from_top or safe or a4 is None 은 최종 실행에서 늘 True 이다.
- 실행 영향: 최종 실행에서 지나가지 않는다. 지우면 grasp.py CLI 의 --from-top/--allow-tilt/--no-grip/(--safe 없음) 기능이 사라지지만 Task 1·2 동작은 같다.
- 제안: CLI 시험 기능을 남길 생각이면 docstring 에 'CLI 시험 전용' 이라고 적는다. 필요 없으면 지워 grasp() 를 단순하게 만든다(README 5장 표도 같이 고친다).

#### A123. tdz 조건의 'forced_tilt' 는 늘 0 이 되고, tilt_var 는 빠져 있다

- 위치: robot/grasp.py:326 `tdz`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: grasp.py:326 `tdz = (p['dz'] or 0) / 2 if not from_top and mode in ('tilt', 'forced_tilt') and p.get('dz') else 0`. mode 가 'forced_tilt' 인 것은 p['mode'] is None 일 때이고, 이때 arm_ik.py:136-137/144 는 'dz': None 을 돌려준다. 그래서 p.get('dz') 가 거짓이 되어 forced_tilt 쪽은 늘 0 이다. `(p['dz'] or 0)` 도 바로 뒤 `p.get('dz')` 검사와 중복이다. 반대로 tilt_var 는 arm_ik.py:138-140 에서 손목이 90 이 아니면 dz>0 인데 튜플에 빠져 있다. 주석 325('기울여 잡을 때 손목이 90이 아니면 낮은 손가락이 dz/2 아래')과 맞지 않는다. 처음 들어온 f9ff8b6 부터 같은 줄이어서 의도를 확인할 기록은 없다.
- 실행 영향: forced_tilt 쪽은 최종 실행에서 지나가지 않는다. tilt_var 를 넣으면 먼 거리(약 21~25cm)에서 손목이 90 이 아닐 때 바닥 한계가 dz/2 만큼 올라가 동작이 달라진다. 의도는 확인이 필요하다.
- 제안: 'forced_tilt' 와 `(p['dz'] or 0)` 를 정리한다. tilt_var 를 넣을지는 실제 로봇 기록으로 판단하고, 빼 둘 거라면 이유를 주석으로 남긴다.

#### A124. 잡는 높이 로그가 실제 여유 대신 GRIP_CLEAR 상수를 출력한다

- 위치: robot/grasp.py:411 `grasp (잡는 높이 로그)`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: grasp.py:411 `log(f'잡는 높이 {grip_z:.2f} → {grip_min}cm (책상 {tf:.2f} + {GRIP_CLEAR}: ...)')`. 하지만 grip_min 은 340줄에서 tf + tdz + clr + drop + grip_up 이다. paper/vinyl 은 level 이라 clr=LEVEL_CLEAR(0.5)이고, plastic 은 drop(최대 약 3cm)이 더해진다. 그래서 출력된 '책상 + 0.3' 과 실제 값이 다르다(350줄 로그는 clr 와 drop 을 제대로 출력함).
- 실행 영향: Task 1·2 로그 문구만 틀린다. 동작은 같다.
- 제안: 411줄을 `책상 {tf:.2f} + 여유 {clr} + 손끝 내려옴 {drop:.1f}` 처럼 실제 항목으로 출력한다.
- 검증 보정: 411줄이 실제 여유(clr, drop, tdz, grip_up) 대신 GRIP_CLEAR 상수를 출력하는 것은 맞음. 하지만 이 분기는 거의 닿지 않음. 349-351 때문에 floor ≥ grip_min 이고, 닿았을 때 contact=prev 는 언제나 floor 보다 위(378-391)라 grip_z=contact+0.3 > grip_min 임. 닿지 않았을 때도 grip_z=z=floor 임. 출력되는 것은 hover_z(r) 가 grip_min 보다 낮아 하강 루프가 돌지 않는 가까운 거리뿐임. 스텁 계산(audit/hover_check.py): r 8.0 hover 1.0 < plastic grip_min 1.38, r 7.0 hover 0.5. 그래서 'Task 1·2 로그 문구가 틀린다'는 영향은 그런 경우에만 해당함.

#### A125. grasp() 가 잡을 때마다 쓰는 grasp_log.jsonl 은 아무도 읽지 않고, step_state.json 은 옛 CLI 만 읽는다

- 위치: robot/grasp.py:458 `grasp (results/step_state.json, grasp_log.jsonl)`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: grasp.py:458-463 은 잡을 때마다 results/step_state.json 을 덮어쓰고 results/grasp_log.jsonl 에 한 줄을 더한다. grep 'grasp_log' 결과는 grasp.py:461 뿐이다(auto_grasp.py:1489 는 다른 파일 auto_grasp_log.jsonl). grep 'step_state' 결과 읽는 곳은 place.py:178(place.py main CLI '지금 든 물체 놓기 시험')과 arm_step.py:23(초기 개발 코드)뿐이다. 최종 run_wrist_task 는 res 전체를 자기 로그(rec['grasp'])에 따로 저장한다. grasp_side(486-526)는 이 두 파일을 쓰지 않아 동작이 일관되지 않다.
- 실행 영향: Task 1·2 에서 잡을 때마다 실행되지만 시간은 무시할 만하다(파일 쓰기 두 번). 지워도 최종 동작은 같고 place.py/arm_step.py CLI 만 영향을 받는다.
- 제안: grasp_log.jsonl 쓰기를 지운다. step_state.json 은 place.py CLI 시험에 필요하면 남기되 '시험 CLI 용' 주석을 단다.

#### A126. STAND_BACK_CM(3.5)은 처음부터 쓰이지 않았고, docstring 은 이 값을 쓴다고 잘못 설명한다

- 위치: robot/grasp.py:467 `STAND_BACK_CM`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep 'STAND_BACK_CM' 결과는 grasp.py:467(정의)과 488(grasp_side docstring '병 뒤 STAND_BACK_CM 부터')뿐이다. 실제 코드 501줄은 `for back in (3.0, 2.5, 2.0, 1.5)` 로 정해 둔 값을 쓴다. 정의가 들어온 커밋 3803ff2 에서도 읽는 곳이 없었다(git show 결과 정의와 docstring 두 줄만 있음). 커밋 메시지에도 '뒤 3cm 에서 밀고 들어가' 라고 적혀 있다.
- 실행 영향: 최종 실행에서 쓰지 않는다. 지워도 동작은 같다.
- 제안: STAND_BACK_CM 을 지우거나 `STAND_BACKS = (3.0, 2.5, 2.0, 1.5)` 상수로 바꿔 501줄에서 쓴다. docstring 은 '뒤 3.0~1.5cm 중 닿는 곳에서' 로 고친다.

#### A127. release() 는 옛 auto_grasp.py --place-back 시험 경로에서만 쓰고, 모듈 docstring 은 auto_grasp 를 호출자로 소개한다

- 위치: robot/grasp.py:529 `release`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: grep 결과 release 를 부르는 곳은 auto_grasp.py:1562(import)와 1608(`if args.place_back:` 안, auto_grasp.run = 물체 하나 잡기 CLI)뿐이다. run_wrist_task.py 는 place.place 를 쓰고 release 는 쓰지 않는다. grasp.py:21-23 docstring '다른 코드에서 불러 쓰기 (auto_grasp.py): from grasp import grasp, release / res = grasp(arm, base, r, wrist, close=120, safe=True)' 은 최종 호출자(run_wrist_task.py:173, 427)와 다르고, 지금 쓰는 인자(level, relax, settle_hold 등)도 빠져 있다.
- 실행 영향: 최종 실행에서 지나가지 않는다. auto_grasp.py CLI 의 --place-back 을 남기는 한 지울 수 없다.
- 제안: auto_grasp CLI 를 기록용으로만 둔다면 release 에 '옛 시험용' 주석을 단다. docstring 21-23 은 run_wrist_task 호출 예로 바꾼다.

#### A128. 놓기 동작마다 서보 6개를 읽고 버리고, 그리퍼 각도를 또 따로 읽음

- 위치: robot/place.py:114 `place.grip / grasp.move`
- 심각도: 낮음 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: place() 는 grasp.move 를 7번(비닐은 흔들기 6번 더해 13번) 부르는데 move(grasp.py:125~128)는 매번 arm.read6()(capture_sweep.py:136, 서보 6개를 read_joint 로 하나씩, docstring '약 3~5ms')을 하고 place 는 그 결과를 `cmd, _ =` 또는 버림. 또 다음 move 직전에 grip()(114~130줄)이 arm.read_joint(6)을 다시 읽음 — 바로 앞 move 가 읽은 real[5] 와 같은 시점 값. 140줄의 `cmd, _ = move(...)` 값도 147줄에서 덮어써 안 쓰임.
- 실행 영향: 최종 실행에서 물체마다 지나감. 대략 read6 7~13번(약 0.13~0.4초) + grip 읽기 5번(약 0.02초)이 물체 하나 놓을 때 추가됨. 줄여도 동작은 같음.
- 제안: grip() 이 앞 move 의 real[5] 를 받아 쓰게 하고, 읽은 값을 안 쓰는 이동(흔들기·위로 빠지기 등)은 grasp.send + time.sleep 로 바꾸기. grasp.move 자체는 다른 곳도 쓰므로 그대로 두기.
- 검증 보정: 사실은 맞음. grasp.move(123~127)는 매번 sleep 뒤에 arm.read6() 을 하고(capture_sweep.py:136, 서보 6개를 read_joint 로 하나씩 읽으며 docstring 은 '약 3~5ms'), place 는 그 값을 버림(132~137, 145줄은 반환값을 받지 않고 140줄 cmd 는 147줄에서 덮어씀). 최종 경로에 있는 것도 맞음. 하지만 '의미 있는 시간'으로 보기는 어려움. read6 한 번이 약 20~30ms 라서 물체 하나에 0.15~0.4초인데, plan_place 예상 시간이 4.8초(시험 출력)라 3~8%, 물체 한계 60초로는 1% 미만임. 또 두 가지를 바로잡아야 함. (1) 첫 grip()(132줄)은 place 안에서 앞선 move 가 없으므로 중복이 아님. 중복 읽기는 4번임. (2) read6 시간은 SETTLE_S(0.15초) 뒤에 기다리는 시간으로도 작동함. send+sleep 로 바꾸면 단계마다 실제로 기다리는 시간이 20~30ms 줄어드니, 물체가 흔들리며 놓이는지 로봇에서 확인해야 함.

#### A129. place.py --check 출력과 머리 설명이 지금 bins.json 구조(drop_r, 30cm 넘는 r, 실측 판 높이)와 안 맞음

- 위치: robot/place.py:151 `check / 머리 설명`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 하드웨어 없이 check() 를 돌린 출력: '거리' 열에 색종이 가운데 r(30.5/30.0/32.8)을 보이지만 실제 놓는 거리는 drop_r(29.0/28.75/29.0, plan_place 83줄). 머리 줄 '놓는 높이(잡은 높이 -3 / -1 / 2)'는 세 값 모두 4.0. 끝 줄 '모델 높이에서 책상은 약 -4cm'(163)는 table_floor.json 실측(-2.02 ~ -0.88)과 다름. 머리 설명 19~20줄 예시는 drop_r·drop_z 가 없고 'r … 약 27cm까지 닿음'은 지금 r 30~32.8 과 다름, '(board.py 도 같은 파일)'은 레거시 언급. 31줄 import 의 MIN_Z 도 파일에서 안 쓰임(ast 검사, grep 'MIN_Z' place.py → import 줄만).
- 실행 영향: 최종 실행은 check() 를 지나가지 않음(place 만 씀). 동작 영향 없음.
- 제안: check() 에 drop_r 열을 넣고 '잡은 높이' 열·'-4cm' 문구를 지우기. 머리 설명 예시를 지금 bins.json 키(base, r, drop_r, drop_z, side, rot)로 바꾸기. MIN_Z import 빼기.

#### A130. run_wrist_task 가 auto_grasp 에서 import 하는 SCAN_BASES·TABLE_Z 는 쓰이지 않음

- 위치: robot/run_wrist_task.py:42 `SCAN_BASES, TABLE_Z`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: grep -cw SCAN_BASES robot/run_wrist_task.py → 1, grep -cw TABLE_Z → 1. 둘 다 42 import 줄뿐임. 나머지 import(FRAME_W, MAX_ATTEMPTS, PX_PER_DEG, Episode, Robot, YoloDetector, check_held 등)는 2번 이상 나와 쓰임. SCAN_BASES 는 scan_order·scan_path 안에서만 쓰이고, TABLE_Z 는 table_at 대체값임.
- 실행 영향: 영향 없음.
- 제안: import 목록에서 SCAN_BASES, TABLE_Z 를 뺌. --claude 를 지우면 ClaudeDetector 도 뺌.

#### A131. auto_grasp 에서 가져온 SCAN_BASES·TABLE_Z 를 쓰지 않음

- 위치: robot/run_wrist_task.py:42 `SCAN_BASES, TABLE_Z`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: AST 로 집계(/private/tmp/claude-501/s/750809471502/scratchpad/audit/rwt_names.py)하면 42줄에서 import 한 SCAN_BASES 와 TABLE_Z 는 파일 안에서 읽히는 곳이 0. 다른 파일이 run_wrist_task 에서 가져가는 이름은 obj_xy·default_model(tools/probe_table.py:16), EDGE_KEEP_PX·TASK1_NAME_MAP·default_model(tools/place_calib.py:28), R.default_model·R.YoloDetector·R.TASK1_NAME_MAP(report/final_report_src/clean_fig3.py, fig_cup_replay_mac.py, mem_bench.py)뿐이라 재수출 용도도 아님. 반면 YoloDetector 는 report 스크립트가 R.YoloDetector 로 쓰므로 유지해야 함.
- 실행 영향: 영향 없음.
- 제안: 42줄 import 목록에서 SCAN_BASES 와 TABLE_Z 를 삭제. --claude 를 지우면 ClaudeDetector 도 함께 삭제.

#### A132. 쓰지 않는 import 두 개

- 위치: robot/run_wrist_task.py:42 `SCAN_BASES, TABLE_Z`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: run_wrist_task.py에서 grep -c 결과 SCAN_BASES 1, TABLE_Z 1로, 둘 다 42행 import에만 나옴
- 실행 영향: 없음
- 제안: import 목록에서 뺌

#### A133. 상수 주석에 상단 카메라(쓰지 않는 방식) 기준이 남아 있음

- 위치: robot/run_wrist_task.py:48 `SAME_SPOT_CM`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 48 `SAME_SPOT_CM = 3.0  # 손목 카메라 거리 추정 오차를 생각해 상단 카메라(2cm)보다 넉넉히`. 상단 카메라는 12/07 결정으로 쓰지 않고(docstring 3줄), 비교 대상인 2cm 는 초기 코드 run_task.py 의 값임.
- 실행 영향: 영향 없음.
- 제안: 주석을 '같은 물체로 보는 거리(손목 카메라 거리 추정 오차 고려)' 정도로 바꿈.

#### A134. SKIP_CLS(초코파이 건너뛰기 잔재)가 빈 set 이라 검사 두 곳이 항상 거짓

- 위치: robot/run_wrist_task.py:63 `SKIP_CLS`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 63 `SKIP_CLS = set()`. 62 주석에 '12/13 오전에는 {'other'} 였음'(0103a6b 초코파이 안 잡기 → e58bfb0 에서 set() 으로 바꾸고 TASK1_NAME_MAP 으로 other→vinyl). 쓰는 곳은 197 `n not in SKIP_CLS` 와 224-225 why_not 첫 검사뿐이고 둘 다 항상 거짓.
- 실행 영향: 물체마다 why_not 에서 빈 set 을 검사만 함. 영향 없음. 지워도 동작이 같음.
- 제안: SKIP_CLS 와 197·224-225 의 해당 조건을 삭제.

#### A135. 실행 기록 시각이 두 가지: 결과 폴더 이름은 파이 시계(UTC+8), 정지 기록만 한국 시간으로 바꿔 씀

- 위치: robot/run_wrist_task.py:88 `TaskLog.__init__`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 결과 폴더 이름은 datetime.now() 로 짓습니다: run_wrist_task.py:88(run_%Y%m%d_%H%M%S), auto_grasp.py:1477(ep_), place_calib.py:101, probe_table.py:92·107, capture_sweep.py:328. 파이 시간대는 Asia/Shanghai(UTC+8)라 한국보다 1시간 늦습니다(build_full.js:336, stop_robot.py:126 주석). 그런데 stop_robot.py:126-127 만 time.time()+9h 로 'time_kst' 를 따로 계산합니다. 그래서 같은 사건이 stop_log.jsonl 에는 KST, results/wrist_task/run_* 폴더에는 KST-1h 로 남고, 기록 문서에서 손으로 바꿔 적고 있습니다(report_material.md:865 '12/14 00:29 KST, 파이 시계로는 12/13 23:29').
- 실행 영향: 동작에는 영향이 없습니다. 기록 폴더 이름과 정지 기록, 보고서 시각을 맞춰 볼 때 1시간씩 어긋납니다.
- 제안: 파이 시간대를 Asia/Seoul 로 바꾸거나(timedatectl), 폴더 이름에 쓰는 시각을 stop_robot 처럼 KST 로 고정하는 함수 하나를 두고 모든 기록에서 씁니다.

#### A136. 모델 적재·첫 추론과 Claude 준비가 팔 첫 이동과 겹치지 않고 차례로 일어남

- 위치: robot/run_wrist_task.py:185 `run (시작 준비: YoloDetector, warmup, Robot)`
- 심각도: 낮음 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: 185행 YoloDetector 생성(ultralytics는 NCNN 폴더를 첫 predict 또는 names 접근(auto_grasp.py:283) 때 적재함), 193행 cls_api.warmup()(Task 2, 1~3초), 212행 Robot()(카메라 열기), 첫 look 1.2초 sleep이 모두 순서대로 실행됨. 실측 '모델 적재 + 첫 추론 2.7초'(§6-27)
- 실행 영향: 실행마다 한 번, 시작할 때. Task 1-1 3분 제한에서 약 1%
- 제안: Robot() 초기화·첫 이동·Claude warmup 동안 빈 사진으로 DETECTOR를 스레드에서 한 번 돌려 둠. 실행당 약 1~2초가 줄어듦
- 검증 보정: 185행 YoloDetector 생성, 193행 warmup(Task 2), 212행 Robot(), 첫 look 1.2s가 차례로 실행되는 것은 맞음. 그러나 '모델 적재 + 첫 추론 2.7s'(report/final_report_src/mem_bench.py)는 YoloDetector 생성(auto_grasp.py:283 names 접근 때 NCNN 적재), cv2.imread, 첫 find_objects를 합친 값이고, 적재와 첫 추론이 각각 얼마인지는 재지 않았음. 생성은 이미 185행에서 Robot()보다 먼저 끝나므로, 빈 사진으로 한 번 돌리는 것만으로는 적재 시간을 숨기지 못함.

#### A137. SCAN_ROWS=False(한 줄 둘러보기) 분기와 scan_order 는 도달하지 않음

- 위치: robot/run_wrist_task.py:265 `ag.SCAN_ROWS / ag.scan_order`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: auto_grasp.py:58 `SCAN_ROWS = True` 는 상수이고 다른 곳에서 바꾸지 않음(`grep -rn SCAN_ROWS` 결과 대입은 58 한 곳). 그래서 265 의 `else ag.scan_order(...)`, 284 의 `else 2`, 286 의 '두 번' 문구는 실행되지 않고, 269 의 `ag.SCAN_ROWS and` 는 항상 참임. scan_order(auto_grasp.py:1312)는 저장소 전체에서 이 265 에서만 불림(unref.txt 에도 EXTERNAL-ONLY 로 나옴). 그래서 간접적으로 죽은 함수임.
- 실행 영향: 최종 실행은 항상 scan_cycle 쪽으로 감. 지워도 동작이 같음.
- 제안: 265·269·284·286 의 SCAN_ROWS 분기를 정리하고 scan_order 를 삭제(예전 방식으로 되돌릴 계획이 없다면).

#### A138. 가운데 맞추기에서 돌리지 않은 라운드는 같은 사진에 YOLO 를 한 번 더 돌림 (near_y 가 달라 캐시가 빗나감)

- 위치: robot/run_wrist_task.py:322 `find_objects(img, ag.NEAR_Y_CENTER, ...)`
- 심각도: 낮음 · 분류: 성능 · 판정: 부분적으로 맞음
- 근거: find_objects 캐시(auto_grasp.py:446-462)는 '같은 사진 + 변환된 near_y' 가 같아야 맞음. near_y 는 min(인자, r_to_y(R_KEEP_MAX(NEAR_Y_CENTER 면 +1) - dr)) 로 바뀌는데, 지금 calib 표로 계산하면 가까운 줄은 NEAR_Y→-88, NEAR_Y_CENTER→-119, 먼 줄은 35 / 3 임(rwt_import.py 출력). 둘러보기는 NEAR_Y 로, 322 는 NEAR_Y_CENTER 로 부름. 그래서 목표가 처음부터 가운데 15px 안(auto_grasp.py:1420)이거나 '가운데로 돌리면 못 찾음 → 지금 화면에서 계획'(1436)인 라운드는 같은 사진에 YOLO 추론(주석 59줄: 파이 NCNN 109ms)과 fg_mask·sheet_mask·윤곽 계산을 다시 함. 가까운 줄에서는 두 near_y 가 모두 음수라 걸러진 결과도 같음. 돌린 경우에는 match() 가 같은 사진을 NEAR_Y_CENTER 로 불러 캐시가 맞음. 덧붙여 NEAR_Y(245)·NEAR_Y_CENTER(215)의 숫자는 R_KEEP_MAX 기준에 항상 밀려 의미가 없고, 지금은 '1cm 더' 표시로만 쓰임(옛 화면 아래끝 한계의 잔재).
- 실행 영향: 해당 라운드마다 파이에서 약 0.1초 이상 낭비(추정). 결과는 같으므로 고쳐도 동작은 같음.
- 제안: detect_objects_yolo 의 det(img) 결과를 사진 기준으로만 캐시하고 near_y 거르기는 그 뒤에 하거나, 322 에서 find_and_center 가 이미 구한 물체 목록을 넘겨받아 씀. NEAR_Y/NEAR_Y_CENTER 는 R_KEEP_MAX 여유값 하나로 정리.
- 검증 보정: 핵심 주장은 맞습니다. find_objects 캐시(auto_grasp.py:455-462)는 바꾼 near_y 가 같아야 맞습니다. rwt_import.py 를 다시 돌린 결과 가까운 줄은 NEAR_Y→-88, NEAR_Y_CENTER→-119 이고, 먼 줄은 35 와 3 입니다. 둘러보기는 NEAR_Y 로 부르고(1370, 1373, 1395) 322 는 NEAR_Y_CENTER 로 부릅니다. 그래서 돌리지 않은 라운드는 같은 사진에 YOLO 와 fg_mask·sheet_mask 를 다시 돌립니다. 처음부터 15px 안(1420)인 경우, 1436 '지금 화면에서 계획', 1422 nb==b 가 그런 라운드입니다. 돌린 경우는 match(1411)가 NEAR_Y_CENTER 로 마지막에 불러 캐시가 맞습니다. 다만 비용은 파이에서 라운드당 0.1~0.2초 정도로, 물체 하나 30~60초의 1% 미만입니다. 그리고 덧붙인 'NEAR_Y·NEAR_Y_CENTER 숫자는 의미가 없다, R_KEEP_MAX 여유값 하나로 정리'는 최종 YOLO 경로에서만 맞습니다. detect_objects(img) 를 기본값 NEAR_Y=245 로 직접 부르는 곳이 있습니다(hold_iou 1256-1257, capture_dataset.py:99, run_task.py:196). train/label/compare_rule_yolo.py:110·118 은 ag.NEAR_Y 를 직접 읽습니다. find_objects:456 은 `near_y == NEAR_Y_CENTER` 를 '1cm 더' 표시로 씁니다.

#### A139. 들여쓰기 불일치, grasp 모듈을 세 곳에서 따로 import

- 위치: robot/run_wrist_task.py:431 `grasp(...) 호출 / from grasp import`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 430 `else:` 는 16칸인데 그 아래 431 `res = grasp(` 은 18칸으로, 파일의 다른 블록(4칸 단위)과 다름. grasp 모듈은 173(`Unreachable, grasp`), 427(`grasp_side`, 반복문 안), 513(`REST_GRIP`, finally 안) 세 곳에서 따로 import 함. auto_grasp 가 맨 위(auto_grasp.py:40)에서 이미 grasp 를 import 하므로 늦게 불러서 얻는 이득이 없음.
- 실행 영향: 영향 없음(파이썬은 이 들여쓰기를 허용하고, 모듈 import 는 캐시됨).
- 제안: 431 블록을 4칸 들여쓰기로 맞추고 grasp 관련 import 를 run() 맨 앞이나 파일 맨 위 한 곳으로 모음.

#### A140. Claude가 검출까지 하던 --claude 경로가 최종 진입점에 남아 있음

- 위치: robot/run_wrist_task.py:537 `--claude, ClaudeDetector`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: run_wrist_task.py:537 --claude 인자, 175-187·211행 분기, 42행 import. auto_grasp.py:293-348 ClaudeDetector는 사진을 파일로 내고 사람이나 Claude의 json 답을 최대 900초 기다리며 3종만 앎. find_and_center 1376·1392-1393행 prefill 분기도 있음. 최종 명령(docstring 7-12행)은 --claude를 쓰지 않고, Task 2는 claude_cls를 씀. ClaudeDetector.__call__(img)는 인자가 하나라서 stay_px의 DETECTOR(img, 0.25) 호출과 맞지 않음. check_held의 isinstance 분기 덕에 지금은 드러나지 않음
- 실행 영향: Task 1·2에서는 hasattr 검사만 하고 비용은 무시할 만함. 지워도 동작은 같음
- 제안: --claude 인자·분기와 ClaudeDetector·prefill 분기를 지우거나 legacy로 옮김

### B. robot/tools — 10개 (높음 2, 중간 4, 낮음 4)

#### B1. 최종 모델(4종 seg, NCNN)로는 비교 도구가 깨지거나 '종류 맞음'이 항상 0 으로 나옴

- 위치: robot/tools/compare_models.py:43 `main (YOLO(path), ours, COCO_MAP)`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: (1) :43 `YOLO(os.path.expanduser(path))` 에 task 를 안 넘기고 :47 imgsz=640. train/label/records/pi_compat_v5d_c4_rb.md:26 '파이 ultralytics 8.3.253, rb NCNN, task 지정 안 함 → detect로 열려 KeyError: 17'. 로봇 코드는 auto_grasp.py:263-282 에서 metadata.yaml 의 task 를 읽고 NCNN 이면 imgsz (480,640) 으로 엶. (2) :44 `ours = set(m.names.values()) <= OURS`(OURS={'paper','vinyl','plastic'}). 최종 모델 metadata.yaml names = {0 paper, 1 vinyl, 2 plastic, 3 other} → ours=False → :60 `pred = COCO_MAP.get(lab)` → None. best.pt 로 직접 계산해 확인: ours False, pred('paper')=None → 종류 맞음 0/30 으로 출력됨. (3) 정답은 results/claude_req/req_001·006·009.json(12/11 --claude 방식 ClaudeDetector 답, records/field_test_20261211.md:93)과 results/wrist_task/run_20261211_135214 사진으로, 12/11 ~/choi/dofbot 의 results 에 있음. dofbot_task2 의 results 는 따로라서 dofbot_task2 에서 돌리면 :39 open 에서 FileNotFoundError 가 날 가능성 큼(ssh 금지로 확인 못 함). 같은 일을 제대로 하는 train/label/ncnn_parity.py:51 `YOLO(a.ncnn, task=task)` 가 있음.
- 실행 영향: 최종 실행 경로에는 없음(어디서도 import 안 함, git grep 결과 자기 파일 머리말에만 이름이 나옴). 도구로 쓰면 최종 모델에 대해 틀린 숫자를 내거나 멈춤.
- 제안: 12/11 --claude 정답(3종 30개)에 묶인 옛 도구이므로 삭제하거나 '기록용'으로 표시. 살린다면 auto_grasp.YoloDetector 로 열고(task·imgsz 처리 재사용) 'other' 는 TASK1_NAME_MAP 으로 바꿔 비교.

#### B2. 비상 정지 도구가 본 코드(dofbot_task2)가 아닌 복구용 폴더(~/choi/dofbot)의 모듈을 불러오고 기록도 거기에 씀

- 위치: robot/tools/stop_robot.py:92 `sys.path.insert(~/choi/dofbot), LOG`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: stop_robot.py:92 `sys.path.insert(0, os.path.expanduser('~/choi/dofbot'))`, :94-95 `from capture_sweep import Arm`, `from arm_ik import fk, ik`, :99 `LOG = ~/choi/dofbot/results/stop_log.jsonl`. 머리말 :5-8 사용법도 `/home/pi/choi/dofbot/tools/stop_robot.py`. 그런데 README.md:17 과 report/final_report_src/build_full.js:334 는 `ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py` 로 쓰라고 함(README.md:8·20: dofbot_task2 = robot/ = 본 코드, ~/choi/dofbot 은 12/13 오후 상태로 멈춘 복구용). 같은 tools 안의 place_calib.py:20 과 compare_models.py:20 은 `os.path.dirname(os.path.dirname(os.path.abspath(__file__)))` 로 자기 위치 기준이라 이 문제가 없음. 프로세스 강제 종료(:72-90)가 import(:93-95)보다 먼저 일어남.
- 실행 영향: run_wrist_task Task 1/--task2 실행 자체는 이 파일을 지나지 않지만, README 가 최종 실행 명령과 함께 안내하는 비상 정지 도구임. 지금은 dofbot_task2 에서 실행해도 복구용 폴더의 capture_sweep·arm_ik 로 팔을 움직이고(두 모듈이 거의 안 바뀌어 동작은 함) 멈춘 위치 기록은 dofbot_task2/results 가 아닌 dofbot/results 에 쌓임. 복구용 폴더를 지우거나 이름을 바꾸거나 저장소를 다른 곳에 받으면, 프로그램을 죽인 뒤 ModuleNotFoundError 로 끝나서 그리퍼 벌림·4cm 올림·기본자세 복귀가 안 됨. 12/13 에 고친 '멈춘 자세에서 그리퍼가 판을 계속 미는' 문제가 다시 생김.
- 제안: HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) 로 바꾸고 sys.path·LOG 를 HERE 기준으로. 머리말 :5-8 의 경로를 dofbot_task2 로 고침. (PLACES 정규식 'choi/dofbot' 은 dofbot_task2 도 포함하므로 그대로 둬도 됨)

#### B3. 그리퍼 시험 도구가 복구용 폴더의 grasp.py(옛 close_grip)를 시험함

- 위치: robot/tools/grip_test.py:14 `HERE`
- 심각도: 중간 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: grip_test.py:14 `HERE = os.path.expanduser('~/choi/dofbot')`, :15 sys.path 에 넣고 :16 `import grasp as G`, :17 `from capture_sweep import Arm`. 머리말 :5-7 도 `ssh dofbot ~/choi/dofbot/tools/grip_test.py`. 본 코드는 ~/choi/dofbot_task2(README.md:8). 최종 grasp.close_grip 은 12/13 오후 이후 level·relax·settle_hold 가 들어간 판(grasp.py:165)인데, 복구용 폴더는 12/13 오후 상태로 멈춰 있음.
- 실행 영향: 최종 실행에는 영향 없음. 하지만 dofbot_task2 에서 이 도구를 돌려도 실제로는 복구용 폴더의 close_grip·HOLD_EXTRA 를 시험하게 되어 결과가 최종 코드와 다를 수 있고, 복구용 폴더가 없어지면 ImportError.
- 제안: place_calib.py:20 처럼 HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) 로 바꾸고 머리말 경로를 고침.
- 검증 보정: grip_test.py:14-17 이 ~/choi/dofbot 에서 grasp·capture_sweep 을 불러오는 것과 머리말 :5-7 경로는 맞다. 하지만 '옛 close_grip 을 시험해 결과가 최종 코드와 다를 수 있다'는 틀렸다. 복구용 폴더 상태(c4fb93e, report_material.md:562)의 grasp.py 와 HEAD 를 AST 로 대조하면 close_grip 의 차이는 level·relax 인자와 그 분기(d35f1fe, 29799b7)뿐이다. grip_test.py:41 은 level·relax 없이 hold 만 넘기므로 실행되는 코드가 같다. HOLD_EXTRA, GRIP_OPEN, REST_GRIP, GRIP_* 상수도 바뀌지 않았다. 남는 문제는 복구용 폴더가 없어지면 ImportError 가 나는 것과 경로가 일관되지 않은 것뿐이다.

#### B4. 신호 폴더 /tmp/rbtest 를 만들지 않아, 파이를 재부팅한 뒤에는 팔을 움직인 다음 바로 FileNotFoundError

- 위치: robot/tools/place_calib.py:112 `WAITING, GO, wait_go`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: :30-31 GO='/tmp/rbtest/calib_go', WAITING='/tmp/rbtest/calib_waiting'. :110 에서 팔을 끼우는 높이로 옮기고 그리퍼를 연 뒤 :112 `open(WAITING, 'w').close()`. /tmp/rbtest 를 만드는 코드가 없음(git grep 'rbtest': place_calib.py 와 stop_robot.py:21 정규식, report 그림 스크립트뿐. place_calib 의 makedirs 는 :102 run_dir 만). /tmp 는 재부팅 때 비워짐. 예외가 나면 finally :159 는 카메라만 닫음. 나머지 분석 부분은 지금 모듈과 맞음: analyze() 를 최종 모델 best.pt 로 손목 사진 3장에 돌려 find_objects·choose_plan·draw_plan·y_to_r·r_to_y 호출이 정상 동작함을 확인.
- 실행 영향: 최종 실행에는 영향 없음(어디서도 import 안 함). 이 도구를 재부팅 후 처음 쓰면 팔이 그리퍼를 벌린 자세로 선 채 멈춤.
- 제안: main 시작에 os.makedirs(os.path.dirname(GO), exist_ok=True) 추가.

#### B5. probe_table 은 자 실측으로 대체된 옛 탐침 방식이고, 머리말의 '책상 - 0.5cm' 바닥 한계 설명도 지금 grasp 와 다름

- 위치: robot/tools/probe_table.py:7 `probe, 모듈 머리말`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 머리말 :7 '결과로 table_floor.json 을 만들면 grasp.py 가 책상 - 0.5cm 보다 낮게는 명령하지 않음'. 그러나 (1) 이 도구는 table_floor.json 을 만들지 않고 results/table_probe_*.json 만 씀(:107). (2) table_floor.json:4-5 '12/13 오후 사용자 자 실측 … 예전 값(탐침, 판을 눌러서 잼)은 몸통이 들려 1~1.6cm 낮게 재졌음: results/table_probe_20261213_122523.json'. (3) grasp.py:78 FLOOR_MARGIN '(12/13 오후부터 안 씀: 바닥 한계는 책상 + GRIP_CLEAR)', grasp.py:343 '판을 눌러서 닿음을 확인하지 않음. 바닥 한계 = 판 + GRIP_CLEAR (예전: 판 - FLOOR_MARGIN)'. (4) probe() :36 바닥 = plan_descent 의 floor = MIN_Z(-5). 가짜 팔로 돌려 보니 r 14 에서 -5.0 까지 22단계 내려감(판은 약 -1.7) → 판을 누르는 방식 그대로. grasp.py:75 주석 '(tools/probe_table.py → table_floor.json)' 과 README.md:68 '판 높이 실측'도 같은 오해를 부름. report/final_report_src/build_full.js:233 은 '1~1.6 cm 낮게 재진 것이 오후에 밝혀짐'으로 바르게 적음.
- 실행 영향: 최종 실행은 이 파일을 지나지 않음(git grep: 어디서도 import 안 함). 다시 돌리면 판을 눌러 몸통이 들리는 옛 방식으로 잼.
- 제안: 기록용으로 남길 거면 머리말에 '12/13 오전 방식, 값이 1~1.6cm 낮게 나와 자 실측으로 대체' 라고 적고 :7 줄을 지움. grasp.py:75 주석과 README.md:68 설명도 함께 고침. 안 쓸 거면 삭제.

#### B6. 판 높이 탐침 도구도 ~/choi/dofbot 고정 경로로 옛 grasp·auto_grasp·run_wrist_task 를 불러옴

- 위치: robot/tools/probe_table.py:12 `HERE`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: probe_table.py:12 `HERE = os.path.expanduser('~/choi/dofbot')`, :14-16 `import grasp as G`, `import auto_grasp as ag`, `from run_wrist_task import obj_xy, default_model`, :107 결과도 HERE/results 에 저장. 머리말 :5-6, :8 도 ~/choi/dofbot 경로. 이름·인자 자체는 지금 모듈과 맞음(AST 점검: G.plan_descent/GAP_CM/MIN_Z/GRIP_OPEN/hover_z/move/lift_by_block, ag.Robot/DETECTOR/YoloDetector/load_table/SCAN_BASES/find_objects 모두 존재. 가짜 팔(Arm(dry=True))로 probe() 를 돌려 호출이 맞는 것 확인).
- 실행 영향: 최종 실행에는 영향 없음. dofbot_task2 에서 돌려도 복구용 폴더 코드로 재고 거기에 기록함. 복구용 폴더가 없으면 ImportError.
- 제안: HERE 를 파일 위치 기준(dirname(dirname(abspath(__file__))))으로. 아래 '옛 바닥 한계' 항목과 함께 정리.

#### B7. 머리말의 '+25 로 쥠' 이 지금 기본값(HOLD_EXTRA 15)과 다름

- 위치: robot/tools/grip_test.py:5 `모듈 머리말`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: grip_test.py:5 '열고 5초 뒤 닫음, +25 로 3초 쥔 뒤 엶'. 그러나 :23 기본값은 G.HOLD_EXTRA 이고 grasp.py:58 `HOLD_EXTRA = 15  # 12/13 25 → 15`. 가짜 팔로 close_grip 호출 시 HOLD_EXTRA 15 확인.
- 실행 영향: 없음.
- 제안: 머리말을 '+HOLD_EXTRA(지금 15)'로 고침.

#### B8. 실행 권한이 있는데 shebang 이 시스템 python3 라서 직접 실행하면 ultralytics 없는 파이썬으로 돌 수 있음

- 위치: robot/tools/place_calib.py:1 `shebang`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: place_calib.py:1 `#!/usr/bin/env python3`, 파일 권한 -rwxr-xr-x, 머리말 :11 '쓰는 법: place_calib.py …'. 같은 폴더의 stop_robot.py:1, probe_table.py:1, grip_test.py:1 은 `#!/home/pi/choi/.venv-yolo11/bin/python`. pi_compat_v5d_c4_rb.md:14 'ultralytics 는 가상환경 ~/choi/.venv-yolo11'. (시스템 python3 에 ultralytics 가 있는지는 ssh 금지로 확인 못 함)
- 실행 영향: 없음.
- 제안: 다른 도구와 같은 venv shebang 으로 맞추거나 머리말에 $PY 로 실행하라고 적음.

#### B9. '조금씩 내려가며 lift_by_block 로 닿음 판정' 반복이 grasp.grasp·probe_table·place_calib 세 곳에 기준값이 다르게 있음

- 위치: robot/tools/place_calib.py:122 `main 내려가기 반복, probe_table.probe`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: place_calib.py:122-135(STEP 0.5, CONTACT_DZ 0.4 :34, 첫 단계 dz 를 기준으로 2회 연속), probe_table.py:41-60(STEP 0.2, 처음 4단계 중앙값을 치우침으로 빼고 HIT_DZ 0.5 2회 연속), grasp.py:39 CONTACT_DZ 0.5 로 grasp() 안에서 같은 판정. 세 곳 모두 grasp.lift_by_block 을 부름.
- 실행 영향: 최종 실행은 grasp.grasp 만 씀. 도구 둘은 영향 없음.
- 제안: 도구를 남긴다면 grasp 에 '한 단계 내려가 닿음 여부'를 돌려주는 작은 함수를 두고 재사용. 도구를 기록용으로만 둔다면 그대로 두되 주석으로 차이를 밝힘.

#### B10. --dry 는 '팔에 손대지 않음'이라 했지만 Arm() 생성 때 토크 켜기 명령을 보내고, 돌고 있는 프로그램과 같은 I2C 를 동시에 씀

- 위치: robot/tools/stop_robot.py:7 `dry`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 머리말 :7 '--dry 팔·프로그램에 손대지 않고 무엇을 할지만 출력'. 그러나 :113 `arm = Arm()` → capture_sweep.py:113 `self.dev.Arm_serial_set_torque(1)` 를 항상 보내고 :114 read_all 로 6관절을 읽음. --dry 에서는 프로그램을 죽이지 않으므로(:77-78) 로봇 프로그램이 도는 중에 두 프로세스가 같은 서보 버스를 씀.
- 실행 영향: 최종 실행 자체와는 무관. --dry 점검 중 실행 중인 프로그램의 서보 읽기가 가끔 None 이 될 수 있음.
- 제안: --dry 일 때는 Arm 을 만들지 않고 각도 읽기도 건너뛰거나, 머리말을 '각도는 읽음'으로 고침.

### C. robot 초기 개발 코드 — 9개 (높음 0, 중간 2, 낮음 7)

#### C1. robot/ 이동으로 기본 저장 폴더가 robot/train/raw 로 바뀌었고, 이 폴더는 .gitignore 에 걸리지 않음

- 위치: robot/capture_dataset.py:253 `main (raw 기본값)`
- 심각도: 중간 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: :37 HERE = 파일이 있는 폴더, :253 `default=os.path.join(HERE, 'train', 'raw')`. git log 9021fd5 'R100 capture_dataset.py → robot/capture_dataset.py' 로 12/15 이동 → 기본값이 저장소 루트 train/raw 에서 robot/train/raw 로 바뀜. 머리말 :17 은 'train/build_dataset.py 입력 형식'(train/build_dataset.py 는 루트 train/ 에 있음). `git check-ignore -v` 결과: train/raw/scene_0001/top.jpg 는 .gitignore:13 'train/raw/' 에 걸리지만 robot/train/raw/scene_0001/top.jpg 는 안 걸림(가운데 / 가 있는 패턴이라 루트 기준). 이름·인자는 지금 모듈과 맞음(auto_grasp.detect_objects, capture_sweep.Arm, detect_yolo.open_camera 존재, import 성공).
- 실행 영향: 최종 실행과 무관(run_task.py:276 만 import). 파이 폴더 구성은 그대로라 파이에서는 같지만, 저장소에서 실행하면 수백 장 사진이 git 추적 대상 폴더에 쌓임.
- 제안: 기본값을 os.path.join(HERE, '..', 'train', 'raw') 로 하거나 raw 인자를 필수로. 또는 초기 코드 전체를 정리할 때 함께 삭제.
- 검증 보정: 사실 자체는 맞다. capture_dataset.py:37 HERE 는 파일이 있는 폴더이고 :253 기본값은 HERE/train/raw 다. git show 9021fd5 로 R100 이동이 확인되고, git check-ignore 결과 루트 train/raw/ 는 .gitignore:13 에 걸리지만 robot/train/raw/... 는 걸리지 않는다. 그러나 영향은 과장되었다. capture() 는 :180 에서 항상 TopCamera(args.top_dev) 를 만든다(기본 CSI picamera2). 12/07 이후 상단 카메라가 없으므로 사진을 찍기 전에 실패한다. label 모드는 기본 경로가 없으니 읽을 것이 없다. 파이 폴더(dofbot_task2)는 평평한 구성이라 경로도 예전과 같다. 현실적으로 사진이 쌓일 일이 거의 없다.

#### C2. 상단 카메라 방식 실행 파일과 그것만 쓰는 board.py·TopCamera 가 통째로 죽은 코드 (API 는 맞지만 하드웨어·모델이 없어 실행 불가)

- 위치: robot/run_task.py:276 `run_task.py 전체 (+ board.py, capture_dataset.TopCamera/PARK)`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: git grep: run_task 를 import 하는 곳 없음(report/final_report_src/build_full.js:216 표 글자뿐). board.py 는 run_task.py:34 에서만, capture_dataset 은 run_task.py:276 에서만 import. API 점검: run_task 가 가져오는 auto_grasp 13개·grasp 3개·place 2개·board 3개·capture_dataset 2개·capture_sweep·arm_ik 이름이 모두 존재(AST), 하드웨어 대체 모듈로 import 성공. make_plan 을 가짜 물체로 돌려 plan_descent·grip_angle·grip_gap 호출이 정상(mode vertical, open 109, close 129), refine_with_wrist 가 쓰는 choose_plan(detect_objects(img), …) 도 규칙 물체로 동작하고 반환 키(base,r,wrist,mode,tilt,open,gap_cm,width_cm,skip)가 모두 있음. grasp(…, safe, open_angle, gap_cm, known_top, log) 인자와 res['grip_real'], place(arm,res,cls,bins,log) 도 맞음. 실행이 막히는 곳은 :278 TopCamera(picamera2 + CSI 상단 카메라, 12/07 에 안 쓰기로 함, README.md:77)와 --model 상단 카메라용 736x960 detect NCNN(train/export_ncnn.py:9, 저장소·파이에 없음). 옛 방식 잔재: :196 규칙 검출 detect_objects, :245 known_top=TABLE_Z(-4) + 높이(지금은 table_floor.json/table_at).
- 실행 영향: 최종 실행은 이 파일들을 전혀 지나지 않음. 지워도 run_wrist_task 동작은 같음.
- 제안: README 에 '기록으로 둠'이라 적혀 있으니 legacy/ 폴더로 옮기거나 삭제(run_task.py, board.py 함께). 남긴다면 머리말에 '상단 카메라 없음 → 실행 불가'를 적음.

#### C3. arm_step 이 grasp.py·place.py 와 같은 results/step_state.json 을 다른 뜻으로 덮어씀

- 위치: robot/arm_step.py:23 `STATE`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: arm_step.py:23 STATE='results/step_state.json'(마지막 명령 각도), :66-67 덮어씀. grasp.py:459 도 들어올린 뒤 명령 각도를 같은 파일에 쓰고, place.py:178 main 은 이 파일을 'grasp.py 가 들어올린 뒤 저장한 각도'로 읽음(place.py:6). arm_step 을 그 사이 돌리면 place.py 시험이 arm_step 각도로 놓음. :71·79 COCO yolov8n Detector 사용(옛 방식). results/ 가 없으면 :66 open 에서 FileNotFoundError(팔은 이미 움직인 뒤). API 는 맞음(import 성공).
- 실행 영향: 최종 실행과 무관(run_wrist_task 는 place.main 을 안 씀).
- 제안: 초기 코드로 정리하거나, 남긴다면 파일 이름을 arm_step_state.json 으로 분리.
- 검증 보정: 같은 파일을 쓰는 것은 맞다(arm_step.py:23·66-67, grasp.py:458-460, place.py:178). 하지만 '다른 뜻으로 덮어씀'은 틀렸다. 세 곳 모두 '마지막으로 명령한 6관절 각도'라는 같은 뜻으로 쓴다. arm_step.py:39-43 은 이 파일을 '읽기 실패한 관절의 마지막 명령값'으로 읽는다. grasp 뒤에 arm_step 으로 팔을 옮겼다면 파일이 실제 팔 자세를 담게 되므로, place.py main 이 그 값을 쓰는 것이 오히려 맞다. 맞는 부분: results/ 가 없으면 :65 write6 다음 :66 open 에서 FileNotFoundError 가 나고, 이동이 없을 때도 :88 open 에서 같은 오류가 난다(makedirs 없음). :71·79 COCO Detector 도 맞다. 진짜 엇갈림은 반대쪽에 있다. 최종 실행은 grasp 가 들어올린 각도만 쓰고 place·기본자세 복귀 뒤에는 갱신하지 않는다. 그래서 arm_step 이 대체값으로 읽는 각도가 낡아 있다.

#### C4. board.py 의 색종이 기본값·bins.json 읽기가 place.py 와 중복, 없는 파일(06_calibrate_lens.py)을 가리키는 주석

- 위치: robot/board.py:39 `DEFAULT_PAPERS, load_papers`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: board.py:39-43 DEFAULT_PAPERS 와 place.py:36-40 DEFAULT_BINS 가 같은 예시 값(150/25 blue, 30/25 green, 90/27 red), board.py:56 load_papers 와 place.py:50 load_bins 가 같은 bins.json 을 읽음. board.py:50 주석 '06_calibrate_lens.py 로 실측하면 교체' → git grep 결과 이 이름은 이 줄에만 있음(파일 없음). board.py 는 run_task.py:34 에서만 import. API 는 맞음: 지금 bins.json(side 5.0, rot ±47, drop_r 등 추가 키)으로 Board()·paper_corners_xy 가 정상 계산됨(시험).
- 실행 영향: 최종 실행과 무관.
- 제안: run_task.py 와 함께 삭제하거나 legacy 로 옮김. 남긴다면 place.load_bins 를 재사용.

#### C5. 카메라 경로를 세 번째로 복사한 확인 스크립트, 실제 실행과 다른 카메라 설정으로 찍음

- 위치: robot/cam_test.py:3 `CAM`
- 심각도: 낮음 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: cam_test.py:3 CAM 경로가 detect_yolo.py:28 CAM_PATH, capture_sweep.py:50 CAM_INDEX 와 같은 문자열. 실제 실행이 쓰는 detect_yolo.open_camera 는 v4l2-ctl 로 밝기·대비를 되돌리는데(detect_yolo.py:30-32, :63-67) cam_test 는 이를 안 해서 사진이 다르게 나옴. `python3 detect_yolo.py --once` 가 같은 확인을 설정 포함해서 함. __main__ 가드 없이 최상위에서 카메라를 엶.
- 실행 영향: 최종 실행과 무관(어디서도 import 안 함).
- 제안: 삭제하거나 detect_yolo.open_camera 를 불러 한 장 저장하도록 바꿈.
- 검증 보정: cam_test.py:3 CAM 문자열이 detect_yolo.py:28 CAM_PATH, capture_sweep.py:50 CAM_INDEX 와 같다. __main__ 가드 없이 최상위에서 카메라를 연다. 어디서도 import 하지 않는다. 모두 맞다. 다만 두 가지는 바로잡아야 한다. (1) '사진이 다르게 나옴'은 '다를 수 있음'이다. v4l2-ctl 설정은 장치에 남으므로, 부팅 뒤 open_camera 가 한 번이라도 돌았다면 같은 설정으로 찍히고, Yahboom 앱이 바꾼 상태일 때만 다르다. (2) 대안으로 든 `detect_yolo.py --once` 는 COCO yolov8n(models/yolov8n.pt) Detector 를 불러야 하는 main 이다. 그런데 idx 8 제안은 Detector·main 을 정리하라고 하므로 두 제안이 서로 맞지 않는다.

#### C6. 상단 카메라 촬영·규칙 자동 라벨·3종 클래스 등 옛 방식만 담은 파일, 관찰 자세 값은 auto_grasp 와 중복

- 위치: robot/capture_dataset.py:48 `TopCamera, blobs_wrist, NAMES, WRIST_BASES, OBS, PARK`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: :48 TopCamera(CSI 상단 카메라, 12/07 이후 안 씀), :98 blobs_wrist 는 규칙 검출 auto_grasp.detect_objects 사용(train/label/records/compare_v1.md: 규칙 방식은 흰 종이·투명 비닐을 절반 넘게 놓침), :38 NAMES 3종(최종 모델은 other 포함 4종, metadata.yaml names), :40 WRIST_BASES=[45..135] 와 :41 OBS=(120,0,1,90,10) 은 auto_grasp.py:55 SCAN_BASES, :47-48 OBS/OBS_WRIST/OBS_GRIP 을 손으로 베낀 값. 학습 데이터는 이후 capture_sweep·train/label 흐름으로 만들었음(README 표).
- 실행 영향: 최종 실행과 무관. TopCamera·PARK 는 죽은 run_task.py 만 씀.
- 제안: run_task.py·board.py 와 함께 legacy 로 옮기거나 삭제.

#### C7. '관찰 자세' REST 가 옛 자세 [90,150,0,0,90,90] 그대로

- 위치: robot/jog_arm.py:36 `REST`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: :36 `REST = [90, 150, 0, 0, 90, 90]  # 관찰 자세 (책상을 내려다봄)`. 지금 관찰 자세는 [90,120,0,1,90,10](auto_grasp.py:47-48 OBS·OBS_WRIST·OBS_GRIP, stop_robot.py:97 HOME). 'z' 키(:170-172)가 이 옛 자세로 감. 또 머리말 :18 'ESC도 가능' 은 창 모드에서만 됨: capture_sweep.py:301 터미널 입력은 '\x1b' 가 있으면 None 을 돌려 jog_arm.py:184 에 도달하지 않음. API 는 맞음(capture_sweep.Arm(dry)·Keys(gui)·LIMITS·clamp, detect_yolo.draw/open_camera/Detector, scan_detect.FakeCam 모두 존재, import 성공).
- 실행 영향: 최종 실행과 무관(어디서도 import 안 함).
- 제안: 남긴다면 REST 를 auto_grasp 의 관찰 자세로 바꾸고 주석을 고침. 아니면 초기 코드와 함께 정리.

#### C8. 쓰지 않는 import 를 noqa 로 남겨 둠

- 위치: robot/run_task.py:31 `descent_plan (import)`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: run_task.py:31 `from arm_ik import descent_plan  # noqa: F401  (grasp.plan_descent 가 씀)`. run_task.py 안에서 descent_plan 을 부르는 곳 없음(plan_descent 는 :35 grasp 에서 따로 import). grasp.py 는 스스로 arm_ik 를 import 하므로 여기서 가져올 이유가 없음.
- 실행 영향: 없음(죽은 파일).
- 제안: 줄 삭제(또는 파일 자체 정리).

#### C9. 옛 쉬는 자세(150,0,0)·COCO yolov8n 으로 도는 초기 둘러보기, FakeCam 만 jog_arm 이 빌려 씀

- 위치: robot/scan_detect.py:35 `TILTS, SCAN_BASE, FakeCam`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: :33-39 TILTS '(150,0,0) 지금 쉬는 자세' 와 :31 SCAN_BASE (45,120) 은 지금 둘러보기(auto_grasp.py:47 OBS (120,0,1), :55 SCAN_BASES 45~135, ㄹ 두 줄)와 다름. :105 Detector(conf) 는 detect_yolo.MODEL_PATH=models/yolov8n.pt(COCO). git grep: scan_detect 를 쓰는 곳은 jog_arm.py:102 `from scan_detect import FakeCam`(--dry 일 때만)뿐. API 는 맞음(capture_sweep Arm/LIMITS/clamp, detect_yolo Detector/draw/open_camera/print_dets, Detection.to_dict 존재, import 성공).
- 실행 영향: 최종 실행과 무관.
- 제안: 초기 코드로 정리. jog_arm 을 남기면 FakeCam 을 jog_arm 안으로 옮김.

### D. train/ — 41개 (높음 5, 중간 11, 낮음 25)

#### D1. --check-image 가 NCNN 을 task='detect' 로 열어 최종 seg 모델 변환 확인이 엉터리로 나옴

- 위치: train/export_ncnn.py:58 `main (--check-image)`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: export_ncnn.py:58 `YOLO(str(out / name), task='detect')`, docstring 17줄도 '파이에서 쓰기: task="detect"' 로 안내. 최종 모델(v5d_c4_rb)은 YOLO11n-seg. records/interim_model_v5d_c3_ep82.md:34-41 '찾은 문제: seg 모델 NCNN을 detect로 열면 결과가 엉망(마스크 계수 32개를 종류로 읽음, 종류 번호 13·17·25, 신뢰도>1)', pi_compat_v5d_c4_rb.md:26·39 'detect로 열려 KeyError: 17'. ultralytics DetectionPredictor.postprocess 는 task=='detect' 이면 nc=0 으로 NMS 해서 출력 채널 4+4+32 를 모두 종류 점수로 읽음(scratchpad yv 의 ultralytics 소스 확인). 이 스크립트는 최종 변환에 실제로 쓰임(interim_model_v5d_c3_ep82.md:29 `python export_ncnn.py ... --sizes 480x640_ncnn_model`). 같은 일을 올바르게 하는 ncnn_parity.py(label/ncnn_parity.py:8 'metadata.yaml 의 task') 가 따로 생겨 중복이기도 함.
- 실행 영향: run_wrist_task(Task1/--task2)는 이 파일을 지나지 않음. 변환 자체(.param/.bin 생성)는 정상이고, 변환 확인 옵션의 출력과 docstring 안내만 틀림. 안내대로 task='detect' 로 열면 로봇 코드에서 KeyError 가 났던 문제를 다시 부름.
- 제안: --check-image 의 NCNN 쪽을 task 를 주지 않고 metadata.yaml 의 task 로 열거나(로봇 YoloDetector 방식) 이 옵션을 없애고 label/ncnn_parity.py 를 쓰라고 안내. docstring 17줄의 task='detect' 예시를 metadata task 기준으로 고침.

#### D2. compare_rule_yolo.py 가 지금 auto_grasp 를 import 하지 못함 (가짜 grasp 모듈이 옛 API 기준이고, robot/ 로 옮긴 뒤 --repo 예시도 틀림)

- 위치: train/label/compare_rule_yolo.py:31 `load_auto_grasp`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: compare_rule_yolo.py:33 은 sys.modules['grasp'] = SimpleNamespace(plan_descent=None) 로 grasp 를 막는다. 그런데 robot/auto_grasp.py:40 은 이제 'from grasp import ROLL_DZ_MAX, plan_descent, side_reachable' 이다 (git log -S ROLL_DZ_MAX: c7c69aa, 4da8660 에서 추가됨). 그래서 import 가 깨진다. 문서 예시(5줄)는 '--repo ../..' 인데, 12/15 git mv(9021fd5) 뒤로 저장소 최상위에는 auto_grasp.py 가 없다. scratchpad 가상환경에서 load_auto_grasp 를 실제로 불러 확인함: --repo 최상위 → ModuleNotFoundError: No module named 'auto_grasp', --repo robot → ImportError: cannot import name 'ROLL_DZ_MAX'. 주석(32줄)의 'capture_sweep → 시리얼' 도 지금과 다르다. capture_sweep.py:108 은 Arm_Lib 를 Arm() 안에서만 import 하므로 가짜 모듈 없이도 import 된다 (offline_plan 을 robot/ 경로로 돌려 확인). 비교하는 대상도 옛 규칙 방식 검출 detect_objects 와 NEAR_Y(기록 compare_v1.md 는 300, 지금 245 + find_objects 의 R_KEEP_MAX 보정)라서 지금 로봇 기준과 다르다. train/label/README.md:26 에는 아직 쓸 수 있는 도구로 적혀 있다.
- 실행 영향: 최종 실행(run_wrist_task Task1/--task2)은 이 파일을 지나가지 않는다. 연구 기록 스크립트만 아예 실행되지 않는다.
- 제안: 가짜 grasp 모듈 줄(33)을 지우고 문서 예시를 '--repo ../../robot' 으로 고친다. 아니면 파일 머리와 README 에 '12/08 규칙 방식 비교 기록용, 지금 auto_grasp 와 맞지 않음' 이라고 적는다.

#### D3. compare_rule_yolo.py 의 가짜 grasp 모듈이 지금 auto_grasp 의 import 와 맞지 않아 import 단계에서 깨짐

- 위치: train/label/compare_rule_yolo.py:33 `load_auto_grasp`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: compare_rule_yolo.py:33 은 `sys.modules.setdefault('grasp', types.SimpleNamespace(plan_descent=None))` 인데, auto_grasp.py:40 은 `from grasp import ROLL_DZ_MAX, plan_descent, side_reachable`. 재현: 같은 가짜 모듈과 robot/ 경로로 import auto_grasp → ImportError: cannot import name 'ROLL_DZ_MAX'. 또 문서 예시 `--repo ../..`(5행)는 저장소 최상위인데 auto_grasp.py 는 12/15 이동으로 robot/ 에 있어, 그 경로로는 import 자체가 안 됨. 참고: 진짜 grasp 는 하드웨어 없이도 import 됨(대체 모듈 없이 import auto_grasp 성공 확인).
- 실행 영향: 최종 실행과는 무관함(DGX 연구 스크립트). 해당 스크립트는 실행하면 바로 멈춤.
- 제안: 가짜 모듈을 지우고 진짜 grasp 를 import 하게 하거나, 가짜 모듈에 ROLL_DZ_MAX·side_reachable 을 추가. 예시 경로는 --repo ../../robot 으로.

#### D4. offline_plan.py 의 YOLO 쪽 계획이 find_objects 캐시 때문에 규칙 방식 결과를 그대로 받아 KeyError 가 나거나 결과가 틀림

- 위치: train/label/offline_plan.py:61 `main / ag.find_objects`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: offline_plan.py:59-61 은 같은 img 객체로 ag.DETECTOR=None(규칙)일 때 한 번, ag.DETECTOR=det(YOLO)일 때 한 번 ag.find_objects(img) 를 부른다. 그런데 robot/auto_grasp.py:446-462 의 _LAST_FIND 캐시는 '같은 img 객체 + 같은 near_y' 만 보고 DETECTOR 는 보지 않는다. 그래서 두 번째(YOLO) 호출이 첫 번째 규칙 결과를 돌려준다. 이 캐시는 12/11~12 파이 작업본(c7c69aa)에서 들어왔고, offline_plan 은 12/08(0bc11a6)에 만든 것이다. 가짜 raw 폴더(보고서 사진 2장)와 train/ncnn_wrist_seg_v5d_c4_rb/best.pt 로 돌려 재현함: 78줄 c['shape_' + o['shape']] 에서 KeyError: 'shape' (규칙 결과에는 shape 키가 없음). 규칙이 물체를 못 찾은 사진이면 오류 없이 YOLO 도 '물체 없음' 으로 잘못 센다. 호출 전에 ag._LAST_FIND[0]=None 으로 비우게 바꿔 다시 돌리면 끝까지 정상으로 돈다 (yolo: 고름 2, 윤곽 seg 2).
- 실행 영향: 최종 실행은 이 스크립트를 지나가지 않는다. 최종 실행은 DETECTOR 를 한 번만 정하므로 캐시도 문제없다. 로봇 없이 계획을 시험하는 도구만 깨진다.
- 제안: mode 마다 find_objects 를 부르기 전에 ag._LAST_FIND[0] = None 을 넣거나, 규칙 쪽에 img.copy() 를 넘긴다.

#### D5. 환경 설치 스크립트가 albumentations 를 안 깔아 최종 모델 학습(train_robust.py)이 새 환경에서 바로 실패

- 위치: train/setup_dgx.sh:31 `setup_dgx.sh`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: setup_dgx.sh:31-32 는 ultralytics pandas, ncnn pnnx 만 설치. 최종 모델 학습 label/train_robust.py:22 `import albumentations as A` (ImportError 시 즉시 종료). 저장소 전체에서 albumentations 설치 명령은 없음(grep: README·train/README·label/README·*.sh 에 install 없음). 실제로는 12/11 손으로 설치함: records/train_design_v5.md:13, stress_v4_n150.md:35 '학습 venv 에 albumentations 가 없어 ... 12/11 설치', exp_seg_v5.sh:9 'albumentations 2.0.8 이 설치된 뒤라 ultralytics 기본 Blur/MedianBlur/ToGray/CLAHE 가 켜져 있음'. 즉 v5a_base 이후 모든 시작 가중치도 albumentations 유무에 따라 결과가 달라짐. train_robust.py 는 2.x 전용 인자(GaussNoise std_range, ImageCompression quality_range, RandomShadow num_shadows_limit)를 씀. ultralytics·albumentations 버전 고정도 없음.
- 실행 영향: 로봇 실행과는 무관. 최종 모델(v5d_c4_rb)을 DGX 에서 다시 만들 때 setup_dgx.sh → label/exp_seg_robust.sh 순서로 하면 train_robust.py 가 ModuleNotFoundError 로 멈춤.
- 제안: setup_dgx.sh 에 `albumentations==2.0.8` 설치를 넣고, 학습에 쓴 ultralytics 버전도 고정해 적어 둠(파이 8.3.253 과 DGX 버전을 records 에 기록).

#### D6. train/README 가 상단 카메라 3클래스 detect 계획 그대로이고 'ncnn_*/ 는 git 에 안 올림' 이 최종 모델 실제 위치와 어긋남

- 위치: train/README.md:3
- 심각도: 중간 · 분류: 정리 · 판정: 확인
- 근거: README.md:3 '상단 카메라(OV5647, 1280×960)와 손목 카메라', 36·70·74·90·101-102줄 상단 카메라 설명, 최종 seg 흐름(label/, exp_seg_robust.sh, train_robust.py)은 언급 없음. 117줄 'git 에 안 올리는 것: ncnn_*/' 인데 git ls-files 로 train/ncnn_wrist_seg_v5d_c4_rb/{best.pt, 480x640_ncnn_model/*} 가 추적되고 있음(.gitignore 의 train/ncnn_*/·*.pt 를 무시하고 강제로 넣음, md5 74856ceb… = robust_v5d.md:401 의 최종 모델). 최상위 README.md:14 는 이 폴더를 robot/models 로 복사하라고 안내(run_wrist_task.py:61 DEFAULT_MODEL=robot/models/...). label/README.md:12 맨 위 '결과' 도 v4 detect(97.3%) 그대로.
- 실행 영향: 로봇 실행 코드에는 영향 없음. 다만 git 안의 최종 모델은 train/ 아래에만 있고 기본 경로(robot/models)는 git 밖이라 문서가 틀리면 사용자가 모델을 못 찾음.
- 제안: train/README 첫머리에 '상단 카메라 계획(초기, 안 씀)' 표시 + 최종 경로(label/README, exp_seg_robust.sh, export_ncnn.py --sizes 480x640_ncnn_model) 안내. 'git 에 안 올리는 것' 에 최종 모델 예외를 적고, label/README.md:12 결과 줄을 rb 결과로 바꿈.

#### D7. eval.py 는 어느 실험에도 쓰이지 않았고 상단/손목 카메라별 평가·imgsz 960·박스 점수만 보는 상단 카메라 시절 코드

- 위치: train/eval.py:67 `eval.py (전체)`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 호출처: train/README.md 와 train.sh:31 의 안내 문구뿐. records·report·exp_*.sh 어디에도 `eval.py` 실행 기록 없음(grep, act_eval/obj_eval/stress_eval/rt_eval 제외 시 0건). 67-70줄 top/wrist 카메라별 data_val_{cam}.yaml 은 build_dataset.py 만 만듦(seg 데이터셋에는 없음), 48줄 기본 imgsz 960(손목 모델은 640), 29-32줄 r.box 만 봄(seg 모델 선택 기준은 mask mAP50-95: exp_seg_v5.sh:8). 실제 평가는 exp 스크립트의 `yolo segment val` + label/act_eval.py.
- 실행 영향: 로봇 실행과 무관. 지워도 어떤 실험 경로도 바뀌지 않음.
- 제안: 삭제하거나 '초기 상단 카메라 계획용, 쓰지 않음' 으로 README 에 표시. 남긴다면 imgsz 640·mask 점수로 고침.

#### D8. 물건 개수 분석 스크립트 4개(objcount·vinyl3·vinylcount·allcount)가 objlabel.py 와 같은 색 계산을 복사했고 규칙이 서로 어긋남

- 위치: train/label/allcount.py:9 `DS, LB, obj, feats`
- 심각도: 중간 · 분류: 중복 · 판정: 확인
- 근거: 같은 col/red/org 계산이 objcount.py:21-23, vinyl3.py:13-15, allcount.py:12-17, objlabel.py:13-19 에 따로 있음(vinylcount.py:21 은 red 정의가 또 다름: H<20, V>60). 물건 규칙 allcount.py:19-22 obj() 와 objlabel.py:21-31 rule() 이 다름: 비닐 0.03<=col<0.06 은 objlabel=CP, allcount=org 로 OR/CP, col<0.03 의 크림색 초코파이 판정은 allcount 에 없음 → object_counts_all.md 수치는 이후 라벨과 다른 규칙. allcount.py:9·56 은 DGX 절대 경로(/data/dofbot/repo/train/dataset_seg_v5b, /data/dofbot/labeling, runs/v5b_base) 하드코딩이라 다른 곳에서 못 돌림. 네 스크립트 모두 한 번 쓴 분석용이고 데이터셋 생성 사슬에 들어가지 않음(호출처: records/object_counts_*.md, video_session_20261212_141455_check.md, report make_history 언급뿐). vinylcount.py 는 label/README 표에 없음.
- 실행 영향: 로봇 실행·최종 모델 재현 모두와 무관. 지워도 데이터셋은 같음.
- 제안: 분석 기록으로 남길 거면 README 에 '한 번 쓴 분석' 으로 묶고 vinylcount.py 추가. 색 특징·규칙은 objlabel.py 하나로 모으고 allcount 는 경로를 인자로.

#### D9. 최종 모델의 시작 가중치 사슬 맨 앞(seg_v1_n150, SAM 마스크 학습)을 만드는 코드가 저장소에 없음

- 위치: train/label/exp_seg_m200.sh:24 `seg_v1_n150`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: 최종 rb 학습 시작점 exp_config.sh:14 START=runs/v5a_base ← exp_seg_v5.sh:25 v5a_base 는 runs/m200_ft 에서 시작 ← exp_seg_m200.sh:24 m200_ft 는 runs/seg_v1_n150 에서 시작. exp_seg_m200.sh:7 '설정은 exp_seg_v1.sh 와 같음' 이라 하지만 exp_seg_v1.sh 와 SAM 마스크 생성 스크립트는 저장소 어디에도 없음(grep 'exp_seg_v1\|seg_v1' → exp_seg_m200.sh 와 results_seg_m200.md 뿐). report/final_report_src/make_history.py:41-45 도 'seg_v1_n150 (SAM 마스크 seg 모델, 날짜 기록 없음) ... 학습 날짜·설정은 records에 없음'. dataset_seg_v5a(수작업 199 + 예비 라벨 839)를 manual_to_yolo.py 로 어떻게 합쳤는지 명령도 records 에 없음.
- 실행 영향: 로봇 실행과 무관. 최종 모델을 처음부터 재현할 수 없음(가중치 파일이 DGX 에 남아 있을 때만 가능).
- 제안: README 의 재현 절에 'seg_v1_n150·v5a 조립은 기록 없음, DGX runs/ 의 가중치를 그대로 써야 함' 을 명시하거나 남아 있는 스크립트를 찾아 커밋.

#### D10. mixed 세션에서 Grounding DINO 의 'plastic cup' 검출이 paper 로 분류됨

- 위치: train/label/filter.py:9 `PHRASE_CLS / phrase_cls`
- 심각도: 중간 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: detect.py:16 mixed 프롬프트에 'plastic cup.' 포함. filter.py:9 PHRASE_CLS = paper/carton/bottle/wrapper/bag 만 있고 'cup' 이 없음 → 77-78줄 mixed·background 사진에서 phrase_cls('plastic cup','paper') = 'paper'. 'plastic bag' 은 'bag' 으로 vinyl 이 되지만 컵·'plastic' 단독 구절은 기본값 paper. capture_sweep.py:86 CLASSES 에 'mixed' 가 있음. 12/06-07 세션에 mixed 사진이 실제로 있었는지는 확인 못함(zip 이 iCloud 라 열지 않음).
- 실행 영향: 로봇 실행과 무관. v4 라벨(raw_v1b) 단계에만 해당하고 최종 seg 라벨은 이 박스를 쓰지 않음(raw_v4 는 장면 나누기·예비 라벨 검수 순서 참고에만 쓰임).
- 제안: PHRASE_CLS 에 ('cup','plastic') 과 ('plastic','plastic')(bag 보다 뒤) 를 넣거나 문구를 모르면 버리기. 더 쓰지 않을 거면 README 에 v4 전용 표시.
- 검증 보정: 코드 논리는 맞습니다. detect.py:16 의 mixed 프롬프트에 'plastic cup.' 이 있고, filter.py:9 PHRASE_CLS 에는 cup 이 없어서 phrase_cls('plastic cup','paper') 는 'paper' 가 됩니다. 하지만 두 가지가 과장되었습니다. (1) background 사진은 filter.py:84-86 에서 남은 후보를 모두 'bgframe' 으로 버리므로, 종류 판정이 의미 있는 것은 mixed 뿐입니다. (2) 실제 영향의 근거가 약합니다. records/tags_v4.json(val/test 17장면, 226장)을 직접 집계하면 한 사진이나 한 장면에 종류가 둘 이상인 경우가 0건이고, 물건에 cup 도 없습니다(bottle/ball/chocopie/bag/snack/carton). 그 뒤의 mixed 세션(12/11·12/12)은 영상이라 이 파이프라인을 거치지 않았습니다. 잠재 버그일 뿐 v4 라벨에 실제로 들어갔다는 증거는 없으므로 심각도 medium 은 과합니다.

#### D11. 프레임 뽑기 기본값(6/9)과 docstring 예시가 실제 데이터셋에 쓴 값(15/15)과 다름

- 위치: train/label/frames_from_video.py:34 `--step / --diff`
- 심각도: 중간 · 분류: 정리 · 판정: 확인
- 근거: frames_from_video.py:34-35 기본값 --step 6, --diff 9, docstring 5-6줄 예시도 `--step 6 --diff 9`. 실제 사용: records/v5b_new_data_review.md:11-21 표 '6/9 → 1,466장, **15/15 → 645장**(채택)', video_1212_labels.md:4 '15프레임 간격, 차이 기준 15', video_1212vm_labels.md:10 `--step 15 --diff 15`. 기본값으로 다시 돌리면 v1211 영상에서 645장 대신 1,466장이 나와 다른 데이터셋이 됨.
- 실행 영향: 로봇 실행과 무관. 데이터셋 재현 시 기본값을 믿으면 결과가 달라짐.
- 제안: 기본값을 --step 15 --diff 15 로 바꾸고 docstring 예시도 같은 값으로.

#### D12. make_variants 의 over2·over3·color 산출물은 실험을 취소해 쓰이지 않는데 매번 데이터셋 사본까지 새로 만듦

- 위치: train/label/make_variants.py:51 `over2/over3/color_ds`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 부분적으로 맞음
- 근거: make_variants.py:51-57 over2/over3 목록, 58-79 color_ds(train 사진 절반을 다시 인코딩한 새 데이터셋). records/results_follow.md:6 '돌리지 않은 것: _over2, _over3, _color', robust_v5d.md:49-51 '남은 3개(over2, over3, color)는 돌리지 않는다'. 그런데 exp_seg_follow.sh:32-34 run 목록에 여전히 있어 다시 실행하면 취소된 모델 3개를 150 epoch 씩 학습함. sub25/50/75 는 실제로 쓰임(results_follow.md).
- 실행 영향: 로봇 실행과 무관. 최종 모델(rb)은 이 산출물을 쓰지 않음.
- 제안: over·color 부분을 지우거나 옵션으로 끄고, exp_seg_follow.sh 의 해당 run 3줄을 주석 처리.
- 검증 보정: over2·over3·color 를 돌리지 않았다는 점은 맞습니다(results_follow.md:6, robust_v5d.md:49-51). exp_seg_follow.sh:32-34 에 run 이 남아 있어 다시 실행하면 학습한다는 점도 맞습니다. 다른 코드가 over2 산출물을 쓰지도 않습니다. make_rot90.py·exp_seg_rot90.sh 는 주석에서 장수 비교로만 언급합니다. 하지만 '매번 데이터셋 사본을 새로 만듦' 은 과장입니다. make_variants.py:69 `if os.path.exists(dst): continue` 와 67줄 때문에 color_ds 는 처음 한 번만 만들고, 재실행하면 있는 파일을 건너뜁니다. 또 제안대로 run 3줄(32-34)만 주석 처리하면 37줄 act_eval 모델 목록, 45줄 yolo val 루프, 52줄 stress_eval(${B}_color)이 없는 best.pt 를 열려다 실패합니다. set -e 가 없어서 스크립트는 계속 가지만, act_eval 두 번이 통째로 실패합니다.

#### D13. 12/11 m200ft 검수 목록이 코드 안 전역 상수로 남아 --fixes 를 빼먹으면 다른 세션에 조용히 적용됨

- 위치: train/label/prelabel_fix.py:21 `EXCLUDE, CLEAR, DELETE, MERGE, RELABEL, DESPIKE, PENDING`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: prelabel_fix.py:21-39 에 m200ft 검수 번호(제외 21장, 삭제·합치기·가시 정리·보류 목록)가 하드코딩, 73-79줄에서 --fixes 가 있을 때만 global 로 덮어씀. 이후 세션은 모두 --fixes json 사용(v5b_new_data_review.md:23, video_1212_labels.md:11, video_1212vm_labels.md:21). 그런데 m200ft 목록은 json 으로 records 에 없고 이 상수가 유일한 사본(v5b_new_data_review.md:29 '예전 목록으로 다시 돌려 858개 json이 이전 결과와 똑같은 것을 확인'). --fixes 없이 새 폴더에 돌리면 번호만 같은 엉뚱한 사진을 빼고 조각을 지우는데 경고가 없음.
- 실행 영향: 로봇 실행과 무관. v5a 데이터 재현에는 필요한 값이므로 지우면 안 되고 옮겨야 함.
- 제안: 상수를 records/fix_m200ft.json 으로 옮기고 --fixes 를 required 로 바꿈. global 문 제거.
- 검증 보정: prelabel_fix.py:21-39 에 m200ft 목록이 하드코딩되어 있는 것은 맞습니다. 72-79줄에서 --fixes 가 있을 때만 global 로 덮어쓰는 것도 맞고, docstring 14줄은 --fixes 없는 사용을 기본 예시로 안내합니다. 그래서 다른 세션에 --fixes 를 빼먹으면 번호만 같은 사진이 조용히 제외됩니다. 다만 '유일한 사본'은 과장입니다. records/prelabel_m200ft_fix_log.csv(880줄)에 no·file·status·what 이 사진마다 남아 있고, 집계가 exclude 21, fixed 41, pending 19 로 상수(EXCLUDE 21개, PENDING 19개)와 맞습니다. 여기에 prelabel_m200ft_check.csv/_todo.csv 도 있습니다. json(--fixes) 형태의 사본이 없을 뿐입니다. 또 DELETE·MERGE 번호가 조각 수보다 크면 S[k-1] 에서 IndexError 가 나므로, 항상 '조용히' 넘어가지는 않습니다.

#### D14. 검수 번호표(index.csv)를 만드는 스크립트가 저장소에 없어 예비 라벨 수정 단계를 저장소만으로 재현할 수 없음

- 위치: train/label/prelabel_fix.py:80 `--index (index.csv)`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: prelabel_fix.py:68·80, prelabel_autofix.py:28·39, prelabel_boxedge.py:6 이 모두 index.csv(no→file)를 필수 입력으로 받고, records/fix_v5b_new.json·fix_video_1212*.json 의 exclude/delete/merge 번호는 모두 이 번호. 저장소 안에서 index.csv 를 쓰는 코드는 없음(grep 'index.csv' → 위 세 파일의 읽기만). 만든 스크립트는 맥 scratchpad 의 sheets.py(review.csv 점수순, utf-8-sig)·revsheet.py(이름순)뿐. records 에 번호표가 남은 것은 m200ft(prelabel_m200ft_check.csv)·v5b_new(fix_v5b_new_log.csv)뿐이고 video_1212, 1212v, 1212m 은 번호→파일 대응이 records 에 없음.
- 실행 영향: 로봇 실행과 무관. 최종 데이터셋(dataset_seg_v5d → _cls4)을 다시 만들 때 prelabel_fix/autofix 단계에서 막힘.
- 제안: revsheet.py(이름순 번호 + 20장 시트)와 sheets.py(review.csv 순) 를 train/label/ 에 넣고 README 표에 추가. 또는 세션별 index.csv 를 records 에 커밋.

#### D15. stress_eval.py --only 에 2차 변형 이름(warm2, glare 등)만 주면 IndexError

- 위치: train/label/stress_eval.py:168 `main (--only)`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: 168줄은 names = [n for n in PERTURB if ...] 로 1차 표(PERTURB)만 거른다. 2차(PERTURB2) 이름만 주면 names 가 비어 rows 도 비고, 192줄 rows[0] 에서 IndexError 가 난다. yaml 을 대체 모듈로 바꾸고 best.pt 로 --only warm2,glare 를 돌려 재현함 (IndexError: list index out of range). README(train/label/README.md:53)는 stress_eval 에 '1차 12종 + 2차 21종' 이 있다고 적어서 --only 로 2차를 고를 수 있을 것처럼 읽힌다. 실제로 2차는 act_eval.py/ncnn_parity.py 의 --perturb(ALL)로만 쓸 수 있다 (150줄 주석에만 적힘).
- 실행 영향: 최종 실행과 무관하다 (DGX 평가 도구).
- 제안: names 를 ALL 기준으로 고르고 cv2.imwrite 쪽도 ALL[n] 을 쓰게 바꾼다. 아니면 모르는 이름이 들어오면 '1차만 됨' 이라는 오류를 내게 한다.

#### D16. train.sh 는 상단 카메라용 detect 학습(imgsz 960) 스크립트로 기록상 한 번도 쓰이지 않음

- 위치: train/train.sh:24 `train.sh`
- 심각도: 중간 · 분류: 안 쓰는 코드 · 판정: 부분적으로 맞음
- 근거: train.sh:24 `yolo detect train ... imgsz=${IMGSZ:-960}`, 12·15줄 설명이 상단 카메라 기준. grep 'train.sh' → train/README.md 와 자기 자신뿐, records·report 에 실행 기록 없음. v4 학습은 label/exp_v4.sh, seg 학습은 label/exp_seg_*.sh·train_robust.py 가 직접 yolo 를 부름. 상단 카메라는 12/07 결정으로 안 씀.
- 실행 영향: 로봇 실행과 무관. 지워도 재현 경로 영향 없음.
- 제안: 삭제하거나 README 에 '쓰지 않음(초기 계획)' 으로 표시하고 최종 학습 진입점(label/exp_seg_robust.sh)을 안내.
- 검증 보정: train.sh:24 는 `yolo detect train ... imgsz=${IMGSZ:-960}` 이고, 12·15줄 설명은 상단 카메라 기준입니다. grep 하면 train/README.md 와 setup_dgx.sh·train.sh 자신만 나오고, records 에 실행 기록은 없습니다. make_history.py 12-06 행도 '기록된 학습 점수 없음. 설정만' 이라고 적었습니다. v4·seg 학습은 exp_v4.sh, exp_seg_*.sh, train_robust.py 가 직접 yolo 를 부릅니다. 그런데 12/07 의 2-fold 교차 모델 학습(label/README.md:80 '# fold0/fold1 학습 (yolo11n, imgsz 640) 후')은 방법이 기록되어 있지 않습니다. 그 시점(20:56 커밋 이전)에 학습 스크립트는 train.sh 뿐이었고, train.sh 는 DATA/IMGSZ/NAME 을 환경변수로 바꿀 수 있습니다. 그래서 '한 번도 쓰이지 않음'은 단정할 수 없습니다. 최종 seg 모델 재현 경로에 없다는 점은 맞습니다.

#### D17. build_dataset.py 의 상단/손목 카메라 분리 부분은 잔재 (스크립트 자체는 v4 split_v1.json 을 만든 기록)

- 위치: train/build_dataset.py:43 `camera_of, data_val_{cam}.yaml`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: build_dataset.py:43-45 camera_of('top'), 166-173 top 열 요약, 196-205 val_top/val_wrist 목록과 data_val_{cam}.yaml(eval.py 만 읽음). records/split_v1.json 의 키가 ['seed'(=2), 'names', 'val','test','train'] 로 210줄 출력 형식과 같아 v4 split 을 이 스크립트로 만든 것으로 보임. split_v1 은 manual_to_yolo.py(→ m200·v5a·v5b 의 dataset__ 사진 split)로 최종 데이터셋까지 이어짐. 입력을 만들던 robot/capture_dataset.py(상단 카메라 top.jpg)는 초기 코드.
- 실행 영향: 로봇 실행과 무관. split_v1.json 이 records 에 있으니 재현에 다시 돌릴 필요는 없음.
- 제안: README 에 'v4 split_v1.json 생성 기록용' 으로 표시. 상단 카메라 분기는 그대로 두거나 정리(손목 전용이면 camera 열 불필요).

#### D18. 기본 변환 크기 3개 중 2개(736x960, 960x1280)가 쓰지 않는 상단 카메라용

- 위치: train/export_ncnn.py:25 `SIZES`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: export_ncnn.py:25 SIZES 기본값 3개, 32줄 --sizes 기본=전부, docstring 9-10줄 '상단 카메라'. 최종·중간 모델은 모두 `--sizes 480x640_ncnn_model` 로 변환(interim_model_v5d_c3_ep82.md:29, git 의 train/ncnn_wrist_seg_v5d_c4_rb 에도 480x640 만 있음). 13줄 'DGX(aarch64)' 는 setup_dgx.sh:6·README 의 x86_64 A100 과 다름. setup_dgx.sh:48-50 의 960x1280 conv 시험, 54줄 '다음: python build_dataset.py' 안내도 같은 시절 잔재.
- 실행 영향: 로봇 실행과 무관. 옵션 없이 돌리면 쓰지 않는 NCNN 2개를 더 만드느라 변환 시간만 늘어남.
- 제안: 기본값을 480x640_ncnn_model 하나로 줄이고 상단 카메라 크기와 aarch64 문구 삭제, setup_dgx.sh 마지막 안내를 label/README 로.

#### D19. 행동 표 ACT/SCH(초코파이→skip, obj7)가 세 파일에 똑같이 복사돼 있음

- 위치: train/label/act_eval.py:22 `ACT / SCH`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: act_eval.py:22-27, pose_check.py:21-23, video_rt_eval.py:22-24 에 같은 ACT dict(CP='skip')와 SCH(cls3/cls4/obj7)가 있다. 이 표는 라벨 체계 비교(exp_seg_obj.sh) 때 쓰던 '초코파이 건너뛰기' 개념이다. 최종 로봇은 Task 1 에서 other→vinyl(run_wrist_task.py:66 TASK1_NAME_MAP)로 바꾸고, act_eval 은 이것을 133줄 '테스크 1 기준' 표에서 따로 다시 센다. IoU 함수도 compare_rule_yolo.iou(60), ncnn_parity.iou(22), obj_eval.iou(29), video_rt_eval.box_iou(31)로 네 번 복사돼 있다.
- 실행 영향: 최종 실행과 무관하다 (DGX 평가 도구).
- 제안: pose_check·video_rt_eval 은 'from act_eval import ACT, SCH' 로 바꾼다 (act_eval 이 이미 stress_eval 을 같은 방식으로 import 함). 기록용이라 그대로 둬도 되지만 표를 고칠 때 세 곳을 같이 고쳐야 한다.

#### D20. act_eval 이 (모델×변형) 조합마다 모델을 다시 열고 같은 라벨 파일을 다시 읽어 마스크를 다시 그림

- 위치: train/label/act_eval.py:66 `main (spec 루프)`
- 심각도: 낮음 · 분류: 성능 · 판정: 확인
- 근거: 63-77줄: specs = 모델×변형 이고, spec 마다 YOLO(path) 를 다시 연다(66줄). gt_masks(77줄, 31-40줄)도 spec 마다 모든 사진의 라벨 txt 를 열어 fillPoly 로 다시 그린다. exp_seg_robust.sh:58-59 는 변형 12종×모델 4개 = 48번 같은 라벨을 다시 읽는다. 72줄 names.index(n) 도 사진마다 목록을 처음부터 찾는다 (값은 i+j 와 같음). pose_check.py:77 도 물체마다 같은 라벨 파일을 다시 읽고, 123-124줄은 조각마다 사진과 라벨을 다시 읽는다.
- 실행 영향: 최종 로봇 실행과 무관하다. DGX 평가 시간만 조금 늘어난다 (추론 시간에 비하면 작다).
- 제안: 모델은 경로마다 한 번 열고, gt_masks 결과는 이름별로 캐시한다. names.index(n) 는 i + j 로 바꾼다. 꼭 고칠 필요는 없다.

#### D21. compare_rule_yolo.py 의 numpy import 와 NAMES 상수를 안 씀

- 위치: train/label/compare_rule_yolo.py:26 `np / NAMES`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: AST 검사에서 26줄 'import numpy as np' 는 파일 안 어디에서도 np 를 쓰지 않는다. 28줄 NAMES 는 grep -n NAMES 결과 정의 한 줄뿐이다. offline_plan.py:26 도 area, inter, iou, read_gt 만 가져간다.
- 실행 영향: 최종 실행과 무관하다.
- 제안: 두 줄을 지운다.

#### D22. Grounding DINO 박스 라벨 파이프라인 9개 스크립트는 v4 detect 모델용으로 최종 seg 모델 재현에는 간접적으로만 필요

- 위치: train/label/detect.py:12 `v4 Grounding DINO 파이프라인 (detect·merge·filter·export·viz·folds·mine·apply·tag)`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 이 스크립트들의 호출처는 label/README.md 실행 예(72-81줄)와 records/review.md(apply) 뿐. 최종 사슬에서 raw_v4 는 manual_to_yolo.py:29-34·49-58(scene_index → split_v1 장면) 과 prelabel_seg.py:39-60(검수 순서 참고 박스)에서만 쓰임. tag.py 는 tags_v4.json → obj_eval.py(v4 평가)에만 쓰임(exp_v4.sh:17-18). detect.py 입력 labels_clean.csv 를 만드는 코드는 저장소에 없음(grep 결과 detect.py·export.py·README 의 언급뿐). export.py:28 'p0 b30 에서 시작하는 14자세' 는 12/06-07 capture_sweep 자세표 기준.
- 실행 영향: 로봇 실행과 무관. 지우면 raw_v4·split_v1 의 유래를 재현할 수 없지만 최종 모델 재학습 자체에는 records/split_v1.json 으로 충분.
- 제안: label/README 표에 'v4(박스) 단계, 최종 seg 에는 raw_v4 장면 구조만 씀' 열을 추가하거나 label/v4/ 하위 폴더로 묶어 최종 경로와 구분.
- 검증 보정: grep 결과 detect·merge·filter·export·viz·folds·mine·apply·tag 를 import 하는 곳은 없습니다. 호출처는 label/README 실행 예(72-81줄)와 records/review.md 입니다. tags_v4.json 은 obj_eval.py(exp_v4.sh:17-18)만 읽습니다. labels_clean.csv 를 만드는 코드가 없다는 것도 맞습니다(detect.py:4, export.py:69, README:72 에서 언급만 됨). export.py:28 의 p0 b30 묶음 기준도 확인했습니다. 그러나 '최종 모델 재학습 자체에는 records/split_v1.json 으로 충분' 은 부정확합니다. manual_to_yolo.py:29-34 scene_index 와 49-58 split_of 는 dataset__ 사진의 프레임 번호→장면 이름을 raw_v4 폴더 구조(scene_*/wrist_f####.jpg)에서 읽습니다. 그래서 split_v1.json 만으로는 m200·v5a 이후 데이터셋을 다시 만들 수 없고, raw_v4(export.py 산출물, DGX 에만 있음)가 필요합니다. prelabel_seg.py:39-60 도 raw_v4 박스를 검수 순서 참고로 씁니다.

#### D23. exp_config.sh 머리 주석이 틀림: 네 스크립트가 쓰고, 모든 값을 환경변수로 덮어쓸 수 있지는 않음

- 위치: train/label/exp_config.sh:1
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 1줄은 'exp_seg_obj.sh / exp_seg_follow.sh 가 같이 읽는 설정' 이고 README(train/label/README.md:48)도 '두 실험 스크립트 공통 설정' 이다. 실제로는 exp_seg_rot90.sh:9 와 최종 모델 스크립트 exp_seg_robust.sh:12 도 source 한다. 2줄은 '모든 값은 환경변수로 덮어쓸 수 있다' 인데, 14-16줄 START, DS3, OBJS, BASE 는 ${X:-기본값} 꼴이 아니라 그냥 대입이라 덮어쓸 수 없다.
- 실행 영향: 최종 실행과 무관하다.
- 제안: 주석과 README 를 '네 실험 스크립트(obj/follow/rot90/robust)' 로 고치고, START 등도 ${START:-…} 꼴로 바꾸거나 '덮어쓸 수 없음' 이라고 적는다.

#### D24. 최종 모델 실험이 쓰는 물건 표 label/objects_v5d.csv 가 저장소에 없음

- 위치: train/label/exp_config.sh:15 `OBJS`
- 심각도: 낮음 · 분류: 깨짐 · 판정: 부분적으로 맞음
- 근거: exp_config.sh:15 의 OBJS="$ROOT/label/objects_$V.csv"(V 기본 v5d)는 exp_seg_robust.sh:22,24,39,50,52,58,66 의 act_eval.py --objects 와 exp_seg_rot90.sh:27 pose_check 에 쓰인다. pose_check.py:5, video_rt_eval.py:8 예시에도 나온다. git ls-files 에 train/label/objects_v5d.csv 가 없고 로컬에도 없다. records 에는 objects_v5b.csv·objects_v5bv.csv 만 있다. records/video_1212vm_labels.md:84 에는 '--objects-out label/objects_v5d.csv'(6,000줄)로 DGX 에서 만든 기록만 있다.
- 실행 영향: 최종 로봇 실행과 무관하다. 데이터셋(dataset_seg_v5d)도 git 밖이라 저장소만으로는 최종 모델 평가를 다시 할 수 없다.
- 제안: 작은 csv 이므로 records/objects_v5d.csv 로 넣고 OBJS 기본값을 그쪽으로 바꾼다. 아니면 README 에 'DGX 에만 있음' 이라고 적는다.
- 검증 보정: 사실관계는 맞다. exp_config.sh:15 OBJS=$ROOT/label/objects_$V.csv 이고, train/env.sh:4 에서 ROOT 는 train/ 이므로 실제 경로는 train/label/objects_v5d.csv 다. git log --all -- '*objects_v5d*' 결과가 없어 한 번도 커밋되지 않았다. .gitignore 에도 걸리지 않는다 (check-ignore 결과 없음). act_eval·pose_check·build_obj_dataset·make_variants 가 이 파일을 쓴다. 하지만 '코드가 깨짐(broken)' 은 아니다. DGX 작업 폴더(train/label/)에서 만들어진(records/video_1212vm_labels.md:84) 추적 안 된 파일이고, 실험은 거기서 정상으로 돌았다. 짝이 되는 데이터셋 dataset_seg_v5d 도 git 밖이라, csv 하나만 넣어서는 저장소만으로 재현할 수 없다.

#### D25. exp_seg_follow.sh 에 실제로 돌리지 않은 over2·over3·color 학습과 평가가 그대로 남아 있음

- 위치: train/label/exp_seg_follow.sh:32 `over2/over3/color`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 32-34줄은 ${B}_over2/over3/color 를 학습하고, 37-38·45줄 평가 목록은 이 모델들을 파일 확인([ -f ]) 없이 넣는다. 그런데 records/results_follow.md:6 은 '돌리지 않은 것: _over2, _over3, _color', records/robust_v5d.md:49 는 '남은 3개는 돌리지 않는다' 라고 적었다. exp_seg_robust.sh:4 도 '대신 이 스크립트를 돌린다' 라고 했다. 이대로 다시 돌리면 150 epoch 모델 3개를 더 학습하고, 학습이 실패하면 act_eval 의 YOLO(path) 에서 멈춘다.
- 실행 영향: 최종 실행과 무관하다 (DGX 실험 기록).
- 제안: 세 줄을 주석으로 바꾸고 '12/13 계획 변경으로 안 돌림(robust_v5d.md 2절)' 이라고 적는다. 평가 목록은 exp_seg_robust.sh 처럼 [ -f ] 로 거른다.

#### D26. exp_seg_m200.sh 주석이 저장소에 없는 exp_seg_v1.sh 를 가리킴

- 위치: train/label/exp_seg_m200.sh:7
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 7줄 '설정은 exp_seg_v1.sh 와 같음'. git log --all -- '*exp_seg_v1.sh' 결과가 없고(한 번도 커밋 안 됨), git grep exp_seg_v1 결과도 이 줄뿐이다.
- 실행 영향: 최종 실행과 무관하다.
- 제안: '설정은 seg_v1 학습(DGX, 커밋 안 됨)과 같음' 처럼 고치거나 BASE 값을 직접 가리킨다.

#### D27. exp_seg_obj.sh 의 PAR=1 동시 학습 분기는 '쓰지 않는다' 고 적힌 죽은 분기

- 위치: train/label/exp_seg_obj.sh:34 `PAR`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 4-5줄 주석은 'PAR=1 … v5d 에서 시험해 보니 … 느렸다. 쓰지 않는다' 이다. 34-39줄 if [ "${PAR:-0}" = 1 ] 분기는 다른 스크립트나 기록의 실행 명령 어디에서도 PAR=1 로 부르지 않는다 (git grep 'PAR=1' 결과 이 파일 주석뿐). records/video_1212vm_labels.md 에는 '동시 학습이 더 느렸던 기록' 만 있다.
- 실행 영향: 최종 실행과 무관하다.
- 제안: 분기를 지우고 주석 한 줄(동시 학습이 더 느렸음)만 남긴다.

#### D28. exp_seg_robust.sh 백그라운드 평가에서 2>&1 이 sed 에 걸려 act_eval 오류가 .out 에 남지 않음, hsv_v 를 두 번 넘김

- 위치: train/label/exp_seg_robust.sh:23 `act_eval | sed > out 2>&1`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 22-26줄은 'python label/act_eval.py … | sed -n … > "$LOGS/act_curve_stress.out" 2>&1' 이다. 2>&1 은 sed 에만 걸리므로 act_eval 의 traceback 은 .out 파일이 아니라 바깥 로그로 간다. 34줄은 '$BASE hsv_v=0.6' 인데, $BASE(exp_config.sh:16)에 이미 hsv_v=0.4 가 있다. train_robust.py:105-111 은 kv 를 dict 에 넣으므로 뒤의 값이 이겨 0.6 이 된다. 결과는 맞지만 순서에 기대고 있다.
- 실행 영향: 최종 실행과 무관하다.
- 제안: 'python … 2>&1 | sed …' 처럼 2>&1 을 파이프 앞으로 옮긴다. hsv_v 는 BASE 를 고치거나 주석으로 '뒤 값이 이김' 이라고 적는다.

#### D29. json_to_yolo 는 checked 플래그를 보지 않아 prelabel_fix 의 '보류(pending)' 사진도 학습에 넣음

- 위치: train/label/json_to_yolo.py:28 `main`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: prelabel_fix.py:10·122-125 는 pending 사진을 checked=False 로 두고 'manual_to_yolo skips them' 이라 적음(manual_to_yolo.py:94 는 실제로 거름). json_to_yolo.py:28-31 은 모든 json 을 그대로 변환. 지금 records 의 fix_video_1212/1212v/1212m.json 은 pending 이 모두 0개라 실제 피해는 없음(직접 확인).
- 실행 영향: 로봇 실행과 무관. 앞으로 pending 을 쓰면 검수 안 된 라벨이 학습에 섞임.
- 제안: json_to_yolo 에서 `J.get('checked') is not True` 이면 건너뛰거나 경고.

#### D30. 물건 표에 cls='vinyl' 이 --obj 와 상관없이 고정

- 위치: train/label/merge_single.py:54 `main (objects 표 cls)`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: merge_single.py:54 `cls='vinyl'` 고정. single_prelabel.py:53 은 라벨 번호를 CLS3[a.obj] 로 씀. --obj 를 비닐이 아닌 물건(PA, YB 등)으로 쓰면 라벨은 0/2 인데 objects 표의 cls 열은 vinyl 이 됨. 지금까지 세 번(TV, OR, TV: vinyl/saeukkang/bongtu 기록)은 모두 비닐이라 결과는 맞음. build_obj_dataset 은 obj 열만 쓰므로 데이터셋 라벨은 영향 없음.
- 실행 영향: 로봇 실행과 무관.
- 제안: cls 를 {0:'paper',1:'vinyl',2:'plastic'}[CLS3[a.obj]] 로 계산.

#### D31. 물건→종류 표와 하드링크 함수, NAMES 상수가 여러 파일에 복사됨

- 위치: train/label/merge_yolo.py:19 `TO_CLS, link`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: 같은 7물건→3종류 표가 merge_yolo.py:19 TO_CLS, single_prelabel.py:17 CLS3, build_obj_dataset.py:21 SCHEME['cls3'] 에 세 번. 하드링크(실패 시 복사) 함수가 merge_yolo.py:23-27·merge_single.py:16-20 에 똑같이, json_to_yolo.py:39-42·build_obj_dataset.py:51-54 에 인라인으로. ['paper','vinyl','plastic'] 이 build_dataset·export·mine·apply·tag·manual_to_yolo·prelabel_seg·single_prelabel(+json_to_yolo CLS, objlabel/objcount/allcount NM)에 각각. 라벨 줄→다각형 마스크→잘라낸 타일 코드가 objlabel·objsheet_all·objcount·vinyl3·vinylcount·allcount 6곳. manual_to_yolo.py:29 scene_index 와 prelabel_seg.py:39 raw_index 도 같은 파일명 해석. merge_single.py:39-41 은 data.yaml 을 복사한 뒤 다시 읽어 덮어씀(merge_yolo.py:43-44 처럼 한 번에 쓰면 됨).
- 실행 영향: 로봇 실행과 무관. 동작은 같지만 규칙을 한 곳만 고치면 데이터셋끼리 종류 번호가 어긋날 위험.
- 제안: label/common.py 에 NAMES·OBJ→CLS 표·link·라벨 읽기 함수를 두고 import.

#### D32. 교차 모델 후보 뽑기가 test 장면도 포함해 'test 는 검수 판단에 안 씀' 원칙과 어긋남

- 위치: train/label/mine.py:28 `jobs (test 장면)`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: mine.py:28 `for s in fj['test']: jobs[s] = [0, 1]` 로 test 장면 사진에도 두 fold 모델 예측으로 miss/doubt/cls 후보를 냄 → apply.py 로 test 라벨이 모델 예측 쪽으로 고쳐질 수 있음. label/README.md:97 'split_v1.json: test 7장면은 학습·검수 판단에 쓰지 않음', folds.py:2 'test 장면은 절대 안 넣음'. review.md 로는 받아들인 후보 중 test 장면 것이 있었는지 알 수 없음.
- 실행 영향: 로봇 실행과 무관. v4 test 점수(results_v4.md)가 약간 부풀었을 가능성만 있고 최종 seg 모델 라벨과는 별개.
- 제안: test 장면을 jobs 에서 빼거나 docstring 에 'test 도 검수함(라벨 오류만 고침)' 을 명시.
- 검증 보정: mine.py:28 `for s in fj['test']: jobs[s] = [0, 1]` 는 맞습니다. 그런데 이는 의도된 설계입니다. folds.py:48 이 folds.json 에 'test' 를 따로 적는데, 그 키를 읽는 곳은 mine.py:28 뿐입니다. 두 fold 모델 모두 test 장면으로 학습하지 않았으므로(folds.py:20 assert) test 가 학습에 새지는 않습니다. label/README.md:97 의 '검수 판단에 쓰지 않음' 은 모델 선택·설정 판단을 뜻하는 것으로도 읽혀 모호합니다. 모델 예측으로 찾은 후보를 사람이 받아들여 test 라벨을 고치면 v4 test 점수가 모델 쪽으로 약간 치우칠 수 있다는 우려는 원리상 맞습니다. 다만 review.md 의 accept 번호만으로는 test 장면 후보가 있었는지 알 수 없습니다. review.md 에 적힌 수동 수정 scene_d1207_059 는 train 장면입니다.

#### D33. ncnn_parity 문서는 '로봇 코드와 같은 방법' 이라는데, 로봇의 agnostic NMS 는 빠져 있음

- 위치: train/label/ncnn_parity.py:8 `main`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: 8줄 'NCNN 은 로봇 코드(auto_grasp.py YoloDetector)와 같은 방법으로 연다' 이다. 하지만 robot/auto_grasp.py:272,288 의 YoloDetector 는 12/13 부터 predict(..., agnostic_nms=True) 로 종류를 가리지 않고 겹친 상자를 합친다. ncnn_parity.py:59-60 은 기본 NMS(종류별)를 쓴다. metadata.yaml 도 45-50줄에서 줄 단위로 직접 읽어 YoloDetector 의 yaml 읽기와 따로 논다. .pt 와 NCNN 의 일치 여부를 비교하는 목적 자체는 그대로 맞다.
- 실행 영향: 최종 실행과 무관하다. 로봇이 보는 상자 수와 이 도구가 세는 상자 수가 조금 다를 수 있다.
- 제안: 문서에 '여는 방법(task, imgsz)만 같음, NMS 는 기본값' 이라고 적거나 --agnostic 옵션을 둔다.
- 검증 보정: 차이는 실제로 있다. auto_grasp.YoloDetector 는 279·287줄에서 agnostic_nms=True 로 예측하고, ncnn_parity.py:59-60 은 기본(종류별) NMS 를 쓴다. 하지만 8줄 문서는 '같은 방법으로 연다: metadata.yaml 의 task, imgsz=(480, 640)' 이라고 같은 범위를 열기(task·imgsz)로 한정하고 있어서 지금도 틀린 말은 아니다. 시간 순서도 맞지 않는다. agnostic 은 e58bfb0(12/13 12:30 +0800 = 13:30 KST)에 들어왔고, ncnn_parity 는 9477b41(12/13 05:57 KST)로 그보다 먼저 만들어졌다. .pt 와 NCNN 을 같은 NMS 로 비교하므로 '변환이 같은 결과를 내는가' 라는 목적에는 문제가 없다. 45-50줄 metadata 줄 단위 읽기도 'task: segment' 에서 YoloDetector 의 yaml 읽기와 같은 값을 낸다.

#### D34. obj_eval.py: split_json 변수를 안 쓰고, --show 도움말은 '그림 저장' 인데 실제로는 bad.json 만 씀 (v4 detect 시절 도구)

- 위치: train/label/obj_eval.py:25 `split_json / --show`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 25줄 split_json = None 은 grep 결과 정의뿐이다. 17줄 --show help='틀린 것 그림 저장 폴더' 인데 86-88줄은 bad.json 만 쓰고 그림은 저장하지 않는다. 71·80줄 물건 목록(ball, carton, chocopie, snack, bag, bottle)과 3클래스 bbox 형식은 v4 상자 검출 시절(tag.py, tags_v4.json) 것이다. 부르는 곳은 exp_v4.sh:17 하나뿐이다 (git grep obj_eval.py).
- 실행 영향: 최종 실행과 무관하다 (12/07 v4 실험 기록).
- 제안: split_json 줄을 지우고 --show 도움말을 '틀린 것 목록(bad.json) 저장 폴더' 로 고친다.

#### D35. offline_plan 의 '넓음(wide)' 건너뜀 분류는 지금 계획에서 나올 수 없고, Task 1 의 other→vinyl 바꾸기도 빠져 있음

- 위치: train/label/offline_plan.py:82 `skip reason 'wide' / NAME_MAP`
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: 82줄은 plan['skip'] 에 '넓음' 이 들어 있으면 wide 로 센다. 그런데 robot/auto_grasp.py:1174-1177 은 12/12 부터 폭으로는 건너뛰지 않고 notes 에만 적는다. skip 은 '거리 …'(1179) 와 '옆 물체와 너무 가까움'(1183) 두 가지뿐이다. 또 최종 run_wrist_task.py:187 은 ag.NAME_MAP.update({'other': 'vinyl'})(66줄 TASK1_NAME_MAP)로 other 를 비닐로 바꾸는데, offline_plan 은 NAME_MAP 을 정하지 않는다. 그래서 cls4 최종 모델의 other 물체는 이름 'other' 로 계획된다 (CLOSE_BY_CLS 170, soft 규칙 적용 안 됨).
- 실행 영향: 최종 실행과 무관하다. 오프라인 시험 결과가 지금 로봇 행동과 다르게 나올 뿐이다.
- 제안: wide 분기를 지우고, --task1 같은 옵션으로 ag.NAME_MAP 을 run_wrist_task 와 같게 맞춘다. 아니면 12/08 기록용이라고 적는다.

#### D36. pose_check.py main 의 img 변수를 안 씀

- 위치: train/label/pose_check.py:76 `img`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 76줄 img = f"{a.ds}/{a.split}/images/{n}.jpg" 는 그 뒤에 쓰이지 않는다 (AST 검사: 대입만 있고 읽기 없음). 사진은 89줄과 123줄에서 경로를 다시 만들어 읽는다.
- 실행 영향: 최종 실행과 무관하다.
- 제안: 76줄을 지운다.

#### D37. index.csv 를 BOM 없이 읽어 prelabel_fix·prelabel_boxedge 와 인코딩 처리가 다름

- 위치: train/label/prelabel_autofix.py:39 `main`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: prelabel_autofix.py:39 `csv.DictReader(open(a.index))`, prelabel_fix.py:80 과 prelabel_boxedge.py:6 은 encoding='utf-8-sig'. m200ft 번호표를 만든 scratchpad sheets.py:30 은 utf-8-sig(BOM)로 씀 → 그 index 를 autofix 에 넣으면 첫 열 이름이 '﻿no' 가 되어 KeyError. 실제로 autofix 를 쓴 1212v/m 세션 번호표(revsheet.py:7)는 BOM 이 없어 문제없었음.
- 실행 영향: 로봇 실행과 무관.
- 제안: open(a.index, encoding='utf-8-sig') 로 통일.

#### D38. stress_eval 의 1차 'noise' 람다가 아래 noise() 함수와 같은 계산을 따로 적음

- 위치: train/label/stress_eval.py:64 `PERTURB['noise'] / noise`
- 심각도: 낮음 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: 64줄 'noise': lambda im, rng: np.clip(im + rng.normal(0, 12, im.shape), 0, 255).astype(np.uint8) 와 123-124줄 noise(img, rng, sigma) 는 sigma=12 일 때 같은 식이다. noise() 는 PERTURB2 의 warmnoise·noise2 에서만 쓰인다.
- 실행 영향: 최종 실행과 무관하다. 바꿔도 난수 순서가 같아 결과가 같다.
- 제안: 64줄을 lambda im, rng: noise(im, rng, 12) 로 바꾼다 (noise 정의를 위로 옮겨야 함). 그대로 둬도 된다.
- 검증 보정: 64줄 람다와 123-124줄 noise(img, rng, sigma) 는 sigma=12 일 때 같은 식이고, 같은 rng 호출 한 번이라 결과도 같다. 중복은 맞다. 하지만 제안의 '(noise 정의를 위로 옮겨야 함)' 은 틀렸다. 람다 몸체는 호출할 때 전역 이름 noise 를 찾고, 호출은 모듈이 다 읽힌 뒤 main()·act_eval·ncnn_parity 에서만 일어나므로 정의를 옮길 필요가 없다.

#### D39. 쓰지 않는 상수·변수와 사소한 정리 거리

- 위치: train/label/tag.py:11 `NAMES, v`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: AST 검사: tag.py:11 NAMES 는 정의만 있고 읽는 곳 없음, tag.py:18 `h, s, v` 의 v 미사용, filter.py:50 루프 변수 fid 미사용. build_obj_dataset.py:67 `os.system(f'cp {a.src}/split.json {a.out}/')` 는 따옴표 없는 셸 호출(공백 경로에서 깨짐, shutil.copy 로 충분). single_prelabel.py:72 collections_count 는 한 번 쓰는 보조 함수. 기록 prelabel_m200ft_check.md:7 은 `geomcheck.py`, `boxedge.py` 라고 적었지만 저장소 이름은 prelabel_geomcheck.py, prelabel_boxedge.py.
- 실행 영향: 로봇 실행과 무관. 지워도 동작 같음.
- 제안: 미사용 이름 삭제, os.system 을 shutil.copy 로, 기록의 파일 이름을 고침.

#### D40. train_robust.py 의 --no-robust 는 어디서도 안 쓰이고, 실제로 돌린 rb2 학습 명령은 어느 스크립트에도 없음 (rb·rb2 목록은 복사본)

- 위치: train/label/train_robust.py:100 `--no-robust / robust_augs2`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: git grep 'no-robust\|no_robust' 결과는 train_robust.py:100,112 정의뿐이다. --aug rb2(robust_augs2, Glare)는 exp_seg_robust.sh 에 없고, records/robust_v5d.md:281-294(4-7, 4-8)에 손으로 돌린 기록만 있다. 결과가 rb 와 같아서 rb 를 그대로 썼다. robust_augs2(67-90줄)는 robust_augs(26-41줄)의 10개 항목 가운데 8개를 그대로 복사하고 2개만 폭을 바꿨다 (GaussNoise std, MotionBlur 15→21). 그래서 한쪽만 고치면 둘이 어긋날 수 있다.
- 실행 영향: 최종 실행과 무관하다. 최종 모델 v5d_c4_rb 학습 경로(exp_seg_robust.sh:33 → 기본 --aug rb)에는 영향이 없다.
- 제안: --no-robust 를 지우거나 그대로 둔다 (비교용이라 기록 가치가 있음). rb2 는 robust_augs() 목록에 Glare·노출을 끼워 넣는 식으로 만들고, rb2 학습 한 줄을 exp_seg_robust.sh 에 주석으로 남긴다.

#### D41. 최종 모델 폴더의 model_ncnn.py 는 내보내기 때 생긴 시험 파일로, 아무도 안 부르고 실행하면 /tmp 경로 때문에 깨짐

- 위치: train/ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model/model_ncnn.py:11 `test_inference`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: ultralytics/pnnx 가 NCNN 으로 내보낼 때 만든 자동 생성 파일이다. 11-12줄이 '/tmp/tmpzd98g3l3/model_ncnn_model/model.ncnn.param|bin' 을 고정 경로로 열어서 지금은 실행하면 깨진다. torch 도 import 한다 (3줄. 파이 로봇 환경엔 필요 없음). numpy 는 import 만 하고 쓰지 않는다 (1줄). git grep model_ncnn 결과는 이 파일 안 두 줄뿐이다. ultralytics NCNN 로더(auto_grasp.YoloDetector)는 이 파일을 쓰지 않는다. 이 폴더는 .gitignore:15 'train/ncnn_*/' 와 '*.pt' 에 걸리는데, f00aaa1 에서 강제로 추가됐다 (커밋 메시지는 '.gitignore 예외로' 라고 했지만 .gitignore 는 바뀌지 않음. git check-ignore --no-index 로 확인). 최상위 README.md:14 의 'cp -r ../train/ncnn_wrist_seg_v5d_c4_rb models/' 로 로봇 models/ 에도 복사된다.
- 실행 영향: 최종 실행은 이 파일을 읽지 않는다 (run_wrist_task.py:81 이 480x640_ncnn_model 폴더를 ultralytics 로 열고 .param/.bin/metadata.yaml 만 씀). 지워도 동작은 같다.
- 제안: model_ncnn.py 를 git 에서 빼고, .gitignore 에 '!train/ncnn_wrist_seg_v5d_c4_rb/' 예외를 실제로 적어 커밋 메시지와 맞춘다.

### E. sim/, report/ — 19개 (높음 1, 중간 5, 낮음 13)

#### E1. check_mujoco.py 가 어떤 Python 으로도 컴파일되지 않음 (이미 알려진 문제)

- 위치: sim/check_mujoco.py:268 `plot`
- 심각도: 높음 · 분류: 깨짐 · 판정: 확인
- 근거: 268줄 xxd 결과: 정규식 문자 클래스가 `r'[^` + 0x00 + `-` + 0x7F + `]+'` 로 실제 NUL·DEL 바이트이고, `f'` 바로 뒤에 0x0A(실제 줄바꿈)가 있음. 파일 전체 NUL 1개. compile() 결과: Python 3.9.6 `ValueError: source code string cannot contain null bytes`, 3.11.13·3.14.3 `SyntaxError: source code string cannot contain null bytes`. 12/15 이동 커밋 9021fd5 는 이 파일의 29줄(sys.path 를 robot/ 로)만 고쳤는데, 파일이 컴파일되지 않아 그 수정도 실행으로 확인할 수 없는 상태.
- 실행 영향: 최종 실행(run_wrist_task Task1/--task2)과 무관. git grep 으로 sim/ 을 import 하는 곳이 없고, README.md:42 에 설명 한 줄만 있음.
- 제안: 268-269줄을 `ax.set_title(re.sub(r'[^\x00-\x7f]+', ' ', name).strip() + f'\n{[round(v) for v in sv]}', fontsize=8)` 처럼 이스케이프로 고칠 것. 아니면 동작하지 않는 기록 파일이라고 README 에 적을 것.

#### E2. 보고서용 Python 스크립트 4개가 저장소에서 그대로는 실행되지 않음 (import 경로, 파이 절대경로)

- 위치: report/final_report_src/clean_fig3.py:3 `run_wrist_task / auto_grasp / box_plan / claude_cls import`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: clean_fig3.py:3, fig_cup_replay_mac.py:6, mem_bench.py:10, claude_models_evalset.py:3 이 sys.path 설정 없이 robot 모듈을 이름만으로 import 함. 저장소에서 실행하면 `ModuleNotFoundError: No module named 'run_wrist_task'` / `'claude_cls'` (직접 확인). 경로도 하드코딩되어 있음: clean_fig3.py:6 `/home/pi/choi/dofbot_task2/results/wrist_task/`, 35-38줄 출력 `/tmp/rbtest/f3_*.jpg`; mem_bench.py:16 같은 파이 경로, 4줄 /proc/self/status(리눅스 전용); claude_models_evalset.py:4,19 `/tmp/rbtest/evalset/`. 이 폴더는 저장소에 없고, build_full.js:399 에 따르면 파이 /tmp 는 재부팅 때 지워질 수 있음. 반면 API 는 맞음: 스텁으로 import 해 보니 이 스크립트들이 쓰는 R./ag./bp. 속성 34개가 모두 있고, find_objects(img, near_y, dr), plan_grasp(obj, base, table, h_hint, force, others, rot), draw_plan(img, obj, plan), YoloDetector(path, conf, agnostic), ClaudeClassifier(model) 시그니처가 호출부와 맞음. robot/ 이동의 영향: 맥에서 저장소 루트를 PYTHONPATH 로 주고 돌리던 fig_cup_replay_mac.py('맥에서 best.pt 로 재현')는 이제 PYTHONPATH=robot 이 필요함. 모델 폴더 robot/models 도 지금 맥에는 없음.
- 실행 영향: 최종 실행과 무관. 보고서 그림·측정을 다시 만들 때만 문제가 됨.
- 제안: 각 스크립트 앞에 `sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'robot'))` 를 넣고, 데이터 폴더는 인자로 받을 것. 아니면 머리말에 '파이 ~/choi/dofbot_task2 에서 PYTHONPATH=. 로 실행'처럼 실행 방법을 적을 것.

#### E3. make_history.py 가 이전 Claude 세션의 임시 폴더에 출력함

- 위치: report/final_report_src/make_history.py:255 `p`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: 255줄 `p = "/private/tmp/claude-501/s/750809471502/scratchpad/train_history.json"`. build_full.js:193 이 읽는 파일은 `path.join(__dirname, 'train_history.json')` = report/final_report_src/train_history.json. make_history 를 출력 경로만 바꿔 다시 실행해 보니 결과가 저장소의 train_history.json 과 완전히 같았음(46행·메모 15줄). 즉 저장소 파일은 손으로 복사한 것이고, 스크립트를 다시 돌려도 build_full.js 가 읽는 파일은 바뀌지 않음. 다른 세션이나 다른 기계에서는 그 폴더가 없어 open() 이 FileNotFoundError 로 멈춤. 259-264줄의 길이 검사 print 는 작성 중 쓰던 디버그 출력이 남은 것.
- 실행 영향: 최종 실행과 무관(보고서 표 데이터 생성용).
- 제안: `p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'train_history.json')` 로 바꾸고, 길이 검사 print 를 지우거나 옵션으로 돌릴 것.

#### E4. 발표 자료 v1 생성기 deck.js 는 deck2.js + post2.py 로 대체된 옛 버전이고 코드도 겹침

- 위치: report/presentation_src/deck.js:1 `deck.js`
- 심각도: 중간 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: 둘 다 20쪽 16:9 맑은 고딕 발표 자료를 만듦(deck.js:1, deck2.js:1). 색 K, THEME, pres 설정, chips, 마스터, table(), chart 옵션(deck.js chartBase / deck2.js chartOpt)이 거의 같음. deck.js:614-625 에서 JSZip 으로 차트의 multiLvlStrRef→strRef 를 바꾸는 정규식(621줄)이 post2.py:32-33 fix_chart 의 정규식과 똑같음. 결과물은 둘 다 커밋됨(report/final_presentation.pptx, final_presentation_v2.pptx). build_full.js:536-537 은 v1 을 '카메라 1대·IK·비용 절감 강조판', v2 를 '20장'으로 따로 적음. 다른 코드에서 deck.js 를 부르는 곳은 없음(git grep 결과는 report_material.md:849 설명뿐).
- 실행 영향: 최종 실행과 무관.
- 제안: v1 을 기록으로만 둘 거라면 README·report_material 에 'v1(보관)'이라고 적거나 archive/ 로 옮길 것. 계속 쓸 거라면 공통 헬퍼와 차트 후처리를 한 파일로 모을 것.
- 검증 보정: 코드가 겹치는 것은 맞음. deck.js:621 의 multiLvlStrRef→strRef 정규식은 post2.py:32 fix_chart 와 패턴이 같고, 색 K·THEME·표·차트 헬퍼도 비슷함. git grep 으로 deck.js 를 언급하는 곳은 deck.js:2 머리말과 report_material.md:849 뿐임. 하지만 deck.js 를 'deck2.js 로 대체된 옛 버전'이라고 볼 수는 없음. deck.js 는 지금도 커밋된 별도 결과물 report/final_presentation.pptx(v1)를 만드는 유일한 스크립트임. build_full.js:536 은 v1 을 자체 드라이브 링크가 있는 '카메라 1대·IK·비용 절감 강조판'으로, 537줄은 v2(20장)를 따로 적음. report_material.md:849-860 에도 v1 의 구성과 사용자 요청 3가지가 따로 기록되어 있음. img/label_example.jpg 를 쓰는 것도 deck.js 뿐임. 그러니 deck.js 를 지우면 v1 을 다시 만들 수 없음.

#### E5. 발표 자료 스크립트가 이 맥의 절대경로와 선언되지 않은 패키지에 의존함

- 위치: report/presentation_src/deck2.js:6 `SKILL / RES / FS`
- 심각도: 중간 · 분류: 깨짐 · 판정: 확인
- 근거: deck.js:5-6 과 deck2.js:6-7 이 `/Users/choejeong-in/.claude/skills/synced/48884e38-…/pptx/scripts/apply_theme.js` 를 require 함. Claude 스킬 동기화 폴더라 지금은 있지만 저장소 밖임. deck2.js:10 RES 와 460줄 FS 는 `/Users/choejeong-in/Desktop/무제 폴더/피지컬AI/dofbot/report/evidence/...` 를 절대경로로 읽음. 같은 파일 안 IMG/OUT 은 path.join(__dirname, …) 을 씀. 저장소에 package.json 이 없어(git ls-files 확인) docx·pptxgenjs·jszip 이 선언되어 있지 않음. 이 맥에서 node require.resolve('docx'), require.resolve('pptxgenjs') 모두 실패하고, python3 에는 post2.py 가 쓰는 lxml 과 audit2.py 가 쓰는 python-pptx 가 없음.
- 실행 영향: 최종 실행과 무관. 저장소 폴더를 옮기거나 다른 기계에서 받으면 발표 자료를 다시 만들 수 없음.
- 제안: RES·FS 는 `path.join(__dirname, '..', 'evidence', …)` 로 바꿀 것. apply_theme.js 는 report/presentation_src 로 복사하거나, 없으면 건너뛰도록 할 것. report/ 에 package.json(docx, pptxgenjs)과 파이썬 의존성 메모를 둘 것.

#### E6. 시뮬레이션 자세 목록이 옛 책상 높이·상단 카메라 PARK·옛 수거 위치 기준

- 위치: sim/check_mujoco.py:42 `TABLE_Z / MIN_Z / poses`
- 심각도: 중간 · 분류: 옛 코드 잔재 · 판정: 부분적으로 맞음
- 근거: 42-43줄 TABLE_Z=-4.0, MIN_Z=-5.0 은 12/13 실측 전 가정이고, grasp.py:75-76 주석에 '코드는 -4 로 가정 → MIN_Z(-5) 까지 내려가면 책상을 1~2.5cm 밀어붙임'이라고 적혀 있음. 지금 바닥은 robot/table_floor.json(z -2.02~-0.88)이고 grasp.table_floor()(grasp.py:133)가 씀. 150줄 'PARK 접은 자세' [90,150,120,100,90]은 capture_dataset.py:42 의 상단 카메라 촬영용 PARK('상단 사진 찍을 때 팔')이고, 최종 경로에서 쓰는 곳은 capture_dataset.py·run_task.py:276 뿐임. 164줄 놓기 위치 (paper 150/25, vinyl 30/25, plastic 90/27, z -1·4)는 place.py:36-39 DEFAULT_BINS 이고, 지금 robot/bins.json 은 base 136.9/42.9/87.9, drop_r 29.0/28.75/29.0, drop_z 4.0 임. 13줄 docstring '모델에서 책상이 -4cm 로 나오는 이유 확인'도 옛 가정. 앞 보기 자세 FWD(auto_grasp.py:52)는 목록에 없음. 149줄 docstring 은 '코드가 실제로 보내는 자세들'이라고 적혀 있지만 실제와 다름.
- 실행 영향: 최종 실행과 무관. 다만 문법 오류를 고쳐 돌려도 지금 코드의 자세가 아니라 12/06 시점 자세를 검사함.
- 제안: bins.json·table_floor.json 을 읽어 놓기 자세와 책상 높이를 만들고, PARK 대신 OBS/FWD 자세를 넣을 것. 아니면 docstring 에 '12/06 기준 기록'이라고 적을 것.
- 검증 보정: 큰 줄기는 맞음. TABLE_Z=-4.0(42줄)과 13줄 docstring 은 12/13 실측 전 가정이고, 지금 코드는 grasp.py:322 에서 table_floor()(table_floor.json, z -2.02~-0.88)로 바닥을 막음. 150줄 PARK [90,150,120,100,90] 은 capture_dataset.py:42 값이고, 쓰는 곳은 capture_dataset.py:193 과 run_task.py:276·288 뿐이라 run_wrist_task 경로에는 없음. 164줄 놓기 위치는 place.py:36-39 DEFAULT_BINS 와 같고, 지금 bins.json 은 base 136.9/42.9/87.9, drop_r 29.0/28.75/29.0, drop_z 4.0 임. 그런데 근거 한 부분이 틀림. 43줄 MIN_Z=-5.0, DESCEND_TOPS=(2,1,0,-1), HOVER=8.0 은 지금 grasp.py:34·37·38 상수(HOVER_Z, MIN_Z, DESCEND_TOPS)와 값이 같고, grasp.plan_descent(grasp.py:276)가 지금도 descent_plan 의 하한으로 MIN_Z 를 씀. 그러니 '실측 전 가정'인 것은 MIN_Z 값이 아님. 지금 코드에 있는 table_floor 제한을 시뮬레이션이 빼먹은 것이 문제임. 또 관찰 자세(OBS, 150-151줄 '관찰 자세 1번 90/45/135')는 이미 목록에 있음.

#### E7. build.js 와 build_full.js 의 헬퍼 약 80줄이 중복되고, build.js 에는 옛 수치와 쓰이지 않는 경로 후보가 남아 있음

- 위치: report/final_report_src/build.js:205 `fp / FIGURE / TABLE`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: 두 파일은 다른 문서(10쪽 제출본 / 팀원 공유판)이지만 rich, P, H1, H2, GAPP, cellP, TABLE, FIGURE, EQ, REFH, REF, footer, 섹션 조립(build.js:22-85,361-379 / build_full.js:28-81,592-603)이 거의 같음. 다른 점은 번호를 자동으로 매기는지, 라벨 참조를 쓰는지 정도. build.js:205 의 두 번째 후보 `path.join(__dirname, '..', 'failures.json')` 는 report/failures.json 이라 없는 파일이고, 둘 다 없으면 fp 가 undefined 인 채 readFileSync 로 감. build.js:155·161 의 카메라 수치(판 위 27.7 cm, 15.3-28.2 cm, 4.7 cm)는 build_full.js:219·534 에서 '옛 값, 26.5 cm, 15.3~28.7 cm, 5.0 cm로 고칠지 결정 필요'라고 적은 값임.
- 실행 영향: 최종 실행과 무관.
- 제안: 공통 헬퍼를 report/final_report_src/docx_helpers.js 로 빼고, 없는 경로 후보는 지우고 파일이 없을 때 오류 메시지를 낼 것. build.js 본문 수치는 제출본이라 그대로 둘지 정할 것.

#### E8. 생성 스크립트의 출력 위치가 커밋된 결과물 위치와 다름

- 위치: report/final_report_src/build.js:382 `out / OUT`
- 심각도: 낮음 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: build.js:382 는 final_report_src/final_report.docx, build_full.js:618 은 final_report_src/final_report_full.docx, deck.js:8 은 presentation_src/final_presentation.pptx, deck2.js:9 는 presentation_src/final_presentation_v2.raw.pptx 에 씀. 커밋된 결과물은 report/final_report.docx, report/final_report_full.docx, report/final_presentation*.pptx(git ls-files)라, 다시 만들면 src 폴더에 추적되지 않는 사본이 생기고 손으로 옮겨야 함. build_full.js:614 는 실행할 때마다 추적 중인 labels.json 을 다시 씀(두 번 빌드 방식이라 의도된 동작).
- 실행 영향: 최종 실행과 무관.
- 제안: 출력 경로를 path.join(__dirname, '..', …) 로 맞추거나, src 폴더의 *.docx·*.pptx 를 .gitignore 에 넣을 것.
- 검증 보정: build.js:382 는 final_report_src/final_report.docx, build_full.js:617 은 final_report_src/final_report_full.docx, deck.js:8 은 presentation_src/final_presentation.pptx 에 씀. git ls-files 로 커밋된 결과물은 report/final_report.docx, final_report_full.docx, final_presentation.pptx, final_presentation_v2.pptx 이고, .gitignore 에 *.docx·*.pptx 규칙은 없음. 이 셋은 주장이 맞음. 하지만 deck2.js:9 의 final_presentation_v2.raw.pptx 는 일부러 둔 중간 파일임. deck2.js:2 머리말에 '후처리: post2.py' 라고 적혀 있고, post2.py:5 는 SRC, DST 를 인자로 받으므로 최종 v2 위치는 실행할 때 정함. 그래서 v2 는 '출력 위치가 다르다'에 넣기 어려움. build_full.js:610 의 labels.json 다시 쓰기는 후보도 말했듯 두 번 빌드 방식이라 의도된 동작임.

#### E9. build_full.js 의 H3 헬퍼는 정의만 있고 호출되지 않음

- 위치: report/final_report_src/build_full.js:43 `H3`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: grep -n 'H3' build_full.js 결과는 43줄 정의 한 곳뿐이고 `H3(` 호출이 없음. build.js 에는 H3 가 아예 없음.
- 실행 영향: 최종 실행과 무관.
- 제안: H3 정의를 지울 것.

#### E10. 한 번만 도는 반복문과 필요 없는 하드웨어 흉내 모듈이 남아 있고, clean_fig3.py 와 로직이 겹침

- 위치: report/final_report_src/fig_cup_replay_mac.py:15 `dr`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 15줄 `for dr in (0.0,):` 는 한 번만 돌아서, 19줄 `if dr else table` 분기와 27줄 `int(dr > 0)` 는 항상 같은 값임. clean_fig3.py:17 의 `(0.0, ag.FWD_DR)` 반복을 복사하고 남은 흔적. 3-5줄은 Arm_Lib·smbus·smbus2 를 흉내 내는데, git grep 결과 robot/ 에서 smbus·smbus2 를 import 하는 곳이 없고 Arm_Lib 는 capture_sweep.py:108 Arm.__init__ 안에서 dry 가 아닐 때만 import 하므로 import 단계에서는 필요 없음. putText 를 끄고 draw_plan 을 하는 부분과 RADIAL_AXIS 를 2.0/0.7 로 바꾸는 부분은 clean_fig3.py:16-32 와 같은 로직임.
- 실행 영향: 최종 실행과 무관.
- 제안: 반복문을 없애고 dr=0 으로 고정하고, 흉내 모듈 줄을 지울 것. 두 스크립트의 공통 부분은 함수 하나로 모을 것.

#### E11. full_data.json 은 evidence CSV 를 손으로 복사한 것이고, 만드는 스크립트가 없음

- 위치: report/final_report_src/full_data.json:1 `fails / runs`
- 심각도: 낮음 · 분류: 중복 · 판정: 확인
- 근거: 파이썬으로 비교해 보니 full_data.json['fails'](66행, 머리줄 포함)는 report/evidence/failures.csv 와 완전히 같음. ['runs'] 는 20행으로, 지금 evidence/runs.csv(24행: 219ac7f 에서 12/14 공식 시험 4행 추가)의 옛 스냅숏임. full_data 를 쓰는 곳은 build_full.js:2,15 뿐이고 만드는 코드는 저장소에 없음. build.js 가 읽는 failures.json(56건, area/symptom/cause/fix/result/sec)도 같은 실패 기록의 다른 판임.
- 실행 영향: 최종 실행과 무관.
- 제안: build_full.js 가 evidence/failures.csv·runs.csv 를 직접 읽게 하거나, full_data.json 을 만드는 스크립트를 함께 커밋할 것.

#### E12. 쓰지 않는 import 와 예외를 조용히 삼키는 부분 (mem_bench, claude_models_evalset)

- 위치: report/final_report_src/mem_bench.py:2 `os, sys, e`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: AST 검사 결과 mem_bench.py:2 의 os·sys 와 claude_models_evalset.py:2 의 time 은 쓰이지 않음. mem_bench.py:8 의 numpy 는 RSS 를 재려고 일부러 넣은 것이라 그대로 둬도 됨. mem_bench.py:30-31 `except Exception as e: pass` 는 plan_grasp 실패를 숨겨서, 보고서의 '잡기 계획 중앙값 0.014 s'(build.js:286)가 성공한 경우만 센 값이 됨. 출력에 횟수(%d번)는 나옴.
- 실행 영향: 최종 실행과 무관.
- 제안: 쓰지 않는 import 를 지우고, 예외 횟수를 세어 함께 출력할 것.

#### E13. 보고서 1차 초안 HTML 이 아무 데서도 쓰이지 않고 남아 있음

- 위치: report/final_report_src/old_single_column.html:1
- 심각도: 낮음 · 분류: 옛 코드 잔재 · 판정: 확인
- 근거: git grep 'old_single_column' 결과 0건. report_material.md 6-28 에 '1차(한 단, HTML): 절 구성이 예시와 달랐음'으로 적힌 초안이고, 같은 커밋 e2c0f6c 에서 build.js(두 단 docx)로 대체됨.
- 실행 영향: 최종 실행과 무관.
- 제안: 보관할 거라면 archive/ 로 옮기거나 파일 이름 옆에 설명을 둘 것. 아니면 지울 것.

#### E14. audit2.py 가 Python 3.11 이하에서 문법 오류

- 위치: report/presentation_src/audit2.py:28
- 심각도: 낮음 · 분류: 깨짐 · 판정: 확인
- 근거: 28줄 f-string 식 안에 `re.search(r"<a:latin typeface=\"([^\"]*)\"", blk)` 처럼 역슬래시가 있음. compile 결과 /usr/bin/python3(3.9.6)과 homebrew python3.11(3.11.13)에서 `SyntaxError: f-string expression part cannot include a backslash`. 3.12 이상(맥 기본 python3 3.14.3)에서만 됨. 파이는 3.11.2.
- 실행 영향: 최종 실행과 무관(발표 자료 형식 검사 도구).
- 제안: 세 값을 먼저 변수로 꺼내 두고 f-string 에는 변수만 넣을 것.

#### E15. 어느 스크립트도 쓰지 않는 그림 8개와 fig/·img/ 중복 9쌍

- 위치: report/presentation_src/img/label_combo_paper.jpg:1
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 부분적으로 맞음
- 근거: img/label_1_labelimg_box.jpg, label_1b_box_paper.jpg, label_2_sam_polygon.jpg, label_2b_polygon_paper.jpg, label_combo_paper.jpg, label_combo_bottle.jpg 와 fig/·img/ 의 f3_c_cup5_before.jpg, f3_d_cup5_after.jpg 는 *.js/*.py/*.swift/*.html 어디에서도 이름이 나오지 않음(grep). 커밋된 pptx·docx 4개를 풀어 media md5 를 비교해도 들어 있지 않음. deck2.js:314 는 여전히 f3_c.jpg·f3_d.jpg 를 씀(4230074 '그림 5(c)(d) 대체'는 스크립트에 반영되지 않음). final_report_src/fig 와 presentation_src/img 에는 md5 가 같은 파일 9쌍(f3_a~d, fig1/2/5.png, label_strip.jpg 등)이 있음.
- 실행 영향: 최종 실행과 무관.
- 제안: cup5 그림을 쓰기로 했다면 deck2.js·fig3.html 에 반영할 것. 아니면 '외부 문서용'이라고 적어 둘 것. 공용 그림은 한 폴더에 두고 두 스크립트가 같이 읽게 할 것.
- 검증 보정: 주장의 중심은 맞음. git grep 으로 label_1_labelimg_box, label_1b_box_paper, label_2_sam_polygon, label_2b_polygon_paper, cup5 는 0건이고, label_combo_* 는 report_material.md:908 에만 나옴. 커밋된 docx·pptx 4개의 media md5 와 비교해도 이 8개는 들어 있지 않음(--). deck2.js:314 와 fig/fig3.html:9-10 은 아직 f3_c.jpg·f3_d.jpg 를 씀. 4230074 는 cup5 그림 4개와 fig_cup_replay_mac.py 만 추가했음. 바로잡을 점: md5 가 같은 fig/·img/ 짝은 9쌍이 아니라 10쌍임(f3_a, f3_b, f3_c, f3_d, f3_c_cup5_before, f3_d_cup5_after, fig1, fig2, fig5, label_strip). 또 label_combo_* 는 report_material.md:908 에 ab24bb4 결과물로 적혀 있음. 4230074 커밋 메시지는 '그림 5(c)(d) 대체'이므로 cup5 그림은 저장소 밖 Google Docs 제출본에 쓰였을 가능성이 큼. 그러니 지우면 그 그림의 유일한 사본을 잃을 수 있음.

#### E16. label_combo_draw.swift 의 mode 1·2 분기는 실행되지 않는 복사본

- 위치: report/presentation_src/label_combo_draw.swift:30 `render`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 54줄에서 `render(3, …)` 만 부르고, mode 3 은 28줄 continue 로 끝나므로 30-49줄(mode==1 분기와 else 분기)에는 닿지 않음. 1-49줄은 label_example_draw.swift 1-39줄을 그대로 복사한 것이고, 그 파일이 44줄에서 render(1)·render(2) 를 부름.
- 실행 영향: 최종 실행과 무관.
- 제안: label_combo_draw.swift 에서 mode 1·2 분기를 지우거나, 두 swift 파일을 mode 인자를 받는 하나로 합칠 것.

#### E17. charset 값을 한 번 돌아서 만드는 코드

- 위치: report/presentation_src/post2.py:9 `EA`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: 9줄 `EA = f'<a:ea typeface="{FONT}" charset="-127"/>'.replace('-127', '129')` 는 결국 charset="129" 문자열을 만드는 것임. audit_v2.txt:3 에서도 ea charset 129 만 나옴.
- 실행 영향: 최종 실행과 무관.
- 제안: `EA = f'<a:ea typeface="{FONT}" charset="129"/>'` 로 바로 쓸 것.

#### E18. 쓰지 않는 import fk 와 robot 상수를 복사해 둔 부분

- 위치: sim/check_mujoco.py:36 `fk`
- 심각도: 낮음 · 분류: 안 쓰는 코드 · 판정: 확인
- 근거: 36줄 `from arm_ik import L2, L3, L4, H0, descent_plan, fk, ik, ik_fixed` 가운데 fk 는 AST 상 한 번도 쓰이지 않음(ast 검사 'unused import fk'). 78-88줄 ours_xyz 가 평면 FK 를 다시 구현함. 34줄 LIMITS 흉내 값은 capture_sweep.py:64-71 과 지금은 같고, 43줄 DESCEND_TOPS/MIN_Z/HOVER 는 grasp.py:35-38 의 복사본이라 한쪽만 바뀌면 어긋남.
- 실행 영향: 최종 실행과 무관.
- 제안: fk import 를 지울 것. 상수는 grasp 에서 읽거나(grasp 는 capture_sweep.Arm 을 import 하므로 흉내 모듈에 Arm 을 추가해야 함), 적어도 '출처 grasp.py' 주석을 달 것.

#### E19. 같은 URDF 를 세 번 고쳐 쓰고 세 번 파싱함

- 위치: sim/check_mujoco.py:46 `load`
- 심각도: 낮음 · 분류: 중복 · 판정: 부분적으로 맞음
- 근거: main() 의 179줄에서 load(a.model)을 한 번 부르고, 190-192줄 그리퍼 부호 반복(sg in (1,-1))에서 두 번 더 부름. load() 는 매번 dofbot_orig.urdf 를 읽어 dofbot_mj.urdf 를 다시 쓰고(55줄) MjSpec.from_file 로 파싱함. 첫 번째 model(180줄)은 fit_mapping 에만 쓰이고 204줄에서 버려짐.
- 실행 영향: 최종 실행과 무관. 시뮬레이션 시간도 조금 늘어날 뿐.
- 제안: URDF 문자열 변환은 한 번만 하고, MjSpec.from_string 이나 spec.copy() 로 그리퍼 부호별 모델을 만들 것.
- 검증 보정: 중복 자체는 맞음. 179줄에서 load(a.model) 를 한 번 부르고, 190-191줄 for sg in (1,-1) 안에서 두 번 더 불러 모두 세 번임. load() 는 그때마다 dofbot_orig.urdf 를 읽어 55줄에서 dofbot_mj.urdf 를 다시 쓰고 MjSpec.from_file 로 파싱함. 첫 model 은 182줄 출력과 184줄 fit_mapping 에만 쓰이고 204줄에서 바뀜. 하지만 add_gripper 가 spec 을 직접 바꾸므로 그리퍼 부호마다 spec 이 따로 있어야 하고, 시뮬레이션 기록 도구라 드는 시간도 무시할 정도임. 그리고 제안한 MjSpec.from_string 은 위험함. 49줄 compiler meshdir="meshes" 는 상대경로라 파일로 읽을 때는 모델 파일 폴더 기준으로 찾지만, 문자열로 읽으면 기준 폴더가 없어 메시를 못 찾을 수 있음.

### F. 저장소 전반 (README, .gitignore) — 3개 (높음 0, 중간 1, 낮음 2)

#### F1. 로봇(파이) 실행 환경의 의존성 목록·버전 고정 파일이 저장소에 없음 (requirements·package.json 없음)

- 위치: README.md:13
- 심각도: 중간 · 분류: 정리 · 판정: 부분적으로 맞음
- 근거: git ls-files 241개 중 requirements*.txt, pyproject, setup.py, environment, package.json 은 하나도 없습니다(report/evidence/requirements.md 는 공지 항목 표). AST 로 import 를 모아 보면 robot/ 이 쓰는 외부 패키지는 ultralytics(auto_grasp.py:265), yaml(auto_grasp.py:272), ncnn(run_wrist_task.py:80), anthropic(claude_cls.py:53), cv2, numpy, Arm_Lib(capture_sweep.py:52,108 /home/pi/colcon_ws/src/Arm_Lib) 이고, 외부 실행 파일 v4l2-ctl(detect_yolo.py:65 subprocess.run, FileNotFoundError 를 잡지 않음)도 씁니다. 버전은 기록 문서에만 흩어져 있습니다: records/field_test_20261211.md:10 '시스템 ultralytics 8.0.227 은 YOLO11 을 못 읽음 → .venv-yolo11 (8.3.253, --system-site-packages)', records/task_prep_20261213.md:17 'ncnn==1.0.20261020 --no-deps', :30 'anthropic==2.20.0', pi_compat_v5d_c4_rb.md §2 'torch 2.1.2, OpenCV 4.8.1'. claude_cls.py:61-64 는 output_config={'effort':'low'} 와 beta.messages.create(betas=[...], fallbacks='default') 를 써서 최근 SDK 가 필요합니다. 학습 쪽도 train/setup_dgx.sh:31 이 'ultralytics' 를 버전 없이 깔지만 최종 모델 metadata.yaml:5 은 8.4.227 로 만들어졌습니다. README.md:106 의 최종 명령은 'python run_wrist_task.py' 로 적혀 있어 시스템 python(8.0.227)으로 돌면 YOLO11 모델을 못 엽니다(README.md:13 의 $PY 와 다름). report/ 쪽도 python-pptx·lxml(audit2.py:3, post2.py:3), node 의 docx·pptxgenjs 선언 파일이 없고, sim/fetch_model.py:10 은 외부 저장소 master 를 버전 고정 없이 받습니다.
- 실행 영향: 지금 파이 가상환경에서는 동작이 바뀌지 않습니다. 파이를 새로 설치하거나 가상환경을 다시 만들면 재현되지 않을 위험이 있습니다. 예를 들어 옛 anthropic SDK 에서는 Task 2 호출이 TypeError 로 실패하고, v4l2-ctl 이 없으면 Robot() 이 바로 멈추며, 시스템 python 으로 실행하면 모델을 열지 못합니다.
- 제안: robot/requirements-pi.txt 를 만들어 ultralytics==8.3.253, ncnn==1.0.20261020, anthropic==2.20.0, opencv·numpy·torch 버전을 적고, 시스템 의존(v4l-utils, python3-smbus, Arm_Lib 경로, --system-site-packages)은 README 실행 블록에 적습니다. README.md:106 의 명령은 $PY 로 맞춥니다. train/setup_dgx.sh 에는 ultralytics==8.4.227 을 고정합니다.
- 검증 보정: 사실관계는 대부분 맞습니다. git ls-files 241개 가운데 의존성 선언 파일은 없습니다. 이름에 requirements·setup 이 들어간 것은 report/evidence/requirements.md(공지 표)와 train/setup_dgx.sh 둘뿐입니다. 인용한 근거도 직접 확인했습니다. records/field_test_20261211.md:10 (8.0.227, .venv-yolo11 8.3.253), records/task_prep_20261213.md:17 (ncnn==1.0.20261020 --no-deps), :30 (anthropic==2.20.0), pi_compat_v5d_c4_rb.md:15 (torch 2.1.2, OpenCV 4.8.1), train/setup_dgx.sh:31 ('$PIP ultralytics pandas', 버전 없음), metadata.yaml:5 (version 8.4.227), report/presentation_src/audit2.py:3 (pptx), post2.py:3 (lxml), sim/fetch_model.py:10 (master 브랜치) 모두 적힌 그대로입니다. v4l2-ctl 지적도 맞습니다. Robot.__init__(auto_grasp.py:1266-1270)이 open_camera() 를, 이것이 apply_camera_controls 를 부르고, 그 안의 detect_yolo.py:65 subprocess.run 은 실행 파일이 없으면 FileNotFoundError 를 냅니다. 이 오류는 잡지 않습니다. 다만 두 가지는 바로잡아야 합니다. (1) README.md:106 은 실행 안내가 아닙니다. README.md:87 '개발 초기 기록' 절의 비교 표(인용 블록) 한 칸입니다. 실제 실행 안내 블록(README.md:11-16)은 이미 $PY=~/choi/.venv-yolo11/bin/python 을 씁니다. (2) 사용자가 요청한 범위(안 쓰는 코드, 예전 코드 잔재, 불필요한 코드, 최적화)에 들어가는 문제가 아닙니다. 재현성을 높이자는 권고입니다. 지금 동작에는 영향이 없으므로 medium 은 과합니다.

#### F2. .gitignore 의 'train/ncnn_*/'·'*.pt' 가 저장소에 올린 최종 모델을 그대로 가림 (커밋 메시지의 '예외' 규칙이 실제로는 없음)

- 위치: .gitignore:15
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: git ls-files -ci --exclude-standard 로 보면 추적 중인데 무시 규칙에 걸리는 파일이 5개입니다: train/ncnn_wrist_seg_v5d_c4_rb/best.pt, 480x640_ncnn_model/{metadata.yaml, model.ncnn.bin, model.ncnn.param, model_ncnn.py}. git check-ignore -v 는 '.gitignore:15 train/ncnn_*/' 를 가리킵니다. 모델을 넣은 커밋 f00aaa1 의 메시지는 '.gitignore 예외로 이 폴더만'이지만, 그 커밋과 이후 .gitignore 이력(bd0fabb…285e5d3)에 '!train/ncnn_wrist_seg_v5d_c4_rb/' 같은 예외 줄은 없습니다(강제로 add 한 것). .gitignore:5 주석 '모델 파일 (공개 모델, 직접 받아서 models/에 넣기)'도, 지금 robot/models/ 에 우리가 미세조정한 모델을 train/ 에서 복사해 넣는다는 사실(README.md:14)과 맞지 않습니다. README 쪽 어긋남은 train_1 이 보고했고, 이 항목은 .gitignore 자체에 관한 것입니다.
- 실행 영향: 최종 실행과는 관계없습니다. 모델을 다시 내보내 같은 폴더에 새 파일을 만들면 git status 에 나오지 않고 git add 로도 들어가지 않아(-f 필요) 빠뜨리기 쉽습니다.
- 제안: .gitignore 에 '!train/ncnn_wrist_seg_v5d_c4_rb/' 와 '!train/ncnn_wrist_seg_v5d_c4_rb/**' 예외를 넣고, 5번째 줄 주석을 '로봇 실행 모델: train/ncnn_wrist_seg_v5d_c4_rb 를 robot/models/ 로 복사'로 고칩니다.

#### F3. README 가 place_calib.py 를 '수거 위치 실측'이라고 잘못 설명

- 위치: README.md:69 `place_calib.py 설명`
- 심각도: 낮음 · 분류: 정리 · 판정: 확인
- 근거: README.md:69 '| place_calib.py | 수거 위치 실측 |'. 실제 place_calib.py:2-9 는 '물건을 아는 자리에 내려놓고 관찰 자세에서 찍어, 사진으로 계산한 거리와 실제 거리를 비교 (역계산 보정용)'이고 bins.json 과는 관계없음(bins.json note 는 사용자 실측). report/final_report_src/build_full.js:235 는 '놓아서 재기 … 사진 계산 값과 비교'로 바르게 적음. README.md:68 probe_table '판 높이 실측'도 자 실측으로 대체된 사실을 안 적음.
- 실행 영향: 없음.
- 제안: '놓아서 재기: 사진 거리 계산 검증(12/13)'으로 고치고, probe_table 은 '12/13 오전 탐침(값이 낮게 나와 자 실측으로 대체)'으로.
