# Đặc tả hệ thống ngâm thơ Việt

[Trang chính](../README.md) · [Sơ đồ gốc SVG](so-do-he-thong.svg) · [Lệnh cho từng module](LENH_CHAY.md) · [Mã đồ thị](../workflow.py)

**Đầu vào** là ảnh bài thơ hoặc văn bản UTF-8, giọng tham chiếu và tùy chọn trình diễn. **Đầu ra** gồm lời đã duyệt, bản ngâm WAV 48 kHz, lịch sử đo từng vòng và liên kết Drive nếu có. Đơn vị xử lý là một bài thơ trong một `Job`.

![Luồng A1–A7, kho tham chiếu ngoại tuyến và vòng hiệu chỉnh](so-do-he-thong.svg)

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
| [A4 · Lập kế hoạch](../agents/a4_planner.py) | Văn bản đã duyệt, thống kê A3, thông số người dùng hoặc kết quả A6 | Khởi tạo `emotion`, `speech_rate`, `pitch_shift`, `pause_targets` và `plan_params`. Khi sửa, cập nhật lệnh nhóm và `pause_offsets_ms` |
| [A5 · Tổng hợp](../agents/a5_run.py) | Lời, thể thơ, kế hoạch, giọng A/B hoặc `custom_ref_audio` | [Chia cụm](../agents/prosody.py), gọi [VieNeu](../agents/a5_synth.py) trong `venv_tts`, đổi cao độ và tốc độ từng cụm, cắt và làm mềm mép, chèn nghỉ. Ghi WAV cùng `pause_events` |
| [A6 · Đánh giá](../agents/a6_eval.py) | WAV từng vòng, mốc cụm, mục tiêu, thống kê A3 | Đo từng khoảng thành `rhythm_detail`. Tính riêng `style_score` và `eval_detail` trên toàn WAV. Tăng `eval_rounds` |
| [A7 · Xuất kết quả](../agents/a7_drive.py) | Bản chọn và lời đã duyệt | Nút `a7_drive` trong đồ thị gọi [publish_best](../agents/feedback.py) để lưu cục bộ trước. Nếu bật Drive và có OAuth, A7 tải TXT/WAV lên `Poetry_Pipeline/Outputs/<ngày>/<tên bài>` rồi ghi `drive_links` |

### Quy tắc cần lưu ý

- A2 có nhánh chấp nhận gần đúng khi ít nhất 75% số dòng khớp số tiếng. A2 giữ nguyên OCR nếu bản sửa đổi số dòng, vị trí dòng trống hoặc dòng vốn không có `[?]`. Luật hiện tại chưa kiểm tra đầy đủ vần và bằng trắc. Muốn đo CER cần văn bản chuẩn.
- Sau khi người dùng sửa, hệ thống đếm lại tiếng và cập nhật cờ cảnh báo. Web xóa phân tích cảm xúc cũ nếu văn bản thay đổi. A4 dùng mức dự phòng 0,96× và −0,5 bán âm nếu gọi Gemini phân tích cảm xúc gặp lỗi.
- A3 phân cụm MFCC và F0 bằng K-Means với hai cụm. Nhãn A/B cần đối chiếu bằng tai. Hai hồ sơ riêng chưa điều khiển vòng lặp. A4 và A6 cùng đọc `reference_stats()` từ kho đặc trưng chung. Giọng A/B được chọn qua tệp WAV ở A5.
- A5 lưu cụm giọng đã xử lý theo phiên. Khóa bộ nhớ đệm phụ thuộc nội dung cụm, tốc độ, cao độ, tần số lấy mẫu và dữ liệu giọng mẫu. Chỉ sửa khoảng nghỉ thì A5 ghép lại từ các cụm cũ. A4 không thay tốc độ, cao độ hay lời trong các lượt sửa nhịp.

## 3. Vòng điều khiển A4–A5–A6

