## 모델 선택과 교체 검토

현재 실행 가능한 모델과 기본값은 `scripts/transcribe/transcribe.py --help`를 기준으로 한다. 기본 모델은 large-v3-turbo다. 기존 모델은 `--model large-v3`로 선택한다. 아래 조사 후보는 현재 래퍼에 구현된 선택지가 아니다.

## 조사 후보 — 2026-09-08 확인

| 후보 | 검토 이유 | 통합 시 확인할 점 |
| --- | --- | --- |
| [Qwen3-ASR + ForcedAligner](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | 한국어 전사와 단어 시간 정렬. [MLX 구현](https://github.com/Blaizzy/mlx-audio/blob/main/mlx_audio/stt/models/qwen3_asr/README.md) | ASR·aligner를 별도로 실행하고 현재 단어 출력 형식에 맞춘다. aligner의 입력 길이 제한과 청크 시간 복원을 확인한다. |
| [Cohere Transcribe](https://huggingface.co/CohereLabs/cohere-transcribe-03-2026) | 한국어 지원. [MLX 구현](https://github.com/Blaizzy/mlx-audio/blob/main/mlx_audio/stt/models/cohere_asr/README.md) | 청크 단위 출력에 단어 시간 정렬을 추가해야 한다. 영어 벤치마크를 한국어 우위로 해석하지 않는다. |
| [MOSS-Transcribe-Diarize](https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize) | 전사·화자·타임스탬프 통합형 | 제공자 발표 성능과 한국어 회의·Mac 실측을 구분한다. |
| [VibeVoice-ASR-Streaming](https://huggingface.co/microsoft/VibeVoice-ASR-Streaming-1.5B) | 한국어 실시간 전사·화자 구분·전문용어 힌트 | [MLX 스트리밍 출력](https://github.com/Blaizzy/mlx-audio/blob/main/mlx_audio/stt/models/vibevoice_asr/README.md)은 화자·본문 중심이므로 타임스탬프를 별도로 검토한다. |

현재 speakrs는 community-1 계열의 PLDA/VBx 구현이다. [pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1)로 교체하는 것만으로 큰 정확도 향상을 가정하지 않는다. Precision-2의 일반 사용 경로는 클라우드이므로 로컬 처리 요구와 구분한다. [Sortformer v2.1](https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2.1)은 최대 4명 제한을 확인한다.

이 표는 조사 시점의 후보 목록이다. 실제 교체 시에는 모델 카드·런타임 지원·라이선스를 다시 확인한다.

## 교체 판단 기준

같은 한국어 회의의 원음과 사람이 확인한 정답으로 다음을 비교한다.

- 문자 오류율(CER), 약어·이름·전문용어 오류.
- 화자 배정을 포함한 문자 오류율(cpCER), 화자 시간 구간 오류율(DER). 평가 시 겹침 포함 여부와 시간 허용 오차를 동일하게 맞춘다.
- 긴 침묵·배경음에서의 반복·환각, 짧은 맞장구·동시 발화·화자 전환 누락.
- 처리 시간과 최대 메모리. 모델 다운로드·최초 컴파일은 재실행 시간과 분리한다.

기존 결과와 비교 후보의 결과를 별도로 보존한다. 실제 녹음에서 개선을 확인한 뒤 기본 모델 변경을 판단한다. 공개 모델·변환본의 존재는 로컬 실행·품질 검증 완료를 뜻하지 않는다.
