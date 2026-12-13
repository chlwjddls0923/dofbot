// 피지컬 AI Final Report: 예시(Final_Report_Team5_KOR.pdf)와 같은 구조·두 단 편집의 .docx 를 만든다.
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, AlignmentType, BorderStyle,
  ShadingType, ImageRun, Footer, PageNumber, SectionType, HeadingLevel, TabStopType, Tab, VerticalAlign,
} = require('docx');

const FONT = 'Nanum Myeongjo';
const BODY = 19;            // 9.5pt
const SMALL = 16;           // 8pt (표, 참고문헌)
const PAGE = { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1077, right: 1077 } };
const GAP = 340;
const COL = Math.floor((11906 - 1077 * 2 - GAP) / 2);     // 한 단의 폭 (DXA)
const FIG = path.join(__dirname, 'fig');

// "~x~" 는 아래 첨자, "^x^" 는 기울임
function rich(text, opt = {}) {
  const out = [];
  String(text).split(/(~[^~]+~|\^[^^]+\^)/).forEach((t) => {
    if (!t) return;
    if (t[0] === '~') out.push(new TextRun({ text: t.slice(1, -1), subScript: true, font: FONT, size: opt.size || BODY, bold: opt.bold }));
    else if (t[0] === '^') out.push(new TextRun({ text: t.slice(1, -1), italics: true, font: FONT, size: opt.size || BODY, bold: opt.bold }));
    else out.push(new TextRun({ text: t, font: FONT, size: opt.size || BODY, bold: opt.bold }));
  });
  return out;
}
const P = (text) => new Paragraph({ alignment: AlignmentType.BOTH, indent: { firstLine: 190 }, spacing: { after: 0, line: 276 }, children: rich(text) });
const H1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text, font: FONT, size: 22, bold: true })] });
const H2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text, font: FONT, size: BODY })] });
const GAPP = () => new Paragraph({ spacing: { after: 0, line: 120 }, children: [new TextRun({ text: '', size: 8 })] });

const line = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
function TABLE(n, caption, widths, header, rows, center = []) {
  const total = widths.reduce((a, b) => a + b, 0);
  const row = (cells, head) => new TableRow({
    tableHeader: head, cantSplit: true,
    children: cells.map((c, i) => new TableCell({
      width: { size: widths[i], type: WidthType.DXA },
      shading: head ? { type: ShadingType.CLEAR, fill: 'E6E6E6', color: 'auto' } : undefined,
      margins: { top: 25, bottom: 25, left: 55, right: 55 },
      verticalAlign: VerticalAlign.CENTER,
      children: [new Paragraph({ alignment: (head || center.includes(i)) ? AlignmentType.CENTER : AlignmentType.LEFT, spacing: { after: 0, line: 230 }, children: rich(c, { size: SMALL }) })],
    })),
  });
  return [
    new Paragraph({ spacing: { before: 120, after: 0, line: 240 }, keepNext: true, children: rich(`[Table ${n}]`, { size: 17 }) }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 30, line: 240 }, keepNext: true, children: rich(caption, { size: 17 }) }),
    new Table({
      width: { size: total, type: WidthType.DXA }, columnWidths: widths,
      borders: { top: line, bottom: line, left: line, right: line, insideHorizontal: line, insideVertical: line },
      rows: [row(header, true), ...rows.map((r) => row(r, false))],
    }),
    GAPP(),
  ];
}
function FIGURE(n, file, w, h, caption) {
  const ext = file.endsWith('.jpg') ? 'jpg' : 'png';
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 100, after: 40 }, keepNext: true, children: [new ImageRun({ type: ext, data: fs.readFileSync(path.join(FIG, file)), transformation: { width: w, height: h } })] }),
    new Paragraph({ alignment: AlignmentType.BOTH, spacing: { after: 80, line: 240 }, children: rich(`[Fig. ${n}] ${caption}`, { size: 17 }) }),
  ];
}
const EQ = (text, n) => new Paragraph({
  tabStops: [{ type: TabStopType.CENTER, position: Math.floor(COL / 2) }, { type: TabStopType.RIGHT, position: COL }],
  spacing: { before: 60, after: 60, line: 276 },
  children: [new TextRun({ children: [new Tab()], font: FONT, size: BODY }), ...rich(text), new TextRun({ children: [new Tab(), `(${n})`], font: FONT, size: BODY })],
});
const REFH = (text) => new Paragraph({ spacing: { before: 60, after: 0, line: 240 }, keepNext: true, children: rich(text, { size: SMALL }) });
const REF = (text) => new Paragraph({ alignment: AlignmentType.LEFT, indent: { left: 300, hanging: 300 }, spacing: { after: 0, line: 240 }, children: rich(text, { size: SMALL }) });

