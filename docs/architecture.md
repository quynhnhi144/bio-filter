# Kiến trúc

## Một lần chạy

```
config/search_queries.txt
        │  pick_queries(): chọn N từ khoá lâu chưa chạy nhất, bỏ qua từ khoá đang "nghỉ"
        ▼
① TÌM         Brave (site:instagram.com / site:tiktok.com <từ khoá>)
              Apify (chỉ APIFY_QUERIES_PER_RUN từ khoá đầu, trong ngân sách hôm nay)
        ▼     gộp theo link chuẩn hoá (core/links.py)
② BỎ TRÙNG    bỏ mọi link đã có trong _seen → không tốn tiền tra lại
        ▼
③ TRA BIO     IG: Graph API Business Discovery (miễn phí; chỉ account Business/Creator)
              TikTok: dùng bio từ nguồn tìm kiếm
        ▼
④ LỌC         "UGC" ở tên / username / bio / link bio (không phân biệt hoa thường)
        ▼
⑤ GHI         tab <dd-mm-yyyy>: chỉ account khớp
              _seen: MỌI account đã kiểm tra (khớp hay không)
              _keywords: thống kê từ khoá · _usage: 1 dòng/lần chạy (kèm chi phí Apify)
```

## Quy tắc phân lớp (giống `app/clinical` của neonatal-care)
- `biofilter/core/` **không I/O**: không mạng, không Sheet, không đọc env. Toàn bộ logic quan
  trọng (chống trùng, khớp keyword, ngân sách) nằm ở đây và có test.
- `sources/`, `enrich/`, `store/` là adapter. Nguồn nào lỗi thì ghi chú và bỏ qua, lần chạy
  vẫn tiếp tục.

## Ngân sách Apify (`core/budget.py`, `sources/apify.py`)
1. Trước khi chạy: đọc chi phí thật đã dùng trong chu kỳ từ `GET /v2/users/me/limits`.
2. `phần hôm nay = (số dư đầu ngày) ÷ (số ngày còn lại của chu kỳ)`. Bấm nhiều lần trong ngày
   không ăn sang phần của ngày mai; ngày nào không chạy thì phần đó được cộng dồn.
3. Mỗi lần gọi actor gửi kèm `maxItems` + `maxTotalChargeUsd`: Apify tự dừng đúng giới hạn.
4. Không đủ cho tối thiểu 10 kết quả/lần gọi thì giảm số lần gọi, hết hẳn thì bỏ qua Apify.
5. Chi phí ghi vào `_usage` là **chênh lệch usage thật** trước/sau, không phải ước tính.

## Mở rộng sau này
| Muốn | Làm |
|---|---|
| Thêm nguồn tìm kiếm (Searlo, SerpAPI…) | 1 file trong `sources/` có `name` + `search(query)`, đăng ký trong `run.build()` |
| Đổi actor Apify | Sửa biến `APIFY_*_ACTOR / _INPUT / _PRICE_PER_1000`, không cần sửa code |
| Thêm keyword lọc | Biến `MATCH_KEYWORDS=UGC,content creator` |
| Nhiều user, đăng nhập, dashboard, lịch sử | Bọc `core/` + `sources/` bằng FastAPI, thêm `store/postgres.py` cùng interface với `MemoryStore`. Lúc đó project theo đúng stack neonatal-care (FastAPI + PostgreSQL + Next.js) |
