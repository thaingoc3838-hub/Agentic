"""a4_planner.py - Tác nhân A4: quyết định cảm xúc và điều chỉnh tham số trình diễn."""
import os
import json
import hashlib
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

from agents.a6_eval import reference_stats
from agents.intonation import MAX_GAIN
from agents.prosody import BOUNDS, DEFAULT_PAUSES, plan_phrases
from schemas import Job, Status

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
CACHE_DIR = Path("cache/planner")
TOL_MS = 30          # sai lệch quãng nghỉ chấp nhận được


class EmotionAnalysis(BaseModel):
    emotion: str = Field(description="Sắc thái cảm xúc chính (ví dụ: 'Trầm lắng, u hoài', 'Hào sảng, hào hùng', 'Trữ tình, tha thiết', 'Thanh tịnh, an yên')")
    reasoning: str = Field(description="Giải thích ngắn gọn lý do phân tích từ tứ thơ, từ ngữ")
    speech_rate: float = Field(default=1.0, description="Hệ số tốc độ ngâm thơ: buồn/trầm thường 0.90 - 0.95; hào sảng 1.05; tha thiết 0.95; bình thường 1.0")
    pitch_shift: float = Field(default=0.0, description="Dịch cao độ semitones: trầm buồn thường -1.0 đến -0.5st; hào sảng +0.5st; bình thường 0.0st")


EMOTION_PROMPT = """Bạn là chuyên gia thẩm bình và ngâm thơ Việt Nam.
Hãy đọc bài thơ sau đây và xác định sắc thái cảm xúc chủ đạo để điều phối giọng ngâm thơ:
- Thơ u buồn, hoài niệm, chia ly: giọng trầm lắng, tốc độ chậm rãi (speech_rate: 0.90 - 0.95, pitch_shift: -1.0 đến -0.5).
- Thơ tự hào, hào hùng, khí thế: giọng hào sảng, tốc độ nhanh hơn chút (speech_rate: 1.02 - 1.05, pitch_shift: +0.5).
- Thơ phong cảnh, trữ tình lãng mạn: giọng tha thiết, êm dịu (speech_rate: 0.95 - 0.98, pitch_shift: -0.3).
- Thơ trào phúng, tự nhiên: giọng trung tính (speech_rate: 1.0, pitch_shift: 0.0).

Văn bản bài thơ:
{text}
"""


def analyze_emotion(text: str) -> EmotionAnalysis:
    """Phân tích cảm xúc bài thơ qua LLM (có cache)."""
    key = hashlib.sha256((text + MODEL).encode("utf-8")).hexdigest()[:24]
    cache_file = CACHE_DIR / f"emotion_{key}.json"
    if cache_file.exists():
        cached = EmotionAnalysis.model_validate_json(cache_file.read_text(encoding="utf-8"))
        if cached.reasoning != "Mặc định do dự phòng":
            return cached

    try:
        llm = ChatGoogleGenerativeAI(
            model=MODEL,
            temperature=0.2,
            api_key=os.getenv("GEMINI_API_KEY"),
        )
        structured_llm = llm.with_structured_output(EmotionAnalysis)
        prompt_tmpl = ChatPromptTemplate.from_template(EMOTION_PROMPT)
        chain = prompt_tmpl | structured_llm
        result: EmotionAnalysis = chain.invoke({"text": text})
    except Exception:
        # Dự phòng khi lỗi mạng/quota: trả về phong cách trữ tình chuẩn
        return EmotionAnalysis(
            emotion="Trữ tình, êm đềm",
            reasoning="Mặc định do dự phòng",
            speech_rate=0.96,
            pitch_shift=-0.5
        )

    result.speech_rate = min(1.15, max(0.85, result.speech_rate))
    result.pitch_shift = min(2.0, max(-2.0, result.pitch_shift))
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return result


