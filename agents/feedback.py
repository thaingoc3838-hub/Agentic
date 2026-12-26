"""Lưu từng phép đo, điều khiển dừng và công bố đúng bản thu đã chọn."""
import shutil
from pathlib import Path

from agents import a4_planner
from agents.a6_eval import SCORED
from schemas import Job


def record_round(job: Job, max_retries: int | None) -> Job:
    job.stop_reason = a4_planner.stop_reason(job, max_retries)
    job.converged = a4_planner.converged(job)
    job.pitch_improved = _pitch_progress(job)
    # Tạo bản chụp độc lập, kể cả khi các bước sau cập nhật job tại chỗ.
    snapshot = job.model_dump(mode="json", include={
        "plan_params", "pause_offsets_ms", "audio_path", "style_score", "eval_detail", "rhythm_detail",
        "internal_pause_edits", "internal_gaps", "softness_edits",
        "pause_events", "converged", "stop_reason", "pitch_gain", "pitch_center_hz", "pitch_improved",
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


def _pitch_progress(job):
    """So với bản đạt nhịp gốc trong chính phiên này, trước khi can thiệp F0."""
    base = next((r for r in job.round_history
                 if r["converged"] and r.get("pitch_gain", 1.0) == 1.0), None)
    if not base or job.pitch_gain <= 1.0:
        return False
    old = base["eval_detail"].get("pitch_hz_std", {})
    new = job.eval_detail.get("pitch_hz_std", {})
    if any(d.get(k) is None for d in (old, new)
           for k in ("value", "target", "median_hz", "span_st", "frames")):
        return False
    # Chặn tín hiệu mất nhiều khung hữu thanh, trôi tông, hoặc chỉ tăng do vài đỉnh F0.
    return (new["frames"] >= 0.9 * old["frames"]
            and 2 ** (-1.5 / 12) <= new["median_hz"] / old["median_hz"] <= 2 ** (1.5 / 12)
            and new["span_st"] >= old["span_st"] + 0.2
            and abs(new["value"] - new["target"]) <= abs(old["value"] - old["target"]) - 0.5)


def _select_round(history):
    base = min((r for r in history if r.get("pitch_gain", 1.0) == 1.0),
               key=_rank, default=None)
    if not base or not base["converged"]:
        return min(history, key=_rank)
    # Cùng số thành phần được chấm. Không thưởng cho bản làm mất khoảng nghỉ dài.
    eligible = [r for r in history if r["converged"] and r.get("pitch_improved")
                and len(r.get("internal_gaps", [])) <= len(base.get("internal_gaps", []))
                and r["style_score"] >= base["style_score"]
                and all((r["eval_detail"].get(k, {}).get("value") is None) ==
                        (base["eval_detail"].get(k, {}).get("value") is None) for k in SCORED)]
    return max(eligible, key=lambda r: (r["style_score"],
                                        r["eval_detail"]["pitch_hz_std"]["score"],
                                        -r["pitch_gain"]), default=base)


def publish_best(job: Job) -> Job:
    best = _select_round(job.round_history)
    job.best_style_round = max(job.round_history, key=lambda r: r["style_score"] or 0.0)["round"]
    job.pause_offsets_ms = best.get("pause_offsets_ms", [])
    for key in ("plan_params", "style_score", "eval_detail", "rhythm_detail", "pause_events"):
        setattr(job, key, best[key])
    job.pitch_gain = best.get("pitch_gain", 1.0)
    job.pitch_center_hz = best.get("pitch_center_hz")
    job.pitch_improved = best.get("pitch_improved", False)
    job.internal_pause_edits = best.get("internal_pause_edits", [])
    job.internal_gaps = best.get("internal_gaps", [])
    job.softness_edits = best.get("softness_edits", [])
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
