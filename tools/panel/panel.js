"use strict";

const $ = (selector, parent = document) => parent.querySelector(selector);
const state = { servers: [], jobs: [], current: "local", status: null, selected: new Set(), key: false, options: null };
const DOLLARS = new Intl.NumberFormat("en", { style: "currency", currency: "USD", maximumFractionDigits: 3 });

async function api(name, data = {}) {
  let reply;
  try {
    reply = await fetch(`/api/${name}`, { method: "POST", headers: { "X-Panel": "1" }, body: JSON.stringify(data) });
  } catch {
    throw new Error("The panel does not answer. Is ./ctf.sh panel still running?");
  }
  const body = await reply.json();
  if (!reply.ok) throw new Error(body.error);
  return body;
}

// Creates an element. Text from servers is only ever set as text, never as HTML.
function element(tag, options = {}, ...children) {
  const item = document.createElement(tag);
  for (const [key, value] of Object.entries(options)) {
    if (key.startsWith("on")) item.addEventListener(key.slice(2), value);
    else if (key in item) item[key] = value;
    else item.setAttribute(key, value);
  }
  item.append(...children);
  return item;
}

function show(message, place = $("#message")) {
  place.textContent = message || "";
  place.hidden = !message;
}

const server = () => state.servers.find(item => item.id === state.current);
const shown = () => (state.status?.challenges || []).filter(item =>
  (!$("#level").value || item.level === $("#level").value) &&
  `${item.id} ${item.topics}`.toLowerCase().includes($("#search").value.trim().toLowerCase()));
const busy = id => state.jobs.some(job => job.server === state.current && ["waiting", "running"].includes(job.state) &&
  job.label.split(/[:,] /).includes(id));

// ---- Drawing ----------------------------------------------------------------

function drawServers() {
  const entry = (id, name) => element("button", {
    textContent: name, "aria-current": String(id === state.current), onclick: () => choose(id) });
  $("#servers").replaceChildren(entry("local", "This computer"), ...state.servers.map(item => entry(item.id, item.name)));
  const item = server();
  $("#name").textContent = item ? item.name : "This computer";
  $("#details").textContent = item ? `${item.address} · ${item.region} · ${item.plan}` : "";
  for (const id of ["log", "access", "delete"]) $(`#${id}`).hidden = !item;
}

function drawChallenges() {
  const items = shown(), ready = Boolean(state.status) && state.status.setup !== "running";
  $("#challenges").replaceChildren(...items.map(item => {
    const working = busy(item.id);
    const button = (action, text) => element("button", {
      textContent: text, disabled: working || !ready, onclick: () => act(action, [item.id]) });
    const safe = /^https?:\/\//.test(item.url);
    return element("tr", {},
      element("td", {}, element("input", { type: "checkbox", checked: state.selected.has(item.id),
        "aria-label": `Select ${item.id}`, onchange: event => {
          state.selected[event.target.checked ? "add" : "delete"](item.id);
          drawSelection();
        } })),
      element("td", {}, item.id, element("small", { textContent: item.issue ? "Known issue: does not start" : item.topics })),
      element("td", { textContent: item.level }),
      element("td", { textContent: working ? "working …" : item.running ? "running" : "stopped",
        className: item.running && !working ? "running" : "muted" }),
      element("td", {}, item.running && safe
        ? element("a", { href: item.url, target: "_blank", rel: "noopener noreferrer", textContent: item.url }) : "–"),
      element("td", {}, element("button", { textContent: "Task", disabled: !item.briefing, onclick: () => showTask(item) }),
        item.running ? button("down", "Stop") : button("up", "Start"),
        element("button", { textContent: "Flags", onclick: () => secrets([item.id]) })));
  }));
  drawSelection();
}

function drawSelection() {
  const items = shown().map(item => item.id), count = state.selected.size;
  const ready = Boolean(state.status) && state.status.setup !== "running";
  $("#count").textContent = count ? `${count} selected` : "";
  $("#all").checked = items.length > 0 && items.every(id => state.selected.has(id));
  for (const button of document.querySelectorAll("[data-bulk]")) button.disabled = !count || !ready;
}

function drawSetup() {
  const { setup, error } = state.status || {};
  const text = setup === "running" ? "The server is being set up. This takes a few minutes, see the setup log."
    : setup === "failed" ? "The setup did not finish without errors, see the setup log." : error;
  show(text, $("#setup"));
}

function drawJobs() {
  const open = new Set([...document.querySelectorAll("#jobs details[open]")].map(item => item.dataset.job));
  const name = id => state.servers.find(item => id.endsWith(item.id))?.name || (id === "local" ? "This computer" : "Server");
  const list = state.jobs.map(job => {
    const item = element("details", { open: open.has(String(job.id)) },
      element("summary", {}, element("b", { className: job.state, textContent: job.state }),
        ` ${name(job.server)} · ${job.label} · ${new Date(job.time * 1000).toLocaleTimeString()}`),
      element("pre", { textContent: job.output || "No output yet." }));
    item.dataset.job = job.id;
    return item;
  });
  $("#jobs").replaceChildren(...(list.length ? list : [element("p", { className: "muted", textContent: "Nothing yet." })]));
}

