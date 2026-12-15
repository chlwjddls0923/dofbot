#!/home/pi/choi/.venv-yolo11/bin/python
"""
그리퍼만 닫아 보기 (12/13 "드르르륵" 소리 확인용). 1~5번 관절은 지금 자세 그대로 두고 그리퍼만 움직임.
grasp.py 와 같은 close_grip 사용: 닫는 동안 0.04초마다 읽어 물체에 걸리면 바로 (걸린 각도 + hold) 로 명령을 낮춤.
  ssh dofbot /home/pi/choi/dofbot_task2/tools/grip_test.py                    # 열고 5초 뒤 닫음, +HOLD_EXTRA(지금 15) 로 3초 쥔 뒤 엶
  ssh dofbot /home/pi/choi/dofbot_task2/tools/grip_test.py --hold 10 --wait 8 # 덜 세게, 물체 넣을 시간 8초
물체만 손가락 사이에 넣고 손가락은 넣지 말 것. 멈추기: ssh dofbot /home/pi/choi/dofbot_task2/tools/stop_robot.py
(맥에서 ~ 를 쓰면 맥 홈으로 바뀌어 실패하므로 절대경로로 칠 것. grasp·capture_sweep 은 이 파일 상위 폴더 = robot/ 에서 불러옴)
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # tools/ 의 상위 = robot/ (예전: ~/choi/dofbot 복구용 폴더 고정)
sys.path.insert(0, HERE)
import grasp as G
from capture_sweep import Arm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--close', type=int, default=170, help='닫기 명령 (비닐·종이 170, 플라스틱 150)')
    ap.add_argument('--hold', type=int, default=G.HOLD_EXTRA, help='걸린 각도보다 이만큼 더 닫는 명령으로 쥠')
    ap.add_argument('--wait', type=float, default=5.0, help='연 뒤 닫기까지 기다리는 시간 (물체 넣기)')
    ap.add_argument('--secs', type=float, default=3.0, help='쥐고 있는 시간')
    args = ap.parse_args()

    arm = Arm()
    q = arm.read6()
    if any(v is None for v in q):
        raise SystemExit(f'관절 각도를 못 읽음: {q}')
    q5 = q[:5]
    print(f'지금 자세 {q} → 그리퍼만 움직임', flush=True)
    try:
        arm.write6([*q5, G.GRIP_OPEN], 500)
        time.sleep(0.7)
        for k in range(int(args.wait), 0, -1):
            print(f'  {k}초 뒤 닫음 (물체만 넣고 손가락은 빼기)', flush=True)
            time.sleep(1)
        time.sleep(args.wait - int(args.wait))
        cmd, stalled, g0, final, hist = G.close_grip(arm, q5, args.close, log=lambda s: print('  ' + s, flush=True),
                                                      hold=args.hold)
        print(f'  닫기 {cmd[5]}: ' + (f'{stalled}도에서 걸림' if stalled is not None else '끝까지 닫힘')
              + f', 멈춘 뒤 {g0}, 쥐는 명령 {final} (차이 {final - g0 if g0 is not None else "?"}도)', flush=True)
        print('  읽은 각도(→새 명령): ' + ' '.join(f'{h[0]:.2f}s:{h[1]}' + (f'→{h[2]}' if len(h) > 2 else '') for h in hist), flush=True)
        t0 = time.time()
        while time.time() - t0 < args.secs:
            time.sleep(0.5)
            print(f'  쥐는 중 {time.time() - t0:.1f}s: 그리퍼 {arm.read_joint(6)} (명령 {final})', flush=True)
    finally:
        arm.write6([*q5, G.GRIP_OPEN], 500)           # 물체를 뺄 수 있게 엶
        time.sleep(2.0)
        arm.write6([*q5, G.REST_GRIP], 500)
        time.sleep(0.6)
        print(f'끝: 그리퍼 {arm.read_joint(6)}', flush=True)


if __name__ == '__main__':
    main()
