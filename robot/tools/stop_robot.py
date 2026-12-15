#!/home/pi/choi/.venv-yolo11/bin/python
"""
로봇 프로그램을 바로 멈추고, 멈춘 위치를 기록한 뒤 기본자세(관찰 자세)로 돌아감. 맥 터미널에서:
  (주의: ~ 를 쓰면 맥이 자기 홈(/Users/...)으로 바꿔 보내서 "No such file" 로 실패함. 절대경로로 칠 것)
  ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py          # 멈추기 (강제 종료 → 위치 기록 → 그리퍼 벌림 → 수직으로 올림 → 기본자세)
  ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py --stay   # 기본자세로 가지 않고 그 자리에 세움 (그리퍼도 그대로, 물체를 쥐고 있을 때)
  ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py --dry    # 프로그램을 멈추지 않고 팔도 움직이지 않음. 무엇을 할지만 출력
  ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py --gentle # Ctrl+C 처럼 정리할 시간을 줌 (프로그램이 팔을 관찰 자세로 옮길 수 있음)
  (--dry 도 관절 각도는 읽음: 팔에 연결할 때 토크 켜기 명령이 가고, 돌고 있는 프로그램과 같은 I2C 를 잠깐 같이 씀.
   토크를 끄고 손으로 옮기던 팔이면 이때 서보가 잠김)
불러오는 모듈(capture_sweep, arm_ik)과 기록 위치(results/)는 이 파일이 있는 폴더의 상위(= 저장소 robot/, 파이 ~/choi/dofbot_task2) 기준

멈추는 대상 (12/13 고침: 예전엔 정해진 파일 이름만 찾아서, 이름이 다른 시험 프로그램은 "없음"으로 나오고 계속 돌았음)
  - 팔과 통신 중인(/dev/i2c-* 를 연) 파이썬 프로그램 전부. 단 OLED 화면 프로그램(yahboom_oled)은 뺌
  - 이름이 로봇 프로그램(run_wrist_task, grasp, place, ...)이거나 ~/choi/dofbot(_task2), /tmp/rbtest 에서 돌린 파이썬
그다음 (12/13 사용자 요청: 멈춘 자세로 두면 모터에 무리)
  1. 지금 각도로 세우고 그리퍼를 벌림 (밀던 그리퍼 서보의 힘을 먼저 풂, 쥔 물체는 떨어짐)
  2. 멈춘 위치(관절 각도·그리퍼 끝 거리/높이·멈춘 프로그램)를 results/stop_log.jsonl 에 기록 (한국 시간)
  3. 그 자리에서 4cm 수직으로 올린 뒤 기본자세 [90,120,0,1,90,10] 로 감 (약 2.5초)
"""
import os, re, signal, subprocess, sys, time

NAMES = re.compile(r'\b(run_wrist_task|auto_grasp|grasp|place|capture_sweep|jog_arm|arm_step|run_task|capture_dataset|probe_table|grip_test)\.py')
PLACES = re.compile(r'choi/dofbot|/tmp/rbtest')
KEEP = re.compile(r'oled|jupyter|wayvnc|celery|gunicorn|system-config|stop_robot')
dry = '--dry' in sys.argv
gentle = '--gentle' in sys.argv


def cmdline(pid):
    try:
        with open(f'/proc/{pid}/cmdline', 'rb') as f:
            return f.read().replace(b'\0', b' ').decode(errors='replace').strip()
    except OSError:
        return ''


def uses_i2c(pid):
    try:
        for fd in os.listdir(f'/proc/{pid}/fd'):
            try:
                if os.readlink(f'/proc/{pid}/fd/{fd}').startswith('/dev/i2c'):
                    return True
            except OSError:
                pass
    except OSError:
        pass
    return False


def robot_pids():
    me = {os.getpid(), os.getppid()}
    out = []
    for d in os.listdir('/proc'):
        if not d.isdigit() or int(d) in me:
            continue
        pid, args = int(d), cmdline(d)
        exe = os.path.basename(args.split(' ', 1)[0]) if args else ''
        if not exe.startswith('python') or KEEP.search(args):      # 파이썬 프로그램만 (셸 명령 줄은 뺌)
            continue
        why = 'i2c' if uses_i2c(pid) else 'name' if NAMES.search(args) else 'place' if PLACES.search(args) else None
        if why:
            out.append((pid, why, args[:110]))
    return out


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


