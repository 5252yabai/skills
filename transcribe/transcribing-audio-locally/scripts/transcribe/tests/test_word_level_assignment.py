import sys
import os
from copy import deepcopy

import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from transcribe import assign_speakers_by_word


def w(word, start, end):
    return {"word": word, "start": start, "end": end}


def seg(start, end, text, words=None):
    s = {"start": start, "end": end, "text": text}
    if words is not None:
        s["words"] = words
    return s


# ──────────────────────────────────────────────
# 핵심 기능: word 단위 화자 분리
# ──────────────────────────────────────────────

def test_single_speaker_segment_stays_as_one():
    segments = [seg(0.0, 3.0, "안녕 반가워요", [w("안녕", 0.0, 1.0), w("반가워요", 1.5, 3.0)])]
    turns = [(0.0, 3.0, "SPEAKER_00")]
    result = assign_speakers_by_word(segments, turns)
    assert len(result) == 1
    assert result[0]["speaker"] == "SPEAKER_00"


def test_segment_split_when_words_belong_to_different_speakers():
    # "안녕" → SPEAKER_00 (turn 0-1.5), "반가워" → SPEAKER_01 (turn 2-4)
    segments = [seg(0.0, 4.0, "안녕 반가워", [w("안녕", 0.0, 1.0), w("반가워", 2.5, 4.0)])]
    turns = [(0.0, 1.5, "SPEAKER_00"), (2.0, 4.0, "SPEAKER_01")]
    result = assign_speakers_by_word(segments, turns)
    assert len(result) == 2
    assert result[0]["speaker"] == "SPEAKER_00"
    assert result[1]["speaker"] == "SPEAKER_01"


def test_consecutive_same_speaker_words_merged():
    segments = [seg(0.0, 3.0, "좋은 아침이에요", [
        w("좋은", 0.0, 0.5), w("아침이에요", 0.5, 3.0)
    ])]
    turns = [(0.0, 3.0, "SPEAKER_00")]
    result = assign_speakers_by_word(segments, turns)
    assert len(result) == 1
    assert result[0]["speaker"] == "SPEAKER_00"


def test_split_preserves_word_timestamps():
    segments = [seg(0.0, 4.0, "A B", [w("A", 0.0, 1.0), w("B", 3.0, 4.0)])]
    turns = [(0.0, 1.5, "SPEAKER_00"), (2.5, 4.0, "SPEAKER_01")]
    result = assign_speakers_by_word(segments, turns)
    assert result[0]["start"] == 0.0
    assert result[0]["end"] == 1.0
    assert result[1]["start"] == 3.0
    assert result[1]["end"] == 4.0


def test_split_across_multiple_input_segments():
    segments = [
        seg(0.0, 2.0, "A B", [w("A", 0.0, 1.0), w("B", 1.0, 2.0)]),
        seg(2.0, 4.0, "C D", [w("C", 2.0, 3.0), w("D", 3.0, 4.0)]),
    ]
    turns = [(0.0, 1.5, "SPEAKER_00"), (1.5, 4.0, "SPEAKER_01")]
    result = assign_speakers_by_word(segments, turns)
    speakers = [r["speaker"] for r in result]
    assert "SPEAKER_00" in speakers
    assert "SPEAKER_01" in speakers


# ──────────────────────────────────────────────
# 허용 간격 안에서만 nearest turn fallback
# ──────────────────────────────────────────────

def test_distant_word_returns_unknown():
    # word at [5, 6], turns at [0, 3] and [8, 10]
    segments = [seg(5.0, 6.0, "음", [w("음", 5.0, 6.0)])]
    turns = [(0.0, 3.0, "SPEAKER_00"), (8.0, 10.0, "SPEAKER_01")]
    result = assign_speakers_by_word(segments, turns)
    assert result[0]["speaker"] == "UNKNOWN"


