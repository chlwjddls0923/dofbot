"""Fig: 세운 컵 193420 9번째 시도 — 고치기 전/고친 뒤 계획 (글자 없음). 맥에서 best.pt 로 재현.
  python fig_cup_replay_mac.py 사진.jpg 출력이름 [모델]   → 출력이름_dr0_old.jpg (고치기 전), 출력이름_dr0_new.jpg (고친 뒤)
  모델 기본값: robot/models 의 기본 모델, 없으면 저장소 train/ncnn_wrist_seg_v5d_c4_rb 의 같은 모델. 로봇 코드는 저장소 robot/ 에서 불러옴.
  커밋된 그림과 같게 하려면 셋째 인자로 train/ncnn_wrist_seg_v5d_c4_rb/best.pt 를 줄 것. 기본 모델은 ncnn 이 깔려 있으면 NCNN 이라 결과가 조금 다름(상자 1px 등).
  결과 fig/f3_c_cup5_before.jpg · f3_d_cup5_after.jpg 는 저장소 스크립트(deck2.js, fig3.html)에서 쓰지 않음.
  커밋 메시지('그림 5(c)(d) 대체')로 보아 저장소 밖 문서에 넣으려고 만든 것. 4230074 커밋에는 5번째 시도라고 적음:
  12/15 맥에서 try5_raw.jpg 를 best.pt 로 돌리니 두 그림과 바이트까지 같았음."""
import os, sys, cv2
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'robot'))
import run_wrist_task as R, auto_grasp as ag, box_plan as bp
model = sys.argv[3] if len(sys.argv) > 3 else R.default_model()
if not os.path.exists(model):
    model = os.path.join(HERE, '..', '..', 'train', 'ncnn_wrist_seg_v5d_c4_rb', os.path.basename(model))
ag.DETECTOR = R.YoloDetector(model, 0.25); ag.NAME_MAP.update(R.TASK1_NAME_MAP)
table = ag.load_table()
img = cv2.imread(sys.argv[1]); out = sys.argv[2]
objs = ag.find_objects(img, 0)
print([(o['name'], round(o.get('conf', 0), 2), o['bbox']) for o in objs])
o = max([o for o in objs if o['name'] == 'plastic'] or objs, key=lambda o: o.get('conf', 0))
o = dict(o, name='plastic')
_put = cv2.putText
DR = 0.0   # 관찰 자세에서 찍은 사진 (앞 보기 자세 FWD_DR 아님)
for new in (False, True):
    bp.RADIAL_AXIS = 0.7 if new else 2.0
    ag.VIEW_DR = DR
    p = ag.plan_grasp(dict(o), 74.0, table, force=True, others=[])
    print('dr', DR, 'new', new, 'r', round(p['r'], 1), 'wrist', p['wrist'], 'notes', p.get('notes'))
    cv2.putText = lambda im, *a, **k: im
    try:
        im = ag.draw_plan(img, o, p)
    finally:
        cv2.putText = _put
    cv2.imwrite('%s_dr0_%s.jpg' % (out, 'new' if new else 'old'), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
