/* ==========================================================================
   SmartServicesBot — Dashboard V2 Voice Waveform, Mic Permission & Polish
   Non-destructive wrapper: preserves deskVoiceState, Whisper fallback & TTS.
   ========================================================================== */
(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  const isLight = () => document.body.classList.contains('theme-light');

  let voiceState = 'idle';
  let liveAmp = 0;

  /* ---------- 1. Mount Audio Waveform Canvas & Mic Permission Chip ---------- */
  const controls = $('deskControls');
  const wakeBtn = $('neonWake');
  const dock = wakeBtn?.parentElement || controls?.parentElement;

  let waveWrap = $('deskWaveWrap');
  if (!waveWrap && dock && wakeBtn) {
    waveWrap = document.createElement('div');
    waveWrap.id = 'deskWaveWrap';
    waveWrap.innerHTML =
      '<canvas id="deskWaveCanvas" width="320" height="36" aria-hidden="true"></canvas>' +
      '<div id="deskMicPerm" data-perm="prompt"><span>●</span><span>جاهز للاستماع — اضغط «يا نور» لتفعيل المايك</span></div>';
    dock.insertBefore(waveWrap, wakeBtn);
  }

  /* ---------- 2. Animated Multi-Bar Audio Waveform ---------- */
  const canvas = $('deskWaveCanvas');
  const ctx = canvas ? canvas.getContext('2d') : null;
  const BARS = 28;
  const heights = new Array(BARS).fill(0.14);
  let phase = 0;
  let rafId = 0;

  function paletteFor(state) {
    const light = isLight();
    if (state === 'listening') return light ? '#047857' : '#34D399';
    if (state === 'thinking') return light ? '#37509D' : '#93B4FF';
    if (state === 'speaking') return light ? '#0369A1' : '#52C4F5';
    if (state === 'alert') return light ? '#B91C1C' : '#F87171';
    return light ? '#37509D' : '#6990F2';
  }

  function drawWave() {
    if (!canvas || !ctx) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(180, canvas.clientWidth || 300);
    const h = 36;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const barGap = 3;
    const barW = Math.max(2, (w - 16 - barGap * (BARS - 1)) / BARS);
    const startX = (w - (BARS * barW + (BARS - 1) * barGap)) / 2;
    const color = paletteFor(voiceState);
    const centerY = h / 2;

    phase += voiceState === 'speaking' ? 0.22 : voiceState === 'listening' ? 0.16 : voiceState === 'thinking' ? 0.13 : 0.04;

    for (let i = 0; i < BARS; i++) {
      const dist = 1 - Math.abs((i - (BARS - 1) / 2) / ((BARS - 1) / 2));
      let target = 0.12 + dist * 0.08;
      if (voiceState === 'listening') {
        target = 0.18 + Math.abs(Math.sin(phase + i * 0.55)) * (0.45 + liveAmp * 0.45) * (0.45 + dist * 0.55);
      } else if (voiceState === 'speaking') {
        target = 0.2 + Math.abs(Math.sin(phase * 1.35 + i * 0.42)) * (0.58 + liveAmp * 0.42) * (0.35 + dist * 0.65);
      } else if (voiceState === 'thinking') {
        const pulse = Math.sin(phase * 1.2 - i * 0.35);
        target = 0.18 + (pulse * 0.5 + 0.5) * 0.48;
      } else if (voiceState === 'alert') {
        target = 0.22 + (Math.sin(phase * 2.2) * 0.5 + 0.5) * 0.45 * dist;
      } else {
        target = 0.2 + Math.abs(Math.sin(phase * 0.8 + i * 0.42)) * 0.28 * (0.45 + dist * 0.55);
      }
      heights[i] += (Math.min(1, target) - heights[i]) * 0.24;
      const bh = Math.max(4, heights[i] * (h - 8));
      const x = startX + i * (barW + barGap);
      const y = centerY - bh / 2;

      ctx.globalAlpha = voiceState === 'idle' ? 0.45 + dist * 0.35 : 0.68 + dist * 0.32;
      ctx.fillStyle = color;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, barW, bh, 99);
      else ctx.rect(x, y, barW, bh);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  function loop() {
    rafId = 0;
    if (document.hidden || !canvas?.isConnected) return;
    drawWave();
    if (!reduce?.matches) rafId = requestAnimationFrame(loop);
  }

  function wakeLoop() {
    if (!rafId && canvas) {
      drawWave();
      if (!reduce?.matches) rafId = requestAnimationFrame(loop);
    }
  }

  document.addEventListener('visibilitychange', () => { if (!document.hidden) wakeLoop(); });
  reduce?.addEventListener?.('change', () => wakeLoop());
  wakeLoop();

  /* ---------- 3. Non-destructive wrap of window.deskVoiceState ---------- */
  const prevVoiceState = window.deskVoiceState;
  window.deskVoiceState = (state, amp = 0) => {
    voiceState = state || 'idle';
    liveAmp = Number.isFinite(Number(amp)) ? Math.max(0, Math.min(1, Number(amp))) : 0;
    if (controls) controls.setAttribute('data-voice-state', voiceState);
    if (typeof prevVoiceState === 'function') prevVoiceState(state, amp);
    drawWave();
    wakeLoop();
  };
  if (controls) controls.setAttribute('data-voice-state', 'idle');

  /* ---------- 4. Microphone Permission Status (no premature prompt) ---------- */
  function renderMicPerm(state) {
    const el = $('deskMicPerm');
    if (!el) return;
    el.dataset.perm = state;
    const textEl = el.lastElementChild;
    if (!textEl) return;
    if (state === 'granted') {
      textEl.textContent = 'المايك مصرح وجاهز للأوامر الصوتية';
    } else if (state === 'denied') {
      textEl.textContent = 'إذن المايك مرفوض — اسمح به من إعدادات المتصفح';
    } else {
      textEl.textContent = 'جاهز للاستماع — اضغط «يا نور» لتفعيل المايك';
    }
  }

  if (navigator.permissions && typeof navigator.permissions.query === 'function') {
    try {
      navigator.permissions.query({ name: 'microphone' }).then((status) => {
        renderMicPerm(status.state);
        status.onchange = () => renderMicPerm(status.state);
      }).catch(() => renderMicPerm('prompt'));
    } catch (_) {
      renderMicPerm('prompt');
    }
  }

  /* ---------- 5. Skeleton Loading States (only while real data is absent) ---------- */
  function showInitialSkeletons() {
    if (typeof ssV3Data !== 'undefined' && ssV3Data) return;
    const metrics = $('ccMetrics');
    if (metrics && !metrics.children.length) {
      metrics.setAttribute('aria-busy', 'true');
      metrics.innerHTML = Array.from({ length: 6 }, () =>
        '<div class="neon-stat"><div class="v2-skel" style="width:58%;height:12px"></div><div class="v2-skel" style="width:72%;height:26px;margin:12px 0 8px"></div><div class="v2-skel" style="width:45%;height:10px"></div></div>'
      ).join('');
    }
  }
  showInitialSkeletons();

  /* ---------- 6. Sapphire V2 Chart Color Alignment ---------- */
  function tintCharts() {
    const chart = $('ccChart');
    if (!chart) return;
    const light = isLight();
    const grad = chart.querySelector('#neonArea');
    if (grad) {
      const stops = grad.querySelectorAll('stop');
      if (stops[0]) {
        stops[0].setAttribute('stop-color', light ? '#37509D' : '#6990F2');
        stops[0].setAttribute('stop-opacity', light ? '0.24' : '0.32');
      }
      if (stops[1]) {
        stops[1].setAttribute('stop-color', light ? '#37509D' : '#6990F2');
        stops[1].setAttribute('stop-opacity', '0.01');
      }
    }
    const strokes = [...chart.querySelectorAll('svg path[stroke]:not([stroke-dasharray])')];
    if (strokes[0]) strokes[0].setAttribute('stroke', light ? '#37509D' : '#6990F2');
    if (strokes[1]) strokes[1].setAttribute('stroke', light ? '#0369A1' : '#52C4F5');
    chart.querySelectorAll('circle[fill]').forEach((c) => c.setAttribute('fill', light ? '#37509D' : '#6990F2'));
  }

  function tintDonut() {
    const legend = $('neonOrderLegend');
    const tones = isLight()
      ? ['#37509D', '#6990F2', '#0369A1', '#64748B']
      : ['#6990F2', '#37509D', '#52C4F5', '#6E7B90'];
    const src = (typeof ssV3Data !== 'undefined' && ssV3Data) ? ssV3Data : window.ssV3Data;
    const orders = Array.isArray(src?.orders) ? src.orders : [];
    const counts = [0, 0, 0, 0];
    orders.forEach((o) => {
      const s = String(o.status || '').toLowerCase();
      counts[s === 'completed' ? 0 : s === 'processing' ? 1 : s === 'pending' ? 2 : 3]++;
    });
    const total = orders.length;
    if (total) {
      let pos = 0;
      const stops = counts.map((n, i) => {
        const start = pos;
        pos += (n / total) * 100;
        return `${tones[i]} ${start}% ${pos}%`;
      });
      const donut = $('neonOrderDonut');
      if (donut) {
        donut.style.background = `conic-gradient(${stops.join(',')})`;
        donut.style.setProperty('--donut-day', `conic-gradient(${stops.join(',')})`);
      }
    }
    if (legend) {
      legend.querySelectorAll('i').forEach((dot, i) => {
        dot.style.background = tones[i % tones.length];
      });
    }
  }

  if (typeof ssV3Render === 'function') {
    const prevRender = ssV3Render;
    ssV3Render = function (state, live) {
      const metrics = $('ccMetrics');
      if (metrics) metrics.removeAttribute('aria-busy');
      const res = prevRender(state, live);
      tintCharts();
      tintDonut();
      return res;
    };
  }

  const themeObserver = new MutationObserver(() => {
    drawWave();
    tintCharts();
    tintDonut();
  });
  themeObserver.observe(document.body, { attributes: true, attributeFilter: ['class'] });

  tintCharts();
  tintDonut();

  /* ---------- 7. Pre-load primary Emoji Studio pack link (hubxemoji) ---------- */
  const prefillHubX = () => {
    const inp = $('ccEmojiLink');
    if (inp && !inp.value.trim()) inp.value = 'https://t.me/addemoji/hubxemoji';
  };
  prefillHubX();
  const emojiTab = $('tab-bot_emojis');
  if (emojiTab) {
    new MutationObserver(() => {
      if (emojiTab.classList.contains('active')) prefillHubX();
    }).observe(emojiTab, { attributes: true, attributeFilter: ['class'] });
  }
})();
