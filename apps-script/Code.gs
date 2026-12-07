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
 * Approvals: set Status = "Approved" on a day tab → the row is copied to the
 * "Approved UGC Users" tab (once); set it to "New" or "Discussing" → removed from there.
 *
 * Setup guide: docs/share.md
 */

var WORKFLOW = 'run.yml';
var BRANCH = 'main';
var TIMEZONE = 'Asia/Ho_Chi_Minh';
var APPROVED_TAB = 'Approved UGC Users';
var APPROVED = 'Approved';
var DAY_TAB = /^\d{2}-\d{2}-\d{4}$/;      // tabs the tool writes: 06-12-2026
var APPROVED_EXTRA = ['Approved At', 'From Tab'];
// Same look as the day tabs (biofilter/store/sheets.py → format_tab)
var COLUMN_WIDTHS = { 'Account Name': 114, 'Link Account': 185, 'Bio': 262 };
var CENTERED = ['Platform', 'Gender', 'Country', 'Status', 'Approved At', 'From Tab'];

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
    // Custom menus can't be coloured; colour emoji are the only way to make it stand out.
    .createMenu('🚀 Bio Filter')
    .addItem('▶️ Chạy hôm nay', 'runFromMenu')
    .addItem('📋 Xem các lần chạy gần đây', 'statusFromMenu')
    .addSeparator()
    .addItem('🔄 Đồng bộ lại tab Approved', 'syncApprovedFromMenu')
    .addToUi();
}

function runFromMenu() {
  var r = startRun_();
  SpreadsheetApp.getUi().alert(r.title + '\n\n' + r.message);
}

function statusFromMenu() {
  SpreadsheetApp.getUi().alert(statusText_());
}

// --- approvals ----------------------------------------------------------------------

/** Simple trigger: runs when the owner/an editor changes a cell (also on paste / fill-down). */
function onEdit(e) {
  var sheet = e.range.getSheet();
  if (!DAY_TAB.test(sheet.getName())) return;
  var header = headerOf_(sheet);
  var statusCol = header.indexOf('Status') + 1;
  if (!statusCol || e.range.getColumn() > statusCol || e.range.getLastColumn() < statusCol) return;
  var first = Math.max(e.range.getRow(), 2);
  var last = e.range.getLastRow();
  if (last < first) return;
  var rows = sheet.getRange(first, 1, last - first + 1, header.length).getValues();
  syncRows_(header, rows, sheet.getName());
}

/** Menu: re-check every day tab (e.g. approvals made before this script was installed). */
function syncApprovedFromMenu() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var count = function () {
    var t = ss.getSheetByName(APPROVED_TAB);
    return t ? Math.max(t.getLastRow() - 1, 0) : 0;
  };
  var before = count();
  ss.getSheets().forEach(function (sheet) {
    if (!DAY_TAB.test(sheet.getName()) || sheet.getLastRow() < 2) return;
    var header = headerOf_(sheet);
    if (header.indexOf('Status') < 0) return;
    syncRows_(header, sheet.getRange(2, 1, sheet.getLastRow() - 1, header.length).getValues(), sheet.getName());
  });
  var n = count();
  SpreadsheetApp.getUi().alert('Đã đồng bộ. Tab "' + APPROVED_TAB + '" có ' + n + ' account' +
    (n !== before ? ' (trước đó ' + before + ').' : ', không thay đổi.'));
}

/** Approved → add to the Approved tab if missing; anything else → remove it from there. */
function syncRows_(header, rows, fromTab) {
  var statusIdx = header.indexOf('Status');
  var linkIdx = header.indexOf('Link Account');
  if (statusIdx < 0 || linkIdx < 0) return;
  var keep = header.filter(function (h) { return h && h !== 'Status'; });
  var target = approvedSheet_(keep);
  var tHeader = headerOf_(target);
  var tLink = tHeader.indexOf('Link Account');
  var now = Utilities.formatDate(new Date(), TIMEZONE, 'dd-MM-yyyy HH:mm');

  rows.forEach(function (row) {
    var link = String(row[linkIdx] || '').trim();
    if (!link) return;
    var at = findRow_(target, tLink, link);
    if (String(row[statusIdx]).trim() === APPROVED) {
      if (at) return;                                   // already there: never twice
      var values = tHeader.map(function (h) {
        if (h === APPROVED_EXTRA[0]) return now;
        if (h === APPROVED_EXTRA[1]) return fromTab;
        var i = header.indexOf(h);
        return i < 0 ? '' : row[i];
      });
      target.appendRow(values);
      styleRow_(target, target.getLastRow(), tHeader);
    } else if (at) {
      target.deleteRow(at);
    }
  });
}

function approvedSheet_(columns) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss.getSheetByName(APPROVED_TAB);
  if (!sheet) {
    var header = (columns || []).concat(APPROVED_EXTRA);
    sheet = ss.insertSheet(APPROVED_TAB, 0);           // first tab, easy to find
    sheet.getRange(1, 1, 1, header.length).setValues([header]).setFontWeight('bold');
    sheet.setFrozenRows(1);
    styleRow_(sheet, 1, header);
    header.forEach(function (h, i) { sheet.setColumnWidth(i + 1, COLUMN_WIDTHS[h] || 100); });
  }
  return sheet;
}

function styleRow_(sheet, row, header) {
  var range = sheet.getRange(row, 1, 1, header.length);
  range.setVerticalAlignment('middle').setHorizontalAlignment('left').setWrap(true)
       .setBorder(true, true, true, true, true, true);
  header.forEach(function (h, i) {
    if (CENTERED.indexOf(h) >= 0) sheet.getRange(row, i + 1).setHorizontalAlignment('center');
  });
}

function headerOf_(sheet) {
  var cols = sheet.getLastColumn();
  // Columns are looked up by name (users may reorder them); ignore stray spaces.
  return cols ? sheet.getRange(1, 1, 1, cols).getValues()[0].map(function (h) { return String(h).trim(); }) : [];
}

/** 1-based row of `value` in column index `col`, or 0. */
function findRow_(sheet, col, value) {
  if (col < 0 || sheet.getLastRow() < 2) return 0;
  var values = sheet.getRange(2, col + 1, sheet.getLastRow() - 1, 1).getValues();
  for (var i = 0; i < values.length; i++) {
    if (String(values[i][0]).trim() === value) return i + 2;
  }
  return 0;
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
