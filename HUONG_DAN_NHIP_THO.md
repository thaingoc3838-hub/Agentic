# Vòng A4–A5–A6 và cách kiểm tra

## Chạy trong VS Code trên Windows

Mở đúng thư mục dự án. Chọn **Terminal → Run Task** và chọn một trong ba tác vụ.

- **NCKH: Kiểm thử vòng phản hồi** chạy bộ kiểm thử trong thư mục `tests/`. Các phép thử dùng tín hiệu giả lập, không gửi dữ liệu ra ngoài.
- **NCKH: Ngâm thử ngoại tuyến** dùng văn bản chuẩn `tho01`, giọng A và VieNeu đã có trên máy. Không gọi Gemini hoặc Drive. Cần đã tải các mô hình VieNeu và bộ mã hóa âm thanh trước đó.
- **NCKH: Mở Streamlit** chạy ứng dụng tại máy. Các bước OCR và phân tích cảm xúc có thể gửi ảnh và bài thơ đến Gemini. Tùy chọn tải Drive trên web mặc định tắt.

Các lệnh tương ứng chạy từ thư mục gốc dự án trong PowerShell.

```powershell
.\venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\venv\Scripts\python.exe -X utf8 demo_rhythm.py
.\venv\Scripts\python.exe -X utf8 demo_rhythm.py data/ground_truth/tho02.txt --speaker A --rate 0.96 --pitch -0.3
.\venv\Scripts\python.exe -m streamlit run app_streamlit.py --server.address 127.0.0.1
```

Để thử lại với đúng các cụm âm thanh của bản đã tạo, thêm tham số --replay và đường dẫn JSON của demo vào lệnh demo_rhythm.py, giữ nguyên tệp thơ, giọng, tốc độ và cao độ. Hệ thống sẽ tạo mã phiên mới. Nếu dữ liệu không khớp, chương trình dừng trước khi gọi VieNeu.

Dự án dùng hai môi trường độc lập. `requirements.txt` dành cho `venv`, `requirements-tts.txt` dành cho `venv_tts`. CLI xử lý ảnh có thêm tùy chọn `--local` để bỏ qua Drive. Tùy chọn này vẫn cho phép OCR và phân tích cảm xúc gọi Gemini. Để thử hoàn toàn ngoại tuyến hãy dùng `demo_rhythm.py`.

## Cách đọc kết quả

A5 chia văn bản đã duyệt theo dấu câu và thể thơ. Lục bát có ngắt cuối cặp, thất ngôn ưu tiên nhịp 4–3 khi thiếu dấu câu. Thơ tự do giữ cách ngắt do dấu câu và xuống dòng quy định. Nếu bài không có dòng trống giữa khổ, A4 không hiệu chỉnh nghỉ khổ.

A5 sinh từng cụm bằng VieNeu, chỉnh cao độ và tốc độ trước khi ghép, làm mềm đầu cuối cụm và lưu vị trí từng khoảng nghỉ bằng chỉ số mẫu. Các vòng sau dùng lại cùng cụm giọng. A6 đọc WAV đã ghi, đo từ khung RMS cuối có tiếng ở cụm trước tới khung đầu có tiếng ở cụm sau. Kích thước khung là 5 ms, ngưỡng −36 dB so với đỉnh RMS từng cụm. Đây là ước lượng theo năng lượng, có thể lệch ở phụ âm yếu và âm ngân.

| Loại nghỉ | Mốc khởi tạo | Nguồn |
|---|---:|---|
| Vế có dấu câu | 80 ms | Tham số thiết kế |
| Nửa dòng | 200 ms | Tham số thiết kế |
| Dòng | 360 ms | Trung vị nhóm nghỉ ngắn của kho mẫu hiện có |
| Cặp lục bát | 1.200 ms | Tham số thiết kế |
| Khổ | 2.235 ms | Trung vị nhóm nghỉ dài của kho mẫu hiện có |

Các mốc dòng và khổ được tính lại từ `profiles/style_features.json`. Kho mẫu chưa được gán nhãn vị trí nghỉ thủ công nên chúng là giá trị đại diện. Cần kiểm tra bằng thí nghiệm nghe.

