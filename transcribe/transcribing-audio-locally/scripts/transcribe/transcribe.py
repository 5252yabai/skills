#!/usr/bin/env python3
"""Audio transcription with optional speaker diarization using mlx-whisper + speakrs."""

import argparse
import contextlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time


DEFAULT_MAX_SPEAKER_GAP = 0.5


MODEL_ALIASES: dict[str, str] = {
    "large-v3":       "mlx-community/whisper-large-v3-mlx",
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
}


def _dominant_speaker(
    start: float,
    end: float,
    speaker_turns: list[tuple[float, float, str]],
) -> str | None:
    """Return the speaker with the most overlap over [start, end], tie-broken by
    speaker label for determinism. Returns None when no turn overlaps. Pure function."""
    overlap: dict[str, float] = {}
    for turn_start, turn_end, speaker in speaker_turns:
        ov = min(end, turn_end) - max(start, turn_start)
        if ov > 0:
            overlap[speaker] = overlap.get(speaker, 0.0) + ov
    if not overlap:
        return None
    return max(overlap, key=lambda s: (overlap[s], s))


def _nearest_speaker(
    start: float,
    end: float,
    speaker_turns: list[tuple[float, float, str]],
    max_gap: float,
) -> str:
    """Return the nearest interval's speaker within max_gap, otherwise UNKNOWN."""
    best_speaker = "UNKNOWN"
    best_dist = float("inf")
    for turn_start, turn_end, speaker in speaker_turns:
        dist = max(turn_start - end, start - turn_end, 0.0)
        if dist < best_dist or (dist == best_dist and speaker < best_speaker):
            best_dist = dist
            best_speaker = speaker
    return best_speaker if best_dist <= max_gap else "UNKNOWN"


def _overlapping_speakers(
    start: float,
    end: float,
    speaker_turns: list[tuple[float, float, str]],
) -> list[str]:
    """Find simultaneous speakers inside the interval, excluding sequential turns."""
    if start == end:
        speakers = {spk for s, e, spk in speaker_turns if s <= start < e}
        return sorted(speakers) if len(speakers) > 1 else []

    events = []
    for turn_start, turn_end, speaker in speaker_turns:
        s, e = max(start, turn_start), min(end, turn_end)
        if s < e:
            events.extend([(s, 1, speaker), (e, -1, speaker)])

    active: dict[str, int] = {}
    overlapping: set[str] = set()
    # End events precede start events: touching boundaries are not simultaneous.
    for _, change, speaker in sorted(events):
        active[speaker] = active.get(speaker, 0) + change
        if active[speaker] == 0:
            del active[speaker]
        if len(active) > 1:
            overlapping.update(active)
    return sorted(overlapping)


def _speaker_assignment(
    start: float,
    end: float,
    speaker_turns: list[tuple[float, float, str]],
    max_gap: float,
) -> dict:
    speaker = _dominant_speaker(start, end, speaker_turns)
    if speaker is None:
        speaker = _nearest_speaker(start, end, speaker_turns, max_gap)
    return {
        "speaker": speaker,
        "overlap_speakers": _overlapping_speakers(start, end, speaker_turns),
    }


def assign_speakers_by_word(
    segments: list[dict],
    speaker_turns: list[tuple[float, float, str]],
    max_speaker_gap: float = DEFAULT_MAX_SPEAKER_GAP,
) -> list[dict]:
    """Assign words by overlap or bounded proximity, preserving simultaneous-speaker flags.

    Words are merged only when both speaker and overlap flags match.
    Segments without words use the same assignment rule at segment level.
    """
    if not math.isfinite(max_speaker_gap) or max_speaker_gap < 0:
        raise ValueError("max_speaker_gap must be finite and non-negative")
    if not speaker_turns:
        return [{**seg, "speaker": "UNKNOWN", "overlap_speakers": []} for seg in segments]

    result: list[dict] = []

    for segment in segments:
        words = segment.get("words")

        if not words:
            assignment = _speaker_assignment(
                segment["start"], segment["end"], speaker_turns, max_speaker_gap,
            )
            result.append({**segment, **assignment})
            continue

        word_speakers = [
            (_speaker_assignment(w["start"], w["end"], speaker_turns, max_speaker_gap), w)
            for w in words
        ]

        i = 0
        while i < len(word_speakers):
            assignment = word_speakers[i][0]
            run: list[dict] = [word_speakers[i][1]]
            j = i + 1
            while j < len(word_speakers) and word_speakers[j][0] == assignment:
                run.append(word_speakers[j][1])
                j += 1
            result.append({
                "start": run[0]["start"],
                "end": run[-1]["end"],
                "text": "".join(w["word"] for w in run),
                **assignment,
                "words": run,
            })
            i = j

    return result


@contextlib.contextmanager
def timed_step(done_template: str, *, start: str | None = None):
    """Time the body and report it. Prints `start` (if given) on entry, then
    `done_template` with the elapsed time substituted into its `{}` placeholder
    as a `:.1f`-second string. Centralizes the measurement and time format."""
    if start is not None:
        print(start)
    t0 = time.perf_counter()
    yield
    print(done_template.format(f"{time.perf_counter() - t0:.1f}s"))


