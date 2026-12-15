"""프롬프트 B 검사 2: python-pptx 와 XML 로 형식 집계.
  pip install python-pptx 뒤 python audit2.py 발표자료.pptx   (결과 예: audit_v2.txt)"""
import re, sys, zipfile, collections
from pptx import Presentation
from pptx.util import Emu

path = sys.argv[1]
prs = Presentation(path)
z = zipfile.ZipFile(path)
out = []
out.append(f'쪽 수: {len(prs.slides)}, 크기: {Emu(prs.slide_width).inches:.3f} × {Emu(prs.slide_height).inches:.3f} in')

fonts = collections.Counter(); langs = collections.Counter(); charsets = collections.Counter()
for n in z.namelist():
    if re.match(r'ppt/(slides/slide|charts/chart|slideLayouts/|slideMasters/)', n) and n.endswith('.xml'):
        x = z.read(n).decode('utf-8')
        for tag in ('latin', 'ea', 'cs'):
            for f in re.findall(r'<a:%s typeface="([^"]*)"' % tag, x):
                fonts[(tag, f)] += 1
        for l in re.findall(r'lang="([^"]+)"', x):
            langs[l] += 1
        for c in re.findall(r'<a:ea typeface="[^"]*"[^>]*charset="(-?\d+)"', x):
            charsets[c] += 1
out.append('글꼴(latin/ea/cs, 슬라이드·레이아웃·마스터·차트): ' + ', '.join(f'{t}:{f or "(빈 값)"}={c}' for (t, f), c in sorted(fonts.items())))
out.append('lang: ' + ', '.join(f'{k}={v}' for k, v in langs.items()) + ' / ea charset: ' + ', '.join(f'{k}={v}' for k, v in charsets.items()))
th = z.read('ppt/theme/theme1.xml').decode('utf-8')
for tag in ('majorFont', 'minorFont'):
    blk = re.search(r'<a:%s>.*?</a:%s>' % (tag, tag), th, re.S).group(0)
    # f-string 식 안에 역슬래시를 넣으면 Python 3.11 이하(파이 3.11.2)에서 문법 오류 → 먼저 꺼내 둠
    la, ea, cs = (re.search(r'<a:%s typeface="([^"]*)"' % t, blk).group(1) for t in ('latin', 'ea', 'cs'))
    out.append(f'테마 {tag}: latin={la!r}, ea={ea!r}, cs={cs!r}')

small, small_list = 0, []
ph_left, curly, outside = [], [], []
CAPRE = re.compile(r'^(그림|표) \d+\.|^\[\d+\]|^피지컬 AI Final|^\(?[a-d]\)|^공지:|^참고문헌|^데이터 획득|^코드:|^파이 배포|^같은 종류|^종류 판단 세트|^손목 위치|^k: |^상태:|^LLM: |^둘러보기 한 바퀴|^상단 카메라|^\d+$')
for si, s in enumerate(prs.slides, 1):
    top = list(s.shapes)
    for sh in s.shapes:
        if sh.left is not None and (sh.left < 0 or sh.top < 0 or sh.left + sh.width > prs.slide_width + 10 or sh.top + sh.height > prs.slide_height + 10):
            outside.append((si, sh.name))
        frames = []
        if sh.has_text_frame:
            frames.append(('text', sh.text_frame))
        if sh.shape_type == 6:  # group
            for c in sh.shapes:
                if c.has_text_frame:
                    frames.append(('group', c.text_frame))
        if sh.has_table:
            for r in sh.table.rows:
                for c in r.cells:
                    frames.append(('table', c.text_frame))
        for kind, tf in frames:
            for p in tf.paragraphs:
                t = ''.join(r.text for r in p.runs).strip()
                if not t:
                    continue
                if re.search(r'조 번호|조원 이름|확인 필요\]|TEAM', t):
                    ph_left.append((si, t[:40]))
                if re.search('[“”‘’]', t):
                    curly.append((si, t[:40]))
                sizes = [r.font.size.pt for r in p.runs if r.font.size is not None]
                if not sizes:
                    continue
                mn = min(sizes)
                if kind == 'group':
                    if mn < 10:
                        small += 1; small_list.append((si, '도식', mn, t[:50]))
                    continue
                limit = 12 if kind == 'table' else 14
                if (kind == 'table' and mn < 12) or (kind != 'table' and mn < limit and not CAPRE.search(t)):
                    small += 1; small_list.append((si, kind, mn, t[:50]))
    out.append(f'{si}쪽: 최상위 도형 {len(top)}개')
out.append(f'기준 미만 문단(본문 14pt, 표 12pt, 도식 라벨 10pt, 캡션·출처·참고문헌 10pt 제외): {small}')
for x in small_list[:40]:
    out.append(f'  - {x}')
out.append(f'자리표시자 문구 잔존: {ph_left}')
out.append(f'둥근 따옴표: {curly}')
out.append(f'쪽 밖으로 나간 도형: {outside}')
notes = sum(1 for s in prs.slides if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())
out.append(f'발표자 노트가 있는 쪽: {notes}/{len(prs.slides)}')
print('\n'.join(out))
