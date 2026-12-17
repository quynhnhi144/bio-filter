# Hướng dẫn setup

Làm theo thứ tự. Bước 1–2 là bắt buộc. Bước 3–5 là các nguồn dữ liệu: cần **ít nhất một trong
Searlo (3a), Brave (3b) hoặc Apify (4)**. Bước 5 (Graph API) làm sau cũng được.

> ⚠️ **Không bao giờ** dán API key, token hay file JSON vào chat, issue hay commit. Chỉ đặt
> chúng ở **GitHub Secrets** (bước 6) và file `.env` trên máy (đã nằm trong `.gitignore`).

---

## Bước 1: Tạo repository và đẩy code

**Public hay Private?**
- **Public (khuyên dùng):** GitHub Pages và Actions miễn phí. Code và danh sách từ khoá ai cũng
  xem được, nhưng **key vẫn an toàn** (nằm trong Secrets, không hiện ra), và dữ liệu nằm trong
  Google Sheet riêng của bạn.
- **Private:** Actions vẫn miễn phí (2.000 phút/tháng, quá đủ), nhưng **GitHub Pages cho repo
  private cần gói trả phí**. Thay vào đó bạn bấm nút "Run workflow" trên GitHub (bước 7), hoặc mở
  file `web/index.html` trực tiếp trên máy.

Tạo repo trên GitHub: **New repository** → tên `bio-filter` → **không** tick thêm README /
.gitignore. Sau đó, trong thư mục project:

```bash
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/<owner>/bio-filter.git
git push -u origin main
```

Tab **Actions** sẽ chạy workflow **Tests**. Chạy xanh là code ổn.

---

## Bước 2: Google Sheet + service account (bắt buộc)

Service account là một "tài khoản robot" của Google, được bạn cho quyền sửa đúng một file Sheet.
Tool **không cần** mật khẩu Gmail của bạn.

1. Vào <https://console.cloud.google.com> → tạo project mới, ví dụ `bio-filter`.
2. **APIs & Services → Library** → tìm **Google Sheets API** → **Enable**.
3. **IAM & Admin → Service Accounts → Create service account** → tên `bio-filter` →
   **Done** (không cần gán role).
4. Bấm vào service account vừa tạo → tab **Keys → Add key → Create new key → JSON**. Một file
   `.json` được tải về. Đổi tên thành `service-account.json` và đặt vào thư mục project (để chạy
   trên máy). File này đã được `.gitignore` bỏ qua.
   - Nếu báo *"Service account key creation is disabled"*: tài khoản Google Workspace của công ty
     đang chặn việc tạo key. Nhờ admin mở, hoặc làm bước này bằng Gmail cá nhân.
5. Tạo một Google Sheet mới trong Drive của bạn, ví dụ `UGC Accounts`. Bấm **Share** → dán
   **email của service account** (dạng `bio-filter@<project>.iam.gserviceaccount.com`, có trong
   file JSON ở dòng `client_email`) → quyền **Editor** → bỏ tick "Notify" → **Share**.
6. **SHEET_ID** là đoạn nằm giữa `/d/` và `/edit` trong link Sheet:
   `https://docs.google.com/spreadsheets/d/`**`1AbC...xyz`**`/edit`

Tool tự tạo các tab cần thiết ở lần chạy đầu. Các tab bắt đầu bằng `_` bị ẩn, đừng xoá chúng.
`_seen` chính là "database" chống trùng.

---

## Bước 3: Search engine (nguồn chính)

Mỗi lần chạy, mỗi search engine dùng `QUERIES_PER_RUN × số nền tảng × số trang` lượt
(mặc định 6 × 2 × 1 = **12 lượt**). Tool tự đếm số lượt theo tháng trong tab ẩn `_quota` và
**ngừng gọi khi chạm trần** (`SEARLO_MONTHLY_CAP`, `BRAVE_MONTHLY_CAP`). Bật cả hai thì mỗi lần
chạy dùng cả hai, mỗi bên 12 lượt.

### 3a. Searlo (không cần thẻ, khuyên làm trước)
- **3.000 credit miễn phí, cấp MỘT LẦN** (không phải hằng tháng), hạn dùng 1 năm. 1 lượt tìm =
  1 credit. Lượt lỗi hoặc không có kết quả thì không bị trừ.
- Trần mặc định **500 lượt/tháng** (khoảng 40 lần chạy), nên 3.000 credit dùng được khoảng 6 tháng.
  Hết credit thì có thể mua thêm gói một lần (từ $3,99 cho 5.000 lượt).

1. Đăng ký ở <https://searlo.tech>.
2. Trong dashboard, tạo **API key** (dạng `sk_...`) → copy.
3. Điền vào `.env` dòng `SEARLO_API_KEY=` (hoặc secret `SEARLO_API_KEY` trên GitHub).

