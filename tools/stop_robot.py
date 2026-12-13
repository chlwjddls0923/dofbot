#!/home/pi/choi/.venv-yolo11/bin/python
"""
로봇 프로그램을 바로 멈추고 팔을 그 자리에 세움. 맥 터미널에서:
  (주의: ~ 를 쓰면 맥이 자기 홈(/Users/...)으로 바꿔 보내서 "No such file" 로 실패함. 절대경로로 칠 것)
  ssh dofbot /home/pi/choi/dofbot/tools/stop_robot.py          # 멈추기 (바로 강제 종료 → 팔 고정)
  ssh dofbot /home/pi/choi/dofbot/tools/stop_robot.py --dry    # 팔·프로그램에 손대지 않고 무엇을 할지만 출력
  ssh dofbot /home/pi/choi/dofbot/tools/stop_robot.py --gentle # Ctrl+C 처럼 정리할 시간을 줌 (프로그램이 팔을 관찰 자세로 옮길 수 있음)

멈추는 대상 (12/13 고침: 예전엔 정해진 파일 이름만 찾아서, 이름이 다른 시험 프로그램은 "없음"으로 나오고 계속 돌았음)
  - 팔과 통신 중인(/dev/i2c-* 를 연) 파이썬 프로그램 전부. 단 OLED 화면 프로그램(yahboom_oled)은 뺌
  - 이름이 로봇 프로그램(run_wrist_task, grasp, place, ...)이거나 ~/choi/dofbot, /tmp/rbtest 에서 돌린 파이썬
그다음 모든 관절 명령을 지금 실제 각도로 다시 줌 → 움직이던 팔이 서고, 막혀서 밀던 서보(드르륵)가 힘을 풂. 토크는 켜 둠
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

sys.path.insert(0, os.path.expanduser('~/choi/dofbot'))
from capture_sweep import Arm
arm = Arm()
q = None
for k in range(2):                 # 끝난 프로그램이 보낸 마지막 움직임이 아직 진행 중일 수 있어 두 번 세움
    for _ in range(5):
        q = arm.read6()
        if None not in q:
            break
        time.sleep(0.05)
    if q is None or None in q:
        print(f'관절 각도를 다 못 읽어서 팔은 그대로 둠: {q}')
        break
    if dry:
        print(f'(--dry) 팔에 줄 명령: 지금 각도 그대로 {q}')
        break
    arm.write6(q, 200)
    time.sleep(0.25)
else:
    print(f'팔을 지금 자리에 세움: {q} (서보가 밀던 힘을 풂)')
