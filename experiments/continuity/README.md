# Rút ngắn khoảng lặng bên trong cụm VieNeu

Trên ba bài thử, số khoảng lặng trong cụm từ 250 ms trở lên giảm từ **15 xuống 0**. Cả hai bên đều đạt **58/58** điểm nghỉ theo kế hoạch, dung sai ±30 ms. **Style Score giảm trên cả ba bài**, trung bình từ 0,3447 xuống 0,3150. Cần nghe đối chiếu trước khi kết luận về độ tự nhiên.

## Kết quả đo trên WAV

| Bài | Khoảng lặng trong cụm ≥250 ms | Điểm nghỉ đạt sau xử lý | Lệch lớn nhất trước → sau (ms) | Style Score trước → sau | Độ lệch chuẩn F0 trước → sau (Hz) |
|---|---:|---:|---:|---:|---:|
| tho01 | 2 → 0 | 7/7 | 14,62 → 14,62 | 0,240 → 0,226 | 18,7 → 21,1 |
| tho02 | 7 → 0 | 28/28 | 13,48 → 16,81 | 0,328 → 0,270 | 34,1 → 33,7 |
| tho03 | 6 → 0 | 23/23 | 13,02 → 13,02 | 0,466 → 0,449 | 34,0 → 32,2 |

[CSV đo theo cặp](paired_scores.csv) có tên WAV, mã kiểm tra cache, vòng chọn, tổng độ dài các khoảng vượt ngưỡng và thời lượng từng bản. Thời lượng ba bài lần lượt thay đổi từ 12,3 xuống 11,9 giây, 50,4 xuống 48,1 giây và 41,4 xuống 40,3 giây. Độ lệch chuẩn F0 trung bình thay đổi từ 28,93 lên 29,00 Hz.

![Điểm phong cách và độ lệch chuẩn F0 trong từng cặp](figures/fig5_paired_comparison.png)

### Vì sao điểm phong cách giảm khi đã đạt nhịp?

A6 kiểm tra dung sai nhịp tại từng biên do A4 lên kế hoạch. Phép đo mới tìm khoảng lặng **bên trong** 61 cụm, loại các biên đó. Còn Style Score dùng thống kê toàn bản thu từ A3, gồm trung bình nghỉ ngắn, nghỉ dài nếu có và độ lệch chuẩn F0. Công thức điểm và ngưỡng hội tụ được giữ nguyên.

A3 gom mọi khoảng từ 150 đến dưới 900 ms vào nhóm nghỉ ngắn. Khi A5 rút ngắn khoảng lặng trong cụm, trung bình nhóm này thay đổi ở cả ba bài, lần lượt 292 → 282, 321 → 279 và 262 → 248 ms. Cả ba đều xa mốc 360 ms hơn. Đây là một nguyên nhân làm điểm giảm dù các điểm nghỉ có chủ ý vẫn đạt. Riêng tho01, cả hai bản đều thiếu thành phần nghỉ dài.

## Phạm vi so sánh

- Bản trước là ba WAV đã qua chỉnh nhịp và cao độ trong [thử nghiệm trước](../README.md). Bản sau dùng lại đúng cache VieNeu của từng bài với giọng A, tốc độ 0,96× và dịch tông −0,3 bán âm. Mỗi cặp giữ cùng văn bản, cách chia cụm cũ và mục tiêu nghỉ.
- A4–A6 vẫn chọn vòng tốt nhất trong từng phiên. Ở tho01, hệ số mở rộng F0 thay đổi từ 1,3 lên 1,6. Hai bài còn lại cùng dùng 1,6. Kết quả mô tả bản được chọn ở mỗi phiên, chưa tách riêng tác động của phép cắt sóng.
- Ba bài này cũng được dùng để chọn cách xử lý. Đặt mốc cố định 160 ms cho điểm trung bình 0,3050 và còn 0 khoảng vượt ngưỡng. Cách dựa trên thời lượng có tiếng cho 0,3047 và còn 6 khoảng. Phiên bản hiện tại ưu tiên trung vị khoảng im ngắn của chính bản đọc. Cần thử thêm bài và giọng chưa dùng khi chọn tham số.
- Số 0 chỉ cho biết bộ đo không còn phát hiện khoảng im từ 250 ms trong các cụm đã thử. Ngưỡng năng lượng có thể nhầm phụ âm yếu hoặc chỗ ngừng có chủ ý. Chưa có đánh giá nghe độc lập về độ tự nhiên, độ rõ lời hay thanh điệu.

## Thử riêng cách chia cụm mới

VieNeu đã tổng hợp lại sáu dòng đầu của tho02 theo kế hoạch mới gồm 12 cụm. Ví dụ, A4 đổi `Đầu lòng hai / ả tố nga` thành `Đầu lòng / hai ả tố nga` và `Vân xem trang / trọng khác vời` thành `Vân xem / trang trọng khác vời`.

Hai bản phát lại cùng 12 cụm đều đạt 11/11 điểm nghỉ. Khi bật rút ngắn, ba khoảng dài 345, 315 và 310 ms đều còn 100 ms. Điểm thay đổi từ 0,255 xuống 0,246. Phép thử này xác minh đường chạy với cách chia mới. Để đánh giá riêng cách ngắt, cần người nghe so sánh hai cách chia trên cùng bài.

## Chạy lại trong PowerShell

Trên máy có sáu WAV, JSON và cache tương ứng, chạy từ thư mục dự án. Lệnh chỉ ghi báo cáo vào `outputs`.

```powershell
.\venv\Scripts\python.exe -X utf8 benchmark_audio.py --compare outputs/demo_tho01_6c711915d5.json outputs/demo_tho02_4718e2388b.json outputs/demo_tho03_99bc24ccb5.json --report-dir outputs/kiem_tra/continuity
```

Nếu chưa có các bản này, xem [hướng dẫn tự tạo một cặp để nghe thử](../../HUONG_DAN_NHIP_THO.md). Git chỉ lưu mã, bảng số liệu và biểu đồ của lần thử, còn âm thanh và cache giọng nằm trên máy chạy.
