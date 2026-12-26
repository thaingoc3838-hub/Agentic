"""Bảng kết quả đọc từ CSV. Không thay số đo thiếu bằng số mô phỏng."""
import csv
from pathlib import Path
from statistics import mean, stdev


BASELINE = "Baseline TTS"
RHYTHM = "Agentic – Rhythm Only"
PITCH = "Agentic – Rhythm + Pitch"
FULL = "Full Agentic Pipeline"
ARTIST = "Reference Artist"
GROUPS = (BASELINE, RHYTHM, PITCH, FULL, ARTIST)


def metric_table(source=Path("experiments/quantitative_audio_analysis.csv")):
    data = []
    if source.is_file():
        with source.open(encoding="utf-8-sig", newline="") as stream:
            data = list(csv.DictReader(stream))
    result = []
    groups = GROUPS if data and "included" in data[0] else (BASELINE, "Proposed Agentic", ARTIST)
    for group in groups:
        rows = [r for r in data if r["category"] == group and r.get("included", "True") == "True"]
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
    table = {row[0]: row for row in metric_table()}
    baseline, proposed = table[BASELINE], table.get(FULL, table.get("Proposed Agentic"))
    return [
        (metric, baseline[i], proposed[i], "Thống kê mô tả")
        for i, metric in enumerate(("Số bản", "Nghỉ ngắn (ms)", "Nghỉ dài (ms)", "Điểm A6"), start=1)
    ]
