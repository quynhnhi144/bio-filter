# Kiến trúc

## Một lần chạy

```
config/search_queries.txt
        │  pick_queries(): chọn N từ khoá lâu chưa chạy nhất, bỏ qua từ khoá đang "nghỉ"
        ▼
① TÌM         chuỗi dự phòng, nguồn sau chỉ nhận từ khoá nguồn trước không phục vụ được:
              Searlo → Brave (site:instagram.com / site:tiktok.com <từ khoá>, trần lượt/tháng)
              → Apify tự tìm (APIFY_FALLBACK_QUERIES từ khoá, chung ngân sách $4,50 với đọc profile)
        ▼     gộp theo link chuẩn hoá (core/links.py)
② BỎ TRÙNG    bỏ mọi link đã có trong _seen → không tốn tiền tra lại
        ▼
③ ĐỌC PROFILE THẬT (Google thường chỉ có caption bài đăng, không bao giờ có ô website)
              1. IG Graph API Business Discovery: miễn phí, account Business/Creator
              2. Apify profile scraper (IG + TikTok) cho phần còn lại, trong ngân sách hôm nay,
                 ưu tiên: đã khớp "UGC" từ snippet → chỉ biết username → còn lại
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

## Tab Settings (`core/settings.py`, `store/settings_tab.py`)
Mỗi lần chạy, tool đọc tab **Settings** của Sheet: nước nào được tick (Enabled), ngôn ngữ, tên nước,
thành phố, đầu số, tên miền, từ khoá tìm kiếm của từng nước, và 6 cài đặt chung (Match keywords,
Platforms, Keywords per run 1–10, Gender filter, Locale filter, Exclude agencies). Danh sách cách nhau
bằng dấu phẩy hoặc chấm phẩy. Ô sai → bỏ qua, dùng mặc định và cảnh báo ⚠️ trong báo cáo. Không có tab
Settings → tool tự tạo. Tab cũ thiếu cài đặt mới → tool chèn thêm dòng (`upgrade_settings_tab`), không
dựng lại tab, không đổi giá trị người dùng. Token và trần chi phí **không**
nằm ở đây (GitHub Secrets).

Danh mục 245 nước (`config/countries.csv`) sinh bằng `tools/build_country_catalog.py` từ Unicode CLDR
(`babel`: tên nước các thứ tiếng, ngôn ngữ chính thức), `phonenumbers` (đầu số) và GeoNames
cities15000 + tên địa phương (CC BY 4.0). Tên trùng từ tiếng Anh thông dụng ("Nice", "Male") bị loại.
10 nước gốc giữ từ vựng viết tay trong `core/locale.py`.

## Quốc gia & ngôn ngữ (`core/locale.py`)
`LocaleRules` dựng từ danh mục: nước được tick là **mục tiêu**, mọi nước còn lại là "nước khác".
Nước chỉ nói tiếng Anh (Úc, Anh…) không có ngôn ngữ mục tiêu: nhận qua cờ, tên nước, thành phố,
đầu số, tên miền.

**Chỉ bỏ account khi có bằng chứng mạnh**: cờ, đầu số, tên miền quốc gia thật, hoặc vài từ được chọn
tay (London, USA…). Tên nước/thành phố trong danh mục chỉ dùng để **giữ**. Đuôi tên miền của dịch vụ
link-in-bio (linktr.ee, beacons.ai, hoo.be, bit.ly…) không tính.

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

## Loại agency (`core/agency.py`)
Account của agency/nền tảng creator (không phải creator cá nhân) bị bỏ khi Exclude agencies = on.
Dấu hiệu, mỗi cái 1 điểm, cần **2 điểm** để bỏ:
- từ "agency" (agencia, agentur, agence, byrå…) **trong tên hoặc username** (2 điểm), hoặc "platform",
  "network", "nätverk" trong tên (2 điểm); chỉ có trong bio thì 1 điểm;
- nói như công ty: "we help brands", "somos", "creamos", "vi driver", "propojujeme";
- coi creator là nguồn cung: "+2.500 creators", "find UGC creators", "creators & brands",
  "partner för…", "platform", "recruitment";
- tên là "creators" số nhiều (không phải cặp đôi: "Real Creators" bị tính, "Dan & Amber | UGC Creators" thì không);
- "Management" trong tên (1 điểm: có thể là creator làm thêm quản lý mạng xã hội).

Email, link và @handle bị bỏ trước khi xét, nên creator ghi "mgmt: x@agency.com", "owner: @abc_agency",
"CEO @loulou | Agencia RRSS" vẫn được giữ. Báo cáo lần chạy liệt kê account bị bỏ để kiểm tra lại.
Thử trên 498 account trong Sheet (12/2026): bỏ 17 agency/nền tảng, không bỏ nhầm creator nào đã xem.

## Email & Portfolio link (`core/contact.py`)
Ưu tiên trường có sẵn từ nguồn (ô website, email business qua Apify). Không có thì tìm trong bio:
email (kể cả dạng `anna [at] gmail [dot] com`), link `https://…`, `www.…`, hoặc tên miền trần như
`linktr.ee/anna`. Không có thì ghi **NA**.

