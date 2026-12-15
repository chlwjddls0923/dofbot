"""보고서 b.6 학습 이력 표의 데이터(train_history.json)를 만든다. 내용은 기록 파일을 손으로 정리한 것이고 출처 칸에 근거를 적음.
  python make_history.py [출력.json] [--check]
  출력 기본값: 이 폴더의 train_history.json (build_full.js 가 읽는 파일). --check: 80자 넘는 칸·90자 넘는 메모를 찍음."""
import json, os, sys
R = []
def r(date, item, data, result, decision, source):
    R.append(dict(date=date, item=item, data=data, result=result, decision=decision, source=source))

r("12-06", "상단+손목 3클래스 YOLO 학습 틀 (train/)",
  "상단 1280×960 + 손목 640×480 장면 폴더(raw/scene_*), 0=paper 1=vinyl 2=plastic",
  "기록된 학습 점수 없음. 설정만: yolo11n, imgsz 960, 150 epoch, hsv_h 0.015",
  "장면 단위 split(val 15%/test 10%), DGX(A100 MIG) 기준으로 환경 수정",
  "train/README.md; git 3f89c5c~cadf2f2 (12-06 00:04~00:35)")
r("12-07", "손목 사진 자동 박스 라벨 (Grounding DINO) → raw_v1b",
  "12/06·12/07 손목 사진 세션, labels.csv에 종류만 있음(박스 없음)",
  "박스 1,099개(raw_v1b), 1차 사람 수정 fix_s1206·fix_s1207",
  "교차 모델(2-fold)로 틀린 라벨 찾기, test 7장면은 학습·검수 판단에 안 씀",
  "label/README.md:1-19; review.md:31; git 32e0556 (12-07 20:56)")
r("12-07", "교차 모델 후보 검수 1~3회차 (raw_v1b→v2→v3→v4)",
  "fold 2개 교차 학습 모델 예측 vs 라벨 → 후보(miss/doubt)",
  "후보 123→61→50, 받아들임 87→26→18; 박스 1,099→1,170→1,175→1,188",
  "받아들임이 줄어 3회차에서 멈춤, raw_v4 확정(paper 388/vinyl 501/plastic 299)",
  "review.md:5-31; git 8bac084 (12-07 21:22)")
r("12-07", "v4 학습 설정 비교 (val, exp_v4.sh)",
  "raw_v4 손목 978장, 66장면 → train 49/val 10/test 7 (split_v1, 장면 단위)",
  "잘 보이는 물체 n150 98.2%(틀림0·헛4), n300 95.8%(3·8), mix 97.6%(1·6), s300 97.6%(1·13)",
  "v4_n150 선택(종류 착각 0, 헛검출 최소, 가장 가벼움). 길게 학습하면 투명 병↔비닐 착각",
  "results_v4.md:10-19")
r("12-07", "v4_n150 test (최종, 한 번만)",
  "test 7장면 사진 98장, 물체 122",
  "112/122 91.8%, 잘 보이는 물체 107/110 97.3%, 틀림 0, 헛 4, mAP50 0.973·50-95 0.867",
  "NCNN 480x640 변환(ncnn_wrist_v4). 상단 카메라는 이 모델에 없음(손목만)",
  "results_v4.md:21-56; git 9f4b807 (12-07 23:28)")
r("12-08", "규칙 방식 vs YOLO 비교 (손목 사진)",
  "raw_v4 978장 중 공정 비교는 test 7장면, 자세 p0/p1, 아래끝 y≥300 물체만",
  "test 가짜 검출 p0 27%→4%, p1 63%→0%; 놓침 p0 55%→8%, p1 55%→7% (규칙→YOLO)",
  "물체 고르기는 YOLO로, 규칙은 YOLO 상자 안 윤곽(각도·폭)에만 사용",
  "compare_v1.md:13-34; git ee4e2c9 (12-08 00:02)")
