---
name: wiki-query
description: 개인 위키와 원본을 검색해 질문에 답한다. /wiki-query 또는 /query로 호출한다.
---

현재 저장소 루트에 `2.Wiki/0.index/index.md`가 있으면 그곳을, 없으면 `${SESSION_INGEST_WIKI_ROOT:-$HOME/texts_wiki}`를 볼트 루트로 쓴다. 볼트의 `AGENTS.md`를 따른다.

결론과 출처를 함께 제시한다. 사용자 발언·외부 주장·AI 해석, 당시 판단·현재 확인을 구분하고 인용은 원문을 유지한다.

기본은 조회다. 새 지식을 보존할 때만 볼트의 `.agents/skills/wiki-ingest/SKILL.md`를 따른다.
