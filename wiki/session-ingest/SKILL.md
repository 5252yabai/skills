---
name: session-ingest
description: AI 대화 세션을 원본으로 보존하고 새 지식만 위키에 통합할 때 사용한다.
---

현재 저장소 루트에 `2.Wiki/0.index/index.md`가 있으면 그곳을, 없으면 `${SESSION_INGEST_WIKI_ROOT:-$HOME/texts_wiki}`를 볼트 루트로 쓴다. 볼트의 `AGENTS.md`를 따른다.

`.agents/wiki-writing.md`의 수집 기준을 적용한다. 명령만 있는 세션인지 원문으로 판단하고 원본 JSONL을 보존한다.

## 원본 저장

- 원본 JSONL과 실제 세션 메타데이터로 대상을 식별한다. 단순히 가장 최근 수정된 파일을 현재 세션으로 가정하지 않는다.
- `1.Raw/YYYY-MM/ai_session/`에 신규 Markdown 보관본을 먼저 저장한다. 같은 session ID와 종료 지점의 기존 보관본은 재사용한다. 기존 Raw는 수정하지 않는다.
- frontmatter는 `created`, `source: ai-session`, `session_id`, `ai_model`, `ai_effort`만 사용한다. 확인할 수 없는 모델·effort는 `unknown`으로 둔다.
- 사용자 발언·AI 응답·작업 결과와 타임스탬프를 원문대로 보존한다. 추출한 의사결정은 원문과 구분한다. 사용자 확인 응답은 그 결정 맥락과 함께 포함한다.
- `## 세션 내용` 아래 대화 본문은 내부 backtick보다 긴 하나의 text 펜스로 감싼다. 원문 문자열을 임의로 교정하지 않는다.
- 원본 JSONL이 없거나 일부만 확보됐다면 보관 범위를 명시하고 누락을 꾸며 쓰지 않는다.

## 위키 통합

볼트의 `.agents/skills/wiki-ingest/SKILL.md`를 따른다. 저장한 원본과 변경 페이지를 보고한다. 미수집·무변경이면 이유를 밝힌다.
