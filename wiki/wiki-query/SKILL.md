---
name: wiki-query
description: 개인 위키·원본을 조회해 질문에 답하거나 현재 작업에 관련된 과거 경험·결정·미결 사항을 찾는다. /wiki-query 또는 /query로 호출한다.
---

현재 저장소 루트에 `2.Wiki/0.index/index.md`가 있으면 그곳을, 없으면 `${SESSION_INGEST_WIKI_ROOT:-$HOME/texts_wiki}`를 볼트 루트로 쓴다. 볼트의 `AGENTS.md`를 따른다.

- 질문에 답할 때는 결론과 출처를 함께 제시한다. 사용자 발언·외부 주장·AI 해석, 당시 판단·현재 확인을 구분하고 인용은 원문을 유지한다.
- 작업에 참고할 맥락은 읽기 전용으로 조회한다. 필요하면 연결된 원본에서 당시 판단의 근거와 미결 사항을 확인하고, 현재 상황과의 차이를 원래 작업에 반영한다.

새 지식의 저장을 요청받으면 볼트의 `.agents/skills/wiki-ingest/SKILL.md`를 따른다.