def test_nearest_fallback_picks_closer_turn():
    # Word interval touches SPEAKER_01; SPEAKER_00 is two seconds away.
    segments = [seg(5.0, 6.0, "음", [w("음", 5.0, 6.0)])]
    turns = [(0.0, 3.0, "SPEAKER_00"), (6.0, 9.0, "SPEAKER_01")]
    result = assign_speakers_by_word(segments, turns)
    assert result[0]["speaker"] == "SPEAKER_01"


def test_nearest_fallback_is_deterministic_on_tie():
    # Both turns are within the limit; input order does not decide the label.
    segments = [seg(4.0, 5.0, "음", [w("음", 4.0, 5.0)])]
    turns = [(0.0, 3.5, "SPEAKER_01"), (5.5, 10.0, "SPEAKER_00")]
    r1 = assign_speakers_by_word(segments, turns)
    r2 = assign_speakers_by_word(segments, list(reversed(turns)))
    assert r1[0]["speaker"] == r2[0]["speaker"]
    assert r1[0]["speaker"] != "UNKNOWN"


# ──────────────────────────────────────────────
# word 없는 segment 처리 (fallback)
# ──────────────────────────────────────────────

def test_segment_without_words_uses_segment_level_overlap():
    segments = [seg(0.0, 3.0, "안녕하세요")]  # words 없음
    turns = [(0.0, 3.0, "SPEAKER_00")]
    result = assign_speakers_by_word(segments, turns)
    assert result[0]["speaker"] == "SPEAKER_00"


def test_distant_segment_without_words_returns_unknown():
    segments = [seg(5.0, 6.0, "음")]  # words 없음, 겹침 없음
    turns = [(0.0, 3.0, "SPEAKER_00"), (8.0, 10.0, "SPEAKER_01")]
    result = assign_speakers_by_word(segments, turns)
    assert result[0]["speaker"] == "UNKNOWN"


@pytest.mark.parametrize("with_words", [True, False])
@pytest.mark.parametrize("gap,expected", [(0.0, "SPEAKER_00"), (0.5, "SPEAKER_00"), (0.501, "UNKNOWN")])
def test_gap_limit_includes_boundary_for_words_and_segments(with_words, gap, expected):
    words = [w("음", 1.0 + gap, 2.0 + gap)] if with_words else None
    result = assign_speakers_by_word(
        [seg(1.0 + gap, 2.0 + gap, "음", words)], [(0.0, 1.0, "SPEAKER_00")],
    )
    assert result[0]["speaker"] == expected


def test_gap_is_measured_between_intervals_not_midpoints():
    result = assign_speakers_by_word(
        [seg(0.0, 2.0, "긴 발화")], [(2.5, 4.0, "SPEAKER_00")],
    )
    assert result[0]["speaker"] == "SPEAKER_00"


def test_custom_gap_limit_changes_only_proximity_assignment():
    segments = [seg(2.0, 3.0, "음")]
    turns = [(0.0, 1.0, "SPEAKER_00")]
    assert assign_speakers_by_word(segments, turns)[0]["speaker"] == "UNKNOWN"
    assert assign_speakers_by_word(segments, turns, max_speaker_gap=1.0)[0]["speaker"] == "SPEAKER_00"


def test_zero_gap_rejects_separated_speech_but_keeps_overlap():
    result = assign_speakers_by_word(
        [seg(0.0, 0.5, "있음"), seg(1.1, 2.0, "떨어짐")],
        [(0.0, 1.0, "SPEAKER_00")], max_speaker_gap=0.0,
    )
    assert [s["speaker"] for s in result] == ["SPEAKER_00", "UNKNOWN"]


@pytest.mark.parametrize("gap", [-1, float("nan"), float("inf"), float("-inf")])
def test_invalid_gap_is_rejected_by_assignment_api(gap):
    with pytest.raises(ValueError):
        assign_speakers_by_word([], [], max_speaker_gap=gap)


