#!/usr/bin/env python3
"""
DofBot 자동 촬영 스크립트

  p : 저장된 자세들을 돌며 자동 촬영 (저장된 자세가 없으면 기본 자세 사용, 도중에 s를 누르면 멈춤)
  1/2/3 : 클래스 선택 (종이/비닐/플라스틱), 4 : mixed (여러 물체), 0 : background (빈 책상)
  n : 다음 장면 번호 (물체를 바꾸거나 옮긴 뒤 누르기)
  f : 토크 켜기/끄기 (끄면 손으로 팔을 움직일 수 있음. 팔이 떨어지지 않게 잡고 누를 것)
  t : 지금 자세를 촬영 자세로 저장 (poses.json)
  x : 마지막으로 저장한 자세 지우기
  h : 홈 자세(전부 90도)로 이동
  q : 종료

실행 (어디서든 같은 명령):
  python3 capture_sweep.py            # 화면(VNC·모니터)이 있으면 창, 없으면(VSCode·SSH) 웹 미리보기
  python3 capture_sweep.py --dry      # 로봇·카메라 없이 동작 시험
  키는 창, 터미널, 웹 버튼 어디서 눌러도 됨

미리보기 화면:
  VNC·모니터: 'dofbot' 창이 뜸 (창을 클릭한 뒤 키 입력)
  VSCode·SSH: 브라우저에서 http://<파이 IP>:8080  (VSCode 원격이면 '포트' 탭에서 8080 전달 후 http://localhost:8080)
  --nogui 창 끄기, --noweb 웹 끄기, --port 웹 포트 변경
"""
import argparse
import csv
import json
import os
import select
import sys
import threading
import time
from datetime import datetime

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import queue

import cv2
import numpy as np

# ================= 설정 =================
# USB 카메라 고정 경로 (/dev/video0은 CSI 포트라 안 됨. 번호는 재부팅 때 바뀔 수 있음)
CAM_INDEX = '/dev/v4l/by-id/usb-Sonix_Technology_Co.__Ltd._USB_2.0_Camera-video-index0'
I2C_BUS = 1                # DofBot 보드(0x15)가 연결된 버스 (Arm_Lib 기본값 7은 Jetson용)
ARM_LIB_DIR = '/home/pi/colcon_ws/src/Arm_Lib'
FRAME_W, FRAME_H = 640, 480
JPEG_Q = 95
MOVE_MS = 900              # 자세 사이 이동 시간 (ms)
FIRST_MOVE_MS = 1500       # 촬영 시작 시 첫 자세로 갈 때는 천천히
SETTLE_S = 0.4             # 도착 후 흔들림이 멈출 때까지 대기 (s)
GRIP_OPEN = 90             # 촬영 중 그리퍼(6번) 각도
HOME = [90, 90, 90, 90, 90, GRIP_OPEN]

# 관절별 허용 범위 (도). 처음에는 좁게 두고, 직접 확인하면서 넓힐 것
LIMITS = {
    1: (30, 150),   # 바닥 회전
    2: (40, 150),   # 어깨
    3: (0, 120),    # 팔꿈치
    4: (0, 120),    # 손목 위아래
    5: (0, 180),    # 손목 회전
    6: (10, 170),   # 그리퍼 (작을수록 벌어짐, 클수록 닫힘)
}

# 테스트장: 로봇을 중심으로 한 반지름 23cm 반원 (1번 90 = 반원 정중앙, 30/150 = 양쪽 모서리 근처)
# 저장한 자세 하나마다 1번(바닥)을 이만큼 더해 7곳에서 찍음 → 기본 자세 2개 x 7 = 14장
#   한 장이 바닥 각도로 약 ±20도를 덮어서 20도 간격이면 이웃 사진끼리 조금 겹침
YAW_OFFSETS = [-60, -40, -20, 0, 20, 40, 60]   # 1번에 더함 (90 기준 30~150, 범위 밖은 잘림)
WRIST_ANGLES = [90]                             # 5번. 손목을 돌려도 카메라는 안 돌아서 한 가지만

# poses.json이 비어 있을 때 p로 바로 돌 기본 자세 (12/6 테스트장에서 맞춤)
#   카메라 모델(반원 경계 23cm 선, USB 12.5cm 기록으로 맞춤, 오차 약 ±1cm)로 계산한 화면 세로 범위
DEFAULT_POSES = [
    [90, 125, 0, 1, 90, GRIP_OPEN],   # 바깥쪽: 약 13~25cm (반원 경계 23cm까지)
    [90, 105, 0, 1, 90, GRIP_OPEN],   # 안쪽:   약 9~16cm (로봇 가까이)
]

CLASSES = {'0': 'background', '1': 'paper', '2': 'vinyl', '3': 'plastic', '4': 'mixed'}
POSES_FILE = 'poses.json'
# ========================================


