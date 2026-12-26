"""Đo WAV theo nguồn, phiên bản vòng lặp và cặp đối chứng dùng chung giọng."""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path

import pandas as pd
import soundfile as sf

from agents.a3_style import analyze_file
from agents.continuity import measure_internal_gaps
from agents.a6_eval import measure_rhythm, reference_stats, score_features
from report_metrics import BASELINE, RHYTHM, PITCH, FULL, ARTIST, GROUPS
from schemas import Job

OUTPUTS = Path("outputs")
OTHER, ABLATION = "Other", "Ablation Study"
METRICS = ("pause_short_ms_mean", "pause_long_ms_mean", "speech_ratio", "pitch_hz_mean",
           "pitch_hz_std", "energy_db_mean", "style_score")
PAIR_FIELDS = ("verified_text", "poem_type", "speaker_id", "speech_rate", "pitch_shift", "pause_targets")
PAIR_METRICS = ("file", "round", "style_score", "pitch_hz_std", "pitch_span_st", "pitch_median_hz",
                "pitch_frames", "pause_short_ms_mean", "pause_long_ms_mean", "pauses", "measured",
                "max_error_ms", "converged", "internal_gap_count", "internal_gap_ms",
                "internal_gap_max_ms", "duration_s", "softness", "softened_phrases")


def read_metadata(wav):
    sidecar = wav.with_suffix(".json")
    if not sidecar.is_file():
        return {}
    try:
        raw = json.loads(sidecar.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict) or raw.get("job_id") != wav.stem:
            raise ValueError("job_id không khớp WAV")
        return raw
    except (OSError, ValueError) as exc:
        print(f"[Cảnh báo] {sidecar.name} • {exc}")
        return {}


def loop_version(meta):
    # Đọc JSON gốc trước khi Job điền các trường mặc định của phiên bản mới.
    rounds = meta.get("round_history")
    if not isinstance(rounds, list) or not rounds or not all(isinstance(r, dict) for r in rounds):
        return "unknown"
    if any("pitch_gain" in r for r in rounds):
        if any("internal_gaps" in r for r in rounds):
            return "rhythm_pitch_monitor" if meta.get("keep_internal_pauses") else "rhythm_pitch_continuity"
        return "rhythm_pitch"
    if all("rhythm_detail" in r and "pause_events" in r for r in rounds):
        return "rhythm_only"
    return "unknown"


def classify_audio_file(file_path: Path, meta=None) -> str:
    name = file_path.name.lower()
    if "custom_ref" in name:
        return "Ignore"
    if name in {"preset.wav", "exp_pc0.wav", "clone_a.wav", "clone_b.wav"}:
        return BASELINE
    if name.startswith(("exp_", "half", "listen_", "test_")):
        return ABLATION
    if meta is None:
        meta = read_metadata(file_path)
    if (meta.get("job_id") != file_path.stem or not isinstance(meta.get("verified_text"), str)
            or not meta["verified_text"].strip()
            or meta.get("status") not in ("DONE", "EVALUATED")
            or meta.get("style_score") is None):
        return OTHER
    source = Path(str(meta.get("image_path", "")))
    if source.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}:
        return FULL if meta.get("raw_text") and meta.get("eval_rounds") else OTHER
    if source.suffix.lower() == ".txt" or str(source) == "dify_workflow":
        version = loop_version(meta)
        if version.startswith("rhythm_pitch"):
            return PITCH
        return RHYTHM if version == "rhythm_only" else OTHER
    return OTHER


def _text_key(text):
    normalized = unicodedata.normalize("NFC", " ".join(text.casefold().split()))
    return hashlib.sha256(normalized.encode()).hexdigest()


def _record(feat, cat, stats):
    score, detail = score_features(feat, stats)
    return {**feat, "category": cat, "style_score": score,
            "delta_pause_short": detail["pause_short_ms_mean"].get("delta"),
            "delta_pause_long": detail["pause_long_ms_mean"].get("delta"),
            "delta_pitch_std": detail["pitch_hz_std"].get("delta"),
            "included": False, "exclusion": ""}


