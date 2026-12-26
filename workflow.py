"""workflow.py - Điều phối quy trình Multi-Agent bằng LangGraph.

Kiến trúc bao gồm:
- Node A1: Vision & OCR (LangChain Multimodal)
- Node A2: Verifier & Sửa lỗi thơ (LangChain Structured Output)
- [Human-in-the-Loop]: Điểm dừng can thiệp duyệt/chỉnh sửa thơ trước khi sang TTS
- Node A4_init: Khởi tạo tham số nhịp điệu & phân tích cảm xúc (Speech Rate & Pitch)
- Node A5: Tổng hợp giọng đọc TTS (VieNeu + Librosa Post-processing)
- Node A6: Đánh giá độ tương đồng phong cách
- Node A4_revise: Tự động phản biện & tinh chỉnh tham số (Agentic Loop)
- Node A7: Tải lên Google Drive
"""
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

# Load biến môi trường ngay từ đầu để LangSmith Tracing được kích hoạt
load_dotenv()

from langgraph.graph import StateGraph, START, END

from agents import a1_vision, a2_verifier, a4_planner, a5_run, a6_eval, a7_drive
from agents.feedback import publish_best, record_round
from schemas import DEFAULT_SOFTNESS, Job, Status

MAX_RETRIES = max(0, int(os.getenv("MAX_STYLE_RETRIES", "3")))


# ---------------- Các Nodes trong đồ thị ----------------
def node_a1_vision(job: Job) -> Job:
    print(f"\n[A1 Vision] Tiền xử lý ảnh & OCR chữ viết tay ({job.image_path})...", flush=True)
    job = a1_vision.run(job)
    job.save()
    return job


def node_a2_verifier(job: Job) -> Job:
    print("[A2] Nhận diện thể thơ và kiểm tra OCR...", flush=True)
    job = a2_verifier.run(job)
    job.save()
    return job


def node_human_review_cli(job: Job) -> Job:
    """Điểm dừng can thiệp duyệt thơ (Human-in-the-Loop) trên giao diện CLI."""
    if job.interactive:
        print("\n" + "=" * 50)
        print(" [HUMAN-IN-THE-LOOP] DUYỆT VĂN BẢN TRƯỚC KHI NGÂM THƠ")
        print(f" Thể thơ nhận diện: {job.poem_type.value}")
        if job.flags:
            print(" Cảnh báo lỗi:", job.flags)
        print("-" * 50)
        print(job.verified_text)
        print("=" * 50)
        choice = input("Bạn có muốn chỉnh sửa lại bài thơ? (Nhấn Enter để đồng ý, hoặc gõ 'e' để sửa): ").strip().lower()
        if choice == 'e':
            print("Nhập toàn bộ bài thơ (kết thúc bằng dòng chữ 'END'):")
            lines = []
            while True:
                line = input()
                if line.strip() == "END":
                    break
                lines.append(line)
            if any(line.strip() for line in lines):
                _apply_edits(job, "\n".join(lines))
            print("[Human-in-the-Loop] Đã cập nhật văn bản bài thơ.")
        job.status = Status.VERIFIED
        job.save()
    return job


def node_a4_initial(job: Job) -> Job:
    print("[A4 Planner] Khởi tạo nhịp điệu & phân tích cảm xúc bài thơ...", flush=True)
    try:
        job = a4_planner.initial_plan(job)
    except Exception as exc:
        job.errors.append(f"A4: {exc}")
        job.status = Status.FAILED
        job.save()
        return job
    print(f"    -> Cảm xúc chủ đạo: {job.emotion} (Tốc độ: {job.speech_rate}x, Cao độ: {job.pitch_shift:+0.1f}st)", flush=True)
    job.save()
    return job


def node_a5_synth(job: Job) -> Job:
    round_info = f"(Vòng chỉnh sửa {job.retries})" if job.retries > 0 else ""
    print(f"[A5 Synthesis] Tổng hợp giọng đọc TTS {round_info}...", flush=True)
    job = a5_run.run(job)
    job.save()
    return job


def node_a6_eval(job: Job) -> Job:
    print("[A6 Evaluation] Đánh giá phong cách âm thanh...", flush=True)
    job = a6_eval.run(job)
    if job.status != Status.FAILED:
        record_round(job, MAX_RETRIES)
        print(f"[A6] Điểm phong cách {job.style_score} | {job.stop_reason or 'retry'}", flush=True)
        pitch = job.eval_detail.get("pitch_hz_std", {})
        print(f"    F0 std: {pitch.get('value')} Hz | P90–P10: {pitch.get('span_st')} st "
              f"| Hệ số: {job.pitch_gain} | Đạt nhịp: {job.converged}", flush=True)
        print(f"    Trong cụm: rút ngắn {len(job.internal_pause_edits)} khoảng lặng, "
              f"còn {len(job.internal_gaps)} khoảng từ 250 ms", flush=True)
        for key, item in job.rhythm_detail.items():
            print(f"    {key}: {item['value']} ms, lệch {item['delta']} ms", flush=True)
    job.save()
    return job


def node_a4_revise(job: Job) -> Job:
    job.retries += 1
    print(f"[A4 Planner] Điều chỉnh nhịp hoặc biên độ ngữ điệu (Lần thử {job.retries}/{MAX_RETRIES})...", flush=True)
    job = a4_planner.revise(job)
    job.save()
    return job


