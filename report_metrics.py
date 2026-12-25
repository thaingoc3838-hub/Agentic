"""Bảng kết quả đọc từ CSV. Không thay số đo thiếu bằng số mô phỏng."""
import csv
from pathlib import Path
from statistics import mean, stdev


def metric_table(source=Path("experiments/quantitative_audio_analysis.csv")):
    data = []
    if source.is_file():
        with source.open(encoding="utf-8-sig", newline="") as stream:
            data = list(csv.DictReader(stream))
    result = []
    for group in ("Baseline TTS", "Proposed Agentic", "Reference Artist"):
        rows = [r for r in data if r["category"] == group]
        cells = []
        for key, digits in (("pause_short_ms_mean", 1), ("pause_long_ms_mean", 1), ("style_score", 3)):
            values = [float(r[key]) for r in rows if r.get(key)]
            if not values:
                cells.append("N/A")
                continue
            cell = f"{mean(values):.{digits}f}"
            if len(values) > 1:
                cell += f" ± {stdev(values):.{digits}f}"
            cells.append(cell)
        result.append((group, str(len(rows)), *cells))
    return result


def descriptive_rows():
    baseline, proposed, _ = metric_table()
    return [
        (metric, baseline[i], proposed[i], "Thống kê mô tả")
        for i, metric in enumerate(("Số bản", "Nghỉ ngắn (ms)", "Nghỉ dài (ms)", "Điểm A6"), start=1)
    ]