def _measure_pauses(job, wav):
    from agents.a4_planner import converged

    samples, sr = sf.read(wav, dtype="float32")
    job.rhythm_detail = measure_rhythm(samples, sr, job.pause_events, job.pause_targets)
    errors = [abs(e["measured_ms"] - job.pause_targets[e["kind"]])
              for e in job.pause_events if e.get("measured_ms") is not None]
    gaps = measure_internal_gaps(samples, sr, job.pause_events)
    return {"internal_gap_count": len(gaps),
            "internal_gap_ms": sum(g["gap_ms"] for g in gaps),
            "internal_gap_max_ms": max((g["gap_ms"] for g in gaps), default=0),
            "pauses": len(job.pause_events), "measured": len(errors),
            "max_error_ms": round(max(errors), 2) if errors else None, "converged": converged(job)}


def _measure_wav(wav, meta, cat, stats):
    row = _record(analyze_file(str(wav)), cat, stats)
    source = Path(str(meta.get("image_path", "")))
    poem = source.stem if source.suffix and re.fullmatch(r"tho\d+", source.stem, re.I) else ""
    row.update(poem=poem, loop_version=loop_version(meta), status=meta.get("status"),
               speaker=meta.get("speaker_id"), speech_rate=meta.get("speech_rate"),
               pitch_shift=meta.get("pitch_shift"), gain=meta.get("pitch_gain"),
               round=meta.get("best_round"), poem_type=meta.get("poem_type"),
               emotion=meta.get("emotion"), replay_of=meta.get("replay_of"),
               softness=meta.get("softness", 0), softened_phrases=len(meta.get("softness_edits") or []))
    single = (isinstance(meta.get("phrase_plan"), list) and len(meta["phrase_plan"]) == 1
              and meta.get("pause_events") == [])
    if cat in (RHYTHM, PITCH, FULL) and (meta.get("pause_events") or single):
        try:
            row.update(_measure_pauses(Job.model_validate(meta), wav))
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            print(f"[Cảnh báo] Không đo được nhịp của {wav.name} ({type(exc).__name__})")
            row["exclusion"] = "invalid_pause_data"
    return row


def _voice_digest(meta):
    root = (OUTPUTS / "runs").resolve()
    folder = (root / meta["job_id"] / meta["run_id"]).resolve()
    if not folder.is_relative_to(root):
        raise ValueError("Thư mục giọng không hợp lệ.")
    caches = list(folder.glob("voice_*.npz"))
    if len(caches) != 1 or not caches[0].resolve().is_relative_to(root):
        raise ValueError("Không tìm thấy duy nhất một cache VieNeu.")
    with caches[0].open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _pair(before, after, a, b):
    if (not after.get("replay_of") or after["replay_of"] != before.get("job_id")
            or before["job_id"] == after.get("job_id")
            or any(k not in before or before[k] != after.get(k) for k in PAIR_FIELDS)
            or (before.get("phrase_plan") and before["phrase_plan"] != after.get("phrase_plan"))
            or before.get("custom_ref_audio") or after.get("custom_ref_audio")
            or [e["kind"] for e in before["pause_events"]] != [e["kind"] for e in after["pause_events"]]):
        raise ValueError("Khác nguồn replay, văn bản, giọng, cấu hình hoặc vị trí nghỉ.")
    digest = _voice_digest(before)
    if digest != _voice_digest(after):
        raise ValueError("Cache VieNeu khác nhau.")
    if any(not r.get("pauses") or r["pauses"] != r["measured"] for r in (a, b)):
        raise ValueError("Thiếu số đo nhịp.")
    if any((a.get(k) is None) != (b.get(k) is None) for k in
           ("pause_short_ms_mean", "pause_long_ms_mean", "pitch_hz_std")):
        raise ValueError("Hai bản không có cùng các thành phần được chấm.")
    row = {k: b.get(k) for k in ("poem", "speaker", "speech_rate", "pitch_shift", "gain")}
    row["voice_sha256"] = digest
    for k in PAIR_METRICS:
        row[k + "_before"], row[k + "_after"] = a.get(k), b.get(k)
    row["delta_score"] = round(b["style_score"] - a["style_score"], 3)
    return row


