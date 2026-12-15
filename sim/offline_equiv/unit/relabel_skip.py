# 저장 사진에서: 처음 종류로는 계획이 나오는데(skip 없음), 다른 종류로 바꾸면 옆 물체 때문에 skip(mode 있음) 되는 물체 찾기
import sys, os, glob
sys.path.insert(0, sys.argv[1])
import types
sys.modules.setdefault('Arm_Lib', types.SimpleNamespace(Arm_Device=object))   # 하드웨어 모듈 대신 (불러오기만)
sys.modules.setdefault('smbus', types.SimpleNamespace(SMBus=object))
import cv2
import auto_grasp as ag
ag.DETECTOR = ag.YoloDetector(sys.argv[1] + '/models/ncnn_wrist_seg_v5d_c4_rb/480x640_ncnn_model', conf=0.25)
ag.NAME_MAP = {'other': 'vinyl'}
tbl = ag.load_table()
hits = 0
for f in sorted(glob.glob(os.path.join(os.environ['DOFBOT_IMG_DIR'], '*.jpg')))[::3]:
    img = cv2.imread(f)
    objs = ag.find_objects(img, ag.NEAR_Y_CENTER)
    for o in objs:
        others = [q for q in objs if q is not o]
        p0 = ag.plan_grasp(o, 90, tbl, False, others)
        if p0['skip']:
            continue
        for lab in ('paper', 'vinyl', 'plastic'):
            if lab == o['name']:
                continue
            p1 = ag.plan_grasp(dict(o, name=lab), 90, tbl, False, others)
            if p1['skip'] and p1['mode'] is not None:
                hits += 1
                print(f.split('/')[-1], o['name'], '→', lab, '|', p1['skip'][:70])
print('찾은 경우', hits)
