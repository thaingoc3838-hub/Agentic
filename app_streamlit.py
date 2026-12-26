"""app_streamlit.py - Giao diện Web tương tác toàn diện cho Hệ thống Multi-Agent Trình diễn Thơ Việt Nam.
Chạy ứng dụng:
    streamlit run app_streamlit.py
"""
import glob
import hashlib
from html import escape
from uuid import uuid4
import os
from pathlib import Path

from dotenv import load_dotenv
import tempfile

# Cho phép vẽ biểu đồ khi môi trường ảo chỉ đọc hoặc máy chạy không có màn hình.
os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "matplotlib"))
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(tempfile.gettempdir(), "nckh-numba"))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import matplotlib.pyplot as plt

load_dotenv()

from schemas import Job, Status
from workflow import step_until_human_review, resume_pipeline_after_review
from agents import a4_planner

# Thiết lập cấu hình trang
st.set_page_config(
    page_title="NCKH Agentic - Trình diễn Thơ Việt Nam",
    page_icon="📜",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS giao diện
st.markdown("""
<style>
    .main-title {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 0.2rem;
    }
    .sub-title {
        font-size: 1.05rem;
        color: #4B5563;
        margin-bottom: 1.5rem;
    }
    .stMetric {
        background: #F8FAFC;
        padding: 12px;
        border-radius: 8px;
        border: 1px solid #E2E8F0;
    }
    .badge-emotion {
        background-color: #EEF2FF;
        color: #4338CA;
        padding: 5px 12px;
        border-radius: 14px;
        font-weight: 600;
        font-size: 0.95rem;
        border: 1px solid #C7D2FE;
        display: inline-block;
    }
    .step-header {
        color: #1E40AF;
        font-weight: 700;
        border-bottom: 2px solid #DBEAFE;
        padding-bottom: 6px;
        margin-top: 15px;
        margin-bottom: 15px;
    }
    .ablation-card {
        background: #F0FDF4;
        border-left: 4px solid #16A34A;
        padding: 14px;
        border-radius: 6px;
        margin-bottom: 15px;
    }
</style>
""", unsafe_allow_html=True)

# Từ điển tên chỉ số âm học thân thiện
METRIC_NAMES = {
    "pause_short_ms_mean": "Quãng nghỉ ngắn (150–899 ms)",
    "pause_long_ms_mean": "Quãng nghỉ dài (từ 900 ms)",
    "pitch_hz_std": "Biến thiên cao độ (Pitch Std)",
    "speech_ratio": "Tỉ lệ phát âm (Speech Ratio)",
    "energy_db_mean": "Mức năng lượng (Energy dB)"
}

# ---------------- HÀM VẼ BIỂU ĐỒ ----------------
def create_radar_chart(eval_detail: dict, style_score: float):
    """Vẽ biểu đồ mạng nhện đa chiều so sánh chuẩn mẫu vs âm thanh sinh ra."""
    categories = [
        "Quãng nghỉ ngắn",
        "Quãng nghỉ dài",
        "Biến thiên cao độ",
        "Tỉ lệ phát âm",
        "Mức năng lượng"
    ]
    keys = ["pause_short_ms_mean", "pause_long_ms_mean", "pitch_hz_std", "speech_ratio", "energy_db_mean"]

    scores = []
    for k in keys:
        d = eval_detail.get(k, {})
        s = d.get("score")
        if s is None or not isinstance(s, (int, float)):
            scores.append(None)
        else:
            scores.append(float(s))

    # Đóng vòng tròn radar
    categories.append(categories[0])
    target_scores = [1.0] * len(categories)
    actual_scores = scores + [scores[0]]

    fig = go.Figure()

    # Chuẩn mẫu nghệ nhân ngâm thơ (100%)
    fig.add_trace(go.Scatterpolar(
        r=target_scores,
        theta=categories,
        fill='toself',
        fillcolor='rgba(22, 163, 74, 0.12)',
        line=dict(color='#16A34A', width=2, dash='dash'),
        name='Chuẩn mẫu Nghệ nhân (Target 1.0)'
    ))

    # Giọng đọc máy sinh ra
    fig.add_trace(go.Scatterpolar(
        r=actual_scores,
        theta=categories,
        fill='toself',
        fillcolor='rgba(37, 99, 235, 0.28)',
        line=dict(color='#2563EB', width=3),
        name=f'Giọng sinh ra (Điểm: {style_score:.3f})'
    ))

    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 1.05],
                tickfont=dict(size=10)
            )
        ),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5),
        margin=dict(l=40, r=40, t=25, b=50),
        height=380
    )
    return fig