r("12-08", "로봇 없이 잡기 계획 시험 (offline_plan)",
  "test 7장면 자세별 49장, NCNN v4 conf 0.4",
  "고른 게 진짜 p0 규칙 25/31·YOLO 38/39; 폭 70% 미만 측정 규칙 7/17·YOLO 0/20",
  "auto_grasp --model로 YOLO 사용. 구긴 종이 9~12cm 건너뜀 → --force 허용 시험 필요",
  "offline_plan_v1.md; git 0bc11a6 (12-08 00:06)")
r("12-08~12-11", "seg_v1_n150 (SAM 마스크 seg 모델, 날짜 기록 없음)",
  "SAM이 만든 마스크, train 장면만 학습 (seg v1 데이터셋)",
  "seg v1 val 168장 mask 0.938, 노란 조명 0.487(−45); 12/11 작업 사진 종이→비닐 1장",
  "m200_ft의 시작 모델로 사용 (학습 날짜·설정은 records에 없음)",
  "results_seg_m200.md:12-38")
r("12-11", "v4_n150 스트레스 시험 기준선",
  "dataset_wrist_v4b val 168장, 변형 12종 (stress_eval.py)",
  "원본 mAP50 0.975, 노란 조명 0.507(−47), 잡음 0.861(−11)·recall −19",
  "채널별 색 틀기·잡음·흔들림 증강 필요. albumentations 미설치 발견 → 12/11 설치",
  "stress_v4_n150.md; git 9924048 (12-11 18:25)")
r("12-11", "손목 사진 재정리 (dofbot_relabel_20261211.zip)",
  "파이 손목 사진 1,673장",
  "511장 제외(거의 같음 238, 빈 화면 216, 작업 판 아님 45, 그리퍼 7, 덧그림 5) → 1,079장",
  "manual 200장은 사람 다각형, auto 879장은 예비 라벨 대상",
  "manual_1211_review.md:7-9")
r("12-11", "수작업 다각형 200장 검토 (m200)",
  "X-AnyLabeling json 200개: 예비 라벨 고친 269 + 새로 그린 76",
  "물체 345(paper 133/vinyl 107/plastic 105), raw_v4와 평균 IoU 0.941, 종류 다름 0",
  "1장 제외 → train 149/val 33/test 17 (split_v1 따름, 12/11 작업 사진은 실행 단위)",
  "manual_1211_review.md:13-44")
r("12-11", "박스 vs 다각형 잡기 폭 비교",
  "m200 다각형에서 YOLO 상자·회전 사각형 계산",
  "비스듬한 물체 상자 짧은 변 1.5배 이상: 병 297→186px, 사과팩 450→297px",
  "검출 모델은 폭을 크게 재 '그리퍼보다 넓음'으로 건너뜀 → seg 모델로 전환 근거",
  "manual_1211_review.md:22-24")
r("12-11", "m200 seg 학습: m200_coco vs m200_ft",
  "dataset_seg_m200(149/33/17), yolo11n-seg imgsz 640, albumentations 설치 전",
  "val33 mask coco 0.962/ft 0.972; segv1 val168 0.928/0.939; 노란 조명 0.626/0.685",
  "m200_ft 선택 (12/11 작업 사진 10장 모두 정답, 틀림·중복·헛 0)",
  "results_seg_m200.md:3-42; git c0c33a3 (12-11 18:37)")
r("12-11", "m200_ft 예비 라벨 (auto 879장)",
  "dataset 714, 12/11 작업 148, 예전 사진 15, 11/27 스캔 2; conf 0.25",
  "물체 1,264(paper 472/vinyl 441/plastic 351), 검수 표시 155장(18%)",
  "사람 검수 진행, 손·노트북은 라벨 없는 사진으로 추가 필요",
  "results_seg_m200.md:44-69")
