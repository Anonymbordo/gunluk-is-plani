// Günlük İş Planı · BİLGE — Gmail'in içine panel ekler.
// Gelen kutusundaki satırları ve açtığın e-postanın metnini okur, yerel agent sunucusuna (127.0.0.1:8765)
// gönderir; dönen iş kartlarını sağdaki panelde gösterir, yeni e-posta düştüğünde asistan konuşur.
// Hiçbir şey göndermez, silmez, işaretlemez: yalnızca okur.

(() => {
  if (window.__gipLoaded) return;
  window.__gipLoaded = true;

  const MAX_ROWS = 50;
  const state = {
    server: null, plan: null, tab: "bugun", collapsed: false, voiceOn: false,
    lastSig: "", seen: null, bodies: {}, speech: null, busy: false, error: null,
  };

  // ------------------------------------------------------------------ yardımcılar
  const send = (msg, ms = 240000) => new Promise((res) => {
    const t = setTimeout(() => res({ ok: false, error: "zaman aşımı" }), ms);
    try {
      chrome.runtime.sendMessage(msg, (r) => { clearTimeout(t);
        res(r || { ok: false, error: (chrome.runtime.lastError && chrome.runtime.lastError.message) || "yanıt yok" }); });
    } catch (e) { clearTimeout(t); res({ ok: false, error: "eklenti yeniden yüklendi, sayfayı yenile" }); }
  });
  const store = {
    get: (keys) => new Promise((res) => chrome.storage.local.get(keys, res)),
    set: (obj) => new Promise((res) => chrome.storage.local.set(obj, res)),
  };
  function h(tag, attrs = {}, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false)
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return el;
  }
  const today = () => { const d = new Date(); return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`; }; // yerel gün

  // ------------------------------------------------------------------ Gmail tarihleri (tr / en)
  const MONTHS = { oca: 0, şub: 1, sub: 1, mar: 2, nis: 3, may: 4, haz: 5, tem: 6, ağu: 7, agu: 7, eyl: 8, eki: 9,
    kas: 10, ara: 11, jan: 0, feb: 1, apr: 3, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };
  function parseGmailDate(title) {
    if (!title) return null;
    const t = title.toLocaleLowerCase("tr-TR");
    const year = (t.match(/\b(20\d\d)\b/) || [])[1];
    let month = null, day = null;
    const words = t.split(/[\s,.]+/);
    for (let i = 0; i < words.length; i++) {
      const m = MONTHS[words[i].slice(0, 3)];
      if (m !== undefined && month === null) {
        month = m;
        const before = parseInt(words[i - 1], 10), after = parseInt(words[i + 1], 10);
        day = before >= 1 && before <= 31 ? before : (after >= 1 && after <= 31 ? after : null);
      }
    }
    const tm = t.match(/(\d{1,2})[:.](\d{2})\s*(am|pm|öö|ös)?/);
    if (!year || month === null || !day || !tm) return null;
    let hh = parseInt(tm[1], 10);
    if ((tm[3] === "pm" || tm[3] === "ös") && hh < 12) hh += 12;
    if ((tm[3] === "am" || tm[3] === "öö") && hh === 12) hh = 0;
    const d = new Date(parseInt(year, 10), month, day, hh, parseInt(tm[2], 10));
    const off = -d.getTimezoneOffset(), sign = off >= 0 ? "+" : "-";
    const pad = (n) => String(Math.abs(n)).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00` +
      `${sign}${pad(Math.trunc(off / 60))}:${pad(off % 60)}`;
  }

  // ------------------------------------------------------------------ Gmail'i okuma
  function readRows() {
    const out = [];
    for (const row of document.querySelectorAll("tr.zA")) {
      if (row.offsetParent === null) continue; // gizli sekmeler
      const idEl = row.querySelector("[data-legacy-thread-id]");
      const id = idEl && idEl.getAttribute("data-legacy-thread-id");
      if (!id) continue;
      const who = row.querySelector(".yW [email]") || row.querySelector("[email]");
      const subj = (row.querySelector(".bog") || {}).textContent || "";
      const snip = ((row.querySelector(".y2") || {}).textContent || "").replace(/^\s*[-–]\s*/, "");
      const when = row.querySelector("td.xW span[title], .xW span[title]");
      out.push({
        id, unread: row.classList.contains("zE"),
        from_name: who ? (who.getAttribute("name") || who.textContent || "").trim() : "",
        from_email: who ? who.getAttribute("email") || "" : "",
        subject: subj.trim(), snippet: snip.trim(),
        sent_at: parseGmailDate(when && when.getAttribute("title")),
      });
      if (out.length >= MAX_ROWS) break;
    }
    return out;
  }

  function readOpenThread() {
    const head = document.querySelector("h2.hP[data-legacy-thread-id]");
    if (!head) return null;
    const msgs = [...document.querySelectorAll("div.adn")].filter((m) => m.querySelector("div.a3s"));
    const last = msgs[msgs.length - 1];
    if (!last) return { id: head.getAttribute("data-legacy-thread-id"), subject: head.textContent.trim() };
    const who = last.querySelector("span.gD");
    const when = last.querySelector("span.g3[title]");
    return {
      id: head.getAttribute("data-legacy-thread-id"), subject: head.textContent.trim(),
      body: last.querySelector("div.a3s").innerText.trim().slice(0, 6000),
      from_name: who ? who.getAttribute("name") || who.textContent.trim() : "",
      from_email: who ? who.getAttribute("email") || "" : "",
      sent_at: parseGmailDate(when && when.getAttribute("title")),
    };
  }


  // ------------------------------------------------------------------ tam metin (Gmail yazdırma görünümü, salt okunur)
  let ikCache = null;
  function findIk() {
    if (ikCache) return ikCache;
    for (const sc of document.querySelectorAll("script")) {
      const m = (sc.textContent || "").match(/GLOBALS=\[(?:[^,\]]*,){9}"([0-9a-f]{8,12})"/);
      if (m) return (ikCache = m[1]);
    }
    const a = document.querySelector('a[href*="ik="], img[src*="ik="]');
    const m = a && (a.getAttribute("href") || a.getAttribute("src")).match(/ik=([0-9a-f]{8,12})/);
    return (ikCache = m ? m[1] : null);
  }
  async function fetchBody(id) {
    const ik = findIk();
    if (!ik) return null;
    const base = location.pathname.match(/^\/mail\/u\/\d+\//)?.[0] || "/mail/u/0/";
    try {
      const r = await fetch(`${base}?ik=${ik}&view=pt&search=all&th=${id}`, { credentials: "include" });
      if (!r.ok) return null;
      const doc = new DOMParser().parseFromString(await r.text(), "text/html");
      const msgs = doc.querySelectorAll("table.message");
      const last = msgs[msgs.length - 1];
      if (!last) return null;
      // yazdırma görünümünde gövde 'overflow' stilli div'de; satır sonlarını koru (DOMParser'da innerText düz metin verir)
      const bodyEl = last.querySelector('div[style*="overflow"]') ||
        [...last.querySelectorAll("td")].sort((a, b) => b.textContent.length - a.textContent.length)[0];
      if (!bodyEl) return null;
      bodyEl.querySelectorAll("br").forEach((br) => br.replaceWith("\n"));
      bodyEl.querySelectorAll("div, p, li, tr, blockquote").forEach((el) => el.append("\n"));
      const text = bodyEl.textContent.replace(/[ \t\u00a0]+/g, " ").replace(/\n[ ]+/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
      return text.slice(0, 6000) || null;
    } catch (_) { return null; }
  }
  let fetching = false;
  async function fillBodies(rows) {
    if (fetching) return;
    fetching = true;
    let n = 0;
    for (const r of rows) {
      if (state.bodies[r.id]?.body || n >= 8) continue;
      n++;
      const body = await fetchBody(r.id);
      state.bodies[r.id] = { body: body || "", from_name: r.from_name, from_email: r.from_email,
        subject: r.subject, sent_at: r.sent_at, full: !!body, v: 2 };
      await new Promise((res) => setTimeout(res, 250));
    }
    fetching = false;
    if (n) scan();
  }

  // ------------------------------------------------------------------ akış
  // yeni e-posta: daha önce görülmemiş ve son 30 dakikada gelmiş satır (kendine gönderilen e-postalar okunmuş gelebilir)
  const isNew = (r) => state.seen && !state.seen.has(r.id) && r.sent_at &&
    Date.now() - new Date(r.sent_at).getTime() < 30 * 60 * 1000;
  async function scan() {
    if (state.busy) return;
    try { await scanInner(); } catch (e) {
      state.busy = false;
      state.diag = `hata: ${e && e.message ? e.message : e}`;
      console.warn("[İş Planı]", e);
      render();
    }
  }
  async function scanInner() {
    const open = readOpenThread();
    if (open && open.body && state.bodies[open.id]?.body !== open.body) {
      state.bodies[open.id] = { body: open.body, from_name: open.from_name, from_email: open.from_email,
        subject: open.subject, sent_at: open.sent_at, full: true, fromDom: true, v: 2 };
      const ids = Object.keys(state.bodies);
      if (ids.length > 300) delete state.bodies[ids[0]];
    }
    state.openId = open ? open.id : null;

    let rows = readRows();
    state.diag = `${document.querySelectorAll("tr.zA").length} satır görüldü · ${rows.length} okundu · ` +
      `${rows.filter((r) => r.sent_at).length} tarihli`;
    if (rows.length && !rows.some((r) => r.sent_at)) {
      const t = document.querySelector("tr.zA td.xW span[title], tr.zA .xW span[title]");
      state.diag += ` · örnek tarih: "${t ? t.getAttribute("title") : "yok"}"`;
    }
    if (!rows.length && !open) { render(); return; }
    const byId = new Map(rows.map((r) => [r.id, r]));
    if (open && !byId.has(open.id) && state.bodies[open.id]?.sent_at) {
      const b = state.bodies[open.id];
      rows.push({ id: open.id, unread: false, ...b, snippet: "" });
    }
    // yeni gelen e-posta konuşulmadan önce tam metni alınır (kısa önizlemeyle karar verilmesin)
    if (state.seen) {
      for (const r of rows.filter((x) => isNew(x) && !state.bodies[x.id]?.body)) {
        const body = await fetchBody(r.id);
        if (body) state.bodies[r.id] = { body, from_name: r.from_name, from_email: r.from_email,
          subject: r.subject, sent_at: r.sent_at, full: true, v: 2 };
      }
    }
    const emails = rows.filter((r) => r.sent_at).map((r) => {
      const b = state.bodies[r.id];
      return { id: r.id, from_name: r.from_name || b?.from_name || "", from_email: r.from_email || b?.from_email || "",
        subject: r.subject || b?.subject || "", body: b?.body || r.snippet || "", sent_at: r.sent_at || b?.sent_at };
    });
    const sig = emails.map((e) => e.id + ":" + e.body.length).join("|");

    // ilk açılışta mevcut her şey "görülmüş" sayılır; sonradan gelen okunmamış satır = yeni e-posta
    if (state.seen === null) {
      const s = await store.get(["seen", "voiceOn", "morningDate"]);
      state.voiceOn = !!s.voiceOn;
      state.newCount = 0;
      state.morningDate = s.morningDate || null;
      state.seen = new Set(s.seen && s.seen.length ? s.seen : rows.map((r) => r.id));
      if (!s.seen || !s.seen.length) store.set({ seen: [...state.seen] });
    }
    // tam metni henüz alınamayan yeni e-posta beklemeye alınır: kısa önizlemeyle konuşulmaz (sonraki turda tekrar denenir)
    const newIds = rows.filter((r) => isNew(r) && state.bodies[r.id]?.full).map((r) => r.id);
    // yeni e-postaların ve en üstteki satırların tam metnini arka planda çek (en fazla 8'er)
    fillBodies([...rows.filter((r) => newIds.includes(r.id)), ...rows.slice(0, 30)]);
    const morning = state.voiceOn && state.morningDate !== today();
    if (sig === state.lastSig && !newIds.length && !morning) { render(); return; }

    state.lastEmails = emails;
    state.busy = true;
    state.updating = true;
    render();
    const res = await send({ type: "plan", payload: { emails, new_ids: state.voiceOn ? newIds : [], morning } });
    state.busy = false;
    state.updating = false;
    if (!res.ok) { state.error = res.error; state.plan = null; render(); return; }
    state.error = null;
    state.plan = res.data;
    state.lastSig = sig;
    state.flash = new Set(newIds);
    for (const id of newIds) state.seen.add(id);
    store.set({ seen: [...state.seen].slice(-1000) });
    render();

    const speech = res.data.speech || {};
    if (morning && speech.sabah) {
      state.morningDate = today();
      store.set({ morningDate: state.morningDate });
      say(speech.sabah, "Sabah özeti");
    }
    for (const id of newIds) if (speech[id]) say(speech[id], "Yeni e-posta");
  }

  const queue = [];
  let speaking = false;
  function say(text, kind) { state.spoken = (state.spoken || 0) + 1; queue.push({ text, kind }); if (!speaking) nextSpeech(); }
  async function nextSpeech() {
    const item = queue.shift();
    if (!item) { speaking = false; return; }
    speaking = true;
    state.speech = { ...item, audio: "hazırlanıyor" };
    render();
    const deadline = Date.now() + 90000;
    while (Date.now() < deadline) {
      const r = await send({ type: "speak", text: item.text });
      const st = r.ok ? r.data.state : "error";
      if (st === "ready") {
        state.speech.audio = "çalıyor";
        render();
        await send({ type: "play", url: r.data.url });
        break;
      }
      if (st === "off" || st === "error" || String(st).startsWith("error")) {
        state.speech.audio = st === "off" ? "ses kapalı (yalnızca altyazı)" : "ses üretilemedi";
        render();
        break;
      }
      await new Promise((res) => setTimeout(res, 800));
    }
    setTimeout(nextSpeech, 1500);
  }

  // ------------------------------------------------------------------ panel
  const host = h("div", { id: "gip-host" });
  const root = host.attachShadow({ mode: "open" });
  root.append(h("style", {}, `
    :host { all: initial; }
    * { box-sizing: border-box; font-family: "Google Sans", Roboto, "Segoe UI", system-ui, sans-serif; }
    .panel { position: fixed; top: 72px; right: 64px; width: 360px; max-height: calc(100vh - 96px); z-index: 2147483000;
      background: #fff; border-radius: 16px; box-shadow: 0 6px 28px rgba(60,64,67,.28); display: flex; flex-direction: column;
      overflow: hidden; color: #1f1f1f; font-size: 13px; }
    .panel.collapsed { width: auto; max-height: none; }
    .top { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-bottom: 1px solid #eceff1; }
    .mark { width: 30px; height: 30px; border-radius: 9px; background: linear-gradient(135deg,#0F766E,#14213D); color: #fff;
      display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 12px; flex: none; }
    .name { font-weight: 700; font-size: 14px; line-height: 1.1; }
    .name small { display: block; font-weight: 500; color: #5f6368; font-size: 11px; margin-top: 2px; }
    .grow { flex: 1; }
    button { font: inherit; cursor: pointer; border: 1px solid #dadce0; background: #fff; border-radius: 999px; padding: 5px 10px; color: #1f1f1f; }
    button:hover { background: #f1f3f4; }
    button.on { background: #0F766E; border-color: #0F766E; color: #fff; }
    .icon { border: none; padding: 4px 8px; font-size: 16px; }
    .tabs { display: flex; gap: 6px; padding: 10px 14px 4px; flex-wrap: wrap; }
    .tab { font-size: 12px; padding: 4px 10px; }
    .tab.sel { background: #d3e3fd; border-color: #d3e3fd; color: #041e49; font-weight: 700; }
    .list { overflow-y: auto; padding: 6px 14px 12px; }
    .card { border: 1px solid #e3e6ea; border-radius: 12px; padding: 10px 12px; margin-top: 8px; }
    .card.here { border: 2px solid #0b57d0; }
    .card.flash { animation: fl 3s ease-out; }
    @keyframes fl { 0% { background: #ffe8a3; } 100% { background: #fff; } }
    .title { font-weight: 700; font-size: 14px; line-height: 1.3; }
    .row { display: flex; align-items: baseline; gap: 10px; margin-top: 6px; }
    .big { font-size: 24px; font-weight: 800; color: #14213D; font-variant-numeric: tabular-nums; line-height: 1; }
    .sub { color: #5f6368; font-size: 12px; }
    .chip { display: inline-block; border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 700; margin-top: 6px; }
    .k-waiting { background: #fdf1dc; color: #9a5b00; } .k-todo { background: #e6eef8; color: #1f4e8c; }
    .k-late { background: #fbe9e7; color: #a61b1b; } .k-done { background: #e5f3ea; color: #1f6b45; }
    .change { margin-top: 6px; background: #fff7e6; border: 1px solid #f3d9a6; color: #7a4a00; border-radius: 8px; padding: 5px 8px; font-weight: 700; }
    .change s { font-weight: 500; opacity: .7; }
    .wait { margin-top: 5px; font-size: 12px; color: #3c4043; }
    .src { margin-top: 6px; font-size: 11px; color: #5f6368; }
    .src a { color: #0b57d0; text-decoration: none; margin-right: 6px; }
    .empty { color: #5f6368; padding: 14px 2px; line-height: 1.5; }
    .err { margin: 12px 14px; padding: 10px; border-radius: 10px; background: #fbe9e7; color: #a61b1b; line-height: 1.45; }
    .err code { background: #fff; padding: 1px 4px; border-radius: 4px; color: #1f1f1f; }
    .speech { border-top: 1px solid #eceff1; padding: 10px 14px 12px; background: #14213D; color: #fff; }
    .speech .hd { font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; opacity: .8; display: flex; gap: 8px; }
    .speech .ai { background: rgba(255,255,255,.16); border-radius: 4px; padding: 0 5px; }
    .speech .tx { margin-top: 4px; line-height: 1.45; font-size: 13px; }
    .badge { font-size: 10.5px; color: #1f6b45; background: #e5f3ea; border-radius: 6px; padding: 2px 6px; }
    .badge.bm25 { color: #1f4e8c; background: #e6eef8; }
  `));
  const panel = h("div", { class: "panel" });
  root.append(panel);

  function jobCard(j, opts = {}) {
    const dl = j.deadline;
    const members = j.members.slice(-4);
    const method = state.plan.method === "bilge" ? "BİLGE" : "BM25";
    const best = Object.values(j.scores).filter((x) => x !== null);
    return h("div", { class: `card${opts.here ? " here" : ""}${opts.flash ? " flash" : ""}` },
      opts.here ? h("div", { class: "sub" }, "Açık e-postanın iş kartı") : null,
      h("div", { class: "title" }, j.title),
      h("div", { class: "row" },
        h("div", { class: "big" }, dl ? (dl.today && dl.clock ? dl.clock : dl.label) : "—"),
        h("div", { class: "sub" }, dl ? (dl.today ? "bugün son saat" : "son tarih") : "tarih belirtilmemiş")),
      h("span", { class: `chip k-${j.kind}` }, j.status),
      j.previous && dl ? h("div", { class: "change" }, "↻ Son saat güncellendi · ", h("s", {}, j.previous), " → ",
        dl.clock || dl.label, j.change ? ` (${j.change.time})` : "") : null,
      j.waiting.map((w) => h("div", { class: "wait" }, `⏳ ${w.from}: ${w.what} bekleniyor`)),
      j.followup ? h("div", { class: "wait" }, `💡 ${j.followup}`) : null,
      h("button", { class: "tab", style: "margin-top:6px", title: "Bu kartı asistana söylet",
        onclick: async () => {
          const id = (j.change && j.change.email) || j.members[j.members.length - 1];
          const r = await send({ type: "say_job", payload: { emails: state.lastEmails || [], email_id: id } });
          if (r.ok && r.data.text) say(r.data.text, "Kart");
          else { state.speech = { text: "Konuşma metni alınamadı: " + (r.error || ""), kind: "Kart", audio: "" }; render(); }
        } }, "🔊 Söyle"),
      h("div", { class: "src" },
        `${method} ile ${j.members.length} e-posta${best.length ? ` · skor ${Math.max(...best).toFixed(2)}` : ""} · `,
        members.map((m, i) => h("a", { href: `#all/${m}`, title: "E-postayı aç" }, `kaynak ${i + 1}`))));
  }

  function render() {
    panel.replaceChildren();
    panel.classList.toggle("collapsed", state.collapsed);
    const p = state.plan;
    const full = Object.values(state.bodies).filter((b) => b.body).length;
    const sub = state.error ? "sunucu kapalı" : state.updating ? "BİLGE güncelliyor…" :
      p ? `${p.jobs.length} iş kartı · ${full} tam metin · ${state.spoken || 0} konuşma` : "okunuyor…";
    panel.append(h("div", { class: "top" },
      h("div", { class: "mark" }, "İP"),
      h("div", { class: "name" }, "İş Planı", h("small", {}, sub)),
      h("div", { class: "grow" }),
      state.collapsed ? null : h("button", { class: state.voiceOn ? "on" : "", title: "Asistan sesli konuşsun",
        onclick: async () => { state.voiceOn = !state.voiceOn; await store.set({ voiceOn: state.voiceOn });
          if (!state.voiceOn) send({ type: "stop" }); state.lastSig = ""; scan(); } },
        state.voiceOn ? "🔊 Asistan açık" : "🔈 Asistan"),
      h("button", { class: "icon", title: state.collapsed ? "Aç" : "Küçült",
        onclick: () => { state.collapsed = !state.collapsed; render(); } }, state.collapsed ? "◂" : "▸")));
    if (state.collapsed) return;

    if (state.error) {
      panel.append(h("div", { class: "err" }, "Agent sunucusuna ulaşılamadı. Proje klasöründe ",
        h("code", {}, "agent_baslat.cmd"), " dosyasını çalıştır (", h("code", {}, "python -m gip.agent_server"), ")."));
      return;
    }
    if (!p) {
      panel.append(h("div", { class: "empty", style: "padding:14px" }, "Gelen kutusu okunuyor…",
        state.diag ? h("div", { class: "sub", style: "margin-top:6px" }, state.diag) : null,
        h("div", { style: "margin-top:8px" }, h("button", { onclick: () => { state.lastSig = ""; state.busy = false; scan(); } }, "Tekrar dene"))));
      return;
    }

    const jobs = p.jobs;
    const isToday = (j) => j.deadline && j.deadline.today;
    const groups = {
      bugun: ["Bugün", jobs.filter((j) => isToday(j) && j.kind !== "done")],
      bekleyen: ["Yanıt bekliyor", jobs.filter((j) => j.waiting.length)],
      degisen: ["Tarihi değişen", jobs.filter((j) => j.previous)],
      tumu: ["Tümü", jobs],
    };
    panel.append(h("div", { class: "tabs" },
      h("span", { class: `badge${p.method === "bilge" ? "" : " bm25"}`, title: p.note || "" },
        p.method === "bilge" ? `BİLGE · eşik ${p.threshold}` : "BM25 · BİLGE kapalı"),
      Object.entries(groups).map(([k, [label, arr]]) =>
        h("button", { class: `tab${state.tab === k ? " sel" : ""}`, onclick: () => { state.tab = k; render(); } },
          `${label} ${arr.length}`))));

    const list = h("div", { class: "list" });
    const hereId = state.openId && p.email_job[state.openId];
    const here = hereId && jobs.find((j) => j.id === hereId);
    if (here) list.append(jobCard(here, { here: true }));
    const flashJobs = new Set([...(state.flash || [])].map((id) => p.email_job[id]).filter(Boolean));
    const arr = groups[state.tab][1].filter((j) => j !== here);
    if (!arr.length && !here) list.append(h("div", { class: "empty" }, "Bu görünümde iş yok."));
    for (const j of arr) list.append(jobCard(j, { flash: flashJobs.has(j.id) }));
    panel.append(list);

    if (state.speech) {
      panel.append(h("div", { class: "speech", lang: "tr" },
        h("div", { class: "hd" }, `🎙️ Asistan · ${state.speech.kind}`, h("span", { class: "ai" }, "Yapay zekâ sesi"),
          h("span", {}, state.speech.audio)),
        h("div", { class: "tx" }, state.speech.text)));
    }
  }

  document.body.append(host);
  store.get(["voiceOn"]).then((s) => {
    if (state.seen === null) state.voiceOn = !!s.voiceOn;
    render();
  });
  render();
  let timer = null;
  new MutationObserver((muts) => {
    if (muts.every((m) => host.contains(m.target))) return;
    clearTimeout(timer);
    timer = setTimeout(scan, 1200);
  }).observe(document.body, { childList: true, subtree: true });
  window.addEventListener("hashchange", () => setTimeout(scan, 600));
  setInterval(scan, 20000);
  setTimeout(scan, 1500);
})();