def plot_waveform_and_pitch(audio_path: str):
    """Vẽ dạng sóng âm thanh (Waveform) & Đường cao độ F0 (Pitch Contour)."""
    import librosa
    y, sr = librosa.load(audio_path, sr=None)
    duration = len(y) / sr
    time_axis = np.linspace(0, duration, len(y))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 4.5), sharex=True)

    # 1. Waveform
    ax1.plot(time_axis, y, color="#2563EB", alpha=0.75, lw=0.8)
    ax1.set_ylabel("Biên độ (Amp)")
    ax1.set_title("Dạng sóng âm thanh ngâm thơ (Waveform)", fontsize=11, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.4)

    # 2. Pitch Contour (F0) bằng librosa piptrack (rất nhanh và nhẹ)
    try:
        pitches, magnitudes = librosa.piptrack(y=y, sr=sr, fmin=75, fmax=400)
        pitch_track = []
        for t in range(pitches.shape[1]):
            index = magnitudes[:, t].argmax()
            pitch = pitches[index, t]
            pitch_track.append(pitch if pitch > 0 else np.nan)
        times_f0 = librosa.times_like(pitches, sr=sr)
        ax2.plot(times_f0, pitch_track, color="#DC2626", lw=1.2)
        ax2.set_ylabel("Tần số F0 (Hz)")
        ax2.set_xlabel("Thời gian (giây)")
        ax2.set_title("Đường biểu diễn cao độ ngữ điệu ngâm thơ (Pitch Contour)", fontsize=11, fontweight="bold")
        ax2.grid(True, linestyle="--", alpha=0.4)
    except Exception:
        ax2.text(0.5, 0.5, "Không thể trích xuất đường F0", horizontalalignment='center')

    plt.tight_layout()
    return fig


# ---------------- SIDEBAR ----------------

st.sidebar.title("Cấu hình Pipeline")

