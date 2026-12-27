# Ngâm thơ tiếng Việt từ ảnh viết tay

**Đề tài NCKH**

*Nghiên cứu và xây dựng hệ thống đa tác nhân ngâm thơ tiếng Việt từ ảnh văn bản với cơ chế phản hồi về nhịp nghỉ và ngữ điệu*

[Chạy nhanh](#chay-nhanh) · [Kiến trúc A1–A7](#kien-truc) · [Vòng A4–A5–A6](#phan-hoi) · [Kết quả thực nghiệm](#ket-qua) · [Tài liệu](#tai-lieu)

## Giới thiệu và mục tiêu

Hệ thống chuyển ảnh bài thơ hoặc văn bản UTF-8 thành **bản ngâm WAV 48 kHz**. Người dùng có thể sửa lời sau khi nhận dạng chữ, chọn giọng và nghe lại từng lượt tổng hợp. Mỗi phiên lưu lời đã duyệt, âm thanh và lịch sử đo để người dùng kiểm tra vì sao hệ thống chọn một bản ngâm.

Mục tiêu nghiên cứu là giữ nhịp phù hợp với cấu trúc bài thơ, tăng độ lên xuống của giọng khi cần và hạn chế tiếng gắt mà vẫn giữ rõ lời.

## Vấn đề nghiên cứu

- **Ngắt ở đâu?** Chia đều theo số tiếng có thể cắt ngang cụm nghĩa. Với câu lục “Đầu lòng hai ả tố nga”, vị trí ngắt sau “Đầu lòng” giữ được cụm “hai ả tố nga”.
- **Nghỉ bao lâu?** Nếu hai cụm giọng đã có phần lặng ở mép, chèn thêm 360 ms có thể tạo ra khoảng nghỉ thực dài hơn 360 ms. Cần đo lại trên WAV.
- **Nên giữ bản nào?** Một lượt có điểm phong cách cao vẫn có thể ngắt sai ở một dòng. Tăng biến thiên cao độ cũng có thể làm một âm tiết nghe quá mạnh.

## Đóng góp chính

1. Kết hợp nhận dạng chữ, luật đếm tiếng và bước duyệt lời trước khi tổng hợp. Hệ thống hỗ trợ lục bát, thất ngôn và thơ tự do.
2. Lập kế hoạch theo cụm nghĩa và năm loại khoảng nghỉ. Bộ điều khiển có thể bù riêng từng vị trí ngay cả khi các sai lệch trái dấu làm trung bình nhóm gần bằng 0.
3. Dùng lại cụm giọng gốc để thử ngữ điệu, xử lý khoảng lặng trong cụm và làm dịu tiếng cao có lực mạnh. Mỗi lượt ghi lại các thay đổi để đối chiếu.
4. So sánh các bản phát lại dùng cùng bộ cụm VieNeu, lưu cả kết quả từng bài và lý do một mẫu được đưa vào hoặc loại khỏi thống kê.

<a id="kien-truc"></a>
## Kiến trúc bảy tác nhân

![Sơ đồ hệ thống. A1 và A2 xử lý lời, A3 cung cấp mốc tham chiếu, A4–A5–A6 lặp để hiệu chỉnh bản ngâm, A7 tải kết quả lên Drive khi được bật.](docs/so-do-he-thong.svg)

| Tác nhân | Trách nhiệm | Kết quả chính |
|---|---|---|
| [A1 – Thị giác](agents/a1_vision.py) | Làm sạch ảnh và nhận dạng chữ bằng Gemini | Văn bản OCR, tiêu đề và các từ chưa rõ |
| [A2 – Kiểm tra lời](agents/a2_verifier.py) | Tách khổ, đếm tiếng, nhận diện thể thơ và kiểm tra bản sửa | Lời đã kiểm tra và danh sách dòng nghi vấn |
| [A3 – Phân tích mẫu](agents/a3_style.py) | Đo các bản ngâm tham chiếu trước khi xử lý từng bài | [Kho đặc trưng âm học](profiles/style_features.json) dùng chung cho A4 và A6 |
| [A4 – Lập kế hoạch](agents/a4_planner.py) | Chia cụm, đặt nhịp và ngữ điệu, tính điều chỉnh sau mỗi lần đo | Mục tiêu, lệnh nghỉ, phần bù từng vị trí và hệ số ngữ điệu |
| [A5 – Tổng hợp](agents/a5_run.py) | Sinh giọng bằng [VieNeu-TTS](agents/a5_synth.py), xử lý từng cụm rồi ghép bài | WAV từng vòng và mốc bắt đầu, kết thúc của từng cụm |
| [A6 – Đánh giá](agents/a6_eval.py) | Đo nhịp thực tế, khoảng ngắt trong cụm, cao độ và phong cách | Sai số từng vị trí và điểm toàn bài |
| [A7 – Google Drive](agents/a7_drive.py) | Tải lời và WAV đã chọn khi người dùng bật và có xác thực | Liên kết đến các tệp trên Drive |

[LangGraph](workflow.py) điều phối luồng cục bộ và lưu trạng thái bằng [`Job`](schemas.py). A3 chạy ngoại tuyến để chuẩn bị mốc phong cách. A5 lấy **giọng để tổng hợp** từ một tệp WAV riêng. Hệ thống lưu bản chọn tại máy trước khi xét tải lên Drive.

<a id="phan-hoi"></a>
## Vòng phản hồi A4–A5–A6

Mặc định, hệ thống có **một lượt đầu và tối đa ba lượt sửa**. Các lượt sửa được chia cho cả chỉnh nhịp và thử ngữ điệu.

1. **Tạo và đo.** A4 đặt nhịp cho vế, nửa dòng, dòng, cặp lục bát và khổ. A5 ghép WAV. A6 đo từ cuối tiếng trước đến đầu tiếng sau tại mỗi ranh giới.
2. **Chỉnh nhịp.** A4 bù 80% sai số ở các vị trí hoặc nhóm vượt ngưỡng, trong giới hạn từng loại nghỉ. Chỉ xác nhận hội tụ khi có điểm nghỉ, đo đủ và sai số từng điểm lẫn trung bình từng nhóm đều nằm trong **±30 ms**.
3. **Thử ngữ điệu.** Khi đạt nhịp và số đo tần số cơ bản (F0) đủ tin cậy, A4 có thể tăng `pitch_gain` từ 1,0 đến tối đa 1,6. A5 xử lý lại từ cụm gốc. A6 tiếp tục kiểm tra nhịp sau mỗi lần thử.
4. **Chọn bản.** [Bộ chọn](agents/feedback.py) chỉ thay bản nền đã đạt nhịp khi bản thử vẫn đạt nhịp, cải thiện F0, không tăng số khoảng ngắt dài trong cụm và không giảm điểm trên cùng các thành phần đo được. Nếu hết lượt mà chưa đạt nhịp, hệ thống vẫn chọn bản tốt nhất hiện có và ghi `converged = false`.

`best_round` là lượt được xuất. `best_style_round` là lượt có điểm phong cách cao nhất. Hai giá trị này có thể khác nhau. [Xem sơ đồ quyết định và các lý do dừng](docs/DAC_TA_HE_THONG.md#vong-phan-hoi).

## Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| Điều phối và dữ liệu | Python 3.12, LangGraph, LangChain, Pydantic |
| Xử lý ảnh và văn bản | OpenCV, Gemini |
| Tổng hợp và xử lý âm thanh | VieNeu-TTS, NumPy, SciPy, librosa, SoundFile, Praat/Parselmouth |
| Giao diện và tích hợp | Streamlit, FastAPI, Dify, Google Drive API |
| Đo lường và trực quan hóa | scikit-learn, pandas, Matplotlib, Plotly |

<a id="chay-nhanh"></a>
## Hướng dẫn chạy nhanh

Dùng **PowerShell trên Windows** từ thư mục chứa `main.py`. Nếu vừa tải mã nguồn, xem [cài đặt và chuẩn bị giọng](docs/LENH_CHAY.md#cai-dat). Nếu đã có hai môi trường, bỏ qua các lệnh tạo và cài đặt.

### 1. Cài môi trường chính và kiểm thử ngoại tuyến

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Bộ kiểm thử trong [`tests/`](tests/) chạy được trước khi tải mô hình VieNeu hoặc cấu hình khóa Gemini.

```powershell
.\venv\Scripts\python.exe -X utf8 -B -m unittest discover -s tests -v
```

### 2. Chuẩn bị VieNeu và ngâm thử từ văn bản

A5 tìm Python trong `venv_tts\Scripts`. Cài môi trường này riêng cho VieNeu.

```powershell
py -3.12 -m venv venv_tts
.\venv_tts\Scripts\python.exe -m pip install -r requirements-tts.txt
```

Kho mã có [ảnh mẫu](data/samples/), [văn bản chuẩn](data/ground_truth/) và [hồ sơ tham chiếu](profiles/). Để chạy demo ngoại tuyến, cần tải sẵn mô hình VieNeu và bộ mã hóa âm thanh, đồng thời chuẩn bị giọng được phép sử dụng tại `data/ref/ref_A.wav`. Với giọng B, dùng `ref_B.wav` và `--speaker B`.

```powershell
.\venv\Scripts\python.exe -X utf8 demo_rhythm.py data/ground_truth/tho02.txt --speaker A --rate 0.96 --pitch -0.3
```

Demo bỏ qua OCR, Gemini và Drive. Tham số `--softness` nhận giá trị từ 0 đến 1, mặc định 0,65. Dùng `--softness 0` để tắt làm mềm hoặc `--keep-internal-pauses` để giữ nguyên khoảng lặng bên trong cụm.

### 3. Chọn cách chạy từ ảnh hoặc qua giao diện

Đặt `GEMINI_API_KEY` và `GEMINI_MODEL` trong `.env` khi dùng Gemini. Chạy từng khối dưới đây theo nhu cầu.

**Duyệt ảnh trong Terminal.** Nhấn Enter để chấp nhận lời hoặc gõ `e` để sửa, sau đó nhập `END` trên một dòng riêng.

```powershell
.\venv\Scripts\python.exe -X utf8 main.py data/samples/tho01.png A --interactive --local
```

**Mở Streamlit** để tải ảnh, sửa lời, chọn giọng và nghe bản ngâm.

```powershell
.\venv\Scripts\python.exe -X utf8 -m streamlit run app_streamlit.py --server.address 127.0.0.1
```

**Chạy API cho Dify.** Giữ cửa sổ này mở. Xem [cấu hình xác thực và ví dụ gọi API](docs/LENH_CHAY.md#dify) trước khi kết nối Dify Cloud.

```powershell
.\venv\Scripts\python.exe -X utf8 -m uvicorn dify_api:app --host 127.0.0.1 --port 8000
```

Mở cửa sổ PowerShell thứ hai để kiểm tra máy chủ.

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health"
```

**Dữ liệu cá nhân.** `--local` chỉ tắt tải lên Drive. Luồng xử lý ảnh vẫn có thể gửi ảnh và lời thơ đến Gemini. Giữ `.env`, tệp OAuth, giọng tham chiếu, bộ nhớ đệm và `outputs/` trên máy theo [`.gitignore`](.gitignore).

### 4. Đọc kết quả

| Tệp trong `outputs/` | Cách sử dụng |
|---|---|
| `<job_id>.wav` và `<job_id>_poem.txt` | Nghe bản đã chọn và đối chiếu lời thơ |
| `<job_id>.json` | Xem `converged`, `stop_reason`, `best_round` và `round_history` |
| `runs/<job_id>/<run_id>/round_XX.wav` | So sánh lượt đầu, lượt cuối và lượt đã chọn |

Với Dify, `DONE` xác nhận một yêu cầu đã xong. Kiểm tra `should_retry` để biết có cần gửi lượt tiếp theo hay không. [Xem giao thức từng lượt](docs/DAC_TA_HE_THONG.md#dify).

<a id="ket-qua"></a>
## Kết quả thực nghiệm tiêu biểu

Ba bài `tho01`, `tho02` và `tho03` được thử với giọng A, tốc độ 0,96× và dịch tông −0,3 bán âm. Trong mỗi cặp, hai bản dùng chung bộ cụm giọng đã tổng hợp. Với hai bảng CSV, chỉ tính ba cặp có `primary=True`.

| Phép so sánh | Kết quả quan sát | Dữ liệu |
|---|---|---|
| Vòng đầu và vòng được chọn khi chỉnh nhịp | Số vị trí đạt ±30 ms tăng từ **2/58 lên 58/58**. Sai số tuyệt đối trung bình giảm từ 46,16 xuống 9,23 ms. | [Kiểm chứng nhịp](docs/DAC_TA_HE_THONG.md#kiem-chung) |
| Chỉ chỉnh nhịp và có thêm chỉnh F0 | Độ lệch chuẩn F0 trung bình tăng từ 22,23 lên 28,93 Hz. Điểm phong cách trung bình tăng từ **0,3350 lên 0,3447**. Cả hai bên đạt 58/58 điểm nghỉ. | [Ba cặp chính](experiments/paired_scores.csv) |
| Trước và sau khi rút khoảng lặng trong cụm | Số khoảng lặng từ 250 ms trở lên trong cụm giảm từ **15 xuống 0**. Nhịp vẫn đạt 58/58, trong khi điểm phong cách trung bình giảm từ 0,3447 xuống 0,3150. | [Đối chiếu độ liền mạch](experiments/continuity/paired_scores.csv) |

**Vì sao đạt nhịp mà điểm có thể giảm?** A6 kiểm tra nhịp ở các vị trí do A4 đặt. Điểm phong cách lại so sánh thống kê nghỉ ngắn, nghỉ dài và độ lệch chuẩn F0 trên toàn WAV với kho mẫu. Khi rút khoảng lặng trong cụm, thời gian nghỉ ngắn trung bình có thể xa mốc tham chiếu hơn, dù các điểm nghỉ có chủ ý vẫn đúng.

Xem [biểu đồ so sánh ngữ điệu](experiments/figures/fig5_paired_comparison.png) và [phân tích khoảng lặng trong cụm](experiments/continuity/README.md). Các phép đo này chưa xác định riêng tác động của `softness` hoặc mức độ tự nhiên theo cảm nhận người nghe.

Khi đã có các cặp WAV và JSON trong `outputs/`, dùng lệnh sau để đo lại âm thanh trên máy. Báo cáo mới được ghi riêng trong `outputs/kiem_tra/`, giữ nguyên các bảng và hình đã công bố trong `experiments/`.

```powershell
.\venv\Scripts\python.exe -X utf8 benchmark_audio.py --report-dir outputs/kiem_tra
```

## Hạn chế và hướng phát triển

- **Phạm vi mẫu.** Ba bài và một giọng trong nhóm đối chiếu chính cũng đã được dùng để điều chỉnh tham số. Cần thử trên bài mới, giọng B, thơ tự do và bài nhiều khổ.
- **Nhận dạng chữ và thể thơ.** Luật hiện tại chủ yếu dựa vào số tiếng và cấu trúc dòng. Cần đo lỗi nhận dạng trên nhiều kiểu chữ viết tay, đồng thời bổ sung kiểm tra vần và thanh bằng, trắc.
- **Chất lượng cảm thụ.** Cần xáo trộn thứ tự phát và ẩn tên phương pháp khi người nghe so sánh các bản cùng lời, cùng giọng. Nên chấm riêng độ rõ lời, nhịp, độ tự nhiên và biểu cảm, đồng thời đối chiếu các mức làm mềm ở cùng âm lượng phát.

<a id="tai-lieu"></a>
## Tài liệu và mã nguồn

| Mục đích | Tài liệu |
|---|---|
| Hiểu kiến trúc và dữ liệu từng tác nhân | [Đặc tả hệ thống](docs/DAC_TA_HE_THONG.md) · [Sơ đồ SVG](docs/so-do-he-thong.svg) |
| Cài đặt, chạy từng mô-đun và xử lý lỗi | [Cẩm nang PowerShell](docs/LENH_CHAY.md) · [Các tác vụ VS Code](.vscode/tasks.json) |
| Kiểm tra nhịp và phát lại cùng cụm giọng | [Hướng dẫn đối chiếu từng vòng](HUONG_DAN_NHIP_THO.md) · [Demo TXT](demo_rhythm.py) |
| Tra cứu cách xử lý giọng | [Chia cụm](agents/prosody.py) · [Ngữ điệu](agents/intonation.py) · [Khoảng lặng](agents/continuity.py) · [Độ mềm](agents/softness.py) |
| Kiểm tra số liệu và cách chọn mẫu | [Báo cáo thực nghiệm](experiments/README.md) · [Bảng tổng hợp](experiments/quantitative_summary.csv) · [Mã benchmark](benchmark_audio.py) |
| Tích hợp ứng dụng | [CLI](main.py) · [Streamlit](app_streamlit.py) · [FastAPI cho Dify](dify_api.py) |
