---
name: text-visual-summary
description: Analyze and summarize any source text, then turn it into a single self-contained HTML report rich with charts, diagrams, and visual elements. Use when the user wants to "시각화해줘", "요약해서 html로", "분석해서 그래프로", "visualize this text", "make a visual report/dashboard", or hands over a transcript, meeting notes, document, article, or research and asks for a visual summary.
---

# Text → Visual HTML Summary

원문을 분석해 자체 완결 HTML 리포트 하나로 만든다. 우선순위는 **정확성 > 간결함 > 시각 효과**다. 항목 표현은 실제 재현 화면 캡처, 도식·차트 같은 시각 자료, 간결한 글 순으로 고른다. 구성, 시각화 종류, 라이브러리는 원문과 독자에 맞춰 직접 판단한다.

## 근거

HTML의 모든 수치·이름·인용·주장은 원문의 특정 대목으로 되짚을 수 있어야 한다.

- 원문 전체를 읽은 뒤에 요약한다.
- 차트는 원문에 실제 데이터가 있을 때 그린다. 수치가 없는 내용은 도식·비교·표로 표현한다. 판단을 점수로 옮긴 그림에는 측정값이 아니라는 표시를 붙인다.
- 중요한 수치와 발언은 원문 표현을 그대로 옮긴다. 상대 날짜("다음 주"), 불명확한 이름·약어는 확정할 근거가 있을 때만 바꾸고, 없으면 원문대로 두고 표시한다.
- 손실이 있는 원문(STT 전사, OCR)이면 리포트 상단에 한계를 밝힌다. 화자 라벨이 불확실하면 발언을 사람이 아니라 주제·결정에 귀속한다.
- 내용이 있는 섹션만 만든다.

## 디자인

요청받은 스타일이 없으면 `design-taste-frontend`를 로드해 이 원문과 독자에 맞춰 매번 새로 디자인한다. 이전에 만든 HTML의 CSS·레이아웃·색은 출발점으로 쓰지 않는다.

## 산출물

`.html` 파일 하나. CSS·JS는 인라인으로 넣고, 라이브러리는 CDN으로 불러도 된다.

## 완료 조건

- 주장·수치·인용·고유명사를 원문과 대조했다.
- 렌더된 화면을 직접 봤다. 모든 차트·도식이 그려졌고 넘침·잘림이 없다. 고친 뒤에는 다시 본다. `scripts/verify-render.sh <file.html> [out.png] [height]`가 CDN 차트가 그려질 시간을 확보한 전체 페이지 PNG(폭 1100)를 만든다.
- 파일을 열어 주고 경로와 정확도 한계를 보고했다.

추가 리뷰어 검토는 요청받았거나 풀리지 않는 특정 문제가 있을 때 쓴다.
