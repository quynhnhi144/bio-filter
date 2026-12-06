# Kiến trúc

## Một lần chạy

```
config/search_queries.txt
        │  pick_queries(): chọn N từ khoá lâu chưa chạy nhất, bỏ qua từ khoá đang "nghỉ"
        ▼
① TÌM         Searlo, Brave (site:instagram.com / site:tiktok.com <từ khoá>), mỗi bên có trần lượt/tháng
              Apify (chỉ APIFY_QUERIES_PER_RUN từ khoá đầu, trong ngân sách hôm nay)
        ▼     gộp theo link chuẩn hoá (core/links.py)
② BỎ TRÙNG    bỏ mọi link đã có trong _seen → không tốn tiền tra lại
        ▼
③ TRA BIO     IG: Graph API Business Discovery (miễn phí; chỉ account Business/Creator)
              TikTok: dùng bio từ nguồn tìm kiếm
        ▼
④ LỌC         lấy Email + Portfolio link từ bio (core/contact.py) nếu nguồn không có sẵn
              "UGC" ở tên / username / bio / link bio (không phân biệt hoa thường)
              quốc gia + ngôn ngữ bio (core/locale.py): giữ nếu đúng nước HOẶC đúng ngôn ngữ,
                bỏ nếu chắc chắn là nước/ngôn ngữ khác, không rõ thì giữ (NA)
              ước đoán giới tính (core/gender.py), chỉ ghi vào cột Gender, không loại ai
        ▼
⑤ GHI         tab <dd-mm-yyyy>: chỉ account khớp
              _seen: MỌI account đã kiểm tra (khớp hay không)
              _keywords: thống kê từ khoá · _usage: 1 dòng/lần chạy (kèm chi phí Apify)
              _quota: số lượt đã dùng theo (tháng, search engine)
```

## Quốc gia & ngôn ngữ (`core/locale.py`)
Nước mục tiêu: Đức, Hà Lan, Thuỵ Điển, Phần Lan, Tây Ban Nha, Đan Mạch, Thuỵ Sĩ (`TARGET_COUNTRIES`).

| Dấu hiệu quốc gia | Ví dụ |
|---|---|
| Cờ | 🇩🇰 🇩🇪 🇸🇪 (cờ nước khác cũng nhận ra → dấu hiệu "nước khác") |
| Tên nước, cả tiếng bản địa | Danmark, Deutschland, Sverige, Suomi, España, Schweiz |
| Quốc tịch / tên ngôn ngữ | Danish, dansk, Swiss, Finnish |
| Thành phố lớn | København, München, Stockholm, Helsinki, Madrid, Zürich |
| Mã điện thoại · đuôi tên miền của link/email | +45 · .dk, .de, .se |
| Tên nước trong username | ugc.sverige |

**Ngôn ngữ bio**: thư viện `lingua` (offline) so giữa 6 ngôn ngữ mục tiêu + Anh, Na Uy, Pháp, Ý,
Bồ Đào Nha, Ba Lan. Bio thường trộn tiếng Anh với tiếng bản địa, nên chỉ cần **một dòng** viết bằng
ngôn ngữ mục tiêu là đủ. Chỉ công nhận một ngôn ngữ khi văn bản có ít nhất một từ thông dụng của nó
("ich/und/für", "jeg/og/til"…), và cần ít nhất 3 từ, ít hơn thì ghi NA. Tiếng Đan Mạch và tiếng Na Uy
rất giống nhau, nên ca sát nút được tính cho ngôn ngữ mục tiêu.

**Giữ / bỏ**: đúng nước **hoặc** đúng ngôn ngữ → giữ · chắc chắn nước khác (🇺🇸, London…) hoặc bio
bằng ngôn ngữ khác (không phải tiếng Anh) → bỏ · không rõ → giữ, ghi NA. Account bị bỏ vẫn vào `_seen`.

## Email & Portfolio link (`core/contact.py`)
Ưu tiên trường có sẵn từ nguồn (ô website, email business qua Apify). Không có thì tìm trong bio:
email (kể cả dạng `anna [at] gmail [dot] com`), link `https://…`, `www.…`, hoặc tên miền trần như
`linktr.ee/anna`. Không có thì ghi **NA**.

## Ước đoán giới tính (`core/gender.py`)
Profile không có trường giới tính, nên tool **đoán** từ tên, bio và username rồi ghi lý do vào cột
"Căn cứ". Mỗi dấu hiệu được cộng điểm:

| Dấu hiệu | Điểm |
|---|---|
| Đại từ: she/her (+3), he/him (−3) | ±3 |
| Từ khoá tiếng Anh + bản địa: mom, wife, Mama, Frau, moeder, mor, äiti, mujer… (+2) · dad, husband, Vater, pappa, isä, padre… (−2) · emoji 👩 / 👨 | ±2 |
| Username chứa girl, lady, queen, mama… (+1) · guy, dude… (−1) | ±1 |
| Chức danh dạng nữ/nam: Creatorin, Influencerin (Đức) · creadora / creador (Tây Ban Nha) | ±2 |
| Tên trong từ điển `gender-guesser` (~40.000 tên), **tra theo nước đã đoán** ("Janne" là nam ở Phần Lan, nữ ở Đan Mạch) | ±1 |

**Nữ** khi tổng điểm ≥ 1, **Nam** khi ≤ −2, còn lại **Chưa rõ**. Mặc định (`GENDER_FILTER=off`) tool
**giữ cả nam lẫn nữ**, chỉ ghi kết quả vào cột Gender để lọc trong Sheet.

## Trần lượt search engine (`sources/serp.py`)
- Trước khi gọi một engine, pipeline đọc `_quota` để biết tháng này đã dùng bao nhiêu, rồi đặt
  `allowance = trần − đã dùng`. Hết thì bỏ qua engine đó, ghi chú lại và chạy tiếp các nguồn khác.
- Mỗi request được đếm **trước khi gửi**: lỗi mạng cũng tính, để chỉ có thể dùng ít hơn trần,
  không bao giờ nhiều hơn. Riêng các phản hồi mà Searlo không tính phí (402 hết credit, 400 quá trang)
  thì được trả lại lượt.
- Bị giới hạn tốc độ (429) thì chờ một chút rồi thử lại đúng một lần.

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
| Thêm search engine (Serper, SerpAPI…) | 1 file trong `sources/` kế thừa `MeteredSource` (xem `searlo.py`, khoảng 50 dòng), đăng ký trong `run.build()`, thêm biến `*_API_KEY` / `*_MONTHLY_CAP` |
| Đổi actor Apify | Sửa biến `APIFY_*_ACTOR / _INPUT / _PRICE_PER_1000`, không cần sửa code |
| Thêm keyword lọc | Biến `MATCH_KEYWORDS=UGC,content creator` |
| Nhiều user, đăng nhập, dashboard, lịch sử | Bọc `core/` + `sources/` bằng FastAPI, thêm `store/postgres.py` cùng interface với `MemoryStore`. Lúc đó project theo đúng stack neonatal-care (FastAPI + PostgreSQL + Next.js) |
