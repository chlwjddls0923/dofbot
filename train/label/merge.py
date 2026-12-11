#!/usr/bin/env python3
"""여러 번 돌린 검출 결과 합치기: 같은 사진의 dets 를 이어 붙임 (겹친 박스는 filter.py 가 정리).

  python merge.py out.json base.json extra1.json [extra2.json ...]
"""
import json, sys

out, base, *extras = sys.argv[1:]
d = json.load(open(base))
for p in extras:
    for fid, e in json.load(open(p)).items():
        if fid in d:
            d[fid]['dets'] = d[fid]['dets'] + e['dets']
        else:
            d[fid] = e
json.dump(d, open(out, 'w'), ensure_ascii=False, indent=1)
print('merged', len(d), 'frames from', 1 + len(extras), 'files')