// ---- Loading ----------------------------------------------------------------

async function loadOverview() {
  const data = await api("overview");
  Object.assign(state, { servers: data.servers, jobs: data.jobs, key: data.key });
  show(data.error);
  if (state.current !== "local" && !server() && !data.error) await choose("local");
  drawServers();
  drawJobs();
}

async function loadStatus() {
  const id = state.current;
  let status;
  if (id !== "local" && !server()?.active) {
    status = { setup: "running", challenges: [], error: "" };
  } else {
    try {
      status = await api("status", { server: id });
    } catch (error) {
      // A new server does not accept connections in its first minutes.
      const young = id !== "local" && Date.now() - new Date(server()?.created) < 10 * 60 * 1000;
      status = young ? { setup: "running", challenges: [], error: "" }
        : { setup: "", challenges: state.status?.challenges || [], error: error.message };
    }
  }
  if (id !== state.current) return;
  state.status = status;
  drawSetup();
  drawChallenges();
}

async function choose(id) {
  Object.assign(state, { current: id, status: null });
  state.selected.clear();
  drawServers();
  drawSetup();
  drawChallenges();
  await loadStatus();
}

// Asks for jobs often while something is running, and for everything else rarely.
let round = 0;
async function refresh() {
  try {
    const active = job => ["waiting", "running"].includes(job.state);
    const before = state.jobs.filter(active).map(job => job.id);
    if (round++ % 10 === 0) await loadOverview();
    else if (before.length) { state.jobs = await api("jobs"); drawJobs(); drawChallenges(); }
    const finished = state.jobs.some(job => before.includes(job.id) && !active(job));
    if (finished) await loadOverview();
    if (finished || round % 5 === 1) await loadStatus();
  } catch (error) {
    show(error.message);
  }
  setTimeout(refresh, 2000);
}

// ---- Actions ----------------------------------------------------------------

async function act(action, challenges) {
  const question = { reset: "Reset", rotate: "Create new flags and passwords for" }[action];
  if (question && !confirm(`${question} ${challenges.join(", ")}? Open terminals and sessions will end.`)) return;
  try {
    await api("action", { server: state.current, action, challenges });
    state.jobs = await api("jobs");
    show("");
    drawJobs();
    drawChallenges();
  } catch (error) {
    show(error.message);
  }
}

function copyButton(text, value) {
  const button = element("button", { type: "button", textContent: text, onclick: async () => {
    await navigator.clipboard.writeText(value);
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = text; }, 1500);
  } });
  return button;
}

// Briefings only use headings, paragraphs, bold text and code.
function briefing(text) {
  return text.trim().split(/\n\s*\n/).map(block => {
    const heading = /^#+ /.test(block);
    const parts = block.replace(/^#+ /, "").split(/(\*\*.+?\*\*|`[^`]+`)/s).map(part =>
      /^\*\*.+\*\*$/s.test(part) ? element("b", { textContent: part.slice(2, -2) })
        : /^`.+`$/s.test(part) ? element("code", { textContent: part.slice(1, -1) }) : part);
    return element(heading ? "h2" : "p", {}, ...parts);
  });
}

function showTask(item) {
  $("#task").replaceChildren(...briefing(item.briefing));
  $("#task-dialog").showModal();
}

async function secrets(challenges) {
  try {
    const items = await api("secrets", { server: state.current, challenges });
    $("#secrets").replaceChildren(...items.map(item => {
      const box = element("div", { className: "secret" }, element("h3", { textContent: item.id }));
      const row = (name, value) => box.append(element("p", {}, `${name}:`, element("code", { textContent: value }),
        copyButton("Copy", value)));
      for (const [name, value] of Object.entries(item.flags)) row(name, value);
      if (item.password) row("Terminal password", item.password);
      if (!Object.keys(item.flags).length) box.append(element("p", { textContent: "Not started yet, so there are no flags." }));
      else {
        const access = `\n**Address:** ${item.url}\n${item.password ? `**Terminal password:** ${item.password}\n` : ""}`;
        box.append(element("p", {}, copyButton("Copy briefing for participants", item.briefing.trimEnd() + "\n" + access)));
      }
      return box;
    }));
    $("#secrets-dialog").showModal();
  } catch (error) {
    show(error.message);
  }
}

function accessOf(form) {
  return { admin: form.admin.value, participants: form.participants.value, everyone: form.everyone.checked };
}

// Sends a dialog and keeps it open if something is wrong.
function onSubmit(form, work) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = $(".buttons:last-child button:last-child", form);
    button.disabled = true;
    show("", $(".message", form));
    try {
      await work(form);
      form.closest("dialog").close();
      await loadOverview();
    } catch (error) {
      show(error.message, $(".message", form));
    }
    button.disabled = false;
  });
}

function options(select, items, value) {
  select.replaceChildren(...items.map(([id, text]) => element("option", { value: id, textContent: text })));
  if (items.some(([id]) => id === value)) select.value = value;
}

