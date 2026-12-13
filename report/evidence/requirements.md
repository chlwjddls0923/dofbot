# 공지 필수 항목과 근거 (덱 쪽 번호는 발표 자료 완성 뒤 채움)

| 공지 항목 | 근거(numbers id / 파일) | 상태 |
|---|---|---|
| [2] pretrained model 명시 | config.md 인식 모델 (COCO yolo11n-seg) | 있음 |
| [2] fine-tuning 한 부분과 방법 | N15, config.md 단계 | 있음 |
| [1][2] 데이터 획득 방법 | config.md 데이터(직접 촬영·자동 순회·영상, 시뮬레이션·원격조종 없음) | 있음 |
| [1][2] 데이터 format | config.md(JPG + YOLO seg txt, data.yaml) | 있음 |
| [1][2] 데이터 양 | N4~N7, config.md 표 | 있음 |
| [1][2] hyper-parameters | N11~N17, raw/v5d_c4_rb_args_excerpt.txt | 있음 |
| [1] 모델 구조 | config.md(YOLO11n-seg) | 있음(구조 세부도는 Ultralytics 문서 인용) |
| [3] 사용 LLM | N57 | 있음 |
| [3] 사용 방법 | N54~N59, config.md LLM | 있음 |
| [3] 모든 실패 현상(현상·원인·해결 방안) | failures.csv 단계 'LLM 분류' 11건 | 있음 |
| [4] 혼합: 해당 case 전부 | 위 전부 | 있음 |
| 평가 지표 k/N, 완료 시간 | N3, runs.csv | 있음(연습만) |
| Test1 [1] small set 결과 | 없음 | 없음(단독 실행 기록 없음) |
| Test1 [2] 결과 | runs.csv(연습) | 연습만 |
| Test2 [1][2] 결과 | 없음(우리가 준비한 학습 안 한 물건 연습만) | 공식 시험 전 |
