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

## Làm mềm những tiếng cao nghe gắt

A5 đo cao độ và mức âm của các khung có giọng trong cùng bản đọc. Khi một tiếng vừa cao vừa lớn so với mốc này, A5 giảm lực theo từng đoạn ngắn. Khi dải 2,2–5,5 kHz nổi bật, A5 giảm thêm độ chói ở dải đó. Phần bật hơi liền trước tiếng cao cũng được kiểm tra trong tối đa 150 ms. Khi thiếu dữ liệu cao độ, A5 giữ nguyên cụm. Bước này không dịch tông, không kéo giãn âm và không chỉnh lại mô hình VieNeu.

`--softness` nhận số từ 0 đến 1. Mặc định 0.65, có thể thử 0.4 để giữ lực nhấn nhiều hơn hoặc 0.85 nếu tiếng cao còn gắt. Đặt 0 để tắt. Ở mức mặc định, biên độ giảm tối đa khoảng 3,58 dB trên toàn dải và thêm khoảng 2,28 dB riêng ở dải chói. Đây là tham số thử nghiệm. Nên nghe so sánh ở cùng mức âm lượng.

### Sửa một WAV đã có

Chạy trong PowerShell tại thư mục dự án. Chọn bản WAV thành phẩm mono 48 kHz và giữ tệp JSON cùng tên cạnh WAV. Mỗi lần chạy tạo một bản mới trong thư mục con `softness` cạnh bản gốc. Ví dụ trên máy có bản lục bát dùng để thử nghiệm.

```powershell
.\venv\Scripts\python.exe -X utf8 -m agents.softness "outputs\demo_kiemtra_lucbat_2cb7b2cdf8.wav" --softness 0.65
```

Lệnh giữ nguyên độ dài và các mẫu âm thanh trong khoảng nghỉ đã ghép. Khi thử mức khác, luôn chọn lại bản gốc để tránh chỉnh chồng. Nếu WAV đã được xử lý ở một mức trước đó, dùng tùy chọn phát lại cache bên dưới để thay đổi mức làm mềm từ cụm giọng ban đầu.

### Chạy toàn bộ vòng A4–A5–A6

```powershell
.\venv\Scripts\python.exe -X utf8 demo_rhythm.py data/ground_truth/tho02.txt --speaker A --rate 0.96 --pitch -0.3 --softness 0.65
```

Dùng `--replay` với JSON của bản gốc để chạy lại đúng cache thay vì sinh giọng mới. A6 đo lại sau khi A5 làm mềm. Biên có tiếng phụ thuộc vào mức âm đo được nên A4 có thể thay đổi độ dài khoảng nghỉ hoặc chọn vòng cao độ khác. Khi tái hiện các thử nghiệm trước khi có bước làm mềm, truyền `--softness 0`.

- Trong Streamlit, chỉnh **Độ mềm của tiếng cao** trước khi tổng hợp. Khi chạy từ ảnh, `main.py` nhận cùng tùy chọn `--softness`.
- Với Dify, gửi trường số `softness` và giữ cùng giá trị ở mọi lần gọi của một phiên.
- `softness_edits` trong JSON ghi số thứ tự cụm từ 1, độ giảm lực tối đa `level_db` và độ giảm thêm tối đa ở dải chói `presence_db`. Hai mức này có thể đạt cực đại tại các thời điểm khác nhau. Chúng mô tả mức điều chỉnh, không phải đánh giá của người nghe.

## Cách đọc kết quả

A4 lập và lưu `phrase_plan` từ văn bản đã duyệt. Ưu tiên dấu phẩy, chấm phẩy, hai chấm hoặc dấu ` / ` có khoảng trắng hai bên. Nếu chưa có chỗ ngắt, lục bát thử nhịp 3–3 và 4–4, thất ngôn thử 4–3. A4 thử một số nhịp khác khi có nguy cơ tách tên riêng, số từ với danh từ hoặc từ ghép trong danh sách. Nếu không có vị trí phù hợp, A4 giữ cả dòng. Thơ tự do giữ nhịp theo dấu ngắt và xuống dòng. Lục bát có nghỉ cuối cặp. Chỉ hiệu chỉnh nghỉ khổ khi có dòng trống giữa khổ.