def test_empty_turns_returns_unknown():
    segments = [seg(0.0, 3.0, "안녕", [w("안녕", 0.0, 3.0)])]
    result = assign_speakers_by_word(segments, [])
    assert result[0]["speaker"] == "UNKNOWN"


def test_overlap_flag_stays_on_affected_words_even_when_primary_speaker_is_unchanged():
    segments = [seg(0.0, 3.0, " A B C", [w(" A", 0, 1), w(" B", 1, 2), w(" C", 2, 3)])]
    turns = [(0.0, 3.0, "SPEAKER_01"), (1.0, 1.5, "SPEAKER_00")]
    before = deepcopy(segments)
    result = assign_speakers_by_word(segments, turns)
    assert [s["speaker"] for s in result] == ["SPEAKER_01"] * 3
    assert [s["overlap_speakers"] for s in result] == [[], ["SPEAKER_00", "SPEAKER_01"], []]
    assert "".join(s["text"] for s in result) == segments[0]["text"]
    assert [word for s in result for word in s["words"]] == segments[0]["words"]
    assert segments == before


@pytest.mark.parametrize("with_words", [True, False])
def test_sequential_speaker_changes_are_not_simultaneous(with_words):
    words = [w("네 맞아요", 0, 2)] if with_words else None
    result = assign_speakers_by_word(
        [seg(0, 2, "네 맞아요", words)],
        [(0, 1, "SPEAKER_00"), (1, 2, "SPEAKER_01")],
    )
    assert result[0]["overlap_speakers"] == []


def test_overlap_outside_transcript_interval_is_not_flagged():
    result = assign_speakers_by_word(
        [seg(0, 1, "앞부분")], [(0, 3, "SPEAKER_00"), (2, 4, "SPEAKER_01")],
    )
    assert result[0]["overlap_speakers"] == []


def test_segment_without_words_records_all_simultaneous_speakers_in_sorted_order():
    result = assign_speakers_by_word(
        [seg(0, 5, "겹침")],
        [(3, 4, "SPEAKER_02"), (0, 5, "SPEAKER_01"), (1, 2, "SPEAKER_00")],
    )
    assert result[0]["overlap_speakers"] == ["SPEAKER_00", "SPEAKER_01", "SPEAKER_02"]


def test_overlapping_turns_of_same_speaker_are_not_multiple_speakers():
    result = assign_speakers_by_word(
        [seg(0, 3, "한 사람")], [(0, 2, "SPEAKER_00"), (1, 3, "SPEAKER_00")],
    )
    assert result[0]["overlap_speakers"] == []


def test_zero_duration_word_inside_speech_keeps_speaker_and_overlap():
    result = assign_speakers_by_word(
        [seg(1, 1, ".", [w(".", 1, 1)])],
        [(0, 2, "SPEAKER_00"), (0.5, 1.5, "SPEAKER_01")],
    )
    assert result[0]["speaker"] != "UNKNOWN"
    assert result[0]["overlap_speakers"] == ["SPEAKER_00", "SPEAKER_01"]


# ──────────────────────────────────────────────
# 출력 구조 검증
# ──────────────────────────────────────────────

def test_output_has_required_keys():
    segments = [seg(0.0, 2.0, "안녕", [w("안녕", 0.0, 2.0)])]
    turns = [(0.0, 2.0, "SPEAKER_00")]
    result = assign_speakers_by_word(segments, turns)
    assert "start" in result[0]
    assert "end" in result[0]
    assert "text" in result[0]
    assert "speaker" in result[0]


def test_merged_segment_text_combines_words():
    segments = [seg(0.0, 3.0, "A B C", [
        w(" A", 0.0, 1.0), w(" B", 1.0, 2.0), w(" C", 2.0, 3.0)
    ])]
    turns = [(0.0, 3.0, "SPEAKER_00")]
    result = assign_speakers_by_word(segments, turns)
    assert result[0]["text"].strip() != ""
