# 사용: python lazy_masks.py ROBOT_DIR OUT.pkl  — 저장 사진 40장에 가짜 YOLO 상자(윤곽 없음/작은 윤곽/정상 윤곽 섞음)로 detect_objects_yolo 결과를 저장
import sys, os, glob, pickle, hashlib
sys.path.insert(0, sys.argv[1])
import types
sys.modules.setdefault('Arm_Lib', types.SimpleNamespace(Arm_Device=object))   # 하드웨어 모듈 대신 (불러오기만)
sys.modules.setdefault('smbus', types.SimpleNamespace(SMBus=object))
import numpy as np, cv2
import auto_grasp as ag
imgs = sorted(glob.glob(os.path.join(os.environ['DOFBOT_IMG_DIR'], '*.jpg')))[::25][:40]
class Det:
    names = {0: 'paper', 1: 'vinyl', 2: 'plastic', 3: 'other'}
    def __init__(self, seed): self.seed = seed
    def __call__(self, img, conf=None):
        rng = np.random.default_rng(self.seed)
        out = []
        for i in range(4):
            x1, y1 = int(rng.integers(0, 500)), int(rng.integers(100, 400))
            x2, y2 = min(639, x1 + int(rng.integers(30, 200))), min(479, y1 + int(rng.integers(30, 150)))
            kind = i % 3
            if kind == 0: poly = None
            elif kind == 1: poly = np.array([[x1, y1], [x1 + 3, y1], [x1, y1 + 3]], float)      # 너무 작은 윤곽 → 대체 계산
            else: poly = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], float)
            out.append(((x1, y1, x2, y2), int(rng.integers(0, 4)), 0.5, poly))
        return out
res = []
for k, f in enumerate(imgs):
    img = cv2.imread(f)
    for near_y in (0, 300):
        objs = ag.detect_objects_yolo(img, Det(k), near_y)
        res.append([(o['shape'], o['hull'].tolist(), hashlib.md5(o['mask'].tobytes()).hexdigest(), o['area'], o['cx'], o['cy'], o['name'], o['box']) for o in objs])
pickle.dump(res, open(sys.argv[2], 'wb'))
print(len(res), sum(len(r) for r in res), {s: sum(1 for r in res for o in r if o[0] == s) for s in ('seg', 'rule', 'grabcut', 'box')})