## Ước đoán giới tính (`core/gender.py`)
Profile không có trường giới tính, nên tool **đoán** từ tên, bio và username (cột Gender chỉ ghi kết quả, không ghi lý do). Mỗi dấu hiệu được cộng điểm:

| Dấu hiệu | Điểm |
|---|---|
| Đại từ: she/her (+3), he/him (−3) | ±3 |
| Từ khoá tiếng Anh + bản địa: mom, wife, Mama, Frau, moeder, mor, äiti, mujer… (+2) · dad, husband, Vater, pappa, isä, padre… (−2) · emoji 👩 / 👨 | ±2 |
| Username chứa girl, lady, queen, mama… (+1) · guy, dude… (−1) | ±1 |
| Chức danh dạng nữ/nam: Creatorin, Influencerin (Đức) · creadora / creador (Tây Ban Nha) | ±2 |
| **Từ vựng ~60 ngôn ngữ khác** (`core/gender_lexicon.py`): mamma/papà (Ý), mãe/pai (Bồ Đào Nha), twórczyni (Ba Lan), мама (Nga), 宝妈 (Trung), ママ (Nhật), 엄마 (Hàn), mẹ bỉm (Việt)… Chỉ tính khi bio viết bằng ngôn ngữ đó **hoặc** nước của account nói ngôn ngữ đó ("kone" là *vợ* ở Na Uy, *máy* ở Phần Lan) | ±2 |
| **Họ có giới tính**, từ cuối của tên hiển thị ≥ 2 từ, cùng điều kiện ngôn ngữ: -ová (Séc, Slovakia), -ska (Ba Lan), -ova/-eva (Nga, Bulgaria…), -dóttir (Iceland), -ienė/-aitė (Litva), -ou (Hy Lạp) +2 · -ski, -ov, -son −1 | +2 / −1 |
| Tên trong từ điển `gender-guesser` (~40.000 tên), **tra theo nước đã đoán** (~100 nước; "Janne" là nam ở Phần Lan, nữ ở Đan Mạch) | ±1 |

Chữ trang trí ("𝑳𝒐𝒓𝒆𝒏𝒂", "𝐔𝐆𝐂") được đổi về chữ thường trước khi đoán và khi tìm keyword.
Không dùng: từ chỉ con cái, bạn trai/bạn gái, từ gọi chồng/vợ kiểu thân mật (老公, 남편), từ quá ngắn
hoặc trùng nghĩa (أم cũng là "hoặc").

**Female** khi tổng điểm ≥ 1, **Male** khi ≤ −2, còn lại **Unknown** (giá trị ghi trong Sheet luôn bằng tiếng Anh). Mặc định (`GENDER_FILTER=off`) tool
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
4. Đọc profile: lấy lần lượt theo thứ tự ưu tiên cho tới khi tổng chi phí dự kiến (giá × số profile
   + $0,002/lần gọi) chạm phần hôm nay. Mỗi nền tảng gọi 1 lần cho cả nhóm username.
5. Chi phí ghi vào `_usage` là **chênh lệch usage thật** trước/sau, không phải ước tính.

## Khi Searlo hết credit (phương án A → dự phòng)
- Searlo trả 402 (hết credit) hoặc chạm trần tháng → từ khoá còn lại chuyển sang **Brave** (nếu có
  `BRAVE_API_KEY`) → nếu cũng hết thì **Apify tự tìm**: Instagram `apify~instagram-search-scraper`
  ($2,70/1.000, trả luôn bio + link + email, không cần đọc lại), TikTok `clockworks~tiktok-scraper`
  ($3,70/1.000).
- Actor TikTok bắt buộc đặt trần mỗi lần chạy ≥ $0,50; chi phí thật vẫn bị giới hạn bởi `maxItems`,
  và tool chỉ gọi khi số dư của chu kỳ còn đủ $0,50, nên không bao giờ vượt `APIFY_CYCLE_CAP_USD`.
- Tài khoản Apify Free không gắn thẻ: Apify tự dừng ở $5 → lớp bảo vệ cuối cùng.

## Mở rộng sau này
| Muốn | Làm |
|---|---|
| Thêm search engine (Serper, SerpAPI…) | 1 file trong `sources/` kế thừa `MeteredSource` (xem `searlo.py`, khoảng 50 dòng), đăng ký trong `run.build()`, thêm biến `*_API_KEY` / `*_MONTHLY_CAP` |
| Đổi actor Apify | Đọc profile: `APIFY_IG_PROFILE_ACTOR`, `APIFY_TIKTOK_PROFILE_ACTOR` (+ `_PRICE_PER_1000`). Tự tìm: `APIFY_*_ACTOR / _INPUT / _PRICE_PER_1000` |
| Thêm keyword lọc | Biến `MATCH_KEYWORDS=UGC,content creator` |
| Nhiều user, đăng nhập, dashboard, lịch sử | Bọc `core/` + `sources/` bằng FastAPI, thêm `store/postgres.py` cùng interface với `MemoryStore`. Lúc đó project theo đúng stack neonatal-care (FastAPI + PostgreSQL + Next.js) |