Ví dụ, A4 đổi `Vân xem trang / trọng khác vời` thành `Vân xem / trang trọng khác vời`. Đây là luật cục bộ, có thể nhận sai cụm nghĩa. Khi duyệt bài, có thể đặt dấu ` / ` ở nơi muốn ngắt. Cách ghi ngày như `1/5` vẫn được giữ. Khi chạy `--replay`, hệ thống giữ kế hoạch của bản gốc và khôi phục luật cũ nếu JSON chưa có `phrase_plan`. Muốn thử cách chia mới trên một văn bản cũ, chạy lần đầu với tệp TXT và bỏ `--replay`.

A5 sinh từng cụm bằng VieNeu, chỉnh cao độ và tốc độ trước khi ghép, làm mềm đầu cuối cụm và lưu vị trí từng khoảng nghỉ bằng chỉ số mẫu. Các vòng sau dùng lại cùng cụm giọng. A6 đọc WAV đã ghi, đo từ khung RMS cuối có tiếng ở cụm trước tới khung đầu có tiếng ở cụm sau. Kích thước khung là 5 ms, ngưỡng −36 dB so với đỉnh RMS từng cụm. Đây là ước lượng theo năng lượng, có thể lệch ở phụ âm yếu và âm ngân.

### Khoảng lặng bên trong một cụm

Mặc định, A5 rút ngắn phần rất nhỏ tiếng nằm giữa hai vùng có giọng trong cụm 2–6 tiếng không có dấu ngắt. Bước này chạy sau khi chỉnh cao độ và trước khi ghép cụm. Các khoảng nghỉ do kế hoạch quy định được chèn riêng sau đó.

- A5 tìm khoảng im từ 250 ms, lấy trung vị các khoảng 50 đến dưới 250 ms trong cùng bản đọc làm mốc và giới hạn mốc trong 100–200 ms. Nếu đủ 5 mẫu, chỉ xem xét khoảng dài ít nhất gấp đôi mốc. Nếu thiếu mẫu, A5 dùng thời lượng có tiếng trên mỗi tiếng để ước lượng thận trọng hơn.
- Chỉ cắt phần liên tục dưới −55 dB so với đỉnh RMS của cụm. Chừa tối thiểu 45 ms ở mỗi mép, nối mềm 5 ms, rút 40–500 ms mỗi lần. Nếu không đủ bằng chứng, A5 giữ nguyên. Mỗi vòng đều đọc lại cụm gốc.
- Trong JSON, `internal_pause_edits` ghi số thứ tự cụm từ 1, vị trí trong cụm gốc, độ dài và phần rút ngắn. A6 đo lại WAV đã ghép và lưu `internal_gaps` với `time_ms` tính từ đầu bản thu. Mốc 250 ms dùng để đánh dấu chỗ nên nghe lại. Một khoảng nghỉ dài vẫn có thể là chủ ý của người đọc.
- Để giữ nguyên các khoảng lặng và vẫn đo kết quả, thêm `--keep-internal-pauses` khi chạy `main.py` hoặc `demo_rhythm.py`, hoặc chọn **Giữ nguyên khoảng lặng bên trong cụm VieNeu** trong Streamlit. Với Dify, gửi `keep_internal_pauses` bằng `true` suốt các vòng của phiên. Tùy chọn này giữ cách chia cụm của A4.

### Khoảng nghỉ theo kế hoạch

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

### Cách chọn bản thu khi đã đạt nhịp

A4 giữ lại bản đạt nhịp đầu tiên có `pitch_gain = 1` làm đối chứng. Nếu còn lượt, có ít nhất 25 khung F0 hữu thanh và độ lệch chuẩn F0 thấp hơn đích trên 8 Hz, A4 thử tăng độ tương phản của đường cao độ. Mỗi bước tăng tối đa 0,3, hệ số tối đa là 1,6. Tùy số lần phải sửa nhịp, có thể hết lượt trước khi thử ngữ điệu.

A5 dùng Praat PSOLA trên các cụm gốc của VieNeu sau chỉnh tốc độ và tông. Hệ số này điều khiển mức mở rộng quanh trung vị F0 của giọng đang đọc. Mỗi khung chỉ được dịch tối đa 2,5 bán âm. A5 giữ cụm gốc nếu thiếu dữ liệu cao độ hoặc biên tiếng dịch quá 5 ms. Mỗi lần thử lấy lại cụm từ cache, tránh chỉnh chồng nhiều lần. Cài `praat-parselmouth` vào `venv` theo `requirements.txt`.

