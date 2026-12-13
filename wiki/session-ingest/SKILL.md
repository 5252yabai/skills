---
name: session-ingest
description: "AI 대화 세션을 원본으로 보존하고 새 지식만 위키에 통합한다. '/session-ingest', '세션 위키에 반영해줘', '이 대화 위키로 정리해줘' 요청에 사용한다."
---

# Session Ingest

현재 저장소 루트에 `2.Wiki/0.index/index.md`가 있으면 그곳을 쓴다. 다른 프로젝트에서는 `${SESSION_INGEST_WIKI_ROOT:-$HOME/texts_wiki}`를 쓴다. 루트의 `AGENTS.md`와 인덱스를 확인하고 이후 경로는 그 루트 기준으로 해석한다.

## 1. 수집 여부

`/clear`·인자 없는 `/reload-skills`와 안내문만 있으면 새 Raw 저장·Wiki 처리를 생략한다. 원래 JSONL은 보존한다. 파일명이나 local-command 표지만으로 제외하지 않는다. 실제 대화·도구 실행·모델/effort 변경이 섞였으면 정상 수집한다.

## 2. 원본 저장

- 원본 JSONL과 실제 세션 메타데이터로 대상을 식별한다. 단순히 가장 최근 수정된 파일을 현재 세션으로 가정하지 않는다.
- `1.Raw/YYYY-MM/ai_session/`에 신규 Markdown 보관본을 먼저 저장한다. 같은 session ID와 종료 지점의 기존 보관본은 재사용한다. 기존 Raw는 수정하지 않는다.
- frontmatter는 `created`, `source: ai-session`, `session_id`, `ai_model`, `ai_effort`만 사용한다. 확인할 수 없는 모델·effort는 `unknown`으로 둔다.
- 사용자 발언·AI 응답·작업 결과와 타임스탬프를 원문대로 보존한다. 추출한 의사결정은 원문과 구분한다. 사용자 확인 응답은 그 결정 맥락과 함께 포함한다.
- `## 세션 내용` 아래 대화 본문은 내부 backtick보다 긴 하나의 text 펜스로 감싼다. 원문 문자열을 임의로 교정하지 않는다.
- 원본 JSONL이 없거나 일부만 확보됐다면 보관 범위를 명시하고 누락을 꾸며 쓰지 않는다.

## 3. 위키 통합

`.agents/skills/wiki-ingest/SKILL.md`의 절차를 따른다.
대상·질문·날짜로 기존 문서를 먼저 찾고, 새 결정·경험·재사용할 설명·중요한 정정이 있을 때만 갱신한다. 없으면 `NO_CHANGE`와 이유 한 줄로 종료하고 Wiki·index·log는 변경하지 않는다.
문서 위치는 `AGENTS.md` 저장 규칙대로 다루는 대상의 폴더다. 이름이나 참조 원본 수를 이유로 새 문서를 만들지 않는다.

## 4. 결과

저장한 원본과 실제 변경 페이지만 보고한다. 미수집·위키 무변경이면 이유만 밝힌다.
