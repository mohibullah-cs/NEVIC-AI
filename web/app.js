"use strict";
const $ = (id) => document.getElementById(id);
const state = { id: null, chats: [], busy: false };

// Build elements with textContent so untrusted text is never parsed as HTML.
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, method = "GET", body) {
  const res = await fetch(path, {
    method,
    headers: method === "GET" ? {} : { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

// Markdown: parse, sanitise, then add highlighting and copy buttons.
function renderMarkdown(text) {
  const box = el("div", "md");
  box.innerHTML = DOMPurify.sanitize(marked.parse(text, { gfm: true, breaks: true }), {
    // No images or forms: a malicious web page could use them to leak chat data.
    FORBID_TAGS: ["img", "picture", "source", "video", "audio", "form", "input", "button", "style", "iframe"],
    FORBID_ATTR: ["style", "id", "name"],
  });
  box.querySelectorAll("a").forEach((a) => { a.target = "_blank"; a.rel = "noopener noreferrer"; });
  box.querySelectorAll("pre code").forEach((code) => {
    const lang = (code.className.match(/language-([\w+#-]+)/) || [])[1] || "text";
    if (hljs.getLanguage(lang)) hljs.highlightElement(code);
    const wrap = el("div", "code");
    const head = el("div", "code-head");
    head.append(el("span", "", lang), copyButton(() => code.textContent));
    const pre = code.parentElement;
    pre.replaceWith(wrap);
    wrap.append(head, pre);
  });
  return box;
}

function copyButton(getText) {
  const b = el("button", "copy", "Copy");
  b.type = "button";
  b.onclick = async () => {
    try { await navigator.clipboard.writeText(getText()); b.textContent = "Copied ✓"; }
    catch { b.textContent = "Copy failed"; }
    setTimeout(() => (b.textContent = "Copy"), 1500);
  };
  return b;
}

const TOOL_LABELS = {
  calculator: "Calculator",
  web_search: "Web search",
  current_time: "Current time",
  days_between: "Date calculator",
  unit_converter: "Unit converter",
  save_note: "Save note",
  list_notes: "View notes",
  delete_note: "Delete note",
  text_stats: "Text statistics",
};

function friendlyToolName(name) {
  return TOOL_LABELS[name] || name.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function toolCard(name, args) {
  const card = el("details", "tool");
  const summary = el("summary");
  summary.append(el("span", "", "⚙"), el("code", "", friendlyToolName(name)), el("span", "state", "Working…"));
  card.append(summary, el("pre", "", `Input: ${args}`));
  return card;
}

function finishTool(card, ok, result) {
  card.classList.add(ok ? "ok" : "bad");
  card.querySelector(".state").textContent = ok ? "✓ Complete" : "✗ Failed";
  card.append(el("pre", "", `Output: ${result}`));
}

function addMessage(role) {
  const msg = el("article", `msg ${role}`);
  const body = el("div", "body");
  if (role === "assistant") msg.append(document.querySelector(".brand .logo").cloneNode(true));
  msg.append(body);
  $("messages").append(msg);
  $("welcome").hidden = true;
  return body;
}

function showAnswer(body, text) {
  body.append(renderMarkdown(text), copyButton(() => text));
}

const scrollDown = () => ($("chat").scrollTop = $("chat").scrollHeight);
const closeSidebar = () => document.body.classList.remove("open");

function renderHistory() {
  const filter = $("search").value.toLowerCase();
  const nav = $("history");
  nav.replaceChildren();
  for (const chat of state.chats.filter((c) => c.title.toLowerCase().includes(filter))) {
    const row = el("div", `item${chat.id === state.id ? " active" : ""}`);
    const open = el("button", "open", chat.title);
    open.onclick = () => openChat(chat.id);
    const rename = el("button", "act", "✎");
    rename.setAttribute("aria-label", "Rename chat");
    rename.onclick = async () => {
      const title = prompt("Rename chat", chat.title);
      if (title && title.trim()) {
        await api(`/api/conversations/${chat.id}`, "PATCH", { title });
        await loadHistory();
      }
    };
    const remove = el("button", "act", "✕");
    remove.setAttribute("aria-label", "Delete chat");
    remove.onclick = async () => {
      if (state.busy || !confirm(`Delete "${chat.title}"?`)) return;
      await api(`/api/conversations/${chat.id}`, "DELETE", {});
      if (chat.id === state.id) newChat();
      await loadHistory();
    };
    row.append(open, rename, remove);
    nav.append(row);
  }
  if (!nav.children.length) nav.append(el("p", "empty", filter ? "No matches." : "No chats yet."));
  $("title").textContent = state.chats.find((c) => c.id === state.id)?.title || "New chat";
}

async function loadHistory() {
  state.chats = await api("/api/conversations");
  renderHistory();
}

function newChat() {
  if (state.busy) return;
  state.id = null;
  $("messages").replaceChildren();
  $("welcome").hidden = false;
  renderHistory();
  closeSidebar();
}

async function openChat(id) {
  if (state.busy) return;
  try {
    const messages = await api(`/api/conversations/${id}`);
    state.id = id;
    $("messages").replaceChildren();
    for (const m of messages) {
      const body = addMessage(m.role);
      if (m.role === "user") { body.textContent = m.content; continue; }
      for (const t of m.tools) {
        const card = toolCard(t.name, t.arguments);
        finishTool(card, t.ok, t.result);
        body.append(card);
      }
      showAnswer(body, m.content);
    }
    renderHistory();
    closeSidebar();
    scrollDown();
  } catch (err) { alert(err.message); }
}

// Read the reply as it arrives: one JSON event per line.
async function send(text) {
  if (state.busy || !text.trim()) return;
  state.busy = true;
  $("send").disabled = true;
  addMessage("user").textContent = text;
  const body = addMessage("assistant");
  const typing = el("div", "typing", "Thinking…");
  body.append(typing);
  $("input").value = "";
  resize();
  scrollDown();

  const cards = {};
  let finished = false;
  const fail = (message) => {
    typing.remove();
    const box = el("div", "error", message);
    const retry = el("button", "copy", "Retry");
    retry.onclick = () => {
      if (state.busy) return;
      body.parentElement.previousElementSibling.remove();
      body.parentElement.remove();
      send(text);
    };
    box.append(document.createElement("br"), retry);
    body.append(box);
  };
  const handle = (event) => {
    if (event.type === "tool_start") {
      cards[event.id] = toolCard(event.name, event.arguments);
      body.insertBefore(cards[event.id], typing);
    } else if (event.type === "tool_result") {
      finishTool(cards[event.id], event.ok, event.result);
    } else {
      finished = true;
      if (event.conversation_id) state.id = event.conversation_id;
      if (event.type === "final") { typing.remove(); showAnswer(body, event.content); }
      else fail(event.message);
    }
    scrollDown();
  };

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, conversation_id: state.id }),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `Request failed (${res.status})`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      lines.filter(Boolean).forEach((l) => handle(JSON.parse(l)));
    }
    if (!finished) throw new Error("The connection closed before the reply finished.");
  } catch (err) {
    fail(err.message === "Failed to fetch" ? "Cannot reach the NEVIC server. Is it still running?" : err.message);
  } finally {
    state.busy = false;
    $("send").disabled = false;
    await loadHistory().catch(() => {});
    scrollDown();
  }
}

function resize() {
  const box = $("input");
  box.style.height = "auto";
  box.style.height = `${box.scrollHeight}px`;
}

$("composer").onsubmit = (e) => { e.preventDefault(); send($("input").value); };
$("input").oninput = resize;
$("input").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($("input").value); }
};
$("suggestions").onclick = (e) => { if (e.target.tagName === "BUTTON") send(e.target.textContent); };
$("new-chat").onclick = newChat;
$("search").oninput = renderHistory;
$("menu").onclick = () => document.body.classList.add("open");
$("scrim").onclick = closeSidebar;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSidebar(); });

// Colour theme, remembered in this browser.
function setTheme(name) {
  const buttons = [...document.querySelectorAll("#themes button")];
  if (!buttons.some((b) => b.dataset.theme === name)) name = "ocean";
  document.documentElement.dataset.theme = name;
  buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.theme === name)));
  document.querySelector('meta[name="theme-color"]').content =
    getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  try { localStorage.setItem("nevic-theme", name); } catch { /* storage blocked */ }
}
$("themes").onclick = (e) => { if (e.target.dataset.theme) setTheme(e.target.dataset.theme); };
let savedTheme;
try { savedTheme = localStorage.getItem("nevic-theme"); } catch { /* storage blocked */ }
setTheme(savedTheme);

(async function init() {
  try {
    const status = await api("/api/status");
    $("banner").hidden = status.has_api_key;
    $("tool-count").textContent = `(${status.tools.length})`;
    for (const tool of status.tools) {
      const li = el("li", "", friendlyToolName(tool.name));
      li.title = tool.description;
      $("tool-list").append(li);
    }
    await loadHistory();
  } catch {
  }
})();
