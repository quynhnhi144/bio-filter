# Bio Filter

Tự động tìm account **Instagram / TikTok** có keyword (mặc định **UGC**) trong
**tên, username, bio hoặc link bio**, rồi ghi vào **một Google Sheet**: mỗi ngày một tab
(`28-11-2026`), không bao giờ lặp lại account đã có.

Người dùng mở trang web → bấm **▶ Chạy hôm nay** → vài phút sau có tab mới trong Sheet.

## Chạy trên gì (đều miễn phí)
| Phần | Dùng |
|---|---|
| Trang web có nút bấm | GitHub Pages (`web/index.html`) |
| Chạy tool | GitHub Actions (`.github/workflows/run.yml`) |
| Lưu kết quả + chống trùng | Google Sheet (tab ẩn `_seen`, `_keywords`, `_usage`, `_quota`) |
| Tìm account | Search engine: Searlo (trần 500 lượt/tháng) và/hoặc Brave (trần 900 lượt/tháng) là nguồn chính; Apify là nguồn phụ (trần $4.50/chu kỳ) |
| Tra bio/link IG mới nhất | Instagram Graph API qua account Creator của bạn (tuỳ chọn) |

## Bắt đầu
👉 **[docs/setup.md](docs/setup.md)**: hướng dẫn từng bước, từ tạo repo đến lần chạy đầu tiên.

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
├── core/        # PURE, không I/O: chuẩn hoá link, khớp keyword, xoay vòng từ khoá, tính ngân sách
├── sources/     # tìm account: searlo.py, brave.py (serp.py: phần dùng chung + trần lượt/tháng),
│                #   apify.py (budget guard), fake.py (dry-run)
├── enrich/      # ig_graph.py: tra bio + link bio qua Graph API
├── store/       # Google Sheet là database (sheets.py) + MemoryStore cho test
├── config.py    # đọc .env / GitHub Secrets
└── run.py       # pipeline: tìm → bỏ trùng → tra bio → lọc → ghi Sheet
config/search_queries.txt   # danh sách từ khoá tìm kiếm, sửa tuỳ ý
web/index.html              # trang có nút bấm
docs/                       # setup.md, architecture.md
```

Chi tiết thiết kế và cách mở rộng: [docs/architecture.md](docs/architecture.md).
