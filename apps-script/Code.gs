/** @OnlyCurrentDoc  (ask Google for access to this Sheet only, not every file in Drive) */

/**
 * Bio Filter — trigger link + Sheet menu (Google Apps Script, bound to the results Sheet).
 *
 * Friends open   https://script.google.com/macros/s/<id>/exec?key=<LINK_KEY>
 * → this script (running as the Sheet owner) starts the GitHub Actions run with a token
 *   only it can read. The token never reaches the browser.
 *
 * Script properties (Project Settings → Script properties):
 *   GITHUB_TOKEN      fine-grained PAT: only repo bio-filter, Actions = Read and write
 *   GITHUB_REPO       quynhnhi144/bio-filter
 *   LINK_KEY          a long random string; part of the link you hand out
 *   COOLDOWN_MINUTES  60   (optional) no new run within this many minutes of the last one
 *   MAX_RUNS_PER_DAY  5    (optional) per calendar day, Vietnam time
 *
 * Setup guide: docs/share.md
 */

var WORKFLOW = 'run.yml';
var BRANCH = 'main';
var TIMEZONE = 'Asia/Ho_Chi_Minh';

// --- entry points -------------------------------------------------------------------

/** The trigger link. ?key=… required; &status=1 only shows recent runs. */
function doGet(e) {
  var p = (e && e.parameter) || {};
  var key = prop_('LINK_KEY');
  if (!key || p.key !== key) {
    return page_('Link không hợp lệ', 'Link thiếu hoặc sai mã. Hãy hỏi lại người đã gửi link cho bạn.', false);
  }
  if (p.status) {
    return page_('Các lần chạy gần đây', statusText_(), true);
  }
  var result = startRun_();
  return page_(result.title, result.message, true);
}

/** Menu for the Sheet owner/editors. (Viewers never see it: simple triggers don't run read-only.) */
function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('▶ Bio Filter')
    .addItem('Chạy hôm nay', 'runFromMenu')
    .addItem('Xem các lần chạy gần đây', 'statusFromMenu')
    .addToUi();
}

function runFromMenu() {
  var r = startRun_();
  SpreadsheetApp.getUi().alert(r.title + '\n\n' + r.message);
}

function statusFromMenu() {
  SpreadsheetApp.getUi().alert(statusText_());
}

// --- core ---------------------------------------------------------------------------

function startRun_() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) {
    return { title: 'Đang bận', message: 'Có người vừa bấm cùng lúc. Thử lại sau ít giây.' };
  }
  try {
    var runs = recentRuns_();
    var now = new Date();
    var cooldown = Number(prop_('COOLDOWN_MINUTES') || 60);
    var maxPerDay = Number(prop_('MAX_RUNS_PER_DAY') || 5);

    var active = runs.filter(function (r) { return r.status !== 'completed'; });
    if (active.length) {
      return { title: 'Tool đang chạy', message: 'Một lần chạy bắt đầu lúc ' + time_(active[0].created_at) +
        ' chưa xong. Kết quả sẽ có trong Sheet sau vài phút, không cần bấm lại.' };
    }
    if (runs.length) {
      var minutes = (now - new Date(runs[0].created_at)) / 60000;
      if (minutes < cooldown) {
        return { title: 'Vừa chạy xong', message: 'Lần gần nhất lúc ' + time_(runs[0].created_at) +
          '. Mỗi lần cách nhau tối thiểu ' + cooldown + ' phút (để tiết kiệm lượt tìm kiếm). ' +
          'Thử lại sau khoảng ' + Math.ceil(cooldown - minutes) + ' phút, hoặc xem kết quả trong Sheet.' };
      }
    }
    var today = day_(now);
    var todayCount = runs.filter(function (r) { return day_(new Date(r.created_at)) === today; }).length;
    if (todayCount >= maxPerDay) {
      return { title: 'Đã đủ lượt hôm nay', message: 'Hôm nay đã chạy ' + todayCount + '/' + maxPerDay +
        ' lần. Ngày mai bấm lại nhé, kết quả hôm nay có trong Sheet.' };
    }

    var resp = github_('post', '/actions/workflows/' + WORKFLOW + '/dispatches', { ref: BRANCH });
    if (resp.getResponseCode() !== 204) {
      return { title: 'Không chạy được', message: githubError_(resp) };
    }
    return { title: 'Đã bắt đầu lọc account ✅', message: 'Kết quả sẽ có trong tab hôm nay (' + today.split('-').reverse().join('-') +
      ') của Google Sheet sau khoảng 3–5 phút. Lần chạy thứ ' + (todayCount + 1) + '/' + maxPerDay + ' hôm nay.' };
  } finally {
    lock.releaseLock();
  }
}