r("12-11", "예비 라벨 879장 전수 검사",
  "표시 155장은 6장씩, 724장은 20장씩 시트 + 숫자 검사(가는 선·조각·색지·겹침)",
  "정상 774, 제외 21, 전부삭제 3, 일부삭제 23, 중복 10, 모양 19, 종류 7, 작음 22",
  "고칠 것 83장(9%). _old_ 세션 15장 전부 제외, 다음부터 agnostic NMS·가는 선 제거",
  "prelabel_m200ft_check.md:15-53; git a635618 (12-11 18:50)")
r("12-11", "예비 라벨 수정 적용 (prelabel_fix.py)",
  "879장 검사 결과",
  "제외 21, 그대로 798, 자동 수정 41, 손으로 고칠 19 → 858장, 물체 1,173(전 1,264)",
  "손으로 고칠 19장은 checked=False로 학습 제외. 조각은 원본 크기로 보고 지움(3장 살림)",
  "prelabel_m200ft_check.md:60-82; git bb11cf5 (12-11 18:55)")
r("12-11", "dataset_seg_v5a / v5a_base 기준선",
  "수작업 199 + 검수 예비 라벨 839 = 1,038장, m200_ft에서 시작·m200과 같은 설정",
  "v5a val 202장 box 0.965 / mask 0.970 (results_seg_v5b 표), 150 epoch 중 best 126",
  "'지금 가장 좋은 모델'로 새 세션 예비 라벨에 사용. v5a_ext(이어 학습)는 이득 없음",
  "label/README.md:30; results_seg_v5b.md:9-11; label/exp_seg_v5.sh 주석; new_session_20261211_182349_check.md:39-42")
r("12-11", "v5a_base 조명·흔들림 시험",
  "v5a val 202장, 변형 12종; 참고 v5a train 물체 종이 429/비닐 384/플라스틱 280",
  "기준 box mAP50 0.999/mask 0.970; 노란·푸른 −21/−34, 밝게 −4/−14, 잡음 −7/−16 (%p)",
  "v5b 촬영 계획: 비닐 2종 1순위, 조명 색 2순위, 약 42바퀴 590장",
  "capture_plan_v5b.md:7-52; stress_v5a_base.csv; git 4eacd69 (12-11 20:03)")
r("12-11", "새 사진 세션 session_20261211_182349",
  "196장 = 14자세 × 14바퀴, v5a_base 예비 라벨",
  "피크닉 주스팩 28장 중 19장 비닐로; 흰 컵 14장 plastic 8·paper 5·vinyl 2; 비닐 물건 0",
  "피크닉 제외, 흰 컵은 plastic, 비닐 세션 따로 필요, test는 바퀴 단위",
  "new_session_20261211_182349_check.md; git ccd19e9 (12-11 20:01)")
r("12-11", "12/11 사진·영상 검수 → v5b 새 데이터",
  "사진 196 + 영상 645장(영상 20개 12,123프레임에서 15간격·차이 15로 뽑음)",
  "제외 사진 53·영상 192, 고침 17·111 → 143+453 = 596장, 물체 1,076",
  "번짐·엉킴 많은 영상 192장(30%)은 고치지 않고 뺌. 종류 바꿈 31장 거의 흰 컵",
  "v5b_new_data_review.md:5-57; video_session_20261211_192519_check.md")
r("12-11", "dataset_seg_v5b 구성",
  "v5a 1,038장 + 12/11 새 데이터 596장 = 1,634장",
  "train 1,235/val 261/test 138; train paper 688/vinyl 674/plastic 579",
  "v5a split 유지, 새 데이터는 바퀴(s1211b_rNN)·영상(v1211_vNNN) 단위 split",
  "v5b_new_data_review.md:59-70; git 65b617b (12-11 21:26)")