// ───────────────────────── 제목부 (한 단) ─────────────────────────
const head = [
  new Paragraph({ border: { top: { style: BorderStyle.DOUBLE, size: 6, color: '000000', space: 14 } }, alignment: AlignmentType.CENTER, spacing: { before: 0, after: 120 }, children: [new TextRun({ text: '피지컬 AI Final Report', font: FONT, size: 26, bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200, line: 320 }, children: [new TextRun({ text: '손목 카메라 하나로 찾고 분류하고 옮기는 DOFBOT 분리수거 로봇의 구현', font: FONT, size: 32, bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [new TextRun({ text: '(TEAM 번호) 최정인, 팀원 이름', font: FONT, size: 24, highlight: 'yellow' })] }),
];

// ───────────────────────── 본문 (두 단) ─────────────────────────
const b = [];
const add = (...x) => x.forEach((e) => (Array.isArray(e) ? b.push(...e) : b.push(e)));

// a. 프로젝트 개요
add(H1('a. 프로젝트 개요'), H2('a.1 과제 정의'));
add(P('본 프로젝트의 목표는 6축 로봇 팔 DOFBOT[11]이 작업판 위의 쓰레기를 스스로 찾아 종이, 비닐, 플라스틱으로 분류하고 종류별 수거 위치로 옮기는 프로그램을 Raspberry Pi 5[12]에서 실행하는 것이다. 센서는 손목에 달린 USB 카메라 한 대이다. 물체의 위치와 방향은 주어지지 않으며 겹치지 않게 무작위로 놓인다. 따라서 물체의 위치, 종류, 잡을 방향을 카메라 영상만으로 추정해야 한다. 과제 조건은 [Table 1]과 같다[13].'));
add(TABLE(1, '과제 조건', [1000, COL - 1000], ['항목', '내용'], [
  ['로봇', 'Yahboom DOFBOT 6축(서보 6개, 6번이 그리퍼), Raspberry Pi 5(4코어, 4 GB)'],
  ['센서', '손목 카메라 1대(640×480). 힘·전류 센서는 없고 서보 각도만 읽을 수 있음'],
  ['작업장', '우드락 판. 로봇 몸통에서 23 cm 떨어진 호 위에 5 cm 색종이 3장'],
  ['수거 위치', '파랑: 종이, 초록: 비닐, 빨강: 플라스틱'],
  ['물체', '종이, 비닐, 플라스틱. 겹치지 않게 무작위 위치와 방향'],
  ['실행 조건', '명령 한 줄로 시작, 실행 중 사람이 개입하지 않음'],
]));
add(H2('a.2 평가 방식'));
add(P('평가는 세 단계이다. Task 1-1은 학습한 물건을 종류별로 1개씩 3개 놓고 3분 안에 옮기는 것이고, Task 1-2는 종류별로 2개씩 6개를 6분 안에 옮기는 것이다. Task 2는 같은 구성을 학습하지 않은 물건(다른 팀의 물건)으로 수행한다. 물체를 잡아 종류에 맞는 색종이에 놓아야 성공이며, 외부 LLM을 사용하면 소폭 감점이 있다.'));
add(P('어느 단계에서나 물체 하나에 쓸 수 있는 시간은 평균 60초이다. 한 번 놓치면 15-20초를 잃으므로(d.3절), 첫 시도에 잡는 비율이 시간을 좌우한다.'));
add(H2('a.3 핵심 문제와 접근 전략'));
add(P('첫째 문제는 카메라가 하나이고 팔에 달려 있다는 점이다. 작업판 전체를 내려다보는 고정 카메라가 없으므로, 팔이 관찰 자세를 돌며 물체를 찾고, 찾은 물체를 화면 가운데에 맞춘 사진 한 장에서 거리, 방향, 폭을 계산하였다. 이를 위해 상자가 아닌 윤곽을 내는 인스턴스 분할 모델을 사용하고, 실측으로 맞춘 카메라 모델로 화소를 판 위 좌표로 바꾸었다.'));
add(P('둘째 문제는 힘 센서의 부재이다. 물체나 판에 닿았는지는 명령한 높이와 실제 관절각으로 계산한 높이의 차로, 물체를 쥐었는지는 그리퍼 각도가 변하는 속도로 판단하였다.'));
add(P('셋째 문제는 Task 2의 처음 보는 물건이다. 물체의 위치와 윤곽은 학습한 모델이 찾고, 종류는 LLM(Claude)이 판단하도록 역할을 나누었다.'));
add(P('넷째 문제는 Raspberry Pi의 계산 성능이다. CPU만으로 동작하도록 가장 작은 YOLO11n-seg[1]를 NCNN[4]으로 변환하였다.'));
add(H2('a.4 핵심 결과'));
add(P('본 프로젝트는 손목 카메라 한 대로 물체를 찾고, 윤곽에서 잡을 자리와 방향을 계산하여, 종류별 수거 위치로 옮긴다. 학습한 물건의 종류는 인식 모델이, 처음 보는 물건의 종류는 LLM이 판단하며, 그 밖의 계산은 모두 Raspberry Pi에서 실행된다.'));
add(P('핵심 결과는 네 가지이다. 첫째, 인식 모델은 검증 499장에서 mask mAP50-95 0.944이고, 조명과 잡음을 바꾼 33가지 변형에서 정답률 96.6%이다. 둘째, 학습한 물건 6개를 옮기는 연습(Task 1-2)에서 116초에 6개를 모두 첫 시도에 옮겼다. 셋째, 처음 보는 물건 8개로 한 연습(Task 2)에서 264초 동안 7개를 맞는 칸에 놓았고, 이때 Claude는 13번의 질문에 모두 맞게 답하였다. 넷째, Raspberry Pi에서 검출은 사진 한 장에 0.14초, 최대 상주 메모리는 419 MB이다. 세운 컵처럼 키가 큰 물체의 거리 계산과 로봇 몸통 앞의 보이지 않는 구역은 한계로 남는다.'));

// b. 사용한 데이터와 모델
add(H1('b. 사용한 데이터와 모델'), H2('b.1 수집 데이터'));
add(P('학습 데이터는 평가와 같은 우드락 판 위에서 로봇의 손목 카메라로 직접 촬영하였다. 팔이 정해 둔 관찰 자세를 순서대로 돌며 찍는 프로그램과, 영상을 찍은 뒤 프레임을 뽑는 방법을 함께 사용하였고, 물건의 배치와 방향을 바꿔 가며 여러 차례 촬영하였다. 형식은 YOLO segmentation이며, 640×480 사진마다 물체의 종류 번호와 정규화한 다각형 좌표를 적는다.'));
add(P('라벨링은 처음에 labelImg[7]로 직사각형 상자를 그렸다. 그러나 축에 맞춘 상자는 방향을 돌릴 수 없어, 비스듬히 놓인 물체의 모양과 방향을 담지 못하였다. 잡기 계획에는 물체의 긴 변 방향, 폭, 가운데가 필요하므로 X-AnyLabeling[8]의 Segment Anything 2.1 (Base)[3]로 물체의 윤곽(다각형)을 땄다. 손으로 다듬은 다각형 200장으로 첫 모델을 만들고, 이후 사진은 모델의 예측을 예비 라벨로 삼아 사람이 검수하고 고쳤다.'));
add(P('물건은 7종이다. 구긴 종이와 주스팩(종이), 투명 비닐과 과자 봉지(비닐), 요구르트병과 흰 컵(플라스틱), 초코파이 포장이다. 초코파이 포장은 Task 1의 물건이 아니어서 other라는 네 번째 종류로 두었고, 실행할 때는 비닐로 처리한다.'));
add(H2('b.2 추가 검증 데이터'));
add(P('학습 때와 다른 조건에서의 동작을 확인하기 위해 [Table 2]의 검증 데이터를 추가로 만들었다. 사진 변형 세트는 검증 사진에 색온도, 밝기, 잡음, 흐림 등 33가지 변형을 준 것으로, 평가장의 조명이 달라질 경우를 대비한다. 종류 판단 세트는 로봇 실행 중 저장한 사진 86장에 목표 물체의 상자를 그린 것으로, 처음 보는 물건 57장을 포함한다. Claude 라벨은 실행 중 저장한 물체 사진에 Claude의 답을 붙인 것이며 로컬 모델의 미세 조정을 위한 것이다. 본 보고서의 수치에는 사용하지 않았다.'));
add(TABLE(2, '사용한 데이터', [900, 1700, 1000, COL - 3600], ['데이터', '구성', '수량', '용도'], [
  ['학습 세트 (v5d)', '손목 카메라 촬영, 물건 7종, 다각형 라벨 4종류', 'train 2,919 / val 499 / test 373', '학습, 모델 선택, 최종 평가'],
  ['사진 변형', '검증 사진에 색온도, 밝기, 잡음, 흐림 등의 변형', '33가지', '조명 변화 시험'],
  ['종류 판단 세트', '실행 중 저장한 사진에 목표 물체의 상자 표시', '86장(처음 보는 물건 57)', '분류기 비교'],
  ['Claude 라벨', '실행 중 저장한 물체 사진과 Claude의 답', '372장', '로컬 모델 미세 조정(향후)'],
], [2]));
add(H2('b.3 모델'));
add(P('물체 인식 모델은 COCO[2]로 사전학습된 Ultralytics YOLO11n-seg[1]이며, 물체마다 상자와 윤곽을 함께 낸다. 층을 고정하지 않고 전체 가중치를 학습하였고, 분류 헤드는 4종류로 바꾸었다. 학습은 네 단계로 진행하였으며 각 단계는 앞 단계의 최고 가중치에서 시작하였다. (1) Segment Anything[3]으로 만든 윤곽으로 학습, (2) 손으로 그린 다각형 200장(val 33장 mask mAP50-95 0.972), (3) 수작업 199장과 검수한 예비 라벨 839장, (4) 최종 3,791장과 사진 변형 증강이다. 최종 단계의 설정은 [Table 3]과 같다.'));
add(TABLE(3, '최종 단계의 hyper-parameter', [1300, COL - 1300], ['항목', '값'], [
  ['입력 크기 / batch', '640 / 16'],
  ['epoch / patience', '150 / 50(최고 성능은 99 epoch)'],
  ['optimizer, 학습률', 'Ultralytics 기본 설정(optimizer=auto)'],
  ['기본 증강', 'hsv_h 0.015, hsv_s 0.5, hsv_v 0.6, 회전 10°, 이동 0.1, 크기 0.3, 좌우 뒤집기 0.5, mosaic 1.0(마지막 10 epoch은 끔)'],
  ['추가 증강[5]', '색온도 4500-15000 K, 밝기·대비, 감마, 잡음, 흐림, JPEG 압축, 그림자'],
  ['학습 장치 / 시간', 'DGX 서버 GPU 1개 / 77분'],
]));
add(P('Task 2의 종류 판단에는 Claude Opus 5.5를 Anthropic Messages API[9]로 Raspberry Pi에서 직접 호출하였다. 입력은 목표 물체에 초록 상자를 그린 사진 한 장과 시스템 프롬프트(세 종류의 정의와 예시, 한 단어로 답하라는 지시)이고, 출력은 paper, vinyl, plastic 중 하나이다. 호출당 입력은 약 630토큰이다. 평가 물건 사진 12장으로 비교하였을 때 Haiku 5.5, Sonnet 5.5, Opus 5.5 모두 12장을 맞혔고 응답 시간 중앙값은 0.69, 0.85, 1.10초였다. 응답 시간의 차이가 물체 하나에 쓸 수 있는 시간에 비해 작으므로 세 모델 중 가장 큰 Opus를 선택하였다.'));
add(P('외부 LLM을 대신할 수 있는지 확인하기 위해 로컬 시각 언어 모델 Qwen3-VL[10]을 DGX 서버(GPU 메모리 10 GB 할당)에 올려 같은 사진으로 비교하였다(d.2절). 정확도가 낮아 실행에는 쓰지 않았다.'));

// c. 구현
add(H1('c. 구현'), H2('c.1 전체 구조'));
add(FIGURE(1, 'fig1.png', 306, 155, '처리 단계와 실행 위치. 검출, 잡기 계획, 역기구학, 서보 제어는 Raspberry Pi의 CPU에서 수행하고, Task 2의 종류 판단만 외부 API를 호출한다.'));
add(P('[Fig. 1]은 처리 단계와 실행 위치이다. 팔이 작업판을 둘러보며 물체를 찾고, 가장 가까운 물체를 화면 가운데에 맞춘 뒤, 분류, 잡기 계획, 잡기, 확인, 놓기를 차례로 수행한다. 빈손이면 다시 찾고, 한 바퀴를 돌아도 잡을 물체가 없으면 기본 자세로 돌아가 끝낸다. 코드는 파이썬 16개 파일 약 5,600줄이다. 실행 순서는 run_wrist_task.py(549줄), 검출과 잡기 계획은 auto_grasp.py(1,692줄)와 box_plan.py(160줄), 접근과 닫기는 grasp.py(568줄), 역기구학은 arm_ik.py(158줄), LLM 호출은 claude_cls.py(117줄)가 맡는다. 영상 처리에는 OpenCV[6]를 사용하였다.'));
add(H2('c.2 카메라 모델과 좌표계'));
add(P('좌표계의 원점은 로봇의 회전축이고, 판 위의 점은 축에서의 거리와 1번 관절 각도로 나타낸다. 관찰 자세에서 카메라는 판 위 27.7 cm 높이에서 수직보다 41° 앞으로 기울어 내려다보며, 축에서 15.3-28.2 cm 구간이 화면에 들어온다. 거리 보정은 팔이 손끝을 판 가까이 내린 자리 7곳(15-27 cm)에 표시를 놓고, 관찰 자세에서 그 표시가 찍힌 화면의 줄을 재는 방법으로 하였다. 표시의 위치가 곧 팔이 실제로 가는 자리이므로 자 없이 화면 위치와 팔의 거리를 대응시킬 수 있다. 손목 관절 기준 카메라 위치, 광축의 기울기, 초점거리는 이 실측값에 맞추었고, 맞춘 모델과 실측값의 차이는 0.02 cm 이하이다. 화소의 시선 방향을 ^d^, 카메라 위치를 (^x^~c~, ^z^~c~), 판의 높이를 ^z^~p~라 하면 판 위의 점은 식 (1)로 구한다.'));
add(EQ('^t^ = (^z^~p~ − ^z^~c~) / ^d^~z~,  (^x^, ^s^) = (^x^~c~ + ^t·d^~x~, ^t·d^~s~)', 1));
add(P('이 계산은 판에 닿은 점에서만 정확하다. 카메라가 비스듬히 보므로 높이 ^h^인 점은 실제보다 식 (2)의 Δ만큼 먼 곳으로 계산된다([Fig. 2]). ^D^는 카메라 바로 아래에서 그 점까지의 수평 거리, ^H^는 카메라 높이이다.'));
add(EQ('Δ = ^D·h^ / (^H^ − ^h^)', 2));
add(FIGURE(2, 'fig2.png', 306, 148, '높이에 의한 거리 오차. 판에 닿은 로봇 쪽 가장자리는 거리가 정확하지만, 높이 h인 윗부분은 Δ만큼 먼 곳으로 계산된다.'));
add(P('예를 들어 카메라 바로 아래에서 20 cm 떨어진 높이 5.3 cm 물체의 윗부분은 4.7 cm 멀리 계산된다. 따라서 거리의 기준은 물체가 판에 닿은 로봇 쪽 가장자리로 삼았다.'));
add(H2('c.3 둘러보기와 가운데 맞추기'));
add(P('팔은 먼 줄과 가까운 줄의 두 관찰 자세에서 1번 관절을 45°-135° 범위로 돌려 14칸을 ㄹ 모양으로 본다. 찾은 물체 가운데 가장 가까운 것을 고르고, 화면에서 1번 관절 1°가 약 17화소인 관계로 관절을 돌려 물체를 화면 가운데에 맞춘다. 먼 줄에서 화면 아래로 잘린 물체는 가까운 줄에서 다시 본다. 색종이와 놓는 자리 주변에서 찾은 물체는 이미 옮긴 것이므로 대상에서 뺀다.'));
add(H2('c.4 잡기 계획'));
add(P('그리퍼의 최대 간격은 6.0 cm이다. 계획의 원칙은 물체의 짧은 쪽을 가로질러 닫고 긴 쪽의 가운데를 잡는 것이다. 먼저 윤곽 다각형의 변을 판 위 방향으로 바꾸고, 길이로 가중하여 가장 많은 방향을 긴 변 방향으로 정한다. 화면 테두리에 걸린 변은 물체의 변이 아니므로 뺀다. 닫는 방향은 긴 변의 직각이며, 닫는 방향이 화면 가로와 이루는 각을 θ라 하면 손목 각도는 식 (3)이다. 90이면 손가락이 좌우로, 0이면 앞뒤로 닫힌다.'));
add(EQ('wrist = (90 + θ) mod 180', 3));
add(P('긴 쪽은 보이는 부분의 가운데를, 짧은 쪽은 로봇 쪽 가장자리에서 반폭만큼 안쪽을 잡는다([Fig. 3]의 (a), (b)). 구긴 종이나 비닐처럼 길쭉하지 않은 물체는 윤곽 전체를 판 위 좌표로 바꾼 가운데를 잡고 손가락을 좌우로 닫는다. 좌우로 닫으면 거리 계산이 1-2 cm 틀려도 물체가 두 손가락 사이에 남기 때문이다. 세워 둔 요구르트병은 옆에서 목을 잡으며, 판 위 좌표로 잰 바닥 폭이 5.2 cm 이하일 때만 세운 병으로 본다.'));
add(FIGURE(3, 'fig3.jpg', 306, 252, '손목 카메라 화면 위의 잡기 계획. 초록 선은 윤곽, 빨간 점은 잡는 자리, 파란 점은 두 손가락이다. (c)는 세운 컵의 윗부분을 긴 물체로 계산해 먼 쪽을 잡은 경우이고, (d)는 로봇 쪽 가장자리 기준으로 고친 계획이다(e.2절).'));
add(H2('c.5 접근과 닿음 감지'));
add(P('거리 10-16 cm에서는 그리퍼를 수직으로 세워 내려가고, 그보다 먼 곳은 팔 길이가 모자라 그리퍼를 기울여 접근한다. 0.5 cm씩 내려가면서, 명령한 높이와 실제 관절각으로 계산한 높이의 차가 0.5 cm를 두 번 연속 넘으면 닿은 것으로 본다. 판의 높이는 빈 판에서 거리별로 미리 재었고, 그보다 0.5 cm 아래로는 명령하지 않는다.'));
add(H2('c.6 그리퍼 닫기와 손끝 높이 보정'));
add(P('이 그리퍼는 닫히면서 손끝이 아래로 내려온다. 손끝은 최대 3.6 cm 내려오는데, 간격이 6.0 cm에서 5.5 cm로 줄어드는 처음 구간에서 이미 2.3 cm가 내려온다. 종이와 비닐은 손끝이 판에 닿을 때까지 내려간 뒤, 닫는 동안 팔을 식 (4)의 높이로 올려 손끝 높이를 유지한다. ^d^(^g^)는 그리퍼 각도 ^g^에서 손끝이 내려온 양(실측 표), ^g^~0~는 벌린 각도이다.'));
add(EQ('^z^(^g^) = ^z^~0~ + ^d^(^g^) − ^d^(^g^~0~)', 4));
add(P('닫는 동안에는 0.04초마다 그리퍼 각도를 읽는다. 0.12초 동안 6° 미만으로 움직이면 물체에 걸린 것으로 보고, 명령을 걸린 각도보다 5-6° 큰 값으로 낮춘다. 서보가 단단한 물체를 계속 미는 소리와 부하가 이 방법으로 줄었다.'));
add(H2('c.7 잡힘 확인과 놓기'));
add(P('들어올린 뒤 그리퍼가 끝까지 닫히지 않았으면 잡은 것이다. 끝까지 닫혔으면 얇은 물체일 수 있으므로, 팔을 10° 돌려 찍은 사진에서 물체가 제자리에 남아 있는지로 판단한다. 놓을 때 비닐은 그리퍼에 붙어 떨어지지 않는 일이 있어, 활짝 벌린 뒤 손목을 ±25°로 두 번 흔든다.'));
add(H2('c.8 Task 2의 종류 판단'));
add(P('YOLO는 처음 보는 물건도 물체로 찾아내지만 종류는 자주 틀린다(d.2절). Task 2에서는 물체로 보는 확신도 기준을 0.4에서 0.25로 낮추고, 겹친 상자는 종류와 무관하게 하나만 남긴다. 종류는 YOLO 확신도가 0.93 이상이면 그대로 쓰고, 그보다 낮으면 Claude의 답을 쓴다.'));
add(H2('c.9 Raspberry Pi 배포와 속도'));
add(P('학습한 모델은 NCNN[4] 형식(480×640 입력, 파일 11.5 MB)으로 바꾸어 Raspberry Pi에 올렸다. 모델 추론은 사진 한 장에 PyTorch 0.8초에서 NCNN 0.11초로 줄었다. 둘러보기는 칸 사이의 이동 시간을 줄이고 같은 사진의 검출 결과를 다시 써서 한 바퀴 13초에서 9초가 되었다. Claude는 첫 호출이 3.6초로 느리므로 프로그램을 시작할 때 한 번 미리 호출한다.'));
add(H2('c.10 안전장치'));
add(P('모든 관절 명령은 관절별 범위 안으로 제한하고, 판의 높이보다 0.5 cm 넘게 아래로는 명령하지 않는다. 같은 자리에서 4번 연속 실패한 물체는 건너뛰어 한 물체에 시간을 다 쓰지 않게 하였다. Claude 호출이 6초 안에 끝나지 않거나 실패하면 YOLO의 종류로 진행한다. 다른 터미널의 정지 명령으로 약 1.3초 안에 팔을 멈출 수 있다.'));
add(H2('c.11 실행 환경과 재현 방법'));
add(P('Raspberry Pi의 가상 환경에 Python 3.11.2, Ultralytics 8.3.253, NCNN을 설치하였다. 실행 명령은 Task 1이 python run_wrist_task.py이고, Task 2는 같은 명령에 --task2를 붙인다. 장치마다 다른 값은 설정 파일로 분리하였다. 거리 보정표(calib_y_to_r.json), 판 높이(table_floor.json), 수거 위치(bins.json)이다.'));
add(P('코드는 저장소[14]에 있다. 수정 중 문제가 생기면 되돌릴 수 있도록 검증된 이전 버전을 별도 폴더와 브랜치로 유지하였다. API 키는 저장소 밖의 파일에서 읽는다.'));
add(H2('c.12 구현 검증'));
add(P('학습 서버와 Raspberry Pi의 추론 결과를 같은 사진으로 비교하여 상자 58개가 모두 일치함을 확인하였다. 잡기 계획은 모든 실행의 사진과 계획 값을 저장해 두고, 계산을 고칠 때마다 저장한 사진으로 다시 계산하여 바뀌는 계획을 확인하였다. 세운 컵에 대한 수정(e.2절)은 최근 6회 실행의 사진 37장으로 확인하였다.'));
add(P('팔을 움직이는 코드는 명령을 기록만 하는 가짜 팔로 먼저 시험하였다. 닫으면서 올라가는 동작에서 손끝 높이는 시작 높이의 −0.06 cm에서 +0.4 cm 사이에 머물렀다. 판의 높이와 그리퍼의 손끝 내려옴은 자로 직접 재어 표로 넣었다. 저장소와 실행 기록에 API 키가 남아 있지 않은지도 검사하였다.'));
add(H2('c.13 개발 과정'));
add(P('작업은 저장소에 커밋 174개로 기록하였다([Table 4], 12월 13일 저녁 기준). 코드 작성과 실행 기록 분석에는 AI 코딩 도구(Claude Code)를 사용하였다. 물건 배치와 로봇 시험, 관찰에 따른 설계 결정(짧은 쪽을 잡고 긴 쪽의 가운데를 잡는 원칙, 닫으면서 올라가는 동작, ㄹ 모양 둘러보기 등)은 팀이 수행하였다. 로봇 시험에서 나온 주요 실패와 해결은 [Table 5]와 같다.'));
add(TABLE(4, '개발 기록', [640, 500, COL - 1140], ['날짜', '커밋', '내용'], [
  ['12-05', '15', '팔 제어와 촬영 스크립트, 카메라 확인, 기본 잡기 동작'],
  ['12-06', '19', '학습 환경(DGX)과 평가 스크립트, 기울여 잡기, 시뮬레이션으로 관절 규약 확인'],
  ['12-07, 08', '8', '손목 카메라 사진의 자동 라벨과 검수 도구, 규칙 방식과 YOLO 비교, 손목 카메라만 쓰기로 결정'],
  ['12-11', '17', '수거 위치 실측, 조명·잡음 시험, 예비 라벨 전수 검사, 분할 모델 재학습'],
  ['12-12', '23', '평가 환경 영상 라벨링(3,791장), 4종류 체계, NCNN 시험'],
  ['12-13', '92', '증강 모델 선택과 배포, 판 높이와 거리 실측, 그리퍼 보정, Task 1·2 연습과 수정, 로컬 모델 비교'],
], [0, 1]));
add(TABLE(5, '주요 실패와 해결', [1250, 1650, COL - 2900], ['현상', '원인', '해결과 결과'], [
  ['노란 조명에서 정답률 60%', '학습 사진의 조명이 한 가지', '사진 변형 증강. 96.9%'],
  ['종이팩의 끝이나 모서리를 잡음', '화면에 잘린 윤곽의 끝을 짐작. 가까운 쪽 거리 표의 오차가 최대 3.3 cm', '실측 카메라 모델과 긴 변 방향 기준 계획. 종이팩 3개를 방향을 달리해 모두 첫 시도에 잡음'],
  ['납작한 물체 위에서 그리퍼가 닫힘', '닫히는 동안 손끝이 내려올 양(3.6 cm)을 미리 빼고 멈춤', '판까지 내려간 뒤 닫으면서 올라감(식 (4))'],
  ['물체가 하나 남았는데 끝없이 둘러봄', '색종이 가장자리의 물체가 보는 각도에 따라 놓인 것과 잡을 것으로 번갈아 판정됨', '판정 영역을 통일하고 4번 실패하면 건너뜀. 6개를 116초에 옮김'],
  ['뒤집어 세운 컵을 요구르트병으로 봄', '화면 폭으로 환산한 값이 실제보다 1.4-1.6배 큼', '판 위 좌표로 잰 바닥 폭 5.2 cm 이하만 병으로 봄'],
  ['비닐이 그리퍼에 붙어 떨어지지 않음', '얇고 가벼움', '활짝 벌리고 손목을 흔듦'],
  ['세운 컵을 5번 연속 놓침', '식 (2): 컵 윗부분이 4-6 cm 멀리 계산되어 앞뒤로 긴 물체로 보고 그 가운데를 잡음', '로봇 쪽 가장자리 기준 규칙을 저장 사진으로 확인(e.2절)'],
]));

// d. 실험 결과
add(H1('d. 실험 결과: 정확도, 처리 시간, 메모리 사용량'), H2('d.1 측정 환경과 방법'));
add(P('로봇 실행의 시간은 프로그램이 단계마다 기록한 값이고, 옮긴 결과는 기록과 사람이 본 것을 대조하였다. 검출과 계획의 시간은 저장한 사진 40장을 실제 프로그램의 함수에 넣어 측정하였다. 메모리는 getrusage로 읽은 최대 상주 메모리(peak RSS)이다. 측정 장치는 [Table 6]과 같다.'));
add(TABLE(6, '측정 장치', [1100, COL - 1100], ['항목', '내용'], [
  ['실행 장치', 'Raspberry Pi 5 Model B(4코어, 메모리 4 GB), Python 3.11.2, Ultralytics 8.3.253, NCNN'],
  ['학습 장치', 'DGX 서버 GPU 1개'],
  ['로컬 모델 비교', 'DGX 서버, GPU 메모리 10 GB 할당'],
  ['LLM', 'Claude Opus 5.5, Anthropic Messages API'],
]));
add(H2('d.2 정확도'));
add(P('[Table 7]은 인식 모델의 결과이다. 증강 없이 학습한 모델과 비교하면, 사진 변형 33가지의 합계 정답률이 82.0%에서 96.6%로 올랐고, 가장 어려운 변형에서는 28.7%에서 87.3%가 되었다. 증강의 효과는 조명이 달라질 때 가장 컸다.'));
add(TABLE(7, '인식 모델의 정확도', [2700, COL - 2700], ['지표', '값'], [
  ['val 499장 mAP50-95(box / mask)', '0.943 / 0.944'],
  ['test 373장, 물체 단위 정답(옮길 칸 기준)', '474 / 493(96.1%)'],
  ['변형 33가지 합계: 증강 없음 → 증강', '82.0% → 96.6%'],
  ['가장 어려운 변형: 증강 없음 → 증강', '28.7% → 87.3%'],
  ['노란 조명: 증강 없음 → 증강', '60.2% → 96.9%'],
  ['잡음: 증강 없음 → 증강', '71.8% → 96.9%'],
], [1]));
add(P('[Table 8]은 종류 판단의 비교이다. 종류 판단 세트 86장에 같은 초록 상자를 그려 같은 질문을 하였다. YOLO만으로는 72장이 맞았고 Claude는 83장이 맞았다. GPU 메모리 10 GB에 들어가는 로컬 모델은 YOLO와 비슷한 수준이었으며, 오답의 대부분은 광택이 있는 종이팩을 비닐로 본 것이었다.'));
add(TABLE(8, '종류 판단 비교(86장)', [1850, 850, 950, COL - 3650], ['분류기', '정답', '1회 시간', '메모리'], [
  ['YOLO11n-seg(본 모델)만', '72(83.7%)', '0.1 s', 'Pi CPU'],
  ['Claude Opus 5.5', '83(96.5%)', '1.19 s', '외부 API'],
  ['YOLO 0.93 이상 + Claude', '84(97.7%)', '44장만 호출', '-'],
  ['Qwen3-VL-4B', '72(83.7%)', '0.35 s', 'GPU 9.0 GB'],
  ['Qwen3-VL-4B, 4비트', '69(80.2%)', '0.48 s', 'GPU 4.4 GB'],
  ['Qwen3-VL-8B, 4비트', '63(73.3%)', '0.68 s', 'GPU 7.0 GB'],
  ['YOLO 0.93 이상 + Qwen3-VL-4B', '76(88.4%)', '44장만 호출', '-'],
], [1, 2, 3]));
add(P('[Table 9]는 로봇 실행 결과이다. 시도는 그리퍼를 닫은 횟수이고, 놓음은 물건을 칸에 놓은 횟수와 그중 맞는 칸의 수이다. 놓은 횟수가 물건 수보다 많은 것은 옮기다 떨어뜨린 물건을 다시 옮겼거나 실행 중에 물건을 다시 놓았기 때문이다. 학습한 물건 6개는 둘러보기를 고친 뒤 116초에 모두 첫 시도에 옮겼다. 처음 보는 물건은 Claude를 쓰지 않으면 놓은 10번 중 7번만 맞는 칸이었고, Claude를 쓰면 놓은 7번이 모두 맞는 칸이었다. 같은 실행에서 YOLO만으로 판단하였다면 14번의 시도 중 6번의 종류가 틀렸다.'));
add(TABLE(9, '로봇 실행 결과', [1700, 420, 560, 420, 760, COL - 3860], ['실행', '물건', '시간', '시도', '놓음(맞음/전체)', '남은 물건'], [
  ['Task 1-2 연습, 둘러보기 수정 전', '6', '355 s', '-', '-', '0'],
  ['Task 1-2 연습, 둘러보기 수정 후', '6', '116 s', '6', '6/6', '0'],
  ['Task 1-2 연습, 최신 코드(컵을 세워 둠)', '6', '276 s', '12', '6/6', '1(컵)'],
  ['처음 보는 종이팩(가로, 세로, 45°)', '3', '96 s', '3', '3/3', '0'],
  ['처음 보는 물건, YOLO만', '8', '393 s', '24', '7/10', '1(담배갑)'],
  ['처음 보는 물건, Claude 분류(Task 2)', '8', '264 s', '14', '7/7', '1(둥근 병)'],
], [1, 2, 3, 4, 5]));
add(H2('d.3 처리 시간'));
add(FIGURE(4, 'fig4.png', 306, 125, '물체 1개를 옮기는 시간의 구간별 구성. Task 1-2는 116초 실행, Task 2는 264초 실행에서 옮긴 물체의 평균이다.'));
add(P('[Fig. 4]와 [Table 10]은 구간별 시간이다. 물체 하나를 옮기는 15-20초 가운데 계산은 Task 1에서 1초 미만이고 나머지는 팔의 이동이다. Task 2는 Claude의 응답을 기다리는 시간(평균 1.5초)이 더해진다. 잡기 구간이 긴 것은 닫으면서 올라가는 동작이 들어간 최신 코드로 실행하였기 때문이며, 같은 코드로 한 Task 1-2 실행에서도 잡기는 8.0초였다. 한 번 놓치면 15초 이상을 잃으므로, 전체 시간은 계산 속도보다 첫 시도 성공률이 좌우한다.'));
add(TABLE(10, '구간별 처리 시간', [2450, COL - 2450], ['구간', '시간'], [
  ['검출 1장(추론과 윤곽 후처리, 40장)', '평균 0.145 s, 중앙값 0.138 s'],
  ['모델 추론만: PyTorch → NCNN', '0.8 s → 0.11 s'],
  ['잡기 계획 1회', '중앙값 0.014 s'],
  ['Claude 응답(Task 2 실행의 13회)', '평균 1.5 s(0.8-2.3 s)'],
  ['모델 적재와 첫 추론', '2.7 s'],
  ['둘러보기 한 바퀴(14칸)', '약 9 s'],
  ['물체 1개, Task 1-2', '15.2 s = 찾기 3.6 + 잡기 5.5 + 확인 1.1 + 놓기 5.0'],
  ['물체 1개, Task 2', '20.5 s = 찾기 3.6 + 분류와 계획 2.0 + 잡기 8.0 + 확인 1.0 + 놓기 5.8'],
]));
add(H2('d.4 메모리 사용량'));
add(P('최대 상주 메모리는 419 MB로 Raspberry Pi 메모리 4 GB의 약 10%이다([Table 11]). 측정에는 카메라와 서보 통신이 포함되지 않았다. 비교한 로컬 시각 언어 모델은 GPU 메모리 4.4-9.0 GB가 필요하여 Raspberry Pi에서는 실행할 수 없다.'));
add(TABLE(11, '메모리 사용량', [2700, COL - 2700], ['항목', '값'], [
  ['모델 파일(NCNN)', '11.5 MB'],
  ['프로그램 모듈을 불러온 직후', '60 MB'],
  ['모델 적재와 추론 중 최대 상주 메모리', '419 MB'],
  ['로컬 시각 언어 모델(비교)', 'GPU 4.4-9.0 GB'],
], [1]));
add(H2('d.5 제외한 방법'));
add(P('시험 결과 정확도가 낮거나 느리거나 잡기에 실패한 방법은 제외하였다([Table 12]). 공공 데이터(AI Hub 생활 폐기물 이미지[15])의 추가 학습은 촬영 조건이 손목 카메라의 근접 화면과 달라 시험하지 않았다. 처음 보는 물건에서 막힌 곳이 검출이 아니라 잡기였기 때문이기도 하다.'));
add(TABLE(12, '시험 후 제외한 방법', [2100, COL - 2100], ['방법', '측정 결과'], [
  ['더 큰 모델 YOLO11s-seg', 'Raspberry Pi에서 2.2배 느림'],
  ['90° 회전 사진을 추가한 학습', 'val 정답 309 → 311, 차이 없음'],
  ['증강 종류 추가(빛 얼룩, 과다 노출)', '기존 증강 모델과 동률'],
  ['Claude가 물체의 위치까지 찾기', '사람이 대화창을 지켜야 하여 명령 한 줄 실행에 못 씀'],
  ['Claude Code CLI로 호출', '3.63-5.52 s(API는 0.69-1.10 s)'],
  ['API fast mode', '1.00 s(기본 1.10 s), 출력이 짧아 이득 없음'],
  ['확신도 0.85 이상은 답을 기다리지 않고, 같은 자리는 답을 다시 씀', '비닐과 플라스틱을 종이 칸에 놓음'],
  ['화면에서 가장 좁은 폭으로 손목 방향 결정', '폭 5.3 cm 종이팩이 9-13 cm로 재짐'],
  ['물체 위에서도 닫으면서 올라가기', '넓은 물체 위에서 미끄러짐. 405 s에 7개'],
  ['Qwen3-VL-4B / 8B(4비트) / Qwen2.5-VL-3B', '86장 중 72 / 63 / 18(Claude 83)'],
  ['흰 비닐 추가 학습', '기존 모델이 10번 모두 비닐로 판단하여 불필요'],
]));

// e. 결론 및 개선 방안
add(H1('e. 결론 및 개선 방안'), H2('e.1 결론'));
add(P('본 프로젝트는 손목 카메라 한 대와 Raspberry Pi의 CPU만으로 쓰레기를 찾고, 분류하고, 옮기는 로봇을 구현하였다. 학습한 물건 6개는 116초에 옮겼고, 처음 보는 물건은 Claude의 분류로 옮긴 것 모두를 맞는 칸에 놓았다.'));
add(P('첫째, 윤곽이 필요하다. 손목 방향과 잡는 자리는 직사각형 상자로는 정할 수 없었고, 분할 모델의 윤곽을 판 위 좌표로 바꾸어야 계산할 수 있었다. 둘째, 처음 보는 물건에서는 검출과 분류를 나누는 것이 효과적이다. 작은 모델은 물체가 있다는 것은 찾지만 종류는 86장 중 72장만 맞혔고, LLM이 이를 83장으로 올렸다. 셋째, 시간과 성공을 좌우한 것은 인식이 아니라 잡기였다. 실패의 대부분은 거리와 높이의 계산에서 나왔고, 실측한 카메라 모델과 그리퍼 형상을 계산에 넣을 때마다 줄었다.'));
add(P('과제가 요구한 보고 항목은 [Table 13]과 같이 본 보고서에 대응한다.'));
add(TABLE(13, '과제의 보고 항목과 본 보고서의 대응', [1650, COL - 1650], ['보고 항목', '본 프로젝트의 대응'], [
  ['사전학습 모델', 'YOLO11n-seg, COCO 사전학습(b.3절)'],
  ['fine-tuning 부분과 방법', '전체 가중치, 분류 헤드 4종류, 네 단계 학습(b.3절)'],
  ['데이터 획득, 형식, 양', '손목 카메라로 직접 촬영, YOLO segmentation, 3,791장(b.1절, [Table 2])'],
  ['hyper-parameter', '[Table 3]'],
  ['사용한 LLM', 'Claude Opus 5.5(b.3절)'],
  ['LLM 사용 방법', '상자를 그린 사진으로 종류만 판단, YOLO 확신도 0.93 미만일 때 호출(c.8절)'],
  ['실패 현상, 원인, 해결', '[Table 5], [Table 12], e.2절'],
]));
add(H2('e.2 한계'));
add(P('키가 큰 물체는 거리 계산이 틀린다. 사진 한 장으로는 물체의 높이와 앞뒤 길이를 구별할 수 없어, 세운 컵을 앞뒤로 긴 물체로 계산하여 5번 연속 놓쳤다([Fig. 3]의 (c)). 플라스틱에 한해 로봇 쪽 가장자리에서 판 근처 폭의 절반만큼 안쪽을 잡는 규칙을 만들어 저장한 사진 37장으로 확인하였다. 컵을 놓친 8장은 잡는 자리가 0.7-3.4 cm 가까워졌고, 종이팩과 길쭉한 병을 잡았던 사진의 계획은 바뀌지 않았다. 컵을 잡았던 사진 3장 중 2장도 잡는 자리가 1.3-1.5 cm 가까워졌다. 이 규칙은 보고서 작성 시점에 로봇으로 시험하지 못하였으므로 효과는 확인되지 않았다. 세운 종이컵은 앞뒤로 누운 종이팩과 구별할 수 없어 같은 문제가 남는다.'));
add(P('보이지 않는 구역이 있다. 로봇 축에서 약 10 cm 안쪽은 카메라에 보이지 않고 팔도 닿지 않으며, 10-15 cm 구간은 지금의 관찰 자세에서 보이지 않는다. 그리퍼에도 한계가 있다. 폭이 6 cm에 가까운 둥근 병은 손가락이 옆을 눌러 굴러갔고, 22 cm보다 먼 곳의 비닐은 그리퍼를 30° 넘게 기울여야 하여 자주 놓쳤다.'));
add(P('분류 기준에도 반례가 있다. YOLO 확신도 0.93 이상이면 Claude에 묻지 않는데, 플라스틱 병을 종이 0.95로 본 사례가 한 번 있었다. Claude를 쓰려면 평가장에서 인터넷 연결이 필요하다. 또한 로봇 실행 수치는 실행 한두 번의 결과이며 반복 측정한 평균이 아니다.'));
add(H2('e.3 개선 방안'));
add(P('첫째, 높이를 직접 잰다. 팔을 앞으로 옮긴 두 번째 사진과의 시차로 물체의 높이를 구하면 식 (2)의 오차를 없앨 수 있다.'));
add(P('둘째, 가까운 관찰 자세를 추가하여 10-15 cm 구간을 본다. 셋째, Task 2에서는 확신도와 관계없이 항상 LLM에 묻는다. 처음 보는 물건은 14번 중 13번을 이미 물었으므로 늘어나는 시간은 작다.'));
add(P('넷째, 외부 LLM 없이 동작하도록 Claude의 답을 라벨로 삼아 로컬 모델을 미세 조정한다. 이를 위해 사진 372장에 Claude의 답을 모아 두었으나 학습은 하지 않았다. 다섯째, 처음 보는 물건의 사진을 학습 데이터에 추가하여 인식 모델 자체의 종류 판단을 높인다.'));

// f. References
add(H1('f. References'));
add(REFH('모델과 알고리즘'));
add(REF('[1] G. Jocher and J. Qiu, “Ultralytics YOLO11,” 2024, [Online], Available: https://github.com/ultralytics/ultralytics.'));
add(REF('[2] T.-Y. Lin, M. Maire, S. Belongie, J. Hays, P. Perona, D. Ramanan, P. Dollár, and C. L. Zitnick, “Microsoft COCO: Common Objects in Context,” European Conference on Computer Vision (ECCV), Zurich, Switzerland, pp. 740-755, Sep., 2014.'));
add(REF('[3] N. Ravi et al., “SAM 2: Segment Anything in Images and Videos,” arXiv preprint arXiv:2408.00714, 2024.'));
add(REFH('라이브러리와 도구'));
add(REF('[4] Tencent, “ncnn: A High-performance Neural Network Inference Framework Optimized for the Mobile Platform,” [Online], Available: https://github.com/Tencent/ncnn.'));
add(REF('[5] A. Buslaev, V. I. Iglovikov, E. Khvedchenya, A. Parinov, M. Druzhinin, and A. A. Kalinin, “Albumentations: Fast and Flexible Image Augmentations,” Information, vol. 11, no. 2, 125, 2020.'));
add(REF('[6] G. Bradski, “The OpenCV Library,” Dr. Dobb\'s Journal of Software Tools, 2000.'));
add(REF('[7] Tzutalin, “LabelImg,” [Online], Available: https://github.com/HumanSignal/labelImg.'));
add(REF('[8] CVHub, “X-AnyLabeling,” [Online], Available: https://github.com/CVHub520/X-AnyLabeling.'));
add(REFH('LLM'));
add(REF('[9] Anthropic, “Claude API Documentation: Messages API, Vision,” [Online], Available: https://docs.anthropic.com.'));
add(REF('[10] Qwen Team, Alibaba Cloud, “Qwen3-VL,” 모델 카드, [Online], Available: https://huggingface.co/Qwen.'));
add(REFH('하드웨어'));
add(REF('[11] Yahboom, “DOFBOT AI Vision Robotic Arm,” [Online], Available: https://www.yahboom.net/study/Dofbot-Pi.'));
add(REF('[12] Raspberry Pi Ltd., “Raspberry Pi 5,” [Online], Available: https://www.raspberrypi.com/products/raspberry-pi-5/.'));
add(REFH('과제 자료와 저장소'));
add(REF('[13] 피지컬 AI 수업 자료, 기말 프로젝트 과제 설명, 2026.'));
add(REF('[14] 본 팀의 프로젝트 저장소(비공개), https://github.com/chlwjddls0923/dofbot.'));
add(REFH('데이터'));
add(REF('[15] AI Hub, “생활 폐기물 이미지,” [Online], Available: https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn=140.'));

const footer = () => new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: SMALL })] })] });
const doc = new Document({
  creator: 'TEAM', title: '피지컬 AI Final Report',
  styles: {
    default: {
      document: { run: { font: FONT, size: BODY }, paragraph: { spacing: { line: 276 } } },
      heading1: { run: { font: FONT, size: 22, bold: true, color: '000000' }, paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 220, after: 110 }, keepNext: true } },
      heading2: { run: { font: FONT, size: BODY, bold: false, color: '000000' }, paragraph: { spacing: { before: 130, after: 20 }, keepNext: true } },
    },
  },
  sections: [
    { properties: { page: PAGE }, footers: { default: footer() }, children: head },
    { properties: { type: SectionType.CONTINUOUS, page: PAGE, column: { count: 2, space: GAP, equalWidth: true } }, footers: { default: footer() }, children: b },
  ],
});
Packer.toBuffer(doc).then((buf) => {
  const out = path.join(__dirname, 'final_report.docx');
  fs.writeFileSync(out, buf);
  console.log('written', out, buf.length, 'bytes, column width', COL);
});
