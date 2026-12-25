"""Quy tắc chia thơ và ghép âm dùng chung giữa hai môi trường Python."""
import re
import numpy as np

SR = 48_000
# Dòng và khổ lấy mốc từ kho mẫu khi chạy qua A4. Ba mốc khác là lựa chọn thiết kế.
DEFAULT_PAUSES = {
    "pause_line_ms": 400, "pause_stanza_ms": 1800, "pause_couplet_ms": 1200,
    "pause_half_ms": 200, "pause_clause_ms": 80,
}
BOUNDS = {
    "pause_line_ms": (150, 700), "pause_stanza_ms": (800, 3500),
    "pause_couplet_ms": (500, 2200), "pause_half_ms": (60, 400),
    "pause_clause_ms": (20, 300),
}


def split_line(line: str, poem_type: str, even_rhythm: bool = True) -> tuple[list[str], str]:
    # Ưu tiên chỗ ngắt do người viết đánh dấu để tránh cắt ngang cụm nghĩa.
    clauses = [p.strip(" .!?…") for p in re.split(r"[,;:]", line)]
    clauses = [p for p in clauses if p]
    if len(clauses) == 1 and even_rhythm:
        words = clauses[0].split()
        n = len(words)
        cut = None
        if poem_type == "luc_bat" and n in (6, 8):
            cut = n // 2
        elif poem_type == "that_ngon" and n == 7:
            cut = 4
        if cut:
            return [" ".join(words[:cut]), " ".join(words[cut:])], "pause_half_ms"
    return clauses, "pause_clause_ms"


def plan_phrases(text: str, poem_type: str, even_rhythm: bool = True) -> list[tuple[str, str]]:
    """Mỗi cụm kèm loại nghỉ theo sau. Không tạo khoảng lặng sau cụm cuối."""
    stanzas = []
    for block in re.split(r"\n[ \t]*\n+", text.replace("\r\n", "\n").strip()):
        lines = []
        for line in block.splitlines():
            clean = re.sub(r"\(\s*\d+\s*\)|\[\?\]", "", line).strip()
            chunks, kind = split_line(clean, poem_type, even_rhythm)
            if chunks:
                lines.append((chunks, kind))
        if lines:
            stanzas.append(lines)
    plan = []
    for stanza in stanzas:
        for index, (chunks, kind) in enumerate(stanza, 1):
            boundary = "pause_line_ms"
            if index == len(stanza):
                boundary = "pause_stanza_ms"
            elif poem_type == "luc_bat" and index % 2 == 0:
                boundary = "pause_couplet_ms"
            plan.extend((chunk, kind) for chunk in chunks[:-1])
            plan.append((chunks[-1], boundary))
    if not plan:
        raise ValueError("Không có cụm thơ để tổng hợp.")
    plan[-1] = (plan[-1][0], "")
    return plan


def audible_edges(voice: np.ndarray, sr: int):
    """Biên hoạt động theo RMS từng khung 5 ms, ngưỡng -36 dB theo đỉnh của cụm."""
    frame = max(1, round(sr * 0.005))
    padded = np.pad(voice, (0, (-len(voice)) % frame))
    rms = np.sqrt(np.mean(padded.reshape(-1, frame) ** 2, axis=1))
    peak = float(rms.max(initial=0))
    if not np.isfinite(peak) or peak < 1e-5:
        return None
    indices = np.flatnonzero(rms >= peak * 10 ** (-36 / 20))
    return int(indices[0]) * frame, min(len(voice), (int(indices[-1]) + 1) * frame)


def trim_voice(samples: np.ndarray) -> np.ndarray:
    audio = np.asarray(samples, dtype=np.float32).reshape(-1)
    if not audio.size or not np.isfinite(audio).all():
        raise ValueError("Tín hiệu giọng trống hoặc không hợp lệ.")
    peak = float(np.max(np.abs(audio)))
    if peak < 1e-5:
        raise ValueError("TTS trả về một cụm im lặng.")
    active = np.flatnonzero(np.abs(audio) > peak * 0.01)
    margin = round(SR * 0.020)
    out = audio[max(0, active[0] - margin):active[-1] + 1 + margin].copy()
    # Làm mềm mép nối để tránh tiếng tách khi chuyển sang im lặng.
    n = min(round(SR * 0.004), len(out) // 2)
    if n:
        ramp = np.linspace(0, 1, n, dtype=np.float32)
        out[:n] *= ramp
        out[-n:] *= ramp[::-1]
    return out


def assemble(voices, plan, params, offsets=None):
    """Ghi biên cụm theo chỉ số mẫu ở tốc độ cuối cùng, phục vụ phép đo độc lập của A6."""
    if len(voices) != len(plan):
        raise ValueError("Số cụm giọng khác kịch bản.")
    if offsets and len(offsets) != len(voices) - 1:
        raise ValueError("Số hiệu chỉnh khác số ranh giới giữa các cụm.")
    cursor, parts, events = 0, [], []
    for i, (voice, (_, kind)) in enumerate(zip(voices, plan)):
        parts.append(voice)
        cursor += len(voice)
        if not kind:
            continue
        command = float(params[kind]) + (offsets[i] if offsets else 0)
        if offsets:
            lo, hi = BOUNDS[kind]
            command = min(max(command, lo), hi)
        gap = round(command * SR / 1000)
        events.append({"kind": kind, "command_ms": round(command, 2),
                       "left": cursor - len(voice), "start": cursor,
                       "end": cursor + gap, "right": cursor + gap + len(voices[i+1])})
        parts.append(np.zeros(gap, dtype=np.float32))
        cursor += gap
    audio = np.concatenate(parts)
    peak = float(np.max(np.abs(audio)))
    if peak > 0.99:
        audio *= 0.99 / peak
    return audio, events
