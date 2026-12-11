# Cài bản Bio Filter riêng

Dẫn người dùng đi **từng bước, kiểm tra ngay sau mỗi bước** bằng
`.venv/bin/python .claude/skills/bio-filter/scripts/check_setup.py` (chỉ đọc, không in bí mật).
Hướng dẫn chi tiết từng màn hình: `docs/setup.md` (bước 1–8) và `docs/share.md` (Apps Script).
Ở đây là thứ tự, cách kiểm tra và các bẫy đã gặp thật.

Người dùng tự dán key vào `.env` trong editor; nhắc họ **không dán key vào chat**. Nếu họ lỡ dán,
khuyên tạo key mới.

## 0. Máy
```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # Python ≥ 3.11
cp .env.example .env
.venv/bin/pytest -q && .venv/bin/python -m biofilter.run --dry-run   # dữ liệu giả, không cần key
```
Cần `gh` (GitHub CLI) đã `gh auth login` để đặt secrets và kích hoạt workflow.

## 1. Repo trên GitHub
Fork hoặc tạo repo mới rồi push (docs/setup.md bước 1). Public để có GitHub Pages miễn phí; key vẫn
an toàn trong Secrets.

## 2. Google Sheet + service account (bắt buộc)
docs/setup.md bước 2. Kiểm tra: `check_setup.py` mở được Sheet và in email service account.
Bẫy:
- Quên share Sheet cho email service account (quyền **Editor**) → 403 / PERMISSION_DENIED.
- Workspace công ty chặn tạo key → dùng Gmail cá nhân.
- `.env`: `SHEET_ID=` (đoạn giữa `/d/` và `/edit`), `GOOGLE_SERVICE_ACCOUNT_FILE=` đường dẫn file JSON.

Tab **Settings** (danh mục 245 nước, tick nước mục tiêu) được tạo ở lần chạy đầu; muốn tạo ngay:
`.venv/bin/python .claude/skills/bio-filter/scripts/settings.py init`.

## 3. Nguồn tìm username: Searlo (khuyên dùng), Brave (dự phòng)
- Searlo: 3.000 credit miễn phí một lần, không cần thẻ; tool tự giới hạn 500 lượt/tháng.
- Brave: cần thẻ, $5 credit/tháng; tool giới hạn 900 lượt/tháng.
Điền `SEARLO_API_KEY` / `BRAVE_API_KEY` vào `.env`. Không cần chạy thử tìm kiếm (tốn lượt); lần chạy
thật đầu tiên sẽ cho biết.

## 4. Apify (đọc profile thật; dự phòng tìm kiếm)
Tài khoản miễn phí, **không cần thẻ** → Apify tự dừng ở $5/tháng; tool đặt trần $4,50/chu kỳ
(`APIFY_CYCLE_CAP_USD`). `APIFY_TOKEN` ở Apify Console → Settings → API & Integrations.
Kiểm tra: `check_setup.py` đọc được mức dùng chu kỳ (gọi API miễn phí).

## 5. Instagram Graph API
Miễn phí, đọc bio/link/email của account IG Business/Creator. docs/setup.md bước 5. Bẫy đã gặp:
1. IG dùng để tra phải là **tài khoản chuyên nghiệp** (Creator hoặc Business) và **liên kết với
   một Fanpage** (Page → Cài đặt → Tài khoản được liên kết → Instagram). Khuyên dùng FB/IG phụ.
2. Tạo app: Trường hợp sử dụng → lọc **Khác** → ô **Khác** → loại **Doanh nghiệp (Business)**.
   **Không** chọn "Quản lý thông điệp và nội dung trên Instagram" (đường đăng nhập Instagram không
   có business_discovery). Thêm sản phẩm Instagram → **API setup with Unified login** (= Facebook
   login). App để chế độ **Phát triển**, không cần App Review.
3. IG_USER_ID: Graph API Explorer → User Token, quyền `instagram_basic`,
   `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`, `business_management`
   → `me/accounts?fields=name,instagram_business_account{id,username}` → id dạng `1784…`.
   Thiếu `instagram_manage_insights` → lỗi `(#10) Application does not have permission`.
4. **Token không hết hạn (System User):** business.facebook.com → tạo Business portfolio → Cài
   đặt → Tài khoản: thêm Trang, Tài khoản Instagram, Ứng dụng (App ID) → Người dùng → Người dùng
   hệ thống → Thêm (`bio-filter-bot`, Quản trị viên) → Chỉ định tài sản (Trang, IG, App: toàn
   quyền) → Tạo mã: app, **Thời hạn: Không bao giờ**, tick 5 quyền ở trên.
   Token 60 ngày từ Explorer chỉ dùng để thử; Facebook không cho tự gia hạn token cá nhân.
5. `.env`: `IG_GRAPH_TOKEN=`, `IG_USER_ID=`. Kiểm tra: `check_setup.py` (debug_token, phải thấy
   `SYSTEM_USER`, không hết hạn, đủ quyền).

## 6. GitHub Secrets (đọc thẳng từ `.env`, không in giá trị)
```bash
for k in SHEET_ID SEARLO_API_KEY BRAVE_API_KEY APIFY_TOKEN IG_GRAPH_TOKEN IG_USER_ID; do
  v=$(grep -m1 "^$k=" .env | cut -d= -f2- | tr -d '\r\n'); [ -n "$v" ] && printf %s "$v" | gh secret set "$k" && echo "$k ok"
done
gh secret set GOOGLE_SERVICE_ACCOUNT_JSON < "$(grep -m1 '^GOOGLE_SERVICE_ACCOUNT_FILE=' .env | cut -d= -f2-)"
```
Kiểm tra: `check_setup.py` liệt kê secret nào có / thiếu. Nước, ngôn ngữ, keyword, bộ lọc chỉnh trong
tab Settings; GitHub Variables chỉ cần cho trần chi phí/lượt nếu muốn khác mặc định.

## 7. Trigger link + menu trong Sheet (Apps Script)
Theo `docs/share.md` bước 1–5. Bẫy:
- GitHub token cho script: fine-grained, **chỉ repo bio-filter**, **Actions: Read and write**.
- Lần đầu triển khai, Google cảnh báo "ứng dụng chưa xác minh" → Nâng cao → Đi tới… → Cho phép
  (script của chính họ; `@OnlyCurrentDoc` giới hạn quyền vào đúng file này).
- Triển khai: Thực thi dưới dạng **Tôi**, Quyền truy cập **Bất kỳ ai**. Link = URL `/exec` +
  `?key=<LINK_KEY>`.
- Chia sẻ Sheet cho bạn bè quyền **Viewer**; Editor đọc được GitHub token trong Script properties
  (chỉ cấp Editor cho người tin tưởng).
- Không thấy menu: tải lại trang; Viewer không bao giờ thấy menu.

## 8. Chạy thật lần đầu
Hỏi người dùng trước (tốn ~6 lượt Searlo). Chạy `bash .claude/skills/bio-filter/scripts/run_now.sh`
hoặc menu **🚀 Bio Filter → ▶️ Chạy hôm nay**. Kiểm tra theo "Kiểm tra sau lần chạy thật đầu tiên"
trong docs/setup.md.