def initial_plan(job: Job) -> Job:
    """Khởi tạo tham số nhịp điệu + cảm xúc bài thơ."""
    st = reference_stats()
    if not (job.verified_text or "").strip():
        raise ValueError("Cần văn bản đã duyệt để lập kế hoạch.")
    if not (job.replay_of and job.phrase_plan):
        job.phrase_plan = plan_phrases(job.verified_text, job.poem_type.value)
    job.pause_targets = {
        **DEFAULT_PAUSES,
        "pause_line_ms": st["pause_short_ms_mean"]["target"],
        "pause_stanza_ms": st["pause_long_ms_mean"]["target"],
    }

    job.plan_params = job.pause_targets.copy()
    job.pause_offsets_ms = []
    job.pitch_gain, job.pitch_center_hz, job.pitch_improved = 1.0, None, False

    # Phân tích cảm xúc nếu chưa có
    if not job.emotion and job.verified_text:
        emo_res = analyze_emotion(job.verified_text)
        job.emotion = emo_res.emotion
        job.emotion_reasoning = emo_res.reasoning
        job.speech_rate = emo_res.speech_rate
        job.pitch_shift = emo_res.pitch_shift

    job.status = Status.PLANNED
    return job


def converged(job: Job) -> bool:
    """Mỗi ranh giới có số đo, mỗi nhóm đạt dung sai kể cả vị trí lệch nhất."""
    kinds = {event["kind"] for event in job.pause_events}
    return bool(kinds) and kinds == set(job.rhythm_detail) and all(
        d.get("delta") is not None and abs(d["delta"]) <= TOL_MS
        and (d.get("max_abs_error") or 0.0) <= TOL_MS
        for d in job.rhythm_detail.values()
    )


def next_params(job: Job) -> dict:
    params = job.plan_params.copy()
    for key, detail in job.rhythm_detail.items():
        delta = detail.get("delta")
        if delta is None or abs(delta) <= TOL_MS:
            continue
        lo, hi = BOUNDS[key]
        params[key] = round(min(max(params[key] - 0.8 * delta, lo), hi), 1)
    return params


def next_offsets(job: Job, params: dict) -> list[float]:
    """Bù riêng phần im ở mép hai cụm, giữ nguyên giọng đã sinh."""
    offsets = []
    for event in job.pause_events:
        key = event["kind"]
        observed = event.get("measured_ms")
        target = job.pause_targets.get(key)
        if observed is None or target is None:
            return job.pause_offsets_ms.copy()
        current = event.get("command_ms", job.plan_params[key])
        error = observed - target
        if abs(error) > TOL_MS or abs(job.rhythm_detail[key]["delta"]) > TOL_MS:
            lo, hi = BOUNDS[key]
            current = min(max(current - 0.8 * error, lo), hi)
        offsets.append(round(current - params[key], 2))
    return offsets


def next_pitch_gain(job: Job) -> float:
    """Chỉ thử mở rộng F0 sau khi đã giữ được một bản đạt nhịp."""
    pitch = job.eval_detail.get("pitch_hz_std", {})
    std, target = pitch.get("value"), pitch.get("target")
    if (not converged(job) or std is None or target is None or std <= 0
            or pitch.get("frames", 0) < 25 or not pitch.get("median_hz")
            or not pitch.get("span_st") or target - std <= 8.0):
        return job.pitch_gain
    # Tăng từ từ. Dừng khi đã đủ gần mục tiêu hoặc chạm biên an toàn.
    step = min(0.3, 0.5 * (target - std) / std)
    return round(min(MAX_GAIN, job.pitch_gain + step), 3)


def stop_reason(job: Job, max_retries: int | None) -> str | None:
    if not job.pause_events:
        return "no_pauses"
    if ({event["kind"] for event in job.pause_events} != set(job.rhythm_detail)
            or any(d.get("delta") is None for d in job.rhythm_detail.values())):
        return "missing_measurement"
    if converged(job):
        if (max_retries is None or job.retries < max_retries) and next_pitch_gain(job) > job.pitch_gain:
            return None
        return "converged"
    if max_retries is not None and job.retries >= max_retries:
        return "max_retries"
    params = next_params(job)
    offsets = next_offsets(job, params)
    previous = job.pause_offsets_ms or [0.0] * len(offsets)
    if params == job.plan_params and offsets == previous:
        return "at_bounds"
    return None


def revise(job: Job) -> Job:
    gain = next_pitch_gain(job)
    if gain > job.pitch_gain:
        if job.pitch_center_hz is None:
            job.pitch_center_hz = job.eval_detail["pitch_hz_std"]["median_hz"]
        job.pitch_gain = gain
        return job
    params = next_params(job)
    job.pause_offsets_ms = next_offsets(job, params)
    job.plan_params = params
    return job
