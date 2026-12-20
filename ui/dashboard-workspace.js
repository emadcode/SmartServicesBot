/* Workspace navigation and Nora controls for the existing admin application. */
function ssNavigate(key) {
  if (key === 'nora') {
    toggleAiAssistantDrawer(true);
    return;
  }
  if (key === 'reports') {
    vxNavGo('master', 'vxAnalyticsSection', 'reports');
    return;
  }
  if (['website', 'payments', 'automation', 'notifications', 'monitoring'].includes(key)) {
    showTab(key);
    return;
  }
  const button = document.getElementById('tabBtn-' + key);
  if (button) button.click();
}

function ssMountNoraWorkspace() {
  const dialog = document.getElementById('ssNoraDialog');
  const drawer = document.getElementById('aiAssistantDrawer');
  const mount = document.getElementById('ssNoraMount');
  if (!dialog || !drawer || !mount || dialog.open || !dialog.showModal) return;
  const anchor = document.createComment('Nora drawer position');
  drawer.before(anchor);
  dialog._drawerAnchor = anchor;
  mount.appendChild(drawer);
  dialog.dataset.state = 'idle';
  ssUpdateNoraSuggestions();
  dialog.showModal();
}

function ssNoraSuggestionsFor(tab) {
  const suggestions = {
    orders: ['راجعيلي الطلبات اللي لسه معلقة', 'إيه حالة آخر الطلبات؟', 'اعملي ملخص للطلبات'],
    deposits: ['ليه طلبات الشحن متأخرة؟', 'راجعي طلبات الشحن المعلقة', 'اعملي ملخص للمدفوعات'],
    finance: ['حللي الأداء المالي الأسبوع ده', 'اعملي تقرير عن المحفظة', 'إيه إجمالي الإيرادات؟'],
    tg_bot: ['فيه مشكلة في البوت؟', 'اعملي تقرير عن نشاط البوت', 'إيه عدد المشتركين؟'],
    prices: ['إيه أكثر الخدمات مبيعًا؟', 'اعملي ملخص للخدمات', 'حللي أداء المنتجات'],
    master: ['حللي أداء المبيعات الأسبوع ده', 'راجعيلي الطلبات اللي لسه معلقة', 'فيه مشكلة في البوت؟']
  };
  return suggestions[tab] || suggestions.master;
}

function ssUpdateNoraSuggestions() {
  const container = document.getElementById('ssNoraPrompts');
  if (!container) return;
  const tab = typeof _getCurrentDashboardTab === 'function' ? _getCurrentDashboardTab() : 'master';
  container.replaceChildren();
  ssNoraSuggestionsFor(tab).forEach(text => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = text;
    button.addEventListener('click', () => sendAiQuick(text));
    container.appendChild(button);
  });
}

function ssUnmountNoraWorkspace() {
  const dialog = document.getElementById('ssNoraDialog');
  const drawer = document.getElementById('aiAssistantDrawer');
  if (!dialog || !dialog._drawerAnchor) return;
  ssStopNoraBargeMonitor();
  const loop = document.getElementById('aiContVoiceChk');
  if (loop) loop.checked = false;
  ssStopNoraInput();
  if (typeof _aiStopAllAudio === 'function') _aiStopAllAudio();
  document.getElementById('ssNoraTalk')?.setAttribute('aria-pressed', 'false');
  dialog._drawerAnchor.replaceWith(drawer);
  dialog._drawerAnchor = null;
  const talk = document.getElementById('ssNoraTalk');
  if (talk) talk.textContent = 'ابدأ محادثة صوتية';
  if (dialog.open) dialog.close();
}

function ssNoraSetState(state) {
  const dialog = document.getElementById('ssNoraDialog');
  const label = document.getElementById('ssNoraStateText');
  if (!dialog || !label) return;
  const states = {
    idle: 'جاهزة للمحادثة', listening: 'بسمعك دلوقتي',
    thinking: 'براجع المعلومات', speaking: 'نور بتتكلم',
    error: 'تعذر إكمال الطلب', happy: 'جاهزة للمحادثة',
    concerned: 'براجع المعلومات'
  };
  dialog.dataset.state = Object.hasOwn(states, state) ? state : 'idle';
  label.textContent = states[state] || states.idle;
  const loop = document.getElementById('aiContVoiceChk');
  if (state === 'speaking' && dialog.open && loop?.checked) ssStartNoraBargeMonitor();
  else ssStopNoraBargeMonitor();
}

let ssBargeSession = null;
let ssBargeGeneration = 0;
let ssBargeStarting = false;
let ssNoraVoiceEpoch = 0;

function ssStopNoraInput() {
  ssNoraVoiceEpoch++;
  if (typeof _stopAllRecognizers === 'function') _stopAllRecognizers();
  if (typeof _AI_MEDIA_REC !== 'undefined' && _AI_MEDIA_REC?.state === 'recording') {
    const recorder = _AI_MEDIA_REC;
    recorder.onstop = null;
    recorder.stop();
    recorder.stream.getTracks().forEach(track => track.stop());
  }
}

function ssNoraRms(samples) {
  if (!samples.length) return 0;
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.sqrt(sum / samples.length);
}

