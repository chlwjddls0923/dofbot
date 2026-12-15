# 사용: python claude_fallback.py ROBOT_DIR — API 호출이 예상 밖 예외를 내도 (None, err, 사진) 을 돌려주는지
import sys, types
sys.path.insert(0, sys.argv[1])
import numpy as np
anthropic = types.ModuleType('anthropic')            # 가짜 SDK: 예외 종류만
for n in ('AuthenticationError', 'RateLimitError', 'APIStatusError', 'APIConnectionError'):
    setattr(anthropic, n, type(n, (Exception,), {}))
sys.modules['anthropic'] = anthropic
import claude_cls
c = object.__new__(claude_cls.ClaudeClassifier)
c.anthropic, c.model = anthropic, 'claude-opus-5-5'
img = np.zeros((480, 640, 3), np.uint8)
def boom(*a, **k): raise ValueError('응답 형식이 이상함')
c._create = boom
try:
    label, info, shot = c(img, (10, 10, 100, 100))
    print('결과:', label, info.get('err'), shot.shape)
except Exception as e:
    print('예외로 멈춤:', type(e).__name__, e)
def ok(*a, **k):
    return types.SimpleNamespace(content=[types.SimpleNamespace(type='text', text='plastic')], stop_reason='end_turn', model='claude-opus-5-5')
c._create = ok
print('정상 응답:', c(img, (10, 10, 100, 100))[0])
