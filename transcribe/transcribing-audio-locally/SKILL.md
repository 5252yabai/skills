---
name: transcribing-audio-locally
description: Transcribe local audio files or Voice Memos on Apple Silicon, with optional speaker diarization. Use for 받아쓰기, 전사, or 화자 구분 unless the user specifies another provider. In a wiki vault, preserve transcript evidence and chain wiki-ingest.
---

## 로컬 음성 전사

기본 전사는 mlx-whisper large-v3-turbo, 화자 구분은 speakrs 0.8.0의 CoreML 모드로 실행한다. 오디오는 로컬에서 처리하며, 모델은 최초 사용 시 다운로드한다. 아래 명령의 작업 디렉터리는 **로드한 이 SKILL.md의 디렉터리**다. 설치 경로를 별도로 하드코딩하지 않는다.

## 실행 순서

1. **입력 확정** — 오디오 절대경로와 확인 가능한 녹음 날짜를 확보한다. 시작 작업 디렉터리와 상위 파이프라인의 저장 폴더를 기록한다. 파일이 지정되지 않았으면 Voice Memos 목록을 조회한다. 요청의 날짜·이름으로 한 파일을 확정할 수 없을 때 사용자에게 선택을 받는다.

   ```bash
   uv run --project scripts/clovanote python -m clovanote_upload --list
   ```

   녹음 경로: `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/<파일명>`.

2. **실행 환경 확인** — Apple Silicon에서 실행한다. 의존성 설치가 필요하거나 정규화가 실패하면 [설치와 입력 조건](scripts/README.md)을 읽는다.

3. **옵션 결정** — 지원 옵션·기본값은 CLI에서 조회한다.

   ```bash
   uv run --project scripts/transcribe python scripts/transcribe/transcribe.py --help
   ```

   - 단일 화자·전사만: `--no-diarize`. 다중 화자 회의·인터뷰: 기본 실행. 화자 구분만: `--diarize-only`.
   - 도메인 용어·참석자 힌트가 있으면 `--prompt`에 전달한다.
   - 모델 선택·교체를 검토할 때만 [모델 비교와 평가 기준](references/models.md)을 읽는다. 설치되지 않은 모델은 실행 옵션으로 가정하지 않는다.
   - 화자 구분은 정규화를 유지한다. 긴 녹음은 기본 로그를 사용한다.

4. **직렬 실행** — 메모리 사용을 제한하도록 오디오를 한 건씩 처리한다. 전사는 TXT와 JSON을 함께 저장한다. 기존 증거 파일과 구분되는 출력 경로를 사용한다.

   ```bash
   uv run --project scripts/transcribe python scripts/transcribe/transcribe.py "<오디오 절대경로>" -o "<전사.txt>" --json "<전사.json>"
   ```

   `--diarize-only`는 TXT에 화자 시간 구간을 저장한다.

5. **출력 검증** — 파일 생성과 내용·타임스탬프를 확인한다. 빈 결과·반복 문구·누락 의심 구간은 확인 필요로 남긴다. 전사를 수행했으면 JSON의 원본 전사와 TXT 본문을 대조한다.

   - 화자 출력의 `UNKNOWN`은 배정 근거 부족, `[겹침: ...]`과 JSON의 `overlap_speakers`는 동시 발화 추정이다. 이를 실명이나 단독 발화로 확정하지 않는다. 표시 해석·배정 간격 조정이 필요하면 [화자 배정과 검증](references/speaker-assignment.md)을 읽는다.
   - 실명 매핑은 라벨 내 여러 발화·호칭·역할을 교차 확인한다. 약어·조직명 오류가 의심되면 기존 확인 자료나 사용자 확인으로 검증한다. 교정은 원본과 구분한다.

6. **위키 보관** — 시작 작업 디렉터리에 `1.Raw/`와 `2.Wiki/`가 모두 있거나 상위 파이프라인이 vault 루트를 지정했으면 [위키 통합](references/wiki-integration.md)을 읽고 수행한다.

## 완료 조건

- 요청한 TXT·JSON이 실제로 존재하고, 전사 본문·타임스탬프·화자 표시를 확인했다. 화자 구분만 요청한 경우 TXT로 확인한다.
- 불확실한 전사·화자와 교정 여부를 구분했다.
- 위키 분기에서는 해당 vault의 보관·링크·index·로그 규칙을 충족했다.
- 출력 경로, 사용 모델·옵션, 확인이 필요한 구간을 간결하게 보고한다.
