# Chia sẻ tool cho bạn bè: Trigger link (Google Apps Script)

Bạn bè bấm một link là tool chạy, kết quả hiện trong Google Sheet sau khoảng 3–5 phút. Họ không
cần tài khoản GitHub hay biết gì về code.

```
Bạn bè bấm link ──► Apps Script (gắn trong Google Sheet, giữ GitHub token) ──► GitHub Actions chạy tool ──► Sheet
                    kiểm tra: mã link · đang chạy? · chờ 60 phút · tối đa 5 lần/ngày
```

GitHub token nằm trong **Script properties**, chỉ script đọc được. Trình duyệt của bạn bè không
bao giờ nhìn thấy token.

---

## Bước 1: Tạo GitHub token riêng cho script (quyền tối thiểu)
1. Mở <https://github.com/settings/personal-access-tokens/new>.
2. **Token name**: `bio-filter-apps-script`. **Expiration**: tối đa 1 năm (ghi lịch nhắc gia hạn).
3. **Repository access → Only select repositories →** chọn `bio-filter`.
4. **Permissions → Repository permissions → Actions: Read and write**. Mục "Metadata: Read" tự
   bật theo, không chọn thêm quyền nào khác.
5. **Generate token**, copy lại (dạng `github_pat_...`). Token chỉ hiện một lần.

## Bước 2: Dán code vào Sheet
1. Mở Google Sheet kết quả → **Tiện ích mở rộng → Apps Script**.
2. Xoá nội dung có sẵn trong `Code.gs`, dán toàn bộ file [`apps-script/Code.gs`](../apps-script/Code.gs)
   của repo vào, rồi bấm 💾 **Lưu**.
3. **Cài đặt dự án** (bánh răng ⚙️ bên trái) → kéo xuống **Thuộc tính tập lệnh (Script properties)**
   → **Thêm thuộc tính**:

   | Thuộc tính | Giá trị |
   |---|---|
   | `GITHUB_TOKEN` | token ở bước 1 |
   | `GITHUB_REPO` | `quynhnhi144/bio-filter` |
   | `LINK_KEY` | một chuỗi ngẫu nhiên dài, ví dụ tạo ở <https://www.random.org/strings/> (20 ký tự) |
   | `COOLDOWN_MINUTES` | `60` (tuỳ chọn) |
   | `MAX_RUNS_PER_DAY` | `5` (tuỳ chọn) |

   Bấm **Lưu thuộc tính tập lệnh**.

## Bước 3: Triển khai thành link
1. **Triển khai (Deploy) → Tùy chọn triển khai mới (New deployment)** → bánh răng → **Ứng dụng web**.
2. **Thực thi dưới dạng (Execute as): Tôi (Me)**. **Ai có quyền truy cập: Bất kỳ ai (Anyone)**.
3. **Triển khai**. Lần đầu Google sẽ hỏi cấp quyền: chọn tài khoản → **Nâng cao → Đi tới … (không an
   toàn)** → **Cho phép**. Cảnh báo này xuất hiện vì script do chính bạn viết, chưa qua Google duyệt.
4. Copy **URL ứng dụng web**, dạng `https://script.google.com/macros/s/AKfy…/exec`.

**Link gửi cho bạn bè** = URL đó + `?key=` + `LINK_KEY`:
```
https://script.google.com/macros/s/AKfy…/exec?key=<LINK_KEY>
```
Thêm `&status=1` vào cuối để xem các lần chạy gần đây mà không chạy tool.

## Bước 4: Chia sẻ Sheet
**Chia sẻ** Sheet cho email của bạn bè với quyền **Người xem (Viewer)**.

> ⚠️ **Đừng cấp quyền Chỉnh sửa (Editor)** cho người bạn không tin tưởng hoàn toàn: người có quyền
> chỉnh sửa Sheet mở được Apps Script và **đọc được GitHub token** trong Script properties. Người xem
> chỉ đọc kết quả và dùng trigger link. Menu **🚀 Bio Filter** trong Sheet chỉ hiện với chủ Sheet và
> người có quyền chỉnh sửa.

## Bước 5: Thử
Mở link trên trình duyệt ẩn danh:
- Trang hiện **"Đã bắt đầu lọc account ✅"** → mở tab **Actions** trên GitHub, sẽ thấy lần chạy mới.
- Bấm lại ngay → trang báo **"Tool đang chạy"** hoặc **"Vừa chạy xong"**: phần chống lạm dụng hoạt động.

---

## Duyệt account: cột Status và tab "Approved UGC Users"
- Mỗi tab ngày có cột **Status** (cột cuối), mặc định `New`, chọn bằng danh sách
  **New / Discussing / Approved**. *Discussing* = đang trao đổi với account đó.
- Đổi sang **Approved** → account được chép ngay sang tab **Approved UGC Users** (tab đầu tiên,
  tự tạo lần đầu), cùng các cột, thêm **Approved At** (ngày giờ duyệt) và **From Tab** (tab gốc). Không bao giờ chép trùng.
- Đổi từ Approved sang **New** hoặc **Discussing** → account được gỡ khỏi tab Approved.
- Menu **🚀 Bio Filter → Đồng bộ lại tab Approved**: quét lại mọi tab ngày, dùng khi tab Approved bị
  sửa tay hoặc có account được duyệt trước khi cài script.
