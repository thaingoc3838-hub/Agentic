# Lệnh chạy từng module

[Trang chính](../README.md) · [Đặc tả và sơ đồ](DAC_TA_HE_THONG.md) · [Cài đặt](#cai-dat) · [A1–A7](#tac-nhan) · [Chạy toàn hệ thống](#he-thong) · [Đo lại](#do-lai) · [Dify](#dify) · [Báo cáo](#bao-cao)

Các ví dụ dùng **PowerShell trên Windows**. Mở VS Code tại thư mục chứa `main.py`, chọn **Terminal → New Terminal**. Chạy các lệnh từ thư mục này. Mỗi khối có thể sao chép riêng sau khi khai báo các biến dùng chung. Không cần kích hoạt môi trường bằng `Activate.ps1`.

<a id="cai-dat"></a>
## 1. Chuẩn bị

Nếu đã có dự án, bỏ qua bước clone. Nếu tải lần đầu, dùng một thư mục cha chưa có thư mục con `Agentic`.

```powershell
git clone https://github.com/thaingoc3838-hub/Agentic.git
Set-Location -LiteralPath .\Agentic
code .
```

**Khai báo một lần trong mỗi cửa sổ PowerShell** đang ở thư mục gốc dự án.

```powershell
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

`tests/test_feedback.py` dùng giọng giả lập và thư mục tạm cho các phiên thử. Có thể chạy bộ này sau khi cài `venv`, trước khi tải VieNeu hay cấu hình Gemini. Các tệp `test_*.py` ở thư mục gốc là tiện ích chạy riêng, một số gọi dịch vụ thật.

### Cấu hình theo nhu cầu

| Tên | Cách dùng |
|---|---|
| `GEMINI_API_KEY` | Đặt trong `.env` cục bộ cho OCR và các bước dùng Gemini. `test_env.py` chỉ in tình trạng và độ dài khóa |
| `GEMINI_MODEL` | Tên mô hình hỗ trợ đọc ảnh và đầu ra có cấu trúc mà tài khoản được phép dùng. Nên chỉ định vì giá trị mặc định trong A1 và A2/A4 khác nhau |
| `MAX_STYLE_RETRIES` | Số nguyên không âm. Mặc định 3 lượt sửa. Đặt 0 nếu muốn đo duy nhất bản đầu |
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

Kết quả theo thứ tự là `style_features.json`, `speakers.json`, `style_profile_A.json` và `style_profile_B.json`. A4 và A6 đọc tệp đầu tiên.

### A4 · Lập kế hoạch và xem cách chia cụm

Đặt sẵn cảm xúc để thử ngoại tuyến. Muốn chạy phân tích cảm xúc bằng Gemini, bỏ đối số `emotion='manual'` và dùng cấu hình Gemini.

```powershell
@"
import sys
from pathlib import Path
from agents import a2_verifier, a4_planner
from agents.prosody import plan_phrases
from schemas import Job
p = Path(sys.argv[1])
j = Job(job_id='a4', image_path=str(p), raw_text=p.read_text(encoding='utf-8-sig'), emotion='manual')
a2_verifier.run(j, use_llm=False)
a4_planner.initial_plan(j)
print(j.poem_type.value, j.emotion, j.speech_rate, j.pitch_shift)
print(j.pause_targets)
for phrase, kind in plan_phrases(j.verified_text, j.poem_type.value):
    print(phrase, kind)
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

Để dùng `agents/a5_run.py` với nhận diện thể thơ, xử lý tốc độ, cao độ, lưu cụm giọng và đo lại, chạy `demo_rhythm.py` ở mục 3. Tùy chọn `--parts` là giao diện nội bộ giữa hai môi trường.

### A6 · Đánh giá tệp WAV

Dùng kết quả A5 hoặc đổi `$wav` thành đường dẫn bản thu khác. Lệnh đầu chấm phong cách toàn bài, lệnh sau in danh sách các khoảng nghỉ theo năng lượng. Muốn đo từng vị trí theo loại phải có cả mốc A5 trong JSON, xem [mục 4](#do-lai).

```powershell
$wav = 'outputs/a5.wav'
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

### A2 bằng luật và vòng A4–A5–A6 ngoại tuyến

Sau khi cài mô hình và có `ref_A.wav`, chạy ví dụ này. Lệnh in lý do dừng, vòng chọn, đường dẫn WAV và JSON. Không cần khóa Gemini hoặc Drive.

```powershell
& $py -X utf8 demo_rhythm.py $txt --speaker A --rate 0.96 --pitch -0.3
```

Để phát lại cùng cụm giọng, dùng JSON của một **demo cùng văn bản, giọng, tốc độ và cao độ**. Giữ tệp `voice_*.npz` của bản gốc. `--replay` tạo phiên mới và dừng nếu không khớp.

```powershell
$original = Read-Host 'Đường dẫn JSON của demo tho02 ở trên'
& $py -X utf8 demo_rhythm.py $txt --speaker A --rate 0.96 --pitch -0.3 --replay $original
```

Muốn khảo sát riêng bản đầu, chạy `$env:MAX_STYLE_RETRIES = '0'` trước lệnh demo trong một terminal mới. Đóng terminal đó khi xong để không ảnh hưởng các lần chạy sau.

### CLI từ ảnh

```powershell
& $py -X utf8 main.py $img A --interactive --local
```

Nhấn Enter để duyệt hoặc nhập `e`, dán bài thơ mới rồi gõ `END` trên một dòng riêng. Bỏ `--interactive` để chạy liên tục. Đổi `A` thành `B` nếu đã chuẩn bị giọng B. `--local` tắt Drive nhưng vẫn có thể gọi Gemini. Nếu bỏ `--local` và đã có OAuth, hệ thống có thể tự tải kết quả lên Drive.

### Streamlit, LangGraph và VS Code

```powershell
& $py -X utf8 -m streamlit run app_streamlit.py --server.address 127.0.0.1
```

Mở địa chỉ terminal in ra, thường là `http://127.0.0.1:8501`. Chọn ảnh, duyệt lời, chọn giọng, điều chỉnh tốc độ và cao độ rồi nghe bản chọn. Dừng máy chủ bằng Ctrl+C.

Để in sơ đồ Mermaid từ hai đồ thị LangGraph hiện hành mà không chạy tác nhân, dùng lệnh sau.

```powershell
& $py -X utf8 -c "from workflow import app_workflow,audio_workflow; print(app_workflow.get_graph().draw_mermaid()); print(audio_workflow.get_graph().draw_mermaid())"
```

Trong **Terminal → Run Task** có ba tác vụ từ [tasks.json](../.vscode/tasks.json).

- **NCKH: Kiểm thử vòng phản hồi** chạy bộ kiểm thử ngoại tuyến.
- **NCKH: Ngâm thử ngoại tuyến** dùng `tho01.txt`, giọng A, tốc độ 1,0× và cao độ 0.
- **NCKH: Mở Streamlit** khởi động giao diện cục bộ.

<a id="do-lai"></a>
## 4. Xem vòng chọn và tính lại sai số

Dùng JSON của một lần chạy có `round_history`. Đoạn lệnh chỉ đọc dữ liệu đã lưu. `MAE_ms` là trung bình trị tuyệt đối của sai số trên từng vị trí đo được. Khi so sánh, kiểm tra cột `measured` bằng `total`. Cột `within_30ms` đếm số vị trí nằm trong dung sai.

```powershell
$jobFile = Read-Host 'Đường dẫn JSON kết quả'
$j = Get-Content -LiteralPath $jobFile -Raw -Encoding UTF8 | ConvertFrom-Json
$j | Select-Object status,stop_reason,converged,best_round,best_style_round,audio_path,errors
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
        total = @($r.pause_events).Count
        within_30ms = @($diff | Where-Object { $_ -le 30 }).Count
        MAE_ms = if ($diff.Count) { [Math]::Round($m.Average,2) }
        max_ms = if ($diff.Count) { [Math]::Round($m.Maximum,2) }
        style = $r.style_score
    }
}
$rows | Format-Table -AutoSize
$j.rhythm_detail | ConvertTo-Json -Depth 5
```

Khi gộp nhiều bài, lấy tổng sai số tuyệt đối chia cho tổng số vị trí đo được. Đừng lấy trung bình các MAE từng bài nếu số vị trí khác nhau.

<a id="dify"></a>
## 5. FastAPI và Dify

### Khởi động và kiểm tra

Trong cửa sổ 1, khai báo `$py` như mục 1. Dùng một tiến trình để tra trạng thái công việc nền. Mặc định máy chủ dưới đây chỉ lắng nghe tại máy.

```powershell
& $py -X utf8 -m uvicorn dify_api:app --host 127.0.0.1 --port 8000
```

Trong cửa sổ 2, mở cùng thư mục và khai báo lại các biến ở mục 1. Nếu máy chủ dùng `DIFY_API_KEY`, bảo đảm tiến trình PowerShell của máy khách cũng có biến này. Tệp `.env` được Python đọc riêng. Có thể đặt biến cho cửa sổ 2 bằng lệnh `$env:DIFY_API_KEY = [Net.NetworkCredential]::new('', (Read-Host 'DIFY_API_KEY' -AsSecureString)).Password`. Không in giá trị khóa.

```powershell
$base = 'http://127.0.0.1:8000'
$headers = @{}
if ($env:DIFY_API_KEY) { $headers['X-API-Key'] = $env:DIFY_API_KEY }
Invoke-RestMethod -Uri "$base/health"
function Invoke-PoetryPost([string]$Route, [hashtable]$Data) {
    $json = $Data | ConvertTo-Json -Depth 8 -Compress
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    Invoke-RestMethod -Uri "$base/api/$Route" -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $bytes -ErrorAction Stop
}
```

`/health` cho biết có Python TTS và hồ sơ tham chiếu trên máy chủ hay chưa. Khi đã cấu hình khóa, mọi đường dẫn khác kể cả tải WAV đều yêu cầu `X-API-Key`.

### Tiền xử lý ảnh, kiểm luật và lập kế hoạch

Ví dụ gửi ảnh trực tiếp cần **PowerShell 7** cho `-Form`. Đầu ra là ảnh PNG đã làm sạch. OCR tiếp theo do Dify hoặc dịch vụ riêng đảm nhiệm. Mỗi ảnh tối đa 16 MiB.

```powershell
New-Item -ItemType Directory -Force -Path outputs | Out-Null
Invoke-RestMethod -Method Post -Uri "$base/api/preprocess" -Headers $headers -Form @{ file = Get-Item -LiteralPath $img } -OutFile 'outputs/dify_clean.png'
```

Nếu dùng `POST /api/preprocess-url`, phải đặt `DIFY_IMAGE_HOSTS` tại máy chủ với đúng tên miền tin cậy. API không đi theo chuyển hướng. Trường JSON duy nhất là `image_url`. Có thể thay lệnh gửi tệp bằng khối này.

```powershell
$url = Read-Host 'URL ảnh thuộc máy chủ đã cấu hình'
$bytes = [Text.Encoding]::UTF8.GetBytes((@{ image_url = $url } | ConvertTo-Json))
New-Item -ItemType Directory -Force -Path outputs | Out-Null
Invoke-RestMethod -Method Post -Uri "$base/api/preprocess-url" -Headers $headers -ContentType 'application/json' -Body $bytes -OutFile 'outputs/dify_clean.png'
```

Ví dụ tiếp dùng sẵn văn bản chuẩn `tho02` thay cho kết quả OCR. Nếu xử lý ảnh thật, thay `$text` bằng văn bản OCR rồi duyệt các cờ cảnh báo trước khi tổng hợp.

```powershell
$text = Get-Content -LiteralPath $txt -Raw -Encoding UTF8
$check = Invoke-PoetryPost 'verify-rules' @{ raw_text = $text }
$check | Select-Object poem_type,line_count,stanza_count,flags,needs_llm_fix
$approved = $check.cleaned_text
$plan = Invoke-PoetryPost 'plan-init' @{ verified_text = $approved; poem_type = $check.poem_type }
$plan
$request = @{
    verified_text = $approved
    speaker_id = 'A'
    poem_type = $plan.poem_type
    speech_rate = 0.96
    pitch_shift = -0.3
    pause_line_ms = $plan.pause_line_ms
    pause_stanza_ms = $plan.pause_stanza_ms
    retries = 0
}
```

### Tổng hợp và phản hồi đồng bộ

Dùng `$request` vừa tạo. Máy chủ tính phần bù từng vị trí. Máy khách cần giữ nguyên bài và chuyển tiếp toàn bộ `next_params`. Tải WAV sau khi vòng lặp dừng.

```powershell
do {
    $out = Invoke-PoetryPost 'synth-eval' $request
    $out | Select-Object job_id,should_retry,stop_reason,best_round,last_style_score,style_score
    if ($out.should_retry) {
        $request.job_id = $out.job_id
        $request.retries += 1
        foreach ($p in $out.next_params.PSObject.Properties) {
            $request[$p.Name] = $p.Value
        }
    }
} while ($out.should_retry)
New-Item -ItemType Directory -Force -Path outputs | Out-Null
Invoke-RestMethod -Uri "$base$($out.audio_endpoint)" -Headers $headers -OutFile "outputs/download_$($out.job_id).wav"
```

### Tùy chọn chạy nền

Khởi tạo lại `$request` từ khối kiểm luật trước khi thử cách này cho bài mới. Khối sau chạy **một vòng** với giới hạn chờ 35 phút tại máy khách. Nếu `should_retry` là true, cập nhật `$request` như trong vòng lặp trên rồi gọi lại. Thời gian chờ của máy khách hết không hủy quá trình trên máy chủ.

```powershell
$task = Invoke-PoetryPost 'synth-eval-start' $request
$limit = (Get-Date).AddMinutes(35)
do {
    Start-Sleep -Seconds 3
    $out = Invoke-RestMethod -Uri "$base/api/synth-eval-status/$($task.job_id)" -Headers $headers -ErrorAction Stop
} while ($out.status -eq 'RUNNING' -and (Get-Date) -lt $limit)
if ($out.status -eq 'FAILED') { throw $out.error }
if ($out.status -ne 'DONE') { throw 'Còn chạy. Kiểm tra trạng thái trước khi gửi lượt mới.' }
$out | Select-Object job_id,should_retry,stop_reason,best_round,audio_endpoint
```

### Tùy chọn tải lên Drive hoặc mở tunnel

Lệnh sau **gửi kết quả thật lên Drive** cho một phiên Dify. Chỉ chạy sau khi đã kiểm tra WAV và lời. Nếu thiếu OAuth, phản hồi có `skipped = true`.

```powershell
if ($out.status -ne 'DONE' -or $out.should_retry) { throw 'Phiên chưa hoàn tất.' }
Invoke-PoetryPost 'upload-drive' @{ job_id = $out.job_id }
```

`& $py -X utf8 start_tunnel.py` mở cổng 8000 ra Internet qua Cloudflare. Chỉ dùng khi chủ động kết nối Dify Cloud. Trước đó phải đặt khóa trên máy chủ, cấu hình tiêu đề ở Dify và thử một yêu cầu thiếu khóa tới `/api/verify-rules` để xác nhận máy chủ trả 401. Không dùng tunnel cho dữ liệu riêng khi chưa có kiểm soát truy cập phù hợp. Dừng bằng Ctrl+C ở cửa sổ chạy tunnel.

<a id="bao-cao"></a>
## 6. Thống kê và báo cáo

Đọc bảng từ `experiments/quantitative_audio_analysis.csv` mà không sửa dữ liệu.

```powershell
& $py -X utf8 -c "from report_metrics import metric_table; print(*metric_table(),sep='\n')"
```

`benchmark_audio.py` quét các WAV ở `outputs/` và dữ liệu tham chiếu rồi **ghi lại** CSV và hình trong `experiments/`. Thêm `--report-dir outputs/kiem_tra` để lưu riêng. Bộ đo tự ghép cặp theo JSON và cache VieNeu, tách các cấu hình và ghi lý do loại mẫu trong CSV chi tiết. Xem [quy tắc chọn mẫu](../experiments/README.md).

```powershell
& $py -X utf8 benchmark_audio.py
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

## 7. Chẩn đoán nhanh

| Triệu chứng | Kiểm tra |
|---|---|
| Không tìm thấy Python hoặc hồ sơ | Chạy `Get-Location` tại thư mục chứa `main.py`, khai báo lại `$py` và `$tts`, thử `Test-Path $tts` |
| A5 báo thiếu giọng | Kiểm tra tệp `data/ref/ref_A.wav` hoặc `ref_B.wav` của đúng người đọc |
| Demo không tải được mô hình | Demo bắt buộc ngoại tuyến. Chạy A5 độc lập khi có mạng trước, dùng đúng `venv_tts` |
| `no_pauses` hoặc `missing_measurement` | Xem cụm đã chia, `pause_events` và số đo còn thiếu. Tăng số lượt không tạo lại số đo bị thiếu |
| `max_retries` hoặc `at_bounds` | Xem mục tiêu, `command_ms`, `measured_ms` và vị trí sai lệch lớn nhất của từng vòng |
| `FAILED` | Xem `errors` trong JSON. Nếu lỗi ở A7, kiểm tra bản WAV cục bộ trước khi chạy lại |
| Dify trả 401, 404 hoặc 409 | Kiểm tra khóa, mã phiên trên đúng tiến trình hoặc lượt trước còn chạy |
