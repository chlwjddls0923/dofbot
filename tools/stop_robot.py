#!/home/pi/choi/.venv-yolo11/bin/python
"""
로봇 프로그램을 멈추고 팔을 그 자리에 세움 (12/13). 맥 터미널에서:
  ssh dofbot ~/choi/dofbot/tools/stop_robot.py          # 멈추기
  ssh dofbot ~/choi/dofbot/tools/stop_robot.py --dry    # 팔에 명령 없이 무엇을 할지만 출력

1) 로봇 파이썬 프로그램(run_wrist_task 등)에 Ctrl+C 와 같은 신호(SIGINT)를 보냄 → 프로그램이 정리하며 끝남
2) 3초 안에 안 끝나면 SIGTERM, 그래도 안 끝나면 SIGKILL
3) 모든 관절의 명령을 지금 실제 각도로 다시 줌 → 물체나 책상에 막혀 계속 밀던 서보(드르륵 소리)가 밀기를 멈춤
   토크는 켜 둠 (끄면 팔이 중력으로 떨어짐)
"""
import os, re, signal, subprocess, sys, time

ROBOT = re.compile(r'python\S*\s.*\b(run_wrist_task|auto_grasp|grasp|place|capture_sweep|jog_arm|arm_step|run_task|capture_dataset)\.py')
dry = '--dry' in sys.argv


def robot_pids():
    out = subprocess.run(['ps', '-eo', 'pid=,args='], capture_output=True, text=True).stdout
    pids = []
    for line in out.splitlines():
        pid, _, args = line.strip().partition(' ')
        if int(pid) != os.getpid() and ROBOT.search(args) and 'stop_robot' not in args:
            pids.append((int(pid), args[:100]))
    return pids


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


procs = robot_pids()
if not procs:
    print('돌고 있는 로봇 프로그램 없음')
for pid, args in procs:
    print(f'멈춤: {pid} {args}')
    if dry:
        continue
    for sig, wait in ((signal.SIGINT, 3.0), (signal.SIGTERM, 1.0), (signal.SIGKILL, 1.0)):
        if not alive(pid):
            break
        os.kill(pid, sig)
        t = time.time()
        while alive(pid) and time.time() - t < wait:
            time.sleep(0.1)
    print('  끝남' if not alive(pid) else '  아직 살아 있음!')

sys.path.insert(0, os.path.expanduser('~/choi/dofbot'))
from capture_sweep import Arm
arm = Arm()
q = None
for _ in range(5):
    q = arm.read6()
    if None not in q:
        break
    time.sleep(0.05)
if q is None or None in q:
    print(f'관절 각도를 다 못 읽어서 팔은 그대로 둠: {q}')
elif dry:
    print(f'(--dry) 팔에 줄 명령: 지금 각도 그대로 {q}')
else:
    arm.write6(q, 300)
    print(f'팔을 지금 자리에 세움: {q} (서보가 밀던 힘을 풂)')
