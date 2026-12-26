# Benchmark âm thanh ngâm thơ

[Thử nghiệm rút ngắn khoảng lặng trong cụm VieNeu](continuity/README.md) dùng ba bản có chỉnh cao độ làm đối chứng. Các số liệu dưới đây thuộc thí nghiệm trước đó, đo riêng tác động của bước chỉnh cao độ.

## Thử nghiệm chỉnh cao độ

Ba bài thơ thử với cùng giọng A, tốc độ 0,96× và dịch tông −0,3 bán âm có **Style Score trung bình tăng từ 0,3350 lên 0,3447**. Độ lệch chuẩn F0 trung bình tăng từ 22,23 lên 28,93 Hz. Cả hai phiên bản đều giữ 58/58 vị trí nghỉ trong dung sai ±30 ms.

![So sánh điểm phong cách và độ lệch chuẩn F0 của từng cặp](figures/fig5_paired_comparison.png)

## Kết quả theo cặp

| Bài | Điểm trước → sau | Độ lệch chuẩn F0 trước → sau (Hz) | Lệch nghỉ lớn nhất trước → sau (ms) |
|---|---:|---:|---:|
| tho01 | 0,233 → 0,240 | 15,5 → 18,7 | 14,62 → 14,62 |
| tho02 | 0,326 → 0,328 | 27,3 → 34,1 | 15,31 → 13,48 |
| tho03 | 0,446 → 0,466 | 23,9 → 34,0 | 12,42 → 13,02 |

Trong [CSV ghép cặp](paired_scores.csv), ba hàng `primary=True` là ba bài trên. Hàng còn lại dùng lại tho01 ở tốc độ 1×, dịch tông 0 bán âm. Điểm của cấu hình này tăng từ 0,282 lên 0,286 và được tính riêng.

Các bản thử dùng lại cụm giọng đã tổng hợp. Bước đối chiếu tự động yêu cầu quan hệ `replay_of` giữa bản có điều chỉnh đường F0 và bản chỉ chỉnh nhịp. Mỗi cặp cần cùng văn bản, thể thơ, giọng, tốc độ, dịch tông, mục tiêu nghỉ, thứ tự các loại nghỉ, các thành phần đo được và SHA-256 của tệp cache VieNeu. A6 đo lại nhịp trên WAV, kể cả khi bản được chọn chưa hội tụ. Mỗi cấu hình chỉ lấy một cặp hợp lệ mới nhất cho từng văn bản, mỗi cache chỉ dùng một lần. Cấu hình có nhiều bài nhất được chọn làm nhóm chính. Nếu bằng nhau, chương trình sắp theo giọng, tốc độ rồi cao độ.

**Giới hạn của kết quả**

Ba bài cùng một giọng là tập thử nhỏ, cũng đã được dùng để hiệu chỉnh thuật toán. Mức tăng mô tả các bản thu này. Muốn đánh giá khả năng khái quát và độ tự nhiên, cần thử trên bài và giọng mới, kèm đánh giá nghe độc lập. Điểm A6 dùng nghỉ ngắn, nghỉ dài và độ lệch chuẩn F0. Với tho01, cả hai bản đều thiếu nghỉ dài nên điểm chỉ tính hai thành phần. Phép đo nghỉ theo biên cụm để kiểm tra ±30 ms khác phép đo khoảng lặng toàn bài của Style Score.

## Các nhóm dữ liệu

[CSV chi tiết](quantitative_audio_analysis.csv) lưu 58 WAV và 14 mẫu nghệ sĩ. Cột `included` đánh dấu các hàng đóng góp vào [bảng tổng hợp](quantitative_summary.csv). Cột `exclusion` giải thích các hàng còn lại. Mỗi chỉ số có cột `_n` riêng vì có thể thiếu dữ liệu. Độ lệch chuẩn trong bảng dùng mẫu số n − 1.

| Nhóm | Có trong kho | Dùng trong bảng chính | Style Score trung bình |
|---|---:|---:|---:|
| Baseline TTS | 4 | 4 | 0,2570 |
| Agentic – Rhythm Only | 8 | 3 | 0,3350 |
| Agentic – Rhythm + Pitch | 4 | 3 | 0,3447 |
| Full Agentic Pipeline | 13 | 6 | 0,3357 |
| Reference Artist | 14 | 14 | 0,6161 |
| Ablation Study | 15 | — | Xem [bảng khảo sát](ablation_pause_clause.csv) |
| Other | 14 | — | Không đủ căn cứ phân loại |

- Bản tổng hợp từ văn bản được phân theo lịch sử vòng trong JSON. Trường `pitch_gain` trong lịch sử nhận diện phiên bản chỉnh F0 ngay cả khi hệ thống quay về bản có hệ số 1. Có một phiên Dify đang thiếu lý do dừng, được đánh dấu `pending`. Khi có cặp hợp lệ, hai nhóm vòng lặp chỉ dùng cặp chính. Nếu không có cặp, bảng chỉ mô tả bản mới nhất theo bài cho mỗi nhóm, hình 5 báo thiếu dữ liệu.
- Nhóm chạy từ ảnh yêu cầu bằng chứng OCR, văn bản đã duyệt và đánh giá A6. Mỗi bài chỉ giữ phiên hợp lệ mới nhất theo thời điểm tạo, ưu tiên mã bài dạng `thoNN` để gộp các lần sửa OCR. Sáu bản này thuộc các phiên lịch sử. Không dùng trung bình nhóm này để suy ra tác động riêng của PSOLA.
- Các mẫu TTS cơ sở và khảo sát tham số được nhận diện theo quy ước tên tệp thí nghiệm. Riêng `exp_pc0.wav` vừa là mốc cơ sở vừa là mức 0 ms của khảo sát. Mẫu nghệ sĩ lấy từ hồ sơ có sẵn. Các bản có tiền tố 11–14 không được dùng để tính mục tiêu A6.
- Nhóm Other gồm 2 tệp thiếu metadata, 3 phiên chưa hoàn tất hoặc lỗi, 5 phiên thiếu điểm A6 và 4 phiên không xác định được phiên bản. Tệp giọng tham chiếu cá nhân có tên chứa `custom_ref` được bỏ qua.

## Biểu đồ và cách chạy

[Phân bố nghỉ](figures/fig1_pause_distribution.png) · [Độ biến thiên F0](figures/fig2_f0_pitch_distribution.png) · [Radar theo mục tiêu](figures/fig3_radar_convergence.png) · [Khảo sát ngắt vế](figures/fig4_ablation_comparison.png) · [So sánh theo cặp](figures/fig5_paired_comparison.png)

Chạy trong PowerShell từ thư mục gốc dự án với WAV, JSON và cache cục bộ. Dùng thư mục báo cáo riêng khi thử dữ liệu mới.

```powershell
.\venv\Scripts\python.exe -X utf8 benchmark_audio.py --report-dir outputs/kiem_tra/toan_bo
.\venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

Bỏ `--report-dir` để ghi lại CSV và hình trong `experiments/`. Xem [hướng dẫn tạo replay](../HUONG_DAN_NHIP_THO.md) khi cần đối chiếu một cặp cụ thể. Các WAV và cache giọng được lưu trên máy chạy thử nghiệm. Kho Git chỉ chứa kết quả đo và mã xử lý.

[Báo cáo ngày 27/11/2026](BAO_CAO_DINH_LUONG_AM_THANH.md) dùng bộ dữ liệu và cách phân nhóm trước đây.
