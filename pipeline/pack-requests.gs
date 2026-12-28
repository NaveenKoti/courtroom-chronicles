/**
 * Courtroom Chronicles: study pack requests.
 *
 * What it does
 *   1. setup() creates the Google Form and links it to this Sheet.
 *   2. Every request is saved as a row here. You get an email, and the person gets a short acknowledgement.
 *   3. When a pack is ready, select the row(s) and use  Study packs > Send pack to selected rows.
 *
 * Install: new Google Sheet > Extensions > Apps Script > paste this file > Save > choose setup in the function list > Run > allow access.
 * Emails go out from the Google account that runs setup(), so use an account whose address you are happy to show.
 */

var CFG = {
  NOTIFY_EMAIL: '',        // where request alerts go. Blank = the account that runs setup()
  PACK_FOLDER_ID: '',      // Drive folder with the finished PDFs, each named exactly like its pack, for example "Constitutional Law Pack 10 recent cases.pdf"
  FROM_NAME: 'Courtroom Chronicles',
  SITE: 'https://naveenkoti.github.io/courtroom-chronicles/'
};

// Must match the pack titles in data/packs.json. After a change, run updatePackList().
var PACKS = [
  'Constitutional Law Pack: 10 recent cases',
  'Criminal Law and Evidence Pack: 10 cases',
  'Constitution and Curiosities Pack: 5 + 5',
  'Mixed Pack: the 10 newest case files'
];

var Q_PACK = 'Which study pack do you want?';
var Q_EMAIL = 'Your email';
var Q_USE = 'What will you use it for?';
var Q_PRICE = 'What would you pay for one pack of 10 cases?';
var Q_OK = 'Permission to email you';
var OK_TEXT = 'You may email me about this study pack';
var COL_STATUS = 'Status';
var COL_SENT = 'Sent on';

function setup() {
  var props = PropertiesService.getDocumentProperties();
  if (props.getProperty('FORM_ID')) throw new Error('Already set up. Use Study packs > Show website settings.');
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var form = FormApp.create('Courtroom Chronicles: study pack request');
  form.setDescription('Tell us which study pack you want. The packs are not on sale yet. We will email you when yours is ready.\n\n' +
      'We use your email only for this request. To have it deleted, reply to any email from us.')
    .setConfirmationMessage('Thank you. Your request is saved, and we will email you when the pack is ready.')
    .setAllowResponseEdits(false);
  form.addListItem().setTitle(Q_PACK).setChoiceValues(PACKS).setRequired(true);
  form.addTextItem().setTitle(Q_EMAIL).setRequired(true).setValidation(
    FormApp.createTextValidation().requireTextIsEmail().setHelpText('Please enter a valid email address.').build());
  form.addMultipleChoiceItem().setTitle(Q_USE)
    .setChoiceValues(['Law college exams', 'Judiciary or other competitive exams', 'Legal practice', 'General interest']);
  form.addMultipleChoiceItem().setTitle(Q_PRICE)
    .setChoiceValues(['Only if it is free', 'Up to ₹99', '₹100 to ₹199', '₹200 to ₹399', '₹400 or more']);
  form.addCheckboxItem().setTitle(Q_OK).setChoiceValues([OK_TEXT]).setRequired(true);
  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  if (form.supportsAdvancedResponderPermissions()) form.setPublished(true);
  props.setProperty('FORM_ID', form.getId());
  ScriptApp.newTrigger('onRequest').forSpreadsheet(ss).onFormSubmit().create();
  Logger.log(settingsText_());
}

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Study packs')
    .addItem('Send pack to selected rows', 'sendSelected')
    .addItem('Show website settings', 'showSettings')
    .addToUi();
}

/** The two values for "packRequest" in site.json. */
function settingsText_() {
  var id = PropertiesService.getDocumentProperties().getProperty('FORM_ID');
  if (!id) return 'Run setup() first.';
  var form = FormApp.openById(id);
  var item = form.getItems(FormApp.ItemType.LIST)[0].asListItem();
  var url = form.createResponse().withItemResponse(item.createResponse(PACKS[0])).toPrefilledUrl();
  return 'formUrl: ' + form.getPublishedUrl() + '\npackField: ' + url.match(/entry\.\d+/)[0];
}

function showSettings() { SpreadsheetApp.getUi().alert(settingsText_()); }

function updatePackList() {
  var form = FormApp.openById(PropertiesService.getDocumentProperties().getProperty('FORM_ID'));
  form.getItems(FormApp.ItemType.LIST)[0].asListItem().setChoiceValues(PACKS);
}

function columns_(sh) {
  var head = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0], c = {};
  head.forEach(function (h, i) { if (h !== '') c[String(h).trim()] = i + 1; });
  [COL_STATUS, COL_SENT].forEach(function (h) {
    if (!c[h]) { c[h] = sh.getLastColumn() + 1; sh.getRange(1, c[h]).setValue(h); }
  });
  return c;
}