def format_time(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def render_plain(text: str) -> str:
    """Render plain transcription text as-is. Pure function."""
    return text


def render_diarized(segments: list[dict]) -> str:
    """Render speaker-assigned segments, grouping consecutive same-speaker runs
    under a [speaker] header. Pure function."""
    lines = []
    prev_speaker = None
    for r in segments:
        if r["speaker"] != prev_speaker:
            lines.append(f"\n[{r['speaker']}]")
            prev_speaker = r["speaker"]
        overlap = r.get("overlap_speakers", [])
        marker = f" [겹침: {', '.join(overlap)}]" if overlap else ""
        lines.append(f"  [{format_time(r['start'])}]{marker} {r['text']}")
    return "\n".join(lines).strip()


def render_diarize_only(speaker_turns: list[tuple[float, float, str]]) -> str:
    """Render speaker turns as one timestamped line per turn. Pure function."""
    return "\n".join(
        f"[{format_time(s)}-{format_time(e)}] {spk}" for s, e, spk in speaker_turns
    )


@contextlib.contextmanager
def maybe_normalized(path: str, normalize: bool):
    """Yield a mono/16kHz/loudnorm-normalized wav path, or the original if unavailable."""
    if not normalize:
        yield path
        return
    if not shutil.which("ffmpeg"):
        print("    경고: ffmpeg를 찾을 수 없어 원본 파일을 사용합니다.")
        yield path
        return
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "normalized.wav")
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-i", path, "-ac", "1", "-ar", "16000",
                 "-af", "loudnorm", "-c:a", "pcm_s16le", out_path],
                check=True,
                capture_output=True,
            )
            print("    오디오 정규화 완료 (mono 16kHz loudnorm)")
            yield out_path
        except subprocess.CalledProcessError as e:
            msg = e.stderr.decode(errors="replace").strip()[-200:]
            print(f"    경고: 정규화 실패({msg}) — 원본 파일을 사용합니다.")
            yield path


def run_whisper(
    audio_path: str,
    model_repo: str,
    language: str,
    prompt: str | None,
    verbose: bool,
) -> dict:
    import mlx_whisper

    return mlx_whisper.transcribe(
        audio_path,
        path_or_hf_repo=model_repo,
        language=language,
        word_timestamps=True,
        initial_prompt=prompt,
        condition_on_previous_text=False,  # prevents Korean hallucination cascades
        verbose=verbose or None,
    )


def parse_speakrs_turns(stdout: str) -> list[tuple[float, float, str]]:
    """Parse speakrs bench_turns stdout ("start\\tend\\tspeaker" per line) into turns.
    Skips blank/malformed lines. Pure function."""
    turns: list[tuple[float, float, str]] = []
    for line in stdout.splitlines():
        parts = line.strip().split("\t")
        if len(parts) != 3:
            continue
        start, end, speaker = parts
        turns.append((float(start), float(end), speaker))
    return turns


OPENBLAS_LIB = "/opt/homebrew/opt/openblas/lib"


def run_diarization(audio_path: str) -> list[tuple[float, float, str]]:
    """Return overlapping speaker turns from CoreML, or an explicit legacy TSV binary."""
    binary = os.environ.get("SPEAKRS_BIN")
    if not binary:
        import speakrs

        pipeline = speakrs.Pipeline.from_pretrained("coreml")
        result = pipeline.diarize_file(audio_path)
        return [(s.start, s.end, s.speaker) for s in result.segments]

    env = {**os.environ}
    if os.path.isdir(OPENBLAS_LIB):
        existing = env.get("DYLD_LIBRARY_PATH", "")
        env["DYLD_LIBRARY_PATH"] = f"{OPENBLAS_LIB}:{existing}" if existing else OPENBLAS_LIB

    proc = subprocess.run(
        [binary, audio_path],
        stdout=subprocess.PIPE,
        text=True,
        env=env,  # stderr inherits the terminal so speakrs progress stays visible
    )
    if proc.returncode != 0:
        raise RuntimeError(f"speakrs 화자 구분 실패 (exit {proc.returncode}): {(proc.stderr or '')[-500:]}")
    return parse_speakrs_turns(proc.stdout)


def transcribe_only(
    audio_path: str,
    model_repo: str,
    language: str,
    prompt: str | None,
    verbose: bool,
    normalize: bool,
) -> tuple[str, dict]:
    with timed_step(
        "    전사 완료 ({})",
        start=f"전사 중... ({audio_path})\n    모델: {model_repo}  언어: {language}",
    ):
        with maybe_normalized(audio_path, normalize) as work_path:
            result = run_whisper(work_path, model_repo, language, prompt, verbose)
    return result["text"], result


