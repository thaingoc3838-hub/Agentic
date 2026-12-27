# Đặc tả hệ thống ngâm thơ Việt

[Trang chính](../README.md) · [Sơ đồ gốc SVG](so-do-he-thong.svg) · [Lệnh cho từng module](LENH_CHAY.md) · [Mã đồ thị](../workflow.py)

Hệ thống nhận ảnh bài thơ hoặc văn bản UTF-8, giọng tham chiếu và tùy chọn trình diễn. Mỗi bài có một [`Job`](../schemas.py) lưu văn bản, cấu hình và lịch sử đo. Kết quả gồm bản ngâm WAV 48 kHz, lời đã duyệt, JSON của phiên và liên kết Google Drive nếu được bật.

**Vòng A4–A5–A6 ưu tiên nhịp nghỉ.** Khi mọi điểm nghỉ đã đạt dung sai, hệ thống có thể thử tăng độ lên xuống của giọng. Mỗi lượt dùng lại các cụm giọng gốc. Bản được chọn có thể khác cả lượt cuối lẫn lượt có điểm phong cách cao nhất.

![Kiến trúc bảy tác nhân. A3 chuẩn bị mốc cho A4 và A6. Sau mỗi lần đo, hệ thống quyết định sửa nhịp, thử ngữ điệu hoặc chọn bản trước khi lưu và tải lên Drive.](so-do-he-thong.svg)