A6 đo lại WAV. `converged` chỉ báo nhịp trong dung sai. Để đánh dấu `pitch_improved`, khoảng cách từ độ lệch chuẩn F0 tới đích phải giảm ít nhất 0,5 Hz, khoảng P90–P10 phải rộng thêm ít nhất 0,2 bán âm, trung vị lệch tối đa 1,5 bán âm và số khung hữu thanh còn ít nhất 90% so với đối chứng. Đây là các ngưỡng kỹ thuật thử nghiệm. Cần nghe để đánh giá độ tự nhiên và thanh điệu tiếng Việt.

Chỉ nhận bản chỉnh cao độ khi đạt nhịp, cải thiện F0, có cùng các chỉ số đo được, điểm phong cách không giảm và số khoảng lặng nội bộ từ 250 ms không tăng so với đối chứng trong cùng phiên. Điều kiện này so các vòng với cùng chế độ xử lý khoảng lặng. Trong số đó, ưu tiên điểm phong cách cao hơn rồi tới điểm F0 và hệ số nhỏ hơn. Nếu không có bản phù hợp, giữ bản đạt nhịp gốc. Khi không vòng nào đạt nhịp, ưu tiên đủ phép đo và sai lệch lớn nhất thấp hơn. `best_style_round` ghi lại vòng có điểm cao nhất kể cả khi nhịp chưa đạt.

Công thức `style_score` vẫn dùng thời gian nghỉ ngắn, nghỉ dài và độ lệch chuẩn F0. Ghi nhận độ rộng F0, số khung và trung vị chỉ để bảo vệ chất lượng khi chọn bản. Điểm phong cách không phản ánh đầy đủ chất lượng nghe.

## Tệp đầu ra

- `outputs/<job_id>.wav` là bản được chọn. `outputs/<job_id>_poem.txt` là văn bản đã duyệt.
- `outputs/<job_id>.json` lưu `best_round`, `stop_reason`, `converged`, `round_history` và thông số từng vòng.
- `outputs/runs/<job_id>/<run_id>/` giữ WAV mỗi vòng và cụm giọng dạng NPZ để không tổng hợp lại. Các bản này chiếm thêm dung lượng và có thể chứa giọng riêng tư. Không đưa lên Git.
- Kết quả cũ vẫn đọc được. Chúng thiếu mốc từng cụm nên không thể suy ra chính xác độ hội tụ theo cách đo mới.

## Dify

Mỗi lần gọi tổng hợp thực hiện một vòng. Giữ nguyên `job_id`, tăng `retries` thêm một và truyền lại thông số từ `next_params` khi `should_retry` là true. Nếu chỉ truyền hai trường dòng và khổ như trước, máy chủ khôi phục các trường khác từ vòng liền trước của cùng phiên. Điểm lượt vừa đo nằm ở `last_style_score`, điểm bản chọn ở `style_score`. WAV tải về ứng với `best_round`. Nhịp có thể đã đạt trong khi `should_retry` vẫn là `true` để thử ngữ điệu. Dùng `should_retry` để điều khiển vòng lặp. Xem `pitch_improved` và `selected_pitch_hz_std` cho bản được chọn.

Nếu dùng `/api/preprocess-url`, đặt `DIFY_IMAGE_HOSTS` trong môi trường bằng các tên máy chủ ảnh tin cậy, phân cách bởi dấu phẩy, không gồm giao thức hay đường dẫn. API không tự đi theo chuyển hướng. Tải ảnh trực tiếp qua `/api/preprocess` không cần danh sách này. Giới hạn mỗi ảnh là 16 MiB.

Khi có `DIFY_API_KEY`, mọi đường dẫn trừ `/health` yêu cầu tiêu đề `X-API-Key` tương ứng, kể cả đường dẫn âm thanh. Khi không có khóa, API vẫn cho phép truy cập cục bộ không xác thực. Trước khi mở tunnel, cấu hình khóa ở cả hai đầu và kiểm tra quyền truy cập. Không chia sẻ tệp bí mật, URL nội bộ hoặc tệp giọng riêng tư.

## Nghe thử hai bản với cùng giọng

Dán cả khối sau vào PowerShell trong thư mục dự án. Lần đầu chạy VieNeu với nhịp mới của A4 và giữ khoảng lặng gốc. Lần sau phát lại đúng cụm giọng đã sinh và bật bước rút ngắn. Chỉ chạy một phiên cùng bài tại một thời điểm vì lệnh lấy JSON mới nhất.

