"""Lưu từng phép đo, điều khiển dừng và công bố đúng bản thu đã chọn."""
import shutil
from pathlib import Path

from agents import a4_planner
from schemas import Job


def record_round(job: Job, max_retries: int | None) -> Job:
    job.stop_reason = a4_planner.stop_reason(job, max_retries)
    job.converged = job.stop_reason == "converged"
    # Tạo bản chụp độc lập, kể cả khi các bước sau cập nhật job tại chỗ.
    snapshot = job.model_dump(mode="json", include={
        "plan_params", "pause_offsets_ms", "audio_path", "style_score", "eval_detail", "rhythm_detail",
        "pause_events", "converged", "stop_reason",
    })
    snapshot["round"] = job.retries + 1
    job.round_history.append(snapshot)
    return job


def _rank(snapshot):
    # Thứ tự ưu tiên: đạt dung sai, đủ phép đo, sai lệch lớn nhất thấp, điểm A6 cao.
    deltas = [row["delta"] for row in snapshot["rhythm_detail"].values()]
    worst = max((row.get("max_abs_error") or abs(row["delta"])
                 for row in snapshot["rhythm_detail"].values() if row["delta"] is not None),
                default=float("inf"))
    return (not snapshot["converged"], not deltas or None in deltas, worst,
            -(snapshot["style_score"] or 0.0))


def publish_best(job: Job) -> Job:
    best = min(job.round_history, key=_rank)
    job.best_style_round = max(job.round_history, key=lambda r: r["style_score"] or 0.0)["round"]
    job.pause_offsets_ms = best.get("pause_offsets_ms", [])
    for key in ("plan_params", "style_score", "eval_detail", "rhythm_detail", "pause_events"):
        setattr(job, key, best[key])
    job.best_round = best["round"]
    job.converged = best["converged"]
    source = Path(best["audio_path"])
    out = Path("outputs") / f"{job.job_id}.wav"
    tmp = source.parent / "selected.tmp"
    shutil.copyfile(source, tmp)
    tmp.replace(out)
    out.with_name(f"{job.job_id}_poem.txt").write_text(job.verified_text or "", encoding="utf-8")
    job.audio_path = str(out)
    return job
