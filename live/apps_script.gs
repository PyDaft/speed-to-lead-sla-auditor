/**
 * Google Apps Script web app that receives audit rows from the GitHub Action
 * and appends them to the case-study Google Sheet (tabs: daily_metrics, alerts).
 *
 * Setup (once):
 * 1. Open the Sheet, then Extensions > Apps Script. Replace the code with this file.
 * 2. Project Settings > Script properties > Add: SHARED_SECRET = a long random string.
 * 3. Deploy > New deployment > Web app. Execute as: Me. Who has access: Anyone.
 * 4. Copy the web app URL. In GitHub, add secrets SHEETS_WEBHOOK_URL (the URL)
 *    and SHEETS_WEBHOOK_SECRET (the same random string).
 *
 * The URL alone is not enough to write: every request must carry the secret.
 */
function doPost(e) {
  var body = JSON.parse(e.postData.contents);
  var secret = PropertiesService.getScriptProperties().getProperty('SHARED_SECRET');
  if (!secret || body.secret !== secret) {
    return ContentService.createTextOutput(JSON.stringify({ ok: false, error: 'unauthorised' }))
      .setMimeType(ContentService.MimeType.JSON);
  }
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var written = {};
  ['daily_metrics', 'alerts'].forEach(function (tab) {
    var rows = body[tab] || [];
    if (!rows.length) return;
    var sheet = ss.getSheetByName(tab);
    sheet.getRange(sheet.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
    written[tab] = rows.length;
  });
  return ContentService.createTextOutput(JSON.stringify({ ok: true, written: written }))
    .setMimeType(ContentService.MimeType.JSON);
}
