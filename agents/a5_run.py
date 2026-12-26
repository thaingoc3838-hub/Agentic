"""Tổng hợp giọng một lần cho mỗi kịch bản. Chỉnh đường F0 từ cache, sau đó mới ghép nhịp."""
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf

from agents.continuity import prepare_phrases
from agents.intonation import expand_contour
from agents.prosody import DEFAULT_PAUSES, SR, assemble, plan_phrases, trim_voice
from agents.softness import soften_phrases
from schemas import Job, Status

TTS_PYTHON = Path("venv_tts/Scripts/python.exe")
REF = {"A": "data/ref/ref_A.wav", "B": "data/ref/ref_B.wav"}


def run_dir(job: Job) -> Path:
    return Path("outputs/runs") / job.job_id / job.run_id


def _resolve_ref_audio(job: Job) -> Path:
    ref = job.custom_ref_audio or REF.get(job.speaker_id)
    if not ref or not Path(ref).is_file():
        raise FileNotFoundError("Không tìm thấy giọng tham chiếu đã chọn.")
    return Path(ref)


def _prepare_voice(raw, rate, pitch):
    # Chỉ đổi tốc độ phần có tiếng. Tất cả quãng nghỉ được ghép sau bước này.
    voice = np.asarray(raw, dtype=np.float32)
    if not 0.5 <= rate <= 2 or not -6 <= pitch <= 6:
        raise ValueError("Tốc độ hoặc cao độ nằm ngoài giới hạn.")
    if pitch or rate != 1.0:
        import librosa
        if pitch:
            voice = librosa.effects.pitch_shift(voice, sr=SR, n_steps=pitch)
        if rate != 1.0:
            voice = librosa.effects.time_stretch(voice, rate=rate)
    return trim_voice(voice)


def _voices(job, plan, folder):
    ref = _resolve_ref_audio(job)
    phrases = [text for text, _ in plan]
    config = json.dumps([phrases, job.speech_rate, job.pitch_shift, SR], ensure_ascii=False)
    digest = hashlib.sha256(config.encode() + ref.read_bytes()).hexdigest()[:24]
    cache = folder / f"voice_{digest}.npz"
    if cache.exists():
        with np.load(cache, allow_pickle=False) as data:
            return [data[f"arr_{i}"] for i in range(len(phrases))]
    if job.replay_of:
        raise ValueError("Kịch bản hoặc giọng tham chiếu khác bản gốc, dừng để tránh sinh lại giọng.")
    with TemporaryDirectory(dir=folder) as tmp:
        script = Path(tmp) / "phrases.json"
        script.write_text(json.dumps(phrases, ensure_ascii=False), encoding="utf-8")
        if ref.suffix.lower() != ".wav":
            import librosa
            y, _ = librosa.load(str(ref), sr=SR, mono=True)
            ref = Path(tmp) / "ref.wav"
            sf.write(ref, y, SR)
        raw = Path(tmp) / "raw.npz"
        proc = subprocess.run(
            [str(TTS_PYTHON), "agents/a5_synth.py", "--parts", str(script), str(ref), str(raw)],
            env={**os.environ, "PYTHONIOENCODING": "utf-8"}, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=1800,
        )
        if proc.returncode:
            raise RuntimeError(proc.stderr[-600:] or f"VieNeu exit {proc.returncode}")
        with np.load(raw, allow_pickle=False) as data:
            voices = [_prepare_voice(data[f"arr_{i}"], job.speech_rate, job.pitch_shift)
                      for i in range(len(phrases))]
        np.savez(raw, *voices)
        raw.replace(cache)
    return voices


def run(job: Job) -> Job:
    try:
        text = job.verified_text or ""
        plan = job.phrase_plan or plan_phrases(text, job.poem_type.value)
        job.phrase_plan = plan
        folder = run_dir(job)
        folder.mkdir(parents=True, exist_ok=True)
        voices = _voices(job, plan, folder)
        if job.pitch_gain > 1.0:
            voices = [expand_contour(v, job.pitch_center_hz, job.pitch_gain) for v in voices]
        job.internal_pause_edits = []
        if not job.keep_internal_pauses:
            voices, job.internal_pause_edits = prepare_phrases(voices, plan, SR)
        # A6 đo lại biên trên bản đã chỉnh lực. Không ghi đè cache VieNeu.
        voices, job.softness_edits = soften_phrases(voices, job.softness)
        audio, job.pause_events = assemble(voices, plan, {**DEFAULT_PAUSES, **job.plan_params},
                                           job.pause_offsets_ms)
        out = folder / f"round_{job.retries + 1:02d}.wav"
        sf.write(out, audio, SR)
        job.audio_path = str(out)
        job.status = Status.SYNTHESIZED
    except Exception as exc:
        job.errors.append(f"A5: {type(exc).__name__}: {exc}")
        job.status = Status.FAILED
    return job
