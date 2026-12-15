"""보고서용: 종류 판단 세트 86장을 Haiku 5.5 · Sonnet 5.5 로도 (Opus 는 이미 있음). 결과는 따로 저장, meta.json 은 안 바꿈."""
import json, sys, time, cv2
from claude_cls import ClaudeClassifier
D = '/tmp/rbtest/evalset/'
meta = json.load(open(D + 'meta.json'))
out = {}
for model in sys.argv[1:]:
    c = ClaudeClassifier(model=model)
    print(c.warmup(), flush=True)
    res = []
    for m in meta:
        label, info, _ = c(cv2.imread(D + m['id'] + '.jpg'), m['box'])
        res.append(dict(id=m['id'], truth=m['truth'], group=m['group'], label=label, sec=info.get('sec'), err=info.get('err')))
    ok = sum(r['label'] == r['truth'] for r in res)
    un = [r for r in res if r['group'] == '처음 보는 물건']
    secs = sorted(r['sec'] for r in res if r['sec'])
    print('%s: %d/%d (처음 보는 물건 %d/%d), 중앙값 %.2fs, 실패 %d' % (model, ok, len(res), sum(r['label'] == r['truth'] for r in un), len(un), secs[len(secs) // 2], sum(r['label'] is None for r in res)), flush=True)
    out[model] = res
    json.dump(out, open('/tmp/rbtest/evalset_models.json', 'w'), ensure_ascii=False, indent=1)
print('MODELS_DONE', flush=True)
