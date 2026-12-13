(() => {
  "use strict";

  const params = new URLSearchParams(window.location.search);
  const isMobileUA = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
  const SURFACE =
    params.get("surface") === "desktop" || typeof window.pywebview !== "undefined"
      ? "desktop"
      : params.get("surface") === "mobile" || isMobileUA
      ? "mobile"
      : "browser";
  document.body.dataset.surface = SURFACE;

  const state = {
    assistantState: "ready",
    statusDetail: "How can I help?",
    audioLevel: 0,
    smoothAudio: 0,
    vad: { rms: 0, threshold: 340, noise_floor: 180, speech_detected: false },
    surfaces: { desktop: 0, browser: 0, mobile: 0, tray: 1 },
    telemetry: null,
    messages: [],
    filteredHistory: [],
    timers: [],
    stopwatch: { running: false, elapsed_sec: 0, started_epoch: null, laps: [] },
    tasks: [],
    notes: [],
    settings: null,
    lan: null,
    catalog: null,
    pendingConfirmation: null,
    pendingFollowup: null,
    cmdHistory: [],
    cmdHistoryIdx: -1,
    compactMode: false,
    alwaysOnTop: false,
    paletteItems: [],
    paletteSelected: 0,
    eventSource: null,
    pointerX: 0,
    pointerY: 0,
    filterTimer: null,
  };

  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  // -------------------------------------------------------------------------
  // API & Toasts
  // -------------------------------------------------------------------------

  async function api(path, body = null) {
    const opts = body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : { method: "GET" };
    const resp = await fetch(path, opts);
    if (resp.status === 401) {
      $("pin-gate").classList.remove("hidden");
      $("pin-input").focus();
      throw new Error("AUTH_REQUIRED");
    }
    return resp.json();
  }

  function toast(msg) {
    const stack = $("toast-stack");
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s";
      setTimeout(() => el.remove(), 260);
    }, 2600);
  }

  async function sendCommand(command) {
    const cleaned = String(command || "").trim();
    if (!cleaned) return;
    state.cmdHistory.unshift(cleaned);
    if (state.cmdHistory.length > 60) state.cmdHistory.pop();
    state.cmdHistoryIdx = -1;
    setCaption(cleaned, "Thinking...");
    await api("/api/command", { command: cleaned, source: SURFACE });
  }

  function setCaption(main, sub = null) {
    const cap = $("live-caption");
    if (main) cap.textContent = main;
    if (sub !== null) $("sub-caption").textContent = sub;
  }

  // -------------------------------------------------------------------------
  // GPU WebGL 3D Volumetric Liquid-Plasma & Fresnel Sphere + Precision HUD Ring
  // -------------------------------------------------------------------------

  const STATE_RGB = {
    ready: [0.55, 0.78, 1.0],
    listening: [0.22, 0.92, 0.68],
    recognizing: [0.56, 0.68, 1.0],
    processing: [0.64, 0.58, 1.0],
    speaking: [1.0, 0.74, 0.28],
    standby: [0.74, 0.52, 0.98],
    awaiting_confirmation: [1.0, 0.42, 0.52],
    awaiting_reply: [1.0, 0.42, 0.52],
  };

  const VERT_SRC = `
    attribute vec2 a_pos;
    varying vec2 v_uv;
    void main() {
      v_uv = a_pos;
      gl_Position = vec4(a_pos, 0.0, 1.0);
    }
  `;

  const FRAG_SRC = `
    precision highp float;
    varying vec2 v_uv;
    uniform float u_time;
    uniform float u_audio;
    uniform vec2 u_mouse;
    uniform vec3 u_color;

    // 3D Simplex Noise (Ashima Arts)
    vec4 permute(vec4 x){ return mod(((x*34.0)+1.0)*x, 289.0); }
    vec4 taylorInvSqrt(vec4 r){ return 1.79284291400159 - 0.85373472095314 * r; }

    float snoise(vec3 v){
      const vec2 C = vec2(1.0/6.0, 1.0/3.0);
      const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
      vec3 i  = floor(v + dot(v, C.yyy));
      vec3 x0 = v - i + dot(i, C.xxx);
      vec3 g = step(x0.yzx, x0.xyz);
      vec3 l = 1.0 - g;
      vec3 i1 = min(g.xyz, l.zxy);
      vec3 i2 = max(g.xyz, l.zxy);
      vec3 x1 = x0 - i1 + C.xxx;
      vec3 x2 = x0 - i2 + C.yyy;
      vec3 x3 = x0 - D.yyy;
      i = mod(i, 289.0);
      vec4 p = permute(permute(permute(
                i.z + vec4(0.0, i1.z, i2.z, 1.0))
              + i.y + vec4(0.0, i1.y, i2.y, 1.0))
              + i.x + vec4(0.0, i1.x, i2.x, 1.0));
      float n_ = 1.0/7.0;
      vec3 ns = n_ * D.wyz - D.xzx;
      vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
      vec4 x_ = floor(j * ns.z);
      vec4 y_ = floor(j - 7.0 * x_);
      vec4 x = x_ * ns.x + ns.yyyy;
      vec4 y = y_ * ns.x + ns.yyyy;
      vec4 h = 1.0 - abs(x) - abs(y);
      vec4 b0 = vec4(x.xy, y.xy);
      vec4 b1 = vec4(x.zw, y.zw);
      vec4 s0 = floor(b0)*2.0 + 1.0;
      vec4 s1 = floor(b1)*2.0 + 1.0;
      vec4 sh = -step(h, vec4(0.0));
      vec4 a0 = b0.xzyw + s0.xzyw*sh.xxyy;
      vec4 a1 = b1.xzyw + s1.xzyw*sh.zzww;
      vec3 p0 = vec3(a0.xy,h.x);
      vec3 p1 = vec3(a0.zw,h.y);
      vec3 p2 = vec3(a1.xy,h.z);
      vec3 p3 = vec3(a1.zw,h.w);
      vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
      p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
      vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
      m = m * m;
      return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
    }

    mat2 rot(float a) {
      float c = cos(a), s = sin(a);
      return mat2(c, -s, s, c);
    }

    float mapSphere(vec3 p) {
      vec3 q = p;
      q.xz *= rot(u_time * 0.24 + u_mouse.x * 0.7);
      q.yz *= rot(u_mouse.y * 0.55 + sin(u_time * 0.18) * 0.14);
      float n1 = snoise(q * 1.25 + vec3(0.0, u_time * 0.32, u_time * 0.16));
      float n2 = snoise(q * 2.4 - vec3(u_time * 0.38, 0.0, u_time * 0.18));
      float energy = clamp(u_audio, 0.0, 0.75);
      float disp = (n1 * 0.044 + n2 * 0.012) * (0.75 + energy * 1.45);
      float baseR = 0.64 + energy * 0.045;
      return length(p) - (baseR + disp);
    }

    vec3 calcNormal(vec3 p) {
      vec2 e = vec2(0.0025, 0.0);
      return normalize(vec3(
        mapSphere(p + e.xyy) - mapSphere(p - e.xyy),
        mapSphere(p + e.yxy) - mapSphere(p - e.yxy),
        mapSphere(p + e.yyx) - mapSphere(p - e.yyx)
      ));
    }

    void main() {
      vec2 uv = v_uv;
      vec3 ro = vec3(0.0, 0.0, 2.25);
      vec3 rd = normalize(vec3(uv, -1.78));

      // Soft outer atmospheric halo even outside silhouette
      float radial = length(uv);
      float outerHalo = exp(-radial * 3.2) * (0.28 + u_audio * 0.35);

      float t = 0.0;
      float hit = 0.0;
      for (int i = 0; i < 48; i++) {
        vec3 p = ro + rd * t;
        float d = mapSphere(p);
        if (d < 0.002) { hit = 1.0; break; }
        if (t > 3.6) break;
        t += d * 0.85;
      }

      vec3 col = u_color * outerHalo;
      float alpha = clamp(outerHalo * 1.35, 0.0, 1.0);

      if (hit > 0.5) {
        vec3 p = ro + rd * t;
        vec3 n = calcNormal(p);
        vec3 v = -rd;

        // Physically-inspired studio key + rim + subsurface lighting
        vec3 keyDir = normalize(vec3(0.65 + u_mouse.x * 0.5, 0.78 - u_mouse.y * 0.4, 0.85));
        vec3 fillDir = normalize(vec3(-0.75, -0.45, 0.5));

        float fresnel = pow(1.0 - max(dot(n, v), 0.0), 3.1);
        float keyDiff = max(dot(n, keyDir), 0.0);
        float fillDiff = max(dot(n, fillDir), 0.0);

        vec3 hKey = normalize(keyDir + v);
        float specSharp = pow(max(dot(n, hKey), 0.0), 84.0);
        float specBroad = pow(max(dot(n, hKey), 0.0), 16.0);

        // Internal swirling plasma vein depth
        vec3 q = p;
        q.xz *= rot(u_time * 0.32);
        float plasma = 0.5 + 0.5 * snoise(q * 2.5 + n * 0.65 - vec3(0.0, u_time * 0.42, 0.0));
        float iris = 0.5 + 0.5 * sin(plasma * 6.2831 + fresnel * 3.5 + u_time * 0.6);

        vec3 darkGlass = vec3(0.04, 0.05, 0.08);
        vec3 accentShift = mix(u_color, vec3(0.95, 0.97, 1.0), iris * 0.42);

        vec3 surfaceCol = darkGlass * (0.65 + 0.55 * keyDiff);
        // Subsurface glowing liquid veins
        surfaceCol += accentShift * pow(plasma, 2.2) * (0.42 + u_audio * 0.55);
        // Crisp Fresnel holographic glass rim
        surfaceCol += mix(u_color, vec3(1.0), 0.35) * fresnel * (1.25 + u_audio * 0.7);
        // Subtle cool fill light on lower hemisphere
        surfaceCol += u_color * fillDiff * 0.18;
        // Studio specular reflections
        surfaceCol += vec3(1.0) * specSharp * 0.92;
        surfaceCol += mix(u_color, vec3(1.0), 0.55) * specBroad * 0.24;

        col = surfaceCol;
        alpha = 1.0;
      }

      // Smooth vignette fade at canvas edges so there's never a box seam
      float edgeMask = 1.0 - smoothstep(0.76, 0.99, radial);
      gl_FragColor = vec4(col * edgeMask, alpha * edgeMask);
    }
  `;

  function start3DWebGLCore() {
    const glCanvas = $("gl-orb");
    const hudCanvas = $("hud-ring");
    const hudCtx = hudCanvas.getContext("2d");

    const gl = glCanvas.getContext("webgl", { alpha: true, antialias: true, premultipliedAlpha: false });
    let prog = null, locTime, locAudio, locMouse, locColor;

    if (gl) {
      const compile = (type, src) => {
        const sh = gl.createShader(type);
        gl.shaderSource(sh, src);
        gl.compileShader(sh);
        if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
          console.warn("Shader error:", gl.getShaderInfoLog(sh));
          return null;
        }
        return sh;
      };
      const vs = compile(gl.VERTEX_SHADER, VERT_SRC);
      const fs = compile(gl.FRAGMENT_SHADER, FRAG_SRC);
      if (vs && fs) {
        prog = gl.createProgram();
        gl.attachShader(prog, vs);
        gl.attachShader(prog, fs);
        gl.linkProgram(prog);
        if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {
          gl.useProgram(prog);
          const buf = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buf);
          gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 1,-1, -1,1, 1,1]), gl.STATIC_DRAW);
          const posLoc = gl.getAttribLocation(prog, "a_pos");
          gl.enableVertexAttribArray(posLoc);
          gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0);
          locTime = gl.getUniformLocation(prog, "u_time");
          locAudio = gl.getUniformLocation(prog, "u_audio");
          locMouse = gl.getUniformLocation(prog, "u_mouse");
          locColor = gl.getUniformLocation(prog, "u_color");
        } else {
          prog = null;
        }
      }
    }

    let curColor = [0.55, 0.78, 1.0];
    let curMX = 0, curMY = 0;
    const startTs = performance.now();

    function drawPrecisionHUD(elapsed, energy, rgb) {
      const w = hudCanvas.width, h = hudCanvas.height;
      const cx = w / 2, cy = h / 2;
      hudCtx.clearRect(0, 0, w, h);

      const r = Math.round(rgb[0] * 255);
      const g = Math.round(rgb[1] * 255);
      const b = Math.round(rgb[2] * 255);

      // Subtle precision Swiss/Nothing tick dial ring around the 3D sphere
      const dialR = w * 0.425 + energy * 10;
      const ticks = 72;
      hudCtx.save();
      hudCtx.translate(cx, cy);
      hudCtx.rotate(elapsed * (state.assistantState === "processing" ? 0.55 : 0.06));
      for (let i = 0; i < ticks; i++) {
        const major = i % 6 === 0;
        const a = (i / ticks) * Math.PI * 2;
        const len = major ? 7 : 3;
        const alpha = major ? 0.22 + energy * 0.25 : 0.08 + energy * 0.12;
        hudCtx.strokeStyle = `rgba(${r},${g},${b},${alpha.toFixed(3)})`;
        hudCtx.lineWidth = major ? 1.5 : 1;
        hudCtx.beginPath();
        hudCtx.moveTo(Math.cos(a) * dialR, Math.sin(a) * dialR);
        hudCtx.lineTo(Math.cos(a) * (dialR + len), Math.sin(a) * (dialR + len));
        hudCtx.stroke();
      }

      // Live audio energy arc sweep
      if (energy > 0.05) {
        hudCtx.beginPath();
        hudCtx.arc(0, 0, dialR - 6, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, energy * 1.4));
        hudCtx.strokeStyle = `rgba(${r},${g},${b},${Math.min(0.75, 0.25 + energy)})`;
        hudCtx.lineWidth = 2;
        hudCtx.stroke();
      }
      hudCtx.restore();
    }

    function frame(now) {
      const elapsed = (now - startTs) * 0.001;
      const targetRGB = STATE_RGB[state.assistantState] || STATE_RGB.ready;
      curColor[0] += (targetRGB[0] - curColor[0]) * 0.05;
      curColor[1] += (targetRGB[1] - curColor[1]) * 0.05;
      curColor[2] += (targetRGB[2] - curColor[2]) * 0.05;

      const targetAudio =
        state.assistantState === "listening" || state.vad.speech_detected
          ? Math.max(0.24, state.audioLevel * 1.35)
          : state.assistantState === "speaking"
          ? 0.28 + Math.abs(Math.sin(elapsed * 4.2)) * 0.34
          : state.assistantState === "processing" || state.assistantState === "recognizing"
          ? 0.24
          : state.audioLevel * 0.25;

      state.smoothAudio += (targetAudio - state.smoothAudio) * 0.12;
      curMX += (state.pointerX - curMX) * 0.06;
      curMY += (state.pointerY - curMY) * 0.06;

      if (gl && prog) {
        gl.viewport(0, 0, glCanvas.width, glCanvas.height);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.uniform1f(locTime, elapsed);
        gl.uniform1f(locAudio, state.smoothAudio);
        gl.uniform2f(locMouse, curMX, curMY);
        gl.uniform3f(locColor, curColor[0], curColor[1], curColor[2]);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }

      drawPrecisionHUD(elapsed, state.smoothAudio, curColor);
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  // -------------------------------------------------------------------------
  // Drawers & Overlays
  // -------------------------------------------------------------------------

  function closeAllDrawers() {
    $("history-scrim").classList.add("hidden");
    $("deck-scrim").classList.add("hidden");
    $("phone-scrim").classList.add("hidden");
    $("palette-modal").classList.add("hidden");
  }

  function openDeck(tab = "system") {
    closeAllDrawers();
    $("deck-scrim").classList.remove("hidden");
    switchDeckTab(tab);
  }

  function switchDeckTab(tab) {
    document.querySelectorAll("#deck-tabs .d-tab").forEach((b) => b.classList.toggle("active", b.dataset.dtab === tab));
    document.querySelectorAll(".d-pane").forEach((p) => p.classList.toggle("active", p.id === `dtab-${tab}`));
  }

  function setCompactMode(enabled) {
    state.compactMode = Boolean(enabled);
    document.body.classList.toggle("compact-hud", state.compactMode);
    $("btn-compact")?.classList.toggle("active", state.compactMode);
    if (state.compactMode) closeAllDrawers();
  }
  window.__scaiSetCompact = setCompactMode;

  // -------------------------------------------------------------------------
  // Real-Time SSE Sync
  // -------------------------------------------------------------------------

  function connectSSE() {
    if (state.eventSource) state.eventSource.close();
    const es = new EventSource(`/api/events?surface=${encodeURIComponent(SURFACE)}`);
    state.eventSource = es;

    es.addEventListener("state", (e) => {
      const d = JSON.parse(e.data);
      updateAssistantState(d.state, d.detail);
    });

    es.addEventListener("audio_level", (e) => {
      const d = JSON.parse(e.data);
      state.audioLevel = Number(d.level || 0);
      state.vad = {
        rms: Number(d.rms || 0),
        threshold: Number(d.threshold || 340),
        noise_floor: Number(d.noise_floor || 180),
        speech_detected: Boolean(d.speech_detected),
      };
      renderVAD();
    });

    es.addEventListener("voice_filtered", (e) => {
      const d = JSON.parse(e.data);
      state.filteredHistory.push(d);
      if (state.filteredHistory.length > 25) state.filteredHistory.shift();
      renderFiltered();
      const island = $("island-filter");
      $("island-filter-text").textContent = `Ignored: "${d.transcript.slice(0, 32)}${d.transcript.length > 32 ? "…" : ""}"`;
      island.classList.remove("hidden");
      clearTimeout(state.filterTimer);
      state.filterTimer = setTimeout(() => island.classList.add("hidden"), 3800);
    });

    es.addEventListener("surfaces", (e) => {
      state.surfaces = JSON.parse(e.data);
      renderSurfaces();
    });

    es.addEventListener("telemetry", (e) => {
      state.telemetry = JSON.parse(e.data);
      renderTelemetry();
    });

    es.addEventListener("message", (e) => {
      const msg = JSON.parse(e.data);
      state.messages.push(msg);
      if (state.messages.length > 200) state.messages.shift();
      appendHistoryMsg(msg);
      if (msg.role === "assistant") {
        const clean = msg.text.length > 160 ? msg.text.slice(0, 158) + "…" : msg.text;
        setCaption(clean, msg.kind === "alert" ? "Alert" : "SCAI");
      } else if (msg.role === "user") {
        setCaption(msg.text, `You · ${(msg.source || "UI").toUpperCase()}`);
      }
    });

    es.addEventListener("messages_cleared", () => {
      state.messages = [];
      $("stream-list").innerHTML = "";
      setCaption("How can I help?", "Tap the sphere, press Ctrl Space, or type below");
    });

    es.addEventListener("timers", (e) => { state.timers = JSON.parse(e.data).timers || []; renderTimers(); });
    es.addEventListener("stopwatch", (e) => { state.stopwatch = JSON.parse(e.data); renderStopwatch(); });
    es.addEventListener("tasks", (e) => { state.tasks = JSON.parse(e.data).tasks || []; renderTasks(); });
    es.addEventListener("notes", (e) => { state.notes = JSON.parse(e.data).notes || []; renderNotes(); });
    es.addEventListener("settings", (e) => { state.settings = JSON.parse(e.data); renderSettings(); });
    es.addEventListener("lan", (e) => { state.lan = JSON.parse(e.data); renderLAN(); });
    es.addEventListener("confirmation", (e) => { const d = JSON.parse(e.data); state.pendingConfirmation = d.cleared ? null : d; renderConfirmation(); });
    es.addEventListener("followup", (e) => { const d = JSON.parse(e.data); state.pendingFollowup = d.cleared ? null : d; renderFollowup(); });
    es.addEventListener("alert", (e) => toast(JSON.parse(e.data).message || "Timer finished"));

    es.onerror = () => {
      es.close();
      setTimeout(() => bootstrap().catch(() => setTimeout(connectSSE, 2000)), 1500);
    };
  }

  // -------------------------------------------------------------------------
  // Rendering
  // -------------------------------------------------------------------------

  function updateAssistantState(st, detail) {
    state.assistantState = st || "ready";
    document.body.dataset.state = state.assistantState;
    const labels = {
      ready: "Ready",
      listening: "Listening",
      recognizing: "Thinking",
      processing: "Running",
      speaking: "Speaking",
      standby: "Standby",
      awaiting_confirmation: "Confirm",
      awaiting_reply: "Listening",
    };
    $("state-text").textContent = labels[state.assistantState] || "Ready";
    if (state.assistantState === "listening") setCaption(detail || "Listening…", "Speak your command");
    else if (state.assistantState === "recognizing") setCaption("Checking intent…", "Filtering ambient noise");
    else if (detail && state.assistantState === "standby") setCaption("Standing by", "Say 'Sky' or 'Hey Sky' anytime");

    const showGate =
      state.settings?.voice_mode === "continuous" ||
      state.settings?.voice_mode === "standby" ||
      state.assistantState === "listening";
    $("gate-hairline").classList.toggle("hidden", !showGate);
  }

  function renderVAD() {
    const { rms, threshold, noise_floor, speech_detected } = state.vad;
    const maxS = Math.max(2400, threshold * 2.4);
    const rmsPct = Math.min(100, (rms / maxS) * 100);
    const gatePct = Math.min(95, Math.max(5, (threshold / maxS) * 100));

    $("gate-fill").style.width = `${rmsPct.toFixed(1)}%`;
    $("gate-fill").classList.toggle("voiced", speech_detected);
    $("gate-mark").style.left = `${gatePct.toFixed(1)}%`;

    $("studio-vad-fill").style.width = `${rmsPct.toFixed(1)}%`;
    $("studio-vad-fill").classList.toggle("voiced", speech_detected);
    $("studio-vad-pin").style.left = `${gatePct.toFixed(1)}%`;
    $("studio-vad-stats").textContent = `${speech_detected ? "Voice" : "Silence"} · Floor ${Math.round(noise_floor)} · Gate ${Math.round(threshold)}`;
  }

  function renderSurfaces() {
    const s = state.surfaces;
    $("rt-tray-cnt").textContent = s.tray ? "On" : "Off";
    $("rt-desktop-cnt").textContent = String(s.desktop || 0);
    $("rt-browser-cnt").textContent = String(s.browser || 0);
    $("rt-mobile-cnt").textContent = String(s.mobile || 0);
  }

  function setDial(arcId, pct) {
    const circ = 182.2;
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    $(arcId).style.strokeDashoffset = (circ * (1 - clamped / 100)).toFixed(1);
  }

  function renderTelemetry() {
    const t = state.telemetry;
    if (!t) return;
    $("sys-cpu-val").textContent = `${Math.round(t.cpu_percent)}%`;
    setDial("arc-cpu", t.cpu_percent);

    $("sys-ram-val").textContent = `${Math.round(t.ram_percent)}%`;
    $("sys-ram-detail").textContent = `${t.ram_used_gb}/${t.ram_total_gb}G`;
    setDial("arc-ram", t.ram_percent);

    if (t.battery?.present) {
      $("sys-bat-val").textContent = `${t.battery.percent}%`;
      $("sys-bat-detail").textContent = t.battery.plugged ? "Charging" : "Battery";
      setDial("arc-bat", t.battery.percent);
    } else {
      $("sys-bat-val").textContent = "AC";
      $("sys-bat-detail").textContent = "Power";
      setDial("arc-bat", 100);
    }

    $("sys-disk-detail").textContent = `Disk ${t.disk_free_gb} GB free`;
    $("net-local-ip").textContent = t.local_ip || "--";
  }

  function appendHistoryMsg(msg) {
    const list = $("stream-list");
    const div = document.createElement("div");
    div.className = `hist-msg ${msg.role === "user" ? "user" : ""}`;
    div.innerHTML = `<div class="hist-meta"><span>${esc(msg.role === "user" ? (msg.source || "YOU").toUpperCase() : "SCAI")}</span><span>${esc(msg.time_str || "")}</span></div><div>${esc(msg.text)}</div>`;
    list.appendChild(div);
    list.scrollTop = list.scrollHeight;
  }

  function fmtCountdown(sec) {
    const s = Math.max(0, Math.ceil(sec));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    const p = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${p(h)}:${p(m)}:${p(r)}` : `${p(m)}:${p(r)}`;
  }

  function renderTimers() {
    const island = $("island-timer");
    const stack = $("timers-list");
    const now = Date.now() / 1000;

    if (!state.timers.length) {
      island.classList.add("hidden");
      stack.innerHTML = "";
      return;
    }

    // Dynamic Island shows the soonest active timer
    const soonest = [...state.timers].sort((a, b) => a.ends_at - b.ends_at)[0];
    island.classList.remove("hidden");
    $("island-timer-label").textContent = soonest.label;
    $("island-timer-rem").textContent = fmtCountdown(soonest.ends_at - now);
    $("island-timer-cancel").onclick = () => api("/api/timers/cancel", { id: soonest.id });

    stack.innerHTML = "";
    state.timers.forEach((t) => {
      const row = document.createElement("div");
      row.className = "timer-row";
      row.innerHTML = `<span>${esc(t.label)}</span><div class="drawer-tools"><strong class="mono">${fmtCountdown(t.ends_at - now)}</strong><button class="btn-ghost-sm">&times;</button></div>`;
      row.querySelector("button").onclick = () => api("/api/timers/cancel", { id: t.id });
      stack.appendChild(row);
    });
  }

  function fmtSW(sec) {
    const cs = Math.floor(Math.max(0, sec) * 100) % 100;
    const tot = Math.floor(Math.max(0, sec));
    const s = tot % 60, m = Math.floor(tot / 60);
    const p = (n) => String(n).padStart(2, "0");
    return `${p(m)}:${p(s)}.${p(cs)}`;
  }

  function renderStopwatch() {
    const sw = state.stopwatch;
    const elapsed = sw.running && sw.started_epoch ? Date.now() / 1000 - sw.started_epoch : sw.elapsed_sec;
    const txt = fmtSW(elapsed);
    $("sw-display").textContent = txt;
    $("island-sw-val").textContent = txt;
    $("island-sw-toggle").textContent = sw.running ? "Pause" : "Resume";
    $("island-sw").classList.toggle("hidden", !sw.running && sw.elapsed_sec <= 0);
  }

  function renderTasks() {
    $("tasks-count-pill").textContent = String(state.tasks.length);
    const ul = $("tasks-list");
    ul.innerHTML = "";
    state.tasks.forEach((t, idx) => {
      const li = document.createElement("li");
      li.innerHTML = `<span>${esc(t)}</span><button class="btn-ghost-sm">Done</button>`;
      li.querySelector("button").onclick = () => api("/api/tasks", { action: "remove", index: idx });
      ul.appendChild(li);
    });
  }

  function renderNotes() {
    $("notes-count-pill").textContent = String(state.notes.length);
    const ul = $("notes-list");
    ul.innerHTML = "";
    [...state.notes].reverse().forEach((n) => {
      const li = document.createElement("li");
      li.innerHTML = `<span>${esc(n.text)}</span><button class="btn-ghost-sm">&times;</button>`;
      li.querySelector("button").onclick = () => api("/api/notes", { action: "delete", index: n.index });
      ul.appendChild(li);
    });
  }

  function renderSettings() {
    const s = state.settings;
    if (!s) return;
    $("btn-tts-mute")?.classList.toggle("muted-on", Boolean(s.tts_muted));

    const pill = $("btn-voice-mode");
    const modeNames = { manual: "Push", standby: "Wake", continuous: "Hands-Free" };
    $("voice-mode-label").textContent = modeNames[s.voice_mode] || "Push";
    pill.classList.toggle("live-handsfree", s.voice_mode === "continuous");
    pill.classList.toggle("live-wake", s.voice_mode === "standby");

    const showGate = s.voice_mode === "continuous" || s.voice_mode === "standby" || state.assistantState === "listening";
    $("gate-hairline").classList.toggle("hidden", !showGate);

    if (s.voices?.length) {
      $("set-voice").innerHTML = s.voices.map((v) => `<option value="${v.index}">${esc(v.short_name)}</option>`).join("");
      $("set-voice").value = String(s.voice_index);
    }
    $("set-voice-guard").value = s.voice_guard || "smart";
    $("set-vad-sens").value = s.vad_sensitivity ?? 2.4;
    $("set-vad-sens-val").textContent = `${Number(s.vad_sensitivity ?? 2.4).toFixed(1)}×`;
    $("set-vad-min").value = s.vad_min_rms ?? 340;
    $("set-vad-min-val").textContent = String(s.vad_min_rms ?? 340);
    $("set-rate").value = s.speech_rate;
    $("set-rate-val").textContent = `${s.speech_rate} WPM`;
    $("set-sfx").checked = Boolean(s.sfx_enabled);
    $("set-mute").checked = Boolean(s.tts_muted);
    $("set-greet").checked = Boolean(s.auto_greet);
  }

  function renderFiltered() {
    const el = $("filtered-history-list");
    if (!state.filteredHistory.length) {
      el.innerHTML = `<div class="empty-note">None yet — silence &amp; bystander talk appear here.</div>`;
      return;
    }
    el.innerHTML = [...state.filteredHistory]
      .reverse()
      .map((f) => `<div class="filt-item"><span class="mono">${esc(f.time_str)}</span> "${esc(f.transcript)}"</div>`)
      .join("");
  }

  function renderLAN() {
    const l = state.lan;
    if (!l) return;
    $("lan-toggle").checked = Boolean(l.enabled);
    $("lan-toggle-label").textContent = l.enabled ? "Active on Wi-Fi" : "Localhost only";
    $("lan-pip").classList.toggle("hidden", !l.enabled);
    $("qr-locked-mask").classList.toggle("hidden", Boolean(l.enabled));
    if (l.pin) $("lan-pin-display").textContent = l.pin;
    $("lan-url-display").textContent = l.lan_url || "--";
    if (l.firewall_cmd) $("lan-fw-cmd").textContent = l.firewall_cmd;
    if (SURFACE !== "mobile") $("lan-qr-img").src = `/api/lan/qr.svg?t=${Date.now()}`;
  }

  function renderLaunchpad() {
    const cat = state.catalog;
    if (!cat) return;
    const q = ($("launchpad-filter").value || "").toLowerCase().trim();

    const fillChips = (id, list, labelFn, runFn) => {
      const box = $(id);
      box.innerHTML = "";
      list
        .filter((x) => !q || labelFn(x).toLowerCase().includes(q))
        .slice(0, 28)
        .forEach((x) => {
          const b = document.createElement("button");
          b.className = "l-chip";
          b.textContent = labelFn(x);
          b.onclick = () => { runFn(x); closeAllDrawers(); };
          box.appendChild(b);
        });
    };

    const toolsAndFolders = [...cat.windows_tools, ...cat.user_folders];
    fillChips("grid-windows-tools", toolsAndFolders, (t) => t.name, (t) => sendCommand(t.trigger));
    fillChips("grid-websites", cat.websites, (w) => w.name, (w) => sendCommand(w.trigger));
    fillChips(
      "grid-desktop-apps",
      cat.desktop_apps,
      (a) => a.name,
      (a) => sendCommand(`open ${a.key.replace("_", " ")}`)
    );
  }

  function renderConfirmation() {
    const box = $("confirm-island");
    if (!state.pendingConfirmation) return box.classList.add("hidden");
    $("confirm-prompt").textContent = state.pendingConfirmation.prompt;
    box.classList.remove("hidden");
  }

  function renderFollowup() {
    const b = $("followup-banner");
    if (!state.pendingFollowup) {
      b.classList.add("hidden");
      $("command-input").placeholder = "Ask SCAI anything...";
      return;
    }
    $("followup-prompt").textContent = state.pendingFollowup.prompt;
    b.classList.remove("hidden");
    $("command-input").placeholder = "Type your reply...";
    $("command-input").focus();
  }

  // -------------------------------------------------------------------------
  // Voice Trigger (Phone Mic Web Speech API OR Laptop Mic)
  // -------------------------------------------------------------------------

  function triggerVoice() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SURFACE === "mobile" && SpeechRec) {
      const btn = $("btn-mic-bar");
      const rec = new SpeechRec();
      rec.lang = state.settings?.recognition_language || "en-US";
      rec.interimResults = false;
      btn.classList.add("recording");
      setCaption("Listening on phone…", "Speak now");
      rec.onresult = (ev) => {
        const text = ev.results?.[0]?.[0]?.transcript || "";
        if (text) sendCommand(text);
      };
      rec.onend = () => btn.classList.remove("recording");
      try { rec.start(); return; } catch (_) { btn.classList.remove("recording"); }
    }
    api("/api/voice/listen", { source: SURFACE });
  }

  // -------------------------------------------------------------------------
  // Raycast Ctrl+K Command Palette (with Instant Live Math!)
  // -------------------------------------------------------------------------

  function buildPaletteIndex() {
    const items = [
      { title: "Control Center — System & Media", sub: "CPU, RAM, Volume, Brightness, Power", run: () => openDeck("system") },
      { title: "Focus — Timers, Tasks & Notes", sub: "Stopwatch, Pomodoro, To-Do", run: () => openDeck("focus") },
      { title: "Apps & Web Launcher", sub: "Windows tools, folders & websites", run: () => openDeck("launch") },
      { title: "Voice Gate & Noise Calibration", sub: "Smart Intent Filter & Voice Settings", run: () => openDeck("voice") },
      { title: "Pair Phone (QR & 6-Digit PIN)", sub: "Connect your phone over Wi-Fi", run: () => { closeAllDrawers(); $("phone-scrim").classList.remove("hidden"); } },
      { title: "Snap Display Window Left", sub: "Snap SCAI popup left half", run: () => sendCommand("snap popup left") },
      { title: "Snap Display Window Right", sub: "Snap SCAI popup right half", run: () => sendCommand("snap popup right") },
      { title: "Float / Center Display Window", sub: "Center SCAI popup window", run: () => sendCommand("center popup") },
      { title: "Close Display Window", sub: "Destroy SCAI popup window", run: () => sendCommand("close popup") },
      { title: "Recalibrate Room Noise Floor", sub: "Tune ambient silence gate", run: () => api("/api/voice/calibrate", {}) },
    ];
    if (state.catalog) {
      (state.catalog.command_catalog || []).forEach((g) =>
        g.commands.forEach((c) => items.push({ title: c.cmd, sub: c.desc, run: () => sendCommand(c.cmd) }))
      );
      (state.catalog.windows_tools || []).forEach((t) =>
        items.push({ title: `Open ${t.name}`, sub: t.target, run: () => sendCommand(t.trigger) })
      );
      (state.catalog.websites || []).forEach((w) =>
        items.push({ title: `Open ${w.name}`, sub: w.url, run: () => sendCommand(w.trigger) })
      );
    }
    state.paletteItems = items;
  }

  let mathTimer = null;
  function openPalette() {
    closeAllDrawers();
    $("palette-modal").classList.remove("hidden");
    $("palette-input").value = "";
    $("palette-math").classList.add("hidden");
    state.paletteSelected = 0;
    renderPalette("");
    $("palette-input").focus();
  }

  function renderPalette(query) {
    const q = query.trim();
    const low = q.toLowerCase();

    // Live math preview when typing numbers/operators
    clearTimeout(mathTimer);
    if (/\d/.test(q) && /[+\-*/^%]|\b(plus|minus|times|percent|root)\b/.test(low)) {
      mathTimer = setTimeout(async () => {
        try {
          const r = await api("/api/tools/math", { expr: q });
          if (r.ok) {
            $("palette-math").textContent = `= ${r.result}`;
            $("palette-math").classList.remove("hidden");
          } else {
            $("palette-math").classList.add("hidden");
          }
        } catch (_) {}
      }, 140);
    } else {
      $("palette-math").classList.add("hidden");
    }

    const hits = state.paletteItems
      .filter((it) => !low || it.title.toLowerCase().includes(low) || it.sub.toLowerCase().includes(low))
      .slice(0, 10);
    const box = $("palette-results");
    box.innerHTML = "";
    if (!hits.length) {
      const row = document.createElement("div");
      row.className = "pal-row selected";
      row.innerHTML = `<div><div>Run "${esc(q)}"</div><div class="pal-sub">Send directly to SCAI</div></div>`;
      row.onclick = () => { closeAllDrawers(); sendCommand(q); };
      box.appendChild(row);
      return;
    }
    if (state.paletteSelected >= hits.length) state.paletteSelected = 0;
    hits.forEach((it, idx) => {
      const row = document.createElement("div");
      row.className = `pal-row${idx === state.paletteSelected ? " selected" : ""}`;
      row.innerHTML = `<div><div>${esc(it.title)}</div><div class="pal-sub">${esc(it.sub)}</div></div>`;
      row.onclick = () => { closeAllDrawers(); it.run(); };
      box.appendChild(row);
    });
  }

  function updateAutocomplete(val) {
    const pop = $("autocomplete-list");
    const q = val.toLowerCase().trim();
    if (!q || q.length < 2 || state.pendingFollowup) return pop.classList.add("hidden");
    const hits = [];
    (state.catalog?.command_catalog || []).forEach((g) =>
      g.commands.forEach((c) => {
        if (c.cmd.toLowerCase().includes(q) || c.desc.toLowerCase().includes(q)) hits.push(c);
      })
    );
    const top = hits.slice(0, 5);
    if (!top.length) return pop.classList.add("hidden");
    pop.innerHTML = top
      .map((c) => `<div class="ac-row" data-cmd="${esc(c.cmd)}"><span>${esc(c.cmd)}</span><span class="pal-sub">${esc(c.desc)}</span></div>`)
      .join("");
    pop.querySelectorAll(".ac-row").forEach((r) => {
      r.addEventListener("mousedown", (e) => {
        e.preventDefault();
        $("command-input").value = r.dataset.cmd;
        pop.classList.add("hidden");
        $("command-input").focus();
      });
    });
    pop.classList.remove("hidden");
  }

  // -------------------------------------------------------------------------
  // Event Binding
  // -------------------------------------------------------------------------

  function bindEvents() {
    // Pointer parallax for 3D WebGL Sphere
    document.addEventListener("pointermove", (e) => {
      state.pointerX = (e.clientX / window.innerWidth - 0.5) * 2;
      state.pointerY = (e.clientY / window.innerHeight - 0.5) * 2;
    });

    // PIN Unlock
    $("pin-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("pin-error").classList.add("hidden");
      const resp = await fetch("/api/auth/pin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: $("pin-input").value.trim() }),
      });
      if (resp.ok) {
        $("pin-gate").classList.add("hidden");
        toast("Paired");
        bootstrap();
      } else {
        $("pin-error").classList.remove("hidden");
      }
    });

    // Drawer open / close
    $("btn-history-toggle").onclick = () => { closeAllDrawers(); $("history-scrim").classList.remove("hidden"); };
    $("btn-open-deck").onclick = () => openDeck("system");
    $("chip-open-apps").onclick = () => openDeck("launch");
    $("btn-phone-sheet").onclick = () => { closeAllDrawers(); $("phone-scrim").classList.remove("hidden"); renderLAN(); };
    $("btn-palette").onclick = openPalette;

    document.querySelectorAll("[data-close-drawers]").forEach((b) => (b.onclick = closeAllDrawers));
    ["history-scrim", "deck-scrim", "phone-scrim", "palette-modal"].forEach((id) => {
      $(id).addEventListener("click", (e) => { if (e.target.id === id) closeAllDrawers(); });
    });
    document.querySelectorAll("#deck-tabs .d-tab").forEach((b) => (b.onclick = () => switchDeckTab(b.dataset.dtab)));

    // Voice Mode quick cycle pill: Push -> Wake -> Hands-Free -> Push
    $("btn-voice-mode").onclick = () => {
      const order = ["manual", "standby", "continuous"];
      const cur = state.settings?.voice_mode || "manual";
      const next = order[(order.indexOf(cur) + 1) % order.length];
      api("/api/voice/mode", { mode: next });
      const desc = { manual: "Push-to-Talk", standby: "Wake-Word ('Hey SCAI')", continuous: "Hands-Free (Smart Filter)" };
      toast(`Voice: ${desc[next]}`);
    };

    // Desktop Window controls
    $("btn-compact").onclick = async () => {
      const next = !state.compactMode;
      setCompactMode(next);
      if (SURFACE === "desktop") await api("/api/window", { action: "toggle_compact", enabled: next });
    };
    $("btn-ontop").onclick = async () => {
      state.alwaysOnTop = !state.alwaysOnTop;
      $("btn-ontop").classList.toggle("active", state.alwaysOnTop);
      await api("/api/window", { action: "toggle_top", enabled: state.alwaysOnTop });
    };
    $("btn-open-browser").onclick = () => api("/api/window", { action: "open_browser" });
    $("btn-focus-desktop").onclick = () => api("/api/window", { action: "show" });
    $("btn-hide-tray").onclick = () => api("/api/window", { action: "hide" });
    $("btn-tts-mute").onclick = () => api("/api/settings", { tts_muted: !state.settings?.tts_muted });

    // Sphere & Command Bar
    $("orb-trigger").onclick = triggerVoice;
    $("btn-mic-bar").onclick = triggerVoice;
    const inp = $("command-input");
    $("command-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = inp.value.trim();
      if (!v) return;
      inp.value = "";
      $("autocomplete-list").classList.add("hidden");
      await sendCommand(v);
    });
    inp.addEventListener("input", () => updateAutocomplete(inp.value));
    inp.addEventListener("blur", () => setTimeout(() => $("autocomplete-list").classList.add("hidden"), 120));
    inp.addEventListener("keydown", (e) => {
      if (e.key === "ArrowUp" && state.cmdHistory.length) {
        e.preventDefault();
        state.cmdHistoryIdx = Math.min(state.cmdHistory.length - 1, state.cmdHistoryIdx + 1);
        inp.value = state.cmdHistory[state.cmdHistoryIdx];
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        state.cmdHistoryIdx = Math.max(-1, state.cmdHistoryIdx - 1);
        inp.value = state.cmdHistoryIdx === -1 ? "" : state.cmdHistory[state.cmdHistoryIdx];
      }
    });

    // Global delegated commands & quick timers
    document.body.addEventListener("click", (e) => {
      const c = e.target.closest("[data-cmd]");
      if (c) return sendCommand(c.dataset.cmd);
      const t = e.target.closest("[data-quick-timer]");
      if (t) api("/api/timers", { seconds: Number(t.dataset.quickTimer || 60), kind: t.dataset.quickKind || "timer" });
    });

    // Dynamic Island Stopwatch & History actions
    $("island-sw-toggle").onclick = () => api("/api/stopwatch", { action: state.stopwatch.running ? "stop" : "start" });
    $("btn-repeat-last").onclick = () => sendCommand("repeat that");
    $("btn-clear-stream").onclick = () => api("/api/messages/clear", {});

    // Focus Drawer controls
    $("sw-start").onclick = () => api("/api/stopwatch", { action: "start" });
    $("sw-lap").onclick = () => api("/api/stopwatch", { action: "lap" });
    $("sw-stop").onclick = () => api("/api/stopwatch", { action: "stop" });
    $("sw-reset").onclick = () => api("/api/stopwatch", { action: "reset" });

    $("custom-timer-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const secs = Math.max(1, Math.round(Number($("timer-mins").value || 1) * Number($("timer-unit").value || 60)));
      const label = $("timer-label").value.trim();
      api("/api/timers", { seconds: secs, label, kind: label ? "reminder" : "timer" });
      $("timer-label").value = "";
    });
    $("task-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const v = $("task-input").value.trim();
      if (!v) return;
      $("task-input").value = "";
      api("/api/tasks", { action: "add", text: v });
    });
    $("btn-clear-tasks").onclick = () => sendCommand("clear all tasks");
    $("note-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const v = $("note-input").value.trim();
      if (!v) return;
      $("note-input").value = "";
      api("/api/notes", { action: "add", text: v });
    });
    $("btn-clear-notes").onclick = () => sendCommand("clear all notes");
    $("math-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const r = await api("/api/tools/math", { expr: $("math-input").value.trim() });
      $("math-result").textContent = r.ok ? `= ${r.result}` : r.error;
      $("math-result").classList.remove("hidden");
    });
    $("btn-gen-pwd").onclick = async () => {
      const r = await api("/api/tools/password", { length: 20, copy: true });
      if (r.ok) { $("pwd-result").textContent = r.password; $("pwd-result").classList.remove("hidden"); toast("Copied password"); }
    };
    $("cb-read").onclick = async () => {
      const r = await api("/api/tools/clipboard", { action: "read" });
      $("pwd-result").textContent = r.content || "(Clipboard empty)";
      $("pwd-result").classList.remove("hidden");
    };

    // Apps Drawer
    $("platform-search-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const q = $("platform-search-input").value.trim();
      if (!q) return;
      const p = $("search-platform").value;
      const map = { google: `search google for ${q}`, youtube: `search youtube for ${q}`, github: `search github for ${q}`, wikipedia: `wikipedia ${q}`, maps: `where is ${q}`, define: `define ${q}` };
      sendCommand(map[p]);
      $("platform-search-input").value = "";
      closeAllDrawers();
    });
    $("launchpad-filter").addEventListener("input", renderLaunchpad);

    // Voice Drawer
    $("btn-calibrate-noise").onclick = async () => { await api("/api/voice/calibrate", {}); toast("Calibrating room noise…"); };
    $("set-vad-sens").oninput = () => { $("set-vad-sens-val").textContent = `${Number($("set-vad-sens").value).toFixed(1)}×`; };
    $("set-vad-min").oninput = () => { $("set-vad-min-val").textContent = $("set-vad-min").value; };
    $("set-rate").oninput = () => { $("set-rate-val").textContent = `${$("set-rate").value} WPM`; };
    $("btn-test-voice").onclick = () => api("/api/voice/test", {});
    $("btn-save-voice").onclick = async () => {
      await api("/api/settings", {
        voice_index: Number($("set-voice").value),
        voice_guard: $("set-voice-guard").value,
        vad_sensitivity: Number($("set-vad-sens").value),
        vad_min_rms: Number($("set-vad-min").value),
        speech_rate: Number($("set-rate").value),
        sfx_enabled: $("set-sfx").checked,
        tts_muted: $("set-mute").checked,
        auto_greet: $("set-greet").checked,
      });
      toast("Voice settings saved");
    };
    $("btn-quit-scai").onclick = () => { if (confirm("Quit SCAI?")) api("/api/window", { action: "quit" }); };

    // Phone / LAN Sheet
    $("lan-toggle").addEventListener("change", async (e) => {
      const r = await api("/api/lan/toggle", { enabled: e.target.checked });
      if (r.ok) { state.lan = r.lan; renderLAN(); toast(e.target.checked ? "Wi-Fi Phone Sync enabled" : "Localhost only"); }
    });
    $("btn-regen-pin").onclick = async () => {
      const r = await api("/api/lan/regenerate", {});
      if (r.ok) { state.lan = r.lan; renderLAN(); toast("New PIN generated"); }
    };
    $("btn-copy-lan-url").onclick = () => state.lan?.lan_url && navigator.clipboard?.writeText(state.lan.lan_url).then(() => toast("URL copied"));
    $("btn-copy-fw").onclick = () => state.lan?.firewall_cmd && navigator.clipboard?.writeText(state.lan.firewall_cmd).then(() => toast("Firewall rule copied"));

    // Confirmation Island
    $("confirm-accept").onclick = () => state.pendingConfirmation && api("/api/confirm", { id: state.pendingConfirmation.id, accepted: true, source: SURFACE });
    $("confirm-cancel").onclick = () => state.pendingConfirmation && api("/api/confirm", { id: state.pendingConfirmation.id, accepted: false, source: SURFACE });

    // Palette
    $("palette-input").addEventListener("input", (e) => { state.paletteSelected = 0; renderPalette(e.target.value); });
    $("palette-input").addEventListener("keydown", (e) => {
      const rows = $("palette-results").querySelectorAll(".pal-row");
      if (e.key === "Escape") closeAllDrawers();
      else if (e.key === "ArrowDown" && rows.length) { e.preventDefault(); state.paletteSelected = (state.paletteSelected + 1) % rows.length; renderPalette($("palette-input").value); }
      else if (e.key === "ArrowUp" && rows.length) { e.preventDefault(); state.paletteSelected = (state.paletteSelected - 1 + rows.length) % rows.length; renderPalette($("palette-input").value); }
      else if (e.key === "Enter" && rows.length) { e.preventDefault(); rows[state.paletteSelected]?.click(); }
    });

    // Global Hotkeys
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if ($("palette-modal").classList.contains("hidden")) openPalette();
        else closeAllDrawers();
      } else if (e.ctrlKey && e.code === "Space") {
        e.preventDefault();
        triggerVoice();
      } else if (e.key === "Escape") {
        closeAllDrawers();
      }
    });
  }

  // -------------------------------------------------------------------------
  // Ticker & Bootstrap
  // -------------------------------------------------------------------------

  setInterval(() => {
    if (state.timers.length) renderTimers();
    if (state.stopwatch.running) renderStopwatch();
  }, 200);

  async function bootstrap() {
    const snap = await api("/api/state");
    state.assistantState = snap.assistant.state;
    state.surfaces = snap.surfaces;
    state.telemetry = snap.telemetry;
    state.messages = snap.messages || [];
    state.filteredHistory = snap.filtered_history || [];
    state.timers = snap.timers || [];
    state.stopwatch = snap.stopwatch || state.stopwatch;
    state.tasks = snap.tasks || [];
    state.notes = snap.notes || [];
    state.settings = snap.settings;
    state.lan = snap.lan;
    state.catalog = snap.catalog;
    state.pendingConfirmation = snap.pending_confirmation;
    state.pendingFollowup = snap.pending_followup;

    $("stream-list").innerHTML = "";
    state.messages.forEach(appendHistoryMsg);
    const lastAssist = [...state.messages].reverse().find((m) => m.role === "assistant");
    if (lastAssist) setCaption(lastAssist.text, "Tap the sphere, press Ctrl Space, or type below");

    updateAssistantState(state.assistantState, snap.assistant.detail);
    renderSurfaces();
    renderTelemetry();
    renderTimers();
    renderStopwatch();
    renderTasks();
    renderNotes();
    renderSettings();
    renderFiltered();
    renderLAN();
    renderLaunchpad();
    buildPaletteIndex();
    renderConfirmation();
    renderFollowup();
    connectSSE();
  }

  bindEvents();
  start3DWebGLCore();
  bootstrap().catch((err) => {
    if (err.message !== "AUTH_REQUIRED") setTimeout(bootstrap, 1500);
  });
})();