```mermaid
flowchart TD
    I["A4 khởi tạo mục tiêu và lệnh nhóm"] --> S["A5 ghép WAV và ghi mốc cụm"]
    S --> E["A6 đo từng khoảng và chấm phong cách"]
    S -->|Lỗi| F["FAILED · ghi errors"]
    E -->|Lỗi| F
    E --> H["Ghi bản chụp vào round_history"]
    H --> P{"Có điểm nghỉ?"}
    P -->|Không| N["no_pauses"]
    P -->|Có| M{"Đo đủ?"}
    M -->|Không| U["missing_measurement"]
    M -->|Có| C{"Mọi sai số trong ±30 ms?"}
    C -->|Có| V["converged"]
    C -->|Không| L{"Còn lượt sửa?"}
    L -->|Không| X["max_retries"]
    L -->|Có| B{"Lệnh hoặc phần bù còn thay đổi?"}
    B -->|Không| Y["at_bounds"]
    B -->|Có| R["Tăng retries · A4 cập nhật lệnh và phần bù"]
    R --> S
    V --> O["Chọn vòng và xuất WAV, TXT, JSON"]
    X --> O
    Y --> O
    N --> O
    U --> O
    O --> G["A7 tải Drive nếu bật và đủ cấu hình"]
```

### Mục tiêu và giới hạn lệnh

| Ranh giới | Trường | Mục tiêu hiện tại (ms) | Lệnh cho phép (ms) | Cách xác định |
|---|---|---:|---:|---|
| Giữa vế | `pause_clause_ms` | 80 | 20–300 | Ưu tiên dấu phẩy, chấm phẩy, hai chấm |
| Nửa dòng | `pause_half_ms` | 200 | 60–400 | Khi thiếu dấu ngắt, lục bát 3–3 hoặc 4–4, thất ngôn 4–3 |
| Hết dòng | `pause_line_ms` | 360 | 150–700 | Dòng thường trước dòng kế tiếp |
| Hết cặp | `pause_couplet_ms` | 1.200 | 500–2.200 | Dòng chẵn trong khổ lục bát còn dòng tiếp |
| Hết khổ | `pause_stanza_ms` | 2.235 | 800–3.500 | Dòng cuối trước một khổ khác |

Thơ tự do chỉ ngắt theo dấu và xuống dòng. Nghỉ khổ ưu tiên hơn nghỉ cặp. Cụm cuối bài không có khoảng nghỉ nối tiếp. Vòng lặp chỉ đánh giá những loại thực sự có mặt.

Hai mốc dòng và khổ là trung vị các giá trị trung bình nghỉ ngắn và dài theo từng bản tham chiếu. `reference_stats()` loại tên tệp bắt đầu bằng 11–14 và chỉ tính thống kê nghỉ với bản có ít nhất năm nghỉ ngắn. Ba mốc khác là tham số thiết kế. Thay kho tham chiếu có thể thay hai mốc này. Kho chưa có nhãn thủ công cho từng ranh giới.

### Từ lệnh chèn đến số đo thực

1. A5 ghi bốn chỉ số mẫu `left ≤ start ≤ end ≤ right`. Đoạn `[left, start)` là cụm trước, `[start, end)` là khoảng chèn và `[end, right)` là cụm sau. Hai cụm phải có độ dài dương.
2. A6 đọc WAV đã ghi, chia từng cụm thành khung RMS 5 ms. Ngưỡng hoạt động là −36 dB so với đỉnh RMS của chính cụm đó. `measured_ms` tính từ cuối khung có tiếng cuối cùng bên trái đến đầu khung có tiếng đầu tiên bên phải. Mép im của giọng có thể làm số đo lớn hơn `command_ms`.
3. Với nhóm `k`, đặt `e_i = measured_ms[i] − target[k]`, `delta[k] = mean(e_i)`. Nếu thiếu một số đo, nhóm không có `delta` hợp lệ. Hệ thống đòi hỏi cả trị tuyệt đối của sai số trung bình và `max_abs_error` từng nhóm đều ≤ 30 ms. Hai sai số trái dấu không thể che nhau.
4. Nếu `|delta[k]| > 30`, lệnh nhóm mới là `clamp(lệnh nhóm cũ − 0,8 × delta[k])`. Với vị trí vượt ngưỡng hoặc thuộc nhóm vượt ngưỡng, lệnh vị trí mới là `clamp(command_ms[i] − 0,8 × e_i)`. Các lệnh khác giữ nguyên. Hàm `clamp` giới hạn theo bảng trên.
5. A4 lưu `phần bù mới = lệnh vị trí mới − lệnh nhóm mới`. A5 cộng lại hai thành phần khi ghép. Cách này tránh trừ cùng một sai số hai lần.

