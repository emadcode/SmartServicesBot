const fs = require('fs');
const assert = require('assert');
const vm = require('vm');
const html = fs.readFileSync('docs/admin.html', 'utf8');
const start = html.indexOf('function handleNoraHandsFreeSpeech(');
const end = html.indexOf('function _prewarmNoraWakeAck(');
assert(start > 0 && end > start, 'handleNoraHandsFreeSpeech not found');
assert(!html.includes('window.deskHeard(spoken)'));

function makeHarness() {
  const calls = [];
  const ctx = vm.createContext({
    _GOGO_AWAITING_CMD: false,
    _GOGO_FOLLOWUP_TIMER: null,
    window: {},
    clearTimeout: () => {},
    toggleAiAssistantDrawer: v => calls.push(['open', v]),
    _appendAiMsg: (value, role) => calls.push(['message', value, role]),
    _syncGogoWakeUi: s => calls.push(['ui', s]),
    _armNoraFollowupWindow: ms => { ctx._GOGO_AWAITING_CMD = true; calls.push(['arm', ms]); },
    _resumeWakeAfterSpeech: () => calls.push(['resume']),
    sendAiChatMessage: (fromVoice, opts) => calls.push(['chat', fromVoice, opts]),
    aiSpeakText: (text, force, onEnd, vr) => { calls.push(['speak', text, force, vr]); if (onEnd) onEnd(); }
  });
  vm.runInContext(html.slice(start, end), ctx);
  return { ctx, calls };
}

for (const phrase of ['يا نورا', 'يا نور', 'Hey Nour']) {
  const { ctx, calls } = makeHarness();
  assert.strictEqual(ctx.handleNoraHandsFreeSpeech(phrase), true);
  assert(!calls.some(c => c[0] === 'open'), 'Must NOT open chat drawer for bare wake: ' + phrase);
  assert(calls.some(c => c[0] === 'speak' && c[2] === true && c[3] === true));
  assert(calls.some(c => c[0] === 'arm'));
  assert(calls.some(c => c[0] === 'resume'));
}

{
  const { ctx, calls } = makeHarness();
  assert.strictEqual(ctx.handleNoraHandsFreeSpeech('يا نور عندنا كام طلب النهارده'), true);
  assert(!calls.some(c => c[0] === 'open'), 'Must NOT open chat drawer for wake+command');
  const chatCall = calls.find(c => c[0] === 'chat');
  assert(chatCall, 'Expected silent sendAiChatMessage call');
  assert.strictEqual(chatCall[1], true);
  assert.strictEqual(chatCall[2].silentDrawer, true);
  assert.strictEqual(chatCall[2].voiceFast, true);
  assert.strictEqual(chatCall[2].textOverride, 'عندنا كام طلب النهارده');
}

{
  const { ctx, calls } = makeHarness();
  assert.strictEqual(ctx.handleNoraHandsFreeSpeech('كلام عادي'), false);
  assert.strictEqual(calls.length, 0);
}

{
  const { ctx, calls } = makeHarness();
  assert.strictEqual(ctx.handleNoraHandsFreeSpeech('يا نور افتحي الشات'), true);
  assert(calls.some(c => c[0] === 'open' && c[1] === true));
}

assert(html.includes('btn.onclick = () => aiSpeakText(text, true, null, true);'));
console.log('Hands-free Ya Nour wake checks passed');
