"""schemas.py - Cấu trúc dữ liệu trao đổi giữa các tác nhân trong pipeline."""
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


DEFAULT_SOFTNESS = 0.65


class Status(str, Enum):
    """Trạng thái của job, đi theo thứ tự các bước."""
    NEW = "NEW"
    PREPROCESSED = "PREPROCESSED"    # A1 xong tiền xử lý ảnh
    OCR_DONE = "OCR_DONE"            # A1 xong đọc chữ
    VERIFIED = "VERIFIED"            # A2 xong kiểm lỗi
    WAITING_HUMAN = "WAITING_HUMAN"  # Dừng chờ người dùng duyệt/chỉnh sửa
    PLANNED = "PLANNED"              # A4 xong kịch bản trình diễn & cảm xúc
    SYNTHESIZED = "SYNTHESIZED"      # A5 xong sinh audio
    EVALUATED = "EVALUATED"          # A6 xong chấm style
    DONE = "DONE"                    # A7 xong upload Drive
    FAILED = "FAILED"


class PoemType(str, Enum):
    LUC_BAT = "luc_bat"
    THAT_NGON = "that_ngon"
    TU_DO = "tu_do"
    UNKNOWN = "unknown"


# ---------- Đường style (A3) ----------
class Stat(BaseModel):
    mean: float
    std: float = 0.0


class StyleProfile(BaseModel):
    """Phong cách rút ra từ các file mp3 mẫu, lưu vào profiles/style_profile.json."""
    speaker_id: str = "A" 
    source_files: list[str] = Field(default_factory=list)
    speech_rate_syll_per_sec: Optional[Stat] = None
    pitch_hz: Optional[Stat] = None
    pause_line_ms: Optional[Stat] = None
    pause_stanza_ms: Optional[Stat] = None
    energy_db: Optional[Stat] = None
    description_vi: str = ""          # mô tả bằng lời (từ Gemini nghe audio)


# ---------- Kịch bản trình diễn (A4) ----------
class PerformanceLine(BaseModel):
    text: str
    rate: str = "-15%"                # tốc độ so với mặc định
    pitch: str = "-2st"               # cao độ so với mặc định
    pause_after_ms: int = 500
    emphasis: list[str] = Field(default_factory=list)


class PerformancePlan(BaseModel):
    lines: list[PerformanceLine] = Field(default_factory=list)


# ---------- Job: dữ liệu chạy xuyên suốt pipeline ----------
class Job(BaseModel):
    job_id: str
    run_id: str = Field(default_factory=lambda: uuid4().hex)
    interactive: bool = False
    upload_drive: bool = True
    replay_of: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    status: Status = Status.NEW

    # A1: ảnh
    image_path: str
    speaker_id: str = "A" 
    custom_ref_audio: Optional[str] = None   # Đường dẫn audio mẫu tự chọn (Zero-shot Voice Cloning)
    preprocessed_path: Optional[str] = None

    # A1: OCR
    raw_text: Optional[str] = None
    title: Optional[str] = None
    uncertain_words: list[str] = Field(default_factory=list)
    ocr_confidence: Optional[float] = None

    # A2: kiểm lỗi
    verified_text: Optional[str] = None
    poem_type: PoemType = PoemType.UNKNOWN
    flags: list[str] = Field(default_factory=list)   # các dòng nghi OCR sai

    # A4: kịch bản, nhịp điệu & sắc thái cảm xúc
    plan: Optional[PerformancePlan] = None
    emotion: Optional[str] = None                    # ví dụ: 'Trầm lắng, u hoài', 'Hào sảng, hào hùng', ...
    emotion_reasoning: Optional[str] = None          # lý do LLM nhận định cảm xúc
    speech_rate: float = 1.0                         # hệ số tốc độ (vd: 0.9 = chậm rãi, 1.05 = nhanh)
    pitch_shift: float = 0.0                         # dịch cao độ (semitones, vd: -1.0st, +0.5st)
    plan_params: dict = Field(default_factory=dict)  # tham số ngắt nghỉ (pause_line_ms, pause_stanza_ms)

    # Chỉ tiêu theo vị trí trong văn bản, tách khỏi điểm phong cách toàn bài.
    pause_targets: dict[str, float] = Field(default_factory=dict)
    pause_offsets_ms: list[float] = Field(default_factory=list)
    pitch_gain: float = Field(default=1.0, ge=1.0, le=1.6)
    pitch_center_hz: Optional[float] = None
    pitch_improved: bool = False
    best_style_round: Optional[int] = None
    phrase_plan: list[tuple[str, str]] = Field(default_factory=list)
    keep_internal_pauses: bool = False
    softness: float = Field(default=DEFAULT_SOFTNESS, ge=0, le=1)
    softness_edits: list[dict] = Field(default_factory=list)
    internal_pause_edits: list[dict] = Field(default_factory=list)
    internal_gaps: list[dict] = Field(default_factory=list)
    pause_events: list[dict] = Field(default_factory=list)
    rhythm_detail: dict[str, dict] = Field(default_factory=dict)
    round_history: list[dict] = Field(default_factory=list)
    best_round: Optional[int] = None
    stop_reason: Optional[str] = None
    converged: bool = False

    # A5: audio
    audio_path: Optional[str] = None

    # A6: đánh giá
    style_score: Optional[float] = None
    eval_detail: dict = Field(default_factory=dict)

    # A7: Drive
    drive_links: dict[str, str] = Field(default_factory=dict)

    # Theo dõi lỗi
    errors: list[str] = Field(default_factory=list)
    retries: int = 0
    eval_rounds: int = 0

    def save(self, folder: str = "outputs") -> Path:
        """Ghi state ra file JSON để chạy lại từ bước lỗi."""
        path = Path(folder) / f"{self.job_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(f".{uuid4().hex}.tmp")
        temp.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        temp.replace(path)
        return path

    @classmethod
    def load(cls, path: str) -> "Job":
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))
