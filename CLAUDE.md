# Bio Filter: luật cho Claude khi làm việc trong repo này

Tool tìm account Instagram/TikTok có "UGC" và ghi vào Google Sheet (xem README.md). Skill
`.claude/skills/bio-filter/` có quy trình chi tiết cho cài đặt, vận hành và phát triển.

## Luật không được vi phạm
- **Bí mật:** không in, dán hay commit token/key (Searlo, Apify, IG Graph, GitHub PAT,
  service-account JSON). Chỉ đọc từ `.env` hoặc GitHub Secrets; đưa secret lên GitHub bằng
  `gh secret set NAME` đọc thẳng từ `.env`. `.env` và `docs/service-account.json` không bao giờ commit.
- **Tiền và lượt:** mỗi lần chạy tool tốn khoảng 6/500 lượt Searlo; Apify có trần $4,50/chu kỳ.
  Việc tốn tiền (backfill bằng Apify, chạy thêm) phải báo ước tính và hỏi trước, luôn đặt trần
  (`--max-usd`). Không chạy tìm kiếm thật hay kích hoạt workflow chỉ để "kiểm tra", trừ khi được bảo.
- **Commit / push / kích hoạt workflow:** chỉ khi người dùng yêu cầu rõ. Push bằng
  `git -c credential.helper= -c credential.helper='!gh auth git-credential' push origin main`
  (không đổi git config toàn cục).
- **Google Sheet:** mọi nội dung tool ghi vào Sheet bằng **tiếng Anh**. Cột được tìm **theo tên**,
  không theo vị trí. Không sửa các tab ẩn `_seen`, `_keywords`, `_usage`, `_quota`. Trước khi ghi đè
  dữ liệu người dùng có thể đã sửa (tab Settings, tab ngày), đọc và so sánh trước.
- **Test:** `.venv/bin/pytest -q` phải qua trước khi commit; tính năng mới có test. `biofilter/core/`
  là code thuần (không I/O), I/O nằm ở `sources/`, `enrich/`, `store/`.

## Giao tiếp
- Trả lời người dùng bằng tiếng Việt, ngắn gọn; giải thích thuật ngữ khi cần (người dùng không
  phải lập trình viên).
- Báo kết quả trung thực: test hỏng thì nói, bước nào bỏ qua thì nói.
- Đổi `apps-script/Code.gs` thì nhắc người dùng dán lại vào Apps Script (chỉ `doGet` mới cần
  triển khai lại).
