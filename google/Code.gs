/** FlipLens backup. Only public watch catalogue data is stored. */
function install() {
  sampleWatches();
  const old = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'sampleWatches');
  ScriptApp.newTrigger('sampleWatches').timeBased().everyMinutes(1).create();
  old.forEach(t => ScriptApp.deleteTrigger(t));
}

function pause() {
  ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'sampleWatches')
    .forEach(t => ScriptApp.deleteTrigger(t));
}

function parseWatches_(page) {
  const refs = new Map(), seen = new Set(), rows = [];
  const products = /id:"([a-f0-9-]{36})",priceAlgorithm:"[^"]+",state:"active",duration:(\d+),startAt:"([^"]+)",endedAt:null,.{1,430}?sku:"([a-zA-Z0-9._/-]{3,48})"/g;
  const cards = /<a [^>]*href="[^"]*\/auctions\/([a-f0-9-]{36})"[^>]*>([\s\S]*?)<\/a>/g;
  let m;
  while ((m = products.exec(page))) {
    const end = Date.parse(m[3]) + Number(m[2])*1000;
    if (Number.isFinite(end)) refs.set(m[1], [m[4].toUpperCase(), end]);
  }
  while ((m = cards.exec(page))) {
    const id = m[1];
    if (!refs.has(id) || seen.has(id)) continue;
    const label = m[2].replace(/<[^>]+>/g, ' ').replace(/&nbsp;|&#160;/g, ' ')
      .replace(/&euro;|&#8364;/g, '€').replace(/\s+/g,' ');
    if (/beendet|beginnt|ended|starts/i.test(label)) continue;
    const euros = (label.match(/[0-9][0-9.]*,\d\d\s*€/g) || []).map(x => Number(x.replace(/\D/g,'')));
    if (euros.length !== 2 || !(euros[0] > 0 && euros[0] <= euros[1] && euros[1] < 100000000)) continue;
    seen.add(id);
    rows.push([id, refs.get(id)[0], euros[0], euros[1], refs.get(id)[1]]);
  }
  return rows;
}

function sampleWatches() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const now = Date.now();
    const store = PropertiesService.getScriptProperties();
    const data = store.getProperties();
    const keys = Object.keys(data).filter(k => /^watch_\d{13}$/.test(k)).sort();
    if (keys.length && now - Number(keys[keys.length-1].slice(6)) < 35000) return;
    const response = UrlFetchApp.fetch('https://sweetspot.auction/de/categories/watches', {
      headers: {'Accept-Language':'de-AT,de;q=0.9'}, followRedirects:false, muteHttpExceptions:true
    });
    if (response.getResponseCode() !== 200) throw Error('Watch catalogue HTTP ' + response.getResponseCode());
    const rows = parseWatches_(response.getContentText('UTF-8'));
    if (!rows.length) throw Error('No valid EUR watches. Previous samples preserved.');
    const encoded = Utilities.base64Encode(Utilities.gzip(Utilities.newBlob(JSON.stringify(rows))).getBytes());
    if (encoded.length > 8800) throw Error('Snapshot too large');
    let bytes = encoded.length + 20 + keys.reduce((n,k) => n + k.length + data[k].length, 0);
    while (keys.length && (keys.length >= 180 || bytes > 450000)) {
      const oldest = keys.shift();
      store.deleteProperty(oldest);
      bytes -= oldest.length + data[oldest].length;
    }
    store.setProperty('watch_' + now, encoded);
    console.log(rows.length + ' public EUR quotes at ' + new Date(now).toISOString());
  } finally {
    lock.releaseLock();
  }
}

// Optional read-only feed. No visitor can start a scan or supply a URL.
function doGet() {
  const properties = PropertiesService.getScriptProperties().getProperties();
  const samples = Object.keys(properties).filter(k => /^watch_\d{13}$/.test(k)).sort()
    .map(k => [Number(k.slice(6)), properties[k]]);
  return ContentService.createTextOutput(JSON.stringify({version:1,samples:samples}))
    .setMimeType(ContentService.MimeType.JSON);
}
