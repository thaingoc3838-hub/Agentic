"""Làm dịu tiếng cao có lực mạnh trong từng cụm, giữ nguyên thời gian và đường F0."""
from typing import NamedTuple

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, median_filter
from scipy.signal import butter, sosfiltfilt

from agents.prosody import SR

# Mức chỉnh tối đa ở softness=1. Chỉ giảm dải hiện diện khi bản thân dải này nổi bật.
MAX_LEVEL_DB = 5.5
MAX_BAND_DB = 3.5
_PRESENCE = butter(2, (2200, 5500), btype="bandpass", fs=SR, output="sos")


class _Track(NamedTuple):
    centers: np.ndarray
    hz: np.ndarray
    voiced: np.ndarray
    level: np.ndarray
    band_db: np.ndarray
    band: np.ndarray


def _track(voice):
    """Lấy mẫu F0 và công suất mỗi 10 ms, đo trên cửa sổ 30 ms quanh tâm."""
    if len(voice) < SR // 10 or np.max(np.abs(voice)) < 1e-5:
        return None
    import parselmouth as pm

    pitch = pm.Sound(voice, SR).to_pitch(time_step=0.01, pitch_floor=65, pitch_ceiling=400)
    hz = pitch.selected_array["frequency"]
    voiced = (hz > 0) & (pitch.selected_array["strength"] >= 0.60)
    if voiced.sum() < 4:
        return None
    centers = np.rint(pitch.xs() * SR).astype(int)
    radius = round(0.015 * SR)

    def power_db(x):
        frames = np.lib.stride_tricks.sliding_window_view(x, 2 * radius)[centers - radius]
        return 10 * np.log10(np.mean(frames ** 2, axis=1) + 1e-12)

    band = sosfiltfilt(_PRESENCE, voice)
    return _Track(centers, hz, voiced, power_db(voice), power_db(band), band)


def _reductions(track, center_hz, center_db, strength):
    _, hz, voiced, level, band_db, _ = track
    # Thanh cao nhưng nhẹ được giữ nguyên. Tăng dần tác động từ +1 đến +5 bán âm.
    height = 12 * np.log2(np.maximum(hz, 1) / center_hz)
    high = np.clip((height - 1) / 4, 0, 1) * voiced
    high = median_filter(high, size=3, mode="constant") * voiced
    loud = np.clip((level - center_db - 3) * 0.7, 0, MAX_LEVEL_DB)
    # Kiểm tra cả mức tuyệt đối lẫn tỷ lệ năng lượng để không làm tối tiếng yếu.
    bright = np.clip((band_db - level + 23) / 9, 0, 1)
    bright *= np.clip((band_db - center_db + 18) / 9, 0, 1)
    bright *= np.clip((level - center_db) / 4, 0, 1)

    def envelope(db):
        # Trải đều đỉnh trong khoảng ngắn, làm mượt trước khi nội suy tới từng mẫu.
        amounts = maximum_filter1d(db * high, size=5, mode="constant")
        amounts = gaussian_filter1d(amounts, 1.8, mode="constant")
        # Thu hẹp vùng tác động trước phụ âm vô thanh và âm ngân yếu.
        amounts *= gaussian_filter1d(voiced.astype(float), 0.8, mode="constant")
        return strength * amounts

    # Âm bật hơi có thể nổi lên so với nguyên âm vừa hạ lực. Chỉ làm dịu
    # dải hiện diện liền trước tiếng cao, tối đa 150 ms, dừng khi gặp im lặng.
    burst = np.zeros_like(high)
    hiss = np.clip((band_db - level + 12) / 7, 0, 1)
    hiss *= np.clip((band_db - center_db + 20) / 7, 0, 1)
    for i in np.flatnonzero(voiced & ~np.r_[False, voiced[:-1]]):
        if high[i] < 0.5 or np.count_nonzero(high[i:i + 5] >= 0.5) < 3:
            continue
        for k in range(i - 1, max(-1, i - 16), -1):
            if voiced[k] or level[k] < center_db - 20:
                break
            burst[k] = hiss[k] * high[i]
    attack = gaussian_filter1d(burst, 1.1, mode="constant") * strength * MAX_BAND_DB
    return envelope(loud), np.maximum(envelope(MAX_BAND_DB * bright), attack)