### 3b. Brave Search API (cần thẻ)
- Mỗi tháng có **$5 credit** (khoảng 1.000 lượt), quá thì tính **$5 / 1.000 lượt**. Phải **nhập thẻ**
  mới kích hoạt được, kể cả khi chỉ dùng phần credit miễn phí.
- Trần mặc định **900 lượt/tháng** (tính theo tháng dương lịch), thấp hơn 1.000 để chừa khoảng
  đệm. Nếu chu kỳ thanh toán của Brave không bắt đầu từ ngày 1, khoảng đệm này vẫn giữ an toàn
  trong đa số trường hợp, nhưng bạn nên **đặt thêm giới hạn chi tiêu trong dashboard Brave** nếu có.

1. Đăng ký ở <https://api-dashboard.search.brave.com>.
2. **Plans** → chọn gói **Search** → **Subscribe** → nhập thẻ. Đọc điều kiện nhận credit miễn phí
   (có nguồn nói Brave yêu cầu ghi công "Powered by Brave Search").
3. **API Keys → Add API key** → copy, điền vào `BRAVE_API_KEY`.

---

## Bước 4: Apify (nguồn phụ, có giới hạn ngân sách)

1. Đăng ký ở <https://apify.com>, chọn gói **Free**, **không gắn thẻ thanh toán** để hết $5 là
   dừng. Kiểm tra lại trong **Billing**.
2. Ghi lại **ngày đăng ký**: chu kỳ $5 tính từ ngày đó.
3. **Settings → API & Integrations** → copy **Personal API token**, dùng cho `APIFY_TOKEN`.
4. Không cần cấu hình actor: các actor mặc định đã được kiểm tra tên trường và giá thật (06/12/2026).
   Việc chính của Apify là **đọc profile thật** của các username Searlo tìm được (bio đầy đủ, ô
   website → cột Portfolio, email trong bio):
   - Instagram: `apify~instagram-profile-scraper`, $2,60 / 1.000 profile
   - TikTok: `clockworks~tiktok-profile-scraper`, $3,00 / 1.000 profile
   - Với trần $4,50/chu kỳ, mỗi ngày đọc được khoảng 50–55 profile. Account chưa đọc kịp vẫn được
     ghi với dữ liệu từ Searlo.
   - Apify tự tìm theo từ khoá đắt hơn khoảng 2,5 lần nên mặc định tắt (`APIFY_QUERIES_PER_RUN=0`).

Mỗi lần gọi đều có `maxTotalChargeUsd`, nên kể cả khi giá actor thay đổi, Apify cũng tự dừng ở giới hạn.

---

## Bước 5: Instagram Graph API (tuỳ chọn, làm sau cũng được)

Dùng account Creator của bạn để tra **bio và link bio mới nhất** của các account IG
Business/Creator mà tool tìm được. Miễn phí và chính thức. Chưa làm bước này thì tool dùng bio từ
Brave/Apify.

1. **Tài khoản IG chuyên nghiệp + Fanpage:** chuyển IG sang **Tài khoản chuyên nghiệp** (Creator
   hoặc Business), rồi liên kết với một Fanpage (Page **Cài đặt → Tài khoản được liên kết →
   Instagram → Kết nối**).
2. **Tạo app:** <https://developers.facebook.com/apps> → **Tạo ứng dụng** → ở bước *Trường hợp sử
   dụng*, lọc **Khác** → chọn ô **Khác** → loại ứng dụng **Doanh nghiệp (Business)**. Trong app:
   **Thêm sản phẩm → Instagram → Thiết lập**. Mục cần dùng là **API setup with Unified login**
   (đăng nhập bằng Facebook). Không chọn đường "đăng nhập bằng Instagram" vì nó không tra được
   profile người khác. App để chế độ **Phát triển**, không cần App Review.