/** Runs on every form submission. */
function onRequest(e) {
  var sh = e.range.getSheet(), row = e.range.getRow(), c = columns_(sh);
  var get = function (q) { return c[q] ? String(sh.getRange(row, c[q]).getValue()).trim() : ''; };
  var email = get(Q_EMAIL).toLowerCase(), pack = get(Q_PACK);
  var repeat = false;
  if (row > 2) {
    var old = sh.getRange(2, 1, row - 2, sh.getLastColumn()).getValues();
    repeat = old.some(function (r) {
      return String(r[c[Q_EMAIL] - 1]).trim().toLowerCase() === email && String(r[c[Q_PACK] - 1]).trim() === pack;
    });
  }
  sh.getRange(row, c[COL_STATUS]).setValue(repeat ? 'Repeat' : 'New');

  MailApp.sendEmail({
    to: CFG.NOTIFY_EMAIL || Session.getEffectiveUser().getEmail(),
    replyTo: email,
    name: CFG.FROM_NAME,
    subject: 'Study pack request: ' + pack,
    body: 'Pack: ' + pack + '\nEmail: ' + email + '\nUse: ' + (get(Q_USE) || 'not given') +
      '\nWould pay: ' + (get(Q_PRICE) || 'not given') + (repeat ? '\n\nThis person has asked for this pack before.' : '') +
      '\n\nAll requests: ' + sh.getParent().getUrl()
  });
  if (repeat || MailApp.getRemainingDailyQuota() < 5) return;
  MailApp.sendEmail({
    to: email,
    name: CFG.FROM_NAME,
    subject: 'We have your request: ' + pack,
    body: 'Hello,\n\nThank you for asking for the ' + pack + '. It is not ready yet. We will email you here when it is.\n\n' +
      'Until then, the full notes for every case are free to read:\n' + CFG.SITE +
      '\n\nIf you did not make this request, or want your email deleted, just reply and tell us.\n\nCourtroom Chronicles'
  });
}

function key_(s) { return String(s).toLowerCase().replace(/\.pdf$/, '').replace(/[^a-z0-9]+/g, ' ').trim(); }

/** Emails the finished PDF to the selected rows, after you confirm. */
function sendSelected() {
  var ui = SpreadsheetApp.getUi(), sh = SpreadsheetApp.getActiveSheet();
  if (!CFG.PACK_FOLDER_ID) { ui.alert('Add PACK_FOLDER_ID at the top of the script first.'); return; }
  var c = columns_(sh);
  if (!c[Q_EMAIL] || !c[Q_PACK]) { ui.alert('Open the form responses tab first.'); return; }
  var files = {}, it = DriveApp.getFolderById(CFG.PACK_FOLDER_ID).getFiles();
  while (it.hasNext()) { var f = it.next(); if (/\.pdf$/i.test(f.getName())) files[key_(f.getName())] = f; }

  var ready = [], skipped = [], seen = {};
  sh.getActiveRangeList().getRanges().forEach(function (rg) {
    for (var r = rg.getRow(); r < rg.getRow() + rg.getNumRows(); r++) {
      if (r < 2 || r > sh.getLastRow() || seen[r]) continue;
      seen[r] = true;
      var email = String(sh.getRange(r, c[Q_EMAIL]).getValue()).trim(), pack = String(sh.getRange(r, c[Q_PACK]).getValue()).trim();
      if (!email) continue;
      if (sh.getRange(r, c[COL_STATUS]).getValue() === 'Sent') skipped.push('Row ' + r + ': already sent');
      else if (sh.getRange(r, c[COL_STATUS]).getValue() === 'Repeat') skipped.push('Row ' + r + ': repeat request');
      else if (!files[key_(pack)]) skipped.push('Row ' + r + ': no PDF found for "' + pack + '"');
      else ready.push({ row: r, email: email, pack: pack, file: files[key_(pack)] });
    }
  });
  if (ready.length > MailApp.getRemainingDailyQuota()) { ui.alert('That is more than today\'s email limit. Select fewer rows.'); return; }
  var note = skipped.length ? '\n\nSkipped:\n' + skipped.join('\n') : '';
  if (!ready.length) { ui.alert('Nothing to send.' + note); return; }
  var list = ready.map(function (x) { return x.email + ': ' + x.pack; }).join('\n');
  if (ui.alert('Send ' + ready.length + ' email(s)?', list + note, ui.ButtonSet.YES_NO) !== ui.Button.YES) return;

  ready.forEach(function (x) {
    MailApp.sendEmail({
      to: x.email, name: CFG.FROM_NAME, subject: 'Your study pack: ' + x.pack,
      body: 'Hello,\n\nYour ' + x.pack + ' is attached.\n\nIt is for education only and is not legal advice. Please check each case against the original judgment before relying on it.\n\n' +
        'If you spot a mistake, reply to this email.\n\nCourtroom Chronicles\n' + CFG.SITE,
      attachments: [x.file.getBlob()]
    });
    sh.getRange(x.row, c[COL_STATUS]).setValue('Sent');
    sh.getRange(x.row, c[COL_SENT]).setValue(new Date());
    SpreadsheetApp.flush();
  });
}
