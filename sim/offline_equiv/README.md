# 오프라인 동작 비교 (로봇 없이)

12/15 로봇을 반납한 뒤 main 의 로봇 코드를 정리하면서 만든 시험 장치. 같은 입력을 넣었을 때 **정리 전(legacy 브랜치)과 정리 뒤(main)의 로봇 코드가 같은 서보 명령을 같은 순서로 보내는지** 비교한다.

`run_wrist_task.run()` 을 그대로 돌리고, 바깥 입출력만 가짜로 바꾼다 (로봇 코드는 고치지 않음).

| 바꾸는 것 | 가짜 동작 |
|---|---|
| 서보 보드 `Arm_Lib.Arm_Device` | 명령을 기록함. 읽기는 아래 두 규칙으로 돌려줌 |
| 그리퍼 (시나리오 `stall`) | 이 각도보다 더 닫으라고 하면 이 각도에서 멈춤. `null` 은 빈손이라 끝까지 닫힘 |
| 판 (`block_h`) | 판 위 이 높이(cm)보다 아래로 명령하면 그 높이에서 막힘 |
| 손목 카메라 `wrist_cam.open_camera` | 12/11 손목 사진을 5장씩 이어 붙인 '가상 판'. 1번 관절 각도만큼 옮겨서 잘라 냄. legacy 에서는 같은 함수가 `detect_yolo` 에 있음 |
| 시간 `time.time` / `time.sleep` | 가상 시계. 부를 때마다 0.001초 늘고, sleep 은 기록만 하고 바로 돌아옴 |
| Claude `claude_cls.ClaudeClassifier` | 상자 좌표로 정해지는 가짜 답. 시나리오에 `claude_label` 이 있으면 그 답 |
| 놓기 `place.place` | 원래 함수를 그대로 부른 뒤 가상 판을 다음 장면으로 넘김 (놓은 물체가 사라진 것처럼) |

읽기 값을 계산하는 기구학 `phys_ik.py` 는 legacy 의 `arm_ik.py` 를 복사한 것이다. 그래서 main 에서 바꾼 코드가 물리 쪽에 섞이지 않는다.

**한계:** 실제 사진과 YOLO 는 쓰지만, 물리는 위의 두 규칙뿐이다. 물체가 미끄러지거나 손끝이 내려오거나 서보가 처지는 일은 없다. 그래서 이 장치로는 "두 코드가 똑같이 움직이는가" 만 알 수 있고, 실제로 잡히는지는 알 수 없다.

## 준비

- 사진: `dofbot_relabel_20261211.zip` 의 `auto/` 폴더를 풀어서 `DOFBOT_IMG_DIR` 로 지정. 이 zip 은 git 밖 `data/26.12.11/` 에 있다.
- 파이썬: ultralytics, ncnn, opencv-python, numpy. 맥에서는 Python 3.14 로 돌렸다.
- 모델: 저장소의 `train/ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model`. `run_all.sh` 가 자동으로 연결한다.
- legacy 코드: `git archive legacy robot | tar -x -C <폴더>` 로 꺼내면 `<폴더>/robot` 에 풀린다.

## 실행

```bash
cd sim/offline_equiv
export DOFBOT_IMG_DIR=<auto 폴더> PY=<파이썬>
./run_all.sh legacy <폴더>/robot          # → out/legacy/<시나리오>.json
./run_all.sh main ../../robot             # → out/main/<시나리오>.json
$PY compare.py legacy main                # 시나리오마다 '기록 같음/다름' + result.json 차이
```

- 시나리오 8개를 동시에 돌린다. 맥에서 몇 분 걸린다.
- 시나리오마다 로봇 코드를 `run/<이름>/<시나리오>/robot` 으로 복사해서 돌린다. 그래야 `results/` 가 섞이지 않는다.
- 시나리오 이름을 뒤에 붙이면 그것만 돌린다. 예: `./run_all.sh main ../../robot t2_relabel`
- `out/`, `run/` 은 git 에 넣지 않는다.

