# 사용: python bins_check.py ROBOT_DIR OUT.json — 실제 bins.json 으로 plan_place 결과(unit/OUT.json), 파일이 없을 때·drop_z 가 빠졌을 때 load_bins 동작
import sys, os, json, shutil, tempfile, importlib
src = sys.argv[1]
import types
sys.modules.setdefault('Arm_Lib', types.SimpleNamespace(Arm_Device=object))   # 하드웨어 모듈 대신 (불러오기만)
sys.modules.setdefault('smbus', types.SimpleNamespace(SMBus=object))
d = tempfile.mkdtemp()
for f in os.listdir(src):
    if f.endswith(('.py', '.json')):
        shutil.copy(os.path.join(src, f), d)
sys.path.insert(0, d)
import place
bins = place.load_bins()
out = {c: [place.plan_place({'base': b0, 'r': r0, 'grip_z': gz}, bins[c]) for b0 in (45, 90, 135) for r0 in (12, 18, 24) for gz in (-3.0, 0.0)] for c in bins}
print('plan_place 결과', len(out), '종류 x 18')
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), sys.argv[2]), 'w'), sort_keys=True)
def try_load(desc):
    importlib.reload(place)
    try:
        b = place.load_bins()
        print(f'{desc}: 진행 → paper 1번 {b["paper"]["base"]}, 거리 {b["paper"]["r"]}')
    except SystemExit as e:
        print(f'{desc}: 멈춤 → {e}')
bj = json.load(open(os.path.join(d, 'bins.json')))
del bj['vinyl']['drop_z']
json.dump(bj, open(os.path.join(d, 'bins.json'), 'w'))
try_load('vinyl drop_z 없음')
os.remove(os.path.join(d, 'bins.json'))
try_load('bins.json 없음')
