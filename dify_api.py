"""dify_api.py - FastAPI bridge cho phép Dify Cloud/Local gọi các tác nhân Python (A1, A4, A5, A6, A7).

Chạy server:
    uvicorn dify_api:app --host 0.0.0.0 --port 8000
"""
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from secrets import compare_digest
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

# Bảo đảm working directory luôn ở thư mục gốc dự án để đường dẫn tương đối (venv_tts, data/, profiles/) khớp
BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)
load_dotenv(BASE_DIR / ".env")

from agents import a1_vision, a2_verifier, a4_planner, a5_run, a6_eval, a7_drive  # noqa: E402
from schemas import DEFAULT_SOFTNESS, Job, PoemType, Status  # noqa: E402
from agents.feedback import record_round, publish_best
from agents.prosody import BOUNDS, plan_phrases

UPLOAD_DIR = Path("outputs/dify_uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
_ASYNC_JOBS: dict[str, dict] = {}
_ASYNC_LOCK = threading.Lock()

app = FastAPI(
    title="NCKH Agentic Poetry - Dify API Bridge",
    description="Cầu nối HTTP API giúp Dify gọi OpenCV (A1), VieNeu TTS (A5), Librosa Evaluator (A6) và Drive (A7).",
    version="1.0.0",
)


@app.middleware("http")
async def check_key(request: Request, call_next):
    key = os.getenv("DIFY_API_KEY")
    if key and request.url.path != "/health":
        supplied = request.headers.get("X-API-Key", "")
        if not compare_digest(supplied.encode(), key.encode()):
            return Response(status_code=401)
    return await call_next(request)


# ---------------- Request / Response Schemas ----------------
class PreprocessUrlRequest(BaseModel):
    image_url: str = Field(description="URL ảnh từ biến File của Dify")


class VerifyCodeRequest(BaseModel):
    raw_text: str = Field(description="Văn bản OCR thu được từ LLM")


class PlanInitRequest(BaseModel):
    verified_text: str = Field(description="Văn bản thơ đã kiểm duyệt")
    poem_type: Optional[str] = Field(default=None, description="Thể thơ: luc_bat, that_ngon, tu_do")


class SynthEvalRequest(BaseModel):
    model_config = {"allow_inf_nan": False}
    verified_text: str = Field(description="Văn bản thơ đã duyệt để ngâm")
    speaker_id: str = Field(default="A", description="Giọng ngâm: A hoặc B")
    emotion: str = Field(default="Trữ tình, êm đềm", description="Sắc thái cảm xúc từ LLM")
    speech_rate: float = Field(default=0.96, ge=0.5, le=2.0, description="Tốc độ ngâm (0.85 - 1.15)")
    pitch_shift: float = Field(default=-0.3, ge=-6.0, le=6.0, description="Dịch cao độ bán âm (-3.0 đến +3.0)")
    pause_line_ms: Optional[float] = Field(default=None, description="Thời gian ngắt giữa dòng (ms)")
    pause_stanza_ms: Optional[float] = Field(default=None, description="Thời gian ngắt giữa khổ (ms)")
    pause_couplet_ms: Optional[float] = None
    pause_clause_ms: Optional[float] = None
    pause_half_ms: Optional[float] = None
    keep_internal_pauses: bool = False
    softness: float = Field(default=DEFAULT_SOFTNESS, ge=0, le=1)
    job_id: Optional[str] = Field(default=None, description="Truyền lại job_id cũ nếu đang chạy vòng lặp Loop")
    retries: int = Field(default=0, ge=0, description="Số lần thử hiện tại trong vòng lặp Dify")
    poem_type: Optional[str] = Field(default=None, description="Tự nhận diện nếu bỏ trống")
    title: Optional[str] = Field(default=None, description="Tiêu đề bài thơ")


class DriveUploadRequest(BaseModel):
    job_id: str = Field(description="Mã job đã sinh audio thành công")


# ---------------- Helper Functions ----------------
def _safe_id(raw_id: Optional[str]) -> str:
    if raw_id:
        cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", raw_id)
        if cleaned:
            return cleaned
    return f"dify_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:6]}"


def _parse_poem_type(value: Optional[str], lines: list[str]) -> PoemType:
    if value:
        try:
            return PoemType(value)
        except ValueError:
            pass
    return a2_verifier.detect_poem_type(lines)


def _clamp(val: float, lo: float, hi: float) -> float:
    return min(max(float(val), lo), hi)


# ---------------- Endpoints ----------------
@app.get("/health")
def health_check():
    """Kiểm tra trạng thái server và môi trường TTS."""
    return {
        "status": "ok",
        "tts_python_exists": Path("venv_tts/Scripts/python.exe").exists(),
        "style_profile_exists": Path("profiles/style_features.json").exists(),
    }


@app.post("/api/preprocess")
async def preprocess_uploaded_image(file: UploadFile = File(...)):
    """Nhận file ảnh từ Dify HTTP Request (form-data), chạy OpenCV khử nghiêng + CLAHE, trả về PNG sạch."""
    suffix = Path(file.filename or "input.png").suffix or ".png"
    raw_path = UPLOAD_DIR / f"raw_{uuid4().hex[:8]}{suffix}"
    raw_bytes = await file.read(16 * 1024 * 1024 + 1)
    if len(raw_bytes) > 16 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ảnh vượt 16 MiB.")
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="File ảnh rỗng.")
    raw_path.write_bytes(raw_bytes)

    try:
        clean_path = a1_vision.preprocess(str(raw_path))
        clean_bytes = Path(clean_path).read_bytes()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi tiền xử lý ảnh: {e}") from e

    return Response(
        content=clean_bytes,
        media_type="image/png",
        headers={"Content-Disposition": 'inline; filename="clean_poem.png"'},
    )