r("12-11", "v5b_base 학습·비교",
  "dataset_seg_v5b, v5a_base에서 시작, 150 epoch(best 119, 35분)",
  "새 val mask v5a 0.950/v5b 0.949; 어려운 프레임 흰 컵 7장 v5a 틀림→v5b 모두 맞음",
  "로봇용 모델을 v5b_base로 교체 (뚜렷한 개선은 흰 컵 오분류 감소)",
  "results_seg_v5b.md:1-41, 74-75; git 785892f (12-11 22:03)")
r("12-11", "v5b_base 공정 비교 (사람 라벨 val·스트레스)",
  "m200 val 33장(물체 58), v5a val 202장 변형",
  "m200 val mask v5a 0.967/v5b 0.955; 노란 조명 0.627/0.601, 잡음 0.814/0.847",
  "'v5b가 전반적으로 낫다'고 못 함, v5b_base는 쓰되 최종은 조명 데이터 넣은 v5c에서",
  "results_seg_v5b.md:43-72; git 81600c2 (12-11 22:27)")
r("12-12", "12/12 영상 세션 확인 (평가 환경)",
  "session_20261212_141455: 영상 20개, 12,460프레임",
  "조명 어제와 같음(R/B 1.13), 구긴 주황 과자 봉지 새로 나옴, 투명 비닐 안 보임",
  "물건별 개수 다시 세기 시작 (v5b 투명 비닐 약 260개, vinylcount.py)",
  "video_session_20261212_141455_check.md; git c678a91 (12-12 15:47)")
r("12-12", "v5b 물건별 개수 (색 값 + 눈 확인)",
  "dataset_seg_v5b 마스크 2,558개 (objcount.py, vinyl3.py)",
  "초코파이 약 475(비닐의 56%), 주황 봉지 약 115(14%), 투명 비닐 약 260",
  "사용자 지시: 비닐 대상은 주황 봉지·접은 비닐, 초코파이는 평가 대상 아님",
  "object_counts_v5b.md; git 595e3f6 (12-12 15:56)")
r("12-12", "모은 데이터 전체 물건별 개수",
  "2,709장: 라벨 1,634 + 라벨 없음 1,075(v5b_base 예측으로 셈)",
  "v5b train 주황 봉지 95(5%)로 최소, 12/12 영상(평가 환경) 투명 비닐 0",
  "12/12 영상 라벨링과 접은 비닐 새 촬영 필요",
  "object_counts_all.md; git 417ee41·86be332 (12-12 16:08~16:11)")
r("12-12", "v5c 촬영 계획",
  "object_counts_v5b 개수, 12/12 영상",
  "평가 환경 접은 비닐 0개, 주황 봉지는 12/12 영상 거의 모든 장면에 있음",
  "접은 비닐 영상 10개 이상 1순위. 낮은 높이·색지 위는 제외(관찰 자세에서만 인식)",
  "capture_plan_v5c.md; git dcef559·6a016aa (12-12 15:58~16:02)")
r("12-12", "v5b 라벨을 물건 7종으로 나눔",
  "v5b 마스크 2,558개, objlabel.py 색 규칙",
  "섞이는 구간 526개 확인, 94개 수정 (주로 초코파이↔주황 봉지)",
  "obj7·cls4 데이터셋 생성 (cls4 vinyl train 299=15%, 전에는 674=35%)",
  "object_labels_v5b.md; git 56bd1fb (12-12 16:17)")
r("12-12", "라벨 체계 실험 설계 (cls3/cls4/obj7)",
  "같은 사진·split, 라벨 이름만 다름; v5a_base 시작, 150 epoch, seed 0",
  "기준 v5b_base(val, conf 0.4): 초코파이 46개 중 44개를 비닐로, 대상 비닐 48/51",
  "주 지표는 행동 단위 평가(act_eval.py, conf 0.4). 'o7이 확실히 낫지 않으면 c4'",
  "exp_obj_design.md:28-75; results_exp_obj.md:69; git 2bb955b (12-12 16:20)")
