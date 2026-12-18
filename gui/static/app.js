const feed = document.getElementById("transcriptFeed");
const cmdForm = document.getElementById("cmdForm");
const cmdInput = document.getElementById("cmdInput");
const muteBtn = document.getElementById("muteBtn");
const stopBtn = document.getElementById("stopBtn");
const langBtn = document.getElementById("langBtn");
const reactorWrapper = document.getElementById("reactorWrapper");
const statusBadge = document.getElementById("statusBadge");
const waveCanvas = document.getElementById("waveCanvas");
const ctx = waveCanvas.getContext("2d");

let currentState = "idle";
let audioLevel = 0.05;
let renderedCount = 0;
let socket = null;

function appendMessage(entry) {
  const div = document.createElement("div");
  div.className = `msg ${entry.sender === "user" ? "user" : "jarvis"}`;

  const meta = document.createElement("div");
  meta.className = "msg-meta";
  const label = entry.sender === "user" ? "YOU" : "JARVIS";
  const skillTag = entry.skill ? ` • ${entry.skill}` : "";
  meta.textContent = `${label}${skillTag} • ${entry.time || ""}`;

  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = entry.text;

  div.appendChild(meta);
  div.appendChild(body);
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
}

function applyState(state, muted, lang) {
  currentState = state || "idle";
  reactorWrapper.className = `reactor-wrapper state-${currentState}`;

  const labels = {
    idle: lang === "ta" ? "IDLE — தயார் சார்" : "IDLE — READY SIR",
    listening: lang === "ta" ? "LISTENING — கேட்கிறேன்..." : "LISTENING...",
    thinking: lang === "ta" ? "THINKING — சிந்திக்கிறேன்..." : "THINKING...",
    speaking: lang === "ta" ? "SPEAKING — பேசுகிறேன்..." : "SPEAKING...",
  };
  statusBadge.textContent = labels[currentState] || currentState.toUpperCase();

  muteBtn.textContent = muted ? "🔇 MIC MUTED" : "🎙️ MIC ON";
  muteBtn.classList.toggle("muted", Boolean(muted));
  langBtn.textContent = lang === "ta" ? "🌐 தமிழ் (TA)" : "🌐 ENGLISH (EN)";
}

function applyStats(stats) {
  if (!stats) return;
  document.getElementById("cpuVal").textContent = `${stats.cpu}%`;
  document.getElementById("cpuBar").style.width = `${stats.cpu}%`;
  document.getElementById("ramVal").textContent = `${stats.ram}%`;
  document.getElementById("ramBar").style.width = `${stats.ram}%`;
  document.getElementById("diskVal").textContent = `${stats.disk}%`;
  document.getElementById("diskBar").style.width = `${stats.disk}%`;

  if (stats.battery !== null && stats.battery !== undefined) {
    const plug = stats.plugged ? " ⚡" : "";
    document.getElementById("batVal").textContent = `${stats.battery}%${plug}`;
    document.getElementById("batBar").style.width = `${stats.battery}%`;
  } else {
    document.getElementById("batVal").textContent = "AC POWER";
    document.getElementById("batBar").style.width = "100%";
  }
}

function applySnapshot(snap) {
  applyState(snap.state, snap.muted, snap.lang);
  applyStats(snap.stats);
  if (Array.isArray(snap.transcript) && snap.transcript.length > renderedCount) {
    const newItems = snap.transcript.slice(renderedCount);
    newItems.forEach(appendMessage);
    renderedCount = snap.transcript.length;
  }
}

// Animated Waveform Loop
let phase = 0;
function drawWave() {
  const w = waveCanvas.width;
  const h = waveCanvas.height;
  ctx.clearRect(0, 0, w, h);

  let targetAmp = 0.08;
  if (currentState === "speaking") {
    targetAmp = 0.55 + Math.sin(phase * 2.1) * 0.25;
  } else if (currentState === "listening") {
    targetAmp = Math.max(0.18, audioLevel);
  } else if (currentState === "thinking") {
    targetAmp = 0.22;
  }

  const scale = 1 + (currentState === "listening" || currentState === "speaking" ? targetAmp * 0.08 : 0);
  reactorWrapper.style.transform = `scale(${scale.toFixed(3)})`;

  const bars = 46;
  const barW = w / bars;
  for (let i = 0; i < bars; i++) {
    const norm = Math.sin(phase + i * 0.35) * Math.cos(phase * 0.7 - i * 0.15);
    const barH = Math.max(4, Math.abs(norm) * targetAmp * (h - 14));
    const x = i * barW + 2;
    const y = (h - barH) / 2;
    ctx.fillStyle = currentState === "thinking" ? "#ffd166" : "#00e5ff";
    ctx.fillRect(x, y, barW - 4, barH);
  }

  phase += 0.12;
  requestAnimationFrame(drawWave);
}
drawWave();

// WebSocket setup with graceful offline REST polling fallback
if (typeof io !== "undefined") {
  socket = io();
  socket.on("snapshot", applySnapshot);
  socket.on("state_update", (d) => applyState(d.state, d.muted, d.lang));
  socket.on("stats_update", applyStats);
  socket.on("audio_level", (d) => {
    audioLevel = d.level || 0.05;
  });
  socket.on("transcript_entry", (entry) => {
    appendMessage(entry);
    renderedCount += 1;
  });
} else {
  setInterval(async () => {
    try {
      const r = await fetch("/api/state");
      applySnapshot(await r.json());
    } catch (_) {}
  }, 1500);
}

async function sendTextCommand(text) {
  const cleaned = text.trim();
  if (!cleaned) return;
  if (socket && socket.connected) {
    socket.emit("send_command", { text: cleaned });
  } else {
    await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: cleaned }),
    });
    const r = await fetch("/api/state");
    applySnapshot(await r.json());
  }
}

cmdForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendTextCommand(cmdInput.value);
  cmdInput.value = "";
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => sendTextCommand(btn.dataset.cmd || ""));
});

muteBtn.addEventListener("click", () => {
  if (socket && socket.connected) socket.emit("toggle_mute");
  else fetch("/api/mute", { method: "POST" });
});

stopBtn.addEventListener("click", () => {
  if (socket && socket.connected) socket.emit("stop_speaking");
  else fetch("/api/stop", { method: "POST" });
});

langBtn.addEventListener("click", () => {
  if (socket && socket.connected) socket.emit("toggle_lang");
  else fetch("/api/lang", { method: "POST" });
});
