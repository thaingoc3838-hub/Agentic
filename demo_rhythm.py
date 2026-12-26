"""Chạy A2 bằng luật và A4–A6 cục bộ với VieNeu đã cài, bỏ qua OCR, Gemini và Drive."""
import argparse
import os
from pathlib import Path
from uuid import uuid4


def main():
    from schemas import DEFAULT_SOFTNESS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--softness", type=float, default=DEFAULT_SOFTNESS,
                        help="Làm mềm tiếng cao có lực mạnh từ 0 (tắt) tới 1.")
    parser.add_argument("text_file", nargs="?", type=Path, default=Path("data/ground_truth/tho01.txt"))
    parser.add_argument("--speaker", choices=("A", "B"), default="A")
    parser.add_argument("--rate", type=float, default=1.0)
    parser.add_argument("--pitch", type=float, default=0.0)
    parser.add_argument("--replay", type=Path, help="JSON demo đã lưu để so nhịp trên đúng cụm giọng cũ")
    parser.add_argument("--keep-internal-pauses", action="store_true",
                        help="Chỉ đo, giữ nguyên các khoảng lặng trong cụm VieNeu.")
    args = parser.parse_args()
    if not 0 <= args.softness <= 1:
        parser.error("--softness phải từ 0 đến 1.")
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGCHAIN_TRACING="false")
    from agents import a2_verifier
    from schemas import Job, Status
    from workflow import resume_pipeline_after_review

    job = Job(job_id=f"demo_{args.text_file.stem}_{uuid4().hex[:10]}",
              image_path=str(args.text_file), speaker_id=args.speaker, upload_drive=False,
              raw_text=args.text_file.read_text(encoding="utf-8-sig"), emotion="Thiết lập ngoại tuyến",
              speech_rate=args.rate, pitch_shift=args.pitch, softness=args.softness,
              keep_internal_pauses=args.keep_internal_pauses)
    a2_verifier.run(job, use_llm=False)
    if args.replay:
        from shutil import copyfile
        from agents.a5_run import run_dir
        from agents.prosody import plan_phrases

        old = Job.load(str(args.replay))
        if not old.job_id.startswith("demo_") or old.custom_ref_audio or any(
            getattr(old, k) != getattr(job, k)
            for k in ("verified_text", "poem_type", "speaker_id", "speech_rate", "pitch_shift")
        ):
            raise SystemExit("Hãy dùng đúng demo, văn bản, giọng, tốc độ và cao độ ban đầu.")
        folder = run_dir(old).resolve()
        if not folder.is_relative_to(Path("outputs/runs").resolve()):
            raise SystemExit("Thư mục giọng không hợp lệ.")
        sources = list(folder.glob("voice_*.npz"))
        if len(sources) != 1:
            raise SystemExit("Không xác định được đúng bộ cụm giọng của demo.")
        run_dir(job).mkdir(parents=True, exist_ok=False)
        copyfile(sources[0], run_dir(job) / sources[0].name)
        job.replay_of = old.job_id
        job.phrase_plan = old.phrase_plan or plan_phrases(
            old.verified_text, old.poem_type.value, semantic=False
        )
    job = resume_pipeline_after_review(job)
    if job.status == Status.FAILED:
        raise SystemExit(" | ".join(job.errors))
    print(f"Lý do dừng: {job.stop_reason} | Chọn vòng {job.best_round}/{job.eval_rounds}")
    print(f"Đã rút ngắn {len(job.internal_pause_edits)} khoảng lặng trong cụm. "
          f"Còn {len(job.internal_gaps)} khoảng từ 250 ms cần nghe lại.")
    print(f"Độ mềm {job.softness:g} · Đã chỉnh lực {len(job.softness_edits)}/{len(job.phrase_plan)} cụm.")
    print(Path(job.audio_path).resolve())
    print(Path("outputs", f"{job.job_id}.json").resolve())


if __name__ == "__main__":
    main()