function drawPlans() {
  const form = $("#new-form"), region = form.region.value, before = form.plan.value;
  const plans = state.options.plans.filter(plan => plan.regions.includes(region));
  const fitting = plans.find(plan => plan.ram >= 4096);
  options(form.plan, plans.map(plan => [plan.id,
    `${plan.ram / 1024} GB, ${plan.cpus} CPU, ${DOLLARS.format(plan.month)} a month (${plan.id})`]),
    plans.some(plan => plan.id === before) ? before : fitting?.id);
  drawPrice();
}

function drawPrice() {
  const plan = state.options.plans.find(item => item.id === $("#new-form").plan.value);
  $("#price").textContent = plan ? `About ${DOLLARS.format(plan.hour)} an hour, at most ${DOLLARS.format(plan.month)} a month, `
    + "without tax. Vultr charges this until you delete the server." : "No size is available in this region.";
}

async function drawPicks() {
  const form = $("#new-form"), branch = form.branch.value;
  $("#picks").textContent = "Loading …";
  try {
    const items = await api("branch", { branch });
    if (branch !== form.branch.value) return;
    $("#picks").replaceChildren(...items.map(item => element("label", {},
      element("input", { type: "checkbox", value: item.id, disabled: item.issue, "data-level": item.level }),
      ` ${item.id} `, element("span", { className: "muted", textContent: item.issue ? "does not start" : item.level }))));
  } catch (error) {
    $("#picks").textContent = error.message;
  }
}

$("#new").addEventListener("click", async () => {
  const form = $("#new-form"), button = $("#new");
  if (!state.key) return show("To create servers, add CTF_VULTR_KEY to config.env and restart the panel. See deploy/README.md.");
  button.disabled = true;
  try {
    state.options = await api("options");
    const regions = state.options.regions.sort((a, b) =>
      (b.continent === "Europe") - (a.continent === "Europe") || a.name.localeCompare(b.name));
    options(form.region, regions.map(region => [region.id, region.name]), form.region.value || "fra");
    options(form.branch, state.options.branches.map(name => [name, name]), form.branch.value || "main");
    form.admin.value ||= state.options.address;
    drawPlans();
    drawPicks();
    show("", $(".message", form));
    $("#new-dialog").showModal();
  } catch (error) {
    show(error.message);
  }
  button.disabled = false;
});

$("#access").addEventListener("click", async () => {
  const form = $("#access-form");
  try {
    const data = await api("access", { server: state.current }), everyone = data.participants.includes("0.0.0.0/0");
    $("#current").textContent = `SSH is open for ${data.admin.join(", ") || "nobody"}. Your address is now ${data.address || "unknown"}.`;
    form.admin.value = data.address || data.admin[0] || "";
    form.everyone.checked = everyone;
    form.participants.value = everyone ? "" : data.participants.join(", ");
    show("", $(".message", form));
    $("#access-dialog").showModal();
  } catch (error) {
    show(error.message);
  }
});

$("#delete").addEventListener("click", () => {
  $("#delete-form").reset();
  $("#delete-name").textContent = server().name;
  show("", $("#delete-form .message"));
  $("#delete-dialog").showModal();
});

$("#log").addEventListener("click", async () => {
  try {
    $("#log-text").textContent = await api("log", { server: state.current });
    $("#log-dialog").showModal();
    $("#log-text").scrollTop = $("#log-text").scrollHeight;
  } catch (error) {
    show(`The log is not available yet. ${error.message}`);
  }
});

onSubmit($("#new-form"), async form => {
  const challenges = [...document.querySelectorAll("#picks input:checked")].map(item => item.value);
  const { id } = await api("create", { name: form.name.value, region: form.region.value, plan: form.plan.value,
    branch: form.branch.value, challenges, ...accessOf(form) });
  form.name.value = "";
  await loadOverview();
  choose(id);
});
onSubmit($("#access-form"), form => api("access", { server: state.current, ...accessOf(form) }));
onSubmit($("#delete-form"), form => api("delete", { server: state.current, name: form.name.value }));

$("#new-form").region.addEventListener("change", drawPlans);
$("#new-form").plan.addEventListener("change", drawPrice);
$("#new-form").branch.addEventListener("change", drawPicks);
for (const level of ["all", "easy", "medium", "hard", "expert", "none"]) {
  $("#pick").append(element("button", { type: "button", textContent: level, onclick: () => {
    for (const item of document.querySelectorAll("#picks input:not(:disabled)")) {
      if (level === "all" || level === "none") item.checked = level === "all";
      else if (item.dataset.level === level) item.checked = true;
    }
  } }));
}
for (const button of document.querySelectorAll("[data-close]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}
for (const button of document.querySelectorAll("[data-bulk]")) {
  button.addEventListener("click", () => {
    const challenges = [...state.selected].sort();
    button.dataset.bulk === "secrets" ? secrets(challenges) : act(button.dataset.bulk, challenges);
  });
}
$("#level").addEventListener("change", drawChallenges);
$("#search").addEventListener("input", drawChallenges);
$("#all").addEventListener("change", event => {
  for (const item of shown()) state.selected[event.target.checked ? "add" : "delete"](item.id);
  drawChallenges();
});
refresh();
