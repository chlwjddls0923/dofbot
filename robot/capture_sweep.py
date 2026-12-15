#!/usr/bin/env python3
"""
DofBot 자동 녹화 스크립트 (팔이 자세들을 도는 동안 영상으로 저장)

최종 실행도 이 파일을 씀: Arm (서보 연결. write6 은 arm_ik.LIMITS 로 잘라서 보냄), I2C_BUS, ARM_LIB_DIR 를
grasp·auto_grasp·place·tools 가 불러 씀. 그 밖(Camera, WebView, Recorder, sweep 등)은 학습 사진·영상 촬영 도구

  p : 저장된 자세들을 돌며 영상 녹화 (저장된 자세가 없으면 기본 자세 사용, 도중에 s를 누르면 멈춤)
      p 한 번 = 영상 1개 (dataset/session_.../videos/번호_클래스_sceneN.mp4 + 같은 이름 .csv)
  c : 저장된 자세들을 돌며 사진만 촬영 (자세마다 멈춘 뒤 1장씩, 기본 14장. 도중에 s를 누르면 멈춤)
      dataset/session_.../images/000001.jpg + labels.csv (예전 사진 수집과 같은 형식)
  k : 지금 자세에서 사진 1장
  직접 조작 (물체가 화면에 들어오게 맞춘 뒤 k로 찍기):
      j / l : 왼쪽 / 오른쪽으로 돌기 (1번 바닥 관절, 카메라 기준)
      u / m : 멀리 보기 / 가까이 보기 (기본 자세 2개 사이 전환, 좌우 각도는 유지)
      [ / ] : 한 번에 도는 각도 줄이기 / 늘이기 (5, 10, 20도)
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

from arm_ik import LIMITS
from wrist_cam import CAM_PATH as CAM_INDEX, FRAME_W, FRAME_H   # 손목 카메라 경로·크기는 wrist_cam 한 곳에

# ================= 설정 =================
# USB 카메라는 고정 경로 CAM_INDEX(= wrist_cam.CAM_PATH)로 엶 (/dev/video0은 CSI 포트라 안 됨. 번호는 재부팅 때 바뀔 수 있음)
I2C_BUS = 1                # DofBot 보드(0x15)가 연결된 버스 (Arm_Lib 기본값 7은 Jetson용)
ARM_LIB_DIR = '/home/pi/colcon_ws/src/Arm_Lib'
VIDEO_FPS = 30             # 저장 영상 fps (카메라가 더 느리면 프레임을 복제해 실제 시간 길이를 맞춤)
VIDEO_FOURCC = 'mp4v'      # .mp4 (이 파이의 OpenCV에서 avc1/H.264 인코더는 안 됨)
JPEG_Q = 95                # 사진(c, k) 저장 품질
MOVE_MS = 900              # 자세 사이 이동 시간 (ms)
FIRST_MOVE_MS = 1500       # 녹화 시작 시 첫 자세로 갈 때는 천천히
SETTLE_S = 0.4             # 도착 후 머무는 시간 (s)
GRIP_OPEN = 90             # 촬영 중 그리퍼(6번) 각도
HOME = [90, 90, 90, 90, 90, GRIP_OPEN]

# 관절별 허용 범위 LIMITS 는 arm_ik.py 에 둠 (계산 모듈이 이 촬영 도구를 불러오지 않게). Arm.write6 가 이 범위로 자름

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

    def read_joint(self, j, tries=3):
        """서보 하나의 실제 각도 (약 3~5ms). 그리퍼가 닫히는 동안 빨리 읽을 때 씀 (12/13 grasp.close_grip)."""
        v = None
        for _ in range(tries):           # 가끔 None이 와서 재시도
            with self.lock:
                v = self.cur[j - 1] if self.dry else self.dev.Arm_serial_servo_read(j)
            if v is not None:
                break
            time.sleep(0.01)
        return v

    def read6(self):
        return [self.read_joint(j) for j in range(1, 7)]

    def set_torque(self, on):
        with self.lock:
            if not self.dry:
                self.dev.Arm_serial_set_torque(1 if on else 0)


class Camera:
    def __init__(self, dry=False):
        self.dry = dry
        self.n = 0
        if not dry:
            self.cap = cv2.VideoCapture(CAM_INDEX, cv2.CAP_V4L2)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
            self.cap.set(cv2.CAP_PROP_FPS, VIDEO_FPS)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if not self.cap.isOpened():
                sys.exit(f'카메라를 열 수 없음: {CAM_INDEX}  (ls -l /dev/v4l/by-id/ 로 연결 확인, 다른 프로그램이 쓰는지 확인)')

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
<button onclick="k('p')">p 녹화 시작</button><button onclick="k('c')">c 사진 촬영</button>
<button onclick="k('k')">k 사진 1장</button><button onclick="k('s')">s 중지</button><br>
<button onclick="k('j')">◀ j 왼쪽</button><button onclick="k('l')">l 오른쪽 ▶</button>
<button onclick="k('u')">u 멀리</button><button onclick="k('m')">m 가까이</button>
<button onclick="k('[')">[ 각도-</button><button onclick="k(']')">] 각도+</button><br>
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
    """녹화(p) 한 번 = 영상 1개(.mp4) + 프레임별 기록(.csv). 세션 폴더의 videos.csv에 영상 목록.

    프레임 csv의 phase: move(이동 중) / settle(도착 후 대기) / arrived(대기 끝, 실제 각도 읽은 프레임 = 예전 사진 1장)
    cmd_m* 는 그 구간의 목표 각도, real_m* 는 arrived 프레임에만 채움.
    """
    VCOLS = ['video', 'frames_csv', 'start_time', 'scene_id', 'class', 'steps', 'frames', 'seconds', 'stopped']
    FCOLS = (['frame', 'timestamp', 'step', 'pose_idx', 'phase']
             + [f'cmd_m{i}' for i in range(1, 7)] + [f'real_m{i}' for i in range(1, 7)])

    def __init__(self, root):
        self.dir = os.path.join(root, datetime.now().strftime('session_%Y%m%d_%H%M%S'))
        os.makedirs(os.path.join(self.dir, 'videos'), exist_ok=True)
        self.f = open(os.path.join(self.dir, 'videos.csv'), 'w', newline='')
        self.w = csv.writer(self.f)
        self.w.writerow(self.VCOLS)
        self.count = 0          # 저장한 영상 수
        self.photos = 0         # 저장한 사진 수
        self.vw = None

    def start(self, scene_id, cls):
        self.count += 1
        self.name = f'{self.count:03d}_{cls}_scene{scene_id}'
        self.meta = (scene_id, cls)
        path = os.path.join(self.dir, 'videos', self.name + '.mp4')
        self.vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*VIDEO_FOURCC), VIDEO_FPS, (FRAME_W, FRAME_H))
        if not self.vw.isOpened():
            self.vw = None
            raise RuntimeError(f'영상 파일을 만들 수 없음: {path}')
        self.ff = open(os.path.join(self.dir, 'videos', self.name + '.csv'), 'w', newline='')
        self.fw = csv.writer(self.ff)
        self.fw.writerow(self.FCOLS)
        self.n = 0
        self.steps = 0
        self.t0 = self.next_t = time.time()
        return path

    def write(self, frame, step, pose_idx, phase, cmd, real=None):
        """VIDEO_FPS 시간 칸에 맞춰 씀: 칸보다 빨리 온 프레임은 버리고, 늦으면 복제 → 영상 길이 = 실제 시간."""
        if self.vw is None or frame is None:
            return
        now = time.time()
        if now < self.next_t and real is None:     # arrived 프레임은 항상 남김
            return
        if frame.shape[:2] != (FRAME_H, FRAME_W):
            frame = cv2.resize(frame, (FRAME_W, FRAME_H))
        real_cols = [''] * 6 if real is None else ['' if v is None else v for v in real]
        while True:
            self.vw.write(frame)
            self.fw.writerow([self.n, f'{now:.3f}', step, pose_idx, phase] + list(cmd) + real_cols)
            self.n += 1
            self.next_t += 1 / VIDEO_FPS
            if self.next_t > now:
                break

    def stop(self, stopped=False):
        if self.vw is None:
            return None
        self.vw.release()
        self.vw = None
        self.ff.close()
        secs = self.n / VIDEO_FPS
        scene_id, cls = self.meta
        self.w.writerow([f'videos/{self.name}.mp4', f'videos/{self.name}.csv', f'{self.t0:.3f}',
                         scene_id, cls, self.steps, self.n, f'{secs:.1f}', int(stopped)])
        self.f.flush()
        return self.n, secs

    PCOLS = (['frame_id', 'file', 'timestamp', 'scene_id', 'class', 'pose_idx']
             + [f'cmd_m{i}' for i in range(1, 7)] + [f'real_m{i}' for i in range(1, 7)])

    def photo(self, frame, scene_id, cls, pose_idx, cmd, real):
        """사진 1장 저장: images/000001.jpg + labels.csv 한 줄. 폴더·파일은 첫 사진 때 만듦."""
        if frame is None:
            return None
        if self.photos == 0:
            os.makedirs(os.path.join(self.dir, 'images'), exist_ok=True)
            new = not os.path.exists(os.path.join(self.dir, 'labels.csv'))
            self.pf = open(os.path.join(self.dir, 'labels.csv'), 'a', newline='')
            self.pw = csv.writer(self.pf)
            if new:
                self.pw.writerow(self.PCOLS)
        self.photos += 1
        name = f'images/{self.photos:06d}.jpg'
        cv2.imwrite(os.path.join(self.dir, name), frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
        real = ['' if v is None else v for v in (real or [None] * 6)]
        self.pw.writerow([self.photos, name, f'{time.time():.3f}', scene_id, cls, pose_idx] + list(cmd) + real)
        self.pf.flush()
        return name

    def close(self):
        self.stop(stopped=True)
        self.f.close()
        if self.photos:
            self.pf.close()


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
    lines = [f'class={st["cls"]}  scene={st["scene"]}  poses={len(st["poses"])}  '
             f'videos={rec.count}  photos={rec.photos}',
             f'torque={"ON" if st["torque"] else "OFF"}  {msg}']
    for i, t in enumerate(lines):
        cv2.putText(v, t, (10, 25 + 25 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    return v


def sweep(arm, cam, keys, rec, st):
    poses = st['poses'] or DEFAULT_POSES
    if not st['poses']:
        print(f'저장된 자세가 없어 기본 자세 {len(DEFAULT_POSES)}개로 녹화 (t로 저장하면 그 자세를 사용)')
    plan = build_plan(poses)
    if not st['torque']:
        arm.set_torque(True)
        st['torque'] = True
    path = rec.start(st['scene'], st['cls'])
    print(f'녹화 시작: 자세 {len(plan)}곳, class={st["cls"]}, scene={st["scene"]} (s: 중지) → {path}')
    stopped = True
    try:
        for k, (pi, q) in enumerate(plan):
            ms = FIRST_MOVE_MS if k == 0 else MOVE_MS
            cmd = arm.write6(q, ms)
            t_move = time.time() + ms / 1000
            t_end = t_move + SETTLE_S
            while time.time() < t_end:             # 이동·대기 중 계속 녹화, 화면 갱신, 중지 키 확인
                frame = cam.read()                 # 실제 카메라는 다음 프레임까지 기다리므로 따로 sleep 안 함
                rec.write(frame, k, pi, 'move' if time.time() < t_move else 'settle', cmd)
                key = keys.get(overlay(frame, st, rec, f'REC {k + 1}/{len(plan)}'))
                if key in ('s', 'q'):
                    print(f'중지: 자세 {k}/{len(plan)}곳까지 녹화')
                    return
                if cam.dry:
                    time.sleep(1 / VIDEO_FPS)
            rec.write(cam.read(), k, pi, 'arrived', cmd, arm.read6())
            rec.steps = k + 1
        stopped = False
    finally:
        res = rec.stop(stopped)
        if res:
            print(f'{"중지됨" if stopped else "완료"}: {res[0]}프레임, {res[1]:.1f}초 → {path}')


def photo_sweep(arm, cam, keys, rec, st):
    """p와 같은 자세들을 돌되, 자세마다 멈춘 뒤 사진 1장만 저장."""
    poses = st['poses'] or DEFAULT_POSES
    if not st['poses']:
        print(f'저장된 자세가 없어 기본 자세 {len(DEFAULT_POSES)}개로 촬영 (t로 저장하면 그 자세를 사용)')
    plan = build_plan(poses)
    if not st['torque']:
        arm.set_torque(True)
        st['torque'] = True
    n0 = rec.photos
    print(f'사진 촬영 시작: 자세 {len(plan)}곳, class={st["cls"]}, scene={st["scene"]} (s: 중지)')
    for k, (pi, q) in enumerate(plan):
        ms = FIRST_MOVE_MS if k == 0 else MOVE_MS
        cmd = arm.write6(q, ms)
        t_end = time.time() + ms / 1000 + SETTLE_S
        while time.time() < t_end:                 # 이동·대기 중 화면 갱신, 중지 키 확인
            key = keys.get(overlay(cam.read(), st, rec, f'PHOTO {k + 1}/{len(plan)}'))
            if key in ('s', 'q'):
                print(f'중지: 사진 {rec.photos - n0}장 저장')
                return
            if cam.dry:
                time.sleep(1 / VIDEO_FPS)
        rec.photo(cam.fresh(), st['scene'], st['cls'], pi, cmd, arm.read6())
    print(f'완료: 사진 {rec.photos - n0}장 → {os.path.join(rec.dir, "images")}')


JOG_STEPS = [5, 10, 20]


def jog(arm, st, dbase=0, pose_i=None):
    """직접 조작: 바닥(1번)만 좌우로 돌리거나, 기본 자세(멀리/가까이)로 바꿈."""
    if st['cur'] is None:                          # 녹화·홈·토크 조작 뒤에는 실제 각도에서 시작
        real = arm.read6()
        if real[0] is None:
            print('바닥 각도 읽기 실패, 다시 눌러 주세요:', real)
            return
        # 0도 근처 관절(팔꿈치 등)은 읽기가 자주 실패함 → 못 읽은 관절은 기본 자세 값으로 채움
        base = DEFAULT_POSES[st['pose_i']]
        st['cur'] = [base[j] if v is None else v for j, v in enumerate(real)]
    cur = list(st['cur'])
    if pose_i is not None:
        st['pose_i'] = pose_i
        cur = list(DEFAULT_POSES[pose_i][:5]) + [GRIP_OPEN]
        cur[0] = st['cur'][0]
    cur[0] += dbase
    if not st['torque']:
        arm.set_torque(True)
        st['torque'] = True
    deg = max(abs(a - b) for a, b in zip(cur, st['cur']))
    st['cur'] = arm.write6(cur, max(400, int(deg * 15)))
    print(f'바닥 {st["cur"][0]}도, {"멀리" if st["pose_i"] == 0 else "가까이"} 보기')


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
    st = {'cls': 'background', 'scene': 1, 'poses': load_poses(), 'torque': True,
          'cur': None, 'pose_i': 0, 'step_i': 1}      # cur: 직접 조작 때 마지막 명령 각도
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
                st['cur'] = None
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
                st['cur'] = None
                print('홈으로 이동')
            elif key == 'p':
                sweep(arm, cam, keys, rec, st)
                st['cur'] = None
            elif key == 'c':
                photo_sweep(arm, cam, keys, rec, st)
                st['cur'] = None
            elif key == 'k':
                real = arm.read6()
                cmd = st['cur'] or real
                pi = st['pose_i'] if st['cur'] else -1
                name = rec.photo(cam.fresh(), st['scene'], st['cls'], pi, cmd, real)
                print(f'사진 저장: {name}' if name else '사진 저장 실패 (카메라 프레임 없음)')
            elif key in ('j', 'l'):
                step = JOG_STEPS[st['step_i']]
                jog(arm, st, dbase=step if key == 'j' else -step)
            elif key in ('u', 'm'):
                jog(arm, st, pose_i=0 if key == 'u' else 1)
            elif key in ('[', ']'):
                st['step_i'] = max(0, min(len(JOG_STEPS) - 1, st['step_i'] + (1 if key == ']' else -1)))
                print(f'한 번에 {JOG_STEPS[st["step_i"]]}도씩 돌기')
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
        print(f'종료. 영상 {rec.count}개, 사진 {rec.photos}장 → {rec.dir}')


if __name__ == '__main__':
    main()