procs = robot_pids()
if not procs:
    print('돌고 있는 로봇 프로그램 없음')
for pid, why, args in procs:
    print(f'멈춤: {pid} ({why}) {args}')
    if dry:
        continue
    steps = ((signal.SIGINT, 2.0), (signal.SIGKILL, 1.0)) if gentle else ((signal.SIGKILL, 1.0),)
    for sig, wait in steps:
        if not alive(pid):
            break
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            break
        t = time.time()
        while alive(pid) and time.time() - t < wait:
            time.sleep(0.05)
    print('  끝남' if not alive(pid) else '  아직 살아 있음!')

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # tools/ 의 상위 = robot/ (예전: ~/choi/dofbot 복구용 폴더 고정)
sys.path.insert(0, HERE)
import json
from capture_sweep import Arm
from arm_ik import fk, ik

HOME = [90, 120, 0, 1, 90, 10]       # 기본자세 = 관찰 자세 (auto_grasp OBS, OBS_WRIST, OBS_GRIP)
LIFT_CM = 4.0                         # 기본자세로 가기 전에 그 자리에서 수직으로 올리는 높이
LOG = os.path.join(HERE, 'results', 'stop_log.jsonl')
stay = '--stay' in sys.argv


def read_all(arm, n=10):
    q = None
    for _ in range(n):
        q = arm.read6()
        if q and None not in q:
            return q
        time.sleep(0.05)
    return q


arm = Arm()                           # --dry 여도 연결함 (토크 켜기 명령이 감, 머리말 참고)
q = read_all(arm)
if q is None or None in q:
    print(f'관절 각도를 다 못 읽어서 팔은 그대로 둠: {q}  → 손으로 전원을 끄거나 다시 실행')
    sys.exit(1)

# 1. 그 자리에 세우고 그리퍼를 벌림 → 판·물체를 밀던 그리퍼 서보의 힘을 먼저 풂 (쥔 물체는 그 자리에 떨어짐)
#    (12/13: 세우기만 했더니 그리퍼가 판에 걸린 채(51도) 계속 밀어 소리가 남)
first = [*q[:5], q[5] if stay else HOME[5]]
if not dry:
    arm.write6(first, 200)
    time.sleep(0.25)
r, z, a4 = fk(q[1], q[2], q[3])
t = time.time() + 9 * 3600            # 파이 시계는 UTC+8 → 한국 시간으로 기록
entry = {'time_kst': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(t)), 'angles': q,
         'tip_r_cm': round(r, 2), 'tip_z_cm': round(z, 2), 'tip_angle': round(a4, 1),
         'stopped': [{'pid': p, 'why': w, 'cmd': a} for p, w, a in procs], 'mode': 'dry' if dry else 'stay' if stay else 'home'}
print(f'멈춘 위치: 관절 {q}, 그리퍼 끝 거리 {r:.1f}cm 높이 {z:.1f}cm (모델 기준)')
if not dry:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, 'a') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    print(f'  기록: {LOG}')

if stay:
    print(f'(--stay) 팔을 지금 자리에 세움: {first}')
    sys.exit(0)

# 2. 그 자리에서 수직으로 올림 (판에 손가락을 끌지 않게). 높으면 생략
home_z = fk(*HOME[1:4])[1]
lift = None
if z < home_z - 1:
    for up in (LIFT_CM, 3.0, 2.0, 1.0):
        sol = ik(r, z + up, prefer_a4=a4)
        if sol:
            lift = [q[0], *sol[0], q[4], HOME[5]]
            break
if dry:
    print(f'(--dry) 팔에 줄 명령: 그리퍼 벌림 {first} → 올림 {lift} → 기본자세 {HOME}')
    sys.exit(0)
if lift:
    arm.write6(lift, 600)
    time.sleep(0.7)
# 3. 기본자세
arm.write6(HOME, 1200)
time.sleep(1.3)
print(f'기본자세로 돌아감: {read_all(arm, 3)}')
