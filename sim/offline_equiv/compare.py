"""out/A 와 out/B 의 시나리오별 기록 비교: 서보 명령·읽기·sleep·카메라·Claude·놓기 순서가 같은가 + result.json 차이 요약."""
import json, sys, os, glob
A, B = sys.argv[1], sys.argv[2]
E = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
IGN_RES = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else set()
allsame = True


def strip(o, path=''):
    if isinstance(o, dict):
        return {k: strip(v, path + '.' + k) for k, v in o.items() if k not in IGN_RES and k not in ('start', 'end', 'model')}
    if isinstance(o, list):
        return [strip(v, path) for v in o]
    return o


def diff(a, b, path='', out=None, lim=8):
    if out is None:
        out = []
    if len(out) >= lim:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f'{path}.{k}: {"없음" if k not in a else repr(a[k])[:60]} → {"없음" if k not in b else repr(b[k])[:60]}')
            else:
                diff(a[k], b[k], f'{path}.{k}', out, lim)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, f'{path}[{i}]', out, lim)
    elif a != b:
        out.append(f'{path}: {repr(a)[:80]} → {repr(b)[:80]}')
    return out


for fa in sorted(glob.glob(f'{E}/{A}/*.json')):
    s = os.path.basename(fa)[:-5]
    fb = f'{E}/{B}/{s}.json'
    if not os.path.exists(fb):
        print(f'{s}: {B} 없음'); allsame = False; continue
    a, b = json.load(open(fa)), json.load(open(fb))
    ta, tb = a['trace'], b['trace']
    same = ta == tb and a['err'] == b['err']
    if not same:
        allsame = False
        i = next((k for k, (x, y) in enumerate(zip(ta, tb)) if x != y), min(len(ta), len(tb)))
        print(f'{s}: 기록 다름 (길이 {len(ta)} vs {len(tb)}, 처음 다른 곳 {i}: {ta[i:i+2] if i < len(ta) else None} vs {tb[i:i+2] if i < len(tb) else None})')
        print('   err:', (a['err'] or '')[:300], '|', (b['err'] or '')[:300])
    rd = diff(strip(a['result']), strip(b['result']))
    print(f"{s}: 기록 {'같음' if same else '다름'} ({len(ta)}개), result.json 차이 {len(rd)}" + (''.join('\n     ' + x for x in rd) if rd else ''))
print('전체: ' + ('모두 같음' if allsame else '다른 시나리오 있음'))