**Ví dụ.** Một nghỉ dòng có mục tiêu và lệnh ban đầu cùng bằng 360 ms. A6 đo 410 ms. Sai số +50 ms dẫn đến lệnh mới 320 ms. Nếu phần im ở mép giọng vẫn là 50 ms thì A6 sẽ đo khoảng 370 ms, còn lệch 10 ms. Với mép giọng ổn định và lệnh chưa chạm giới hạn, sai số dự kiến còn khoảng 20% sau một lượt. Đây là ước lượng có điều kiện. Sai số khung đo, phụ âm yếu và giới hạn lệnh có thể làm vòng lặp dừng trước khi đạt đích.

### Dừng và chọn bản thu

`MAX_STYLE_RETRIES` mặc định bằng 3. Vòng đầu có `retries = 0`, nên tối đa bốn bản. `stop_reason` nêu lý do dừng theo thứ tự trong sơ đồ. `at_bounds` nghĩa là cả lệnh nhóm lẫn phần bù đều không đổi sau khi tính lại. `no_pauses` và `missing_measurement` không được tính là hội tụ.

[record_round](../agents/feedback.py) giữ bản chụp độc lập của từng lần đo. `publish_best` xếp hạng theo thứ tự ưu tiên sau.

1. Vòng hội tụ.
2. Vòng có đủ phép đo.
3. Sai số tuyệt đối lớn nhất tại một vị trí nhỏ hơn.
4. Điểm phong cách cao hơn khi các tiêu chí trên bằng nhau. Nếu vẫn hòa, giữ vòng sớm hơn.

`best_round` là bản đã xuất. `best_style_round` có thể là một bản khác. `stop_reason` mô tả lần quyết định dừng, trong khi các số đo ở cấp gốc của `Job` sau khi xuất thuộc về bản chọn. Dùng `round_history[-1]` để đọc lượt vừa chạy.

### Điểm phong cách toàn bài

A6 còn chạy phép đo độc lập tại 22.050 Hz với ngưỡng RMS −12 dB so với trung vị. Khoảng nghỉ từ 150 đến dưới 900 ms thuộc nhóm ngắn, từ 900 ms thuộc nhóm dài. pYIN đo F0 trong khoảng 70–400 Hz.

Điểm thành phần là `1 / (1 + |giá trị − trung vị tham chiếu| / thang đo)`. Thang đo là độ lệch chuẩn quần thể của kho tham chiếu với mức sàn tương ứng 40 ms, 400 ms và 8 Hz. `style_score` lấy trung bình điểm nghỉ ngắn, nghỉ dài và độ lệch chuẩn F0. Thiếu nghỉ ngắn nhận 0 điểm cho thành phần đó. Thiếu nghỉ dài hoặc F0 thì bỏ qua thành phần tương ứng. Năng lượng và tỷ lệ có tiếng chỉ để quan sát.

## 4. Trạng thái, lưu trữ và lỗi

[schemas.Job](../schemas.py) là cấu trúc Pydantic dùng chung. `job_id` xác định đầu ra và `run_id` xác định thư mục cụm âm thanh. `Job.save()` ghi tệp tạm rồi thay thế JSON. Khi chạy lại trên web từ một bài đã có kết quả, hệ thống tạo mã bài mới.

| Đường dẫn | Nội dung |
|---|---|
| `outputs/<job_id>.json` | Trạng thái, văn bản, lệnh, lịch sử đo, vòng chọn, lý do dừng, lỗi và liên kết Drive |
| `outputs/<job_id>.wav` và `outputs/<job_id>_poem.txt` | Bản chọn và lời đã duyệt |
| `outputs/runs/<job_id>/<run_id>/round_01.wav` | Bản đầu. Tên tăng theo vòng `02`, `03`, … |
| `outputs/runs/<job_id>/<run_id>/voice_*.npz` | Cụm giọng dùng cho ghép lại và phát lại thí nghiệm |
| `cache/ocr`, `cache/verify`, `cache/planner` | Bộ nhớ đệm các bước có thể gọi Gemini |

Trạng thái thông thường đi từ `NEW` qua `OCR_DONE`, `VERIFIED`, `PLANNED`, một hoặc nhiều cặp `SYNTHESIZED` → `EVALUATED` rồi `DONE`. Web có thêm `WAITING_HUMAN`. Nếu A1, A2, A4 khởi tạo, A5 hay A6 trả `FAILED`, đồ thị dừng trước bước công bố. Lỗi A7 có thể xảy ra sau khi đã lưu bản cục bộ. Kiểm tra `errors` trước khi thử lại. `DONE` không đảm bảo `converged` hay đã tải lên Drive.