3. **Lấy IG_USER_ID:** mở **Graph API Explorer** (<https://developers.facebook.com/tools/explorer>)
   → chọn app → **User Token** → thêm quyền `instagram_basic`, `instagram_manage_insights`,
   `pages_show_list`, `pages_read_engagement`, `business_management` → **Generate Access Token**,
   chọn Fanpage và IG → gọi `me/accounts?fields=name,instagram_business_account{id,username}` →
   lấy `instagram_business_account.id` (dạng `1784…`).
   Thiếu `instagram_manage_insights` thì tra cứu báo `(#10) Application does not have permission`.
4. **Token không bao giờ hết hạn (System User):**
   1. <https://business.facebook.com> → tạo **Business portfolio** (miễn phí).
   2. **Cài đặt → Tài khoản:** thêm **Trang** (Fanpage), **Tài khoản Instagram**, và **Ứng dụng**
      (nhập App ID của app ở bước 2).
   3. **Người dùng → Người dùng hệ thống → Thêm**: tên `bio-filter-bot`, vai trò **Quản trị viên**.
   4. Chọn bot → **Chỉ định tài sản**: Fanpage, IG và app, quyền **toàn quyền**.
   5. **Tạo mã mới** → app `bio-filter` → **Thời hạn: Không bao giờ** → tick 5 quyền ở bước 3 →
      **Tạo**. Token này là `IG_GRAPH_TOKEN`.
5. Thử: trong Explorer dán token bot vào ô mã truy cập, gọi
   `<IG_USER_ID>?fields=business_discovery.username(instagram){username,biography,website}`.

**Tool tự kiểm tra token mỗi lần chạy** (`debug_token`). Token hết hạn, bị thu hồi, sắp hết hạn
(≤ 14 ngày) hoặc thiếu quyền → phần **⚠️ Cần xử lý** ở đầu báo cáo lần chạy, kèm cảnh báo vàng
trên trang GitHub Actions. Tool không dừng: Instagram profile khi đó do Apify đọc (trong ngân sách).
Token bot chỉ mất hiệu lực khi bạn xoá bot, gỡ tài sản khỏi bot hoặc xoá app.

---

## Bước 6: Khai báo Secrets và Variables trên GitHub

Repo → **Settings → Secrets and variables → Actions**.

**Tab Secrets** (giá trị bí mật):

| Tên | Giá trị |
|---|---|
| `GOOGLE_SERVICE_ACCOUNT_JSON` | **Toàn bộ nội dung** file `service-account.json` (mở file, copy hết, dán vào) |
| `SHEET_ID` | ID Sheet (bước 2.6) |
| `SEARLO_API_KEY` | (bước 3a), bỏ trống nếu không dùng |
| `BRAVE_API_KEY` | (bước 3b), bỏ trống nếu không dùng |
| `APIFY_TOKEN` | (bước 4), bỏ trống nếu không dùng |
| `IG_GRAPH_TOKEN` | (bước 5), tuỳ chọn |
| `IG_USER_ID` | (bước 5), tuỳ chọn |

**Tab Variables** (tuỳ chọn; không đặt thì dùng giá trị mặc định). Khi Sheet đã có tab **Settings**,
các ô trong tab đó được ưu tiên cho `MATCH_KEYWORDS`, `GENDER_FILTER`, `LOCALE_FILTER`, `EXCLUDE_AGENCIES`,
`TARGET_COUNTRIES` (cột Enabled), `QUERIES_PER_RUN` (Keywords per run) và `PLATFORMS`; Variables
chỉ còn cần cho trần chi phí/lượt và cấu hình actor:

| Tên | Mặc định | Ý nghĩa |
|---|---|---|
| `MATCH_KEYWORDS` | `UGC` | Keyword để lọc, nhiều keyword cách nhau bằng dấu phẩy |
| `GENDER_FILTER` | `off` | Giới tính luôn được đoán và ghi vào cột Gender. `off` = giữ cả nam lẫn nữ · `not_male` = bỏ account đoán chắc là Nam · `female` = chỉ giữ Nữ · `not_female` = bỏ account đoán chắc là Nữ · `male` = chỉ giữ Nam |
| `LOCALE_FILTER` | `on` | `on` = bỏ account đoán chắc là ở nước khác / viết bio bằng ngôn ngữ khác; account không rõ vẫn giữ (ghi NA) · `off` = không lọc, chỉ ghi cột |
| `EXCLUDE_AGENCIES` | `on` | `on` = bỏ account của agency / nền tảng creator (xem docs/architecture.md) · `off` = giữ |
| `TARGET_COUNTRIES` | `DE,NL,SE,FI,ES,DK,CH,FR,CZ,AU` | Các nước mục tiêu (mã 2 chữ). Ngôn ngữ mục tiêu suy ra từ đây: Đức, Hà Lan, Thuỵ Điển, Phần Lan, Tây Ban Nha, Đan Mạch, Pháp, Séc (Úc: nhận qua dấu hiệu quốc gia, không qua ngôn ngữ) |
| `QUERIES_PER_RUN` | `6` | Số từ khoá tìm kiếm mỗi lần chạy |
| `PLATFORMS` | `instagram,tiktok` | Nền tảng |
| `SEARLO_MONTHLY_CAP` | `500` | Trần lượt Searlo mỗi tháng |
| `BRAVE_MONTHLY_CAP` | `900` | Trần lượt Brave mỗi tháng |
| `SEARLO_PAGES` / `BRAVE_PAGES` | `1` | Số trang kết quả mỗi từ khoá (Searlo 10 kết quả/trang, Brave 20). Tăng thì tốn lượt gấp bội |
| `APIFY_CYCLE_CAP_USD` | `4.5` | Trần chi Apify cho cả chu kỳ |
| `APIFY_QUERIES_PER_RUN` | `0` | Số từ khoá Apify tự tìm mỗi lần (đắt hơn ~2,5 lần; `0` = chỉ dùng khi Searlo/Brave hết lượt) |
| `APIFY_IG_ACTOR` / `APIFY_IG_INPUT` / `APIFY_IG_PRICE_PER_1000` | xem `.env.example` | Cấu hình actor IG (bước 4) |
| `APIFY_TIKTOK_ACTOR` / `APIFY_TIKTOK_INPUT` / `APIFY_TIKTOK_PRICE_PER_1000` | xem `.env.example` | Cấu hình actor TikTok |
| `TIMEZONE` | `Asia/Ho_Chi_Minh` | Múi giờ dùng để đặt tên tab theo ngày |

**Từ khoá tìm kiếm** lấy từ cột Search keywords của các nước đang bật trong tab Settings; nếu tab
không có từ khoá nào thì dùng `config/search_queries.txt`.

---

## Bước 7: Trang web có nút bấm

1. Repo → **Settings → Pages → Source: GitHub Actions**.
2. Vào **Actions → Deploy web page → Run workflow** (hoặc push thay đổi bất kỳ trong `web/`).
   Trang sẽ có ở `https://<owner>.github.io/bio-filter/`.
3. Tạo token cho nút bấm: avatar → **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token**
   - Repository access: **Only select repositories → bio-filter**
   - Permissions → Repository permissions → **Actions: Read and write**
   - Đặt ngày hết hạn (ví dụ 90 ngày)
4. Mở trang → **Cài đặt** → điền owner, repo, token, link Sheet → **Lưu**.
5. Bấm **▶ Chạy hôm nay**.

Không muốn dùng trang web? Vào **Actions → Bio filter run → Run workflow** cũng có tác dụng
giống hệt. Muốn tool tự chạy mỗi sáng thì bỏ comment phần `schedule` trong
`.github/workflows/run.yml`.

---

## Bước 8: Chạy trên máy (để thử, tuỳ chọn)

```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env        # rồi điền các giá trị vào .env
python -m biofilter.run --dry-run   # dữ liệu giả, không cần key
python -m biofilter.run             # chạy thật, ghi vào Sheet
```

---

## Kiểm tra sau lần chạy thật đầu tiên
- [ ] Sheet có tab của hôm nay, với các cột Account Name, Username, Platform, Link Account, Bio,
      Search Keyword, Gender, Email, Portfolio (link on Bio), Country, Status (ô trống ghi NA,
      mọi nội dung bằng tiếng Anh)
- [ ] Tab ẩn `_usage` có dòng chi phí Apify khớp với **Billing** trên Apify (Apify có thể báo
      chậm vài phút)
- [ ] Chạy lần hai trong cùng ngày: không có account nào bị lặp lại
- [ ] Trang tóm tắt lần chạy (bấm vào lần chạy trong tab Actions) không có ghi chú lỗi

## Gặp lỗi?
| Triệu chứng | Nguyên nhân thường gặp |
|---|---|
| `Thiếu SHEET_ID hoặc service account` | Chưa đặt secret, hoặc dán thiếu nội dung JSON |
| `PERMISSION_DENIED` / `403` từ Google | Chưa share Sheet cho email service account với quyền Editor |
| `brave lỗi ... 401/422` | Sai key, hoặc gói Brave hết lượt |
| `searlo lỗi ... 401` | Sai `SEARLO_API_KEY` |
| `searlo: dừng sớm, hết credit Searlo` | Đã dùng hết 3.000 credit, mua thêm gói hoặc chỉ dùng Brave/Apify |
| `brave: đã dùng hết 900 lượt của tháng …` | Chạm trần tháng, đây là hành vi đúng. Tháng sau tự chạy lại |
| `Apify bỏ qua: đã dùng $4.50/$4.50` | Hết ngân sách chu kỳ, đây là hành vi đúng |
| Apify có kết quả = 0 | Tên trường input của actor không khớp, xem lại bước 4.4 |
| ⚠️ `token Graph API …` ở đầu báo cáo | Token hết hạn, bị thu hồi hoặc thiếu quyền: tạo token bot mới (bước 5.4), cập nhật `.env` và secret `IG_GRAPH_TOKEN` |
| Nút trên web báo `GitHub trả về 404` | Sai owner/repo, hoặc token chưa có quyền Actions cho repo này |
