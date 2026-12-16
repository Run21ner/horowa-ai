/* visualizer.js — animated orb + waveform Canvas renderer (port of visualizer.py) */

const Visualizer = (() => {

  const IDLE = 'idle', LISTENING = 'listening', THINKING = 'thinking', SPEAKING = 'speaking';

  const STATE_COLOR = {
    [IDLE]:      'var(--text-med)',
    [LISTENING]: 'var(--accent)',
    [THINKING]:  'var(--orange)',
    [SPEAKING]:  'var(--green)',
  };
  const STATE_COLOR_HEX = {
    [IDLE]:      '#B8BEC7',
    [LISTENING]: '#00D9FF',
    [THINKING]:  '#F59E0B',
    [SPEAKING]:  '#22C55E',
  };
  const BORDER_HEX = '#252A33';
  const PANEL_HEX  = '#111317';

  class VoiceVisualizer {
    constructor(orbCanvas, waveCanvas) {
      this.orb = orbCanvas;
      this.wave = waveCanvas;
      this.octx = orbCanvas.getContext('2d');
      this.wctx = waveCanvas.getContext('2d');

      this._ampTarget = 0;
      this._amp = 0;
      this._waveOffset = 0;
      this._breath = 0;
      this._breathDir = 1;
      this._hue = 190;
      this._state = IDLE;
      this._waveHist = new Array(42).fill(0);
      this._tick = 0;
      this._running = false;
      this._raf = null;
    }

    start() {
      if (this._running) return;
      this._running = true;
      this._loop();
    }

    stop() {
      this._running = false;
      if (this._raf) cancelAnimationFrame(this._raf);
    }

    setState(state) { this._state = state; }
    setAmplitude(target) { this._ampTarget = Math.max(0, Math.min(1, target)); }

    _resize() {
      const dpr = window.devicePixelRatio || 1;
      for (const c of [this.orb, this.wave]) {
        const rect = c.getBoundingClientRect();
        if (rect.width === 0) continue;
        c.width = rect.width * dpr;
        c.height = rect.height * dpr;
      }
    }

    _loop() {
      if (!this._running) return;
      this._resize();
      this._tick++;
      this._amp += (this._ampTarget - this._amp) * 0.15;
      if (this._ampTarget < 0.01) this._ampTarget *= 0.85;
      this._waveOffset += 0.07;
      this._breath += 0.018 * this._breathDir;
      if (this._breath >= 1) this._breathDir = -1;
      else if (this._breath <= 0) this._breathDir = 1;

      const targetHue = { [IDLE]: 190, [LISTENING]: 190, [THINKING]: 32, [SPEAKING]: 150 }[this._state];
      const speed = this._state === IDLE ? 0.15 : (this._state === THINKING ? 0.5 : 0.9);
      this._hue += (targetHue - this._hue) * 0.03;
      if (this._state !== IDLE) this._hue = (this._hue + speed) % 360;

      this._waveHist.push(this._state === LISTENING || this._state === SPEAKING ? this._amp : 0);
      this._waveHist.shift();

      this._drawOrb();
      this._drawWave();

      this._raf = requestAnimationFrame(() => this._loop());
    }

    _drawWave() {
      const c = this.wctx, cv = this.wave;
      const w = cv.width, h = cv.height;
      c.clearRect(0, 0, w, h);
      const mid = h / 2;
      const n = this._waveHist.length;
      const barW = w / n;
      const active = this._state === LISTENING || this._state === SPEAKING;
      const col = active ? STATE_COLOR_HEX[this._state] : BORDER_HEX;
      c.strokeStyle = col;
      c.lineWidth = Math.max(1, barW * 0.5);
      c.lineCap = 'round';
      this._waveHist.forEach((v, i) => {
        const x = i * barW + barW / 2;
        const ampH = Math.max(2, v * (h * 0.42));
        c.beginPath();
        c.moveTo(x, mid - ampH);
        c.lineTo(x, mid + ampH);
        c.stroke();
      });
    }

    _drawOrb() {
      const c = this.octx, cv = this.orb;
      const w = cv.width, h = cv.height;
      if (w < 10 || h < 10) return;
      c.clearRect(0, 0, w, h);
      const cx = w / 2, cy = h / 2;
      const baseR = Math.min(w, h) * 0.24;
      const amp = this._amp;
      const breathScale = 1 + this._breath * 0.05;
      const state = this._state;

      const glowStrength = {
        [IDLE]: 0.10,
        [LISTENING]: 0.22 + amp * 0.25,
        [THINKING]: 0.18 + 0.06 * Math.sin(this._tick * 0.25),
        [SPEAKING]: 0.30 + amp * 0.20,
      }[state];

      for (const [gm, gf] of [[1.9, 0.5], [1.5, 1.0]]) {
        const gr = baseR * gm * breathScale;
        c.fillStyle = Utils.hsvToHex(this._hue, 0.85, Math.min(1, glowStrength * gf));
        c.beginPath();
        c.arc(cx, cy, gr, 0, Math.PI * 2);
        c.fill();
      }

      const jitter = state === THINKING ? 0.05 * Math.sin(this._tick * 0.4) : 0;
      const layers = [
        [0, 3, 1.08], [Math.PI / 2, 4, 1.0], [Math.PI / 1.5, 4, 0.94], [Math.PI / 3, 5, 0.88],
      ];
      for (const [ph, fr, sc] of layers) {
        const ls = sc * breathScale + jitter;
        c.fillStyle = Utils.hsvToHex(this._hue + ph * 20, 0.7, 0.85);
        c.beginPath();
        const n = 100;
        for (let i = 0; i < n; i++) {
          const angle = (2 * Math.PI * i) / n;
          const wobble =
            amp * baseR * 0.38 * Math.sin(fr * angle + this._waveOffset + ph) +
            amp * baseR * 0.16 * Math.sin((fr + 2) * angle - this._waveOffset * 1.3 + ph);
          const r = baseR * ls + wobble;
          const x = cx + r * Math.cos(angle), y = cy + r * Math.sin(angle);
          i === 0 ? c.moveTo(x, y) : c.lineTo(x, y);
        }
        c.closePath();
        c.fill();
      }

      if (state === THINKING) {
        for (let i = 0; i < 8; i++) {
          const a = this._tick * 0.08 + i * (2 * Math.PI / 8);
          const dr = baseR * 1.35;
          const dx = cx + dr * Math.cos(a), dy = cy + dr * Math.sin(a);
          const fade = 0.3 + 0.7 * ((i / 8 + this._tick * 0.02) % 1);
          c.fillStyle = Utils.hsvToHex(this._hue, 0.7, fade);
          c.beginPath();
          c.arc(dx, dy, 3, 0, Math.PI * 2);
          c.fill();
        }
      }

      const coreR = baseR * 0.22 * breathScale + amp * baseR * 0.12;
      c.fillStyle = Utils.hsvToHex(this._hue, 0.8, 0.16);
      c.beginPath(); c.arc(cx, cy, coreR * 2.2, 0, Math.PI * 2); c.fill();
      c.fillStyle = Utils.hsvToHex(this._hue + 30, 0.5, 0.9);
      c.beginPath(); c.arc(cx, cy, coreR * 1.4, 0, Math.PI * 2); c.fill();
      c.fillStyle = Utils.hsvToHex(this._hue, 0.25, 1.0);
      c.beginPath(); c.arc(cx, cy, coreR, 0, Math.PI * 2); c.fill();

      if (state === IDLE && amp < 0.05) {
        const rr = baseR * 0.9 * breathScale;
        c.strokeStyle = BORDER_HEX;
        c.lineWidth = 1;
        c.beginPath(); c.arc(cx, cy, rr, 0, Math.PI * 2); c.stroke();
        for (let i = 0; i < 12; i++) {
          const a = (2 * Math.PI * i) / 12 + this._waveOffset * 0.2;
          const tl = i % 3 === 0 ? 7 : 3;
          c.strokeStyle = i % 3 === 0 ? '#00D9FF' : BORDER_HEX;
          c.beginPath();
          c.moveTo(cx + rr * Math.cos(a), cy + rr * Math.sin(a));
          c.lineTo(cx + (rr + tl) * Math.cos(a), cy + (rr + tl) * Math.sin(a));
          c.stroke();
        }
      }
    }
  }

  return { VoiceVisualizer, IDLE, LISTENING, THINKING, SPEAKING };
})();