## 5. Giao thức Dify

```mermaid
sequenceDiagram
    participant D as Dify
    participant P as FastAPI
    participant V as VieNeu và bộ nhớ đệm
    D->>P: POST /api/preprocess hoặc /api/preprocess-url
    P-->>D: PNG đã xử lý
    D->>D: OCR và duyệt văn bản
    D->>P: POST /api/verify-rules
    P-->>D: cleaned_text, poem_type, flags
    D->>D: Sửa nếu cần và đặt cảm xúc
    D->>P: POST /api/plan-init
    P-->>D: Mốc nghỉ dòng và khổ
    loop Lần đầu và khi should_retry là true
        D->>P: POST /api/synth-eval
        P->>V: Sinh hoặc lấy lại cụm giọng
        V-->>P: Cụm giọng để ghép WAV
        P->>P: A6 đo, A4 đề xuất và chọn vòng
        P-->>D: job_id, should_retry, next_params, best_round
        D->>D: Nếu còn lượt, tăng retries và giữ job_id
    end
    D->>P: GET /api/audio/{job_id}
    P-->>D: WAV của best_round
    opt Người dùng chọn tải Drive
        D->>P: POST /api/upload-drive
        P-->>D: drive_links hoặc lý do bỏ qua
    end
```

Giữ cùng văn bản, thể thơ, giọng, tốc độ, cao độ và máy chủ. Bắt đầu từ `retries = 0`, tăng đúng một sau mỗi yêu cầu cần sửa và gửi lại năm trường trong `next_params`. Máy chủ khôi phục phần bù theo vị trí từ lượt trước của cùng phiên. Dùng `job_id` mới cho bài mới. Không gửi chồng hai lượt của một bài.

`last_style_score`, `used_params` và `rhythm_detail` mô tả lượt vừa đo. `style_score` và `audio_endpoint` ứng với bản chọn. `status = DONE` trên API đồng bộ chỉ nói rằng yêu cầu hiện tại đã xong. Với bài dài có thể thay bằng cặp `synth-eval-start` và `synth-eval-status`. Trạng thái nền nằm trong bộ nhớ của tiến trình phục vụ. Xem [ví dụ gọi đồng bộ và bất đồng bộ](LENH_CHAY.md#dify).

<a id="kiem-chung"></a>
## 6. Kiểm chứng trên ba bài mẫu

Thử với `data/ground_truth/tho01.txt` đến `tho03.txt`, giọng A, tốc độ 0,96× và cao độ −0,3 bán âm. Mỗi bài dùng lại cùng cụm giọng qua `--replay`. So sánh vòng đầu với vòng được chọn của **cùng lần phát lại**. Cả ba bài chọn vòng 2.

| Bài | Thể thơ | Số nghỉ | Đạt ±30 ms trước → sau | Sai số lớn nhất trước → sau (ms) | Điểm phong cách trước → sau |
|---|---|---:|---:|---:|---:|
| tho01 | Thất ngôn | 7 | 0 → 7 | 73,08 → 14,62 | 0,303 → 0,233 |
| tho02 | Lục bát | 28 | 1 → 28 | 76,54 → 15,31 | 0,418 → 0,326 |
| tho03 | Thất ngôn | 23 | 1 → 23 | 62,06 → 12,42 | 0,478 → 0,446 |

Trên 58 vị trí, sai số tuyệt đối trung bình giảm từ **46,16 xuống 9,23 ms**. Số vị trí đạt dung sai tăng từ **2 lên 58**. Điểm phong cách toàn bài lại giảm cả ba lần. Hai phép đo dùng ngưỡng âm học và cách nhóm khác nhau. Kết quả cho thấy bộ điều khiển bám các mốc đã đặt tốt hơn trên ba bài này. Chưa đủ dữ liệu để kết luận người nghe đánh giá cao hơn.

Để kiểm chứng tiếp, giữ cố định giọng và lời, xáo trộn thứ tự bản đầu và bản chọn khi nghe, chấm độc lập độ rõ lời, nhịp, độ tự nhiên và biểu cảm. Nên bổ sung giọng B, thơ tự do và bài nhiều khổ. [Lệnh đo lại](LENH_CHAY.md#do-lai) dùng JSON tại máy. Mô hình, giọng và cụm âm thanh cá nhân không nằm trong kho nên một lần tổng hợp mới có thể cho số khác.