```powershell
$py = ".\venv\Scripts\python.exe"
$bai = "data/ground_truth/tho02.txt"
& $py -X utf8 demo_rhythm.py $bai --speaker A --rate 0.96 --pitch -0.3 --keep-internal-pauses
if ($LASTEXITCODE -ne 0) { throw "Chưa tạo được bản gốc." }
$goc = Get-ChildItem -Path "outputs\demo_tho02_*.json" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
& $py -X utf8 demo_rhythm.py $bai --speaker A --rate 0.96 --pitch -0.3 --replay $goc.FullName
if ($LASTEXITCODE -ne 0) { throw "Chưa tạo được bản nghe thử." }
$moi = Get-ChildItem -Path "outputs\demo_tho02_*.json" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
& $py -X utf8 benchmark_audio.py --compare $moi.FullName --report-dir outputs/kiem_tra/khoang_lang
```

Nghe bản gốc, sau đó dừng phát trước khi mở bản mới.

```powershell
Invoke-Item -LiteralPath ([IO.Path]::ChangeExtension($goc.FullName, ".wav"))
```

```powershell
Invoke-Item -LiteralPath ([IO.Path]::ChangeExtension($moi.FullName, ".wav"))
```

Xem [kết quả đo khoảng lặng và giới hạn của thí nghiệm](experiments/continuity/README.md).

## Đo trước và sau bằng cùng cụm VieNeu

Chạy lại bản cũ với `demo_rhythm.py --replay` và đúng các tùy chọn ban đầu. Truyền JSON **mới** cho `--compare`. Ví dụ PowerShell chạy từ thư mục dự án, thay đường dẫn ở dòng thứ hai bằng JSON của bản đối chứng đang có trên máy.

```powershell
$py = ".\venv\Scripts\python.exe"
$old = "outputs\demo_tho01_b508527896.json"
& $py -X utf8 demo_rhythm.py data/ground_truth/tho01.txt --speaker A --rate 0.96 --pitch -0.3 --replay $old
if ($LASTEXITCODE -ne 0) { throw "Không tạo được bản replay." }
$replay = Get-ChildItem -Path "outputs\demo_tho01_*.json" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
& $py -X utf8 benchmark_audio.py --compare $replay.FullName --report-dir outputs/kiem_tra
```

Mỗi JSON phải có `replay_of`. Chương trình kiểm tra cấu hình, các điểm nghỉ và mã SHA-256 của cache, đo lại cả hai WAV và ghi `paired_scores.csv`. Có thể truyền nhiều đường dẫn JSON sau `--compare`. Mỗi bộ cụm giọng chỉ dùng một lần trong một bảng. Để quét toàn bộ kho WAV và lưu báo cáo ở nơi khác, dùng lệnh sau.

```powershell
& $py -X utf8 benchmark_audio.py --report-dir outputs/kiem_tra/toan_bo
```

Benchmark đọc JSON và lịch sử từng vòng. Cột `loop_version` tách chế độ chỉ đo khoảng lặng (`rhythm_pitch_monitor`) và có rút ngắn (`rhythm_pitch_continuity`) trong nhóm chỉnh nhịp và cao độ. So sánh tự động trong bảng ghép cặp gốc chỉ dùng phiên bản thử cao độ trước khi có bước xử lý khoảng lặng. Dùng `--compare` để đo cặp thử nghiệm mới. Trong `quantitative_audio_analysis.csv`, xem `included` và `exclusion` để biết từng WAV được sử dụng ra sao. Bảng `paired_scores.csv` tách các cấu hình. Mỗi bài chỉ được tính một lần trong nhóm chính (`primary=True`). Hình 5 so sánh từng cặp trong nhóm chính. Xem [quy tắc chọn mẫu và kết quả](experiments/README.md).

## Đánh giá chất lượng

So sánh bản đầu và bản được chọn trên cùng văn bản, giọng, tốc độ và cao độ. Báo cáo số bài, số lần hội tụ, sai lệch theo từng loại và sai lệch lớn nhất ở một vị trí. Xáo trộn thứ tự khi nghe và chấm riêng độ tự nhiên, đúng nhịp, rõ lời và biểu cảm. Các CSV lịch sử chưa ghép cặp nên không chứng minh riêng tác dụng của vòng lặp mới.
