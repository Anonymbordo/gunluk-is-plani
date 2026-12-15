// Gmail sayfası ile yerel agent sunucusu (127.0.0.1:8765) arasındaki köprü.
// Ses, sayfanın güvenlik kurallarına takılmasın diye eklentinin kendi gizli sayfasında (offscreen) çalınır.
const SERVER = "http://127.0.0.1:8765";

async function call(path, body) {
  const r = await fetch(SERVER + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function ensureOffscreen() {
  if (await chrome.offscreen.hasDocument()) return;
  await chrome.offscreen.createDocument({
    url: "offscreen.html", reasons: ["AUDIO_PLAYBACK"], justification: "Asistanın sesini çalmak",
  });
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  (async () => {
    try {
      if (msg.type === "health") return reply({ ok: true, data: await call("/health") });
      if (msg.type === "plan") return reply({ ok: true, data: await call("/plan", msg.payload) });
      if (msg.type === "say_job") return reply({ ok: true, data: await call("/say_job", msg.payload) });
      if (msg.type === "speak") return reply({ ok: true, data: await call("/speak", { text: msg.text }) });
      if (msg.type === "play") {
        await ensureOffscreen();
        chrome.runtime.sendMessage({ type: "offscreen-play", url: SERVER + msg.url });
        return reply({ ok: true });
      }
      if (msg.type === "stop") {
        if (await chrome.offscreen.hasDocument()) chrome.runtime.sendMessage({ type: "offscreen-stop" });
        return reply({ ok: true });
      }
      reply({ ok: false, error: "bilinmeyen mesaj" });
    } catch (e) {
      reply({ ok: false, error: String(e.message || e) });
    }
  })();
  return true;
});
