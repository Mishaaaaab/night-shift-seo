/**
 * Ledger and daily email for the agency.
 * Paste into a Google Sheet: Extensions > Apps Script. Run setup() once.
 */
const LEDGER = 'Ledger';
const BULLETINS = 'Bulletins';
const REPORT_HOUR = 19; // the email leaves between 19:00 and 20:00, project time zone

/** Creates the sheets, the secret token and the daily trigger. Safe to run again. */
function setup() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  prepareSheet(book, LEDGER, ['Timestamp', 'Agent Name', 'Task Performed', 'Output Status']);
  prepareSheet(book, BULLETINS, ['Timestamp', 'Bulletin']);

  const store = PropertiesService.getScriptProperties();
  if (!store.getProperty('TOKEN')) {
    store.setProperty('TOKEN', Utilities.getUuid() + Utilities.getUuid());
  }
  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'sendDailyReport')
    .forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('sendDailyReport').timeBased().everyDays(1).atHour(REPORT_HOUR).create();
  console.log('GOOGLE_WEBHOOK_TOKEN=' + store.getProperty('TOKEN'));
}

function prepareSheet(book, name, headers) {
  const sheet = book.getSheetByName(name) || book.insertSheet(name);
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(headers);
    sheet.getRange(1, 1, 1, headers.length).setFontWeight('bold');
    sheet.setFrozenRows(1);
  }
}

/** Receives rows from run_agency.py and emails from the agency server. */
function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    lock.waitLock(20000);
    const data = JSON.parse(e.postData.contents);
    const token = PropertiesService.getScriptProperties().getProperty('TOKEN');
    if (!token || data.token !== token) return reply({ ok: false, error: 'Wrong token' });
    if (data.mail) return reply(sendMail(data.mail));
    if (!Array.isArray(data.rows) || !data.rows.length || data.rows.some(r => !Array.isArray(r) || r.length !== 4)) {
      return reply({ ok: false, error: 'Expected rows with 4 columns' });
    }
    addRows(LEDGER, data.rows);
    if (data.bulletin) addRows(BULLETINS, [[data.rows[data.rows.length - 1][0], data.bulletin]]);
    return reply({ ok: true, added: data.rows.length });
  } catch (error) {
    return reply({ ok: false, error: String(error) });
  } finally {
    lock.releaseLock();
  }
}

/** Sends one email. "owner" is the person who runs this script. Keeps 10 emails of the daily quota for the report. */
function sendMail(mail) {
  if (MailApp.getRemainingDailyQuota() <= 10) return { ok: false, error: 'No emails left for today' };
  const to = mail.to === 'owner' ? Session.getEffectiveUser().getEmail() : String(mail.to);
  if (!/^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$/.test(to)) return { ok: false, error: 'Wrong email address' };
  MailApp.sendEmail(to, String(mail.subject).slice(0, 150), String(mail.text).slice(0, 5000), { name: 'Night Shift SEO' });
  return { ok: true };
}

/** Stores everything as plain text, so nothing can turn into a formula. */
function addRows(name, rows) {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(name);
  const range = sheet.getRange(sheet.getLastRow() + 1, 1, rows.length, rows[0].length);
  range.setNumberFormat('@');
  range.setValues(rows.map(row => row.map(String)));
}

function reply(data) {
  return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON);
}

/** Emails everything logged since the previous email. Also runs by hand, for a test. */
function sendDailyReport() {
  const rows = newRows(LEDGER);
  const bulletins = newRows(BULLETINS);
  const day = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'yyyy-MM-dd');
  const problems = rows.filter(r => r[3] !== 'Done').length;

  let subject = 'Agency report ' + day + ': ';
  let body;
  if (!rows.length) {
    subject += 'no runs';
    body = 'The agents have not logged any work since the last report.';
  } else {
    subject += rows.length + ' tasks, ' + (problems ? problems + ' need attention' : 'all done');
    body = (bulletins.length ? bulletins[bulletins.length - 1][1] + '\n\n' : '') +
      rows.map(r => '[' + r[3] + '] ' + r[1] + ': ' + r[2] + ' (' + r[0] + ')').join('\n');
  }
  body += '\n\nLedger: ' + SpreadsheetApp.getActiveSpreadsheet().getUrl();
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(), subject, body);
  markReported(LEDGER);
  markReported(BULLETINS);
}

function newRows(name) {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(name);
  const last = sheet.getLastRow();
  const done = Number(PropertiesService.getScriptProperties().getProperty('REPORTED_' + name)) || 1;
  return last > done ? sheet.getRange(done + 1, 1, last - done, sheet.getLastColumn()).getDisplayValues() : [];
}

function markReported(name) {
  const last = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(name).getLastRow();
  PropertiesService.getScriptProperties().setProperty('REPORTED_' + name, String(last));
}