- Chỉ chủ Sheet và người có quyền Chỉnh sửa mới đổi được Status. Người xem chỉ đọc.
- Cập nhật code: dán `Code.gs` mới vào Apps Script rồi **Lưu** là đủ. Phần duyệt và menu dùng ngay
  bản đã lưu, **không cần triển khai lại** (chỉ trigger link mới cần triển khai lại khi đổi `doGet`).

## Tab Settings: chọn nước, ngôn ngữ, từ khoá (không cần code)
Tab **Settings** quyết định tool tìm gì, giữ ai. Sửa xong là có hiệu lực từ lần chạy sau.
- **Chọn nước:** tick ô **Enabled**. Dòng được tick chuyển xanh lá. Tool tự dùng ngôn ngữ, tên nước,
  thành phố, đầu số, tên miền và **Search keywords** của nước đó.
- **Sửa danh mục:** mọi ô sửa được, danh sách cách nhau bằng dấu phẩy. Ví dụ thêm "Bergamo" vào Cities
  của Italy, hay thêm từ khoá "UGC creator Milano".
- **Cài đặt chung** (ô vàng phía trên): Match keywords, Platforms, Keywords per run (1–10),
  Gender filter (off · not_male · female · not_female · male), Locale filter, Exclude agencies
  (on = bỏ account của agency/nền tảng creator).
- Điền sai (ngôn ngữ không có, Code trống…) → tool bỏ qua ô đó, dùng mặc định và báo ⚠️ trong báo cáo.
- Không có ở đây: token, trần chi phí Apify/Searlo. Tab Settings không thể làm tool tốn hơn.
- Người có quyền **Editor** sửa được tab này (và cũng đọc được GitHub token trong Apps Script, xem
  bước 4).

## Chỉnh sửa Sheet: được và không được
Tool và Apps Script tìm cột **theo tên**, không theo vị trí.

| Được làm thoải mái | Không nên làm |
|---|---|
| Kéo đổi thứ tự cột, thêm cột riêng (Notes, Giá…) ở bất kỳ đâu | **Đổi tên** các cột tool tạo (Status, Link Account, Email…) |
| Sửa nội dung ô, đổi Status, xoá dòng | **Đổi tên tab ngày** (`dd-mm-yyyy`) |
| Tô màu, đổi cỡ chữ, độ rộng cột, bộ lọc, sắp xếp | Sửa hoặc xoá các **tab ẩn** `_seen`, `_keywords`, `_usage`, `_quota` · đổi tên tab **Settings** hay các tiêu đề cột của nó |
| Đổi thứ tự tab | |

- Lỡ xoá hay đổi tên một cột của tool: lần chạy sau tool **thêm lại cột đó ở cuối** (trống cho
  các dòng cũ), không ghi đè cột hay tiêu đề của bạn.
- Cột riêng của bạn để trống ở các dòng tool thêm mới, và không được chép sang tab Approved nếu
  tab Approved không có cột cùng tên.

## Bảo vệ chi phí
| Lớp | Tác dụng |
|---|---|
| `LINK_KEY` | Chỉ người có link đầy đủ mới chạy được. Lộ link → đổi `LINK_KEY`, link cũ hết hiệu lực ngay |
| Đang chạy → không chạy thêm | Bấm nhiều lần không tạo nhiều lần chạy |
| Chờ `COOLDOWN_MINUTES` (60 phút) | Mỗi lần chạy tốn khoảng 6 lượt Searlo |
| `MAX_RUNS_PER_DAY` (5) | Tối đa khoảng 30 lượt Searlo/ngày |
| Trong tool | Searlo ≤ 500 lượt/tháng · Apify ≤ $4,50/chu kỳ · không bao giờ 2 lần chạy cùng lúc |

## Khi cần thay đổi
| Muốn | Làm |
|---|---|
| Đổi link (bị lộ) | Đổi `LINK_KEY` trong Script properties. Không cần triển khai lại |
| Đổi giới hạn | Sửa `COOLDOWN_MINUTES` / `MAX_RUNS_PER_DAY`. Không cần triển khai lại |
| Token hết hạn (trang báo "token hết hạn hoặc sai") | Làm lại bước 1, thay `GITHUB_TOKEN` |
| Sửa code trong `Code.gs` | **Triển khai → Quản lý triển khai → ✏️ → Phiên bản: Phiên bản mới → Triển khai**. Link giữ nguyên |
| Tắt hẳn link | **Triển khai → Quản lý triển khai → Lưu trữ (Archive)** |

## Gặp lỗi?
| Trang báo | Cách xử lý |
|---|---|
| Link không hợp lệ | Link thiếu `?key=…` hoặc `LINK_KEY` đã đổi |
| GitHub token không có quyền Actions | Token phải chọn đúng repo `bio-filter` và quyền **Actions: Read and write** |
| Thiếu GITHUB_TOKEN hoặc GITHUB_REPO | Kiểm tra tên thuộc tính ở bước 2, phân biệt hoa thường |
| Trang trắng hoặc yêu cầu đăng nhập Google | Bước 3: "Ai có quyền truy cập" phải là **Bất kỳ ai** |

---

Phương án sau này: [Cloudflare Worker](future-cloudflare-worker.md) (link gọn hơn, không phụ thuộc
Google Sheet).
