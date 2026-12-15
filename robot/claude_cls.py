#!/usr/bin/env python3
"""
Task 2 (학습 안 한 물체): 물체 상자는 우리 YOLO 모델이 찾고, 종류(paper/vinyl/plastic)만 Claude API 에 물음 (12/13).
  - 사진에 목표 물체 상자를 초록색으로 그려 한 장 보내고 한 단어로 답을 받음
  - 12/13 속도 비교 (records/task_prep_20261213.md): API Opus 5.5 1회 중앙값 1.1s, Claude Code(claude -p) 5.5s
  - 키: 환경변수 ANTHROPIC_API_KEY, 없으면 ~/choi/.anthropic.env (권한 600, git 밖).
    ~/.bashrc 에 넣지 않음: 넣으면 파이의 Claude Code 가 구독 대신 이 키로 요금을 냄

  PY=~/choi/.venv-yolo11/bin/python
  $PY claude_cls.py 사진.jpg x1 y1 x2 y2        # 로봇 없이 한 장 분류
"""
import base64
import os
import sys
import time

import cv2

MODEL = 'claude-opus-5-5'
LABELS = ('paper', 'vinyl', 'plastic')
TIMEOUT_S = 6.0              # 한 번 기다리는 최대 시간. SDK 가 한 번 더 시도하므로 최악 약 12초 (12/13 실측 0.6~2.4초, 예전 15초)
KEY_FILE = os.path.expanduser('~/choi/.anthropic.env')
SYS = ("로봇 분리수거용 분류기. 사진의 초록 상자 안 물체 하나를 재질로 분류한다. "
       "답은 paper, vinyl, plastic 중 한 단어만 쓴다. "
       "paper: 종이, 구긴 종이, 종이팩(우유·주스팩), 종이컵, 종이상자. "
       "vinyl: 비닐봉지, 투명 비닐, 과자·라면 봉지, 필름 포장지. "
       "plastic: 페트병, 요구르트병, 플라스틱 컵·용기·뚜껑.")
ASK = "초록 상자 안 물체의 재질은?"
FALLBACK_MODELS = ('claude-opus-5-5', 'claude-sonnet-5-5')   # 서버 쪽 대체(거절 시 다른 모델이 답함)를 지원하는 모델


def load_key():
    """키를 환경변수에 올림 (출력하지 않음). 없으면 False."""
    if os.environ.get('ANTHROPIC_API_KEY'):
        return True
    if os.path.exists(KEY_FILE):
        with open(KEY_FILE) as f:
            for line in f:
                if line.startswith('ANTHROPIC_API_KEY='):
                    os.environ['ANTHROPIC_API_KEY'] = line.split('=', 1)[1].strip()
                    return True
    return False


def parse(text):
    t = (text or '').lower()
    pos = [(t.find(lab), lab) for lab in LABELS if lab in t]
    return min(pos)[1] if pos else None


class ClaudeClassifier:
    def __init__(self, model=MODEL):
        import anthropic
        if not load_key():
            raise SystemExit(f'Claude API 키가 없음: {KEY_FILE} 에 ANTHROPIC_API_KEY=... 를 넣어 주세요')
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(timeout=TIMEOUT_S, max_retries=1)
        self.model = model

    def _create(self, content, max_tokens):
        kw = dict(model=self.model, max_tokens=max_tokens, system=SYS, output_config={'effort': 'low'},
                  messages=[{'role': 'user', 'content': content}])
        if self.model in FALLBACK_MODELS:      # 안전 분류기가 드물게 거절하면 같은 요청을 다른 모델이 이어서 답함
            return self.client.beta.messages.create(betas=['server-side-fallback-2026-07-01'], fallbacks='default', **kw)
        return self.client.messages.create(**kw)

    def warmup(self):
        """첫 호출은 연결을 맺느라 1~3초 더 걸림 → 로봇 시작할 때 한 번 불러 둠. 실패해도 진행."""
        t = time.perf_counter()
        try:
            self._create([{'type': 'text', 'text': '준비 확인: paper 라고만 답해.'}], 64)
            return f'Claude API 준비됨 ({self.model}, {time.perf_counter() - t:.1f}s)'
        except self.anthropic.AuthenticationError:
            raise SystemExit('Claude API 키가 맞지 않음 (401)')
        except Exception as e:                 # 네트워크 등: 물체마다 다시 시도하고, 그래도 안 되면 YOLO 종류로 대신함
            return f'Claude API 준비 실패: {type(e).__name__} {e}'

    def __call__(self, img, box):
        """img 의 box(x1,y1,x2,y2) 물체 → (종류 또는 None, 정보 dict, 보낸 사진). 실패하면 종류 None."""
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        shot = img.copy()
        cv2.rectangle(shot, (x1, y1), (x2, y2), (0, 255, 0), 3)
        ok, jpg = cv2.imencode('.jpg', shot, [cv2.IMWRITE_JPEG_QUALITY, 90])
        content = [{'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                                                 'data': base64.standard_b64encode(jpg.tobytes()).decode()}},
                   {'type': 'text', 'text': ASK}]
        info = {'model': self.model}
        t = time.perf_counter()
        a = self.anthropic
        try:
            r = self._create(content, 1024)
            text = ''.join(b.text for b in r.content if b.type == 'text')
            info.update(text=text[:40], stop=r.stop_reason, served_by=r.model)
            label = None if r.stop_reason == 'refusal' else parse(text)
        except a.AuthenticationError:
            info['err'] = 'API 키가 맞지 않음 (401)'
            label = None
        except a.RateLimitError as e:
            info['err'] = f'속도 제한: {e.message}'
            label = None
        except a.APIStatusError as e:
            info['err'] = f'{e.status_code}: {e.message}'
            label = None
        except a.APIConnectionError as e:      # 시간 초과 포함
            info['err'] = f'연결 실패: {type(e).__name__}'
            label = None
        except Exception as e:                 # 그 밖의 오류(응답 형식 등)도 실행을 멈추지 않고 YOLO 종류로 대신하게
            info['err'] = f'{type(e).__name__}: {e}'[:120]
            label = None
        info['sec'] = round(time.perf_counter() - t, 2)
        return label, info, shot


if __name__ == '__main__':
    img = cv2.imread(sys.argv[1])
    box = [int(v) for v in sys.argv[2:6]] if len(sys.argv) >= 6 else [0, 0, img.shape[1], img.shape[0]]
    c = ClaudeClassifier()
    print(c.warmup())
    label, info, _ = c(img, box)
    print(label, info)
