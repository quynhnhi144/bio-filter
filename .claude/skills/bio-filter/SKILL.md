---
name: bio-filter
description: >
  Cài đặt, vận hành và phát triển tool Bio Filter (repo bio-filter): tìm account Instagram/TikTok
  có "UGC", ghi vào Google Sheet theo ngày, chạy bằng GitHub Actions, trigger link và menu Apps
  Script, tab Settings chọn nước/ngôn ngữ. Dùng skill này mỗi khi người dùng muốn chạy tool
  ("chạy tool", "lọc account hôm nay", "run bio filter"), xem chi phí hay lượt còn lại (Searlo,
  Apify, "tháng này tốn bao nhiêu"), điền ô NA / backfill, bật tắt nước hoặc ngôn ngữ, kiểm tra hay
  tạo lại token Graph API, cài bản riêng cho người mới (Google Sheet, service account, secrets,
  Apps Script), hoặc sửa code của tool (thêm nước, cột, nguồn tìm kiếm, từ giới tính), kể cả khi
  họ không nhắc tên skill.
---

# Bio Filter

Tool chạy trên GitHub Actions (`.github/workflows/run.yml`), không dùng AI khi chạy: tìm username
(Searlo → Brave → Apify), đọc profile thật (Graph API miễn phí, Apify có trần), lọc theo keyword,
nước/ngôn ngữ (tab Settings), đoán giới tính, ghi tab `dd-mm-yyyy` trong Google Sheet.

Luật cốt lõi nằm trong `CLAUDE.md` ở gốc repo (bí mật, tiền, push, Sheet tiếng Anh). Đọc nó nếu
chưa có trong ngữ cảnh.

## Chọn phần cần đọc
| Người dùng muốn | Đọc |
|---|---|
| Có bản tool riêng: Sheet, key, secrets, Apps Script, Graph API | [setup.md](setup.md) |
| Chạy tool, xem chi phí/lượt, backfill, bật tắt nước, token lỗi, Sheet trông lạ | [operate.md](operate.md) |
| Sửa code: thêm tính năng, cột, nguồn, từ vựng; sửa lỗi; sinh lại danh mục nước | [develop.md](develop.md) |

Câu hỏi ngắn kiểu "tool hoạt động thế nào" thì trả lời từ README.md và `docs/`, không cần đọc hết.

## Script có sẵn (chạy từ gốc repo, bằng `.venv/bin/python`)
Không script nào in bí mật. Script chỉ đọc, trừ khi ghi rõ.

| Script | Làm gì | Tốn gì |
|---|---|---|
| `scripts/check_setup.py` | Kiểm tra từng phần cài đặt: `.env`, Sheet, tab Settings, Apify, Graph token, GitHub Secrets | Không |
| `scripts/status.py` | Lượt Searlo/Brave tháng này, chi phí Apify chu kỳ này, 5 lần chạy gần nhất, nước đang bật, token | Không |
| `scripts/settings.py show` · `enable IT PL` · `disable AU` | Xem / tick ô Enabled trong tab Settings (**ghi vào Sheet**) | Không |
| `scripts/run_now.sh` | Kích hoạt workflow, chờ xong, in báo cáo | ~6 lượt Searlo + Apify trong trần |

(Đường dẫn `scripts/` là tương đối với thư mục skill này: `.claude/skills/bio-filter/scripts/`.)

## Cách làm việc với người dùng
- Người dùng nói tiếng Việt và thường không phải lập trình viên: trả lời tiếng Việt, ngắn, có
  bước cụ thể; nói rõ cái gì tốn tiền/lượt trước khi làm.
- Việc tốn tiền hoặc ghi ra bên ngoài (chạy workflow, backfill Apify, push) thì hỏi trước, kèm ước
  tính. Việc chỉ đọc (status, check_setup) thì cứ làm.
- Kết thúc bằng kết quả kiểm chứng được (con số, link Sheet), không bằng "chắc là xong".
