"""main.py - Điểm khởi chạy pipeline Multi-Agent xử lý và trình diễn thơ Việt."""
import argparse
import sys
from dotenv import load_dotenv

# Luôn load biến môi trường đầu tiên để bật LangSmith Tracing
load_dotenv()

from schemas import DEFAULT_SOFTNESS, Status
from workflow import run_pipeline


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Đường dẫn ảnh bài thơ")
    parser.add_argument("speaker", nargs="?", choices=("A", "B"), default="A")
    parser.add_argument("--interactive", "-i", action="store_true")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--keep-internal-pauses", action="store_true")
    parser.add_argument("--softness", type=float, default=DEFAULT_SOFTNESS,
                        help="Làm mềm tiếng cao có lực mạnh từ 0 (tắt) tới 1.")
    args = parser.parse_intermixed_args()
    if not 0 <= args.softness <= 1:
        parser.error("--softness phải từ 0 đến 1.")
    img, spk, interactive = args.image, args.speaker, args.interactive

    print("=" * 60)
    print(" BẮT ĐẦU PIPELINE MULTI-AGENT (LANGGRAPH + LANGCHAIN)")
    print(f" Ảnh đầu vào      : {img}")
    print(f" Người ngâm       : {spk}")
    print(f" Human-in-the-Loop: {'BẬT (sẽ dừng duyệt bài thơ)' if interactive else 'TẮT (tự động 100%)'}")
    print("=" * 60)

    job = run_pipeline(img, spk, interactive=interactive, upload_drive=not args.local,
                       keep_internal_pauses=args.keep_internal_pauses, softness=args.softness)

    print("\n" + "=" * 60)
    print(" KẾT QUẢ THỰC THI PIPELINE")
    print("=" * 60)
    print(f" Trạng thái cuối: {job.status.value}")
    print(f" Thể thơ        : {job.poem_type.value}")
    print(f" Cảm xúc bài thơ: {job.emotion}")
    print(f" Tốc độ ngâm    : {job.speech_rate}x | Cao độ: {job.pitch_shift:+0.1f}st")
    print(f" Số dòng nghi ngờ: {len(job.flags)}")
    print(f" Số vòng lặp A4  : {job.retries}")
    print(f" Kết thúc vòng lặp: {job.stop_reason} | Đạt dung sai: {job.converged} | Bản chọn: {job.best_round}")
    print(f" Điểm phong cách : {job.style_score}")
    if job.best_round is not None:
        print(f" Độ mềm {job.softness:g} · Đã chỉnh lực {len(job.softness_edits)}/{len(job.phrase_plan)} cụm.")
        print(f" Đã rút ngắn {len(job.internal_pause_edits)} khoảng lặng trong cụm. "
              f"Còn {len(job.internal_gaps)} khoảng từ 250 ms cần nghe lại.")
    print(f" File audio sinh : {job.audio_path}")
    if job.drive_links:
        print(f" Google Drive    : {job.drive_links}")
    if job.errors:
        print(" Danh sách lỗi   :")
        for e in job.errors:
            print(f"   [!] {e}")
    print("=" * 60)

    if job.status == Status.FAILED:
        sys.exit(1)
