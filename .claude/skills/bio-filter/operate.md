# Vận hành Bio Filter

Mọi lệnh chạy từ gốc repo. `S=.claude/skills/bio-filter/scripts`.

## Xem tình hình: "tốn bao nhiêu rồi", "còn bao nhiêu lượt", "lần chạy gần nhất ra sao"
```bash
.venv/bin/python $S/status.py
```
In ra: lượt Searlo/Brave tháng này so với trần, chi phí Apify chu kỳ này so với $4,50 (và ngày hết
chu kỳ), 5 lần chạy gần nhất (từ tab `_usage`), nước đang bật trong Settings, tình trạng token Graph.
Tóm tắt lại cho người dùng bằng vài dòng; nếu sắp chạm trần thì nói còn khoảng bao nhiêu lần chạy
(mỗi lần ~6 lượt Searlo).

## Chạy tool ngay
Mỗi lần chạy tốn ~6 lượt Searlo (trần 500/tháng) và một ít Apify trong trần chu kỳ. Hỏi xác nhận
trước nếu người dùng chưa nói rõ "chạy đi".
```bash
bash $S/run_now.sh
```
Script từ chối nếu đang có lần chạy khác; chờ chạy xong (thường 1–5 phút) rồi in phần báo cáo.
Tóm tắt: số account mới ghi vào tab hôm nay, chi phí Apify, các dòng ⚠️. Người dùng cũng tự chạy
được bằng menu **🚀 Bio Filter → ▶️ Chạy hôm nay** trong Sheet hoặc trigger link (giới hạn 60 phút
giữa hai lần, tối đa 5 lần/ngày, do Apps Script kiểm soát).

## Bật / tắt nước, đổi cài đặt
Người dùng tự tick ô **Enabled** trong tab Settings được. Khi họ nhờ:
```bash
.venv/bin/python $S/settings.py show              # nước đang bật + cài đặt chung + cảnh báo
.venv/bin/python $S/settings.py enable IT PL      # tick (ghi vào Sheet)
.venv/bin/python $S/settings.py disable AU
```
Nhận tên nước tiếng Việt/Anh ("Ý", "Italy", "nước có Milano") → tự đổi sang mã ISO (IT). Sau khi
đổi, chạy `show` để xác nhận và báo: có hiệu lực từ lần chạy sau; ngôn ngữ được dùng; nếu nước chỉ
nói tiếng Anh (GB, AU, US…) thì chỉ nhận qua cờ/thành phố/đầu số/tên miền.
Các cài đặt chung (Match keywords, Platforms, Keywords per run, Gender filter, Locale filter, Exclude agencies) và
từ khoá/thành phố của từng nước: hướng dẫn người dùng sửa thẳng ô trong Sheet, hoặc sửa giúp bằng
gspread theo tên cột, không theo vị trí.

## Điền ô NA cũ (backfill)
Điền Portfolio/Email/Bio/Tên đang `NA` ở các tab ngày bằng cách đọc lại profile thật. Không đụng
Status hay ô người dùng đã sửa.
1. Xem trước, không tốn gì:
   `.venv/bin/python -m biofilter.backfill --platform all --dry-run`
2. Ước tính: Instagram qua Graph API miễn phí (account Business/Creator); phần còn lại qua Apify
   ≈ $2,6/1000 profile IG, $3,0/1000 TikTok, cộng ~$0,002 mỗi lần gọi. Báo con số, hỏi trần.
3. Chạy với trần: `.venv/bin/python -m biofilter.backfill --platform instagram --max-usd 0.15`
   (`--max-usd 0` = chỉ Graph, miễn phí; `--tab 06-12-2026` = một tab).
4. Báo: bao nhiêu dòng được điền, còn bao nhiêu NA và vì sao (account cá nhân Graph không đọc
   được, bio không có email).

## Lần chạy ra 0 account hoặc lọc sai → chấm lại (recheck)
Account đã xem nằm trong `_seen` và không bao giờ được tìm lại, nên sửa cài đặt xong phải chấm lại
những account ngày đó bị bỏ (đọc lại profile, áp Settings hiện tại, ghi account đạt vào tab ngày đó;
không tốn lượt Searlo, không sửa `_seen`):
1. Tìm nguyên nhân: báo cáo lần chạy (`gh run view <id> --log`), `settings.py show` (ví dụ ô
   Match keywords từng là `UGC;`).
2. Sửa ô trong Settings (so sánh trước, báo người dùng).
3. `.venv/bin/python -m biofilter.recheck --date 15-12-2026 --dry-run`: Instagram đọc miễn phí qua
   Graph, in số account đạt và ước tính Apify cho phần còn lại.
4. Hỏi người dùng, rồi chạy với trần: `... --date 15-12-2026 --max-usd 0.15`.

## Token Graph API
`status.py` và `check_setup.py` đều kiểm tra token (không in token). Báo cáo lần chạy có mục
**⚠️ Cần xử lý** khi token hết hạn, bị thu hồi, sắp hết hạn (≤ 14 ngày) hoặc thiếu quyền; tool vẫn
chạy, Instagram do Apify đọc. Cách tạo lại token không hết hạn (System User): [setup.md](setup.md#5-instagram-graph-api).
Sau khi người dùng dán token mới vào `.env`, đưa lên GitHub:
`grep -m1 '^IG_GRAPH_TOKEN=' .env | cut -d= -f2- | tr -d '\r\n' | gh secret set IG_GRAPH_TOKEN`

## Sheet trông lạ
| Hiện tượng | Nguyên nhân thường gặp |
|---|---|
| Không thấy menu 🚀 Bio Filter | Người xem (Viewer) không có menu; chủ/Editor: tải lại trang, hoặc dán lại `apps-script/Code.gs` |
| Đổi Status sang Approved không chép sang tab Approved | Cột bị đổi tên (Status, Link Account), tab ngày bị đổi tên, hoặc Code.gs cũ → menu **🔄 Đồng bộ lại tab Approved** |
| Định dạng/danh sách chọn không ăn ở vài dòng | Bộ lọc (filter) đang bật: tool tự gỡ rồi đặt lại; nếu vẫn lỗi, tắt bộ lọc tay |
| Cột Country hiện mã ("DE") | Không tìm thấy `config/countries.csv`: chạy từ gốc repo |
| Account bị trùng giữa các tab | Ai đó sửa/xoá tab ẩn `_seen` |
| Account agency bị giữ / creator bị bỏ nhầm | Xem dòng "Bỏ N account agency" trong báo cáo; chỉnh dấu hiệu trong `core/agency.py` (+ test `tests/test_agency.py`), hoặc tắt Exclude agencies |
| Báo cáo có "Settings: …" | Ô trong tab Settings điền sai; tool đã dùng mặc định, sửa ô theo nội dung cảnh báo |