## 시나리오 (`scenarios.json`)

| 이름 | 과제 | 그리퍼 | 판 | 무엇을 보나 |
|---|---|---|---|---|
| t1_empty | 1 | 빈손 | - | 매번 놓침 → 다시 찾기·건너뛰기·30라운드에서 멈춤 |
| t1_hold | 1 | 120 에서 막힘 | - | 잡고 들어서 놓기 4번 → 끝 |
| t1_block | 1 | 130 | 3 cm 위에서 막힘 | 내려가다 닿음 판정 |
| t1_hold2 | 1 | 150 | 1 cm | 장면 5개, 다른 사진 |
| t2_hold | 2 | 120 | - | Task 2: Claude 질문·상자 계획 |
| t2_block | 2 | 빈손 | 2.5 cm | Task 2 놓침 반복 |
| t2_hold2 | 2 | 140 | 4 cm | Task 2 장면 5개 |
| t2_relabel | 2 | 빈손 | - | 같은 사진(`results__look_b090.jpg`)만 보여 줌. Claude 는 늘 paper 라고 답하고, `sure_conf` 1.01 이라 확신도와 관계없이 묻는다. plastic 이 paper 로 바뀐 뒤 옆 물체 때문에 건너뛰는 경우를 본다 |

## 단위 시험 (`unit/`)

ROBOT_DIR 에 legacy 와 main 을 각각 주고 결과를 비교한다.

| 파일 | 사용 | 확인하는 것 |
|---|---|---|
| `lazy_masks.py` | `$PY lazy_masks.py ROBOT_DIR OUT.pkl` 뒤 `cmp` | 사진 40장 × 가짜 YOLO 상자 240개에서 `detect_objects_yolo` 결과가 같은지. main 은 fg/sheet 마스크를 필요할 때만 만든다 |
| `bins_check.py` | `$PY bins_check.py ROBOT_DIR OUT.json` 뒤 `cmp` | 실제 bins.json 으로 `plan_place` 54가지가 같은지. 파일이 없거나 drop_z 가 빠졌을 때 legacy 는 기본값으로 진행하고 main 은 멈추는지 |
| `claude_fallback.py` | `$PY claude_fallback.py ROBOT_DIR` | API 가 예상 밖 예외를 낼 때 legacy 는 멈추고, main 은 `(None, 오류, 사진)` 을 돌려주는지 (가짜 anthropic 모듈) |
| `relabel_skip.py` | `$PY relabel_skip.py run/main/t2_relabel/robot` | t2_relabel 에 쓸 사진 찾기. 종류만 바꾸면 '옆 물체' 때문에 건너뛰는 물체를 고른다. models/ 가 연결된 run/ 폴더를 줄 것 |

## 12/15 결과

- legacy(020f240)와 main 비교: 시나리오 7개는 서보 명령·읽기·sleep·카메라·Claude·놓기 기록이 모두 같았다.
  - result.json 의 차이는 지운 키(`h_hint`, `h_used`, `h_assumed`)뿐이다.
  - t2_hold 에서는 지운 계획 메모 한 줄도 빠졌다.
- t2_relabel 만 다르다. 의도한 차이이고, 커밋 90b1cb5 의 변경이다.
  - legacy: Claude 가 plastic → paper 로 바꾼 뒤 '옆 물체와 너무 가까움'으로 건너뜀.
  - main: '옆 물체와 가까워도 시도'를 다시 적용해서 잡으러 감.
- YOLO 부르는 횟수(`det_calls`): 같은 사진 결과를 기억하게 한 커밋 9b8d51f 뒤 시나리오마다 0~14번 줄었다. 예: t1_empty 317 → 303, t2_relabel 188 → 177, t1_hold 39 → 39.
- 단위 시험 3개(lazy_masks, bins_check, claude_fallback)는 위 표대로 나왔다.
