"""a2_verifier.py - Tác nhân A2: kiểm lỗi, nhận diện thể thơ (M3) sử dụng LangChain."""
import hashlib
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

from schemas import Job, PoemType, Status

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
CACHE_DIR = Path("cache/verify")


# ---------------- Lớp 1: luật bằng code ----------------
def strip_line_numbers(text: str) -> str:
    """Bỏ số thứ tự dòng như (15), (20) do OCR đọc từ lề bài thơ."""
    return re.sub(r"[ \t]*\(\s*\d+\s*\)", "", text)


def split_stanzas(text: str) -> list[list[str]]:
    """Tách văn bản thành các khổ (ngăn cách bằng dòng trống)."""
    stanzas, cur = [], []
    for ln in text.splitlines():
        ln = ln.strip()
        if ln:
            cur.append(ln)
        elif cur:
            stanzas.append(cur)
            cur = []
    if cur:
        stanzas.append(cur)
    return stanzas


def count_syllables(line: str) -> int:
    """Tiếng Việt: mỗi tiếng cách nhau bằng dấu cách. Bỏ dấu câu và ký hiệu [?]."""
    clean = line.replace("[?]", " ")
    clean = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in clean)
    return len(clean.split())


def detect_poem_type(lines: list[str]) -> PoemType:
    counts = [count_syllables(ln) for ln in lines]
    if not counts:
        return PoemType.UNKNOWN
    n = len(counts)
    # Lục bát: các dòng xen kẽ 6 - 8
    if n >= 2 and all(c == (6 if i % 2 == 0 else 8) for i, c in enumerate(counts)):
        return PoemType.LUC_BAT
    # Thất ngôn: mọi dòng 7 tiếng (tứ tuyệt 4 dòng, bát cú 8 dòng)
    if all(c == 7 for c in counts) and n in (4, 8):
        return PoemType.THAT_NGON
    # Gần đúng: đa số dòng khớp thì vẫn nhận, dòng lệch sẽ bị gắn cờ
    if sum(c == 7 for c in counts) / n >= 0.75:
        return PoemType.THAT_NGON
    if n >= 2 and sum(c == (6 if i % 2 == 0 else 8) for i, c in enumerate(counts)) / n >= 0.75:
        return PoemType.LUC_BAT
    return PoemType.TU_DO


def flag_lines(lines: list[str], poem_type: PoemType) -> list[str]:
    """Gắn cờ dòng nghi OCR sai: lệch số tiếng hoặc còn dấu [?]."""
    flags = []
    for i, ln in enumerate(lines):
        c = count_syllables(ln)
        if "[?]" in ln:
            flags.append(f"Dòng {i+1}: có chữ chưa chắc chắn: {ln}")
        if poem_type == PoemType.THAT_NGON and c != 7:
            flags.append(f"Dòng {i+1}: {c} tiếng (thất ngôn cần 7): {ln}")
        if poem_type == PoemType.LUC_BAT:
            want = 6 if i % 2 == 0 else 8
            if c != want:
                flags.append(f"Dòng {i+1}: {c} tiếng (cần {want}): {ln}")
    return flags


# ---------------- Lớp 2: LLM sửa có kiểm soát (LangChain + Pydantic) ----------------
class ChangeItem(BaseModel):
    before: str = Field(description="Dòng gốc bị nghi ngờ")
    after: str = Field(description="Dòng sau khi sửa")


class VerificationOutput(BaseModel):
    text: str = Field(description="Toàn bộ văn bản sau khi sửa lỗi, giữ nguyên định dạng xuống dòng và các dòng không sửa")
    changes: list[ChangeItem] = Field(default_factory=list, description="Danh sách các dòng đã sửa")


SYSTEM_PROMPT = """Bạn là biên tập viên thơ Việt. Dưới đây là văn bản OCR từ bài thơ viết tay,
kèm danh sách dòng nghi ngờ. Nhiệm vụ: chỉ sửa các dòng nghi ngờ, và CHỈ khi chắc chắn
đó là lỗi nhận dạng (chữ bị đọc nhầm, thiếu dấu, dòng lệch số tiếng do đọc sót chữ).
Quy tắc:
1. KHÔNG sáng tác, KHÔNG viết lại cho hay hơn, KHÔNG đụng tới dòng không bị nghi ngờ.
2. Giữ nguyên số dòng, thứ tự dòng và các dòng trống giữa khổ.
3. Nếu không chắc, giữ nguyên dòng đó.
4. Với mỗi dòng đã sửa, ghi lại bản gốc và bản sửa."""

HUMAN_PROMPT = """Thể thơ dự đoán: {poem_type}

Văn bản OCR:
{text}

Dòng nghi ngờ:
{flags}"""


class QuotaExceeded(Exception):
    pass


def _call_llm(text: str, flags: list[str], poem_type: PoemType) -> dict:
    joined_flags = ":".join(flags)
    key_str = f"{poem_type.value}:{text}:{joined_flags}:{MODEL}"
    key = hashlib.sha256(key_str.encode("utf-8")).hexdigest()[:24]
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))   # 0 lượt API

    try:
        llm = ChatGoogleGenerativeAI(
            model=MODEL,
            temperature=0,
            api_key=os.getenv("GEMINI_API_KEY"),
        )
        structured_llm = llm.with_structured_output(VerificationOutput)
        prompt_tmpl = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPT),
            ("human", HUMAN_PROMPT),
        ])
        chain = prompt_tmpl | structured_llm
        output: VerificationOutput = chain.invoke({
            "poem_type": poem_type.value,
            "text": text,
            "flags": "\n".join(flags),
        })
        result = output.model_dump()
    except Exception as e:
        if "429" in str(e) or "ResourceExhausted" in type(e).__name__:
            raise QuotaExceeded("Hết hạn mức Gemini (429).") from e
        raise

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


# ---------------- Hàm chạy trong pipeline ----------------
def run(job: Job, use_llm: bool = True) -> Job:
    try:
        text = strip_line_numbers(job.raw_text or "")
        stanzas = split_stanzas(text)
        lines = [ln for st in stanzas for ln in st]

        if not lines:
            raise ValueError("Bài thơ rỗng sau khi làm sạch.")
        job.poem_type = detect_poem_type(lines)
        job.flags = flag_lines(lines, job.poem_type)

        verified = text
        uncertain = [f for f in job.flags if "[?]" in f]
        if use_llm and uncertain:               # không có dòng nghi ngờ thì khỏi gọi API
            result = _call_llm(text, uncertain, job.poem_type)
            verified = result.get("text", text)
            original, revised = text.strip().splitlines(), verified.strip().splitlines()
            if len(revised) != len(original) or any(
                bool(a.strip()) != bool(b.strip()) or ("[?]" not in a and a.strip() != b.strip())
                for a, b in zip(original, revised)
            ):
                job.errors.append("A2: Bản sửa đổi cấu trúc hoặc dòng chắc chắn, giữ nguyên OCR")
                verified = text

        job.verified_text = verified
        job.status = Status.VERIFIED
    except Exception as e:
        job.errors.append(f"A2: {type(e).__name__}: {e}")
        job.status = Status.FAILED
    return job
