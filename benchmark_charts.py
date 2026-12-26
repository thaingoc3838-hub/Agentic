"""Biểu đồ của benchmark_audio. Các hình nhóm chỉ dùng các hàng included."""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
from report_metrics import GROUPS, BASELINE, RHYTHM, PITCH, FULL, ARTIST

INK, SUB, LINE = "#142E43", "#526779", "#DBE4EB"
OLD, NEW, TARGET = "#BD571D", "#007B72", "#87599D"
COLOR = {BASELINE: "#718197", RHYTHM: OLD, PITCH: NEW, FULL: "#265CA1", ARTIST: TARGET}
LABEL = {BASELINE: "TTS cơ sở", RHYTHM: "Chỉ nhịp", PITCH: "Nhịp + cao độ",
         FULL: "Từ ảnh đến WAV", ARTIST: "Nghệ sĩ"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.spines.left": False, "axes.spines.bottom": False,
                     "axes.labelcolor": SUB, "text.color": INK, "ytick.color": INK, "xtick.color": SUB,
                     "xtick.major.size": 0, "ytick.major.size": 0, "axes.titlecolor": INK})


def number(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


def _page(index, title, subtitle, height=5.6):
    fig = plt.figure(figsize=(12, height), facecolor="white")
    fig.text(.04, .935, f"NCKH  /  NGÂM THƠ TIẾNG VIỆT     •     HÌNH {index:02}", fontsize=9,
             fontweight="bold", color=NEW)
    fig.text(.04, .85, title, fontsize=18, fontweight="bold")
    fig.text(.04, .793, subtitle, fontsize=10, color=SUB)
    return fig


def _save(fig, folder, name, note):
    folder.mkdir(parents=True, exist_ok=True)
    fig.text(.04, .045, note, fontsize=9, color=SUB)
    fig.savefig(folder / name, dpi=300)
    plt.close(fig)


def _horiz(fig, box, labels):
    ax = fig.add_axes(box)
    ax.set_yticks(range(len(labels)), labels)
    ax.xaxis.set_major_formatter(lambda value, _: f"{value:g}".replace(".", ","))
    ax.set_ylim(len(labels) - .5, -.5)
    ax.grid(axis="x", color=LINE, linewidth=.8)
    ax.tick_params(pad=8)
    ax.set_axisbelow(True)
    return ax


def plot_pauses(df, stats, folder):
    fig = _page(1, "Phân bố thời gian nghỉ của từng nhóm",
                "Mỗi điểm là trung bình của một bản thu. Vạch trong hộp là trung vị, hai mép hộp là phân vị 25 và 75.")
    for n, (key, label) in enumerate([("pause_short_ms_mean", "Nghỉ ngắn"), ("pause_long_ms_mean", "Nghỉ dài")]):
        target = stats[key]["target"]
        values = [df.loc[df.category == g, key].dropna().to_numpy(float) for g in GROUPS]
        ticks = [f"{LABEL[g]}  ({len(v)})" for g, v in zip(GROUPS, values)]
        ax = _horiz(fig, [.18 + n * .49, .18, .292, .47], ticks)
        ax.set_title(f"{label} (ms)   ·   Mốc {target:g} ms", loc="left", weight="bold", pad=12, fontsize=11)
        ax.axvline(target, ls="--", lw=1.5, color=SUB)
        for i, (group, vals) in enumerate(zip(GROUPS, values)):
            if not len(vals):
                ax.text(.025, i, "Thiếu dữ liệu", transform=ax.get_yaxis_transform(), color=SUB, va="center")
                continue
            color = COLOR[group]
            ax.boxplot([vals], positions=[i], orientation="horizontal", manage_ticks=False,
                       widths=.54, patch_artist=True, showfliers=False,
                       boxprops=dict(facecolor=color+"20", edgecolor=color),
                       medianprops=dict(color=INK, linewidth=1.6), whiskerprops=dict(color=color),
                       capprops=dict(color=color))
            ax.scatter(np.sort(vals), i + np.sin(np.arange(len(vals)) * 2.4) * .15,
                       color=color, s=19, alpha=.8, zorder=3)
        ax.margins(x=.11)
    _save(fig, folder, "fig1_pause_distribution.png",
          "Số trong ngoặc là số bản có phép đo. Nghỉ ngắn từ 150 đến dưới 900 ms, nghỉ dài từ 900 ms. Đường đứt là mốc A6.")


def plot_f0(df, stats, folder):
    target = stats["pitch_hz_std"]["target"]
    fig = _page(2, "Độ biến thiên cao độ trong bản thu",
                f"Trung bình độ lệch chuẩn F0 của từng nhóm (Hz). Đường đứt là mốc A6 ở {number(target)} Hz.")
    vals = [df.loc[df.category == g, "pitch_hz_std"].dropna() for g in GROUPS]
    ax = _horiz(fig, [.195, .18, .585, .54], [f"{LABEL[g]}  ({len(v)})" for g, v in zip(GROUPS, vals)])
    ax.axvline(target, color=SUB, ls="--", lw=1.4)
    ax.set_xlim(0, max([target] + [v.mean() + (v.std() if len(v) > 1 else 0) for v in vals if len(v)]) * 1.08)
    for i, (g, v) in enumerate(zip(GROUPS, vals)):
        label = "Thiếu dữ liệu"
        if len(v):
            spread = v.std() if len(v) > 1 else None
            ax.errorbar(v.mean(), i, xerr=spread, color=COLOR[g], elinewidth=2.4, capsize=6, fmt="o", ms=8)
            label = number(v.mean(), 2) + (f" ± {number(spread, 2)}" if spread is not None else "")
        ax.text(1.04, i, label, va="center", transform=ax.get_yaxis_transform(), weight="bold", color=COLOR[g])
    _save(fig, folder, "fig2_f0_pitch_distribution.png",
          "Thanh ngang thể hiện ±1 độ lệch chuẩn giữa các bản. Độ biến thiên F0 chỉ mô tả cao độ, chưa đánh giá độ tự nhiên.")


def plot_radar(df, stats, folder):
    fig = _page(3, "Độ gần với từng mục tiêu âm học",
                "Mỗi trục dùng trung vị của nhóm theo công thức A6. Vòng ngoài bằng 1 khi trùng mục tiêu.", 5.9)
    keys = ["pause_short_ms_mean", "pause_long_ms_mean", "speech_ratio", "pitch_hz_std", "energy_db_mean"]
    angles = np.linspace(0, 2*np.pi, 5, endpoint=False)
    for n, group in enumerate((RHYTHM, PITCH, FULL)):
        sub = df[df.category == group]
        values = []
        for k in keys:
            v = sub[k].dropna()
            z = abs(v.median() - stats[k]["target"]) / stats[k]["scale"] if len(v) else np.nan
            values.append(1 / (1 + z))
        x = .184 + .316 * n
        ax = fig.add_axes([x - .099, .24, .198, .403], projection="polar")
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_xticks(angles, [""] * len(angles))
        for angle, text, ha in zip(angles, ["Nghỉ ngắn", "Nghỉ\ndài", "Tỉ lệ tiếng", "Độ lệch F0", "Năng\nlượng"],
                                   ["center", "left", "center", "center", "right"]):
            ax.text(angle, 1.1 if ha != "center" else 1.19, text, ha=ha, va="center", fontsize=8)
        ax.set_ylim(0, 1)
        ax.set_yticks([.25, .5, .75, 1], ["", "0,5", "", "1"], fontsize=8, color=SUB)
        ax.grid(color=LINE)
        ax.spines["polar"].set_color(SUB)
        ax.plot(np.r_[angles, angles[0]], values + values[:1], color=COLOR[group], lw=2, marker="o", ms=4)
        if np.isfinite(values).all():
            ax.fill(angles, values, color=COLOR[group], alpha=.11)
        fig.text(x, .13, f"{LABEL[group]}   ·   n = {len(sub)}", ha="center", color=COLOR[group], weight="bold")
    _save(fig, folder, "fig3_radar_convergence.png",
          "Chỉ nghỉ ngắn, nghỉ dài và độ lệch chuẩn F0 góp vào Style Score. Trục thiếu dữ liệu được để trống.")


def plot_ablation(df, folder):
    fig = _page(4, "Điểm phong cách theo thời gian ngắt vế",
                "So sánh ba mức ngắt giữa vế câu trong thí nghiệm exp_pc. Mỗi mức nghỉ có một bản thu.")
    labels = [0, 80, 200]
    ax = _horiz(fig, [.15, .19, .77, .51], [f"{n} ms" for n in labels])
    ax.set_xlim(0, 1)
    for i, n in enumerate(labels):
        sub = df.loc[df.file == f"exp_pc{n}.wav", "style_score"].dropna()
        if sub.empty:
            ax.text(.02, i, "Thiếu dữ liệu", va="center", color=SUB)
            continue
        score = sub.iloc[0]
        ax.barh(i, score, color="#265CA1", height=.4)
        ax.text(score+.015, i, number(score, 3), va="center", weight="bold")
    _save(fig, folder, "fig4_ablation_comparison.png",
          "Trục ngang là Style Score từ 0 đến 1. Kết quả mô tả các bản exp_pc, chưa đủ để chọn mức nghỉ tối ưu cho mọi bài.")


def plot_pairs(pairs, folder):
    if pairs.empty:
        fig = _page(5, "So sánh cùng cụm giọng", "Chưa có cặp trước và sau đủ điều kiện.")
        _save(fig, folder, "fig5_paired_comparison.png", "Cần JSON, WAV và cache của cả hai phiên.")
        return
    selected = pairs.loc[pairs.primary].reset_index(drop=True)
    first = selected.iloc[0]
    n = len(selected)
    fig = _page(5, "Thay đổi điểm phong cách và độ biến thiên cao độ",
                f"{n} cặp cùng cụm giọng   •   Giọng {first.speaker}   •   Tốc độ {number(first.speech_rate, 2)}×"
                f"   •   Dịch tông {number(first.pitch_shift)} bán âm", max(6, 3.8 + .66*n))
    handles = [Line2D([], [], marker=m, color=c, ls="", markersize=8, label=txt)
               for m, c, txt in [("o", OLD, "Trước"), ("D", NEW, "Sau")]]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(.97, .955), ncol=2, frameon=False)
    labels = [str(p) if p else f"Bài {i+1}" for i, p in enumerate(selected.poem.fillna(""))] + ["Trung bình"]
    for j, (key, title, digits) in enumerate([("style_score", "Style Score", 4),
                                             ("pitch_hz_std", "Độ lệch chuẩn F0 (Hz)", 2)]):
        ax = _horiz(fig, [.137 + .447*j, .215, .368, .44], labels if j == 0 else [""]*(n+1))
        ax.set_title(title, weight="bold", loc="left", pad=15)
        groups = []
        for suffix in ("_before", "_after"):
            series = selected[key + suffix].astype(float)
            groups.append([*series, series.mean()])
        valid = np.asarray(groups)
        finite = valid[np.isfinite(valid)]
        span = np.ptp(finite) if finite.size else 0
        for i, (a, b) in enumerate(zip(*groups)):
            if not np.isfinite([a, b]).all():
                ax.text(.5, i, "Thiếu dữ liệu", transform=ax.get_yaxis_transform(), ha="center")
                continue
            close = abs(a - b) < .035 * span
            dy = .10 if close or a == b else 0
            ax.plot([a, b], [i-dy, i+dy], color="#A3B5C2", lw=3, zorder=1)
            for val, color, marker, side in [(a, OLD, "o", -1), (b, NEW, "D", 1)]:
                y = i + side * dy
                ax.scatter(val, y, color=color, marker=marker, s=55, edgecolor="white", zorder=3)
                shift = side if a <= b else -side
                ax.annotate(number(val, digits if i == n else digits-1), (val, y),
                            xytext=(10*shift, 0), textcoords="offset points",
                            ha="right" if shift < 0 else "left", va="center", weight="bold", color=color,
                            annotation_clip=False)
        ax.axhspan(n-.47, n+.47, color="#EEF4F6", zorder=-1)
        ax.margins(x=.28)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
    ok = int(selected.converged_after.sum())
    errors = selected.max_error_ms_after.max()
    note = f"Sau hiệu chỉnh, {ok}/{n} bài đạt nhịp ±30 ms. Sai lệch lớn nhất {number(errors, 2)} ms."
    if len(pairs) > n:
        note += f" Có {len(pairs)-n} cặp khác cấu hình được báo cáo riêng."
    _save(fig, folder, "fig5_paired_comparison.png", note)


def generate_figures(main, stats, folder, pairs, all_rows):
    plot_pauses(main, stats, folder)
    plot_f0(main, stats, folder)
    plot_radar(main, stats, folder)
    plot_ablation(all_rows, folder)
    plot_pairs(pairs, folder)