def transcribe_with_speakers(
    audio_path: str,
    model_repo: str,
    language: str,
    prompt: str | None,
    verbose: bool,
    normalize: bool,
    max_speaker_gap: float = DEFAULT_MAX_SPEAKER_GAP,
) -> tuple[list[dict], dict]:
    with timed_step("    전체 소요: {}"):
        # Both Whisper and diarization share the same normalized wav — avoids double
        # decoding/resampling and ensures identical timestamp coordinates.
        with maybe_normalized(audio_path, normalize) as work_path:
            with timed_step(
                "    전사 완료 ({})",
                start=f"[1/3] 전사 중... ({work_path})\n    모델: {model_repo}  언어: {language}",
            ):
                result = run_whisper(work_path, model_repo, language, prompt, verbose)

            with timed_step("    화자 구분 완료 ({})", start="[2/3] 화자 구분 중... (speakrs)"):
                speaker_turns = run_diarization(work_path)

        print("[3/3] 결과 합치는 중...")
        assigned = assign_speakers_by_word(result["segments"], speaker_turns, max_speaker_gap)
    return assigned, result


def diarize_only(
    audio_path: str,
    normalize: bool,
) -> list[tuple[float, float, str]]:
    """Normalize then diarize, returning speaker turns. No transcription."""
    with timed_step("    완료 ({})", start=f"[화자 구분] {audio_path}"):
        with maybe_normalized(audio_path, normalize) as work_path:
            speaker_turns = run_diarization(work_path)
    return speaker_turns


def emit(output_text: str, json_payload, *, output_path: str | None, json_path: str | None) -> None:
    """Common output tail: save JSON payload (if any), then write text to file or terminal."""
    if json_path and json_payload is not None:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(json_payload, f, ensure_ascii=False, indent=2)
        print(f"JSON 저장: {json_path}")

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(output_text)
        print(f"\n저장 완료: {output_path}")
    else:
        print("\n" + "=" * 50)
        print(output_text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="음성 전사 (화자 구분 선택 가능)")
    parser.add_argument("audio", help="오디오 파일 경로 (m4a, mp3, wav 등)")
    parser.add_argument("--language", "-l", default="ko", help="언어 코드 (기본값: ko)")
    parser.add_argument("--output", "-o", help="텍스트 출력 파일 경로 (없으면 터미널 출력)")
    parser.add_argument("--json", dest="json_output", metavar="PATH", help="JSON 출력 파일 경로")
    parser.add_argument(
        "--model", "-m",
        default="large-v3-turbo",
        choices=list(MODEL_ALIASES.keys()),
        help="Whisper 모델 (기본: %(default)s)",
    )
    parser.add_argument(
        "--prompt", "-p",
        help="초기 프롬프트 (도메인 어휘/문체 힌트). 예: '회의록입니다. 참석자: 김철수, 박영희.'",
    )
    parser.add_argument("--no-diarize", action="store_true", help="화자 구분 없이 전사만 수행")
    parser.add_argument("--no-normalize", action="store_true", help="ffmpeg 오디오 정규화 건너뜀")
    parser.add_argument("--verbose", "-v", action="store_true", help="segment별 전사 중간 출력")
    parser.add_argument("--diarize-only", action="store_true",
                        help="전사 생략, 화자 구분만 실행 (--no-diarize와 상호배타)")
    parser.add_argument(
        "--max-speaker-gap", type=float, default=DEFAULT_MAX_SPEAKER_GAP, metavar="SECONDS",
        help=f"화자 구간과 겹치지 않을 때 허용할 최대 간격(초, 기본: {DEFAULT_MAX_SPEAKER_GAP}). 초과 시 UNKNOWN",
    )
    return parser


def validate_args(args, parser: argparse.ArgumentParser) -> None:
    if args.diarize_only and args.no_diarize:
        parser.error("--diarize-only와 --no-diarize는 함께 사용할 수 없습니다.")
    if not math.isfinite(args.max_speaker_gap) or args.max_speaker_gap < 0:
        parser.error("--max-speaker-gap은 0 이상의 유한한 초 단위 값이어야 합니다.")


def main():
    parser = build_parser()
    args = parser.parse_args()
    validate_args(args, parser)

    if not os.path.exists(args.audio):
        print(f"오류: 파일을 찾을 수 없습니다 - {args.audio}")
        sys.exit(1)

    model_repo = MODEL_ALIASES[args.model]
    normalize = not args.no_normalize

    json_payload = None

    if args.no_diarize:
        text, raw = transcribe_only(args.audio, model_repo, args.language, args.prompt, args.verbose, normalize)
        output_text = render_plain(text)
        json_payload = raw

    elif args.diarize_only:
        speaker_turns = diarize_only(args.audio, normalize)
        output_text = render_diarize_only(speaker_turns)

    else:
        results, raw = transcribe_with_speakers(
            args.audio, model_repo, args.language, args.prompt, args.verbose, normalize,
            max_speaker_gap=args.max_speaker_gap,
        )
        output_text = render_diarized(results)
        json_payload = {"segments": results, "raw": raw}

    emit(output_text, json_payload, output_path=args.output, json_path=args.json_output)


if __name__ == "__main__":
    main()
