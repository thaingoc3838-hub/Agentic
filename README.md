# Ngâm thơ Việt từ ảnh viết tay

Dự án NCKH chuyển ảnh bài thơ thành bản ngâm tiếng Việt. Người dùng có thể sửa lời sau OCR. Hệ thống tổng hợp giọng theo từng cụm, đo khoảng nghỉ trên WAV và ghép lại khi nhịp chưa đạt yêu cầu.

[**Đặc tả A1–A7**](docs/DAC_TA_HE_THONG.md) · [**Lệnh chạy từng module**](docs/LENH_CHAY.md) · [**Sơ đồ SVG**](docs/so-do-he-thong.svg) · [Đọc kết quả từng vòng](HUONG_DAN_NHIP_THO.md)

![Kiến trúc xử lý ảnh, chuẩn bị tham chiếu, phản hồi A4–A5–A6 và xuất bản thu](docs/so-do-he-thong.svg)

## Chọn cách chạy

Mở thư mục gốc trong VS Code, dùng terminal PowerShell. Nếu vừa clone, xem [cài đặt hai môi trường và chuẩn bị giọng](docs/LENH_CHAY.md#cai-dat) trước. Kho mã có ảnh, văn bản mẫu và đặc trưng tham chiếu. Bạn cần chuẩn bị riêng tệp giọng và mô hình VieNeu để tổng hợp.

| Mục đích | Lệnh sau khi cài đặt | Điều kiện |
|---|---|---|
| Kiểm thử vòng lặp | `.\venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests -v` | Không cần khóa API hay giọng thật |
| Ngâm từ văn bản | `.\venv\Scripts\python.exe -X utf8 demo_rhythm.py data/ground_truth/tho02.txt --speaker A --rate 0.96 --pitch -0.3` | Ngoại tuyến, cần mô hình đã tải và `data/ref/ref_A.wav` |
| Duyệt ảnh và sửa thơ | `.\venv\Scripts\python.exe -X utf8 main.py data/samples/tho01.png A --interactive --local` | Có thể gọi Gemini. Bỏ qua Drive |
| Mở giao diện | `.\venv\Scripts\python.exe -X utf8 -m streamlit run app_streamlit.py --server.address 127.0.0.1` | Duyệt văn bản, chọn giọng và nghe kết quả |
| Khởi động API cho Dify | `.\venv\Scripts\python.exe -X utf8 -m uvicorn dify_api:app --host 127.0.0.1 --port 8000` | Xem [cấu hình và ví dụ gọi API](docs/LENH_CHAY.md#dify) |

**Lưu ý về dữ liệu.** CLI có thể tải văn bản và WAV lên Google Drive nếu bỏ `--local` và máy có cấu hình OAuth. `--local` vẫn cho phép gửi ảnh và văn bản đến Gemini. Dùng `demo_rhythm.py` để chạy ngoại tuyến. Giữ khóa, token, bản ghi giọng, bộ nhớ đệm và thư mục `outputs/` ở máy cá nhân.

## Đọc kết quả

- Nghe `outputs/<job_id>.wav` và đối chiếu `outputs/<job_id>_poem.txt`.
- Mở `outputs/<job_id>.json`, xem `stop_reason`, `converged`, `best_round` và `round_history`. `DONE` chỉ xác nhận đã xuất kết quả.
- So sánh `round_01.wav` với bản chọn trong `outputs/runs/<job_id>/<run_id>/`. `best_style_round` cho biết vòng có điểm phong cách cao nhất.

Vòng phản hồi mặc định có tối đa một bản đầu và ba lượt sửa. Hệ thống chỉ xác nhận hội tụ khi có điểm nghỉ, đo đủ và từng vị trí lệch không quá **30 ms**. Độ chính xác nhịp và chất lượng người nghe cảm nhận cần được đánh giá riêng. Xem [số đo trên ba bài mẫu và giới hạn thí nghiệm](docs/DAC_TA_HE_THONG.md#kiem-chung).

## Mã nguồn chính

| Nhóm | Tệp |
|---|---|
| Điều phối và trạng thái | [workflow.py](workflow.py), [schemas.py](schemas.py) |
| Nhận ảnh, kiểm thơ, chuẩn bị tham chiếu | [A1](agents/a1_vision.py), [A2](agents/a2_verifier.py), [A3](agents/a3_style.py) |
| Chỉnh nhịp, ghép âm và đo | [A4](agents/a4_planner.py), [A5](agents/a5_run.py), [VieNeu](agents/a5_synth.py), [A6](agents/a6_eval.py), [chia cụm](agents/prosody.py), [chọn vòng](agents/feedback.py) |
| Xuất và tích hợp | [A7](agents/a7_drive.py), [CLI](main.py), [Streamlit](app_streamlit.py), [Dify](dify_api.py) |
| Kiểm thử | [Bộ kiểm thử ngoại tuyến](tests/test_feedback.py), [tác vụ VS Code](.vscode/tasks.json) |
