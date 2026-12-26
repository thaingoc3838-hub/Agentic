"""Kiểm tra tách cao độ, lực giọng và dải chói bằng tín hiệu xác định."""
import unittest

import numpy as np

from agents.prosody import SR
from agents.softness import MAX_BAND_DB, MAX_LEVEL_DB, _Track, _reductions, soften_phrases


def note(hz, amplitude, seconds=.4):
    t = np.arange(round(SR * seconds)) / SR
    return (amplitude * np.sin(2 * np.pi * hz * t)).astype(np.float32)


class SoftnessTest(unittest.TestCase):
    def test_bypass_and_missing_pitch(self):
        voices = [np.zeros(SR, np.float32), note(270, .4, .05), note(120, .1, .12)]
        for amount in [0, 1]:
            out, edits = soften_phrases(voices, amount)
            self.assertIs(out, voices)
            self.assertFalse(edits)
        for amount in [-.01, 1.01, float("nan")]:
            with self.assertRaises(ValueError):
                soften_phrases(voices, amount)

    def test_soft_high_and_loud_low_stay_intact(self):
        voices = [note(125, .12, 2), note(210, .05), note(105, .45), note(210, .42)]
        original = [x.copy() for x in voices]
        bypass, edits = soften_phrases(voices, 0)
        self.assertIs(bypass, voices)
        self.assertFalse(edits)
        out, edits = soften_phrases(voices, .65)
        self.assertEqual([e["phrase"] for e in edits], [4])
        for src, saved in zip(voices, original):
            np.testing.assert_array_equal(src, saved)
        for a, b in zip(out[:3], voices[:3]):
            self.assertIs(a, b)
        self.assertEqual(out[3].shape, voices[3].shape)
        self.assertTrue(np.isfinite(out[3]).all())
        self.assertLess(np.std(out[3]), np.std(voices[3]) * .8)
        # Làm mềm sóng hình sin không dịch điểm qua 0.
        np.testing.assert_array_equal(np.signbit(voices[3]), np.signbit(out[3]))
        # Mức giảm ghi trong JSON được làm tròn đến 0,01 dB.
        self.assertLessEqual(edits[0]["level_db"], round(MAX_LEVEL_DB * .65, 2))
        self.assertGreaterEqual(np.std(out[3]) / np.std(voices[3]), 10 ** (-MAX_LEVEL_DB * .65 / 20))

    def test_presence_reduction_and_unchanged_silence(self):
        loud = note(200, .3) + note(3200, .1)
        silence = np.zeros(SR // 3, np.float32)
        src = np.concatenate((loud, silence, loud))
        out, edits = soften_phrases([note(115, .09, 2), src], 1)
        self.assertEqual(len(edits), 1)
        self.assertGreater(edits[0]["presence_db"], 1)
        self.assertLessEqual(edits[0]["presence_db"], MAX_BAND_DB)
        np.testing.assert_array_equal(out[1][len(loud):-len(loud)], silence)
        def ratio(x):
            spec = np.abs(np.fft.rfft(x[4800:14400]))
            return spec[640] / spec[40]
        self.assertLess(ratio(out[1]), .9 * ratio(src))
        self.assertLessEqual(np.max(np.abs(out[1])), np.max(np.abs(src)))

    def test_breathy_onset_requires_adjacent_high_voice(self):
        def simulate(hz, gap=False):
            pitch = np.r_[np.zeros(20), np.full(20, hz)]
            level = np.r_[np.full(20, -31.), np.full(20, -27.)]
            band = np.r_[np.full(20, -35.), np.full(20, -60.)]
            if gap:
                level[19] = band[19] = -75
            track = _Track(np.arange(40), pitch, pitch > 0, level, band, np.zeros(40))
            return _reductions(track, 120, -24, .65)
        level, band = simulate(210)
        self.assertEqual(level.max(), 0)
        self.assertGreater(band[12], 1)
        self.assertEqual(band[0], 0)
        self.assertEqual(band[-1], 0)
        self.assertEqual(simulate(110)[1].max(), 0)
        self.assertEqual(simulate(210, gap=True)[1].max(), 0)

    def test_saved_wav_keeps_source_and_exact_pause_samples(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        import soundfile as sf

        from agents.softness import soften_saved_wav
        from schemas import Job

        with TemporaryDirectory() as directory:
            path = Path(directory) / "demo.wav"
            src = np.concatenate((note(125, .1, 1.), np.zeros(SR // 2), note(220, .4)))
            sf.write(path, src, SR)
            original = path.read_bytes()
            job = Job(job_id="demo", image_path="poem.txt", pause_events=[
                {"left": 0, "start": SR, "end": SR * 3 // 2, "right": len(src)}])
            job.save(directory)
            copy, edits = soften_saved_wav(path, .65)
            data, sr = sf.read(copy)
            self.assertEqual(sr, SR)
            self.assertEqual(edits[0]["phrase"], 2)
            self.assertEqual(len(data), len(src))
            np.testing.assert_array_equal(data[:SR*3//2], sf.read(path)[0][:SR*3//2])
            self.assertEqual(path.read_bytes(), original)
            other, _ = soften_saved_wav(path, 0)
            self.assertNotEqual(copy, other)
            np.testing.assert_array_equal(sf.read(other)[0], sf.read(path)[0])
            job.pause_events[0]["end"] = len(src) + 1
            job.save(directory)
            with self.assertRaises(ValueError):
                soften_saved_wav(path, .65)
