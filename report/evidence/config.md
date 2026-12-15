# 설정 (config) — 근거 id 는 numbers.csv

## 인식 모델 (공지 case [2] fine-tuning)
- 구조: Ultralytics YOLO11n-seg(인스턴스 분할, 상자 + 윤곽 마스크). 사전학습 가중치: COCO yolo11n-seg.pt [report_material.md §3-1]
- fine-tuning 범위: 층 고정 없음(freeze: null, N15), 전체 가중치 학습, 분류 헤드를 4종류(paper/vinyl/plastic/other)로 바꿈
- 단계(앞 단계 최고 가중치에서 이어 학습): (1) SAM 자동 마스크 → (2) 손 다각형 200장(val 33장 mask mAP50-95 0.972, N9) → (3) 수작업 199 + 검수 예비 라벨 839(N10) → (4) v5d 3,791장 + 사진 변형 증강(최종 v5d_c4_rb)
- 하이퍼파라미터(최종, raw/v5d_c4_rb_args_excerpt.txt): imgsz 640, batch 16, epochs 150, patience 50(N11) / optimizer auto → AdamW lr 0.00125, momentum 0.9, weight decay 0.0005(N12) / warmup 3 epoch, lrf 0.01(선형), close_mosaic 10, AMP, seed 0, deterministic(N13) / box 7.5, cls 0.5, dfl 1.5(N14) / overlap_mask, mask_ratio 4
- 증강: YOLO 기본(hsv_h 0.015, hsv_s 0.5, hsv_v 0.6, degrees 10, translate 0.1, scale 0.3, fliplr 0.5, mosaic 1.0, N16) + albumentations(색온도 4500~15000 K p0.5, 밝기·대비 p0.4, 감마 p0.2, 잡음 p0.35, 흐림 p0.3, JPEG 25~90 p0.2, 그림자 p0.15, CLAHE p0.05, 흑백 p0.02, N17)
- 학습: DGX GPU 1개, 149 epoch(99 epoch 가중치 선택, N18), 77.5분(N19)
- 배포: NCNN 480×640, model.ncnn.bin 11.5 MB(N30), 파이 추론 0.11초(.pt 0.8초, N28), DGX와 상자 58개 일치(N29)

## 데이터 (공지 [1][2] 데이터 획득 방법·format·양)
- 획득: 평가와 같은 우드락 판에서 로봇 손목 카메라로 직접 촬영. 관찰 자세 순회 자동 촬영(capture_sweep.py) + 영상 프레임 추출(frames_from_video.py) + 물건 하나 세션 [report_material.md §3-2]. 시뮬레이션·원격조종 데이터 없음
- 라벨링: labelImg(축 정렬 상자, 방향 못 돌림) → X-AnyLabeling + Segment Anything 2.1 (Base) 윤곽 → 손 다각형 200장 → 모델 예비 라벨 + 사람 검수
- format: 640×480 JPG + 사진마다 YOLO segmentation txt(한 줄에 '종류 번호 x1 y1 x2 y2 …' 정규화 다각형), data.yaml(names 0 paper, 1 vinyl, 2 plastic, 3 other)
- 양(N4~N7): 사진 3,791장(train 2,919 / val 499 / test 373), 물체 6,000개
  | split | 사진 | 빈 사진 | paper | vinyl | plastic | other | 합 |
  |---|---|---|---|---|---|---|---|
  | train | 2,919 | 114 | 1,346 | 1,403 | 1,048 | 842 | 4,639 |
  | val | 499 | 14 | 216 | 214 | 226 | 108 | 764 |
  | test | 373 | 10 | 166 | 190 | 137 | 104 | 597 |
- 물건 7종: 구긴 종이·주스팩(paper), 투명 접은 비닐·과자 봉지(vinyl), 요구르트병·흰 컵(plastic), 초코파이 포장(other, 실행 때 vinyl로 처리)

## LLM (공지 case [3])
- 모델: Claude Opus 5.5 (claude-opus-5-5, N57), Anthropic Messages API, Raspberry Pi에서 직접 호출(claude_cls.py)
- 호출 조건: --task2 에서 YOLO 확신도 0.93 미만일 때만(N54). 0.93 이상이면 YOLO 종류 그대로. 검출 확신도 기준 0.25(N55), 종류 무관 NMS
- 입력: 목표 물체에 초록 상자를 그린 JPEG 1장(품질 90) + 시스템 프롬프트, 약 630 토큰(N58). effort low, 서버 쪽 대체 모델(fallbacks) 사용
- 시스템 프롬프트 원문: "로봇 분리수거용 분류기. 사진의 초록 상자 안 물체 하나를 재질로 분류한다. 답은 paper, vinyl, plastic 중 한 단어만 쓴다. paper: 종이, 구긴 종이, 종이팩(우유·주스팩), 종이컵, 종이상자. vinyl: 비닐봉지, 투명 비닐, 과자·라면 봉지, 필름 포장지. plastic: 페트병, 요구르트병, 플라스틱 컵·용기·뚜껑." / 질문: "초록 상자 안 물체의 재질은?" (feat/task2:claude_cls.py)
- 출력: paper / vinyl / plastic 중 첫 단어. 6초 안에 답이 없으면 SDK가 1번 재시도, 그래도 실패하면 YOLO 종류(N56)
- 응답 시간: 12장 중앙값 Opus 1.10초(N60), 86장 중앙값 1.19초(N63), Task 2 연습 13회 0.82~2.27초 평균 1.5초(N71), 첫 호출 3.6초 → 시작 때 미리 호출(N59)
- 비교(같은 86장, N62~N67): YOLO 72, Haiku 5.5 77, Sonnet 5.5 83, Opus 5.5 83, YOLO≥0.93+Opus 84, Qwen3-VL-4B 72, 4비트 69, 8B 4비트 63, Qwen2.5-VL-3B 18, YOLO≥0.93+Qwen 76
- 키 관리: 파이 ~/choi/.anthropic.env (권한 600, 저장소 밖), 출력·로그에 남기지 않음

## 로봇 제어(규칙 기반)
- 카메라 모델: 손목 관절 + d·그리퍼 방향 + e·수직, 광축은 그리퍼보다 10° 앞, f 1,604 px(N39). 관찰 자세에서 판 위 26.5 cm(N36), 수직에서 41°(N37), 보이는 거리 15.3~28.7 cm(N38)
- 역기구학: 평면 3링크(H0 10.75, L2=L3 8.285, L4 17.375 cm, N45), 그리퍼 방향 φ 90~230° 훑기(N46)
- 잡기 계획(box_plan.py): 윤곽 변 → 판 위 방향, 길이 가중 최빈 방향 = 긴 변, 닫는 방향은 직각, 손목 = (90+θ) mod 180, 짧은 쪽은 로봇 쪽 가장자리 + 반폭, 플라스틱이 높이 때문에 앞뒤로 길어 보이면 로봇 쪽 가장자리 + 판 근처 반폭(squat_plan, 3c31931)
- 닿음: 명령 높이와 실제 관절각 FK 높이 차 0.5 cm 두 번 연속. 걸림: 0.04초마다, 0.12초 동안 6° 미만(N50) → 명령을 걸린 각도 + 5~6°
