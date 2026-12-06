# Phương án tương lai: Trigger link bằng Cloudflare Worker

> Trạng thái: **chưa làm**. Hiện tại dùng [Google Apps Script](share.md). Ghi lại để chuyển sang
> khi cần.

## Khi nào nên chuyển
- Muốn link gọn và có thương hiệu (`run.bio-filter.workers.dev` hoặc tên miền riêng) thay vì
  `script.google.com/macros/s/…`.
- Muốn trang chạy tool đẹp hơn, có trạng thái tự cập nhật, hoặc mỗi người bạn có link/mã riêng
  (biết ai đã bấm, khoá riêng từng người).
- Muốn tách hẳn khỏi tài khoản Google đang giữ Sheet, hoặc nhiều người cần quyền Editor trên Sheet
  (với Apps Script, Editor đọc được GitHub token).

## So sánh
| | Apps Script (hiện tại) | Cloudflare Worker |
|---|---|---|
| Chi phí | Miễn phí | Miễn phí (100.000 request/ngày) |
| Tài khoản thêm | Không | Tài khoản Cloudflare |
| Link | `script.google.com/macros/s/…/exec?key=…` | `…workers.dev/?key=…` hoặc tên miền riêng |
| Nút trong Sheet | Có (menu ▶ Bio Filter) | Không |
| Nơi giữ token | Script properties (Editor của Sheet đọc được) | Worker secret (chỉ chủ tài khoản Cloudflare) |
| Mã riêng từng người, thống kê | Tự viết thêm | Dễ: lưu Workers KV |
| Triển khai | Dán code trong trình duyệt | `npx wrangler deploy` |

## Thiết kế (giữ đúng logic của Apps Script)
```
GET /?key=…          → kiểm tra key (hoặc key riêng từng người trong KV)
                     → GET  /repos/{repo}/actions/workflows/run.yml/runs?per_page=20
                        · có run chưa completed     → "Tool đang chạy"
                        · run gần nhất < COOLDOWN   → "Vừa chạy xong, thử lại sau N phút"
                        · số run hôm nay ≥ MAX/ngày → "Đã đủ lượt hôm nay"
                     → POST /repos/{repo}/actions/workflows/run.yml/dispatches {"ref":"main"}
                     → trang HTML "Đã bắt đầu" + link Google Sheet
GET /status?key=…    → 6 lần chạy gần nhất
```
- **Secrets** (`wrangler secret put`): `GITHUB_TOKEN` (fine-grained, chỉ repo `bio-filter`, Actions:
  Read and write), `LINK_KEY`.
- **Vars** (`wrangler.toml`): `GITHUB_REPO`, `SHEET_URL`, `COOLDOWN_MINUTES=60`, `MAX_RUNS_PER_DAY=5`,
  `TIMEZONE=Asia/Ho_Chi_Minh`.
- Request tới GitHub phải có header `User-Agent` (GitHub từ chối request không có header này).
- Có thể dùng chung token với Apps Script, nhưng nên tạo token riêng để thu hồi độc lập.

## Phác thảo code (`worker/src/index.js`)
```js
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.searchParams.get("key") !== env.LINK_KEY) return page("Link không hợp lệ", "", env, false);

    const gh = (path, init = {}) => fetch(`https://api.github.com/repos/${env.GITHUB_REPO}${path}`, {
      ...init,
      headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json",
                 "User-Agent": "bio-filter-worker", ...(init.headers || {}) },
    });
    const runs = (await (await gh("/actions/workflows/run.yml/runs?per_page=20")).json()).workflow_runs || [];
    if (url.pathname === "/status") return page("Các lần chạy gần đây", listRuns(runs, env), env, true);

    // same checks as apps-script/Code.gs: active run → cooldown → daily cap
    // ...
    const resp = await gh("/actions/workflows/run.yml/dispatches",
      { method: "POST", body: JSON.stringify({ ref: "main" }), headers: { "Content-Type": "application/json" } });
    return resp.status === 204
      ? page("Đã bắt đầu lọc account ✅", "Kết quả có trong Sheet sau khoảng 3–5 phút.", env, true)
      : page("Không chạy được", `GitHub trả lỗi HTTP ${resp.status}`, env, false);
  },
};
```
Logic kiểm tra (đang chạy, chờ, giới hạn ngày) chép từ `startRun_()` trong
[`apps-script/Code.gs`](../apps-script/Code.gs). Chú ý đếm "hôm nay" theo `TIMEZONE`, không theo UTC.

## Các bước khi làm
1. Tạo tài khoản <https://dash.cloudflare.com> (miễn phí, không cần thẻ).
2. `npm create cloudflare@latest worker` → chọn "Hello World Worker".
3. Viết `src/index.js` theo thiết kế trên, đặt vars trong `wrangler.toml`.
4. `npx wrangler secret put GITHUB_TOKEN` và `npx wrangler secret put LINK_KEY`.
5. `npx wrangler deploy` → nhận link `https://bio-filter.<tên>.workers.dev`.
6. Gửi link mới cho bạn bè. Khi đã chạy ổn, lưu trữ (Archive) bản triển khai Apps Script.
