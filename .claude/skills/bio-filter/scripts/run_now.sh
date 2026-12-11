#!/usr/bin/env bash
# Trigger the "Bio filter run" workflow, wait for it, print the run report.
# COSTS: ~6 Searlo requests (500/month) + a little Apify within the cycle cap. Ask the user first.
# Usage (from the repo root): bash .claude/skills/bio-filter/scripts/run_now.sh
set -euo pipefail
REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)   # this clone's repo (forks too)
WF=run.yml

active=$(gh run list --repo "$REPO" --workflow "$WF" --limit 5 --json status \
  --jq '[.[] | select(.status != "completed")] | length')
if [ "$active" != "0" ]; then
  echo "Đang có lần chạy khác chưa xong; không kích hoạt thêm. Xem: gh run list --repo $REPO --workflow $WF"
  exit 1
fi

before=$(gh run list --repo "$REPO" --workflow "$WF" --limit 1 --json databaseId --jq '.[0].databaseId // 0')
gh workflow run "$WF" --repo "$REPO"
echo "Đã kích hoạt, chờ GitHub tạo lần chạy..."
id=$before
for _ in $(seq 1 30); do
  sleep 2
  id=$(gh run list --repo "$REPO" --workflow "$WF" --limit 1 --json databaseId --jq '.[0].databaseId // 0')
  [ "$id" != "$before" ] && break
done
if [ "$id" = "$before" ]; then
  echo "Không thấy lần chạy mới sau 60 giây; kiểm tra trên GitHub Actions."
  exit 1
fi

echo "Lần chạy $id: https://github.com/$REPO/actions/runs/$id"
gh run watch "$id" --repo "$REPO" --interval 15 --exit-status >/dev/null || true
conclusion=$(gh run view "$id" --repo "$REPO" --json conclusion --jq .conclusion)
echo "Kết quả: $conclusion"
echo
# The report starts at "## Bio filter"; the log prefixes each line with job, step and timestamp.
gh run view "$id" --repo "$REPO" --log \
  | sed -E 's/^[^\t]*\t[^\t]*\t[0-9TZ:.-]+ ?//' \
  | awk '/^## Bio filter/{on=1} on' || true
if [ "$conclusion" != "success" ]; then
  echo "--- lỗi (cuối log) ---"
  gh run view "$id" --repo "$REPO" --log-failed | tail -30
  exit 1
fi
