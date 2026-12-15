# numbers.csv 무작위 10개 출처 재확인 (seed 14)

| id | 값 | 출처 | 출처의 그 줄 | 판정 |
|---|---|---|---|---|
| N14 | box 7.5, cls 0.5, dfl 1.5 | report/evidence/raw/v5d_c4_rb_args_excerpt.txt:25 | box: 7.5 | 직접 확인 필요(값이 계산값이거나 다른 형식) |
| N69 | 49% · 97.6% · 호출 44 | report/report_material.md:860 | - 86장에서 YOLO 확신도 기준별 (맡는 비율 / 그중 정답률 / 합계 정답): 0.80 77% / 90.9% / 79, 0.85 66% / 96.5% / 83, **0.90 60% / 98.1% / 84 (호출 34번)**, 0.93 49% / 97.6% / 84 | 일치 |
| N32 | 145 / 138 | report/report_material.md:817 | - 검출 + 윤곽 후처리(`find_objects`): 평균 145ms, 중앙값 138ms (126~209ms) | 일치 |
| N35 | 4,050 | report/report_material.md:813 | - 장치: Raspberry Pi 5 Model B Rev 1.0, 4코어, 메모리 4,050MB. Python 3.11.2, ultralytics 8.3.253, ncnn 1.0.20261020 | 일치 |
| N33 | 14 | report/report_material.md:818 | - 잡기 계획(`plan_grasp`): 평균 28ms, 중앙값 14ms (3~79ms) | 일치 |
| N38 | 15.3~28.7 | feat/task2:box_plan.py:26 | CAM = dict(d=-5.0, e=-2.5, delta=10.0, f=1604.0) | 직접 확인 필요(값이 계산값이거나 다른 형식) |
| N10 | 199+839 | report/report_material.md:43 | 3. `v5a_base`: 수작업 199장 + 검수한 예비 라벨 839장 — `train/label/exp_seg_v5.sh` | 직접 확인 필요(값이 계산값이거나 다른 형식) |
| N59 | 3.6 | report/report_material.md:94 | / **API** / **Opus 5.5** / **1.10초** (첫 호출 3.6초 → 시작할 때 미리 한 번 호출) / | 일치 |
| N39 | 1604 | feat/task2:box_plan.py:26 | CAM = dict(d=-5.0, e=-2.5, delta=10.0, f=1604.0) | 일치 |
| N61 | 3.63~5.52 | report/report_material.md:95 | / Claude Code CLI / Haiku / Sonnet / Opus / 3.63 / 3.79 / 5.52초 / | 일치 |

직접 확인(사람이 열어 봄, 12/14 01시): N14 는 25~27행에 box 7.5 / cls 0.5 / dfl 1.5 가 차례로 있어 일치. N10 은 그 줄에 "수작업 199장 + 검수한 예비 라벨 839장" 으로 일치(표기만 다름). N38 은 코드 상수(CAM, table_floor.json)로 다시 계산해 화면 아래 15.3 cm, 위 28.7 cm 로 일치(계산 스크립트 출력 12/14 01시).
→ 10개 모두 일치.
