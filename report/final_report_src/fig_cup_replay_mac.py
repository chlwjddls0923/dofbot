"""Fig: 세운 컵 193420 9번째 시도 — 고치기 전/고친 뒤 계획 (글자 없음). 맥에서 best.pt 로 재현."""
import sys, types, cv2
for m in ['Arm_Lib', 'smbus', 'smbus2']:
    sys.modules.setdefault(m, types.ModuleType(m))
sys.modules['Arm_Lib'].Arm_Device = object
import run_wrist_task as R, auto_grasp as ag, box_plan as bp
ag.DETECTOR = R.YoloDetector(R.default_model(), 0.25); ag.NAME_MAP.update(R.TASK1_NAME_MAP)
table = ag.load_table()
img = cv2.imread(sys.argv[1]); out = sys.argv[2]
objs = ag.find_objects(img, 0)
print([(o['name'], round(o.get('conf', 0), 2), o['bbox']) for o in objs])
o = max([o for o in objs if o['name'] == 'plastic'] or objs, key=lambda o: o.get('conf', 0))
o = dict(o, name='plastic')
_put = cv2.putText
for dr in (0.0,):
    for new in (False, True):
        bp.RADIAL_AXIS = 0.7 if new else 2.0
        ag.VIEW_DR, ag.AVOID_WRIST = dr, None
        tbl = [(y, rr + dr) for y, rr in table] if dr else table
        p = ag.plan_grasp(dict(o), 74.0, tbl, 0.0, True, [])
        print('dr', dr, 'new', new, 'r', round(p['r'], 1), 'wrist', p['wrist'], 'notes', p.get('notes'))
        cv2.putText = lambda im, *a, **k: im
        try:
            im = ag.draw_plan(img, o, p)
        finally:
            cv2.putText = _put
        cv2.imwrite('%s_dr%d_%s.jpg' % (out, int(dr > 0), 'new' if new else 'old'), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
