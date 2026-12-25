"""Kiểm tra phản hồi F0 trên dạng sóng và trên các bản chụp A6."""
import os
import unittest
from unittest.mock import patch

import numpy as np

os.environ.update(PYTHON_DOTENV_DISABLED="1", LANGSMITH_TRACING="false", HF_HUB_OFFLINE="1")
from agents import a4_planner, feedback
from agents.intonation import MAX_GAIN, MAX_SHIFT_ST, expand_contour, _shift
from agents.prosody import SR
from schemas import Job


def rhythm_job():
    return Job(job_id="sample", image_path="test", style_score=0.4,
               plan_params={"pause_line_ms": 360}, pause_targets={"pause_line_ms": 360},
               pause_events=[{"kind": "pause_line_ms", "command_ms": 340, "measured_ms": 360}],
               rhythm_detail={"pause_line_ms": {"delta": 0, "max_abs_error": 8}},
               eval_detail={"pitch_hz_std": {"value": 20, "target": 83.5, "median_hz": 120,
                                             "span_st": 8, "frames": 100, "score": 0.112},
                            "pause_long_ms_mean": {"value": 2200}})


class IntonationTest(unittest.TestCase):
    def test_pitch_only_after_rhythm(self):
        job = rhythm_job()
        job.rhythm_detail["pause_line_ms"]["max_abs_error"] = 35
        self.assertEqual(a4_planner.next_pitch_gain(job), 1)
        job.rhythm_detail["pause_line_ms"]["max_abs_error"] = 30
        self.assertEqual(a4_planner.stop_reason(job, 0), "converged")
        feedback.record_round(job, 3)
        self.assertTrue(job.converged)
        self.assertIsNone(job.stop_reason)
        a4_planner.revise(job)
        self.assertEqual(job.pitch_gain, 1.3)
        self.assertEqual(job.pitch_center_hz, 120)
        job.eval_detail["pitch_hz_std"]["median_hz"] = 122
        a4_planner.revise(job)
        self.assertEqual(job.pitch_center_hz, 120)
        self.assertEqual(job.pitch_gain, MAX_GAIN)
        self.assertEqual(a4_planner.stop_reason(job, 3), "converged")

    def test_no_extra_trial_for_uncertain_or_near_target_pitch(self):
        for key, value in [("frames", 10), ("median_hz", None), ("span_st", 0),
                           ("value", None), ("value", 80), ("value", 90)]:
            job = rhythm_job()
            job.eval_detail["pitch_hz_std"][key] = value
            self.assertEqual(a4_planner.stop_reason(job, 3), "converged")

    def test_preserve_base_if_score_or_rhythm_or_pitch_regresses(self):
        for guard in ("score", "pause", "missing", "frames", "median_hz", "span_st", "value", "ok"):
            with self.subTest(guard=guard):
                job = rhythm_job()
                feedback.record_round(job, 3)
                a4_planner.revise(job)
                job.retries = 1
                f0 = job.eval_detail["pitch_hz_std"]
                f0.update(value=30, span_st=10, score=0.13)
                job.style_score = 0.39 if guard == "score" else 0.42
                if guard == "pause":
                    job.rhythm_detail["pause_line_ms"]["max_abs_error"] = 31
                if guard == "missing":
                    job.eval_detail["pause_long_ms_mean"]["value"] = None
                bad_values = {"frames": 75, "median_hz": 150, "span_st": 8, "value": 19}
                if guard in bad_values:
                    f0[guard] = bad_values[guard]
                feedback.record_round(job, 1)
                best = feedback._select_round(job.round_history)
                self.assertEqual(best["round"], 2 if guard == "ok" else 1)

    def test_shift_is_bounded_and_never_pushes_extreme_pitch_outward(self):
        freq = np.array([65, 77, 100, 120, 250, 390], dtype=float)
        shifts = _shift(np.arange(len(freq)), freq, 120, MAX_GAIN)
        self.assertLessEqual(np.abs(shifts).max(), MAX_SHIFT_ST)
        self.assertEqual(shifts[0], 0)
        self.assertEqual(shifts[-1], 0)
        self.assertLess(shifts[2], 0)
        self.assertGreater(shifts[4], 0)

    def test_real_psola_preserves_length_edges_and_source(self):
        t = np.arange(SR) / SR
        hz = 135 + 23 * np.sin(2 * np.pi * 2 * t)
        src = (0.4 * np.sin(np.cumsum(2 * np.pi * hz / SR))).astype(np.float32)
        backup = src.copy()
        out = expand_contour(src, 135, 1.5)
        self.assertEqual(out.shape, src.shape)
        self.assertTrue(np.isfinite(out).all())
        np.testing.assert_array_equal(src, backup)
        np.testing.assert_array_equal(src[:1200], out[:1200])
        np.testing.assert_array_equal(src[-1200:], out[-1200:])
        self.assertGreater(np.std(out - src), 0.01)
        self.assertIs(expand_contour(src, None, 1.0), src)
        with patch("agents.intonation.audible_edges", side_effect=[(0, SR), (0, SR - 480)]):
            self.assertIs(expand_contour(src, 135, 1.5), src)
        silent = np.zeros_like(src)
        self.assertIs(expand_contour(silent, 135, 1.3), silent)


if __name__ == "__main__":
    unittest.main()
