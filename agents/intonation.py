"""Tăng độ tương phản F0 của từng cụm VieNeu bằng PSOLA, không đổi nhịp."""
import numpy as np

from agents.prosody import SR, audible_edges

MAX_GAIN = 1.6
MAX_SHIFT_ST = 2.5


def _shift(times, freq, center, gain):
    # Làm trơn phần dịch, giữ nguyên chuyển động nhanh của thanh điệu gốc.
    # Không nội suy xuyên qua một khoảng vô thanh dài.
    from scipy.ndimage import gaussian_filter1d

    delta = 12 * np.log2(freq / center)
    for run in np.split(np.arange(len(times)), np.flatnonzero(np.diff(times) > 0.025) + 1):
        delta[run] = gaussian_filter1d(delta[run], 3.0, mode="nearest")
    offset = MAX_SHIFT_ST * np.tanh((gain - 1) * delta / MAX_SHIFT_ST)
    # Không đẩy giọng trầm xuống dưới vùng A6 đo được hoặc kéo cao các đỉnh bất thường.
    lower = np.minimum(0.0, 12 * np.log2(72 / freq))
    upper = np.maximum(0.0, 12 * np.log2(385 / freq))
    return np.clip(offset, lower, upper)


def expand_contour(voice, center, gain):
    """Luôn xử lý bản gốc trong cache. Giữ nguyên cụm quá ngắn hoặc thiếu F0."""
    if gain == 1.0 or len(voice) < 0.1 * SR:
        return voice
    if not 1 < gain <= MAX_GAIN or center is None or not 70 <= center <= 400:
        raise ValueError("Tham số điều chỉnh đường cao độ không hợp lệ.")
    import parselmouth as pm
    from parselmouth.praat import call

    sound = pm.Sound(voice, SR)
    manipulation = call(sound, "To Manipulation", 0.01, 65, 400)
    tier = call(manipulation, "Extract pitch tier")
    if call(tier, "Get number of points") < 8:
        return voice
    table = call(tier, "Down to TableOfReal", "Hertz")
    times, freq = call(table, "To Matrix").values.copy().T
    shifts = _shift(times, freq, center, gain)
    if np.max(np.abs(shifts)) < 0.05:
        return voice
    new = call("Create PitchTier", "contour", 0.0, sound.xmax)
    for t, hz in zip(times, freq * np.exp2(shifts / 12)):
        call(new, "Add point", t, hz)
    call([new, manipulation], "Replace pitch tier")
    changed = call(manipulation, "Get resynthesis (overlap-add)").values[0].astype(np.float32)
    if changed.shape != voice.shape or not np.isfinite(changed).all():
        raise ValueError("PSOLA trả về tín hiệu không hợp lệ.")
    # Trộn mềm với âm gốc ở hai mép để giữ phụ âm đầu, âm cuối và khoảng lặng.
    n = min(len(voice) // 2, round(0.06 * SR))
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    mix = np.clip(2 * ramp - 1, 0, 1)
    changed[:n] = (1 - mix) * voice[:n] + mix * changed[:n]
    tail = mix[::-1]
    changed[-n:] = (1 - tail) * voice[-n:] + tail * changed[-n:]
    # PSOLA có thể làm chìm phụ âm yếu dù độ dài cụm không đổi.
    # Giữ cụm gốc nếu một mép hoạt động dịch hơn một khung 5 ms.
    before, after = audible_edges(voice, SR), audible_edges(changed, SR)
    if not before or not after or any(abs(x - y) > round(SR * 0.005) for x, y in zip(before, after)):
        return voice
    return changed