[Điều kiện lặp](#vong-phan-hoi) · [Xử lý giọng](#xu-ly-giong) · [Chọn bản](#chon-ban) · [Dify](#dify) · [Kiểm chứng](#kiem-chung)

## 1. Bốn cách đi vào hệ thống

| Điểm vào | Xử lý văn bản | Điều phối phần âm thanh |
|---|---|---|
| [CLI](../main.py) | `run_pipeline` chạy A1 → A2 → `human_review`. Chỉ dừng hỏi nếu dùng `-i` hoặc `--interactive` | Đồ thị đầy đủ trong `create_poetry_graph()`. A7 có thể tải Drive khi có cấu hình và không dùng `--local` |
| [Streamlit](../app_streamlit.py) | `step_until_human_review` dừng ở `WAITING_HUMAN`. Người dùng sửa thơ, chọn giọng và thông số | `resume_pipeline_after_review` kiểm tra lại văn bản, gọi A4 rồi vào đồ thị chung từ A5. Tải Drive mặc định tắt |
| [Demo văn bản](../demo_rhythm.py) | Đọc TXT → A2 bằng luật, đặt sẵn cảm xúc, tốc độ, cao độ | Dùng cùng hàm tiếp tục như web. Bỏ qua Gemini, Drive và truy vết trực tuyến. Cần mô hình cục bộ |
| [API cho Dify](../dify_api.py) | Dify tự điều phối OCR, sửa lời, duyệt và chọn cảm xúc. API cung cấp OpenCV, kiểm luật và mốc tham chiếu | Mỗi yêu cầu tổng hợp thực hiện **một vòng**. Dify quyết định gọi tiếp theo `should_retry`. Tải Drive qua yêu cầu riêng |

A3 chạy trước khi phục vụ bài thơ. CLI có tám nút LangGraph vì A4 tách thành khởi tạo và hiệu chỉnh, có một nút duyệt lời, còn A3 nằm ngoài đồ thị. Web và demo dùng chung bốn nút cuối của đồ thị.

## 2. Trách nhiệm và dữ liệu trao đổi

| Tác nhân | Dữ liệu đọc | Xử lý và dữ liệu ghi |
|---|---|---|
| [A1 · Thị giác](../agents/a1_vision.py) | `image_path` | Chuyển xám, chỉnh nghiêng, khử nhiễu, tăng tương phản và cắt ảnh. Gemini đọc ảnh thành `title`, `raw_text`, `uncertain_words`. `ocr_confidence` được ước lượng từ tỷ lệ chữ chưa chắc chắn |
| [A2 · Kiểm tra](../agents/a2_verifier.py) | `raw_text` | Bỏ số thứ tự, tách khổ, đếm tiếng, nhận diện `luc_bat`, `that_ngon` hoặc `tu_do`. Ghi `poem_type`, `flags`, `verified_text`. Gọi LLM khi có `[?]` và được bật |
| [A3 · Đặc trưng](../agents/a3_style.py) | `data/style_refs/*.mp3` | Đo khoảng nghỉ, F0, năng lượng và tỷ lệ có tiếng vào [style_features.json](../profiles/style_features.json). [Phân cụm](../agents/a3_speakers.py) và [lập hồ sơ](../agents/a3_profile.py) tạo thêm dữ liệu A/B |
| [A4 · Lập kế hoạch](../agents/a4_planner.py) | Lời đã duyệt, thể thơ, mốc A3, lựa chọn người dùng hoặc kết quả A6 | Tạo `phrase_plan`, `pause_targets`, `plan_params`, cảm xúc, tốc độ và tông. Mỗi lần sửa, cập nhật lệnh nghỉ và `pause_offsets_ms` hoặc tăng `pitch_gain` quanh `pitch_center_hz`. |
| [A5 · Tổng hợp](../agents/a5_run.py) | Kế hoạch, WAV tham chiếu A/B hoặc `custom_ref_audio`, bộ cụm của phiên | Gọi [VieNeu-TTS](../agents/a5_synth.py) trong `venv_tts` khi cần. Xử lý ngữ điệu, khoảng ngắt trong cụm và độ mềm rồi ghép WAV. Ghi `pause_events`, `internal_pause_edits` và `softness_edits`. |
| [A6 · Đánh giá](../agents/a6_eval.py) | WAV từng vòng, biên cụm, mục tiêu và kho đặc trưng | Đo nhịp vào `rhythm_detail`, ghi `internal_gaps`, chấm `style_score` và `eval_detail` toàn bài. Sau khi A6 thành công, [`record_round`](../agents/feedback.py) lưu một bản chụp độc lập vào `round_history`. |
| [A7 · Xuất kết quả](../agents/a7_drive.py) | Bản chọn và lời đã duyệt | Nút `a7_drive` trong đồ thị gọi [publish_best](../agents/feedback.py) để lưu cục bộ trước. Nếu bật Drive và có OAuth, A7 tải TXT/WAV lên `Poetry_Pipeline/Outputs/<ngày>/<tên bài>` rồi ghi `drive_links` |

### Quy tắc cần lưu ý

- A2 có nhánh chấp nhận gần đúng khi ít nhất 75% số dòng khớp số tiếng. A2 giữ nguyên OCR nếu bản sửa đổi số dòng, vị trí dòng trống hoặc dòng vốn không có `[?]`. Luật hiện tại chưa kiểm tra đầy đủ vần và bằng trắc. Muốn đo CER cần văn bản chuẩn.
- Sau khi người dùng sửa, hệ thống đếm lại tiếng và cập nhật cờ cảnh báo. Web xóa phân tích cảm xúc cũ nếu văn bản thay đổi. A4 dùng mức dự phòng 0,96× và −0,5 bán âm nếu gọi Gemini phân tích cảm xúc gặp lỗi.
- A3 phân cụm MFCC và F0 bằng K-Means với hai cụm. Nhãn A/B cần đối chiếu bằng tai. Hai hồ sơ riêng chưa điều khiển vòng lặp. A4 và A6 cùng đọc `reference_stats()` từ kho đặc trưng chung. Giọng A/B được chọn qua tệp WAV ở A5.
- Trong đồ thị cục bộ, nút xuất gọi `publish_best` trước khi xét tải Drive. Với Dify, máy chủ chọn và lưu bản tốt nhất tính đến **mỗi lần trả kết quả**. Yêu cầu tải Drive được gửi riêng.

<a id="vong-phan-hoi"></a>
## 3. Vòng điều khiển A4–A5–A6

[`initial_plan`](../agents/a4_planner.py) chạy trước lượt đầu. Nó đặt `pitch_gain = 1`, chưa chọn tâm F0 và chưa có phần bù riêng. Ở mỗi lượt, A5 tạo một WAV, A6 đo WAV đó và bộ điều phối ghi kết quả. **F0** là tần số cơ bản của giọng. Hệ thống chỉ thử mở rộng biến thiên F0 sau khi có bản đạt nhịp.

```mermaid
flowchart TD
    I["A4 khởi tạo kế hoạch và mục tiêu nghỉ"] --> S["A5 xử lý cụm gốc, ghép WAV và lưu biên"]
    S --> E["A6 đo nhịp, F0, khoảng ngắt trong cụm và điểm phong cách"]
    S -->|Lỗi| F["FAILED, dừng trước khi chọn bản"]
    E -->|Lỗi| F
    E --> H["Ghi lượt vừa đo vào round_history"]
    H --> P{"Có ranh giới và đo đủ?"}
    P -->|Không| N["no_pauses hoặc missing_measurement"]
    P -->|Có| C{"Mọi điểm nghỉ đạt ±30 ms?"}
    C -->|Chưa| L{"Còn lượt sửa?"}
    L -->|Không| X["max_retries"]
    L -->|Có| B{"Lệnh hoặc phần bù thay đổi?"}
    B -->|Không| Y["at_bounds"]
    B -->|Có| R["A4 bù sai số theo nhóm và vị trí"]
    C -->|Đạt| G{"Còn lượt và có thể tăng pitch_gain?"}
    G -->|Có| T["A4 tăng biến thiên F0, giữ các lệnh nghỉ"]
    G -->|Không| V["converged"]
    R --> S
    T --> S
    N --> O["Chọn bản từ lịch sử và lưu WAV, TXT, JSON"]
    X --> O
    Y --> O
    V --> O
    O --> D["A7 tải lên Drive nếu bật và đã xác thực"]
```

`MAX_STYLE_RETRIES` mặc định bằng **3**. Vòng đầu có `retries = 0`. Sửa nhịp và thử ngữ điệu **dùng chung** số lượt sửa, nên tối đa có bốn lần đo với cấu hình mặc định. Sau mỗi lần thử F0, A6 kiểm tra lại nhịp. Nếu nhịp lệch, A4 có thể quay về sửa nhịp khi còn lượt.

| Kết quả của `stop_reason` | Ý nghĩa sau lượt đo |
|---|---|
| `no_pauses` | Bài không có ranh giới giữa các cụm để đánh giá nhịp. |
| `missing_measurement` | Thiếu một nhóm nghỉ dự kiến hoặc thiếu phép đo ở một vị trí. |
| `converged` | Đạt nhịp và đã hết lượt hoặc không thể tăng hệ số F0 thêm theo điều kiện bên dưới. |
| `max_retries` | Chưa đạt nhịp và đã hết lượt sửa. |
| `at_bounds` | Chưa đạt nhịp, còn lượt nhưng cả lệnh nhóm và phần bù đều không đổi sau khi tính lại. |
| `None` (JSON `null`) | Cần chạy tiếp. Có thể đã đạt nhịp nhưng vẫn còn một lượt thử ngữ điệu hợp lệ. |

Hai trường hợp thiếu dữ liệu đầu tiên đều có `converged = False`. Một lượt A5 hoặc A6 gặp lỗi sẽ đi theo nhánh thất bại riêng. [`route_after_evaluation`](../workflow.py) quyết định đường đi của LangGraph. Với [Dify](#dify), phía gọi điều phối các lượt dựa trên `should_retry`.

### Mục tiêu và giới hạn lệnh

| Ranh giới | Trường | Mục tiêu hiện tại (ms) | Lệnh cho phép (ms) | Cách xác định |
|---|---|---:|---:|---|
| Giữa vế | `pause_clause_ms` | 80 | 20–300 | Dấu phẩy, chấm phẩy, hai chấm hoặc dấu `/` đứng riêng giữa hai khoảng trắng |
| Nửa dòng | `pause_half_ms` | 200 | 60–400 | Ưu tiên lục bát 3–3 hoặc 4–4, thất ngôn 4–3 nếu phù hợp cụm nghĩa |
| Hết dòng | `pause_line_ms` | 360 | 150–700 | Dòng thường trước dòng kế tiếp |
| Hết cặp | `pause_couplet_ms` | 1.200 | 500–2.200 | Dòng chẵn trong khổ lục bát còn dòng tiếp |
| Hết khổ | `pause_stanza_ms` | 2.235 | 800–3.500 | Dòng cuối trước một khổ khác |

[Bộ chia cụm](../agents/prosody.py) thử các vị trí cắt theo thứ tự ưu tiên để tránh tách tên riêng, từ ghép, số từ và một số cụm từ liền nghĩa. Có thể đặt nhịp thủ công bằng ` / ` trong lời đã duyệt. Thơ tự do chỉ ngắt theo dấu và xuống dòng. Nghỉ khổ ưu tiên hơn nghỉ cặp. Cụm cuối bài không có khoảng nghỉ nối tiếp. Vòng lặp chỉ đánh giá những loại thực sự có mặt.

Hai mốc dòng và khổ là trung vị các giá trị trung bình nghỉ ngắn và dài theo từng bản tham chiếu. `reference_stats()` loại tên tệp bắt đầu bằng 11–14 và chỉ tính thống kê nghỉ với bản có ít nhất năm nghỉ ngắn. Ba mốc khác là tham số thiết kế. Thay kho tham chiếu có thể thay hai mốc này. Kho chưa có nhãn thủ công cho từng ranh giới.

### Từ lệnh chèn đến số đo thực

1. A5 ghi bốn chỉ số mẫu `left < start ≤ end < right`. Đoạn `[left, start)` là cụm trước, `[start, end)` là khoảng chèn và `[end, right)` là cụm sau. Hai cụm phải có độ dài dương.
2. A6 đọc WAV đã ghi, chia từng cụm thành khung RMS 5 ms. Ngưỡng hoạt động là −36 dB so với đỉnh RMS của chính cụm đó. `measured_ms` tính từ cuối khung có tiếng cuối cùng bên trái đến đầu khung có tiếng đầu tiên bên phải. Mép im của giọng có thể làm số đo lớn hơn `command_ms`.
3. Với nhóm `k`, đặt `e_i = measured_ms[i] − target[k]`, `delta[k] = mean(e_i)`. Nếu thiếu một số đo, nhóm không có `delta` hợp lệ. Hệ thống đòi hỏi cả trị tuyệt đối của sai số trung bình và `max_abs_error` từng nhóm đều ≤ 30 ms. Hai sai số trái dấu không thể che nhau.
4. Nếu `|delta[k]| > 30`, lệnh nhóm mới là `clamp(lệnh nhóm cũ − 0,8 × delta[k])`. Với vị trí vượt ngưỡng hoặc thuộc nhóm vượt ngưỡng, lệnh vị trí mới là `clamp(command_ms[i] − 0,8 × e_i)`. Các lệnh khác giữ nguyên. Hàm `clamp` giới hạn theo bảng trên.
5. A4 lưu `phần bù mới = lệnh vị trí mới − lệnh nhóm mới`. A5 cộng lại hai thành phần khi ghép. Cách này tránh trừ cùng một sai số hai lần.

**Ví dụ.** Một nghỉ dòng có mục tiêu và lệnh ban đầu cùng bằng 360 ms. A6 đo 410 ms. Sai số +50 ms dẫn đến lệnh mới 320 ms. Nếu phần im ở mép giọng vẫn là 50 ms thì A6 sẽ đo khoảng 370 ms, còn lệch 10 ms. Với mép giọng ổn định và lệnh chưa chạm giới hạn, sai số dự kiến còn khoảng 20% sau một lượt. Đây là ước lượng có điều kiện. Sai số khung đo, phụ âm yếu và giới hạn lệnh có thể làm vòng lặp dừng trước khi đạt đích.

<a id="xu-ly-giong"></a>
### A5 xử lý giọng theo thứ tự nào?

[`_voices`](../agents/a5_run.py) tìm bộ cụm NPZ trong thư mục phiên. Khóa phụ thuộc lời từng cụm, tốc độ, độ dịch tông, tần số lấy mẫu và nội dung giọng tham chiếu. Khi chưa có bộ cụm, VieNeu-TTS sinh giọng, A5 áp dụng `pitch_shift`, `speech_rate` và cắt mép trước khi lưu. Lượt sau bắt đầu từ **cụm gốc đã lưu**, tránh cộng dồn hiệu ứng của WAV trước.

| Thứ tự | Xử lý và giới hạn | Trường có thể kiểm tra |
|---|---|---|
| 1. [Ngữ điệu](../agents/intonation.py) | Khi hệ số lớn hơn 1, dùng PSOLA để mở rộng đường F0 quanh tâm. Giới hạn dịch cục bộ ±2,5 bán âm. Giữ cụm gốc nếu thiếu điểm cao độ hoặc biên tiếng dịch quá 5 ms. | `pitch_gain`, `pitch_center_hz` |
| 2. [Độ liền mạch](../agents/continuity.py) | Với cụm 2–6 tiếng không có dấu ngắt, chỉ rút phần đủ yên, chừa 45 ms ở hai mép và cắt tối đa 500 ms mỗi lần. `keep_internal_pauses = True` bỏ qua bước rút. A6 vẫn ghi nhận các khoảng trong cụm từ 250 ms trở lên. | `internal_pause_edits`, `internal_gaps` |
| 3. [Độ mềm](../agents/softness.py) | So sánh F0, âm lượng và năng lượng dải 2.200–5.500 Hz với chính bản đọc. Ưu tiên giảm lực ở tiếng cao và mạnh, giữ các tiếng cao đã nhẹ. Mức `softness` nằm trong 0–1, mặc định 0,65. Bỏ qua nếu bằng 0 hoặc có dưới 25 khung hữu thanh trong bài. | `softness_edits` ghi số thứ tự cụm và mức giảm `level_db`, `presence_db` |
| 4. [Ghép WAV](../agents/prosody.py) | Cộng lệnh nhóm với phần bù riêng, chèn im lặng giữa các cụm rồi ghi WAV mono 48 kHz. | `audio_path`, `pause_events` |

`pitch_shift` dịch tông chung theo bán âm, còn `pitch_gain` điều khiển độ lên xuống quanh tâm. A4 giữ nguyên lời, giọng, tốc độ, tông cơ sở, tùy chọn khoảng lặng trong cụm và độ mềm khi lặp.

### Điều kiện thử ngữ điệu sau khi đạt nhịp

[`next_pitch_gain`](../agents/a4_planner.py) chỉ đề xuất tăng khi A6 đã đo đủ và đạt nhịp, có ít nhất 25 khung hữu thanh, trung vị và độ rộng F0 hợp lệ, độ lệch chuẩn F0 dương và thấp hơn đích **trên 8 Hz**. Bộ điều phối còn phải có lượt sửa.

- Mức tăng là giá trị nhỏ hơn giữa 0,3 và `0,5 × (đích − độ lệch chuẩn) / độ lệch chuẩn`. Hệ số tối đa là **1,6**. Khi tăng lần đầu, A4 lấy trung vị F0 của lượt đạt nhịp làm tâm và giữ tâm đó cho các lần tăng tiếp theo.
- Nếu hệ số đề xuất không tăng nữa hoặc hết lượt, nhánh đã đạt nhịp trả `converged`. Trạng thái này xác nhận nhịp, ngay cả khi độ biến thiên F0 vẫn cách xa đích.
- Ví dụ với bốn lượt, hệ thống có thể sửa nhịp ở vòng 2, sau đó thử hệ số 1,3 và 1,6 ở vòng 3 và 4. Nếu đã dùng hết ba lần sửa để đạt nhịp thì không còn lần thử F0.

<a id="chon-ban"></a>
### Chọn bản thu từ toàn bộ lịch sử

[`_select_round` và `publish_best`](../agents/feedback.py) tách quyết định **khi nào dừng** khỏi quyết định **xuất WAV nào**.

1. Tìm bản nền tốt nhất trong các lượt `pitch_gain = 1`. Xếp lần lượt theo đạt nhịp, đủ số đo, sai số tuyệt đối lớn nhất nhỏ hơn, rồi điểm phong cách cao hơn. Nếu không có bản nền đạt nhịp, dùng chính thứ tự này trên mọi lượt.
2. Để đánh dấu `pitch_improved`, so bản thử với **lượt đầu tiên đạt nhịp ở hệ số 1**. Cần giữ ít nhất 90% số khung hữu thanh, trung vị F0 lệch tối đa ±1,5 bán âm, độ rộng P90–P10 tăng ít nhất 0,2 bán âm và sai số độ lệch chuẩn F0 giảm ít nhất 0,5 Hz.
3. Khi bản nền đã đạt nhịp, chỉ xét bản thử cũng đạt nhịp, có `pitch_improved = True`, không tăng số khoảng ngắt dài trong cụm, có cùng tập thành phần đo được và `style_score` không giảm so với bản nền.
4. Trong các bản thử hợp lệ, ưu tiên điểm phong cách cao hơn, tiếp đến điểm thành phần F0 cao hơn rồi hệ số nhỏ hơn. Nếu không bản thử nào đạt yêu cầu, giữ bản nền.

`best_round` là vòng đã xuất, còn `best_style_round` là vòng có điểm phong cách cao nhất. `stop_reason` mô tả lần quyết định dừng. Các số đo ở cấp gốc của `Job` sau khi xuất thuộc về bản được chọn. Dùng `round_history[-1]` để đọc lượt vừa chạy.

### Điểm phong cách toàn bài

A6 còn chạy phép đo độc lập tại 22.050 Hz với ngưỡng RMS −12 dB so với trung vị. Khoảng nghỉ từ 150 đến dưới 900 ms thuộc nhóm ngắn, từ 900 ms thuộc nhóm dài. pYIN đo F0 trong khoảng 70–400 Hz.

Điểm thành phần là `1 / (1 + |giá trị − trung vị tham chiếu| / thang đo)`. Thang đo là độ lệch chuẩn quần thể của kho tham chiếu với mức sàn 40 ms cho nghỉ ngắn, 400 ms cho nghỉ dài và 8 Hz cho độ lệch chuẩn F0. `style_score` lấy trung bình ba điểm thành phần này. Thiếu nghỉ ngắn nhận 0 điểm cho thành phần đó. Thiếu nghỉ dài hoặc F0 thì bỏ qua thành phần tương ứng. Năng lượng và tỷ lệ có tiếng chỉ để quan sát.

## 4. Trạng thái, lưu trữ và lỗi

[schemas.Job](../schemas.py) là cấu trúc Pydantic dùng chung. `job_id` xác định đầu ra và `run_id` xác định thư mục cụm âm thanh. `Job.save()` ghi tệp tạm rồi thay thế JSON. Khi chạy lại trên web từ một bài đã có kết quả, hệ thống tạo mã bài mới.

| Đường dẫn | Nội dung |
|---|---|
| `outputs/<job_id>.json` | Trạng thái, văn bản, lệnh, lịch sử đo, vòng chọn, lý do dừng, lỗi và liên kết Drive |
| `outputs/<job_id>.wav` và `outputs/<job_id>_poem.txt` | Bản chọn và lời đã duyệt |
| `outputs/runs/<job_id>/<run_id>/round_01.wav` | Bản đầu. Tên tăng theo vòng `02`, `03`, … |
| `outputs/runs/<job_id>/<run_id>/voice_*.npz` | Cụm giọng dùng cho ghép lại và phát lại thí nghiệm |
| `cache/ocr`, `cache/verify`, `cache/planner` | Bộ nhớ đệm các bước có thể gọi Gemini |

Trong đồ thị cục bộ, trạng thái đi từ `NEW` qua `OCR_DONE`, `VERIFIED`, `PLANNED`, một hoặc nhiều cặp `SYNTHESIZED` → `EVALUATED` rồi `DONE`. Web có thêm `WAITING_HUMAN`. Nếu A1, A2, A4 khởi tạo, A5 hay A6 trả `FAILED`, đồ thị dừng trước bước công bố. Lỗi A7 có thể xảy ra sau khi đã lưu bản cục bộ. Kiểm tra `errors` trước khi thử lại. `DONE` không đảm bảo `converged` hay đã tải lên Drive.

Các tệp trong `outputs/` là dữ liệu cục bộ, được [`.gitignore`](../.gitignore) loại trừ. A7 chỉ tải lời và WAV khi được yêu cầu. [Công cụ làm mềm WAV đã lưu](../agents/softness.py) đọc JSON cùng tên để giữ đúng biên cụm, ghi một bản riêng vào `outputs/softness/` và giữ bản nguồn.

<a id="dify"></a>
## 5. Giao thức Dify

Dify điều phối các lượt qua [FastAPI](../dify_api.py). Khi máy chủ đặt `DIFY_API_KEY`, mọi đường dẫn ngoài `/health` đều cần tiêu đề `X-API-Key`. Dùng biến bí mật của Dify để truyền giá trị. Các HTTP node phải dùng cùng máy chủ và thư mục phiên trong suốt bài.

```mermaid
sequenceDiagram
    participant D as Dify
    participant P as FastAPI
    participant W as Tác vụ A4–A5–A6
    D->>P: POST /api/preprocess hoặc /api/preprocess-url
    P-->>D: PNG đã xử lý
    D->>D: Nhận dạng chữ
    D->>P: POST /api/verify-rules
    P-->>D: cleaned_text, poem_type, flags
    D->>D: Sửa nếu cần, duyệt lời và đặt cảm xúc
    D->>P: POST /api/plan-init
    P-->>D: Mốc nghỉ dòng và khổ
    loop Lượt đầu và các lượt được yêu cầu chỉnh tiếp
        D->>P: POST /api/synth-eval-start
        P-->>D: RUNNING và job_id
        P->>W: Khởi tạo hoặc khôi phục lượt thử trước
        W->>W: A5 tạo WAV, A6 đo, ghi lịch sử và chọn bản
        loop Trong khi RUNNING
            D->>P: GET /api/synth-eval-status/{job_id}
            P-->>D: RUNNING, DONE hoặc FAILED
        end
        alt DONE và should_retry đúng
            D->>D: Giữ job_id, tăng retries, chuyển next_params
        else DONE và should_retry sai
            D->>P: GET /api/audio/{job_id}
            P-->>D: WAV của best_round
            opt Người dùng chọn tải Drive
                D->>P: POST /api/upload-drive
                P-->>D: drive_links hoặc lý do bỏ qua
            end
        else FAILED
            D->>D: Ghi nhận error và dừng
        end
    end
```

- **Một yêu cầu tổng hợp xử lý một lượt.** `DONE` là yêu cầu đã xong. Chỉ kết thúc chu trình thành công khi `should_retry = false`. Gọi đồng bộ bằng `POST /api/synth-eval` sẽ trả thẳng kết quả của một lượt. Xem [ví dụ gọi API](LENH_CHAY.md#dify).
- **Gửi lượt kế tiếp.** Bắt đầu với `retries = 0`. Khi cần sửa, tăng đúng một, gửi lại `job_id` cùng năm trường lệnh từ `next_params`. Giữ nguyên lời đã duyệt, thể thơ, giọng, tốc độ, tông, `keep_internal_pauses` và `softness`. Dùng mã mới khi đổi cấu hình hoặc chuyển bài.
- **Tiếp tục sau khi quay về bản cũ.** Với phiên khớp điều kiện, máy chủ lấy trạng thái từ `round_history[-1]` để A4 tính phần bù và hệ số mới. Ví dụ nếu vừa thử hệ số 1,3 nhưng bản đang xuất có hệ số 1,0 thì lần thử tiếp theo vẫn xuất phát từ 1,3.
- **Theo dõi tác vụ nền.** Nếu mã đang chạy, yêu cầu khởi động trùng mã trả HTTP 409. Trạng thái nền nằm trong bộ nhớ tiến trình. Sau khi khởi động lại, truy vấn trạng thái có thể trả HTTP 404 dù JSON và WAV còn trên đĩa.

| Dữ liệu phản hồi | Các trường cần đọc |
|---|---|
| Vòng vừa thử | `last_style_score`, `last_pitch_gain`, `pitch_hz_std`, `used_params`, `rhythm_detail` |
| Bản được chọn đến hiện tại | `best_round`, `style_score`, `pitch_gain`, `selected_pitch_hz_std`, `converged`, `audio_endpoint` |
| Quyết định của lượt vừa thử | `should_retry`, `stop_reason`, `next_params` |

<a id="kiem-chung"></a>
## 6. Kiểm chứng trên ba bài mẫu

Bảng dưới ghi lại **thí nghiệm hiệu chỉnh nhịp** trên ba bài mẫu. Phép so sánh chỉ xét vòng đầu và bản chọn trong cùng phiên. Không dùng các số này để suy ra tác động riêng của mở rộng F0, xử lý khoảng ngắt trong cụm hoặc làm mềm giọng.

Thử với `data/ground_truth/tho01.txt` đến `tho03.txt`, giọng A, tốc độ 0,96× và cao độ −0,3 bán âm. Mỗi bài dùng lại cùng cụm giọng qua `--replay`. So sánh vòng đầu với vòng được chọn của **cùng lần phát lại**. Cả ba bài chọn vòng 2.

| Bài | Thể thơ | Số nghỉ | Đạt ±30 ms trước → sau | Sai số lớn nhất trước → sau (ms) | Điểm phong cách trước → sau |
|---|---|---:|---:|---:|---:|
| tho01 | Thất ngôn | 7 | 0 → 7 | 73,08 → 14,62 | 0,303 → 0,233 |
| tho02 | Lục bát | 28 | 1 → 28 | 76,54 → 15,31 | 0,418 → 0,326 |
| tho03 | Thất ngôn | 23 | 1 → 23 | 62,06 → 12,42 | 0,478 → 0,446 |

Trên 58 vị trí, sai số tuyệt đối trung bình giảm từ **46,16 xuống 9,23 ms**. Số vị trí đạt dung sai tăng từ **2 lên 58**. Điểm phong cách toàn bài lại giảm cả ba lần. Hai phép đo dùng ngưỡng âm học và cách nhóm khác nhau. Kết quả cho thấy bộ điều khiển bám các mốc đã đặt tốt hơn trên ba bài này. Chưa đủ dữ liệu để kết luận người nghe đánh giá cao hơn.

Để kiểm chứng tiếp, giữ cố định giọng và lời, xáo trộn thứ tự bản đầu và bản chọn khi nghe, chấm độc lập độ rõ lời, nhịp, độ tự nhiên và biểu cảm. Nên bổ sung giọng B, thơ tự do và bài nhiều khổ. [Lệnh đo lại](LENH_CHAY.md#do-lai) dùng JSON tại máy. Mô hình, giọng và cụm âm thanh cá nhân không nằm trong kho nên một lần tổng hợp mới có thể cho số khác.

Để so sánh hai mức độ mềm, dùng cùng bài, giọng, tốc độ và tông, thay đổi riêng `softness`. Chạy [`demo_rhythm.py --replay`](../demo_rhythm.py) với JSON gốc rồi chuyển JSON của bản phát lại cho [`benchmark_audio.py --compare`](../benchmark_audio.py). Đối chiếu các cặp đã kiểm tra chung bộ cụm, nghe lại ở cùng mức âm lượng và đọc cả nhịp, cao độ lẫn điểm phong cách. [Bộ kiểm thử](../tests/) kiểm tra riêng quy tắc hội tụ, ngữ điệu, độ liền mạch, độ mềm và cách ghép cặp.