r("12-12", "평가 환경 접은 비닐 사진 세션",
  "session_20261212_150843: 196장(14장면×14자세), v5b_base conf 0.15",
  "마스크 119장(plastic 오인 9); 7장 뺌 → 189장(비닐 113, 빈 사진 76)",
  "dataset_seg_v5bv 1,823장(접은 비닐 252→366). 첫 v5b_c4 무효 → v5bv로 재학습",
  "vinyl_session_20261212_150843.md; exp_obj_design.md:3-11; git 90940bd (16:27)")
r("12-12", "학습은 촬영 끝난 뒤 한 번에",
  "v5bv c3/c4/o7 학습 진행 중",
  "세션이 들어올 때마다 실험이 무효가 됨",
  "v5bv 학습 중단(_stopped_v5bv_c3, 94 epoch), 그 전까지 라벨·검수만",
  "exp_obj_design.md:13; interim_model_v5d_c3_ep82.md:8")
r("12-12", "평가 환경 새우깡 봉지 세션",
  "session_20261212_153252: 151장, 주황 봉지(OR) 하나, v5b_base conf 0.15",
  "150장에서 마스크(모두 vinyl), 손 붙은 1장 뺌 → 150장(봉지 149)",
  "dataset_seg_v5bvk 1,973장, train 주황 봉지 103→219",
  "saeukkang_session_20261212_153252.md; git 115d1eb (12-12 16:54)")
r("12-12", "평가 환경 투명 비닐봉투 세션",
  "session_20261212_154558: 150장, 구긴 투명 봉투(TV) 하나, v5b_base conf 0.15",
  "149장에서 마스크(vinyl 150, plastic 1), 2장 큰 다각형만 → 150장 모두 사용",
  "dataset_seg_v5bvkt 2,123장, train 접은 비닐 273→379",
  "bongtu_session_20261212_154558.md")
r("12-12", "12/12 평가 환경 영상 라벨링 → v5c",
  "666프레임, v5b_base conf 0.25 예비 라벨",
  "뺌 143, 고침 97 → 523장; 이름 371개 확인, 초코파이→새우깡 59·반대 37",
  "499장 추가 → dataset_seg_v5c 2,622장(1,986/382/254), 1 epoch 점검 실행 통과",
  "video_1212_labels.md; exp_obj_design.md:14-19; git 8a4ce55 (12-12 17:11)")
r("12-12", "마지막 두 영상 라벨링 → v5d (최종 데이터)",
  "n1212 비닐 3종 628 + m1212 6종 681프레임, v5b_base + 규칙 자동 수정",
  "596·642장 남김 → 조각 전수 확인(829·1,376개) → 576+593장; 무작위 20장 틀림 0",
  "dataset_seg_v5d 3,791장(2,919/499/373), 촬영 끝, 17:58 학습 시작",
  "video_1212vm_labels.md; exp_obj_design.md:20-26; git a43ce44 (12-12 18:03)")
r("12-12", "중간 시험 모델 v5d_c3 82 epoch",
  "v5d val 499장(평가 환경 238), act_eval conf 0.4",
  "val 636/764(83.2%), 환경 312/381(81.9%), 대상 비닐 161/163 (v5b_base 635·307)",
  "NCNN 변환해 로봇 시험. seg NCNN을 detect로 열면 엉망 → metadata task로 열게 수정",
  "interim_model_v5d_c3_ep82.md:1-44; git ef1d35d (12-12 18:44)")
r("12-12", "최종 v5d_c3 (150 epoch)",
  "v5d, cls3, 조기 종료 없음",
  "mask 0.946; val 641/764 헛 13 (82 epoch 636, 헛 17), 환경 313/381",
  "시험용 모델을 ncnn_wrist_seg_v5d_c3_final로 교체",
  "interim_model_v5d_c3_ep82.md:50-70; git 4312122 (12-12 19:19)")
