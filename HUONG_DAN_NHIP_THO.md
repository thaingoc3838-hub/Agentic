# Kiểm tra nhịp, ngữ điệu và độ mềm của bản ngâm

[Chạy thử](#chay-thu) · [Đọc JSON](#doc-json) · [Làm mềm](#lam-mem) · [Chia cụm và sửa nhịp](#nhip) · [Chọn bản](#chon-ban) · [Dify](#dify) · [Nghe A/B và đo lại](#so-sanh)

**Bắt đầu bằng `best_round` và `converged`.** Mở WAV của vòng được chọn, tìm vị trí ngắt bất thường rồi mới xem điểm phong cách. Ba câu hỏi dưới đây dùng ba nhóm dữ liệu khác nhau.

| Câu hỏi | Xem ở đâu trong JSON? | Cách đọc |
|---|---|---|
| Bài có nghỉ đúng chỗ, đúng độ dài? | `phrase_plan`, `pause_events`, `rhythm_detail` | So chỗ ngắt với ý thơ. Kiểm tra đủ số đo và sai số lớn nhất trong từng nhóm |
| Giọng có lên xuống rõ hơn mà vẫn giữ tông? | `pitch_gain`, `pitch_improved`, `eval_detail.pitch_hz_std` | So độ biến thiên, trung vị và độ rộng F0 với bản đạt nhịp ban đầu |
| Tiếng cao có gắt hoặc cụm bị đứt quãng? | `softness_edits`, `internal_pause_edits`, `internal_gaps` | Nghe lại đúng cụm được đánh dấu và đối chiếu bản gốc ở cùng âm lượng |

<a id="chay-thu"></a>
## 1. Tạo một bản ngâm từ TXT

Dùng PowerShell trong thư mục chứa `main.py`. Cần `venv`, `venv_tts`, mô hình VieNeu đã tải và giọng được phép sử dụng tại `data/ref/ref_A.wav`. Xem [cài đặt](docs/LENH_CHAY.md#cai-dat) nếu còn thiếu.

```powershell
.\venv\Scripts\python.exe -X utf8 demo_rhythm.py data/ground_truth/tho02.txt --speaker A --rate 0.96 --pitch -0.3 --softness 0.65
```

Demo chạy A2 bằng luật, dùng tham số đã đặt và bỏ qua OCR, Gemini, Drive. Ghi lại đường dẫn WAV và JSON ở hai dòng cuối. Trong VS Code, **Terminal → Run Task → NCKH: Ngâm thử ngoại tuyến** dùng cấu hình khác, `tho01.txt`, giọng A, tốc độ 1×, tông 0. Hai tác vụ còn lại mở Streamlit và chạy [bộ kiểm thử ngoại tuyến](docs/LENH_CHAY.md#cai-dat).

Khi nhập ảnh qua [CLI hoặc Streamlit](docs/LENH_CHAY.md#tu-anh), kiểm tra dấu câu và dòng trống trước khi duyệt. `main.py --local` tắt Drive. Các bước nhận dạng và phân tích cảm xúc vẫn có thể gọi Gemini.

<a id="doc-json"></a>
## 2. Tìm bản được chọn và vị trí cần nghe

- `outputs/<job_id>.wav` là WAV thành phẩm mono 48 kHz. `outputs/<job_id>_poem.txt` chứa lời đã duyệt.
- `outputs/<job_id>.json` lưu cấu hình, kết quả của bản chọn và `round_history` của từng lần thử. `stop_reason` cho biết vì sao vòng lặp dừng ở lần thử cuối.
- `outputs/runs/<job_id>/<run_id>/` chứa `round_01.wav`, các vòng sau và `voice_*.npz`. Cache lưu cụm giọng sau chỉnh tốc độ và tông, trước khi mở rộng F0, xử lý khoảng lặng và giảm lực. Giữ các tệp này tại máy nếu cần phát lại.

Nhập đường dẫn JSON thật khi được hỏi. Khối sau in bảng vòng thử, sau đó liệt kê các điểm nghỉ thiếu số đo hoặc lệch quá 30 ms trong bản được chọn. Số thứ tự cụm bắt đầu từ 1.

```powershell
$path = Read-Host 'Đường dẫn JSON của phiên'
$j = Get-Content -LiteralPath $path -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
if (!$j.round_history) { throw 'Thiếu lịch sử vòng. Kiểm tra phiên và trường errors.' }
$j | Format-List status,stop_reason,converged,best_round,best_style_round,audio_path
$j.round_history | Format-Table round,converged,pitch_gain,pitch_improved,style_score,stop_reason
for ($i = 0; $i -lt $j.pause_events.Count; $i++) {
    $e = $j.pause_events[$i]
    $goal = $j.pause_targets.($e.kind)
    if ($null -eq $e.measured_ms -or $null -eq $goal -or [Math]::Abs($e.measured_ms - $goal) -gt 30) {
        [PSCustomObject]@{
            sau_cum = $i + 1
            loi = $(if ($j.phrase_plan.Count -gt $i) { $j.phrase_plan[$i][0] })
            loai = $e.kind
            dich_ms = $goal
            lenh_ms = $e.command_ms
            do_ms = $e.measured_ms
        }
    }
}
```

Nếu không có dòng cảnh báo, vẫn kiểm tra `converged`. Một cụm duy nhất không có điểm nghỉ để đo. Với JSON cũ thiếu mốc hoặc kế hoạch, dùng [bảng tổng hợp theo vòng](docs/LENH_CHAY.md#do-lai) khi có đủ dữ liệu. Không thể xác nhận hội tụ chỉ từ điểm của một WAV.

Để tìm tiếng bị giảm lực và mốc lặng trong cụm, chạy tiếp ở cùng cửa sổ. `time_ms` tính từ đầu bản chọn. Chia cho 1.000 để tìm giây tương ứng trên trình phát.

```powershell
$j.internal_gaps | Format-Table phrase,time_ms,gap_ms
$j.softness_edits | ForEach-Object {
    [PSCustomObject]@{
        cum = $_.phrase
        loi = $(if ($j.phrase_plan.Count -ge $_.phrase) { $j.phrase_plan[($_.phrase - 1)][0] })
        giam_luc_dB = $_.level_db
        giam_choi_dB = $_.presence_db
    }
} | Format-Table -AutoSize
```

<a id="lam-mem"></a>
## 3. Làm mềm những tiếng cao nghe gắt

A5 đo cao độ và mức âm của các khung có giọng trong cùng bản đọc. Khi một tiếng vừa cao vừa lớn so với mốc này, A5 giảm lực theo từng đoạn ngắn. Khi dải 2,2–5,5 kHz nổi bật, A5 giảm thêm độ chói ở dải đó. Phần bật hơi liền trước tiếng cao cũng được kiểm tra trong tối đa 150 ms. Khi thiếu dữ liệu cao độ, A5 giữ nguyên cụm. Bước này không dịch tông, không kéo giãn âm và không chỉnh lại mô hình VieNeu.

`--softness` nhận số từ 0 đến 1. Mặc định 0.65, có thể thử 0.4 để giữ lực nhấn nhiều hơn hoặc 0.85 nếu tiếng cao còn gắt. Đặt 0 để tắt. Ở mức mặc định, biên độ giảm tối đa khoảng 3,58 dB trên toàn dải và thêm khoảng 2,28 dB riêng ở dải chói. Đây là tham số thử nghiệm. Nên nghe so sánh ở cùng mức âm lượng.

### Chọn cách điều chỉnh

| Mục đích | Cách thực hiện |
|---|---|
| Chỉnh khi tổng hợp | Dùng `--softness` với `demo_rhythm.py` hoặc `main.py`. Trong Streamlit, chỉnh **Độ mềm của tiếng cao** trước khi tổng hợp. Với Dify, giữ cùng giá trị `softness` suốt phiên |
| Thử nhanh khi chỉ còn WAV và JSON | Chạy [`agents.softness`](docs/LENH_CHAY.md#mem-wav) trên WAV gốc. Bản mới nằm trong `softness/` cạnh nguồn, giữ độ dài và các mẫu ở khoảng nghỉ đã ghép. JSON ban đầu vẫn mô tả bản gốc |
| So mức 0 với 0,65 hoặc thay mức đã áp dụng | [Phát lại cùng cache](#so-sanh). A6 đo lại sau khi làm mềm. Biên có tiếng có thể thay đổi, kéo theo khác biệt về lệnh nghỉ hoặc vòng được chọn |

Với ít hơn 25 khung hữu thanh trên toàn bài, bước làm mềm giữ nguyên các cụm. `level_db` và `presence_db` là hai mức giảm lớn nhất trong một cụm, có thể xảy ra ở hai thời điểm khác nhau. Đừng cộng chúng thành mức giảm chung hay dùng số cụm đã chỉnh để kết luận chất lượng nghe.

<a id="nhip"></a>
## 4. A4 chia cụm, A5 ghép giọng và A6 đo nhịp

A4 lập và lưu `phrase_plan` từ văn bản đã duyệt. Ưu tiên dấu phẩy, chấm phẩy, hai chấm hoặc dấu ` / ` có khoảng trắng hai bên. Nếu chưa có chỗ ngắt, lục bát thử nhịp 3–3 và 4–4, thất ngôn thử 4–3. A4 thử một số nhịp khác khi có nguy cơ tách tên riêng, số từ với danh từ hoặc từ ghép trong danh sách. Nếu không có vị trí phù hợp, A4 giữ cả dòng. Thơ tự do giữ nhịp theo dấu ngắt và xuống dòng. Lục bát có nghỉ cuối cặp. Chỉ hiệu chỉnh nghỉ khổ khi có dòng trống giữa khổ.

Ví dụ, với dòng lục bát `Vân xem trang trọng khác vời`, luật tự động tránh cắt đôi từ `trang trọng` và thử ngắt sau `Vân xem`. Nếu người dùng đã chèn ` / `, A4 ưu tiên dấu ngắt đó, kể cả khi nó tách từ ghép. Cách ghi ngày `1/5` vẫn được giữ. Ranh giới khổ ưu tiên hơn cuối cặp. Không chèn nghỉ sau cụm cuối bài.

A5 sinh từng cụm bằng VieNeu, chỉnh cao độ và tốc độ trước khi ghép, làm mềm đầu cuối cụm và lưu vị trí từng khoảng nghỉ bằng chỉ số mẫu. Các vòng sau dùng lại cùng cụm giọng. A6 đọc WAV đã ghi, đo từ khung RMS cuối có tiếng ở cụm trước tới khung đầu có tiếng ở cụm sau. Kích thước khung là 5 ms, ngưỡng −36 dB so với đỉnh RMS từng cụm. Đây là ước lượng theo năng lượng, có thể lệch ở phụ âm yếu và âm ngân.

### Khoảng lặng bên trong một cụm

Mặc định, A5 rút ngắn phần rất nhỏ tiếng nằm giữa hai vùng có giọng trong cụm 2–6 tiếng không có dấu ngắt. Bước này chạy sau khi chỉnh cao độ và trước khi ghép cụm. Các khoảng nghỉ do kế hoạch quy định được chèn riêng sau đó.

- A5 tìm khoảng im từ 250 ms, lấy trung vị các khoảng 50 đến dưới 250 ms trong cùng bản đọc làm mốc và giới hạn mốc trong 100–200 ms. Nếu đủ 5 mẫu, chỉ xem xét khoảng dài ít nhất gấp đôi mốc. Nếu thiếu mẫu, A5 dùng thời lượng có tiếng trên mỗi tiếng để ước lượng thận trọng hơn.
- Chỉ cắt phần liên tục dưới −55 dB so với đỉnh RMS của cụm. Chừa tối thiểu 45 ms ở mỗi mép, nối mềm 5 ms, rút 40–500 ms mỗi lần. Nếu không đủ bằng chứng, A5 giữ nguyên. Mỗi vòng đều đọc lại cụm gốc.
- Trong JSON, `internal_pause_edits` ghi số thứ tự cụm từ 1, vị trí trong cụm gốc, độ dài và phần rút ngắn. A6 đo lại WAV đã ghép và lưu `internal_gaps` với `time_ms` tính từ đầu bản thu. Mốc 250 ms dùng để đánh dấu chỗ nên nghe lại. Một khoảng nghỉ dài vẫn có thể là chủ ý của người đọc.
- Để giữ nguyên các khoảng lặng và vẫn đo kết quả, thêm `--keep-internal-pauses` khi chạy `main.py` hoặc `demo_rhythm.py`, hoặc chọn **Giữ nguyên khoảng lặng bên trong cụm VieNeu** trong Streamlit. Với Dify, gửi `keep_internal_pauses` bằng `true` suốt các vòng của phiên. Tùy chọn này giữ cách chia cụm của A4.

### Khoảng nghỉ theo kế hoạch

| Vị trí | Khóa trong JSON | Mục tiêu hiện tại | Giới hạn lệnh A4 |
|---|---|---:|---:|
| Vế có dấu ngắt, kể cả ` / ` | `pause_clause_ms` | 80 ms | 20–300 ms |
| Trong dòng do luật tự chia | `pause_half_ms` | 200 ms | 60–400 ms |
| Cuối dòng | `pause_line_ms` | 360 ms | 150–700 ms |
| Cuối cặp lục bát | `pause_couplet_ms` | 1.200 ms | 500–2.200 ms |
| Giữa hai khổ | `pause_stanza_ms` | 2.235 ms | 800–3.500 ms |

Các mốc dòng và khổ được tính lại từ `profiles/style_features.json`. Kho mẫu chưa được gán nhãn vị trí nghỉ thủ công nên chúng là giá trị đại diện. Cần kiểm tra bằng thí nghiệm nghe.

**Ví dụ tính một lượt sửa.** Mục tiêu nghỉ dòng là 360 ms. A5 chèn `command_ms = 360` nhưng A6 đo `measured_ms = 410` vì hai mép cụm còn lặng. Sai số là +50 ms. A4 trừ 80% sai số, nên lệnh mới tại vị trí này là `360 − 0,8 × 50 = 320 ms`. Phải đo WAV tiếp theo để biết kết quả.

[A4](agents/a4_planner.py) chỉnh `plan_params` khi sai lệch trung bình của nhóm vượt 30 ms. Nếu vị trí hoặc nhóm vượt ngưỡng, A4 cũng tính lệnh cho từng vị trí rồi lưu chênh lệch so với lệnh nhóm vào `pause_offsets_ms`. Vì thế hai vị trí lệch +50 và −50 ms vẫn được xử lý khi trung bình bằng 0.

### Khi nào vòng lặp dừng?

Mặc định có một lượt đầu và tối đa ba lượt sửa **dùng chung** cho nhịp và ngữ điệu. Với demo, có thể đặt `$env:MAX_STYLE_RETRIES` trước khi chạy. Giá trị `0` chỉ cho phép lượt đầu.

| `stop_reason` ở lượt vừa đo | Cách hiểu |
|---|---|
| `null` | Còn lượt và có thể sửa nhịp hoặc thử mở rộng F0 |
| `converged` | Có ít nhất một ranh giới, đo đủ mọi vị trí. Cả độ lệch trung bình của từng nhóm và sai số tuyệt đối lớn nhất đều trong 30 ms. Vòng này không cần hoặc không còn lượt thử F0 |
| `no_pauses` | Không có ranh giới để đánh giá. Xem lại văn bản và cách chia cụm |
| `missing_measurement` | Thiếu nhóm hoặc vị trí chưa đo được. Xem `measured`, `count` và `measured_ms` |
| `max_retries` | Lượt cuối chưa đạt nhịp và đã hết lượt sửa |
| `at_bounds` | Chỉnh thêm cũng không thay đổi được lệnh nhóm hay phần bù vị trí |

`status = FAILED` báo lỗi thực thi, xem `errors`. Với demo và CLI, `DONE` cho biết đã hoàn tất xuất kết quả. Luôn đọc riêng `converged` của **bản chọn**, vì bản đó có thể thuộc vòng sớm hơn.

<a id="chon-ban"></a>
## 5. Chọn bản ngâm sau khi đo

### Khi nào giọng được thử lên xuống mạnh hơn?

`pitch_shift` dịch tông toàn bài theo bán âm. `pitch_gain` mở rộng đường cao độ quanh trung vị tần số cơ bản (F0). `softness` điều chỉnh lực và độ chói. Cả ba có thể cùng hoạt động trong một phiên.

Sau khi đạt nhịp với `pitch_gain = 1`, A4 chỉ thử tăng hệ số khi còn lượt, có ít nhất 25 khung F0 hữu thanh, có trung vị và độ rộng hợp lệ, độ lệch chuẩn F0 dương và thấp hơn đích trên 8 Hz. Mỗi bước tăng tối đa 0,3, hệ số tối đa 1,6. Nếu phải dùng hết lượt để sửa nhịp, kết quả có thể giữ hệ số 1.

A5 dùng Praat PSOLA trên các cụm gốc của VieNeu sau chỉnh tốc độ và tông. Hệ số này điều khiển mức mở rộng quanh trung vị F0 của giọng đang đọc. Mỗi khung chỉ được dịch tối đa 2,5 bán âm. A5 giữ cụm gốc nếu thiếu dữ liệu cao độ hoặc biên tiếng dịch quá 5 ms. Mỗi lần thử lấy lại cụm từ cache, tránh chỉnh chồng nhiều lần. Cài `praat-parselmouth` vào `venv` theo `requirements.txt`.

A6 đo lại WAV. `converged` chỉ báo nhịp trong dung sai. Để đánh dấu `pitch_improved`, khoảng cách từ độ lệch chuẩn F0 tới đích phải giảm ít nhất 0,5 Hz, khoảng P90–P10 phải rộng thêm ít nhất 0,2 bán âm, trung vị lệch tối đa 1,5 bán âm và số khung hữu thanh còn ít nhất 90% so với đối chứng. Đây là các ngưỡng kỹ thuật thử nghiệm. Cần nghe để đánh giá độ tự nhiên và thanh điệu tiếng Việt.

[Bộ chọn](agents/feedback.py) so bản thử với bản nền đã đạt nhịp ở hệ số 1. Chỉ giữ ứng viên vẫn đạt nhịp, có `pitch_improved = true`, có cùng các thành phần đo được, điểm phong cách không giảm và số khoảng lặng nội bộ từ 250 ms không tăng. Trong các ứng viên đạt yêu cầu, ưu tiên điểm phong cách cao hơn, tiếp đến điểm F0 cao hơn, sau cùng là hệ số nhỏ hơn.

Nếu các bản thử bị loại, hệ thống giữ bản nền. Nếu chưa có bản nền đạt nhịp, bộ chọn ưu tiên vòng đạt nhịp, đủ số đo, sai số lớn nhất thấp hơn rồi mới đến điểm phong cách cao hơn. `best_style_round` chỉ ghi vòng có điểm cao nhất. Ví dụ, một vòng có điểm cao hơn nhưng còn lệch 45 ms vẫn có thể nhường chỗ cho vòng đã đạt nhịp.

### Điểm cao hơn có nghĩa gì?

[A6](agents/a6_eval.py) chấm mức gần hồ sơ tham chiếu toàn bài. Mỗi thành phần có điểm `1 / (1 + abs(value - target) / scale)`. `target` là trung vị kho tham chiếu đã lọc, `scale` lấy độ lệch chuẩn của kho hoặc mức sàn, tùy số nào lớn hơn.

| Thành phần | Mức sàn | Khi thiếu |
|---|---:|---|
| Trung bình nghỉ ngắn, từ 150 đến dưới 900 ms | 40 ms | Tính 0 điểm |
| Trung bình nghỉ dài, từ 900 ms | 400 ms | Bỏ qua thành phần |
| Độ lệch chuẩn F0 | 8 Hz | Bỏ qua thành phần |

`style_score` là trung bình các điểm được tính, làm tròn 3 chữ số thập phân. `speech_ratio` và `energy_db_mean` dùng để chẩn đoán. [Phép đo toàn bài](agents/a3_style.py) phân loại khoảng lặng theo độ dài. Phép đo nhịp đối chiếu từng ranh giới với mục tiêu văn bản. Vì vậy, một bản có thể đạt toàn bộ mốc nghỉ nhưng điểm phong cách vẫn giảm. Điểm gần 1 thể hiện gần hồ sơ hơn trên các thành phần đo được. Muốn kết luận tiếng Việt nghe mềm và tự nhiên hơn cần nghe đối chiếu.

<a id="dify"></a>
## 6. Đọc đúng kết quả Dify

Một yêu cầu tổng hợp xử lý một vòng. Qua đường chạy nền, đợi `RUNNING` chuyển sang `DONE` hoặc `FAILED`. Khi `DONE`, đọc `should_retry` để quyết định có gọi lượt kế tiếp hay không. API có thể trả `DONE` trong khi JSON trên máy đang ở `EVALUATED` sau A6.

| Dữ liệu cần xem | Trường trong phản hồi API |
|---|---|
| Vòng vừa thử | `last_style_score`, `last_pitch_gain`, `pitch_hz_std`, `rhythm_detail`, `used_params` |
| Bản WAV đang được chọn | `best_round`, `style_score`, `pitch_gain`, `selected_pitch_hz_std`, `converged`, `pitch_improved`, `internal_gaps`, `softness_edits` |
| Điều khiển vòng sau | `job_id`, `should_retry`, `stop_reason`, `next_params` |

Khi `should_retry = true`, giữ `job_id`, tăng `retries` một đơn vị và gửi lại cả năm lệnh nghỉ từ `next_params`. Giữ nguyên lời, thể thơ, giọng, tốc độ, tông, `keep_internal_pauses` và `softness`. Máy chủ khôi phục hệ số và phần bù từ **lượt vừa thử**, kể cả khi WAV đang chọn thuộc vòng khác. Khi `should_retry = false`, tải `audio_endpoint` với cùng thông tin xác thực.

Xem [lệnh PowerShell và cách tra trạng thái](docs/LENH_CHAY.md#dify) cùng [sơ đồ giao tiếp Dify](docs/DAC_TA_HE_THONG.md#dify). Không đưa khóa, WAV riêng tư hoặc cache giọng lên GitHub.

<a id="so-sanh"></a>
## 7. Nghe A/B và đo trên cùng cụm VieNeu

Chọn **một** mục đích ở dòng `$test` trước khi dán cả khối. Mỗi lần chạy tạo hai phiên và một thư mục báo cáo mới. Lệnh lấy đường dẫn JSON từ chính lần chạy đó, tránh chọn nhầm tệp khi có nhiều phiên trong `outputs/`.

| `$test` | Bản A | Bản B phát lại từ A |
|---|---|---|
| `'mem'` | Tắt làm mềm, vẫn xử lý khoảng lặng | Bật mức 0,65, giữ cách xử lý khoảng lặng |
| `'lang'` | Giữ khoảng lặng gốc, tắt làm mềm | Cho phép rút ngắn khoảng lặng, vẫn tắt làm mềm |

Giữ nguyên `MAX_STYLE_RETRIES` cho cả hai bản. Dùng cùng tệp tham chiếu, cấu hình và hồ sơ đo. Chọn `'lang'` với mức mềm 0 để tách tác động của xử lý khoảng lặng. Hai chế độ đều cho phép A4 thử ngữ điệu.

```powershell
$test = 'mem'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$py = '.\venv\Scripts\python.exe'
$common = @('data/ground_truth/tho02.txt', '--speaker', 'A', '--rate', '0.96', '--pitch', '-0.3')
if ($test -eq 'mem') {
    $before = @('--softness', '0')
    $after = @('--softness', '0.65')
} elseif ($test -eq 'lang') {
    $before = @('--softness', '0', '--keep-internal-pauses')
    $after = @('--softness', '0')
} else { throw 'Chọn mem hoặc lang.' }

& $py -X utf8 demo_rhythm.py @common @before | Tee-Object -Variable logA
if ($LASTEXITCODE -ne 0 -or !$logA) { throw 'Dừng vì chưa tạo được bản A.' }
$a = Get-Item -LiteralPath $logA[-1] -ErrorAction Stop
if ($a.Extension -ne '.json') { throw 'Kiểm tra đường dẫn JSON bản A.' }

& $py -X utf8 demo_rhythm.py @common @after --replay $a.FullName | Tee-Object -Variable logB
if ($LASTEXITCODE -ne 0 -or !$logB) { throw 'Dừng vì chưa tạo được bản B.' }
$b = Get-Item -LiteralPath $logB[-1] -ErrorAction Stop
$meta = Get-Content -LiteralPath $b.FullName -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
if ($meta.replay_of -ne $a.BaseName -or $meta.job_id -ne $b.BaseName) { throw 'Sai cặp phiên.' }

$report = "outputs/kiem_tra/$test/$($b.BaseName)"
& $py -X utf8 benchmark_audio.py --compare $b.FullName --report-dir $report
if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra JSON, WAV và cache của cả hai bản.' }
Import-Csv -LiteralPath "$report/paired_scores.csv" -Encoding UTF8 | Format-List file_*,softness_*,softened_phrases_*,internal_gap_count_*,converged_*,max_error_ms_*,pitch_hz_std_*,style_score_*,delta_score
```

Trong cùng cửa sổ, mở từng WAV. Dừng phát trước khi mở bản kế tiếp. Khi đánh giá với nhiều người, đổi ngẫu nhiên thứ tự A/B và ẩn tên cấu hình.

```powershell
Invoke-Item -LiteralPath ([IO.Path]::ChangeExtension($a.FullName, '.wav'))
```

```powershell
Invoke-Item -LiteralPath ([IO.Path]::ChangeExtension($b.FullName, '.wav'))
```

### Nếu đã có bản A

Dùng JSON của một demo `tho02` với đúng thông số bên dưới. Thay các đối số nếu cấu hình gốc khác. Ví dụ này phù hợp khi bản A tắt làm mềm và cho phép xử lý khoảng lặng.

```powershell
$py = '.\venv\Scripts\python.exe'
$old = Read-Host 'Đường dẫn JSON của demo gốc'
& $py -X utf8 demo_rhythm.py data/ground_truth/tho02.txt --speaker A --rate 0.96 --pitch -0.3 --softness 0.65 --replay $old
```

`--replay` yêu cầu demo dùng giọng A hoặc B, đúng lời đã duyệt, thể thơ, tốc độ, tông, tệp giọng và đúng một `voice_*.npz` trong thư mục phiên gốc. Chương trình giữ `phrase_plan` cũ hoặc khôi phục luật chia cũ nếu thiếu trường này. Để thử **cách chia cụm mới**, chạy lại từ TXT, bỏ `--replay`.

### Khi benchmark không ghép được cặp

1. Truyền cho [`--compare`](docs/LENH_CHAY.md#bao-cao) **JSON bản B** nằm trực tiếp trong `outputs/`. `replay_of` phải trỏ đến mã bản A. Tên WAV và JSON của từng phiên phải khớp `job_id`. Bản tải lại có tiền tố `download_` hay WAV hậu xử lý riêng không đủ dữ liệu để dùng thay bản gốc.
2. Kiểm tra cùng lời, thể thơ, giọng, tốc độ, tông, mục tiêu, kế hoạch cụm nếu có và thứ tự loại nghỉ. Benchmark đối chiếu SHA-256 của cache, đo lại cả hai WAV, yêu cầu đủ vị trí và cùng các thành phần được chấm.
3. Có thể đưa nhiều JSON bản B sau `--compare`. Mỗi bảng chỉ nhận một cặp trên mỗi cache và một cặp cho mỗi bài trong cùng cấu hình giọng, tốc độ, tông. Tách các thử nghiệm độ mềm và khoảng lặng ra hai báo cáo. `primary=True` đánh dấu cấu hình có nhiều cặp nhất.

[Benchmark toàn kho](benchmark_audio.py) phân nhóm từ JSON và lịch sử. Demo TXT hiện tại có thể thuộc `Agentic – Rhythm + Pitch` kể cả khi hệ số được chọn bằng 1. `loop_version` nhận `rhythm_pitch_monitor` khi giữ lặng và `rhythm_pitch_continuity` khi cho phép rút ngắn. Xem thêm `softness` và `softened_phrases`. Thiếu thông tin nhận diện có thể khiến WAV vào `Other`. Phép ghép tự động dành cho thí nghiệm F0 trước khi có xử lý khoảng lặng, nên dùng `--compare` cho hai thử nghiệm trên.

### Báo cáo kết quả nghe

Ghi số bài, số vị trí đã đo, số vị trí đạt ±30 ms, sai số lớn nhất, F0, số khoảng lặng nội bộ và điểm phong cách. Chấm riêng độ rõ lời, nhịp, thanh điệu, mức gắt ở tiếng cao và biểu cảm. Nếu hai bản chọn hệ số ngữ điệu khác nhau, ghi lại cả hai hệ số vì người nghe đang so kết quả toàn vòng.

Trong [thí nghiệm F0 trên ba bài](experiments/README.md), điểm trung bình tăng từ 0,3350 lên 0,3447. Trong [thí nghiệm khoảng lặng](experiments/continuity/README.md), số khoảng từ 250 ms giảm từ 15 xuống 0, điểm giảm từ 0,3447 xuống 0,3150. Cả hai thí nghiệm giữ 58/58 vị trí nghỉ đạt dung sai. Các số liệu này chưa đánh giá cảm nhận về độ mềm.
