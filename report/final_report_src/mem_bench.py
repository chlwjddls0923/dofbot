"""보고서용: 파이에서 모델 적재·추론의 메모리와 시간 (저장 사진, 로봇·카메라 없음).
  python mem_bench.py ['사진 glob']   (리눅스 전용: RSS 를 /proc/self/status 로 잼)
  사진 기본값: 파이 /home/pi/choi/dofbot_task2/results/wrist_task/run_20261213_19*/try*_raw.jpg 앞 40장. 로봇 코드는 저장소 robot/ 에서 불러옴."""
import glob, os, resource, statistics, sys, time
def rss():
    for l in open('/proc/self/status'):
        if l.startswith('VmRSS'):
            return int(l.split()[1]) / 1024
t0 = time.time(); m0 = rss()
import cv2, numpy as np  # numpy 는 쓰지 않지만 RSS 에 넣으려고 불러옴
m1 = rss()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'robot'))
import run_wrist_task as R, auto_grasp as ag
m2 = rss(); t_imp = time.time() - t0
t = time.time()
det = R.YoloDetector(R.default_model(), 0.4)
ag.DETECTOR = det; ag.NAME_MAP.update(R.TASK1_NAME_MAP)
table = ag.load_table()
PHOTOS = sys.argv[1] if len(sys.argv) > 1 else '/home/pi/choi/dofbot_task2/results/wrist_task/run_20261213_19*/try*_raw.jpg'
fs = sorted(glob.glob(PHOTOS))[:40]
img = cv2.imread(fs[0])
objs = ag.find_objects(img, 0)
t_load = time.time() - t; m3 = rss()
tt, tp, n_obj, n_fail = [], [], 0, 0
for f in fs:
    img = cv2.imread(f)
    a = time.perf_counter(); objs = ag.find_objects(img, 0); tt.append(time.perf_counter() - a)
    n_obj += len(objs)
    for o in objs[:1]:
        a = time.perf_counter()
        try:
            ag.VIEW_DR = 0.0; ag.plan_grasp(dict(o), 90, table, force=True, others=[])
            tp.append(time.perf_counter() - a)
        except Exception:  # 계획 실패는 시간에 넣지 않고 횟수만 셈
            n_fail += 1
m4 = rss()
pk = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
ms = lambda v: (1000 * statistics.mean(v), 1000 * statistics.median(v), 1000 * min(v), 1000 * max(v))
print('사진 %d장, 물체 %d개' % (len(fs), n_obj))
print('RSS(MB): 시작 %.0f, cv2·numpy 뒤 %.0f, 프로그램 모듈 뒤 %.0f, 모델 적재+첫 추론 뒤 %.0f, 40장 뒤 %.0f, 최대 %.0f' % (m0, m1, m2, m3, m4, pk))
print('모듈 불러오기 %.1f초, 모델 적재+첫 추론 %.1f초' % (t_imp, t_load))
print('검출+마스크 후처리(find_objects) ms: 평균 %.0f 중앙 %.0f 최소 %.0f 최대 %.0f' % ms(tt))
print('잡기 계획(plan_grasp) ms: 평균 %.0f 중앙 %.0f 최소 %.0f 최대 %.0f (%d번, 실패 %d번은 뺌)' % (*ms(tp), len(tp), n_fail))