def node_a7_drive(job: Job) -> Job:
    try:
        publish_best(job)
        if job.upload_drive and (Path("credentials.json").exists() or Path("token.json").exists()):
            job = a7_drive.run(job)
        else:
            job.status = Status.DONE
    except Exception as exc:
        job.errors.append(f"Xuất bản thu: {exc}")
        job.status = Status.FAILED
    job.save()
    return job


def route_after_evaluation(job: Job) -> str:
    if job.status == Status.FAILED:
        return "failed"
    return "finish" if job.stop_reason else "retry_tune"


def _after_step(job: Job) -> str:
    return "failed" if job.status == Status.FAILED else "ok"


def create_poetry_graph(after_review: bool = False):
    """CLI và web dùng chung đồ thị A5 → A6 → A4 hiệu chỉnh → A7."""
    graph = StateGraph(Job)
    if not after_review:
        graph.add_node("a1_vision", node_a1_vision)
        graph.add_node("a2_verifier", node_a2_verifier)
        graph.add_node("human_review", node_human_review_cli)
        graph.add_node("a4_initial", node_a4_initial)
        graph.add_edge(START, "a1_vision")
        graph.add_conditional_edges("a1_vision", _after_step, {"ok": "a2_verifier", "failed": END})
        graph.add_conditional_edges("a2_verifier", _after_step, {"ok": "human_review", "failed": END})
        graph.add_edge("human_review", "a4_initial")
        graph.add_conditional_edges("a4_initial", _after_step, {"ok": "a5_synth", "failed": END})
    else:
        graph.add_edge(START, "a5_synth")
    graph.add_node("a5_synth", node_a5_synth)
    graph.add_node("a6_eval", node_a6_eval)
    graph.add_node("a4_revise", node_a4_revise)
    graph.add_node("a7_drive", node_a7_drive)
    graph.add_conditional_edges("a5_synth", _after_step, {"ok": "a6_eval", "failed": END})
    graph.add_conditional_edges("a6_eval", route_after_evaluation, {
        "finish": "a7_drive", "retry_tune": "a4_revise", "failed": END,
    })
    graph.add_edge("a4_revise", "a5_synth")
    graph.add_edge("a7_drive", END)
    return graph.compile()


app_workflow = create_poetry_graph()
audio_workflow = create_poetry_graph(after_review=True)


def _invoke(graph, job: Job) -> Job:
    state = graph.invoke(job, config={"recursion_limit": 15 + 3 * MAX_RETRIES})
    return Job.model_validate(state)


def _new_id(image_path: str) -> str:
    return f"{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}_{Path(image_path).stem}"


def run_pipeline(image_path: str, speaker: str = "A", custom_ref_audio: str = None,
                 interactive: bool = False, upload_drive: bool = True,
                 keep_internal_pauses: bool = False, softness: float = DEFAULT_SOFTNESS) -> Job:
    return _invoke(app_workflow, Job(
        job_id=_new_id(image_path), image_path=image_path, speaker_id=speaker,
        custom_ref_audio=custom_ref_audio, interactive=interactive, upload_drive=upload_drive,
        keep_internal_pauses=keep_internal_pauses, softness=softness,
    ))


def step_until_human_review(image_path: str, speaker: str = "A", custom_ref_audio: str = None) -> Job:
    job = Job(job_id=_new_id(image_path), image_path=image_path,
              speaker_id=speaker, custom_ref_audio=custom_ref_audio)
    job = node_a1_vision(job)
    if job.status != Status.FAILED:
        job = node_a2_verifier(job)
    if job.status != Status.FAILED:
        job.status = Status.WAITING_HUMAN
        job.save()
    return job


def _apply_edits(job, text):
    if not text.strip():
        raise ValueError("Văn bản bài thơ không được để trống.")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    job.poem_type = a2_verifier.detect_poem_type(lines)
    job.flags = a2_verifier.flag_lines(lines, job.poem_type)
    job.verified_text = text


def resume_pipeline_after_review(job: Job, edited_text: str = None,
                                 custom_speech_rate: float = None,
                                 custom_pitch_shift: float = None,
                                 custom_ref_audio: str = None) -> Job:
    if job.status == Status.FAILED:
        return job
    if job.round_history or job.audio_path:
        # Một lần bấm chạy lại là một phiên riêng. Giữ nguyên dữ liệu phiên cũ.
        job = Job(job_id=_new_id(job.image_path), **job.model_dump(include={
            "image_path", "speaker_id", "custom_ref_audio", "upload_drive", "preprocessed_path",
            "raw_text", "verified_text", "title", "uncertain_words", "ocr_confidence",
            "emotion", "emotion_reasoning", "speech_rate", "pitch_shift", "keep_internal_pauses", "softness",
        }))
    if custom_ref_audio:
        job.custom_ref_audio = custom_ref_audio
    try:
        text = edited_text if edited_text is not None else job.verified_text or ""
        if text != job.verified_text:
            job.emotion = job.emotion_reasoning = None
        _apply_edits(job, text)
        job.status = Status.VERIFIED
        job = a4_planner.initial_plan(job)
        if custom_speech_rate is not None:
            job.speech_rate = custom_speech_rate
        if custom_pitch_shift is not None:
            job.pitch_shift = custom_pitch_shift
    except Exception as exc:
        job.errors.append(f"A4: {exc}")
        job.status = Status.FAILED
    job.save()
    if job.status == Status.FAILED:
        return job
    return _invoke(audio_workflow, job)