def _latest_key(meta):
    return str(meta.get("created_at") or ""), str(meta.get("job_id") or "")


def match_pairs(rows, metadata, explicit=None):
    """Chọn theo độ phủ và ngày tạo, độc lập với điểm và việc bản mới có được chọn hay không."""
    seen, texts, pairs = set(), set(), []
    ids = explicit if explicit is not None else sorted(metadata, key=lambda k: _latest_key(metadata[k]), reverse=True)
    for tag in ids:
        after = metadata[tag]
        parent = after.get("replay_of")
        # Bảng gốc cô lập tác động của F0. Dùng --compare cho bản có bước xử lý khoảng lặng.
        if explicit is None and (rows[tag]["category"] != PITCH or not parent
                                 or after.get("status") != "DONE" or loop_version(after) != "rhythm_pitch"):
            continue
        try:
            if not isinstance(parent, str) or parent not in metadata:
                raise ValueError("Thiếu bản đối chứng.")
            if explicit is None and (rows[parent]["category"] != RHYTHM or metadata[parent].get("status") != "DONE"):
                raise ValueError("Bản đối chứng không thuộc phiên bản chỉ chỉnh nhịp.")
            before = metadata[parent]
            pair = _pair(before, after, rows[parent], rows[tag])
            config = (pair["speaker"], pair["speech_rate"], pair["pitch_shift"])
            key = (config, _text_key(after["verified_text"]))
            if pair["voice_sha256"] in seen or key in texts:
                raise ValueError("Trùng cache hoặc trùng bài trong cùng cấu hình.")
        except (OSError, KeyError, TypeError, ValueError) as exc:
            if explicit is not None:
                raise ValueError(f"{tag} • {exc}") from exc
            print(f"[Bỏ qua cặp] {tag} • {exc}")
            continue
        seen.add(pair["voice_sha256"])
        texts.add(key)
        pairs.append(pair)
    if not pairs:
        return pd.DataFrame(columns=["primary", "poem", "file_before", "file_after"])
    df = pd.DataFrame(pairs)
    cols = ["speaker", "speech_rate", "pitch_shift"]
    # Nếu bằng số bài, ưu tiên cấu hình đứng trước theo thứ tự từ điển.
    counts = df.groupby(cols, sort=True).size()
    primary = counts.idxmax()
    df["primary"] = (df[cols] == list(primary)).all(axis=1)
    return df.sort_values(["primary", "poem", "file_after"], ascending=[False, True, True])


def select_samples(rows, metadata, pairs):
    """Giữ mọi bản trong CSV chi tiết, giới hạn mỗi bài một lần trong từng nhóm."""
    selected = pairs.loc[pairs["primary"].astype(bool), ["file_before", "file_after"]]
    chosen = set(selected.to_numpy().flatten())
    seen = set()
    for tag in sorted(rows, key=lambda k: _latest_key(metadata[k]), reverse=True):
        rec, meta = rows[tag], metadata[tag]
        cat = rec["category"]
        if rec["exclusion"]:
            continue
        if cat not in GROUPS:
            reason = "missing_metadata" if not meta else "unknown_version"
            if meta and meta.get("status") not in ("DONE", "EVALUATED"):
                reason = "unfinished"
            elif meta and meta.get("style_score") is None:
                reason = "no_a6"
            rec["exclusion"] = "ablation" if cat == ABLATION else reason
            continue
        if not meta.get("stop_reason") and meta.get("status") == "EVALUATED":
            rec["exclusion"] = "pending"
            continue
        if cat in (RHYTHM, PITCH) and chosen:
            if rec["file"] not in chosen:
                rec["exclusion"] = "outside_primary_pairs"
                continue
        if cat in (FULL, RHYTHM, PITCH):
            # Một ảnh có thể có nhiều bản OCR, nhận diện theo mã bài nếu có.
            key = (cat, (rec["poem"].casefold() if cat == FULL and rec["poem"]
                         else _text_key(meta["verified_text"])))
            if key in seen:
                rec["exclusion"] = "repeat_poem"
                continue
            seen.add(key)
        rec["included"] = True


