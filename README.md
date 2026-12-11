# Bio Filter

Tự động tìm account **Instagram / TikTok** có keyword (mặc định **UGC**) trong
**tên, username, bio hoặc link bio**, thuộc các nước mục tiêu (Đức, Hà Lan, Thuỵ Điển, Phần Lan,
Tây Ban Nha, Đan Mạch, Thuỵ Sĩ, Pháp, Séc, Úc), rồi ghi vào **một Google Sheet**: mỗi ngày một tab (`06-12-2026`),
không bao giờ lặp lại account đã có.

Cột trong Sheet: Account Name · Username · Platform · Link Account · Bio · Search Keyword · Gender ·
Email · Portfolio (link on Bio) · Country · Status. Ô không có dữ liệu ghi `NA`.
Chọn nước, ngôn ngữ, từ khoá ngay trong tab **Settings** của Sheet (tick là xong, [chi tiết](docs/share.md#tab-settings-chọn-nước-ngôn-ngữ-từ-khoá-không-cần-code)).
**Mọi nội dung tool ghi vào Sheet đều bằng tiếng Anh** (tên cột, Gender: Female / Male / Unknown,
Country, Status, tab ẩn).
Đổi Status sang **Approved** → account được chép sang tab **Approved UGC Users** ([chi tiết](docs/share.md#duyệt-account-cột-status-và-tab-approved-ugc-users)).

## Cách dùng
| Ai | Bấm vào đâu |
|---|---|
| Chủ tool | Trang web GitHub Pages → **▶ Chạy hôm nay**, hoặc menu **🚀 Bio Filter** trong Sheet |
| Bạn bè | **Trigger link**: bấm là chạy, không cần GitHub. Cách tạo link: 👉 **[docs/share.md](docs/share.md)** |

Kết quả có trong Sheet sau khoảng 3–5 phút.

## Chạy trên gì (đều miễn phí)
| Phần | Dùng |
|---|---|
| Nút bấm | GitHub Pages (`web/index.html`) · trigger link + menu Sheet (Google Apps Script, `apps-script/Code.gs`) |
| Chạy tool | GitHub Actions (`.github/workflows/run.yml`) |
| Lưu kết quả + chống trùng | Google Sheet (tab ẩn `_seen`, `_keywords`, `_usage`, `_quota`) |
| Tìm username | Searlo (trần 500 lượt/tháng) → hết thì Brave (900 lượt/tháng) → hết thì Apify tự tìm |
| Đọc profile thật (bio, email, portfolio) | Instagram Graph API (miễn phí, account Creator) + Apify (trần $4,50/chu kỳ) |
| Đoán quốc gia, ngôn ngữ, giới tính | Offline: cờ/tên nước/thành phố/tên miền · thư viện `lingua` · từ điển tên `gender-guesser` |

## Bắt đầu
- 👉 **[docs/setup.md](docs/setup.md)**: hướng dẫn từng bước, từ tạo repo đến lần chạy đầu tiên.
- 👉 **[docs/share.md](docs/share.md)**: chia sẻ tool cho bạn bè bằng trigger link.
- Phương án tương lai: [docs/future-cloudflare-worker.md](docs/future-cloudflare-worker.md).

Chạy thử ngay trên máy, không cần key nào:
```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q
python -m biofilter.run --dry-run
```

## Cấu trúc
```
biofilter/
├── core/        # PURE, không I/O: link, khớp keyword, quốc gia + ngôn ngữ (locale.py),
│                #   email + link (contact.py), giới tính (gender.py), từ khoá, ngân sách
├── sources/     # tìm account: searlo.py, brave.py (serp.py: phần dùng chung + trần lượt/tháng),
│                #   apify.py (tự tìm + đọc profile, có budget guard), fake.py (dry-run)
├── enrich/      # ig_graph.py (Graph API), language.py (lingua), names.py (gender-guesser)
├── store/       # Google Sheet là database (sheets.py) + MemoryStore cho test
├── config.py    # đọc .env / GitHub Secrets
└── run.py       # pipeline: tìm → bỏ trùng → đọc profile → lọc → ghi Sheet
config/search_queries.txt   # danh sách từ khoá tìm kiếm, sửa tuỳ ý
apps-script/Code.gs         # trigger link + menu trong Google Sheet
web/index.html              # trang có nút bấm (GitHub Pages)
docs/                       # setup.md, share.md, architecture.md, future-cloudflare-worker.md
```

Chi tiết thiết kế và cách mở rộng: [docs/architecture.md](docs/architecture.md).
