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


# Ưu tiên nhịp quen thuộc khi không có dấu hiệu ngắt sai cụm nghĩa.
_CUTS = {("luc_bat", 6): (3, 2, 4), ("luc_bat", 8): (4, 2, 6, 3, 5),
         ("that_ngon", 7): (4, 3)}
_NUMBERS = set("một hai ba bốn năm sáu bảy tám chín mười trăm nghìn ngàn vạn".split())
_PREFIX = set("những các mọi mỗi từng mấy chiếc chẳng chưa không rất vẫn đang sẽ đã và của như".split())
_COMPOUNDS = {
    "trang trọng", "đầu lòng", "sắc sảo", "mặn mà", "dịu dàng", "nghiêng nước", "nghiêng thành",
    "đầy đặn", "đoan trang", "nở nang", "tinh thần", "thanh xuân", "thiên nhiên", "quê hương",
    "đất nước", "dòng sông", "bầu trời", "mặt trời", "sương khói", "mênh mông", "bâng khuâng",
    "lặng lẽ", "long lanh", "xa xôi", "trăng vàng", "tình yêu", "chúng ta", "bao giờ",
}


def _preferred_cut(words, poem_type):
    """Luật từ vựng cục bộ. Không tách số từ, từ ghép và tên riêng khi có lựa chọn khác."""
    candidates = _CUTS.get((poem_type, len(words)), ())
    for cut in candidates:
        a, b = words[cut - 1:cut + 1]
        left, right = a.casefold(), b.casefold()
        if (left in _PREFIX or (left in _NUMBERS and right not in _NUMBERS)
                or f"{left} {right}" in _COMPOUNDS or left == right
                or (a.istitle() and b.istitle())):
            continue
        return cut
    return None


def split_line(line: str, poem_type: str, even_rhythm: bool = True, *,
               semantic: bool = True) -> tuple[list[str], str]:
    # Ưu tiên chỗ ngắt do người viết đánh dấu để tránh cắt ngang cụm nghĩa.
    # Dấu / đứng riêng là nhịp người đọc đặt. Không tách các ngày dạng 1/5.
    separator = r"[,;:]|(?<=\s)/(?=\s)" if semantic else r"[,;:]"
    clauses = [p.strip(" .!?…") for p in re.split(separator, line)]
    clauses = [p for p in clauses if p]
    if len(clauses) == 1 and even_rhythm:
        words = clauses[0].split()
        if semantic:
            cut = _preferred_cut(words, poem_type)
        else:
            # Phát lại đúng kịch bản của cache lập trước khi có luật cụm nghĩa.
            cut = _CUTS.get((poem_type, len(words)), (None,))[0]
        if cut:
            return [" ".join(words[:cut]), " ".join(words[cut:])], "pause_half_ms"
    return clauses, "pause_clause_ms"


def plan_phrases(text: str, poem_type: str, even_rhythm: bool = True, *,
                 semantic: bool = True) -> list[tuple[str, str]]:
    """Mỗi cụm kèm loại nghỉ theo sau. Không tạo khoảng lặng sau cụm cuối."""
    stanzas = []
    for block in re.split(r"\n[ \t]*\n+", text.replace("\r\n", "\n").strip()):
        lines = []
        for line in block.splitlines():
            clean = re.sub(r"\(\s*\d+\s*\)|\[\?\]", "", line).strip()
            chunks, kind = split_line(clean, poem_type, even_rhythm, semantic=semantic)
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