A4 dùng sai lệch trung bình của mỗi loại và phần bù ở từng vị trí để tránh trường hợp các sai lệch trái dấu triệt tiêu nhau. A4 trừ đi 80% sai lệch đo được ở vị trí hoặc nhóm vượt dung sai, trong giới hạn tại `agents/prosody.py`. Mặc định cho phép 3 lượt sửa sau bản đầu. Biến `MAX_STYLE_RETRIES` điều khiển giới hạn.

- `converged` nghĩa là có điểm nghỉ, đủ số đo và mọi vị trí nghỉ đều có sai lệch trong ±30 ms. Xem `max_abs_error` và `pause_events`.
- `no_pauses` nghĩa là không có ranh giới giữa các cụm để đo.
- `missing_measurement` nghĩa là không đo được đầy đủ.
- `max_retries` nghĩa là hết lượt. `at_bounds` nghĩa là các tham số không thể điều chỉnh thêm.
- `FAILED` phân biệt lỗi thực thi với lý do dừng chỉnh nhịp. `DONE` có nghĩa đã hoàn tất xuất kết quả, kể cả khi chưa hội tụ.

Bản chọn ưu tiên hội tụ, đủ số đo, độ lệch tuyệt đối lớn nhất ở từng vị trí thấp nhất rồi mới xét điểm phong cách khi bằng nhau. `style_score` giữ công thức cũ để đối chiếu với thí nghiệm trước, gồm nghỉ ngắn, nghỉ dài và độ biến thiên F0. Nó không phải điểm nghe của con người. Điểm có thể giảm dù sai số nhịp giảm. Trường best_style_round đánh dấu vòng có điểm phong cách cao nhất để nghe đối chiếu với bản chọn.

## Tệp đầu ra

- `outputs/<job_id>.wav` là bản được chọn. `outputs/<job_id>_poem.txt` là văn bản đã duyệt.
- `outputs/<job_id>.json` lưu `best_round`, `stop_reason`, `converged`, `round_history` và thông số từng vòng.
- `outputs/runs/<job_id>/<run_id>/` giữ WAV mỗi vòng và cụm giọng dạng NPZ để không tổng hợp lại. Các bản này chiếm thêm dung lượng và có thể chứa giọng riêng tư. Không đưa lên Git.
- Kết quả cũ vẫn đọc được. Chúng thiếu mốc từng cụm nên không thể suy ra chính xác độ hội tụ theo cách đo mới.

## Dify

Mỗi lần gọi tổng hợp thực hiện một vòng. Giữ nguyên `job_id`, tăng `retries` thêm một và truyền lại thông số từ `next_params` khi `should_retry` là true. Nếu chỉ truyền hai trường dòng và khổ như trước, máy chủ khôi phục các trường khác từ vòng liền trước của cùng phiên. Điểm lượt vừa đo nằm ở `last_style_score`, điểm bản chọn ở `style_score`. WAV tải về ứng với `best_round`. Kiểm tra `stop_reason` và `converged` riêng biệt.

Nếu dùng `/api/preprocess-url`, đặt `DIFY_IMAGE_HOSTS` trong môi trường bằng các tên máy chủ ảnh tin cậy, phân cách bởi dấu phẩy, không gồm giao thức hay đường dẫn. API không tự đi theo chuyển hướng. Tải ảnh trực tiếp qua `/api/preprocess` không cần danh sách này. Giới hạn mỗi ảnh là 16 MiB.

Khi có `DIFY_API_KEY`, mọi đường dẫn trừ `/health` yêu cầu tiêu đề `X-API-Key` tương ứng, kể cả đường dẫn âm thanh. Khi không có khóa, API vẫn cho phép truy cập cục bộ không xác thực. Trước khi mở tunnel, cấu hình khóa ở cả hai đầu và kiểm tra quyền truy cập. Không chia sẻ tệp bí mật, URL nội bộ hoặc tệp giọng riêng tư.

## Đánh giá chất lượng

So sánh bản đầu và bản được chọn trên cùng văn bản, giọng, tốc độ và cao độ. Báo cáo số bài, số lần hội tụ, sai lệch theo từng loại và sai lệch lớn nhất ở một vị trí. Xáo trộn thứ tự khi nghe và chấm riêng độ tự nhiên, đúng nhịp, rõ lời và biểu cảm. Các CSV lịch sử chưa ghép cặp nên không chứng minh riêng tác dụng của vòng lặp mới.