def clamp(joint, v):
    lo, hi = LIMITS[joint]
    return int(max(lo, min(hi, round(v))))


class Arm:
    """서보 통신을 한 곳에서만 하도록 감싼 클래스 (락으로 충돌 방지)."""

    def __init__(self, dry=False):
        self.dry = dry
        self.lock = threading.Lock()
        self.torque_on = True
        if dry:
            self.cur = list(HOME)
        else:
            if ARM_LIB_DIR not in sys.path:
                sys.path.insert(0, ARM_LIB_DIR)
            from Arm_Lib import Arm_Device
            self.dev = Arm_Device(I2C_BUS)
            time.sleep(0.1)
            # Yahboom 앱 자동 실행을 끈 뒤로는 부팅 때 서보를 깨워 주는 코드가 없음.
            # 토크가 꺼진 채면 명령을 보내도 팔이 안 움직이므로 시작할 때 항상 켬
            self.dev.Arm_serial_set_torque(1)
            time.sleep(0.1)

    def write6(self, angles, ms):
        a = [clamp(i + 1, v) for i, v in enumerate(angles)]
        with self.lock:
            if self.dry:
                self.cur = list(a)
            else:
                self.dev.Arm_serial_servo_write6(*a, ms)
        return a

    def read6(self):
        out = []
        for j in range(1, 7):
            v = None
            for _ in range(3):           # 가끔 None이 와서 재시도
                with self.lock:
                    v = self.cur[j - 1] if self.dry else self.dev.Arm_serial_servo_read(j)
                if v is not None:
                    break
                time.sleep(0.01)
            out.append(v)
        return out

    def set_torque(self, on):
        with self.lock:
            if not self.dry:
                self.dev.Arm_serial_set_torque(1 if on else 0)
        self.torque_on = on