r("12-12", "v5d_c4 중간(100 epoch)·최종(148 epoch)",
  "v5d cls4 (초코파이=other)",
  "val 736/764(96.3%), 초코파이 안 잡음 103/108, 환경 369/381; 최종 mask 0.940",
  "중간 스냅샷 = 최종 c4(행동 평가 같음) → ncnn_wrist_seg_v5d_c4_mid",
  "interim_model_v5d_c3_ep82.md:72-102; git 9b05b00·10f12f6 (20:10~20:36)")
r("12-12", "라벨 체계 비교 결과 (v5d)",
  "v5d 3,791장, c3/c4/o7 모두 v5a_base 시작, 150 epoch, seed 0",
  "환경 238장 c3 313(82.2%)/c4 369(96.9%)/o7 369(96.9%); 초코파이 안 잡음 0/60/60",
  "cls4(v5d_c4) 선택: o7과 동점, 더 단순, 로봇 코드가 이미 other를 안 잡음",
  "results_exp_obj.md; git b5199fc (12-12 21:55)")
r("12-12", "자세별 진단 (뒤집힌 컵·누운 병·세로 비닐)",
  "v5d val 499장, v5d_c4, 원본과 90° 돌림",
  "흰 컵 69/76(뒤집힌 약 20개 모두 ok), 누운 병(끝) 60/61→90° 55, 세로 비닐 9/13",
  "로봇 실패는 자세보다 조건 탓일 가능성, 세로 비닐은 데이터 거의 없음 → 90° 회전 실험",
  "pose_check_v5d.md; git 6dd92cb (12-12 22:05)")
r("12-12", "실시간(움직이며) 검출 흉내",
  "val 영상 8개 4,888프레임(라벨 219장), v5d_c4",
  "잡을 물건 한 장 판정 324/340(95.3%), any±15 331(97.4%), 헛것 7→24",
  "이동 중에도 검출 같음, 투표 효과 작음 → 실익은 정확도보다 속도",
  "video_rt_eval_v5d.md; git 7166efc (12-12 22:17)")
r("12-13", "90° 회전 데이터 추가 (v5d_c4_rot90)",
  "train 2,919 + 비닐 사진 90° 돌린 1,238 = 4,157장",
  "mask 0.940→0.937, val 정답 736→737, 헛 12→15, 세로 비닐 9/13 그대로",
  "c4 유지, rot90 NCNN은 세로 비닐 장면 로봇 비교용으로만",
  "rot90_v5d.md; git 9d0aed8 (12-13 00:01)")
r("12-13", "테스크 1 기준 c4 변형 시험·계획 변경",
  "평가 환경 val 238장, 잡을 물건 319개, conf 0.4",
  "원본 311(97.5%), 노란 조명 192(60.2%), 잡음 229(71.8%)",
  "over2·over3·color 실험 취소, 사진 변형 증강 rb·rbs 학습",
  "robust_v5d.md:1·2절; git bedf41e (12-13 03:50)")
r("12-13", "후속 실험: seed 반복·데이터 양",
  "v5d_cls4, seed 1·2, train 25/50/75%(730/1,478/2,198장)",
  "val 정답 seed 733~738, 25% 732 vs 전체 736; 노란 조명 196→176→146→192",
  "평소 조건 데이터 충분, train+val 합친 학습 안 함, 대책은 증강(rb)",
  "results_follow.md; robust_v5d.md:4-1; git 8d75db8 (12-13 06:09)")
r("12-13", "최종 모델 v5d_c4_rb 선택 (요약)",
  "c4 설정 + 사진 변형 증강(albumentations) + hsv_v 0.4→0.6",
  "평가 환경 변형 12종 최저 192→298, 원본 311→310 (테스크 1 기준)",
  "12/13 09:15 KST 최종 선택, test는 선택 뒤 한 번만 (상세는 별도 문서)",
  "robust_v5d.md:5절; label/README.md:133; git 99ac20b (12-13 09:11)")
