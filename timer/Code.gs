// Standalone private Apps Script project. Set FLIPLENS_TOKEN in Script Properties
// with Actions write access only for Zi3ik/FlipLens. Run installTimer once.
// Rotate before expiration. Remove the tick trigger to stop automatic dispatch.
// Never put credentials in the public watch project or this file.
function installTimer() {
  const old = ScriptApp.getProjectTriggers().filter(t=>t.getHandlerFunction()==='tick');
  tick();
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(5).create();
  old.forEach(t=>ScriptApp.deleteTrigger(t));
}
function tick() {
  const lock=LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try { dispatchFlipLens_(); } finally { lock.releaseLock(); }
}

// Private project. No web deployment.
function dispatchFlipLens_() {
  const store = PropertiesService.getScriptProperties();
  const token = (store.getProperty('FLIPLENS_TOKEN') || '').trim();
  if (!token || Date.now() - Number(store.getProperty('lastDispatch') || 0) < 240000) return;
  try {
    const response = UrlFetchApp.fetch('https://api.github.com/repos/Zi3ik/FlipLens/actions/workflows/flip.yml/dispatches', {
      method: 'post', contentType: 'application/json', payload: JSON.stringify({ref:'main'}),
      headers: {Authorization:'Bearer ' + token, Accept:'application/vnd.github+json'},
      followRedirects:false, muteHttpExceptions:true
    });
    const status = response.getResponseCode();
    if (status >= 200 && status < 300) {
      store.setProperty('lastDispatch', String(Date.now()));
      console.log('FlipLens dispatch accepted HTTP ' + status);
    } else console.error('FlipLens dispatch HTTP ' + status);
  } catch (_) { console.error('FlipLens dispatch failed. Retry on next tick.'); }
}