function ssNoraShouldInterrupt(level, floor, consecutive) {
  return level > Math.max(0.045, floor * 3.5) && consecutive >= 5;
}

function ssStopNoraBargeMonitor() {
  ssBargeGeneration++;
  const session = ssBargeSession;
  ssBargeSession = null;
  if (!session) return;
  cancelAnimationFrame(session.frame);
  session.stream.getTracks().forEach(track => track.stop());
  session.context.close().catch(() => {});
}

async function ssStartNoraBargeMonitor() {
  if (ssBargeSession || ssBargeStarting || !navigator.mediaDevices?.getUserMedia || !window.AudioContext) return;
  ssBargeStarting = true;
  const generation = ++ssBargeGeneration;
  let stream, context;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {echoCancellation:true, noiseSuppression:true, autoGainControl:true}
    });
    if (generation !== ssBargeGeneration) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 1024;
    context.createMediaStreamSource(stream).connect(analyser);
    await context.resume();
    if (generation !== ssBargeGeneration) {
      stream.getTracks().forEach(track => track.stop());
      await context.close();
      return;
    }
    const session = {stream, context, frame:0};
    ssBargeSession = session;
    const samples = new Float32Array(analyser.fftSize);
    let floor = 0.008, consecutive = 0, frames = 0;
    const sample = () => {
      if (ssBargeSession !== session) return;
      analyser.getFloatTimeDomainData(samples);
      const level = ssNoraRms(samples);
      frames++;
      if (frames < 20) floor = Math.max(0.004, Math.min(0.025, floor * 0.9 + level * 0.1));
      const loud = level > Math.max(0.045, floor * 3.5);
      consecutive = loud ? consecutive + 1 : 0;
      if (frames >= 20 && ssNoraShouldInterrupt(level, floor, consecutive)) {
        ssStopNoraBargeMonitor();
        ssNoraInterrupt();
        return;
      }
      session.frame = requestAnimationFrame(sample);
    };
    session.frame = requestAnimationFrame(sample);
  } catch (_) {
    stream?.getTracks().forEach(track => track.stop());
    if (context && context.state !== 'closed') context.close().catch(() => {});
    // The explicit interrupt control remains available when monitoring is unsupported.
  } finally {
    ssBargeStarting = false;
  }
}

function ssNoraToggleConversation() {
  const loop = document.getElementById('aiContVoiceChk');
  const button = document.getElementById('ssNoraTalk');
  if (!loop || !button) return;
  loop.checked = !loop.checked;
  button.setAttribute('aria-pressed', String(loop.checked));
  button.textContent = loop.checked ? 'إيقاف المحادثة الصوتية' : 'ابدأ محادثة صوتية';
  if (loop.checked) toggleAiMicInput(true);
  else {
    ssStopNoraInput();
    _aiStopAllAudio();
    ssNoraSetState('idle');
  }
}

function ssNoraInterrupt() {
  _aiStopAllAudio();
  ssStopNoraInput();
  toggleAiMicInput(true);
}

function ssToggleNoraFullscreen() {
  const dialog = document.getElementById('ssNoraDialog');
  if (!dialog) return;
  const full = dialog.classList.toggle('ss-nora-full');
  document.getElementById('noraExpandBtn')?.setAttribute('aria-pressed', String(full));
}

function ssToggleNoraPanel(panel) {
  const dialog = document.getElementById('ssNoraDialog');
  if (!dialog || !['tools', 'voice'].includes(panel)) return;
  const shown = dialog.classList.toggle('ss-show-' + panel);
  document.getElementById(panel === 'tools' ? 'ssNoraTools' : 'ssNoraVoice')
    ?.setAttribute('aria-pressed', String(shown));
}

function ssInitWorkspace() {
  const loop = document.getElementById('aiContVoiceChk');
  if (loop) loop.addEventListener('change', () => {
    const talk = document.getElementById('ssNoraTalk');
    if (!talk) return;
    talk.setAttribute('aria-pressed', String(loop.checked));
    talk.textContent = loop.checked ? 'إيقاف المحادثة الصوتية' : 'ابدأ محادثة صوتية';
    if (!loop.checked) ssStopNoraBargeMonitor();
  });
  const dialog = document.getElementById('ssNoraDialog');
  if (dialog) {
    dialog.addEventListener('cancel', event => {
      event.preventDefault();
      toggleAiAssistantDrawer(false);
    });
    dialog.addEventListener('click', event => {
      if (event.target === dialog) toggleAiAssistantDrawer(false);
    });
  }
  const nav = document.getElementById('vxSideNav');
  if (!nav) return;
  const groups = Array.from(nav.querySelectorAll('details'));
  let collapsed = false;
  let previous = [];
  const sync = () => {
    const next = document.body.classList.contains('saas-sidebar-collapsed');
    if (next === collapsed) return;
    if (next) {
      previous = groups.map(group => group.open);
      groups.forEach(group => { group.open = true; });
    } else groups.forEach((group, index) => { group.open = previous[index] ?? true; });
    collapsed = next;
  };
  new MutationObserver(sync).observe(document.body, {attributes:true, attributeFilter:['class']});
  sync();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ssInitWorkspace);
else ssInitWorkspace();
