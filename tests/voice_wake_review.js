const fs = require('fs');
const assert = require('assert');
const html = fs.readFileSync('docs/admin.html', 'utf8');
const line = html.split(/\r?\n/).find(s => s.includes("toggleAiAssistantDrawer(true); const ack ="));
assert(line && !html.includes('window.deskHeard(spoken)'));
function run(spoken) {
    const calls = [];
    const toggleAiAssistantDrawer = v => calls.push(['open', v]);
    const _appendAiMsg = (value, role) => calls.push(['message', value, role]);
    const aiSpeakText = (...args) => calls.push(['speak', ...args]);
    eval(line);
    return calls;
}
for (const phrase of ['يا نورا ردي عليا', 'يا نورة', 'Hey Nour']) {
    const calls = run(phrase);
    assert.strictEqual(calls.length, 3);
    assert.deepStrictEqual(calls[0], ['open', true]);
    assert.strictEqual(calls[1][2], 'bot');
    assert.strictEqual(calls[1][1], calls[2][1]);
    assert.deepStrictEqual(calls[2].slice(2), [false, null, true]);
}
assert.deepStrictEqual(run('كلام عادي'), []);
assert(html.includes('btn.onclick = () => aiSpeakText(text, true, null, true);'));
console.log('Wake acknowledgement checks passed');