def collect_benchmark_data():
    stats = reference_stats()
    refs = json.loads(Path("profiles/style_features.json").read_text(encoding="utf-8"))
    records = [dict(_record(f, ARTIST, stats), included=True) for f in refs]
    rows, metadata = {}, {}
    for wav in sorted(OUTPUTS.glob("*.wav")):
        meta = read_metadata(wav)
        cat = classify_audio_file(wav, meta)
        if cat == "Ignore":
            continue
        row = _measure_wav(wav, meta, cat, stats)
        rows[wav.stem], metadata[wav.stem] = row, meta
        print(f"{wav.name} | {cat} | {row['style_score']:.3f}", flush=True)
    pairs = match_pairs(rows, metadata)
    select_samples(rows, metadata, pairs)
    df = pd.DataFrame(records + list(rows.values()))
    for col in ("pitch_frames", "round", "pauses", "measured", "internal_gap_count",
                "internal_gap_ms", "internal_gap_max_ms"):
        if col in df:
            df[col] = df[col].astype("Int64")
    return df, stats, pairs


def export_reports_and_csv(df, stats, exp_dir=Path("experiments")):
    exp_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = exp_dir / "figures"
    fig_dir.mkdir(exist_ok=True)
    df.to_csv(exp_dir / "quantitative_audio_analysis.csv", index=False, encoding="utf-8-sig")
    main = df[df["included"]]
    summary = []
    for cat in GROUPS:
        sub = main[main["category"] == cat]
        if sub.empty:
            continue
        row = {"Category": cat, "Sample Size (N)": len(sub), "files_total": int((df.category == cat).sum())}
        for metric in METRICS:
            vals = sub[metric].dropna()
            digits = 4 if metric == "style_score" else 3 if metric == "speech_ratio" else 2
            row[metric + "_n"] = len(vals)
            row[metric + "_mean"] = round(vals.mean(), digits)
            row[metric + "_std"] = round(vals.std(), digits)
            text = f"{vals.mean():.{digits}f}" if len(vals) else "N/A"
            if len(vals) > 1:
                text += f" ± {vals.std():.{digits}f}"
            row[metric + "_str"] = text
        summary.append(row)
    target = {"Category": "Target (Gold Standard)", "style_score_str": "1.0000", "pitch_hz_mean_str": "N/A"}
    target.update({k + "_str": str(round(v["target"], 4)) for k, v in stats.items()})
    table = pd.DataFrame(summary + [target])
    for col in table:
        if col.endswith("_n") or col in ("Sample Size (N)", "files_total"):
            table[col] = table[col].astype("Int64")
    table.to_csv(exp_dir / "quantitative_summary.csv", index=False, encoding="utf-8-sig")

    ablation_files = [
        ("exp_pc0.wav", 0, "Không ngắt câu (Clause=0ms)"),
        ("exp_pc80.wav", 80, "Ngắt nhẹ giữa vế (Clause=80ms)"),
        ("exp_pc200.wav", 200, "Ngắt rõ giữa vế (Clause=200ms)"),
        ("exp_couplet.wav", 150, "Luật ngắt nhịp câu đôi (Couplet=150ms)"),
        ("exp_pl350_pc80_pcp1000.wav", 80, "Tối ưu Line 350ms, Couplet 1000ms"),
        ("exp_pl400_pc80_pcp1500.wav", 80, "Line 400ms, Couplet 1500ms"),
        ("exp_pl400_pc80_pcp2000.wav", 80, "Line 400ms, Couplet 2000ms"),
        ("exp_pl400_pc150_pcp1000.wav", 150, "Line 400ms, Couplet 1000ms"),
    ]
    abl_rows = []
    for fname, pc_val, desc in ablation_files:
        match = df[df["file"] == fname]
        if not match.empty:
            r = match.iloc[0]
            abl_rows.append({
                "File": fname,
                "Clause Pause (ms)": pc_val,
                "Configuration": desc,
                "Pause Short (ms)": r["pause_short_ms_mean"],
                "Pause Long (ms)": r["pause_long_ms_mean"],
                "Pitch Std (Hz)": r["pitch_hz_std"],
                "Style Score": r["style_score"],
            })
    pd.DataFrame(abl_rows, columns=["File", "Clause Pause (ms)", "Configuration", "Pause Short (ms)",
                                    "Pause Long (ms)", "Pitch Std (Hz)", "Style Score"]).to_csv(
        exp_dir / "ablation_pause_clause.csv", index=False, encoding="utf-8-sig")
    return main, table, fig_dir