@app.post("/api/preprocess-url")
def preprocess_image_by_url(req: PreprocessUrlRequest):
    """Tải ảnh từ URL của Dify File variable, chạy OpenCV preprocess và trả về ảnh PNG sạch."""
    import httpx

    try:
        url = httpx.URL(req.image_url)
        allowed = {host.strip().lower() for host in os.getenv("DIFY_IMAGE_HOSTS", "").split(",") if host.strip()}
        if url.scheme not in {"http", "https"} or url.host.lower() not in allowed:
            raise ValueError("Cấu hình DIFY_IMAGE_HOSTS cho máy chủ ảnh hoặc dùng /api/preprocess.")
        with httpx.Client(timeout=30.0, follow_redirects=False) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                payload = bytearray()
                for block in resp.iter_bytes():
                    payload.extend(block)
                    if len(payload) > 16 * 1024 * 1024:
                        raise ValueError("Ảnh vượt 16 MiB.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Không tải được ảnh từ URL: {e}") from e

    raw_path = UPLOAD_DIR / f"raw_{uuid4().hex[:8]}.png"
    raw_path.write_bytes(payload)
    try:
        clean_path = a1_vision.preprocess(str(raw_path))
        clean_bytes = Path(clean_path).read_bytes()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi tiền xử lý ảnh: {e}") from e

    return Response(
        content=clean_bytes,
        media_type="image/png",
        headers={"Content-Disposition": 'inline; filename="clean_poem.png"'},
    )


@app.post("/api/verify-rules")
def verify_poem_rules(req: VerifyCodeRequest):
    """Chạy kiểm định luật thơ bằng code (đếm âm tiết, phát hiện thể thơ và dòng nghi ngờ)."""
    text = a2_verifier.strip_line_numbers(req.raw_text or "")
    stanzas = a2_verifier.split_stanzas(text)
    lines = [ln for st in stanzas for ln in st]
    poem_type = a2_verifier.detect_poem_type(lines)
    flags = a2_verifier.flag_lines(lines, poem_type)
    return {
        "cleaned_text": text,
        "poem_type": poem_type.value,
        "line_count": len(lines),
        "stanza_count": len(stanzas),
        "flags": flags,
        "needs_llm_fix": any("[?]" in f for f in flags),
    }


@app.post("/api/plan-init")
def init_prosody_plan(req: PlanInitRequest):
    """Trả về tham số ngắt nghỉ khởi tạo từ Reference Gold Standard (profiles/style_features.json)."""
    st = a6_eval.reference_stats()
    lines = [ln.strip() for ln in req.verified_text.splitlines() if ln.strip()]
    poem_type = _parse_poem_type(req.poem_type, lines)
    return {
        "poem_type": poem_type.value,
        "pause_line_ms": round(float(st["pause_short_ms_mean"]["target"]), 1),
        "pause_stanza_ms": round(float(st["pause_long_ms_mean"]["target"]), 1),
        "target_short_ms": round(float(st["pause_short_ms_mean"]["target"]), 1),
        "target_long_ms": round(float(st["pause_long_ms_mean"]["target"]), 1),
    }


