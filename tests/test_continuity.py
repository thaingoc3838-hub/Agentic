"""Kiểm tra chia câu, giới hạn xử lý và đo WAV ngoại tuyến."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import soundfile as sf

os.environ.update(PYTHON_DOTENV_DISABLED="1", LANGSMITH_TRACING="false", HF_HUB_OFFLINE="1")
from agents import a4_planner, a5_run, a6_eval, feedback
from agents.continuity import measure_internal_gaps, prepare_phrases, shorten_internal_pauses
from agents.prosody import SR, DEFAULT_PAUSES, plan_phrases, split_line, assemble
from schemas import Job, PoemType, Status


def tone(ms):
    return (.4 * np.sin(np.arange(ms * SR // 1000) * 220 * 2 * np.pi / SR)).astype("float32")


def quiet(ms):
    return np.zeros(ms * SR // 1000, np.float32)


class PhraseTest(unittest.TestCase):
    def test_vietnamese_cuts(self):
        for line, expected in [
            ("Đầu lòng hai ả tố nga,", ["Đầu lòng", "hai ả tố nga"]),
            ("Vân xem trang trọng khác vời", ["Vân xem", "trang trọng khác vời"]),
            ("Ai chờ Thúy Kiều bên sông", ["Ai chờ", "Thúy Kiều bên sông"]),
            ("Trời xanh chưa sáng ngoài hiên", ["Trời xanh", "chưa sáng ngoài hiên"]),
        ]:
            self.assertEqual(split_line(line, "luc_bat")[0], expected)
        self.assertEqual(split_line("Em về qua những cánh đồng xanh", "that_ngon")[0],
                         ["Em về qua", "những cánh đồng xanh"])
        self.assertEqual(split_line("Tôi đi qua miền quê hương yêu dấu", "luc_bat")[0],
                         ["Tôi đi qua miền", "quê hương yêu dấu"])

    def test_punctuation_and_old_cache(self):
        self.assertEqual(split_line("Đầu lòng hai, ả tố nga", "luc_bat")[0], ["Đầu lòng hai", "ả tố nga"])
        self.assertEqual(split_line("Đầu lòng / hai ả / tố nga", "luc_bat")[0], ["Đầu lòng", "hai ả", "tố nga"])
        self.assertEqual(split_line("Ngày 1/5", "tu_do")[0], ["Ngày 1/5"])
        old = plan_phrases("Vân xem trang trọng khác vời,", "luc_bat", semantic=False)
        self.assertEqual(old[0], ("Vân xem trang", "pause_half_ms"))
        j = Job(job_id="x", image_path="test", poem_type=PoemType.LUC_BAT, replay_of="previous",
                emotion="offline", verified_text="Vân xem trang trọng khác vời,", phrase_plan=old)
        with patch.object(a4_planner, "reference_stats", return_value={
                "pause_short_ms_mean": {"target": 360}, "pause_long_ms_mean": {"target": 2200}}):
            a4_planner.initial_plan(j)
            self.assertEqual(j.phrase_plan, old)
            j.replay_of = None
            a4_planner.initial_plan(j)
            self.assertEqual(j.phrase_plan[0][0], "Vân xem")


class ContinuityTest(unittest.TestCase):
    def test_shorten_silence_preserve_edges_and_source(self):
        x = np.concatenate([quiet(75), tone(200), quiet(600), tone(200), quiet(90)])
        src = x.copy()
        y, changes = shorten_internal_pauses(x, "hai tiếng", SR)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["removed_ms"], 440)
        np.testing.assert_array_equal(src, x)
        np.testing.assert_array_equal(x[:320*48], y[:320*48])
        np.testing.assert_array_equal(x[-335*48:], y[-335*48:])
        self.assertEqual(measure_internal_gaps(y, SR, []), [])

    def test_skip_short_slow_noisy_and_punctuated(self):
        for text, gap, length in [
            ("hai tiếng", quiet(245), 170), ("hai tiếng", quiet(300), 400),
            ("hai tiếng", np.full(500*48, .002, np.float32), 200),
            ("một… hai", quiet(450), 200), ("một", quiet(450), 200),
            ("một hai ba bốn năm sáu bảy", quiet(450), 200),
        ]:
            x = np.concatenate([tone(length), gap, tone(length)])
            y, edits = shorten_internal_pauses(x, text, SR)
            self.assertFalse(edits)
            self.assertIs(y, x)

    def test_median_from_same_reading_ignores_leading_and_long_silences(self):
        # Năm khoảng ngắn ở các cụm khác, mốc giữa là 145 ms.
        voices = [np.concatenate([quiet(300), tone(180), quiet(length), tone(180), quiet(300)])
                  for length in (60, 90, 145, 180, 195, 260, 520)]
        plan = [("hai tiếng", "pause_half_ms")] * len(voices)
        processed, changes = prepare_phrases(voices, plan, SR)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["phrase"], 7)
        self.assertEqual(changes[0]["removed_ms"], 375)
        self.assertIs(processed[5], voices[5])
        self.assertEqual(len(processed[-1]), (600 + 360 + 145) * 48)

    def test_keep_short_weak_sound_even_with_quiet_on_both_sides(self):
        weak = tone(25) * .01
        v = np.concatenate([tone(200), quiet(250), weak, quiet(250), tone(200)])
        out, changes = shorten_internal_pauses(v, "hai tiếng", SR)
        self.assertEqual(len(changes), 1)
        pos = 450 * 48 - changes[0]["removed_ms"] * 48
        np.testing.assert_array_equal(out[pos:pos + len(weak)], weak)

    def test_multiple_gaps_and_boundaries(self):
        x = np.concatenate([tone(180), quiet(1200), tone(180), quiet(290), tone(180)])
        y, changes = shorten_internal_pauses(x, "ba tiếng thơ", SR)
        self.assertEqual([item["removed_ms"] for item in changes], [500, 130])
        wave, events = assemble([tone(200), y], [("a", "pause_stanza_ms"), ("ba tiếng thơ", "")],
                                DEFAULT_PAUSES)
        gaps = measure_internal_gaps(wave, SR, events)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["phrase"], 2)
        self.assertEqual(gaps[0]["gap_ms"], 700)
        self.assertEqual(gaps[0]["time_ms"], 2180)
        self.assertEqual(a6_eval.measure_rhythm(wave, SR, events, DEFAULT_PAUSES)
                         ["pause_stanza_ms"]["value"], 1800)

    def test_round_trip_single_phrase_and_opt_out(self):
        raw = np.concatenate([tone(200), quiet(500), tone(200)])
        with TemporaryDirectory() as tmp, patch.object(a5_run, "run_dir", return_value=Path(tmp)), \
                patch.object(a5_run, "_voices", return_value=[raw]), \
                patch.object(a6_eval, "evaluate_file", return_value=(.5, {})):
            for keep in (True, False):
                j = Job(job_id="x", image_path="x", verified_text="hai tiếng", keep_internal_pauses=keep)
                a6_eval.run(a5_run.run(j))
                self.assertEqual(j.status, Status.EVALUATED, j.errors)
                self.assertEqual(len(j.internal_gaps), int(keep))
                self.assertEqual(len(j.internal_pause_edits), int(not keep))
                self.assertEqual(sf.info(j.audio_path).frames, len(raw) if keep else 560*48)
                from benchmark_audio import _measure_wav, PITCH
                with patch("benchmark_audio.analyze_file", return_value={}), \
                        patch("benchmark_audio._record", return_value={}):
                    row = _measure_wav(Path(j.audio_path), j.model_dump(mode="json"), PITCH, {})
                self.assertEqual(row["internal_gap_count"], int(keep))
                self.assertEqual(row["pauses"], 0)
                feedback.record_round(j, 3)
                self.assertEqual(j.stop_reason, "no_pauses")
                self.assertEqual(j.round_history[-1]["internal_gaps"], j.internal_gaps)

    def test_pitch_trial_cannot_add_a_long_gap(self):
        base = {"pitch_gain": 1, "converged": True, "style_score": .2, "internal_gaps": [],
                "eval_detail": {}, "rhythm_detail": {"pause_line_ms": {"delta": 5}}}
        trial = dict(base, pitch_gain=1.3, pitch_improved=True, style_score=.5,
                     internal_gaps=[{"gap_ms": 400}])
        self.assertIs(feedback._select_round([base, trial]), base)