def save_upload(folder, uploaded, suffix):
    data = uploaded.getbuffer()
    path = Path("outputs") / folder / (hashlib.sha256(data).hexdigest()[:24] + suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        tmp = path.with_suffix(f".{uuid4().hex}.tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return str(path)


speaker = st.sidebar.radio(
    "Chọn giọng ngâm thơ mẫu:",
    [
        "A (Giọng mẫu A)",
        "B (Giọng mẫu B)",
        "🎙️ Giọng Tùy Chọn (Voice Cloning)"
    ],
    index=0
)

custom_ref_path = None
if "Voice Cloning" in speaker:
    speaker_id = "CUSTOM"
    st.sidebar.markdown("##### 🎙️ Nạp giọng mẫu (5-15 giây)")
    voice_mode = st.sidebar.radio("Nguồn âm thanh:", ["Tải file lên", "Ghi âm trực tiếp"], horizontal=True)
    if voice_mode == "Tải file lên":
        ref_file = st.sidebar.file_uploader("File âm thanh mẫu (.wav, .mp3):", type=["wav", "mp3", "m4a", "ogg"])
        if ref_file is not None:
            custom_ref_path = save_upload("custom_voices", ref_file, Path(ref_file.name).suffix.lower())
            st.sidebar.audio(ref_file)
            st.sidebar.success("✅ Đã nạp file giọng thành công!")
    else:
        rec_voice = st.sidebar.audio_input("Nói 5-10 giây vào micro:")
        if rec_voice is not None:
            custom_ref_path = save_upload("custom_voices", rec_voice, ".wav")
            st.sidebar.success("✅ Đã thu âm giọng của bạn thành công!")
else:
    speaker_id = "A" if "A" in speaker else "B"
    custom_ref_path = None
st.session_state.custom_ref_path = custom_ref_path
upload_drive = st.sidebar.checkbox("Tải văn bản và bản thu lên Google Drive", value=False)

st.sidebar.markdown("---")
st.sidebar.subheader("Giám sát & Thực nghiệm")
project_name = os.getenv("LANGCHAIN_PROJECT", "NCKH-Agentic-Poetry")
has_langsmith = bool(os.getenv("LANGCHAIN_API_KEY"))

if has_langsmith:
    st.sidebar.success(f"Đã cấu hình khóa LangSmith\nProject: **{project_name}**")
    st.sidebar.markdown("[👉 Mở LangSmith Dashboard](https://smith.langchain.com)")
else:
    st.sidebar.warning("LangSmith Tracing: Chưa cấu hình API Key trong .env")

st.sidebar.markdown("---")
sample_images = sorted(glob.glob("data/samples/*.*"))
selected_sample = st.sidebar.selectbox(
    "Chọn ảnh mẫu có sẵn:",
    ["-- Tải ảnh mới từ máy --"] + [Path(p).name for p in sample_images]
)

# ---------------- HEADER ----------------
st.markdown('<div class="main-title">📜 Hệ thống Multi-Agent Tự động Hóa Trình diễn Thơ Việt</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">Kiến trúc <b>LangGraph Closed-Loop</b> • <b>LangChain Multimodal OCR</b> • <b>Human-in-the-Loop</b> • <b>Audio Style Reflection</b></div>', unsafe_allow_html=True)

# Quản lý State của Session
if "current_job" not in st.session_state:
    st.session_state.current_job = None
if "image_path" not in st.session_state:
    st.session_state.image_path = None

tab1, tab2, tab3 = st.tabs(["🎯 Thao tác Pipeline & Trình diễn", "🔬 Thí nghiệm Đối chứng (Ablation Study)", "📊 Lịch sử Thực nghiệm & Chỉ số"])

with tab1:
    col_input, col_process = st.columns([1, 1.35], gap="large")

    with col_input:
        st.markdown('<h3 class="step-header">1. Ảnh thơ viết tay đầu vào</h3>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader("Tải ảnh bài thơ lên:", type=["png", "jpg", "jpeg"])

        image_to_process = None
        if uploaded_file is not None:
            image_to_process = save_upload("web_uploads", uploaded_file, Path(uploaded_file.name).suffix.lower())
            st.image(uploaded_file, caption="Ảnh gốc tải lên", width="stretch")
        elif selected_sample != "-- Tải ảnh mới từ máy --":
            image_to_process = f"data/samples/{selected_sample}"
            st.image(image_to_process, caption=f"Ảnh mẫu: {selected_sample}", width="stretch")

        if image_to_process != st.session_state.image_path:
            st.session_state.current_job = None
            st.session_state.image_path = image_to_process

        job: Job = st.session_state.current_job
        if job and job.preprocessed_path and Path(job.preprocessed_path).exists():
            st.markdown("---")
            st.markdown("#### 🔍 Ảnh sau Tiền xử lý (OpenCV M1)")
            st.image(job.preprocessed_path, caption="Đã xoay thẳng, tăng tương phản CLAHE, cắt viền", width="stretch")

    with col_process:
        st.markdown('<h3 class="step-header">2. Điều phối Tiến trình Multi-Agent</h3>', unsafe_allow_html=True)

        if not st.session_state.image_path:
            st.info("👈 Hãy chọn một ảnh mẫu hoặc tải ảnh bài thơ từ máy ở cột bên trái để bắt đầu.")
        else:
            # NÚT BƯỚC 1: A1 + A2
            btn_step1 = st.button("🚀 BƯỚC 1: Nhận diện ảnh & Kiểm luật thơ (A1 + A2)", type="primary", width="stretch")

            if btn_step1:
                with st.spinner("Đang chạy Tác nhân A1 (Preprocess + OCR) và A2 (Kiểm luật thơ)..."):
                    job = step_until_human_review(
                        st.session_state.image_path,
                        speaker=speaker_id,
                        custom_ref_audio=st.session_state.get("custom_ref_path")
                    )
                    st.session_state.current_job = job

            job: Job = st.session_state.current_job

            # NẾU ĐÃ CHẠY XONG BƯỚC 1 HOẶC ĐANG CHỜ DUYỆT (HUMAN-IN-THE-LOOP)
            if job is not None and job.status != Status.FAILED:
                job = job.model_copy(deep=True)
                st.markdown("---")
                st.markdown("### ✍️ Human-in-the-Loop (Duyệt & Kiểm soát thơ)")

                col_meta1, col_meta2, col_meta3 = st.columns(3)
                with col_meta1:
                    st.metric("Thể thơ phát hiện", job.poem_type.value)
                with col_meta2:
                    st.metric("Độ tin cậy OCR", f"{job.ocr_confidence * 100:.1f}%" if job.ocr_confidence is not None else "N/A")
                with col_meta3:
                    st.metric("Cảnh báo nghi ngờ", f"{len(job.flags)} cảnh báo")

                if job.flags:
                    with st.expander("⚠️ Chi tiết các dòng nghi ngờ từ A2:", expanded=True):
                        for f in job.flags:
                            st.write(f"- {f}")

                with st.expander("📝 So sánh bản OCR gốc vs Bản A2 đã sửa:", expanded=False):
                    c1, c2 = st.columns(2)
                    with c1:
                        st.caption("Bản OCR gốc từ ảnh (A1):")
                        st.code(job.raw_text or "", language="text")
                    with c2:
                        st.caption("Bản A2 đã kiểm tra luật thơ:")
                        st.code(job.verified_text or "", language="text")

                edited_poem = st.text_area(
                    "Văn bản thơ sau kiểm duyệt (Bạn có thể trực tiếp chỉnh sửa câu từ dưới đây trước khi ngâm):",
                    value=job.verified_text or job.raw_text or "",
                    height=160
                )

                st.markdown("#### 🎭 Sắc thái cảm xúc & Nhịp điệu (Tác nhân A4)")
                with st.spinner("Đang nhận diện sắc thái cảm xúc..."):
                    if edited_poem.strip() and (not job.emotion or edited_poem != job.verified_text):
                        emo_analysis = a4_planner.analyze_emotion(edited_poem)
                        job.verified_text = edited_poem
                        job.emotion = emo_analysis.emotion
                        job.emotion_reasoning = emo_analysis.reasoning
                        job.speech_rate = emo_analysis.speech_rate
                        job.pitch_shift = emo_analysis.pitch_shift

                st.markdown(f"Cảm xúc bài thơ nhận diện: <span class='badge-emotion'>{escape(job.emotion or '')}</span>", unsafe_allow_html=True)
                if job.emotion_reasoning:
                    st.caption(f"Lý giải: {job.emotion_reasoning}")

                col_ctl1, col_ctl2 = st.columns(2)
                with col_ctl1:
                    custom_rate = st.slider("Tốc độ ngâm thơ (Speed Rate):", 0.85, 1.15, min(1.15, max(0.85, float(job.speech_rate or 1.0))), 0.01)
                with col_ctl2:
                    custom_pitch = st.slider("Cao độ giọng ngâm (Pitch Shift):", -2.0, 2.0, min(2.0, max(-2.0, float(job.pitch_shift or 0.0))), 0.1)

                st.markdown("---")
                softness = st.slider("Độ mềm của tiếng cao", 0.0, 1.0, float(job.softness), 0.05,
                                     help="Giảm lực và độ chói ở tiếng cao nổi bật. Chọn 0 để tắt.")
                keep_internal_pauses = st.checkbox("Giữ nguyên khoảng lặng bên trong cụm VieNeu",
                                                   value=job.keep_internal_pauses)
                missing_voice = speaker_id == "CUSTOM" and not custom_ref_path
                if missing_voice:
                    st.warning("Chọn hoặc ghi âm giọng mẫu trước khi tổng hợp.")
                btn_step2 = st.button("🎵 BƯỚC 2: Xác nhận & Sinh âm thanh ngâm thơ (A4 → A5 → A6)", type="primary", width="stretch", disabled=missing_voice or not edited_poem.strip())

                if btn_step2:
                    with st.spinner("Đang tổng hợp giọng ngâm thơ và lặp tự phản biện nhịp điệu..."):
                        job.speaker_id = speaker_id
                        job.custom_ref_audio = custom_ref_path
                        job.upload_drive = upload_drive
                        job.keep_internal_pauses = keep_internal_pauses
                        job.softness = softness
                        final_job = resume_pipeline_after_review(
                            job,
                            edited_text=edited_poem,
                            custom_speech_rate=custom_rate,
                            custom_pitch_shift=custom_pitch,
                            custom_ref_audio=st.session_state.get("custom_ref_path")
                        )
                        st.session_state.current_job = final_job
                        st.rerun()

            elif job is not None and job.status == Status.FAILED:
                st.error("Đã xảy ra lỗi trong quá trình thực thi:")
                for err in job.errors:
                    st.write(f"- {err}")

            # HIỂN THỊ KẾT QUẢ ÂM THANH KHI ĐÃ XONG
            if job is not None and job.status == Status.DONE and job.audio_path and Path(job.audio_path).exists():
                st.markdown("---")
                st.markdown("### 🎧 Kết quả Âm thanh Ngâm thơ Hoàn thiện")
                st.audio(job.audio_path, format="audio/wav")

                res_col1, res_col2 = st.columns(2)
                with res_col1:
                    st.metric("Điểm tương đồng phong cách (A6)", f"{job.style_score:.3f}" if job.style_score is not None else "N/A")
                with res_col2:
                    st.metric("Số vòng lặp tinh chỉnh nhịp (A4)", f"{job.retries} lần")

                if job.round_history:
                    reasons = {"converged": "Đạt dung sai ±30 ms tại mọi điểm nghỉ",
                               "max_retries": "Hết lượt điều chỉnh", "no_pauses": "Không có điểm nghỉ",
                               "missing_measurement": "Thiếu số đo", "at_bounds": "Đã chạm giới hạn điều chỉnh"}
                    message = f"{reasons.get(job.stop_reason, job.stop_reason)} · Chọn vòng {job.best_round}/{len(job.round_history)}"
                    (st.success if job.converged else st.warning)(message)
                    if job.phrase_plan:
                        st.caption(f"Độ mềm {job.softness:g} · Đã chỉnh lực {len(job.softness_edits)}/{len(job.phrase_plan)} cụm.")
                        with st.expander("Điểm ngắt và khoảng lặng trong bản được chọn"):
                            st.write(" / ".join(text for text, _ in job.phrase_plan))
                            st.caption(f"Đã rút ngắn {len(job.internal_pause_edits)} khoảng lặng trong cụm. "
                                       f"Còn {len(job.internal_gaps)} khoảng từ 250 ms cần nghe lại.")
                            for gap in job.internal_gaps:
                                st.write(f"Cụm {gap['phrase']} · {gap['time_ms']/1000:.2f} s · {gap['gap_ms']} ms")
                    st.caption("Mốc dòng và khổ lấy từ tập mẫu. Mốc cụm, nửa dòng và cặp câu là tham số thiết kế.")
                    labels = {"pause_half_ms": "Nửa dòng", "pause_clause_ms": "Cụm", "pause_line_ms": "Dòng",
                              "pause_couplet_ms": "Cặp lục bát", "pause_stanza_ms": "Khổ"}
                    rows = [{"Vòng": r["round"], "Loại nghỉ": labels.get(k, k), "Số lần": d["count"],
                             "Mục tiêu (ms)": d["target"], "Đo (ms)": d["value"], "Lệch (ms)": d["delta"],
                             "Lệch lớn nhất (ms)": d["max_abs_error"], "Điểm A6": r["style_score"],
                             "Hệ số ngữ điệu": r.get("pitch_gain", 1.0),
                             "Độ lệch chuẩn F0 (Hz)": r["eval_detail"].get("pitch_hz_std", {}).get("value")}
                            for r in job.round_history for k, d in r["rhythm_detail"].items()]
                    if rows:
                        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
                    if job.best_style_round and job.best_style_round != job.best_round:
                        st.info(f"Bản chọn ưu tiên nhịp. Vòng {job.best_style_round} có điểm phong cách cao hơn. Bạn có thể nghe và tải cả hai bản.")
                    with st.expander("Nghe lại từng vòng"):
                        for r in job.round_history:
                            if Path(r["audio_path"]).is_file():
                                st.caption(f"Vòng {r['round']} · Điểm phong cách {r['style_score']:.3f}")
                                st.audio(r["audio_path"])
                                st.download_button(f"Tải bản vòng {r['round']}", Path(r["audio_path"]).read_bytes(),
                                                   file_name=f"{job.job_id}_v{r['round']}.wav", mime="audio/wav",
                                                   key=f"audio_{job.run_id}_{r['round']}")

                # 1. BIỂU ĐỒ RADAR CHART ĐA CHIỀU (A6)
                if job.eval_detail:
                    st.markdown("#### 🕸️ Biểu đồ Radar đa chiều (Độ hội tụ phong cách ngâm thơ):")
                    fig_radar = create_radar_chart(job.eval_detail, job.style_score or 0.0)
                    st.plotly_chart(fig_radar, width="stretch")

                # 2. DẠNG SÓNG ÂM THANH & ĐƯỜNG CAO ĐỘ F0
                with st.expander("📈 Phân tích Tín hiệu Âm thanh (Waveform & Đường cao độ F0)", expanded=False):
                    with st.spinner("Đang phân tích phổ sóng âm và ngữ điệu..."):
                        fig_audio = plot_waveform_and_pitch(job.audio_path)
                        st.pyplot(fig_audio)
                        plt.close(fig_audio)

                # 3. BẢNG THỐNG KÊ CHI TIẾT
                if job.eval_detail:
                    with st.expander("📊 Bảng dữ liệu âm học chi tiết:", expanded=False):
                        rows = []
                        for k, v in job.eval_detail.items():
                            rows.append({
                                "Chỉ số âm học": METRIC_NAMES.get(k, k),
                                "Giá trị đo được": f"{v.get('value'):.1f}" if isinstance(v.get('value'), (int, float)) else "N/A",
                                "Giá trị mẫu (Target)": f"{v.get('target'):.1f}" if isinstance(v.get('target'), (int, float)) else "N/A",
                                "Sai lệch (Delta)": f"{v.get('delta'):+0.1f}" if isinstance(v.get('delta'), (int, float)) else "N/A",
                                "Điểm thành phần (0-1)": f"{v.get('score'):.3f}" if isinstance(v.get('score'), (int, float)) else "N/A",
                            })
                        df_eval = pd.DataFrame(rows)
                        st.dataframe(df_eval, width="stretch", hide_index=True)

                # 4. NÚT XUẤT BÁO CÁO THỰC NGHIỆM
                st.markdown("---")
                col_exp1, col_exp2, col_exp3 = st.columns(3)
                with col_exp1:
                    with open(job.audio_path, "rb") as f_audio:
                        st.download_button(
                            label="⬇️ Tải file Audio (.wav)",
                            data=f_audio,
                            file_name=Path(job.audio_path).name,
                            mime="audio/wav",
                            width="stretch"
                        )
                with col_exp2:
                    # Xuất báo cáo CSV
                    if job.eval_detail:
                        csv_data = df_eval.to_csv(index=False).encode('utf-8')
                        st.download_button(
                            label="📊 Xuất Bảng số liệu (.csv)",
                            data=csv_data,
                            file_name=f"metrics_{job.job_id}.csv",
                            mime="text/csv",
                            width="stretch"
                        )
                with col_exp3:
                    # Xuất phiếu báo cáo Markdown hoàn chỉnh
                    md_report = f"""# BÁO CÁO THỰC NGHIỆM TRÌNH DIỄN THƠ VIỆT NAM (AGENTIC NCKH)
- **Mã thực nghiệm (Job ID):** `{job.job_id}`
- **Thời gian:** `{job.created_at.strftime('%Y-%m-%d %H:%M:%S')}`
- **Ảnh đầu vào:** `{job.image_path}`
- **Người ngâm mẫu:** `Speaker {job.speaker_id}`
- **Thể thơ phát hiện:** `{job.poem_type.value}`
- **Độ tin cậy OCR:** `{job.ocr_confidence * 100 if job.ocr_confidence is not None else 0:.1f}%`
- **Sắc thái cảm xúc:** `{job.emotion}` ({job.emotion_reasoning})
- **Tham số nhịp điệu:** Tốc độ: `{job.speech_rate}x` | Cao độ: `{job.pitch_shift:+0.1f}st`
- **Số vòng lặp tự phản biện (A4):** `{job.retries}` vòng
- **Lý do dừng:** {job.stop_reason} · **Vòng chọn:** {job.best_round} · **Đạt nhịp:** {job.converged}
- **Điểm tương đồng phong cách (A6):** **`{job.style_score}`** / 1.0

## VĂN BẢN BÀI THƠ HOÀN THIỆN:
```text
{job.verified_text}
```
"""
                    st.download_button(
                        label="📑 Xuất Phiếu Báo Cáo (.md)",
                        data=md_report.encode('utf-8'),
                        file_name=f"report_{job.job_id}.md",
                        mime="text/markdown",
                        width="stretch"
                    )


# ---------------- TAB 2: THÍ NGHIỆM ĐỐI CHỨNG (ABLATION STUDY) ----------------
with tab2:
    st.subheader("Đối chiếu điểm phong cách từ dữ liệu thực nghiệm")
    source = Path("experiments/quantitative_audio_analysis.csv")
    if source.is_file():
        data = pd.read_csv(source, encoding="utf-8-sig")
        if "included" in data:
            data = data[data["included"].fillna(False).astype(bool)]
        group_stats = data.groupby("category")["style_score"].agg(["count", "mean", "std"])
        st.dataframe(group_stats.rename(columns={"count": "Số bản", "mean": "Trung bình", "std": "Độ lệch chuẩn"}).round(3),
                     width="stretch")
        st.caption("Chỉ tính mẫu được chọn trong CSV. So sánh tác động của vòng lặp trên các cặp cùng đầu vào.")
        paired = Path("experiments/paired_scores.csv")
        if paired.is_file():
            pairs = pd.read_csv(paired, encoding="utf-8-sig")
            if not pairs.empty:
                st.markdown("#### Đối chiếu cùng cụm giọng VieNeu")
                st.dataframe(pairs[["poem", "speaker", "speech_rate", "pitch_shift", "primary",
                                    "style_score_before", "style_score_after", "delta_score",
                                    "pitch_hz_std_before", "pitch_hz_std_after"]],
                             hide_index=True, width="stretch")
    else:
        st.info("Chưa có CSV thực nghiệm. Chạy benchmark_audio.py để tạo báo cáo.")
    st.subheader("So sánh cùng bài, cùng giọng qua từng vòng")
    history = []
    for path in Path("outputs").glob("*.json"):
        try:
            current = Job.load(str(path))
        except (ValueError, OSError):
            continue
        if len(current.round_history) < 2 or current.best_round is None:
            continue
        first = current.round_history[0]
        history.append({"Phiên": current.job_id, "Giọng": current.speaker_id,
                        "Điểm đầu": first["style_score"], "Điểm bản chọn": current.style_score,
                        "Vòng chọn": current.best_round, "Đạt nhịp": current.converged,
                        "Lý do dừng": current.stop_reason})
    if history:
        st.dataframe(pd.DataFrame(history), hide_index=True, width="stretch")
    else:
        st.info("Chưa có phiên được chấm từ hai vòng trở lên.")


# ---------------- TAB 3: LỊCH SỬ THỰC NGHIỆM ----------------
with tab3:
    st.markdown('<h3 class="step-header">📊 Lịch sử các phiên chạy trong outputs/</h3>', unsafe_allow_html=True)
    output_files = sorted(glob.glob("outputs/*.wav"), reverse=True)
    if output_files:
        for audio_file in output_files[:10]:
            name = Path(audio_file).name
            stem = Path(audio_file).stem
            json_file = Path(f"outputs/{stem}.json")
            with st.container():
                c_head1, c_head2 = st.columns([2, 1])
                with c_head1:
                    st.markdown(f"**Bài thơ: `{name}`**")
                st.audio(audio_file)
                if json_file.exists():
                    try:
                        job_data = Job.load(str(json_file))
                        st.caption(f"Thể thơ: **{job_data.poem_type.value}** | Điểm phong cách: **{job_data.style_score}** | Sắc thái: **{job_data.emotion}** | Lần lặp A4: **{job_data.retries}**")
                    except Exception:
                        pass
                st.markdown("---")
    else:
        st.info("Chưa có file âm thanh nào trong outputs/.")