def _execute_synth_eval(req: SynthEvalRequest, forced_job_id: Optional[str] = None) -> dict:
    """Thực thi A5 (TTS) -> A6 (Eval) -> tính tham số A4 gợi ý vòng sau."""
    job_id = _safe_id(forced_job_id or req.job_id)
    lines = [ln.strip() for ln in req.verified_text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("Văn bản bài thơ không được rỗng.")

    job = Job(
        job_id=job_id,
        image_path="dify_workflow",
        speaker_id=req.speaker_id if req.speaker_id in ("A", "B") else "A",
        verified_text=req.verified_text,
        title=req.title,
        poem_type=_parse_poem_type(req.poem_type, lines),
        emotion=req.emotion.strip() or "Trung tính",
        speech_rate=_clamp(req.speech_rate, 0.7, 1.4),
        pitch_shift=_clamp(req.pitch_shift, -4.0, 4.0),
        retries=req.retries, keep_internal_pauses=req.keep_internal_pauses, softness=req.softness,
    )
    a4_planner.initial_plan(job)
    # Giữ các tham số mở rộng khi flow Dify cũ chỉ gửi lại hai mốc dòng/khổ.
    previous_path = Path("outputs") / f"{job_id}.json"
    if previous_path.exists() and Job.load(str(previous_path)).image_path != "dify_workflow":
        raise ValueError("job_id đã thuộc một phiên ngoài Dify.")
    if req.retries and previous_path.exists():
        previous = Job.load(str(previous_path))
        if (previous.image_path == "dify_workflow" and previous.round_history
                and previous.retries + 1 == req.retries and
                all(getattr(previous, k) == getattr(job, k) for k in
                    ("verified_text", "poem_type", "speaker_id", "speech_rate", "pitch_shift", "keep_internal_pauses", "softness"))):
            job.run_id = previous.run_id
            job.phrase_plan = previous.phrase_plan or plan_phrases(
                previous.verified_text, previous.poem_type.value, semantic=False
            )
            job.round_history = previous.round_history
            job.eval_rounds = previous.eval_rounds
            previous.plan_params = previous.round_history[-1]["plan_params"]
            previous.rhythm_detail = previous.round_history[-1]["rhythm_detail"]
            previous.pause_events = previous.round_history[-1]["pause_events"]
            previous.pause_offsets_ms = previous.round_history[-1].get("pause_offsets_ms", [])
            last = previous.round_history[-1]
            previous.eval_detail = last["eval_detail"]
            previous.pitch_gain = last.get("pitch_gain", 1.0)
            previous.pitch_center_hz = last.get("pitch_center_hz")
            a4_planner.revise(previous)
            job.pitch_gain, job.pitch_center_hz = previous.pitch_gain, previous.pitch_center_hz
            job.plan_params = previous.plan_params
            job.pause_offsets_ms = previous.pause_offsets_ms
    for key, bounds in BOUNDS.items():
        value = getattr(req, key)
        if value is not None:
            job.plan_params[key] = _clamp(value, *bounds)

    job = a5_run.run(job)
    if job.status == Status.FAILED:
        raise RuntimeError("; ".join(job.errors))

    job = a6_eval.run(job)
    if job.status == Status.FAILED:
        raise RuntimeError("; ".join(job.errors))

    record_round(job, max_retries=max(0, int(os.getenv("MAX_STYLE_RETRIES", "3"))))
    next_values = a4_planner.next_params(job)
    used_values = job.plan_params.copy()
    last_detail = job.rhythm_detail
    last_score = job.style_score
    last_eval = job.eval_detail
    publish_best(job)
    job.save()

    short_detail = last_eval.get("pause_short_ms_mean", {})
    long_detail = last_eval.get("pause_long_ms_mean", {})
    pitch_detail = last_eval.get("pitch_hz_std", {})

    return {
        "status": "DONE",
        "job_id": job.job_id,
        "style_score": job.style_score,
        "converged": job.converged,
        "stop_reason": job.stop_reason,
        "should_retry": job.stop_reason is None,
        "last_style_score": last_score,
        "pitch_gain": job.pitch_gain,
        "pitch_improved": job.pitch_improved,
        "internal_pause_edits": job.internal_pause_edits,
        "internal_gaps": job.internal_gaps,
        "softness": job.softness,
        "softness_edits": job.softness_edits,
        "selected_pitch_hz_std": job.eval_detail.get("pitch_hz_std", {}).get("value"),
        "last_pitch_gain": job.round_history[-1]["pitch_gain"],
        "best_round": job.best_round,
        "best_style_round": job.best_style_round,
        "rhythm_detail": last_detail,
        "used_params": used_values,
        "next_params": next_values,
        "pause_short_ms_mean": short_detail.get("value"),
        "pause_long_ms_mean": long_detail.get("value"),
        "pitch_hz_std": pitch_detail.get("value"),
        "delta_short_ms": short_detail.get("delta"),
        "delta_long_ms": long_detail.get("delta"),
        "used_pause_line_ms": used_values["pause_line_ms"],
        "used_pause_stanza_ms": used_values["pause_stanza_ms"],
        **{f"next_{k}": v for k, v in next_values.items()},
        "audio_path": job.audio_path,
        "audio_endpoint": f"/api/audio/{job.job_id}",
    }


@app.post("/api/synth-eval")
def synthesize_and_evaluate(req: SynthEvalRequest):
    """Chạy đồng bộ A5 (VieNeu TTS + Pitch/Time post-process) -> A6 (Librosa Eval)."""
    try:
        return _execute_synth_eval(req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/synth-eval-start")
def start_synth_eval_async(req: SynthEvalRequest):
    """Khởi chạy A5+A6 ở nền để tránh lỗi timeout tunnel (100s) đối với bài thơ dài."""
    job_id = _safe_id(req.job_id)
    with _ASYNC_LOCK:
        if _ASYNC_JOBS.get(job_id, {}).get("status") == "RUNNING":
            raise HTTPException(status_code=409, detail="Tác vụ này vẫn đang chạy.")
        _ASYNC_JOBS[job_id] = {"status": "RUNNING", "job_id": job_id}

    def _worker():
        try:
            res = _execute_synth_eval(req, forced_job_id=job_id)
            with _ASYNC_LOCK:
                _ASYNC_JOBS[job_id] = res
        except Exception as e:
            with _ASYNC_LOCK:
                _ASYNC_JOBS[job_id] = {"status": "FAILED", "job_id": job_id, "error": str(e)}

    threading.Thread(target=_worker, daemon=True).start()
    return {"status": "RUNNING", "job_id": job_id}


@app.get("/api/synth-eval-status/{job_id}")
def get_synth_eval_status(job_id: str):
    """Kiểm tra trạng thái tiến trình chạy nền của một job_id."""
    safe_id = _safe_id(job_id)
    with _ASYNC_LOCK:
        if safe_id in _ASYNC_JOBS:
            return _ASYNC_JOBS[safe_id]
    raise HTTPException(status_code=404, detail=f"Không tìm thấy tiến trình nền cho job_id={safe_id}")


@app.get("/api/audio/{job_id}")
def download_audio(job_id: str):
    """Trả về file WAV nhị phân để Dify HTTP Request tự động nhận diện thành Audio Player."""
    safe_id = _safe_id(job_id)
    wav_path = Path("outputs") / f"{safe_id}.wav"
    metadata = wav_path.with_suffix(".json")
    if not metadata.is_file() or Job.load(str(metadata)).image_path != "dify_workflow":
        raise HTTPException(status_code=404, detail="Không tìm thấy bản thu Dify.")
    if not wav_path.exists():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy audio cho job_id={safe_id}")
    return FileResponse(
        path=str(wav_path),
        media_type="audio/wav",
        filename=f"{safe_id}.wav",
        headers={"Content-Disposition": f'inline; filename="{safe_id}.wav"'},
    )


@app.post("/api/upload-drive")
def upload_to_drive(req: DriveUploadRequest):
    """Tải kết quả (audio + bài thơ) của job lên Google Drive qua Agent A7."""
    job_file = Path("outputs") / f"{_safe_id(req.job_id)}.json"
    if not job_file.exists():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy job {req.job_id}")
    if not Path("credentials.json").exists() and not Path("token.json").exists():
        return {"skipped": True, "reason": "Chưa cấu hình credentials.json / token.json", "drive_links": {}}

    job = Job.load(str(job_file))
    if job.image_path != "dify_workflow" or not job.audio_path or job.status == Status.FAILED:
        raise HTTPException(status_code=400, detail="Cần bản thu Dify đã đánh giá.")
    job = a7_drive.run(job)
    job.save()
    return {"skipped": False, "status": job.status.value, "drive_links": job.drive_links, "errors": job.errors}
