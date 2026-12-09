import sys
import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from transcribe import run_diarization

WAV = "/tmp/norm.wav"
FAKE_BIN = "/fake/speakrs/bench_turns"


def _completed(stdout="", returncode=0, stderr=""):
    return SimpleNamespace(stdout=stdout, returncode=returncode, stderr=stderr)


def test_default_coreml_preserves_overlapping_turns(monkeypatch):
    monkeypatch.delenv("SPEAKRS_BIN", raising=False)
    with patch("speakrs.Pipeline") as pipeline:
        worker = pipeline.from_pretrained.return_value
        worker.diarize_file.return_value.segments = [
            SimpleNamespace(start=0.1, end=1.3, speaker="SPEAKER_00"),
            SimpleNamespace(start=0.8, end=1.6, speaker="SPEAKER_01"),
        ]
        assert run_diarization(WAV) == [(0.1, 1.3, "SPEAKER_00"), (0.8, 1.6, "SPEAKER_01")]
        pipeline.from_pretrained.assert_called_once_with("coreml")
        worker.diarize_file.assert_called_once_with(WAV)


def test_invokes_binary_with_audio_path():
    with patch.dict(os.environ, SPEAKRS_BIN=FAKE_BIN), \
         patch("transcribe.subprocess.run", return_value=_completed("0.0\t1.0\tSPEAKER_00\n")) as run:
        run_diarization(WAV)
    cmd = run.call_args[0][0]
    assert cmd == [FAKE_BIN, WAV]


def test_sets_openblas_dyld_path_in_env():
    with patch.dict(os.environ, SPEAKRS_BIN=FAKE_BIN), \
         patch("transcribe.subprocess.run", return_value=_completed("")) as run:
        run_diarization(WAV)
    env = run.call_args.kwargs["env"]
    assert "/opt/homebrew/opt/openblas/lib" in env["DYLD_LIBRARY_PATH"]


def test_parses_stdout_into_turns():
    out = "0.385\t0.993\tSPEAKER_03\n1.195\t1.651\tSPEAKER_00\n"
    with patch.dict(os.environ, SPEAKRS_BIN=FAKE_BIN), \
         patch("transcribe.subprocess.run", return_value=_completed(out)):
        turns = run_diarization(WAV)
    assert turns == [(0.385, 0.993, "SPEAKER_03"), (1.195, 1.651, "SPEAKER_00")]


def test_nonzero_returncode_raises():
    with patch.dict(os.environ, SPEAKRS_BIN=FAKE_BIN), \
         patch("transcribe.subprocess.run", return_value=_completed("", returncode=1, stderr="boom")):
        with pytest.raises(RuntimeError, match="boom"):
            run_diarization(WAV)