class Camera:
    def __init__(self, dry=False):
        self.dry = dry
        self.n = 0
        if not dry:
            self.cap = cv2.VideoCapture(CAM_INDEX, cv2.CAP_V4L2)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if not self.cap.isOpened():
                sys.exit(f'카메라 {CAM_INDEX}번을 열 수 없음. ls /dev/video* 로 번호 확인')

    def read(self):
        if self.dry:
            self.n += 1
            img = np.full((FRAME_H, FRAME_W, 3), 60, np.uint8)
            cv2.putText(img, f'DRY {self.n}', (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 2)
            return img
        ok, f = self.cap.read()
        return f if ok else None

    def fresh(self):
        """버퍼에 남은 이동 중 프레임을 버리고 지금 장면을 가져옴."""
        f = None
        for _ in range(1 if self.dry else 4):
            f = self.read()
        return f

    def release(self):
        if not self.dry:
            self.cap.release()


class WebView:
    """브라우저 미리보기 (MJPEG). 화면이 없는 터미널에서도 수집 중 화면을 볼 수 있게 함."""

    PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>DofBot 수집</title>
<style>body{margin:0;background:#111;color:#eee;font-family:sans-serif;text-align:center}
img{max-width:100%;height:auto;margin-top:8px}button{font-size:16px;margin:4px;padding:8px 12px}</style></head>
<body><img src="/stream"><div>
<button onclick="k('1')">1 종이</button><button onclick="k('2')">2 비닐</button>
<button onclick="k('3')">3 플라스틱</button><button onclick="k('4')">4 mixed</button>
<button onclick="k('0')">0 빈 책상</button><br>
<button onclick="k('p')">p 촬영 시작</button><button onclick="k('s')">s 중지</button>
<button onclick="k('n')">n 다음 장면</button><button onclick="k('t')">t 자세 저장</button>
<button onclick="k('x')">x 자세 삭제</button><button onclick="k('f')">f 토크</button>
<button onclick="k('h')">h 홈</button><button onclick="if(confirm('종료할까요?'))k('q')">q 종료</button>
</div><script>function k(c){fetch('/key/'+c,{method:'POST'})}</script></body></html>"""

    def __init__(self, port):
        self.jpg = None
        self.cond = threading.Condition()
        self.keys = queue.Queue()
        view = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == '/stream':
                    self.send_response(200)
                    self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=f')
                    self.end_headers()
                    try:
                        while True:
                            with view.cond:
                                view.cond.wait(timeout=1.0)
                                jpg = view.jpg
                            if jpg is None:
                                continue
                            self.wfile.write(b'--f\r\nContent-Type: image/jpeg\r\nContent-Length: '
                                             + str(len(jpg)).encode() + b'\r\n\r\n' + jpg + b'\r\n')
                    except (BrokenPipeError, ConnectionResetError):
                        return
                else:
                    body = view.PAGE.encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            def do_POST(self):
                if self.path.startswith('/key/') and len(self.path) == 6:
                    view.keys.put(self.path[5].lower())
                self.send_response(204)
                self.end_headers()

        self.srv = ThreadingHTTPServer(('0.0.0.0', port), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.last = 0.0

    def push(self, frame):
        if frame is None or time.time() - self.last < 0.08:     # 약 12fps로 제한 (파이 부담 줄임)
            return
        self.last = time.time()
        ok, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            with self.cond:
                self.jpg = buf.tobytes()
                self.cond.notify_all()

    def key(self):
        try:
            return self.keys.get_nowait()
        except queue.Empty:
            return None

    def close(self):
        self.srv.shutdown()


class Keys:
    """화면이 있으면 OpenCV 창으로, 없으면 터미널에서 키를 읽음."""

    def __init__(self, gui, web=None):
        self.gui = gui
        self.web = web
        self.fd = None
        if gui:
            try:
                cv2.namedWindow('dofbot', cv2.WINDOW_NORMAL)
                cv2.resizeWindow('dofbot', FRAME_W, FRAME_H)
            except cv2.error:
                print('화면을 열 수 없어 터미널 입력으로 바꿈')
                self.gui = False
        if sys.stdin.isatty():                       # 창이 있어도 터미널 키를 함께 받음
            import termios
            import tty
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)

    def get(self, frame=None):
        if self.web is not None:
            self.web.push(frame)
            k = self.web.key()
            if k is not None:
                return k
        if self.gui:
            if frame is not None:
                cv2.imshow('dofbot', frame)
            k = cv2.waitKey(1) & 0xFF
            if k != 255:
                return chr(k).lower()
        if self.fd is not None and select.select([self.fd], [], [], 0)[0]:
            data = os.read(self.fd, 256).decode('utf-8', 'ignore')   # 한 번에 들어온 입력을 통째로 읽음
            if not data or '\x1b' in data:      # EOF, 또는 터미널이 보내는 제어 문자(ESC 시퀀스)는 무시
                return None
            keys = [c for c in data if c.isprintable() and not c.isspace()]
            return keys[0].lower() if len(keys) == 1 else None   # 키 하나만 눌렀을 때만 인정
        return None

    def close(self):
        if self.fd is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
        if self.gui:
            cv2.destroyAllWindows()
        if self.web is not None:
            self.web.close()


class Recorder:
    COLS = (['frame_id', 'file', 'timestamp', 'scene_id', 'class', 'pose_idx']
            + [f'cmd_m{i}' for i in range(1, 7)] + [f'real_m{i}' for i in range(1, 7)])

    def __init__(self, root):
        self.dir = os.path.join(root, datetime.now().strftime('session_%Y%m%d_%H%M%S'))
        os.makedirs(os.path.join(self.dir, 'images'), exist_ok=True)
        self.f = open(os.path.join(self.dir, 'labels.csv'), 'w', newline='')
        self.w = csv.writer(self.f)
        self.w.writerow(self.COLS)
        self.count = 0

    def save(self, frame, scene_id, cls, pose_idx, cmd, real):
        self.count += 1
        name = f'{self.count:06d}.jpg'
        cv2.imwrite(os.path.join(self.dir, 'images', name), frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
        self.w.writerow([self.count, f'images/{name}', f'{time.time():.3f}', scene_id, cls, pose_idx]
                        + cmd + ['' if v is None else v for v in real])
        self.f.flush()

    def close(self):
        self.f.close()


def load_poses():
    if os.path.exists(POSES_FILE):
        with open(POSES_FILE) as f:
            return json.load(f)
    return []


def save_poses(poses):
    with open(POSES_FILE, 'w') as f:
        json.dump(poses, f, indent=1)


def build_plan(poses):
    """자세 목록 → 실제로 찍을 각도 목록. 순서가 매번 같아서 배경 사진과 짝을 맞출 수 있음."""
    plan = []
    for pi, p in enumerate(poses):
        # 자세가 바뀔 때 바닥이 끝에서 끝(120도)으로 빠르게 도는 일이 없게 지그재그 순서
        for dy in (YAW_OFFSETS if pi % 2 == 0 else YAW_OFFSETS[::-1]):
            for w in WRIST_ANGLES:
                q = list(p[:6])
                q[0] += dy
                q[4] = w
                q[5] = GRIP_OPEN
                plan.append((pi, [clamp(j + 1, v) for j, v in enumerate(q)]))
    return plan


def overlay(frame, st, rec, msg=''):
    if frame is None:
        return None
    v = frame.copy()
    lines = [f'class={st["cls"]}  scene={st["scene"]}  poses={len(st["poses"])}  saved={rec.count}',
             f'torque={"ON" if st["torque"] else "OFF"}  {msg}']
    for i, t in enumerate(lines):
        cv2.putText(v, t, (10, 25 + 25 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    return v


def sweep(arm, cam, keys, rec, st):
    poses = st['poses'] or DEFAULT_POSES
    if not st['poses']:
        print(f'저장된 자세가 없어 기본 자세 {len(DEFAULT_POSES)}개로 촬영 (t로 저장하면 그 자세를 사용)')
    plan = build_plan(poses)
    if not st['torque']:
        arm.set_torque(True)
        st['torque'] = True
    print(f'촬영 시작: {len(plan)}장, class={st["cls"]}, scene={st["scene"]} (s: 중지)')
    t0 = time.time()
    for k, (pi, q) in enumerate(plan):
        ms = FIRST_MOVE_MS if k == 0 else MOVE_MS
        cmd = arm.write6(q, ms)
        t_end = time.time() + ms / 1000 + SETTLE_S
        while time.time() < t_end:                 # 기다리는 동안에도 화면 갱신, 중지 키 확인
            key = keys.get(overlay(cam.read(), st, rec, f'{k + 1}/{len(plan)}'))
            if key in ('s', 'q'):
                print(f'중지: {k}/{len(plan)}장 저장')
                return
            time.sleep(0.03)
        frame = cam.fresh()
        if frame is None:
            print('프레임 읽기 실패, 건너뜀')
            continue
        rec.save(frame, st['scene'], st['cls'], pi, cmd, arm.read6())
    print(f'완료: {len(plan)}장, {time.time() - t0:.0f}초 → {rec.dir}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true', help='로봇·카메라 없이 시험')
    ap.add_argument('--nogui', action='store_true', help='화면이 있어도 OpenCV 창을 띄우지 않음')
    ap.add_argument('--out', default='dataset')
    ap.add_argument('--port', type=int, default=8080, help='웹 미리보기 포트')
    ap.add_argument('--noweb', action='store_true', help='웹 미리보기 끄기')
    args = ap.parse_args()

    has_display = bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))
    gui = (not args.nogui) and has_display
    if args.nogui and has_display:
        print('화면(VNC·모니터)이 있는데 --nogui 라서 창을 띄우지 않음. 창을 보려면 --nogui 없이 실행')
    if has_display and not os.environ.get('DISPLAY'):
        os.environ['DISPLAY'] = ':0'                 # OpenCV(Qt)는 X 화면으로 띄움 (Wayland는 Xwayland 경유)
    arm, cam = Arm(args.dry), Camera(args.dry)
    web = None
    if not args.noweb:
        try:
            web = WebView(args.port)
            ips = os.popen('hostname -I').read().split()
            print(f'웹 미리보기: http://{ips[0] if ips else "<파이 IP>"}:{args.port}  '
                  f'(VSCode 원격이면 포트 {args.port} 전달 후 http://localhost:{args.port})')
        except OSError as e:
            print(f'웹 미리보기를 켤 수 없음 (포트 {args.port}): {e}')
    keys = Keys(gui, web)
    rec = Recorder(args.out)
    st = {'cls': 'background', 'scene': 1, 'poses': load_poses(), 'torque': True}
    print(__doc__)
    print(f'저장 위치: {rec.dir} / 저장된 자세 {len(st["poses"])}개')

    try:
        while True:
            key = keys.get(overlay(cam.read(), st, rec))
            if key is None:
                time.sleep(0.01 if gui else 0.05)
                continue
            if key == 'q':
                print('q 입력으로 종료')
                break
            elif key in CLASSES:
                st['cls'] = CLASSES[key]
                print('class =', st['cls'])
            elif key == 'n':
                st['scene'] += 1
                print('scene =', st['scene'])
            elif key == 'f':
                st['torque'] = not st['torque']
                arm.set_torque(st['torque'])
                print('토크', 'ON' if st['torque'] else 'OFF (팔을 손으로 잡고 있을 것)')
            elif key == 't':
                a = arm.read6()
                if None in a:
                    print('각도 읽기 실패, 다시 시도:', a)
                else:
                    st['poses'].append(a)
                    save_poses(st['poses'])
                    print(f'자세 {len(st["poses"])} 저장: {a}')
            elif key == 'x' and st['poses']:
                print('삭제:', st['poses'].pop())
                save_poses(st['poses'])
            elif key == 'h':
                if not st['torque']:
                    arm.set_torque(True)
                    st['torque'] = True
                arm.write6(HOME, FIRST_MOVE_MS)
                print('홈으로 이동')
            elif key == 'p':
                sweep(arm, cam, keys, rec, st)
    except KeyboardInterrupt:
        print('Ctrl+C로 종료')
    except Exception:
        import traceback
        traceback.print_exc()
        print('오류로 종료 (위 내용을 확인)')
    finally:
        keys.close()
        cam.release()
        rec.close()
        print(f'종료. 총 {rec.count}장 → {rec.dir}')


if __name__ == '__main__':
    main()