function recentRuns_() {
  var resp = github_('get', '/actions/workflows/' + WORKFLOW + '/runs?per_page=20');
  if (resp.getResponseCode() !== 200) {
    throw new Error(githubError_(resp));
  }
  return JSON.parse(resp.getContentText()).workflow_runs || [];  // newest first
}

function statusText_() {
  var labels = { success: '✅ xong', failure: '❌ lỗi', cancelled: '⏹ huỷ' };
  var lines = recentRuns_().slice(0, 6).map(function (r) {
    var state = r.status === 'completed' ? (labels[r.conclusion] || r.conclusion) : '⏳ đang chạy';
    return time_(r.created_at) + ' — ' + state;
  });
  return lines.length ? lines.join('\n') : 'Chưa có lần chạy nào.';
}

// --- helpers ------------------------------------------------------------------------

function github_(method, path, body) {
  var token = prop_('GITHUB_TOKEN');
  var repo = prop_('GITHUB_REPO');
  if (!token || !repo) {
    throw new Error('Thiếu GITHUB_TOKEN hoặc GITHUB_REPO trong Script properties (xem docs/share.md).');
  }
  var options = {
    method: method,
    muteHttpExceptions: true,
    headers: {
      Authorization: 'Bearer ' + token,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28'
    }
  };
  if (body) {
    options.contentType = 'application/json';
    options.payload = JSON.stringify(body);
  }
  return UrlFetchApp.fetch('https://api.github.com/repos/' + repo + path, options);
}

function githubError_(resp) {
  var code = resp.getResponseCode();
  if (code === 401) return 'GitHub token hết hạn hoặc sai. Chủ Sheet cần tạo token mới (docs/share.md, bước 1).';
  if (code === 403 || code === 404) return 'GitHub token không có quyền Actions trên repo này (docs/share.md, bước 1).';
  return 'GitHub trả lỗi HTTP ' + code + '.';
}

function prop_(name) {
  return PropertiesService.getScriptProperties().getProperty(name);
}

function day_(date) {
  return Utilities.formatDate(date, TIMEZONE, 'yyyy-MM-dd');
}

function time_(iso) {
  return Utilities.formatDate(new Date(iso), TIMEZONE, 'HH:mm dd/MM');
}

function page_(title, message, showSheet) {
  var sheetUrl = SpreadsheetApp.getActiveSpreadsheet().getUrl();
  var esc = function (s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br>');
  };
  var html =
    '<!doctype html><html lang="vi"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<style>body{font-family:system-ui,sans-serif;max-width:560px;margin:48px auto;padding:0 20px;' +
    'line-height:1.6;color:#1f2328}h1{font-size:22px}a.btn{display:inline-block;margin-top:16px;padding:10px 16px;' +
    'background:#1a73e8;color:#fff;border-radius:8px;text-decoration:none}' +
    '@media(prefers-color-scheme:dark){body{background:#0d1117;color:#e6edf3}}</style></head><body>' +
    '<h1>' + esc(title) + '</h1><p>' + esc(message) + '</p>' +
    (showSheet ? '<a class="btn" href="' + esc(sheetUrl) + '" target="_blank">Mở Google Sheet</a>' : '') +
    '</body></html>';
  return HtmlService.createHtmlOutput(html).setTitle('Bio Filter');
}
