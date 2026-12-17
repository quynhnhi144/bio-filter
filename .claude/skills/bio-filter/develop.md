# Phát triển Bio Filter

Đọc `docs/architecture.md` khi cần chi tiết thiết kế. Luật cốt lõi: `CLAUDE.md`.

## Bản đồ code
| Thư mục / file | Vai trò | Quy tắc |
|---|---|---|
| `biofilter/core/` | Logic thuần: khớp keyword (`match.py`), nước/ngôn ngữ (`locale.py`: `LocaleRules`, `CountrySpec`), agency (`agency.py`), email/link (`contact.py`), giới tính (`gender.py` + `gender_lexicon.py`), đọc tab Settings (`settings.py`), xoay từ khoá, ngân sách | **Không I/O**, không import thư viện mạng; dữ liệu/hàm ngoài được truyền vào (`detect`, `name_gender`, `parse_language`) |
| `biofilter/sources/` | Tìm account: `searlo.py`, `brave.py` (`serp.py` dùng chung, trần lượt/tháng), `apify.py` (tìm + đọc profile, guard ngân sách), `fake.py` | Mỗi lệnh gọi trả phí phải có trần |
| `biofilter/enrich/` | `ig_graph.py` (Graph API + kiểm tra token), `language.py` (lingua, 75 ngôn ngữ), `names.py` (gender-guesser theo nước) | |
| `biofilter/store/` | `sheets.py` (Google Sheet là database), `settings_tab.py` (tab Settings), `MemoryStore` trong `__init__.py` cho test/dry-run | Cột tìm theo **tên**; nội dung ghi vào Sheet bằng **tiếng Anh** |
| `biofilter/run.py` | Một lần chạy: Settings → tìm (chuỗi dự phòng) → bỏ trùng `_seen` → đọc profile → lọc → ghi | `execute()` nhận mọi thứ qua tham số để test được |
| `biofilter/backfill.py` | Điền ô NA cũ | Không đụng Status/ô đã có giá trị |
| `biofilter/recheck.py` | Chấm lại account một ngày đã bỏ (sau khi sửa cài đặt sai) | Không tìm kiếm, không sửa `_seen` |
| `apps-script/Code.gs` | Trigger link, menu, duyệt Approved | Người dùng phải dán lại sau khi sửa |
| `config/countries.csv` | Danh mục 245 nước | Sinh bằng `tools/build_country_catalog.py`, không sửa tay |
| `.github/workflows/` | `run.yml` (chạy tool, `pip install .` không editable), `tests.yml`, `pages.yml` | |

## Vòng làm việc
1. Đọc code liên quan trước khi sửa; giữ phong cách sẵn có (comment giải thích "vì sao").
2. Viết/sửa test trong `tests/` (pytest, dùng `MemoryStore`, `FakeSource`, fake worksheet; không gọi
   mạng). Chạy `.venv/bin/pytest -q`.
3. Thay đổi ảnh hưởng dữ liệu thật: kiểm tra **chỉ đọc** trên Sheet (đọc tab, tính lại, so sánh cũ/mới),
   không ghi và không chạy tìm kiếm thật nếu người dùng chưa đồng ý.
4. Đổi thứ liên quan đến đường dẫn file/đóng gói: thử như CI (`pip install .` vào venv tạm rồi chạy
   `python -I` từ gốc repo), vì Actions không cài editable.
5. Cập nhật tài liệu (README, `docs/*.md`) và skill này nếu hành vi đổi.
6. Báo người dùng: đã đổi gì, test, kiểm tra thật, việc họ cần làm (dán lại Code.gs…). Hỏi trước khi push.

## Checklist theo loại thay đổi
**Thêm/bật một nước:** thường **không cần code**, chỉ tick trong tab Settings. Code chỉ khi:
- muốn từ vựng tốt hơn (tên địa phương, biệt danh như "Aussie"): thêm vào bảng viết tay trong
  `core/locale.py` (`_COUNTRY_WORDS`, `_DEMONYMS`, `_CITIES`) rồi sinh lại danh mục;
