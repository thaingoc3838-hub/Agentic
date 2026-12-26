"""Phân nhóm, lựa chọn mẫu và đối chiếu cặp không cần VieNeu, API hay dữ liệu riêng."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import benchmark_audio as bench
from report_metrics import BASELINE, FULL, PITCH, RHYTHM, metric_table, descriptive_rows


def sample(tag, poem="tho01", rate=.96, parent=None):
    details = {"rhythm_detail": {}, "pause_events": [{"kind": "pause_line_ms"}]}
    if parent:
        # Bản chọn có thể là bản gốc dù đã thử chỉnh cao độ.
        details["pitch_gain"] = 1.0
    return dict(job_id=tag, image_path=poem + ".txt", verified_text=poem, speaker_id="A",
                speech_rate=rate, pitch_shift=-.3, status="DONE", replay_of=parent, style_score=.45,
                pause_targets={"pause_line_ms": 360}, pause_events=details["pause_events"],
                poem_type="that_ngon", round_history=[details], eval_rounds=1, created_at=tag)


def row(job):
    wav = Path(job["job_id"] + ".wav")
    return dict(file=wav.name, category=bench.classify_audio_file(wav, job), included=False,
                exclusion="", poem=Path(job["image_path"]).stem, speaker=job["speaker_id"],
                style_score=job["style_score"], speech_rate=job["speech_rate"],
                pitch_shift=job["pitch_shift"], pauses=1, measured=1, converged=False)


class BenchmarkTest(unittest.TestCase):
    def test_version_from_raw_history_not_name_or_winning_gain(self):
        self.assertEqual(row(sample("2027_example"))["category"], RHYTHM)
        self.assertEqual(row(sample("arbitrary", parent="old"))["category"], PITCH)
        self.assertEqual(bench.classify_audio_file(Path("2027_example.wav"), {}), bench.OTHER)
        self.assertEqual(bench.classify_audio_file(Path("demo_unknown.wav"), {}), bench.OTHER)
        self.assertEqual(bench.classify_audio_file(Path("clone_A.wav"), {}), BASELINE)
        self.assertEqual(bench.classify_audio_file(Path("exp_pc80.wav"), {}), bench.ABLATION)
        self.assertEqual(bench.classify_audio_file(Path("2027_custom_ref.wav"), {}), "Ignore")

    def test_continuity_uses_explicit_comparison_and_keeps_pitch_experiment_separate(self):
        a, b = sample("old"), sample("new", parent="old")
        b["round_history"][0]["internal_gaps"] = []
        self.assertEqual(bench.loop_version(b), "rhythm_pitch_continuity")
        meta = {"old": a, "new": b}
        rows = {k: row(m) for k, m in meta.items()}
        self.assertEqual(rows["new"]["category"], PITCH)
        with patch.object(bench, "_voice_digest", return_value="same"):
            self.assertTrue(bench.match_pairs(rows, meta).empty)
            self.assertEqual(len(bench.match_pairs(rows, meta, explicit=["new"])), 1)
            b["keep_internal_pauses"] = True
            self.assertEqual(bench.loop_version(b), "rhythm_pitch_monitor")
            a["phrase_plan"] = [["trăng sao", ""]]
            b["phrase_plan"] = [["sao trăng", ""]]
            with self.assertRaises(ValueError):
                bench._pair(a, b, rows["old"], rows["new"])

    def test_image_requires_ocr_and_evaluation(self):
        job = sample("photo")
        job.update(image_path="tho01.jpg", raw_text="raw")
        self.assertEqual(row(job)["category"], FULL)
        for change in (dict(status="FAILED"), dict(eval_rounds=0), dict(style_score=None), dict(raw_text="")):
            self.assertEqual(row({**job, **change})["category"], bench.OTHER)

    def test_bad_sidecars_do_not_become_full(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "20261001.wav"
            for raw in ("{", "[]", json.dumps(sample("wrong"))):
                p.with_suffix(".json").write_text(raw, encoding="utf8")
                self.assertEqual(bench.classify_audio_file(p), bench.OTHER)

    def test_latest_per_poem_not_highest_score(self):
        meta = {k: dict(sample(k), image_path="tho01.png", raw_text="x") for k in ["a", "b"]}
        meta["b"].update(style_score=.12, verified_text="Sửa một lỗi OCR")
        rows = {k: row(m) for k, m in meta.items()}
        pairs = bench.match_pairs(rows, meta)
        bench.select_samples(rows, meta, pairs)
        self.assertTrue(rows["b"]["included"])
        self.assertEqual(rows["a"]["exclusion"], "repeat_poem")

    @patch("benchmark_audio._voice_digest", side_effect=lambda m: m["job_id"][0])
    def test_cohort_keeps_secondary_configuration_separate_and_counts_once(self, digest):
        meta = {}
        for name, poem, rate in [("a", "tho01", .96), ("b", "tho02", .96), ("c", "tho01", 1.0)]:
            meta[name] = sample(name, poem, rate)
            meta[name+"2"] = sample(name+"2", poem, rate, name)
        meta["b3"] = dict(meta["b2"], job_id="b3", created_at="z", style_score=.2)
        rows = {k: row(m) for k, m in meta.items()}
        pairs = bench.match_pairs(rows, meta)
        self.assertEqual(len(pairs), 3)
        self.assertEqual(set(pairs.loc[pairs.primary, "file_after"]), {"a2.wav", "b3.wav"})
        bench.select_samples(rows, meta, pairs)
        self.assertEqual({k for k in rows if rows[k]["included"]}, {"a", "a2", "b", "b3"})
        with self.assertRaises(ValueError):
            bench.match_pairs(rows, meta, ["b2", "b3"])

    def test_mismatched_pairs_rejected(self):
        a, b = sample("a"), sample("b", parent="a")
        for change in [dict(speech_rate=1), dict(pause_events=[]), dict(verified_text="other"),
                       dict(speaker_id="B"), dict(pause_targets={}), dict(pitch_shift=0)]:
            with self.assertRaises(ValueError):
                bench._pair(a, {**b, **change}, row(a), row(b))
        with patch.object(bench, "_voice_digest", side_effect=["old", "new"]):
            with self.assertRaisesRegex(ValueError, "Cache"):
                bench._pair(a, b, row(a), row(b))
        with patch.object(bench, "_voice_digest", return_value="same"):
            for change in [dict(measured=0), dict(pause_long_ms_mean=1500)]:
                with self.assertRaises(ValueError):
                    bench._pair(a, b, row(a), {**row(b), **change})

    def test_real_cache_digest_and_report_filter(self):
        with tempfile.TemporaryDirectory() as t, patch.object(bench, "OUTPUTS", Path(t)):
            path = Path(t) / "runs/a/r"
            path.mkdir(parents=True)
            (path / "voice_1.npz").write_bytes(b"example")
            self.assertEqual(len(bench._voice_digest(dict(job_id="a", run_id="r"))), 64)
            (path / "voice_2.npz").write_bytes(b"other")
            with self.assertRaises(ValueError):
                bench._voice_digest(dict(job_id="a", run_id="r"))
            data = pd.DataFrame([{"category": PITCH, "style_score": .4, "included": True},
                                 {"category": PITCH, "style_score": .9, "included": False}])
            p = Path(t) / "stats.csv"
            data.to_csv(p, index=False)
            result = next(item for item in metric_table(p) if item[0] == PITCH)
            self.assertEqual(result[1:], ("1", "N/A", "N/A", "0.400"))
            with patch("report_metrics.metric_table", return_value=metric_table(p)):
                self.assertEqual(len(descriptive_rows()), 4)
