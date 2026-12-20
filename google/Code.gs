/**
 * Task ledger and emails of the agency.
 * Paste into a Google Sheet: Extensions > Apps Script. Run setup() once, then Deploy > Manage deployments > New version.
 */
const LEDGER = 'Task Ledger';
const COLUMNS = ['Task ID', 'Timestamp', 'Assigned By', 'Agent Name', 'Task Description', 'Priority', 'Status', 'Output / Result Link', 'Completion Time'];
const BACKUP_HOUR = 21; // if the agency has not sent its daily report by then, this script sends a short one

/** Creates the sheet, the secret token and the daily trigger. Safe to run again: the token stays the same. */
function setup() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const sheet = book.getSheetByName(LEDGER) || book.insertSheet(LEDGER, 0);
  if (sheet.getLastRow() === 0) {
    sheet.getRange(1, 1, 1, COLUMNS.length).setValues([COLUMNS]).setFontWeight('bold');
    sheet.setFrozenRows(1);
  }
  const store = PropertiesService.getScriptProperties();
  if (!store.getProperty('TOKEN')) {
    store.setProperty('TOKEN', Utilities.getUuid() + Utilities.getUuid());
    console.log('GOOGLE_WEBHOOK_TOKEN=' + store.getProperty('TOKEN'));
  }
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('backupReport').timeBased().everyDays(1).atHour(BACKUP_HOUR).create();
  console.log('Ready. Now deploy a new version.');
}

/** Receives ledger rows and emails from the agency. */
function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    lock.waitLock(20000);
    const data = JSON.parse(e.postData.contents);
    const token = PropertiesService.getScriptProperties().getProperty('TOKEN');
    if (!token || data.token !== token) return reply({ ok: false, error: 'Wrong token' });
    if (data.mail) return reply(sendMail(data.mail));
    if (!Array.isArray(data.tasks) || !data.tasks.length || data.tasks.some(r => !Array.isArray(r) || r.length !== COLUMNS.length)) {
      return reply({ ok: false, error: 'Expected tasks with ' + COLUMNS.length + ' columns' });
    }
    saveTasks(data.tasks);
    return reply({ ok: true, saved: data.tasks.length });
  } catch (error) {
    return reply({ ok: false, error: String(error) });
  } finally {
    lock.releaseLock();
  }
}

/** One row for one task: a known Task ID is updated, a new one is added. Plain text, so nothing can turn into a formula. */
function saveTasks(tasks) {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(LEDGER);
  const last = sheet.getLastRow();
  const places = {};
  if (last > 1) sheet.getRange(2, 1, last - 1, 1).getDisplayValues().forEach((r, i) => { places[r[0]] = i + 2; });
  let next = last + 1;
  tasks.forEach(task => {
    const place = places[task[0]] || next++;
    places[task[0]] = place;
    sheet.getRange(place, 1, 1, COLUMNS.length).setNumberFormat('@').setValues([task.map(String)]);
  });
}

/** Sends one email. "owner" is the person who runs this script. Keeps 10 emails of the daily quota for the reports. */
function sendMail(mail) {
  if (MailApp.getRemainingDailyQuota() <= (mail.daily ? 0 : 10)) return { ok: false, error: 'No emails left for today' };
  const to = mail.to === 'owner' ? Session.getEffectiveUser().getEmail() : String(mail.to);
  if (!/^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$/.test(to)) return { ok: false, error: 'Wrong email address' };
  const options = { name: 'Night Shift SEO' };
  if (mail.html) options.htmlBody = String(mail.html).slice(0, 100000);
  MailApp.sendEmail(to, String(mail.subject).slice(0, 150), String(mail.text).slice(0, 20000), options);
  if (mail.daily) PropertiesService.getScriptProperties().setProperty('REPORTED', today());
  return { ok: true };
}

function today() {
  return Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'yyyy-MM-dd');
}

function reply(data) {
  return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON);
}

/** Leaves once a day, but only when the agency itself was silent, for example because the server is down. */
function backupReport() {
  if (PropertiesService.getScriptProperties().getProperty('REPORTED') === today()) return;
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const rows = book.getSheetByName(LEDGER).getDataRange().getDisplayValues().slice(1);
  const part = (title, list) => title + ': ' + list.length + '\n' + list.map(r => '  ' + r[0] + '  ' + r[3] + ': ' + r[4]).join('\n');
  const body = 'The agency did not send its daily report, so this short one comes from the Google Sheet. Please check the server.\n\n' + [
    part('Completed today', rows.filter(r => r[8].startsWith(today()))),
    part('In progress', rows.filter(r => r[6] === 'In Progress')),
    part('Waiting for your approval', rows.filter(r => r[6] === 'To Approve')),
    part('Blocked', rows.filter(r => r[6] === 'Blocked'))].join('\n\n') + '\n\nLedger: ' + book.getUrl();
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(), 'Agency report ' + today() + ' (backup)', body, { name: 'Night Shift SEO' });
}