- ngôn ngữ chưa có từ giới tính: thêm vào `core/gender_lexicon.py` (từ tự mô tả, không từ chỉ con
  cái/bạn trai, không từ ngắn hoặc trùng nghĩa ngôn ngữ khác) + test trong `tests/test_gender_languages.py`;
- cần từ khoá tìm kiếm mặc định khác: `EXISTING_KEYWORDS` trong `tools/build_country_catalog.py`.

**Sinh lại danh mục nước** (`config/countries.csv`):
```bash
.venv/bin/pip install -e ".[catalog]"
curl -LO https://download.geonames.org/export/dump/cities15000.zip && unzip cities15000.zip
# tên thành phố địa phương (tuỳ chọn): alternatenames/<CC>.zip của từng nước → <dir>/<CC>.txt
.venv/bin/python -m tools.build_country_catalog cities15000.txt <dir>
```
Tải vào thư mục tạm (scratchpad), không commit dữ liệu GeoNames. Sau đó cập nhật tab Settings
**chỉ khi người dùng đồng ý**, và trước đó so sánh tab hiện tại với danh mục cũ để không ghi đè ô
họ đã sửa (`write_settings_tab` dựng lại toàn bộ tab).

**Thêm cột vào tab ngày:** `DAY_HEADER` và `day_row` trong `store/sheets.py` (tên cột tiếng Anh;
ô trống ghi `NA`); `ensure_columns` tự thêm cột thiếu vào cuối tab cũ. Nếu cột cần căn giữa/độ rộng:
`CENTERED`, `COLUMN_WIDTHS` (cả trong `Code.gs`). Test trong `tests/test_sheet_columns.py`,
`tests/test_sheet_english.py`.

**Thêm cài đặt vào tab Settings:** `GENERAL` trong `store/settings_tab.py` (nhãn, mặc định, danh
sách chọn, giải thích tiếng Anh; tab cũ được `upgrade_settings_tab` chèn dòng mới; đổi lời giải thích thì
đưa câu cũ vào `OLD_HELP`) + đọc trong `core/settings.py` (sai → cảnh báo, dùng mặc định) +
áp dụng trong `run.apply_settings`. Không đưa token hay trần chi phí vào Settings.

**Thêm nguồn tìm kiếm:** lớp có `name`, `search(query) -> list[Profile]`, tuỳ chọn `monthly_cap`,
`requests`, `exhausted`; thêm vào chuỗi dự phòng trong `run.build`. Trần lượt/tiền là bắt buộc.

**Sửa Apps Script:** tìm cột theo tên (`headerOf_`), giữ `@OnlyCurrentDoc`; kiểm tra cú pháp bằng
`node --check` (copy sang `.js`). Nhắc người dùng dán lại; chỉ thay đổi `doGet` mới cần triển khai lại.

## Những lỗi đã gặp (đừng lặp lại)
- Thành phố/tên nước trùng từ tiếng Anh ("Nice", "Male", "Jordan") hoặc đuôi tên miền link-in-bio
  (`linktr.ee`, `beacons.ai`, `hoo.be`) làm loại nhầm account → chỉ **loại** khi có bằng chứng mạnh.
- Sheets API bỏ qua định dạng/validation bên trong vùng có bộ lọc → `_without_filter`.
- `pip install .` trên CI: `__file__` nằm trong site-packages → tìm file dữ liệu theo thư mục chạy.
- Chữ trang trí ("𝐔𝐆𝐂") → chuẩn hoá NFKC trước khi so khớp.
- Ô Match keywords `UGC;` từng làm cả lần chạy ra 0 account: ô danh sách nhận cả `,` và `;`, bỏ dấu câu thừa.
- Test của Python trên máy có thể là 3.9 (`python3` hệ thống): luôn dùng `.venv/bin/python`.