def soften_phrases(voices, strength):
    """Đo mốc theo chính giọng đọc. Trả về các cụm và mức giảm tối đa từng cụm."""
    if not 0 <= strength <= 1:
        raise ValueError("Độ mềm phải nằm trong khoảng 0 đến 1.")
    if strength == 0:
        return voices, []
    tracks = [_track(v) for v in voices]
    voiced = [(t.hz[t.voiced], t.level[t.voiced]) for t in tracks if t is not None]
    if sum(len(hz) for hz, _ in voiced) < 25:
        return voices, []
    center_hz, center_db = (float(np.median(np.concatenate(values))) for values in zip(*voiced))
    result, edits = list(voices), []
    for i, (voice, track) in enumerate(zip(voices, tracks)):
        if track is None:
            continue
        level, presence = _reductions(track, center_hz, center_db, strength)
        if max(level.max(), presence.max()) < 0.15:
            continue
        positions = np.arange(len(voice))
        knots = np.r_[0, track.centers, len(voice) - 1]

        def gain(amounts):
            return np.interp(positions, knots, 10 ** (-np.r_[0, amounts, 0] / 20))

        # Lọc hai chiều để không làm dịch pha. Giữ nguyên khoảng im tuyệt đối.
        out = ((voice - track.band * (1 - gain(presence))) * gain(level)).astype(voice.dtype)
        out[voice == 0] = 0
        if not np.all(np.isfinite(out)) or np.max(np.abs(out)) > np.max(np.abs(voice)) + 1e-6:
            continue
        result[i] = out
        edits.append({"phrase": i + 1, "level_db": round(float(level.max()), 2),
                      "presence_db": round(float(presence.max()), 2)})
    return result, edits


def soften_saved_wav(path, strength):
    """Tạo bản nghe thử từ WAV của dự án. Đọc đúng biên cụm đã ghi trong JSON."""
    from pathlib import Path
    from uuid import uuid4

    import soundfile as sf

    from schemas import Job

    path = Path(path)
    if path.suffix.lower() != ".wav":
        raise ValueError("Hãy chọn WAV của dự án kèm JSON cùng tên.")
    job = Job.load(str(path.with_suffix(".json")))
    if job.job_id != path.stem:
        raise ValueError("Mã phiên trong JSON không khớp WAV.")
    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim != 1 or sr != SR or not len(audio) or not np.isfinite(audio).all():
        raise ValueError("Cần WAV mono 48 kHz hợp lệ.")
    cursor, spans = 0, []
    for event in job.pause_events:
        start, end = event["start"], event["end"]
        if not (event["left"] == cursor < start <= end < len(audio)):
            raise ValueError("Biên cụm trong JSON không khớp WAV.")
        spans.append((cursor, start))
        cursor = end
    spans.append((cursor, len(audio)))
    if job.phrase_plan and len(spans) != len(job.phrase_plan):
        raise ValueError("Thiếu biên cụm của bài thơ.")
    voices, edits = soften_phrases([audio[a:b] for a, b in spans], strength)
    for (a, b), voice in zip(spans, voices):
        audio[a:b] = voice
    folder = path.parent / "softness"
    folder.mkdir(exist_ok=True)
    out = folder / f"{path.stem}_mem_{strength:g}_{uuid4().hex[:8]}.wav"
    sf.write(out, audio, SR, subtype=sf.info(path).subtype)
    return out, edits


if __name__ == "__main__":
    import argparse

    from schemas import DEFAULT_SOFTNESS

    parser = argparse.ArgumentParser(description="Làm dịu một WAV có sẵn của dự án. Giữ nguyên bản gốc.")
    parser.add_argument("wav", help="WAV có tệp JSON cùng tên")
    parser.add_argument("--softness", type=float, default=DEFAULT_SOFTNESS, help="Mức làm mềm từ 0 đến 1")
    args = parser.parse_args()
    try:
        output, changes = soften_saved_wav(args.wav, args.softness)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(f"Đã chỉnh lực {len(changes)} cụm.")
    print(output.resolve())
