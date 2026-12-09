## 설치와 입력 조건

명령은 `SKILL.md`가 있는 스킬 루트에서 실행한다. Apple Silicon Mac, [uv](https://docs.astral.sh/uv/), ffmpeg가 필요하다.

### 전사 환경

```bash
uv sync --project scripts/transcribe --locked
```

전사 의존성은 `transcribe/pyproject.toml`, 재현 설치 버전은 `transcribe/uv.lock`을 기준으로 한다.

### 화자 구분

위 `uv sync`가 Apple Silicon용 `speakrs==0.8.0` 패키지도 설치한다. 기본 실행은 Python API의 CoreML 모드를 사용한다. 기존 TSV 실행 파일을 직접 지정하려면 `SPEAKRS_BIN`에 해당 경로를 설정한다.

speakrs는 community-1 계열의 segmentation·embedding·PLDA/VBx 파이프라인이다. 현재 래퍼가 공개하는 옵션은 `transcribe.py --help`를 따른다. 라이브러리의 조절 기능과 래퍼의 CLI 옵션은 구분한다.

공개 모델 다운로드에는 HF 토큰이 필요 없다. 최초 실행의 모델 다운로드·CoreML 컴파일 시간은 재실행 시간과 구분한다. 하드웨어·오디오·캐시 상태가 다른 속도 수치를 일반화하지 않는다. [speakrs 공식 구조와 벤치마크](https://github.com/avencera/speakrs)

### 오디오 정규화

기본 실행은 ffmpeg로 mono/16kHz/16-bit PCM WAV를 만들고, 전사와 화자 구분에 같은 파일을 사용한다. 화자 구분 입력은 이 형식을 충족해야 한다. 정규화 실패·ffmpeg 부재 경고가 나오면 입력 형식과 설치 상태를 확인한 뒤 다시 실행한다.

### Voice Memos 목록 조회

```bash
uv sync --project scripts/clovanote --locked
uv run --project scripts/clovanote python -m clovanote_upload --list
```

`clovanote/`는 목록 조회 보조 도구다. 사용자가 별도 제공자를 지정한 경우에는 해당 제공자의 워크플로를 따른다.

### 테스트

```bash
uv run --project scripts/transcribe --locked pytest scripts/transcribe/tests
```

실행 순서와 옵션 선택은 [스킬 본문](../SKILL.md)을 따른다.
