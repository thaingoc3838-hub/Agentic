"""Kiểm thử ngoại tuyến. Không gọi Gemini, VieNeu, LangSmith hoặc Drive."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import soundfile as sf

os.environ.update(PYTHON_DOTENV_DISABLED="1", LANGCHAIN_TRACING_V2="false",
                  LANGSMITH_TRACING="false", HF_HUB_OFFLINE="1")
import dify_api
import workflow
from agents import a2_verifier, a4_planner, a5_run, a6_eval
from agents.feedback import record_round, publish_best
from agents.prosody import SR, DEFAULT_PAUSES, plan_phrases, assemble
from schemas import Job, Status


POEM = "Một hai ba bốn năm sáu\nMột hai ba bốn năm sáu bảy tám\n" * 2
TARGETS = {**DEFAULT_PAUSES, "pause_line_ms": 360, "pause_stanza_ms": 2235}


def fake_voice():
    wave = np.sin(np.arange(SR // 5) * (2 * np.pi * 200 / SR)).astype("float32") * 0.5
    return np.pad(wave, SR // 50)


def fail(job):
    job.status = Status.FAILED
    job.errors.append("Lỗi mô phỏng")
    return job


class RhythmTest(unittest.TestCase):
    def test_structure(self):
        plan = plan_phrases(POEM, "luc_bat")
        kinds = [kind for _, kind in plan]
        self.assertEqual(kinds.count("pause_half_ms"), 4)
        self.assertEqual(kinds.count("pause_couplet_ms"), 1)
        self.assertNotIn("pause_stanza_ms", kinds)
        self.assertEqual(plan[-1][1], "")
        self.assertEqual(plan[0][0], "Một hai ba")
        self.assertEqual(plan[2][0], "Một hai ba bốn")

    def test_free_verse_and_that_ngon(self):
        self.assertNotIn("pause_couplet_ms", dict(plan_phrases(POEM, "tu_do")).values())
        self.assertEqual(plan_phrases("Một hai ba bốn năm sáu bảy", "that_ngon")[0],
                         ("Một hai ba bốn", "pause_half_ms"))
        self.assertEqual(plan_phrases("Một hai, ba bốn năm sáu", "luc_bat")[0],
                         ("Một hai", "pause_clause_ms"))

    def test_stanzas_and_empty(self):
        text = POEM + " \r\n" + POEM
        self.assertEqual([k for _, k in plan_phrases(text, "luc_bat")].count("pause_stanza_ms"), 1)
        with self.assertRaises(ValueError):
            plan_phrases("\n  \n", "tu_do")

    def test_measure_actual_edges(self):
        voices = [fake_voice(), fake_voice()]
        y, markers = assemble(voices, [("abc", "pause_line_ms"), ("def", "")], TARGETS)
        result = a6_eval.measure_rhythm(y, SR, markers, TARGETS)["pause_line_ms"]
        self.assertAlmostEqual(result["value"], 400, delta=5)
        self.assertEqual(result["count"], 1)
        self.assertIsNone(a6_eval.measure_rhythm(np.zeros_like(y), SR, markers,
                                                TARGETS)["pause_line_ms"]["delta"])

    def test_no_false_convergence_or_inactive_updates(self):
        j = Job(job_id="x", image_path="test", plan_params=TARGETS.copy())
        self.assertFalse(a4_planner.converged(j))
        self.assertEqual(a4_planner.stop_reason(j, 3), "no_pauses")
        j.pause_events = [{"kind": "pause_line_ms"}]
        j.rhythm_detail = {"pause_line_ms": {"delta": None}}
        self.assertEqual(a4_planner.stop_reason(j, 3), "missing_measurement")
        j.rhythm_detail["pause_line_ms"]["delta"] = 60
        self.assertEqual(a4_planner.next_params(j)["pause_line_ms"], 312)
        self.assertEqual(a4_planner.next_params(j)["pause_stanza_ms"], 2235)
        self.assertEqual(a4_planner.stop_reason(j, 0), "max_retries")
        j.plan_params["pause_line_ms"] = 150
        self.assertEqual(a4_planner.stop_reason(j, 3), "at_bounds")
        j.rhythm_detail["pause_line_ms"]["delta"] = -30
        self.assertTrue(a4_planner.converged(j))

    def test_missing_category_prevents_success(self):
        j = Job(job_id="missing", image_path="test",
                pause_events=[{"kind": "pause_line_ms"}, {"kind": "pause_stanza_ms"}],
                rhythm_detail={"pause_line_ms": {"delta": 0}})
        self.assertFalse(a4_planner.converged(j))
        self.assertEqual(a4_planner.stop_reason(j, 3), "missing_measurement")

    def test_api_access_and_upload_rules(self):
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, {"DIFY_API_KEY": "local-test", "DIFY_IMAGE_HOSTS": ""}):
            client = TestClient(dify_api.app)
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.post("/api/verify-rules", json={"raw_text": POEM}).status_code, 401)
            headers = {"X-API-Key": "local-test"}
            response = client.post("/api/verify-rules", json={"raw_text": POEM}, headers=headers)
            self.assertEqual(response.json()["poem_type"], "luc_bat")
            with patch("httpx.Client.stream", side_effect=AssertionError("unexpected network")):
                r = client.post("/api/preprocess-url", json={"image_url": "https://example.invalid/a.jpg"},
                                headers=headers)
                self.assertEqual(r.status_code, 400)

    def test_opposite_errors_do_not_cancel(self):
        job = Job(job_id="offset", image_path="test",
                  plan_params=TARGETS.copy(), pause_targets=TARGETS.copy(),
                  pause_events=[{"kind": "pause_line_ms", "measured_ms": ms,
                                 "command_ms": 360} for ms in (310, 410)],
                  rhythm_detail={"pause_line_ms": {"delta": 0, "max_abs_error": 50}})
        self.assertFalse(a4_planner.converged(job))
        self.assertIsNone(a4_planner.stop_reason(job, 3))
        a4_planner.revise(job)
        self.assertEqual(job.plan_params["pause_line_ms"], 360)
        self.assertEqual(job.pause_offsets_ms, [40, -40])

    def test_ocr_guard(self):
        j = Job(job_id="x", image_path="test", raw_text="Chắc chắn\nChưa[?] rõ")
        with patch.object(a2_verifier, "_call_llm", return_value={"text": "Thay đổi\nChưa rõ"}):
            a2_verifier.run(j)
        self.assertEqual(j.verified_text, j.raw_text)
        self.assertTrue(j.errors)


class FlowTest(unittest.TestCase):
    def setUp(self):
        stats = a6_eval.reference_stats()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)
        Path("outputs").mkdir()
        ref = Path("data/ref/ref_A.wav")
        ref.parent.mkdir(parents=True)
        sf.write(ref, fake_voice(), SR)
        self.fake_engines = []
        for mock in [
            patch.object(a4_planner, "reference_stats", return_value=stats),
            patch.object(a6_eval, "evaluate_file", return_value=(0.4, {})),
            patch.object(a5_run.subprocess, "run", side_effect=self.fake_vieneu),
            patch.object(workflow.a7_drive, "run", side_effect=AssertionError("Drive called")),
            patch.object(workflow, "MAX_RETRIES", 3),
        ]:
            self.fake_engines.append(mock.start())
            self.addCleanup(mock.stop)

    @staticmethod
    def fake_vieneu(cmd, **kwargs):
        import json
        script = json.loads(Path(cmd[-3]).read_text(encoding="utf-8"))
        np.savez(cmd[-1], *(fake_voice() for _ in script))
        return SimpleNamespace(returncode=0)

    def sample(self):
        return Job(job_id="integration", image_path="test.png", verified_text=POEM,
                   emotion="Đã chọn", upload_drive=False)

    def test_web_loop_and_cache(self):
        job = self.sample()
        job.softness = 0.35
        result = workflow.resume_pipeline_after_review(job)
        self.assertEqual(result.status, Status.DONE, result.errors)
        self.assertEqual(result.stop_reason, "converged")
        self.assertTrue(result.converged)
        self.assertEqual(self.fake_engines[2].call_count, 1)
        self.assertEqual(result.eval_rounds, 2)
        self.assertEqual(result.best_round, 2)
        self.assertEqual(len(result.round_history), 2)
        self.assertNotIn("pause_stanza_ms", result.rhythm_detail)
        self.assertEqual(result.plan_params["pause_stanza_ms"], 2235)
        self.assertTrue(all(Path(r["audio_path"]).exists() for r in result.round_history))
        self.assertEqual(Job.load("outputs/integration.json").best_round, 2)
        rerun = workflow.resume_pipeline_after_review(result)
        self.assertEqual(rerun.softness, 0.35)
        self.assertNotEqual(result.job_id, rerun.job_id)
        self.assertEqual(rerun.eval_rounds, 2)

    def test_failed_a2_never_waits(self):
        with patch.object(workflow.a1_vision, "run", side_effect=lambda j: j), \
             patch.object(a2_verifier, "run", side_effect=fail):
            self.assertEqual(workflow.step_until_human_review("x.png").status, Status.FAILED)

    def test_failed_a6_never_publishes(self):
        with patch.object(a6_eval, "run", side_effect=fail):
            j = workflow.resume_pipeline_after_review(self.sample())
            self.assertEqual(j.status, Status.FAILED)
            self.assertFalse(Path("outputs/integration.wav").exists())
            self.assertIsNone(j.best_round)

    def test_cli_full_graph(self):
        def mock_vision(job):
            job.raw_text = POEM
            job.emotion = "Đã chọn"
            job.status = Status.OCR_DONE
            return job
        with patch.object(workflow.a1_vision, "run", side_effect=mock_vision):
            j = workflow.run_pipeline("mock.png", upload_drive=False)
        self.assertTrue(j.converged)
        self.assertEqual(j.best_round, 2)

    def test_best_is_not_last(self):
        j = self.sample()
        j.plan_params = TARGETS.copy()
        j.pause_events = [{"kind": "pause_line_ms"}]
        for i, delta in enumerate([45, 100]):
            j.retries = i
            j.rhythm_detail = {"pause_line_ms": {"delta": delta}}
            j.audio_path = f"{i}.wav"
            Path(j.audio_path).write_bytes(bytes([i]))
            record_round(j, 1)
        publish_best(j)
        self.assertEqual(j.best_round, 1)
        self.assertEqual(j.stop_reason, "max_retries")
        self.assertFalse(j.converged)
        self.assertEqual(Path(j.audio_path).read_bytes(), bytes([0]))
        self.assertEqual(j.rhythm_detail["pause_line_ms"]["delta"], 45)

    def test_dify_previous_controls(self):
        req = dify_api.SynthEvalRequest(verified_text=POEM, pitch_shift=0, speech_rate=1, softness=0)
        first = dify_api._execute_synth_eval(req)
        self.assertTrue(first["should_retry"])
        self.assertIn("next_pause_couplet_ms", first)
        req.job_id, req.retries = first["job_id"], 1
        last = dify_api._execute_synth_eval(req)
        self.assertEqual(last["softness"], 0)
        self.assertEqual(last["softness_edits"], [])
        self.assertEqual(last["used_params"], first["next_params"])
        self.assertTrue(last["converged"])
        self.assertEqual(self.fake_engines[2].call_count, 1)

    def test_dify_pitch_retries_resume_last_trial_even_after_fallback(self):
        req = dify_api.SynthEvalRequest(verified_text=POEM, pitch_shift=0, speech_rate=1)

        def evaluation(score, std, span):
            return score, {"pitch_hz_std": {"value": std, "target": 83.5, "score": score,
                                            "median_hz": 200, "frames": 80, "span_st": span}}

        self.fake_engines[1].side_effect = [
            evaluation(0.45, 22, 7), evaluation(0.4, 22, 7),
            evaluation(0.38, 26, 8), evaluation(0.41, 28, 9),
        ]
        rounds = []
        with patch.dict(os.environ, {"MAX_STYLE_RETRIES": "3"}):
            for i in range(4):
                req.retries = i
                result = dify_api._execute_synth_eval(req)
                req.job_id = result["job_id"]
                rounds.append(result)
        self.assertEqual([r["last_pitch_gain"] for r in rounds], [1, 1, 1.3, 1.6])
        self.assertEqual([r["should_retry"] for r in rounds], [True, True, True, False])
        self.assertTrue(rounds[1]["converged"])
        self.assertEqual(rounds[2]["best_round"], 2)
        self.assertEqual(rounds[3]["best_round"], 4)
        self.assertTrue(rounds[3]["pitch_improved"])
        self.assertEqual(self.fake_engines[2].call_count, 1)

    def test_no_fake_halt_for_one_phrase(self):
        j = self.sample()
        j.verified_text = "Một cụm duy nhất"
        j = workflow.resume_pipeline_after_review(j)
        self.assertEqual(j.stop_reason, "no_pauses")
        self.assertFalse(j.converged)
        self.assertEqual(j.eval_rounds, 1)


if __name__ == "__main__":
    unittest.main()
