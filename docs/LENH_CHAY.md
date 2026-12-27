# Lệnh chạy dự án ngâm thơ trên Windows

[Trang chính](../README.md) · [Cài đặt](#cai-dat) · [A1–A7](#tac-nhan) · [Chạy toàn hệ thống](#he-thong) · [Đọc kết quả](#do-lai) · [Dify](#dify) · [Benchmark](#bao-cao) · [Gỡ lỗi](#go-loi)

Mở thư mục chứa `main.py` trong VS Code, chọn **Terminal → New Terminal → PowerShell**. Sao chép cả khối lệnh, kể cả dấu `&` trước `$py`. Các ký hiệu `PS>` và `>>` do terminal hiển thị, bạn không cần gõ. Cách gọi trực tiếp Python dưới đây dùng được cả khi chưa kích hoạt `venv`.

| Bạn muốn làm gì? | Bắt đầu ở đâu? |
|---|---|
| Nghe thử từ TXT, không dùng Gemini hay Drive | [Demo ngoại tuyến](#demo) sau khi đã chuẩn bị giọng và mô hình |
| Đọc từ ảnh, duyệt lời hoặc dùng giao diện | [CLI và Streamlit](#tu-anh) |
| Tìm chỗ nghỉ sai, so vòng đầu với bản chọn | [Bảng từng vòng](#do-lai) · [Cách A4–A6 chọn bản](../HUONG_DAN_NHIP_THO.md#chon-ban) |
| Thử giảm tiếng gắt hoặc rút khoảng lặng giữa các tiếng | [Làm mềm WAV](#mem-wav) · [So sánh với cùng cụm giọng](../HUONG_DAN_NHIP_THO.md#so-sanh) |
| Chạy FastAPI và theo dõi tác vụ Dify | [Hai cửa sổ PowerShell](#dify) · [Theo dõi bằng mã phiên](#trang-thai) |

<a id="cai-dat"></a>
## 1. Chuẩn bị

Nếu đã có dự án, bỏ qua bước clone. Nếu tải lần đầu, dùng một thư mục cha chưa có thư mục con `Agentic`.

```powershell
git clone https://github.com/thaingoc3838-hub/Agentic.git
Set-Location -LiteralPath .\Agentic
code .
```

**Khai báo lại trong mỗi terminal** tại thư mục gốc. Biến của cửa sổ trước không tự chuyển sang cửa sổ mới.

```powershell
if (!(Test-Path -LiteralPath '.\main.py')) { throw 'Hãy mở terminal ở thư mục chứa main.py.' }
$py = '.\venv\Scripts\python.exe'
$tts = '.\venv_tts\Scripts\python.exe'
$img = 'data/samples/tho01.png'
$txt = 'data/ground_truth/tho02.txt'
$ref = 'data/ref/ref_A.wav'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
```

### Cài lần đầu

Đã kiểm tra với Python 3.12 trên Windows. `venv` dành cho điều phối, xử lý ảnh, đánh giá và giao diện. `venv_tts` dành cho VieNeu. [A5](../agents/a5_run.py) tìm đúng đường dẫn `venv_tts/Scripts/python.exe`. Cần FFmpeg trên PATH để cắt MP3 bằng pydub.

```powershell
py -3.12 -m venv venv
py -3.12 -m venv venv_tts
& $py -m pip install -r requirements.txt
& $tts -m pip install -r requirements-tts.txt
```

### Kiểm tra cài đặt và bộ kiểm thử ngoại tuyến

```powershell
& $py -m pip check
& $tts -m pip check
& $py -X utf8 check_env.py
& $py -X utf8 -B -m unittest discover -s tests -v
```

Có thể chạy riêng dòng `unittest` khi mới cài `venv`. Bộ `tests/` kiểm tra nhịp, chia cụm, cao độ, khoảng lặng, độ mềm, điều phối và benchmark bằng dữ liệu thử. Các tệp `test_*.py` ở thư mục gốc có thể gọi dịch vụ thật hoặc ghi tệp.

Nếu đang kiểm tra riêng một chức năng, chọn từng dòng phù hợp.

```powershell
& $py -X utf8 -B -m unittest discover -s tests -k RhythmTest -v
& $py -X utf8 -B -m unittest discover -s tests -k IntonationTest -v
& $py -X utf8 -B -m unittest discover -s tests -k ContinuityTest -v
& $py -X utf8 -B -m unittest discover -s tests -k SoftnessTest -v
& $py -X utf8 -B -m unittest discover -s tests -k BenchmarkTest -v
```

### Cấu hình theo nhu cầu

| Tên | Cách dùng |
|---|---|
| `GEMINI_API_KEY` | Đặt trong `.env` cục bộ cho OCR và các bước dùng Gemini. `test_env.py` chỉ in tình trạng và độ dài khóa |
| `GEMINI_MODEL` | Tên mô hình hỗ trợ đọc ảnh và đầu ra có cấu trúc mà tài khoản được phép dùng. Nên chỉ định vì giá trị mặc định trong A1 và A2/A4 khác nhau |
| `MAX_STYLE_RETRIES` | Mặc định 3 lượt sửa dùng chung cho nhịp và ngữ điệu, tối đa 4 vòng kể cả bản đầu. Đặt `0` để chỉ chạy vòng đầu |
| `LANGSMITH_TRACING`, `LANGCHAIN_TRACING_V2` | Đặt `false` khi không dùng truy vết. `demo_rhythm.py` tự tắt cả truy vết và đọc `.env`, nên truyền cấu hình thử bằng biến môi trường của tiến trình |
| `DIFY_API_KEY`, `DIFY_IMAGE_HOSTS` | Khóa dùng chung và danh sách tên máy chủ ảnh được phép, phân cách bằng dấu phẩy. Chỉ cần danh sách khi nhận URL |
| `credentials.json`, `token.json` | OAuth cho A7 tại thư mục gốc. Lần đầu cần tệp thông tin ứng dụng và đăng nhập trình duyệt. Giữ cả hai ngoài Git |

```powershell
& $py -X utf8 test_env.py
& $py -X utf8 test_schemas.py
```

`test_schemas.py` thực hiện ghi và đọc lại `outputs/test_001.json`. Lệnh dưới đây gọi Gemini thật với tên mô hình được ghi trong `test_gemini.py`. Kết quả của nó không kiểm tra cấu hình `GEMINI_MODEL` của A1–A4.

```powershell
& $py -X utf8 test_gemini.py
```

### Chuẩn bị giọng trước khi chạy A5

Chỉ dùng giọng bạn được phép sử dụng. Nếu đã có `data/ref/ref_A.wav` hoặc `ref_B.wav` thì dùng thẳng giọng tương ứng. Có thể kiểm tra bằng lệnh sau.

```powershell
Test-Path -LiteralPath $ref
Test-Path -LiteralPath 'data/ref/ref_B.wav'
Test-Path -LiteralPath 'profiles/style_features.json'
```

Nếu cần cắt từ tệp của bạn, nhập đường dẫn MP3 khi được hỏi. Ví dụ lấy từ giây 2 đến giây 10, chuyển về mono và lưu giọng A. Đổi chữ cuối thành `B` cho giọng B. `cut_ref.py` sẽ **ghi đè** giọng cùng tên.

```powershell
$source = Read-Host 'Đường dẫn tới MP3 của bạn'
& $py -X utf8 cut_ref.py $source 2 10 A
```

Lần đầu dùng VieNeu có thể cần mạng để tải mô hình. Nếu chỉ có giọng A, chạy lệnh A5 độc lập ở dưới một lần khi có mạng. Nếu có cả A và B, có thể dùng bài thử này để tạo `clone_A.wav`, `clone_B.wav` và `preset.wav` trong `outputs/`.

```powershell
New-Item -ItemType Directory -Force -Path outputs | Out-Null
& $tts -X utf8 test_vieneu.py
```

<a id="tac-nhan"></a>
## 2. Chạy từng tác nhân

Các module A1, A2, A4 và A7 cung cấp hàm Python. Các lệnh dưới đây gọi trực tiếp các hàm đó. A1–A4 có thể kiểm tra từng bước trước khi có giọng mẫu.

### A1 · Tiền xử lý ảnh và OCR

Chỉ chạy OpenCV tại máy. Đầu ra ví dụ là `outputs/tho01_clean.png`.

```powershell
& $py -X utf8 -c "import sys; from agents.a1_vision import preprocess; print(preprocess(sys.argv[1]))" $img
```

Đọc chữ từ ảnh bằng Gemini hoặc kết quả đã lưu trong cache.

```powershell
& $py -X utf8 -c "import sys; from agents.a1_vision import run; from schemas import Job; j=run(Job(job_id='a1',image_path=sys.argv[1])); print(j.status.value,j.raw_text,j.uncertain_words,j.errors)" $img
```

Đối chiếu CER của ảnh gốc và ảnh đã xử lý cho `tho01`. Lệnh có thể gọi Gemini và ghi đè `experiments/tho01_goc.json` cùng `tho01_xu_ly.json`.

```powershell
& $py -X utf8 test_a1.py
```

### A2 · Nhận dạng thể thơ và kiểm tra dòng

Kiểm tra TXT bằng luật, không gọi LLM. Với `tho02.txt`, kết quả thể thơ dự kiến là `luc_bat`.

```powershell
& $py -X utf8 -c "import sys; from pathlib import Path; from agents.a2_verifier import run; from schemas import Job; j=run(Job(job_id='a2',image_path=sys.argv[1],raw_text=Path(sys.argv[1]).read_text(encoding='utf-8-sig')),use_llm=False); print(j.poem_type.value,j.flags,j.errors)" $txt
```

Đo CER trước và sau A2 cho ba tệp `experiments/tho0{1,2,3}_goc.json`. Có thể gọi Gemini khi còn dấu `[?]` và ghi kết quả vào `experiments/a2/`.

```powershell
& $py -X utf8 test_a2.py
```

### A3 · Thống kê, phân cụm và hồ sơ giọng

Kho đã có `profiles/style_features.json`. Để xem mốc hiện dùng mà không ghi lại hồ sơ, chạy lệnh sau.

```powershell
& $py -X utf8 -c "from agents.a6_eval import reference_stats; print(reference_stats())"
```

**Chỉ tái tạo khi có đủ kho MP3 tại máy.** Sao lưu `profiles/` trước vì các lệnh sẽ ghi đè JSON. Chạy A3 không có MP3 có thể tạo bảng đặc trưng rỗng. Phân cụm cần hơn hai bản thu, hai nhóm khác nhau và dữ liệu cao độ hợp lệ. Bộ MP3 gốc không nằm trong Git.

```powershell
$mp3 = @(Get-ChildItem -Path .\data\style_refs -Filter '*.mp3' -File)
if ($mp3.Count -lt 3) { throw 'Chưa đủ MP3 để chạy cả ba bước A3.' }
& $py -X utf8 -m agents.a3_style
if ($LASTEXITCODE -ne 0) { throw 'A3 trích đặc trưng thất bại.' }
& $py -X utf8 -m agents.a3_speakers
if ($LASTEXITCODE -ne 0) { throw 'A3 phân cụm thất bại.' }
& $py -X utf8 -m agents.a3_profile
```

Kết quả theo thứ tự là `style_features.json`, `speakers.json`, `style_profile_A.json` và `style_profile_B.json`. [A4 và A6](DAC_TA_HE_THONG.md#vong-phan-hoi) lấy mốc từ tệp đầu tiên. Hàm `reference_stats()` bỏ các tệp có tên bắt đầu bằng 11–14. Khi tính mốc nghỉ, hàm chỉ giữ mẫu có ít nhất 5 khoảng nghỉ ngắn.

### A4 · Lập kế hoạch và xem cách chia cụm

Đặt sẵn cảm xúc để thử ngoại tuyến. Muốn chạy phân tích cảm xúc bằng Gemini, bỏ đối số `emotion='manual'` và dùng cấu hình Gemini.

```powershell
@"
import sys
from pathlib import Path
from agents import a2_verifier, a4_planner
from schemas import Job
p = Path(sys.argv[1])
j = Job(job_id='a4', image_path=str(p), raw_text=p.read_text(encoding='utf-8-sig'), emotion='manual')
a2_verifier.run(j, use_llm=False)
a4_planner.initial_plan(j)
print(j.poem_type.value, j.emotion, j.speech_rate, j.pitch_shift)
print(j.pause_targets)
for i, (phrase, kind) in enumerate(j.phrase_plan, 1):
    print(i, phrase, kind or '(hết bài)')
"@ | & $py -X utf8 - $txt
```

`test_a4.py` là phép thử tích hợp từ ảnh `tho02.png` đến WAV. Cần Gemini và VieNeu, đã tắt tải Drive.

```powershell
& $py -X utf8 test_a4.py
```

### A5 · Tổng hợp một lần bằng VieNeu

Lệnh độc lập dùng `venv_tts`, mặc định coi bài thơ là lục bát. Dùng `tho02.txt` cho ví dụ này. Sáu đối số cuối lần lượt là nghỉ dòng, khổ, vế, cặp, nửa dòng tính bằng ms và cờ tự ngắt nhịp `1` hoặc `0`. Đầu ra sẽ ghi đè `outputs/a5.wav` nếu có.

```powershell
New-Item -ItemType Directory -Force -Path outputs | Out-Null
& $tts -X utf8 agents/a5_synth.py $txt $ref outputs/a5.wav 360 2235 80 1200 200 1
```

Lệnh này đã xử lý khoảng lặng trong cụm, chỉ xuất WAV. Để thử điều chỉnh nhịp, mở rộng cao độ, làm mềm và lưu JSON, dùng [demo A4–A6](#demo). `--parts` chỉ dùng để truyền cụm giọng giữa hai môi trường.

<a id="mem-wav"></a>
### A5 · Làm mềm một WAV đã xuất

Chọn **WAV thành phẩm** mono 48 kHz trong `outputs/`, kèm JSON trùng tên và đúng mốc cụm. Khi được hỏi, dán đường dẫn thật, không kèm dấu nháy. Lệnh tạo WAV mới trong thư mục con `softness/`, giữ nguyên bản gốc và JSON. Lệnh này không chạy lại A6.

```powershell
$wav = Read-Host 'Đường dẫn WAV thành phẩm'
if (!(Test-Path -LiteralPath $wav -PathType Leaf)) { throw 'Không tìm thấy WAV.' }
if (!(Test-Path -LiteralPath ([IO.Path]::ChangeExtension($wav, '.json')))) { throw 'Thiếu JSON cùng tên.' }
& $py -X utf8 -m agents.softness $wav --softness 0.65
```

Để so hai mức làm mềm trên cùng nguồn, dùng [`--replay`](../HUONG_DAN_NHIP_THO.md#so-sanh). Chạy hậu xử lý trên bản đã mềm sẽ cộng thêm tác động vào tín hiệu hiện tại.

### A6 · Chấm một tệp WAV

Lệnh đầu chấm phong cách toàn bài. Lệnh sau in khoảng nghỉ theo năng lượng. Cả hai cần đường dẫn tệp có thật. Xem [mục 4](#do-lai) để đọc nhịp từng vị trí từ JSON.

```powershell
Get-ChildItem -LiteralPath '.\outputs' -Filter '*.wav' -File | Select-Object -ExpandProperty Name
$wav = Read-Host 'Đường dẫn tới WAV, ví dụ outputs/a5.wav'
if (!(Test-Path -LiteralPath $wav -PathType Leaf)) { throw 'Kiểm tra tên WAV và thư mục outputs.' }
& $py -X utf8 -m agents.a6_eval $wav
& $py -X utf8 diag_gaps.py $wav
```

Để chấm các mẫu tham chiếu và quét toàn bộ `outputs/*.wav`, dùng lệnh sau. Có thể tốn thời gian khi có nhiều bản thu.

```powershell
& $py -X utf8 test_a6.py
```

### A7 · Tải bản đã chọn lên Google Drive

**Các lệnh trong mục A7 tải dữ liệu thật.** Nếu chỉ cần bản cục bộ, bỏ qua mục này. Sau khi đã nghe và kiểm tra bản chọn, nhập đúng đường dẫn JSON của phiên muốn tải. Lệnh kiểm tra trạng thái, in đường dẫn WAV rồi mới hỏi xác nhận.

```powershell
$jobFile = Read-Host 'Đường dẫn JSON của bài cần tải lên Drive'
$j = Get-Content -LiteralPath $jobFile -Raw -Encoding UTF8 | ConvertFrom-Json
if ($j.status -ne 'DONE' -or !$j.audio_path -or !(Test-Path -LiteralPath $j.audio_path)) { throw 'Chưa có bản thu hoàn tất.' }
$j.audio_path
if ((Read-Host 'Nhập UPLOAD để gửi lời và WAV lên Drive') -ceq 'UPLOAD') {
    & $py -X utf8 -c "import sys; from agents.a7_drive import run; from schemas import Job; j=run(Job.load(sys.argv[1])); j.save(); print(j.status.value,j.drive_links,j.errors)" $jobFile
}
```

Tiện ích cũ `& $py -X utf8 test_a7.py` tự chọn tệp đứng cuối khi sắp tên `outputs/*_tho01.json` rồi tải ngay. Chỉ chạy khi đã kiểm tra đúng tệp. Chạy nhiều lần có thể tạo nhiều bản sao trên Drive.

<a id="he-thong"></a>
## 3. Chạy toàn hệ thống

<a id="demo"></a>
### Demo ngoại tuyến từ TXT

Dùng giọng A và mô hình đã tải ở mục 1. Lệnh chạy A2 bằng luật, đặt sẵn cảm xúc, lặp A4–A5–A6 và lưu kết quả cục bộ. Hai dòng cuối in đường dẫn WAV và JSON. Lưu lại đường dẫn JSON để kiểm tra hoặc phát lại.

```powershell
& $py -X utf8 demo_rhythm.py $txt --speaker A --rate 0.96 --pitch -0.3 --softness 0.65
```

| Tùy chọn | Tác dụng |
|---|---|
| Không truyền đối số cho `demo_rhythm.py` | Dùng `tho01.txt`, giọng A, tốc độ 1× và tông 0 |
| `--rate 0.96 --pitch -0.3` | Đặt tốc độ và dịch tông toàn bài theo bán âm. A4 tự quyết định có thử mở rộng ngữ điệu hay không |
| `--softness 0.65` | Mặc định 0,65. Nhập số từ 0 đến 1 bằng dấu chấm. Đặt 0 để tắt làm mềm |
| `--keep-internal-pauses` | Giữ khoảng lặng gốc trong cụm. A6 vẫn đánh dấu khoảng từ 250 ms. Mặc định A5 rút ngắn khi đủ điều kiện |
| `--replay` | Nhận JSON demo cũ và tạo phiên mới từ cùng các cụm giọng. Dùng [quy trình nghe A/B](../HUONG_DAN_NHIP_THO.md#so-sanh) để thay một yếu tố |

Muốn đo riêng lượt đầu, đặt `$env:MAX_STYLE_RETRIES = '0'` trong một terminal riêng trước khi chạy demo. Đóng terminal đó khi xong. Demo tắt việc đọc `.env`.

<a id="tu-anh"></a>
### CLI từ ảnh

```powershell
if (!$img -or !(Test-Path -LiteralPath $img -PathType Leaf)) { throw 'Khai báo lại đường dẫn ảnh ở mục 1.' }
& $py -X utf8 main.py $img A --interactive --local --softness 0.65
```

Đối số đầu là đường dẫn ảnh, đối số thứ hai là mã giọng. Nếu chưa khai báo biến, có thể dùng trực tiếp dòng sau thay cho khối trên.

```powershell
.\venv\Scripts\python.exe -X utf8 main.py "data/samples/tho01.png" A -i --local --softness 0.65
```

Nhấn Enter để duyệt hoặc nhập `e`, dán bài thơ mới rồi gõ `END` trên một dòng riêng. Bỏ `--interactive` để chạy liên tục. Đổi `A` thành `B` nếu đã chuẩn bị giọng B. `--local` tắt Drive nhưng vẫn có thể gọi Gemini. Nếu bỏ `--local` và đã có OAuth, hệ thống có thể tự tải kết quả lên Drive.

### Streamlit, LangGraph và VS Code

```powershell
& $py -X utf8 -m streamlit run app_streamlit.py --server.address 127.0.0.1
```

Mở địa chỉ terminal in ra, thường là `http://127.0.0.1:8501`. Chọn ảnh, duyệt lời, chọn giọng và chỉnh tốc độ, tông, **Độ mềm của tiếng cao** hoặc **Giữ nguyên khoảng lặng bên trong cụm VieNeu**. Sau khi ngâm, mở **Điểm ngắt và khoảng lặng trong bản được chọn** và xem bảng từng vòng. Dừng máy chủ bằng Ctrl+C.

Để in sơ đồ Mermaid từ hai đồ thị LangGraph hiện hành mà không chạy tác nhân, dùng lệnh sau.

```powershell
& $py -X utf8 -c "from workflow import app_workflow,audio_workflow; print(app_workflow.get_graph().draw_mermaid()); print(audio_workflow.get_graph().draw_mermaid())"
```

Trong **Terminal → Run Task** có ba tác vụ từ [tasks.json](../.vscode/tasks.json).

- **NCKH: Kiểm thử vòng phản hồi** chạy bộ kiểm thử ngoại tuyến.
- **NCKH: Ngâm thử ngoại tuyến** dùng `tho01.txt`, giọng A, tốc độ 1,0× và cao độ 0.
- **NCKH: Mở Streamlit** khởi động giao diện cục bộ.

<a id="do-lai"></a>
## 4. Đọc kết quả từng vòng

Dán đường dẫn JSON vừa được demo in ra. Khối này tính lại sai số từ các số đo đã lưu, giữ nguyên WAV. Mỗi hàng ứng với một lần chạy A6. `within_30ms` đếm vị trí đạt dung sai, `MAE_ms` là sai số tuyệt đối trung bình trên các vị trí đã đo. Đối chiếu `measured` với `total` trước khi đọc MAE.

```powershell
$jobFile = Read-Host 'Đường dẫn JSON kết quả'
$j = Get-Content -LiteralPath $jobFile -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
if (!$j.round_history) { throw 'Phiên này chưa có lịch sử vòng.' }
$j | Format-List status,stop_reason,converged,best_round,best_style_round,pitch_gain,pitch_improved,softness,audio_path,errors
$rows = foreach ($r in $j.round_history) {
    $diff = @(foreach ($event in $r.pause_events) {
        $goal = $j.pause_targets.($event.kind)
        if ($null -ne $event.measured_ms -and $null -ne $goal) {
            [Math]::Abs([double]$event.measured_ms - [double]$goal)
        }
    })
    $m = $diff | Measure-Object -Average -Maximum
    [PSCustomObject]@{
        round = $r.round
        measured = $diff.Count
        total = $r.pause_events.Count
        within_30ms = @($diff | Where-Object { $_ -le 30 }).Count
        MAE_ms = $(if ($diff.Count) { [Math]::Round($m.Average,2) })
        max_ms = $(if ($diff.Count) { [Math]::Round($m.Maximum,2) })
        gain = $r.pitch_gain
        F0_std_Hz = $r.eval_detail.pitch_hz_std.value
        style = $r.style_score
        chosen = $r.round -eq $j.best_round
    }
}
$rows | Format-Table -AutoSize
```

Dùng tiếp `$j` ở cùng cửa sổ để xem nhóm nghỉ, điểm cần nghe và cụm đã giảm lực của **bản chọn**. Danh sách trống có thể là kết quả hợp lệ.

```powershell
$j.rhythm_detail | ConvertTo-Json -Depth 5
$j.pause_events | Format-Table kind,command_ms,measured_ms
$j.internal_gaps | Format-Table phrase,time_ms,gap_ms
$j.internal_pause_edits | Format-Table phrase,start_ms,gap_ms,removed_ms
$j.softness_edits | Format-Table phrase,level_db,presence_db
```

`best_round` là vòng đã xuất. `best_style_round` chỉ xác định vòng có điểm cao nhất. Xem [điều kiện chọn bản](../HUONG_DAN_NHIP_THO.md#chon-ban). Khi gộp nhiều bài, chia tổng sai số tuyệt đối cho tổng số vị trí đo được.

<a id="dify"></a>
## 5. FastAPI và Dify

### Bước 1 · Chạy máy chủ ở terminal 1

Giữ cửa sổ này mở. Dùng một tiến trình, tránh `--reload` vì trạng thái nền nằm trong bộ nhớ của tiến trình.

```powershell
.\venv\Scripts\python.exe -X utf8 -m uvicorn dify_api:app --host 127.0.0.1 --port 8000
```

### Bước 2 · Kiểm tra và tạo hàm ở terminal 2

Mở cùng thư mục, chạy lại khối khai báo ở [mục 1](#cai-dat). Từ đây giữ nguyên **terminal 2**. Hàm dưới đây chỉ gọi máy cục bộ. Python tìm khóa trong môi trường trước, sau đó đọc `.env`. Không in `$headers` và không dán giá trị khóa vào lệnh.

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod -Uri "$base/health" -TimeoutSec 10 -ErrorAction Stop
$headers = @{}
$key = & $py -X utf8 -c "import os; from dotenv import load_dotenv; load_dotenv('.env'); print(os.getenv('DIFY_API_KEY') or '')"
if ($LASTEXITCODE -ne 0) { throw 'Không đọc được cấu hình.' }
if ($key) { $headers['X-API-Key'] = $key }
Remove-Variable key
function Invoke-PoetryPost([string]$Route, [hashtable]$Data) {
    $json = $Data | ConvertTo-Json -Depth 2 -Compress
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    $timeout = if ($Route -eq 'synth-eval') { 2100 } else { 60 }
    Invoke-RestMethod -Uri "$base/api/$Route" -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec $timeout -ErrorAction Stop
}
```

`/health` trả `status`, `tts_python_exists` và `style_profile_exists`. Hai cờ này kiểm tra đường dẫn. Việc nạp VieNeu và quyền gọi API cần kiểm tra riêng. Máy chủ không khai báo trang `/`, nên mở địa chỉ gốc có thể gặp 404. Khi đặt khóa, mọi đường dẫn ngoài `/health` đều yêu cầu `X-API-Key`.

### Tùy chọn · Tiền xử lý ảnh

Bỏ qua mục này nếu thử bằng TXT. Khối dưới dùng `httpx` trong `venv` để gửi trường `file` từ cả PowerShell 5.1 và 7. API trả PNG đã làm sạch, tối đa 16 MiB cho ảnh đầu vào. Dify hoặc dịch vụ OCR đọc chữ ở bước kế tiếp.

```powershell
@"
import os, sys
from pathlib import Path
import httpx
from dotenv import load_dotenv
load_dotenv('.env')
key = os.getenv('DIFY_API_KEY')
headers = {'X-API-Key': key} if key else {}
with open(sys.argv[1], 'rb') as image:
    res = httpx.post('http://127.0.0.1:8000/api/preprocess', files={'file': image}, headers=headers, timeout=60, trust_env=False)
res.raise_for_status()
out = Path('outputs/dify_clean.png')
out.parent.mkdir(exist_ok=True)
out.write_bytes(res.content)
print(out)
"@ | & $py -X utf8 - $img
```

Nếu dùng `POST /api/preprocess-url`, phải đặt `DIFY_IMAGE_HOSTS` tại máy chủ với đúng tên miền tin cậy. API không đi theo chuyển hướng. Trường JSON duy nhất là `image_url`. Có thể thay lệnh gửi tệp bằng khối này.

```powershell
$url = Read-Host 'URL ảnh thuộc máy chủ đã cấu hình'
$bytes = [Text.Encoding]::UTF8.GetBytes((@{ image_url = $url } | ConvertTo-Json))
New-Item -ItemType Directory -Force -Path outputs | Out-Null
Invoke-RestMethod -Method Post -Uri "$base/api/preprocess-url" -Headers $headers -ContentType 'application/json' -Body $bytes -OutFile 'outputs/dify_clean.png'
```

### Bước 3 · Kiểm tra lời và tạo yêu cầu mới

Ví dụ dùng TXT chuẩn `tho02`. Giữ `.ToString()` ở dòng đầu. Trên Windows PowerShell 5.1, `Get-Content -Raw` có thể đính kèm thuộc tính tệp và khiến `ConvertTo-Json` biến lời thơ thành một đối tượng. API cần `raw_text` là chuỗi. Với văn bản OCR, đọc `flags` và duyệt `cleaned_text` trước khi lập kế hoạch. Nếu sửa lời, chạy lại bước kiểm tra với văn bản đã sửa.

```powershell
$text = (Get-Content -LiteralPath $txt -Raw -Encoding UTF8 -ErrorAction Stop).ToString()
$check = Invoke-PoetryPost 'verify-rules' @{ raw_text = $text }
$check | Format-List poem_type,line_count,stanza_count,flags,needs_llm_fix,cleaned_text
```

Chạy khối này **một lần cho mỗi bài mới** sau khi duyệt. `plan-init` trả mốc dòng và khổ. Máy chủ khởi tạo ba loại nghỉ còn lại.

```powershell
$approved = $check.cleaned_text
$plan = Invoke-PoetryPost 'plan-init' @{ verified_text = $approved; poem_type = $check.poem_type }
$request = @{
    verified_text = $approved
    speaker_id = 'A'
    poem_type = $plan.poem_type
    speech_rate = 0.96
    pitch_shift = -0.3
    pause_line_ms = $plan.pause_line_ms
    pause_stanza_ms = $plan.pause_stanza_ms
    softness = 0.65
    keep_internal_pauses = $false
    retries = 0
}
```

### Bước 4 · Chạy đến khi máy chủ yêu cầu dừng

Dán **toàn bộ khối** một lần. Mặc định chạy nền và in tiến độ mỗi 3 giây. Đổi `$background` thành `$false` trước khi chạy nếu muốn gọi đồng bộ qua `/api/synth-eval`. Khi đó mỗi lượt chờ đến khi có kết quả. Chỉ chọn một cách cho một phiên.

```powershell
$background = $true
if (!$request.verified_text) { throw 'Cần tạo yêu cầu ở bước 3 hoặc khôi phục theo hướng dẫn bên dưới.' }
$pending = $request
$request = $null
$out = $null
do {
    Write-Host 'Đang gửi vòng' ($pending.retries + 1)
    if ($background) {
        $task = Invoke-PoetryPost 'synth-eval-start' $pending
        $jobId = $task.job_id
        if (!$jobId) { throw 'Máy chủ chưa trả job_id.' }
        Write-Host 'Mã phiên' $jobId
        $limit = (Get-Date).AddMinutes(35)
        do {
            Start-Sleep -Seconds 3
            $out = Invoke-RestMethod -Uri "$base/api/synth-eval-status/$jobId" -Headers $headers -TimeoutSec 30 -ErrorAction Stop
            Write-Host (Get-Date -Format 'HH:mm:ss') $out.status
        } while ($out.status -eq 'RUNNING' -and (Get-Date) -lt $limit)
    } else {
        $out = Invoke-PoetryPost 'synth-eval' $pending
    }
    if ($out.status -eq 'FAILED') { throw $out.error }
    if ($out.status -ne 'DONE') { throw "Kiểm tra lại mã $jobId trước khi gửi tiếp." }
    $out | Format-List job_id,should_retry,stop_reason,best_round,last_style_score,style_score,last_pitch_gain,pitch_gain
    if ($out.should_retry) {
        $pending.job_id = $out.job_id
        $pending.retries += 1
        foreach ($p in $out.next_params.PSObject.Properties) {
            $pending[$p.Name] = $p.Value
        }
    }
} while ($out.should_retry)
```

`DONE` xác nhận xong **một lượt**. Khi `should_retry = true`, khối trên giữ mã phiên, tăng `retries` đúng một và chuyển cả năm trường `next_params`. Dù nhịp đã đạt, hệ thống vẫn có thể thử ngữ điệu. Xem [dữ liệu lượt vừa thử và bản chọn](DAC_TA_HE_THONG.md#dify).

### Bước 5 · Lưu bản được chọn

```powershell
if ($out.status -ne 'DONE' -or $out.should_retry -ne $false -or !$out.audio_endpoint) { throw 'Phiên chưa kết thúc.' }
New-Item -ItemType Directory -Force -Path outputs | Out-Null
$dest = "outputs/download_$($out.job_id).wav"
Invoke-RestMethod -Uri "$base$($out.audio_endpoint)" -Headers $headers -OutFile $dest -TimeoutSec 120 -ErrorAction Stop
Get-Item -LiteralPath $dest | Select-Object FullName,Length
```

<a id="trang-thai"></a>
### Nếu mất kết nối khi chạy nền

Hết 35 phút hoặc nhấn Ctrl+C ở terminal 2 chỉ dừng chờ tại máy khách. **Kiểm tra trước khi gửi lại.** Trong terminal mới, chạy lại khai báo ở mục 1 và bước 2, sau đó nhập mã đã in ở bước 4. Khối này chỉ đọc trạng thái.

```powershell
$jobId = (Read-Host 'Nhập job_id đã nhận').Trim()
if ($jobId -notmatch '^[A-Za-z0-9_-]+$') { throw 'Mã phiên trống hoặc không hợp lệ.' }
$out = $null
$out = Invoke-RestMethod -Uri "$base/api/synth-eval-status/$jobId" -Headers $headers -TimeoutSec 30 -ErrorAction Stop
$out | Format-List status,job_id,error,should_retry,stop_reason,best_round,audio_endpoint
```

Nếu còn `RUNNING`, chờ rồi tra lại. Khi `DONE` và `should_retry = false`, dùng bước 5. Nếu `DONE` và `should_retry = true`, có thể khôi phục yêu cầu từ JSON **trên máy chạy API**. Chỉ dùng khi vòng lặp cũ đã dừng ở máy khách. Chạy khối dưới rồi tiếp tục từ **bước 4**.

```powershell
if ($out.status -ne 'DONE' -or !$out.should_retry -or $out.job_id -ne $jobId) { throw 'Chưa cần gửi lượt tiếp.' }
$prev = Get-Content -LiteralPath "outputs/$jobId.json" -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
if ($prev.image_path -ne 'dify_workflow' -or $prev.job_id -ne $jobId -or $prev.stop_reason) { throw 'Kiểm tra lại phiên Dify.' }
$request = @{ job_id = $jobId; retries = 1 + $prev.retries }
foreach ($name in 'verified_text','poem_type','speaker_id','emotion','title','speech_rate','pitch_shift','softness','keep_internal_pauses') {
    $request[$name] = $prev.$name
}
foreach ($p in $out.next_params.PSObject.Properties) { $request[$p.Name] = $p.Value }
```

### Tùy chọn tải lên Drive hoặc mở tunnel

Lệnh sau **gửi kết quả thật lên Drive** cho một phiên Dify. Chỉ chạy sau khi đã kiểm tra WAV và lời. Nếu thiếu OAuth, phản hồi có `skipped = true`.

```powershell
if ($out.status -ne 'DONE' -or $out.should_retry -ne $false -or !$out.job_id) { throw 'Phiên chưa hoàn tất.' }
Invoke-PoetryPost 'upload-drive' @{ job_id = $out.job_id }
```

Chỉ chạy `& $py -X utf8 start_tunnel.py` khi muốn đưa cổng 8000 ra Internet qua Cloudflare. Đặt `DIFY_API_KEY` trước khi khởi động API, kiểm tra yêu cầu thiếu khóa tới `/api/verify-rules` trả 401 và thử bước 3 có khóa thành công. Trên Dify, đặt `API_BASE_URL` bằng URL HTTPS hiện hành, dùng biến bí mật cho `X-API-Key` ở mọi nút HTTP cần xác thực, kể cả tải WAV. Dừng tunnel bằng Ctrl+C.

<a id="bao-cao"></a>
## 6. Thống kê và báo cáo

Đọc bảng từ `experiments/quantitative_audio_analysis.csv` mà không sửa dữ liệu.

```powershell
& $py -X utf8 -c "from report_metrics import metric_table; print(*metric_table(),sep='\n')"
```

Quét WAV trực tiếp trong `outputs/` và dữ liệu tham chiếu. Ghi báo cáo thử vào thư mục riêng để giữ nguyên các kết quả đã công bố.

```powershell
& $py -X utf8 benchmark_audio.py --report-dir outputs/kiem_tra/toan_bo
```

Chỉ bỏ `--report-dir` ở lệnh trên khi muốn cập nhật CSV và hình trong `experiments/`. Xem `category`, `loop_version`, `included` và `exclusion` trong `quantitative_audio_analysis.csv` để biết cách phân nhóm và lý do loại mẫu.

**Đo một cặp chỉ định.** Nhập JSON của demo **mới** do `--replay` tạo trong `outputs/`. Benchmark tìm bản gốc từ `replay_of`. Kết quả gồm `paired_scores.csv` và `figures/fig5_paired_comparison.png`. Xem [cách tạo cặp](../HUONG_DAN_NHIP_THO.md#so-sanh) và [quy tắc chọn mẫu](../experiments/README.md).

```powershell
$replay = Read-Host 'Đường dẫn JSON của bản replay'
& $py -X utf8 benchmark_audio.py --compare $replay --report-dir outputs/kiem_tra/cap
```

Các mẫu báo cáo v3 và v4 phục vụ đối chiếu lịch sử, có phần diễn giải viết sẵn và dùng phông Times New Roman trên Windows. Chúng tạo DOCX và PDF trong thư mục dự án. Đặc tả kiến trúc đang chạy là [tài liệu này](DAC_TA_HE_THONG.md). Hãy đối chiếu số liệu và mô tả trong mẫu cũ trước khi trích dẫn.

```powershell
& $py -X utf8 generate_docs.py
& $py -X utf8 generate_v4_docs.py
```

Nếu muốn thêm một bản sao v4 vào `outputs/reports`, dùng lệnh sau thay cho lệnh v4 ở trên.

```powershell
& $py -X utf8 generate_v4_docs.py --copy-to outputs/reports
```

<a id="go-loi"></a>
## 7. Chẩn đoán nhanh

| Triệu chứng | Kiểm tra |
|---|---|
| PowerShell hiện `>>` mà chưa chạy | Nhấn Ctrl+C nếu đang chờ nhập tiếp. Dán đủ khối, kiểm tra dấu đóng ngoặc và nháy |
| Không tìm thấy Python hoặc hồ sơ | Chạy `Get-Location` ở thư mục có `main.py`, khai báo lại `$py` và `$tts`, thử `Test-Path $tts` |
| A1 báo thiếu tệp `'A'` | `$img` có thể đang rỗng. Dùng [lệnh ghi rõ đường dẫn ảnh](#tu-anh) |
| `Error opening 'wav'` hoặc lỗi `output/...` | Dùng tên tệp thật trong `outputs/`, có chữ `s` và đuôi `.wav` |
| A5 báo thiếu giọng | Kiểm tra tệp `data/ref/ref_A.wav` hoặc `ref_B.wav` của đúng người đọc |
| Demo không tải được mô hình | Demo bắt buộc ngoại tuyến. Chạy A5 độc lập khi có mạng trước, dùng đúng `venv_tts` |
| `no_pauses` hoặc `missing_measurement` | Xem cụm đã chia, `pause_events` và số đo còn thiếu. Tăng số lượt không tạo lại số đo bị thiếu |
| `max_retries` hoặc `at_bounds` | Xem mục tiêu, `command_ms`, `measured_ms` và vị trí sai lệch lớn nhất của từng vòng |
| `FAILED` | Xem `errors` trong JSON. Nếu lỗi ở A7, kiểm tra bản WAV cục bộ trước khi chạy lại |
| `Other` hoặc `Cần JSON của demo --replay` | Kiểm tra tên gốc của WAV và JSON trùng `job_id`. Với `--compare`, kiểm tra cả tệp của `replay_of` và cache của hai phiên |
| Dify trả 401 | Kiểm tra `X-API-Key` và khởi động lại máy chủ sau khi đổi khóa |
| Dify trả 404 khi tra trạng thái | Kiểm tra `job_id`, đúng tiến trình và đúng máy chủ. Sau khi khởi động lại, mã có thể đã mất khỏi bộ nhớ dù JSON còn trên đĩa |
| Dify trả 422 ở `verify-rules` | Kiểm tra `raw_text` là chuỗi UTF-8. Dùng nguyên khối ở bước 3, gồm `.ToString()` |
| Dify trả 409 | Mã đã có lượt chạy nền. [Tra trạng thái](#trang-thai) trước khi gửi tiếp |
