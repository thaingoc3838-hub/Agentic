"""Giảm khoảng im kéo dài giữa các tiếng trong một cụm VieNeu, trước khi ghép thơ."""
import re

import numpy as np

FRAME_MS = 5
REVIEW_MS = 250
MAX_CUT_MS = 500
GUARD_MS = 45


def _levels(samples, sr):
    frame = max(1, round(sr * FRAME_MS / 1000))
    blocks = np.pad(samples, (0, -len(samples) % frame)).reshape(-1, frame)
    rms = np.sqrt(np.mean(blocks ** 2, axis=1))
    peak = float(rms.max(initial=0))
    return frame, rms / peak if np.isfinite(peak) and peak >= 1e-5 else np.zeros_like(rms)


def _gaps(samples, sr):
    """Đo theo khung RMS, chỉ xét khoảng có tiếng ở cả hai phía."""
    frame, levels = _levels(samples, sr)
    active = np.flatnonzero(levels >= 10 ** (-36 / 20))
    for i in np.flatnonzero(np.diff(active) > REVIEW_MS / FRAME_MS):
        yield int(active[i] + 1), int(active[i + 1]), frame, levels


def _typical_pause(voices, sr):
    """Trung vị các quãng im ngắn giữa tiếng. Bỏ các khe rất ngắn bên trong âm."""
    gaps = []
    for voice in voices:
        _, levels = _levels(voice, sr)
        active = np.flatnonzero(levels >= 10 ** (-36 / 20))
        lengths = (np.diff(active) - 1) * FRAME_MS
        gaps.extend(lengths[(lengths >= 50) & (lengths < REVIEW_MS)])
    if len(gaps) < 5:
        return None
    return int(np.clip(np.median(gaps), 100, 200))


def _safe_join(start, end, levels, syllables, typical_ms):
    """Chỉ lấy phần giữa đủ yên, chừa cả hai mép và một khung nối mềm."""
    if typical_ms is None:
        # Đoạn ngắn thiếu mẫu. Dựa vào thời lượng có tiếng và ưu tiên giữ nhịp chậm.
        ms_per_syllable = np.count_nonzero(levels >= 10 ** (-36 / 20)) * FRAME_MS / syllables
        if (end - start) * FRAME_MS < ms_per_syllable:
            return None
        typical_ms = np.clip(.65 * ms_per_syllable, 160, 230)
    elif (end - start) * FRAME_MS < 2 * typical_ms:
        return None
    keep = round(typical_ms / FRAME_MS)
    strong = levels >= 10 ** (-24 / 20)
    if strong[max(0, start-30):start].sum() < 4 or strong[end:end+30].sum() < 4:
        return None
    guard = GUARD_MS // FRAME_MS
    quiet = levels[start + guard:end - guard] < 10 ** (-55 / 20)
    edges = np.diff(np.r_[0, quiet.astype(int), 0])
    runs = zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1))
    left, right = max(runs, key=lambda p: p[1] - p[0], default=(0, 0))
    remove = int(min(end - start - keep, MAX_CUT_MS // FRAME_MS, right - left - 1))
    if remove < 8:
        return None
    pos = int(start + guard + left + (right - left - remove - 1) // 2)
    return pos, remove


def shorten_internal_pauses(voice, text, sr, typical_ms=None):
    """Giữ nguyên cụm dài, có dấu ngắt hoặc thiếu bằng chứng. Không sửa mảng cache."""
    if not 2 <= len(text.split()) <= 6 or re.search(r"[,;:.!?…/—–]", text):
        return voice, []
    cursor, pieces, edits = 0, [], []
    for start, end, frame, levels in _gaps(voice, sr):
        join = _safe_join(start, end, levels, len(text.split()), typical_ms)
        if join is None:
            continue
        pos, remove = join
        a, b = pos * frame, (pos + remove) * frame
        fade = np.linspace(0, 1, frame, dtype=voice.dtype)
        pieces.extend((voice[cursor:a], voice[a:a+frame] * (1-fade) + voice[b:b+frame] * fade))
        cursor = b + frame
        edits.append({"start_ms": start * FRAME_MS, "gap_ms": (end-start) * FRAME_MS,
                      "removed_ms": remove * FRAME_MS})
    if not edits:
        return voice, []
    return np.concatenate([*pieces, voice[cursor:]]), edits


def prepare_phrases(voices, plan, sr):
    if len(voices) != len(plan):
        raise ValueError("Số cụm giọng khác kịch bản.")
    typical_ms = _typical_pause(voices, sr)
    result, edits = [], []
    for index, (samples, (text, _)) in enumerate(zip(voices, plan), 1):
        out, changes = shorten_internal_pauses(samples, text, sr, typical_ms)
        result.append(out)
        edits.extend(dict(item, phrase=index) for item in changes)
    return result, edits


def measure_internal_gaps(audio, sr, events):
    """Đo lại từng cụm trên WAV thành phẩm. Không tính khoảng nghỉ do A5 chèn."""
    spans = [(e["left"], e["start"]) for e in events]
    spans.append((events[-1]["end"] if events else 0, len(audio)))
    result = []
    for index, (lo, hi) in enumerate(spans, 1):
        for start, end, frame, _ in _gaps(audio[lo:hi], sr):
            result.append({"phrase": index, "time_ms": round(1000 * (lo + start * frame) / sr, 2),
                           "gap_ms": (end - start) * FRAME_MS})
    return result
