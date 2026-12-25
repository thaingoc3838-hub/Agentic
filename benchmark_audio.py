"""
benchmark_audio.py - Bộ công cụ phân tích định lượng âm thanh ngâm thơ phục vụ NCKH.
Tự động quét các tệp âm thanh trong outputs/, tính toán các chỉ số âm học (acoustic metrics),
đối sánh với mẫu nghệ sĩ chuẩn (Reference Gold Standard), xuất bảng dữ liệu CSV
và vẽ các đồ thị học thuật chuẩn bài báo/luận văn khoa học.
"""
import argparse
import os
import sys
import json
import glob
import tempfile
from pathlib import Path

# Cấu hình Matplotlib tránh lỗi cache trên Windows
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "matplotlib")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Thiết lập font hỗ trợ tiếng Việt trên Windows
plt.rcParams["font.sans-serif"] = ["Segoe UI", "Arial", "DejaVu Sans", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

# Import module từ dự án
# Thiết lập working directory về thư mục gốc dự án
os.chdir(Path(__file__).parent)
sys.path.insert(0, str(Path(__file__).parent))
from agents.a3_style import analyze_file
from agents.a6_eval import reference_stats, score_features


def classify_audio_file(file_path: Path) -> str:
    """Phân loại nhóm tệp âm thanh để phục vụ phân tích so sánh."""
    name = file_path.name
    # Bỏ qua các file tham chiếu người dùng tải lên
    if "custom_ref" in name:
        return "Ignore"
    
    # Nhóm 1: Baseline TTS (Chưa qua Agent điều phối nhịp điệu / Preset / pc=0)
    if name in ["preset.wav", "exp_pc0.wav", "clone_A.wav", "clone_B.wav"]:
        return "Baseline TTS"
    
    # Nhóm 2: Thử nghiệm cắt lát tham số (Ablation Study)
    if name.startswith("exp_") or name.startswith("half") or name.startswith("listen_") or name.startswith("test_"):
        return "Ablation Study"
    
    # Nhóm 3: Hệ thống Agentic đề xuất (Chạy qua toàn trình A1-A6)
    if name[:4].isdigit() and name.endswith(".wav"):
        return "Proposed Agentic"
    
    return "Other"


def collect_benchmark_data():
    """Thu thập toàn bộ dữ liệu âm học từ các tệp thực tế."""
    stats = reference_stats()
    print("=== TARGET REFERENCE STATS (GOLD STANDARD) ===")
    for k, v in stats.items():
        print(f"  - {k}: Target={v['target']:.2f}, Scale={v['scale']:.2f}")
    
    records = []

    # 1. Thu thập dữ liệu từ tập Mẫu Nghệ Sĩ (data/style_refs)
    style_features_file = Path("profiles/style_features.json")
    if style_features_file.exists():
        ref_feats = json.loads(style_features_file.read_text(encoding="utf-8"))
        for feat in ref_feats:
            score, detail = score_features(feat, stats)
            records.append({
                "file": feat["file"],
                "category": "Reference Artist",
                "duration_s": feat.get("duration_s"),
                "speech_ratio": feat.get("speech_ratio"),
                "pause_short_ms_mean": feat.get("pause_short_ms_mean"),
                "pause_long_ms_mean": feat.get("pause_long_ms_mean"),
                "n_short_pauses": feat.get("n_short_pauses", 0),
                "n_long_pauses": feat.get("n_long_pauses", 0),
                "pitch_hz_mean": feat.get("pitch_hz_mean"),
                "pitch_hz_std": feat.get("pitch_hz_std"),
                "energy_db_mean": feat.get("energy_db_mean"),
                "style_score": score,
                "delta_pause_short": detail.get("pause_short_ms_mean", {}).get("delta"),
                "delta_pause_long": detail.get("pause_long_ms_mean", {}).get("delta"),
                "delta_pitch_std": detail.get("pitch_hz_std", {}).get("delta"),
            })
    
    # 2. Quét các file âm thanh trong outputs/
    wav_files = sorted(Path("outputs").glob("*.wav"))
    print(f"\nTìm thấy {len(wav_files)} file WAV trong outputs/...")

    for wav in wav_files:
        cat = classify_audio_file(wav)
        if cat == "Ignore":
            continue
        
        print(f"  [Đo đạc] {wav.name} -> Nhóm: {cat} ...", end=" ", flush=True)
        try:
            # Kiểm tra xem có file json tương ứng không để lấy thêm metadata
            json_file = wav.with_suffix(".json")
            meta = {}
            if json_file.exists():
                try:
                    meta = json.loads(json_file.read_text(encoding="utf-8"))
                except Exception:
                    pass
            
            # Phân tích âm học trực tiếp bằng librosa qua A3
            feat = analyze_file(str(wav))
            score, detail = score_features(feat, stats)
            
            rec = {
                "file": wav.name,
                "category": cat,
                "duration_s": feat.get("duration_s"),
                "speech_ratio": feat.get("speech_ratio"),
                "pause_short_ms_mean": feat.get("pause_short_ms_mean"),
                "pause_long_ms_mean": feat.get("pause_long_ms_mean"),
                "n_short_pauses": feat.get("n_short_pauses", 0),
                "n_long_pauses": feat.get("n_long_pauses", 0),
                "pitch_hz_mean": feat.get("pitch_hz_mean"),
                "pitch_hz_std": feat.get("pitch_hz_std"),
                "energy_db_mean": feat.get("energy_db_mean"),
                "style_score": score,
                "delta_pause_short": detail.get("pause_short_ms_mean", {}).get("delta"),
                "delta_pause_long": detail.get("pause_long_ms_mean", {}).get("delta"),
                "delta_pitch_std": detail.get("pitch_hz_std", {}).get("delta"),
                "poem_type": meta.get("poem_type", "N/A"),
                "emotion": meta.get("emotion", "N/A"),
            }
            records.append(rec)
            print(f"OK (Score: {score:.3f})")
        except Exception as e:
            print(f"LỖI ({e})")
            continue
    
    df = pd.DataFrame(records)
    return df, stats


def export_reports_and_csv(df: pd.DataFrame, stats: dict, exp_dir=Path('experiments')):
    """Xuất các file CSV chi tiết và bảng tổng hợp thống kê."""
    exp_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = exp_dir / "figures"
    fig_dir.mkdir(exist_ok=True)
    
    # 1. Lưu toàn bộ dữ liệu định lượng chi tiết
    csv_detail_path = exp_dir / "quantitative_audio_analysis.csv"
    df.to_csv(csv_detail_path, index=False, encoding="utf-8-sig")
    print(f"\n[OK] Đã lưu dữ liệu chi tiết vào: {csv_detail_path}")

    # 2. Tạo bảng tóm tắt so sánh trung bình (Mean ± Std)
    metrics_to_agg = [
        "pause_short_ms_mean",
        "pause_long_ms_mean",
        "speech_ratio",
        "pitch_hz_mean",
        "pitch_hz_std",
        "energy_db_mean",
        "style_score"
    ]
    
    # Chỉ tính trên 3 nhóm so sánh chính
    main_cats = ["Baseline TTS", "Proposed Agentic", "Reference Artist"]
    df_main = df[df["category"].isin(main_cats)].copy()
    
    summary_rows = []
    for cat in main_cats:
        sub = df_main[df_main["category"] == cat]
        if len(sub) == 0:
            continue
        row = {"Category": cat, "Sample Size (N)": len(sub)}
        for m in metrics_to_agg:
            vals = sub[m].dropna()
            if len(vals) > 0:
                mean_val = vals.mean()
                std_val = vals.std() if len(vals) > 1 else 0.0
                row[f"{m}_mean"] = round(mean_val, 2)
                row[f"{m}_std"] = round(std_val, 2)
                row[f"{m}_str"] = f"{mean_val:.1f} ± {std_val:.1f}"
            else:
                row[f"{m}_str"] = "N/A"
        summary_rows.append(row)
    
    # Thêm dòng Giá trị mục tiêu (Gold Standard Target)
    target_row = {
        "Category": "Target (Gold Standard)",
        "Sample Size (N)": "-",
        "pause_short_ms_mean_str": f"{stats['pause_short_ms_mean']['target']:.1f}",
        "pause_long_ms_mean_str": f"{stats['pause_long_ms_mean']['target']:.1f}",
        "speech_ratio_str": f"{stats['speech_ratio']['target']:.3f}",
        "pitch_hz_mean_str": "N/A",
        "pitch_hz_std_str": f"{stats['pitch_hz_std']['target']:.1f}",
        "energy_db_mean_str": f"{stats['energy_db_mean']['target']:.1f}",
        "style_score_str": "1.000",
    }
    summary_rows.append(target_row)
    
    df_summary = pd.DataFrame(summary_rows)
    csv_summary_path = exp_dir / "quantitative_summary.csv"
    df_summary.to_csv(csv_summary_path, index=False, encoding="utf-8-sig")
    print(f"[OK] Đã lưu bảng tóm tắt vào: {csv_summary_path}")

    # 3. Trích xuất bảng Ablation riêng cho các biến thể Pause Clause
    ablation_files = [
        ("exp_pc0.wav", 0, "Không ngắt câu (Clause=0ms)"),
        ("exp_pc80.wav", 80, "Ngắt nhẹ giữa vế (Clause=80ms)"),
        ("exp_pc200.wav", 200, "Ngắt rõ giữa vế (Clause=200ms)"),
        ("exp_couplet.wav", 150, "Luật ngắt nhịp câu đôi (Couplet=150ms)"),
        ("exp_pl350_pc80_pcp1000.wav", 80, "Tối ưu Line 350ms, Couplet 1000ms"),
        ("exp_pl400_pc80_pcp1500.wav", 80, "Line 400ms, Couplet 1500ms"),
        ("exp_pl400_pc80_pcp2000.wav", 80, "Line 400ms, Couplet 2000ms"),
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
    if abl_rows:
        df_abl = pd.DataFrame(abl_rows)
        abl_path = exp_dir / "ablation_pause_clause.csv"
        df_abl.to_csv(abl_path, index=False, encoding="utf-8-sig")
        print(f"[OK] Đã lưu bảng phân tích cắt lát Ablation vào: {abl_path}")

    return df_main, df_summary, fig_dir


def generate_figures(df: pd.DataFrame, stats: dict, fig_dir: Path):
    """Vẽ 4 biểu đồ học thuật chuẩn bài báo (300 DPI)."""
    print("\n=== ĐANG VẼ CÁC BIỂU ĐỒ HỌC THUẬT (300 DPI) ===")

    # Thiết lập giao diện biểu đồ chuyên nghiệp
    palette = {
        "Baseline TTS": "#E74C3C",        # Đỏ gạch
        "Proposed Agentic": "#2ECC71",    # Xanh lá ngọc
        "Reference Artist": "#3498DB",    # Xanh dương
    }

    # =========================================================================
    # FIGURE 1: Phân bố khoảng nghỉ (Short vs Long Pauses) đối chiếu Target
    # =========================================================================
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), dpi=300)
    
    # 1.1 Khoảng nghỉ ngắn giữa dòng / vế thơ (Short Pause)
    target_short = stats["pause_short_ms_mean"]["target"]
    data_short = [
        df[df["category"] == "Baseline TTS"]["pause_short_ms_mean"].dropna(),
        df[df["category"] == "Proposed Agentic"]["pause_short_ms_mean"].dropna(),
        df[df["category"] == "Reference Artist"]["pause_short_ms_mean"].dropna(),
    ]
    
    bplot1 = axes[0].boxplot(data_short, patch_artist=True,
                             tick_labels=["Baseline TTS", "Proposed Agentic", "Reference Artist"],
                             medianprops=dict(color="black", linewidth=2))
    colors = [palette["Baseline TTS"], palette["Proposed Agentic"], palette["Reference Artist"]]
    for patch, color in zip(bplot1["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
    
    axes[0].axhline(target_short, color="#E67E22", linestyle="--", linewidth=2,
                    label=f"Target ({target_short:.0f} ms)")
    axes[0].set_title("(a) Khoảng nghỉ giữa dòng/vế (Short Pause - ms)", fontsize=12, fontweight="bold", pad=10)
    axes[0].set_ylabel("Thời gian (ms)", fontsize=11)
    axes[0].grid(axis="y", linestyle=":", alpha=0.6)
    axes[0].legend(loc="upper right", frameon=True)

    # 1.2 Khoảng nghỉ dài giữa khổ thơ (Long Pause)
    target_long = stats["pause_long_ms_mean"]["target"]
    data_long = [
        df[df["category"] == "Baseline TTS"]["pause_long_ms_mean"].dropna(),
        df[df["category"] == "Proposed Agentic"]["pause_long_ms_mean"].dropna(),
        df[df["category"] == "Reference Artist"]["pause_long_ms_mean"].dropna(),
    ]
    
    bplot2 = axes[1].boxplot(data_long, patch_artist=True,
                             tick_labels=["Baseline TTS", "Proposed Agentic", "Reference Artist"],
                             medianprops=dict(color="black", linewidth=2))
    for patch, color in zip(bplot2["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
        
    axes[1].axhline(target_long, color="#E67E22", linestyle="--", linewidth=2,
                    label=f"Target ({target_long:.0f} ms)")
    axes[1].set_title("(b) Khoảng nghỉ chuyển khổ (Long Pause - ms)", fontsize=12, fontweight="bold", pad=10)
    axes[1].set_ylabel("Thời gian (ms)", fontsize=11)
    axes[1].grid(axis="y", linestyle=":", alpha=0.6)
    axes[1].legend(loc="upper right", frameon=True)

    plt.tight_layout()
    fig1_path = fig_dir / "fig1_pause_distribution.png"
    plt.savefig(fig1_path, dpi=300)
    plt.close()
    print(f"[OK] Figure 1: {fig1_path}")

    # =========================================================================
    # FIGURE 2: Độ phân tán và biến thiên cao độ F0 (Pitch Std / Vibrato)
    # =========================================================================
    fig, ax = plt.subplots(figsize=(8, 5), dpi=300)
    target_f0_std = stats["pitch_hz_std"]["target"]
    
    cats = ["Baseline TTS", "Proposed Agentic", "Reference Artist"]
    means = [df[df["category"] == c]["pitch_hz_std"].mean() for c in cats]
    stds = [df[df["category"] == c]["pitch_hz_std"].std() for c in cats]
    
    bars = ax.bar(cats, means, yerr=stds, capsize=8, color=[palette[c] for c in cats], alpha=0.85, edgecolor="black", linewidth=1.2)
    ax.axhline(target_f0_std, color="#E67E22", linestyle="--", linewidth=2, label=f"Target ({target_f0_std:.1f} Hz)")
    
    # Ghi số liệu trên đầu cột
    for bar in bars:
        yval = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2.0, yval + 3.0, f"{yval:.1f} Hz", ha='center', va='bottom', fontweight='bold')
    
    ax.set_ylabel("Độ lệch chuẩn cao độ F0 Std (Hz)", fontsize=11)
    ax.set_title("Độ biến thiên cao độ thể hiện tính nhạc và luyến láy (F0 Variability)", fontsize=12, fontweight="bold", pad=12)
    ax.set_ylim(0, max(means) + 25)
    ax.grid(axis="y", linestyle=":", alpha=0.6)
    ax.legend(loc="upper left", frameon=True)

    plt.tight_layout()
    fig2_path = fig_dir / "fig2_f0_pitch_distribution.png"
    plt.savefig(fig2_path, dpi=300)
    plt.close()
    print(f"[OK] Figure 2: {fig2_path}")

    # =========================================================================
    # FIGURE 3: Radar Chart 5 Trục thể hiện mức độ hội tụ phong cách (Convergence)
    # =========================================================================
    labels = ["Khoảng nghỉ vế\n(Short Pause)", "Khoảng nghỉ khổ\n(Long Pause)",
              "Tỉ lệ phát âm\n(Speech Ratio)", "Biến thiên F0\n(Pitch Std)", "Năng lượng\n(Energy dB)"]
    num_vars = len(labels)

    # Chuẩn hóa về thang điểm hội tụ 0 - 1 (1 = tiệm cận hoàn hảo Target)
    def compute_radar_vector(cat_name):
        sub = df[df["category"] == cat_name]
        vec = []
        # Short Pause: 1 / (1 + |val - target| / scale)
        p_short = sub["pause_short_ms_mean"].median()
        vec.append(1.0 / (1.0 + abs(p_short - stats["pause_short_ms_mean"]["target"]) / stats["pause_short_ms_mean"]["scale"]))
        
        # Long Pause
        p_long = sub["pause_long_ms_mean"].median()
        vec.append(1.0 / (1.0 + abs(p_long - stats["pause_long_ms_mean"]["target"]) / stats["pause_long_ms_mean"]["scale"]))
        
        # Speech Ratio
        s_rat = sub["speech_ratio"].median()
        vec.append(1.0 / (1.0 + abs(s_rat - stats["speech_ratio"]["target"]) / stats["speech_ratio"]["scale"]))
        
        # Pitch Std
        p_std = sub["pitch_hz_std"].median()
        vec.append(1.0 / (1.0 + abs(p_std - stats["pitch_hz_std"]["target"]) / stats["pitch_hz_std"]["scale"]))
        
        # Energy dB
        e_db = sub["energy_db_mean"].median()
        vec.append(1.0 / (1.0 + abs(e_db - stats["energy_db_mean"]["target"]) / stats["energy_db_mean"]["scale"]))
        
        return [round(v, 3) for v in vec]

    v_base = compute_radar_vector("Baseline TTS")
    v_prop = compute_radar_vector("Proposed Agentic")
    v_ref = [1.0, 1.0, 1.0, 1.0, 1.0]   # Chuẩn mục tiêu 100%

    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    # Khép kín đa giác
    v_base += v_base[:1]
    v_prop += v_prop[:1]
    v_ref += v_ref[:1]
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(7, 7), subplot_kw=dict(polar=True), dpi=300)
    
    # Vẽ các đường
    ax.plot(angles, v_ref, color="#E67E22", linewidth=2.5, linestyle="--", label="Target Profile (1.00)")
    ax.fill(angles, v_ref, color="#E67E22", alpha=0.1)

    ax.plot(angles, v_prop, color=palette["Proposed Agentic"], linewidth=2.5, label="Proposed Agentic")
    ax.fill(angles, v_prop, color=palette["Proposed Agentic"], alpha=0.25)

    ax.plot(angles, v_base, color=palette["Baseline TTS"], linewidth=2, label="Baseline TTS")
    ax.fill(angles, v_base, color=palette["Baseline TTS"], alpha=0.15)

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_thetagrids(np.degrees(angles[:-1]), labels, fontsize=10, fontweight="bold")
    ax.set_ylim(0, 1.05)
    ax.set_title("Biểu đồ Radar đánh giá mức độ tương thích phong cách nghệ sĩ", fontsize=12, fontweight="bold", pad=20)
    ax.legend(loc="upper right", bbox_to_anchor=(1.25, 1.1), frameon=True)

    plt.tight_layout()
    fig3_path = fig_dir / "fig3_radar_convergence.png"
    plt.savefig(fig3_path, dpi=300)
    plt.close()
    print(f"[OK] Figure 3: {fig3_path}")

    # =========================================================================
    # FIGURE 4: Ablation Study - Tác động của cấu hình khoảng nghỉ vế (Clause Pause)
    # =========================================================================
    # Lấy các điểm thực nghiệm Ablation
    abl_points = []
    for pc in (0, 80, 200):
        subset = df.loc[df["file"] == f"exp_pc{pc}.wav", "style_score"].dropna()
        if not subset.empty:
            abl_points.append((pc, float(subset.iloc[0]), f"PC={pc} ms"))
    if not abl_points:
        print("Không có WAV đối chứng ngắt vế, bỏ qua hình 4.")
        return

    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=300)
    x_vals = [p[0] for p in abl_points]
    y_vals = [p[1] for p in abl_points]
    labels_abl = [p[2] for p in abl_points]
    
    ax.plot(x_vals, y_vals, marker="o", markersize=8, color="#2980B9", linewidth=2.5, linestyle="-")
    for x, y, lab in abl_points:
        ax.annotate(f"{lab}\nScore: {y:.3f}", (x, y), textcoords="offset points", xytext=(0, 10),
                    ha="center", fontsize=9, fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.3", fc="#ECF0F1", ec="#BDC3C7", lw=1))
    
    ax.set_xlabel("Thời gian ngắt nhịp vế câu Pause Clause (ms)", fontsize=11)
    ax.set_ylabel("Điểm phong cách nghệ sĩ (Style Score)", fontsize=11)
    ax.set_title("Khảo sát khoảng nghỉ giữa các vế thơ", fontsize=12, fontweight="bold", pad=12)
    ax.set_ylim(0, max(0.55, max(y_vals) + 0.15))
    ax.set_xlim(-20, 240)
    ax.grid(True, linestyle=":", alpha=0.6)

    plt.tight_layout()
    fig4_path = fig_dir / "fig4_ablation_comparison.png"
    plt.savefig(fig4_path, dpi=300)
    plt.close()
    print(f"[OK] Figure 4: {fig4_path}")


def _voice_digest(job):
    import hashlib

    folder = Path("outputs/runs") / job.job_id / job.run_id
    if not folder.resolve().is_relative_to(Path("outputs/runs").resolve()):
        raise ValueError("Thư mục cache không hợp lệ.")
    caches = list(folder.glob("voice_*.npz"))
    if len(caches) != 1:
        raise ValueError(f"Thiếu cache duy nhất cho {job.job_id}.")
    return hashlib.sha256(caches[0].read_bytes()).hexdigest()


def _measure_job(job, stats):
    import soundfile as sf
    from agents.a6_eval import measure_rhythm
    from agents.a4_planner import converged

    wav = Path("outputs") / (job.job_id + ".wav")
    feat = analyze_file(str(wav))
    score, _ = score_features(feat, stats)
    samples, sr = sf.read(wav, dtype="float32")
    job.rhythm_detail = measure_rhythm(samples, sr, job.pause_events, job.pause_targets)
    errors = [abs(e["measured_ms"] - job.pause_targets[e["kind"]])
              for e in job.pause_events if e.get("measured_ms") is not None]
    return {
        "file": wav.name, "round": job.best_round, "style_score": score,
        "pitch_hz_std": feat["pitch_hz_std"], "pitch_span_st": feat["pitch_span_st"],
        "pitch_median_hz": feat["pitch_median_hz"], "pitch_frames": feat["pitch_frames"],
        "pause_short_ms_mean": feat["pause_short_ms_mean"],
        "pause_long_ms_mean": feat["pause_long_ms_mean"],
        "pauses": len(job.pause_events), "measured": len(errors),
        "max_error_ms": round(max(errors), 2) if errors else None, "converged": converged(job),
    }


def compare_replays(paths, report_dir):
    """Đo lại cả hai WAV trên cùng cấu hình, tách biệt với bảng tổng hợp lịch sử."""
    from schemas import Job

    stats = reference_stats()
    rows, seen = [], set()
    for path in paths:
        after = Job.load(str(path))
        tag = after.replay_of
        if not tag or not tag.startswith("demo_") or Path(tag).name != tag:
            raise ValueError(f"{path} cần là JSON do demo_rhythm.py --replay tạo.")
        before = Job.load(str(Path("outputs") / (tag + ".json")))
        if before.job_id != tag or after.job_id != path.stem or not after.job_id.startswith("demo_"):
            raise ValueError("Mã phiên không khớp tên file.")
        fields = ("verified_text", "poem_type", "speaker_id", "speech_rate", "pitch_shift", "pause_targets")
        digest = _voice_digest(before)
        if (digest != _voice_digest(after) or any(getattr(before, k) != getattr(after, k) for k in fields)
                or [e["kind"] for e in before.pause_events] != [e["kind"] for e in after.pause_events]):
            raise ValueError(f"{tag} khác cấu hình, điểm nghỉ hoặc dữ liệu giọng.")
        if digest in seen:
            raise ValueError(f"Trùng cache trong tập so sánh ở {tag}.")
        seen.add(digest)
        a, b = _measure_job(before, stats), _measure_job(after, stats)
        row = {"poem": Path(after.image_path).stem, "speaker": after.speaker_id,
               "speech_rate": after.speech_rate, "pitch_shift": after.pitch_shift,
               "gain": after.pitch_gain, "voice_sha256": digest}
        for k in a:
            row[k + "_before"], row[k + "_after"] = a[k], b[k]
        row["delta_score"] = round(b["style_score"] - a["style_score"], 3)
        rows.append(row)
        print(f"{row['poem']} | Score {a['style_score']:.3f} -> {b['style_score']:.3f}"
              f" | F0 std {a['pitch_hz_std']} -> {b['pitch_hz_std']} Hz"
              f" | Nhịp {a['converged']} -> {b['converged']}", flush=True)
    df = pd.DataFrame(rows)
    report_dir.mkdir(parents=True, exist_ok=True)
    out = report_dir / "paired_scores.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"Trung bình {len(df)} cặp | Score {df.style_score_before.mean():.4f}"
          f" -> {df.style_score_after.mean():.4f} | Chênh lệch {df.delta_score.mean():+.4f}")
    print(out.resolve())
    return df


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", nargs="+", type=Path, metavar="REPLAY.json",
                        help="Đo từng bản demo --replay cùng WAV gốc.")
    parser.add_argument("--report-dir", type=Path, help="Chọn thư mục lưu báo cáo.")
    args = parser.parse_args()
    if args.compare:
        compare_replays(args.compare, args.report_dir or Path('outputs/benchmark_prosody'))
        return
    print("=" * 65)
    print("  HỆ THỐNG ĐO ĐẠC VÀ PHÂN TÍCH ĐỊNH LƯỢNG ÂM THANH NCKH AGENTIC  ")
    print("=" * 65)
    df, stats = collect_benchmark_data()
    df_main, _, fig_dir = export_reports_and_csv(df, stats, args.report_dir or Path('experiments'))
    generate_figures(df, stats, fig_dir)
    print("\n[HOÀN THÀNH TOÀN TRÌNH] Toàn bộ dữ liệu, bảng số liệu và hình ảnh đã được tạo thành công.")


if __name__ == "__main__":
    main()