def write_pairs(pairs, report_dir):
    report_dir.mkdir(parents=True, exist_ok=True)
    pairs.to_csv(report_dir / "paired_scores.csv", index=False, encoding="utf-8-sig")
    if pairs.empty:
        print("Không có cặp cùng giọng đủ dữ liệu để đối chiếu.")
        return
    for (speaker, rate, shift), group in pairs.groupby(["speaker", "speech_rate", "pitch_shift"]):
        label = "chính" if group.primary.iloc[0] else "riêng"
        print(f"Nhóm {label} • {speaker} {rate}× {shift:+g} st • {len(group)} cặp | "
              f"Score {group.style_score_before.mean():.4f} -> {group.style_score_after.mean():.4f} | "
              f"F0 std {group.pitch_hz_std_before.mean():.2f} -> {group.pitch_hz_std_after.mean():.2f} Hz | "
              f"Nghỉ nội bộ ≥250 ms {group.internal_gap_count_before.sum()} -> {group.internal_gap_count_after.sum()}")


def compare_replays(paths, report_dir):
    stats = reference_stats()
    rows, metadata, ids = {}, {}, []
    for path in paths:
        after = read_metadata(path.with_suffix(".wav"))
        parent = after.get("replay_of")
        if (not isinstance(parent, str) or not parent.startswith("demo_") or Path(parent).name != parent
                or not path.stem.startswith("demo_") or path.resolve() != (OUTPUTS / path.name).resolve()
                or path.suffix.lower() != ".json"):
            raise ValueError(f"Cần JSON của demo --replay trong outputs • {path}")
        ids.append(path.stem)
        for tag in (parent, path.stem):
            if tag in rows:
                continue
            wav = OUTPUTS / (tag + ".wav")
            meta = read_metadata(wav)
            cat = classify_audio_file(wav, meta)
            if cat not in (RHYTHM, PITCH):
                raise ValueError(f"Thiếu phiên A4–A6 hợp lệ • {tag}")
            rows[tag] = _measure_wav(wav, meta, cat, stats)
            metadata[tag] = meta
    pairs = match_pairs(rows, metadata, explicit=ids)
    write_pairs(pairs, report_dir)
    from benchmark_charts import plot_pairs
    plot_pairs(pairs, report_dir / "figures")
    return pairs


def main():
    os.chdir(Path(__file__).resolve().parent)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", nargs="+", type=Path, metavar="REPLAY.json",
                        help="Đo từng bản demo --replay cùng WAV gốc.")
    parser.add_argument("--report-dir", type=Path, help="Chọn thư mục lưu báo cáo.")
    args = parser.parse_args()
    if args.compare:
        compare_replays(args.compare, args.report_dir or Path("outputs/benchmark_prosody"))
        return
    from benchmark_charts import generate_figures
    report_dir = args.report_dir or Path("experiments")
    df, stats, pairs = collect_benchmark_data()
    main_rows, table, fig_dir = export_reports_and_csv(df, stats, report_dir)
    write_pairs(pairs, report_dir)
    generate_figures(main_rows, stats, fig_dir, pairs, df)
    print(table[["Category", "Sample Size (N)", "style_score_str"]].to_string(index=False))
    print(f"Đã ghi báo cáo tại {report_dir.resolve()}")


if __name__ == "__main__":
    main()
