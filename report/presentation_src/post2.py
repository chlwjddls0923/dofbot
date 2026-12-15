"""deck2.js 출력 후처리: 언어·문자 집합·테마 글꼴·차트 글꼴, 그래프 항목 형식, 도식 그룹 묶기.
  pip install lxml 뒤 python post2.py final_presentation_v2.raw.pptx 출력.pptx   (저장소에 올린 판: report/final_presentation_v2.pptx)"""
import re, sys, zipfile
from lxml import etree

SRC, DST = sys.argv[1], sys.argv[2]
FONT = '맑은 고딕'
NS = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main', 'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}
P, A = '{%s}' % NS['p'], '{%s}' % NS['a']
EA = f'<a:ea typeface="{FONT}" charset="129"/>'   # 129 = 한글(HANGUL_CHARSET)


def fix_text_xml(x):
    x = x.replace('lang="en-US"', 'lang="ko-KR"')
    x = re.sub(r'<a:ea typeface="%s"[^/]*/>' % FONT, EA, x)
    return x


def fix_theme(x):
    for tag in ('majorFont', 'minorFont'):
        def rep(m):
            blk = m.group(0)
            blk = re.sub(r'<a:latin typeface="[^"]*"', f'<a:latin typeface="{FONT}"', blk, count=1)
            blk = re.sub(r'<a:ea typeface="[^"]*"', f'<a:ea typeface="{FONT}"', blk, count=1)
            blk = re.sub(r'<a:cs typeface="[^"]*"', f'<a:cs typeface="{FONT}"', blk, count=1)
            return blk
        x = re.sub(r'<a:%s>.*?</a:%s>' % (tag, tag), rep, x, flags=re.S)
    return x


def fix_chart(x):
    x = x.replace('lang="en-US"', 'lang="ko-KR"')
    x = re.sub(r'<c:multiLvlStrRef>\s*<c:f>([^<]*)</c:f>\s*<c:multiLvlStrCache>\s*(<c:ptCount val="\d+"/>)\s*<c:lvl>([\s\S]*?)</c:lvl>\s*</c:multiLvlStrCache>\s*</c:multiLvlStrRef>',
               r'<c:strRef><c:f>\1</c:f><c:strCache>\2\3</c:strCache></c:strRef>', x)
    trip = f'<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}" charset="129"/><a:cs typeface="{FONT}"/>'
    x = re.sub(r'<a:defRPr([^>]*)/>', lambda m: f'<a:defRPr{m.group(1)}>{trip}</a:defRPr>', x)

    def fill(m):
        blk = m.group(0)
        blk = re.sub(r'<a:latin typeface="[^"]*"[^/]*/>', '', blk)
        blk = re.sub(r'<a:ea typeface="[^"]*"[^/]*/>', '', blk)
        blk = re.sub(r'<a:cs typeface="[^"]*"[^/]*/>', '', blk)
        return blk.replace('</a:defRPr>', trip + '</a:defRPr>')
    x = re.sub(r'<a:defRPr[^>]*>.*?</a:defRPr>', fill, x, flags=re.S)
    return x


def group_shapes(xml):
    root = etree.fromstring(xml)
    tree = root.find('.//p:cSld/p:spTree', NS)
    ids = [int(e.get('id')) for e in root.iter(P + 'cNvPr') if e.get('id', '').isdigit()]
    nid = max(ids + [1]) + 1
    groups = {}
    for ch in list(tree):
        nv = ch.find('./*/p:cNvPr', NS)
        if nv is None:
            continue
        m = re.match(r'^(G\d+):', nv.get('name', ''))
        if m:
            groups.setdefault(m.group(1), []).append(ch)
    for gname, kids in groups.items():
        xs, ys, xe, ye = [], [], [], []
        for k in kids:
            xf = k.find('.//a:xfrm', NS)
            off, ext = xf.find('a:off', NS), xf.find('a:ext', NS)
            x0, y0, cx, cy = int(off.get('x')), int(off.get('y')), int(ext.get('cx')), int(ext.get('cy'))
            xs.append(x0); ys.append(y0); xe.append(x0 + cx); ye.append(y0 + cy)
        bx, by, bw, bh = min(xs), min(ys), max(xe) - min(xs), max(ye) - min(ys)
        g = etree.Element(P + 'grpSp')
        nvg = etree.SubElement(g, P + 'nvGrpSpPr')
        etree.SubElement(nvg, P + 'cNvPr', id=str(nid), name=f'그룹 {gname[1:]}'); nid += 1
        etree.SubElement(nvg, P + 'cNvGrpSpPr'); etree.SubElement(nvg, P + 'nvPr')
        gp = etree.SubElement(g, P + 'grpSpPr')
        xf = etree.SubElement(gp, A + 'xfrm')
        etree.SubElement(xf, A + 'off', x=str(bx), y=str(by)); etree.SubElement(xf, A + 'ext', cx=str(bw), cy=str(bh))
        etree.SubElement(xf, A + 'chOff', x=str(bx), y=str(by)); etree.SubElement(xf, A + 'chExt', cx=str(bw), cy=str(bh))
        idx = list(tree).index(kids[0])
        tree.insert(idx, g)
        for k in kids:
            tree.remove(k)
            g.append(k)
    return etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True), len(groups)


zin = zipfile.ZipFile(SRC)
zout = zipfile.ZipFile(DST, 'w', zipfile.ZIP_DEFLATED)
ng = 0
for item in zin.infolist():
    if item.filename.endswith('/'):
        continue
    data = zin.read(item.filename)
    fn = item.filename
    if fn.endswith('.xml') and (fn.startswith('ppt/slides/slide') or fn.startswith('ppt/slideLayouts/') or fn.startswith('ppt/slideMasters/') or fn.startswith('ppt/notesSlides/') or fn.startswith('ppt/notesMasters/')):
        x = fix_text_xml(data.decode('utf-8'))
        if fn.startswith('ppt/slides/slide'):
            b, k = group_shapes(x.encode('utf-8'))
            ng += k
            data = b
        else:
            data = x.encode('utf-8')
    elif fn.startswith('ppt/theme/') and fn.endswith('.xml'):
        data = fix_theme(data.decode('utf-8')).encode('utf-8')
    elif re.match(r'ppt/charts/chart\d+\.xml$', fn):
        data = fix_chart(data.decode('utf-8')).encode('utf-8')
    zout.writestr(item, data)
zout.close()
print('groups', ng)