r("12-13", "파이 호환성 점검 (v5d_c4_rb)",
  "파이 5, 평가 환경 val 40장, conf 0.4, 팔 안 움직임",
  ".pt 797ms·상자 57(DGX 58개 중 57 짝), NCNN task=segment 109ms·58/58 짝",
  "막는 문제 2개(other가 bins.json에 없음, NCNN을 detect로 엶) → 수정안만 제시",
  "pi_compat_v5d_c4_rb.md; git f342c39 (12-13 12:06)")

notes = [
 "v1~v4는 박스 라벨 판(raw_v1b~raw_v4) 이름. 검출 모델 점수는 v4만 기록, v1~v3 모델 점수 없음 (review.md, results_v4.md)",
 "상단 카메라: train/README는 상단+손목 계획이지만 상단 카메라 학습 점수 기록 없음, v4는 손목만 (results_v4.md:56)",
 "물건 정의 변화: 12/07 '과자 봉지' 별도 → 12/11 '금색 과자봉지=초코파이 뒷면' 정정 → 12/12 주황 봉지였을 수 있다고 재정정",
 "최종 7종: PA·JC → paper, TV·OR → vinyl, YB·CU → plastic, 초코파이 CP → other(잡을 목록에 없는 물건)",
 "split 원칙: 장면 단위(split_v1), 12/11 작업 사진은 실행 단위, 사진 세션은 바퀴, 영상은 영상, 단일 물건 세션은 6초 간격 장면",
 "test는 최종 모델을 정한 뒤 한 번만 (v4_n150, v5d_c4_rb). m200 test 17장 등 중간 단계 test는 안 씀",
 "검수 방법: 20장씩 시트 전수 확인 + 숫자 검사(가는 선·모서리 조각·색지 색·겹침) → fix_*.json → prelabel_fix.py → 재확인",
 "가는 선(가시)은 넓이는 작아도 minAreaRect 잡기 각도·폭을 크게 틀어 반드시 정리 (prelabel_m200ft_check.md)",
 "고칠 곳 여럿인 사진은 고치지 않고 뺌(12/11 영상 192장 30%, 12/12 영상 143장 21%) → 어려운 장면이 데이터에서 빠짐",
 "v5b val 라벨은 v5a_base 예측을 고친 것이라 v5a 계열에 유리 (results_seg_v5b.md)",
 "첫 v5b_c4는 심볼릭 링크 때문에 옛 3종 라벨을 읽어 무효 → 하드링크로 바꾸고 로그에 라벨 폴더 기록 (exp_obj_design.md)",
 "train_design_v5.md의 A·copy_paste·albumentations 단계는 '기준선 결과 본 뒤 추가'로 남아 미실행, 이후 BASE 설정 (exp_seg_v5.sh)",
 "v5d 학습은 하나씩(epoch당 약 31초), 3개 동시는 epoch당 약 100초라 멈춤 (video_1212vm_labels.md 5절)",
 "seed만 바꿔도 val 정답 733~738·헛것 10~18 → 정답 5개·헛것 8개 안쪽 차이는 우연으로 봄 (results_follow.md)",
 "파일 간 차이: results_exp_obj는 'run_wrist_task.py가 이미 other를 안 잡음', pi_compat은 파이 작업본이 other 때문에 시작 즉시 멈춤",
]
out = dict(rows=R, notes=notes)
args = [a for a in sys.argv[1:] if a != "--check"]
p = args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), "train_history.json")
with open(p, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(p, len(R), len(notes))
if "--check" in sys.argv:  # 표 칸이 너무 길지 않은지 (작성할 때 쓰던 검사)
    for i, row in enumerate(R, 1):
        for k, v in row.items():
            if k in ("source",): continue
            if len(v) > 80: print(i, k, len(v), v)
    for n in notes:
        if len(n) > 90: print("NOTE", len(n), n)
