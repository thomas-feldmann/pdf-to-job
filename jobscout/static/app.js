"use strict";
const STATUSES = ["new", "saved", "applied", "interview", "offer", "rejected", "hidden"];
const form = document.getElementById("filter");
const list = document.getElementById("list");
const detail = document.getElementById("detail");
let current = null;
let loadNumber = 0;

// Build elements only with textContent: ads come from other websites and must never run as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function stars(n) {
  const node = el("span", { className: "stars", textContent: "★".repeat(n) + "☆".repeat(5 - n) });
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", `${n} of 5 stars`);
  return node;
}

async function api(path, body) {
  const options = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

async function loadList() {
  const mine = ++loadNumber;
  const jobs = await api("/api/jobs?" + new URLSearchParams(new FormData(form)));
  if (mine !== loadNumber) return; // A newer search is already running.
  document.getElementById("count").textContent = jobs.length === 1 ? "1 ad" : `${jobs.length} ads`;
  list.replaceChildren(...jobs.map((job) => {
    const line = [job.company, job.location].filter(Boolean).join(", ");
    const button = el("button", { type: "button", onclick: () => run(() => open(job.id)) },
      el("strong", { textContent: job.title }), el("span", { className: "muted", textContent: line }),
      el("br"), stars(job.shown_stars));
    if (job.status !== "new") button.append(el("span", { className: "tag", textContent: job.status }));
    if (job.closed) button.append(el("span", { className: "tag", textContent: "closed" }));
    button.dataset.id = job.id;
    button.setAttribute("aria-current", job.id === current);
    return el("li", {}, button);
  }));
}

function choice(label, options, value, onchange) {
  const select = el("select", { onchange: () => onchange(select.value) },
    ...options.map(([v, text]) => el("option", { value: v, textContent: text })));
  select.value = value;
  return el("label", {}, label, select);
}

async function open(id) {
  const job = await api(`/api/jobs/${id}`);
  current = id;
  for (const b of list.querySelectorAll("button")) b.setAttribute("aria-current", Number(b.dataset.id) === id);
  const save = (change) => run(async () => { await api(`/api/jobs/${id}`, change); await loadList(); });
  const money = (n) => n.toLocaleString("en");
  const pay = [...new Set([job.salary_from, job.salary_to].filter(Boolean))].map(money).join(" to ");
  const facts = [job.company, job.location, job.remote && !/remote/i.test(job.location) && "remote", pay && `${pay} ${job.currency}`,
    job.posted && `posted ${job.posted}`].filter(Boolean).join(" · ");
  const note = el("textarea", { value: job.note, onchange: () => save({ note: note.value }) });
  note.setAttribute("aria-label", "Your note");
  const parts = [el("h2", { textContent: job.title }), el("p", { className: "muted", textContent: facts }),
    stars(job.shown_stars)];
  if (/^https?:\/\//i.test(job.url)) {
    parts.push(el("p", {}, el("a", { href: job.url, target: "_blank", rel: "noopener noreferrer", textContent: job.url })));
  }
  parts.push(el("div", { className: "controls" },
    choice("Status", STATUSES.map((s) => [s, s]), job.status, (v) => save({ status: v })),
    choice("Your rating", [["", "automatic"], ...[0, 1, 2, 3, 4, 5].map((n) => [String(n), String(n)])],
      String(job.own_stars ?? ""), (v) => run(async () => {
        await api(`/api/jobs/${id}`, { own_stars: v === "" ? null : Number(v) });
        await loadList();
        await open(id);
      }))));
  parts.push(el("h3", { textContent: "Note" }), note, el("h3", { textContent: "Why this rating?" }),
    el("ul", {}, ...job.reasons.split("\n").filter(Boolean).map((r) => el("li", { textContent: r }))),
    el("h3", { textContent: "Ad" }), el("div", { className: "text", textContent: job.text || "No text stored." }));
  detail.replaceChildren(...parts);
  // On small screens the ad is below the list, so move there.
  if (matchMedia("(max-width: 50rem)").matches) detail.scrollIntoView();
}

async function run(action) {
  try { await action(); } catch (e) {
    document.getElementById("count").textContent = `Something went wrong: ${e.message}`;
  }
}

form.elements.status.append(...STATUSES.map((s) => el("option", { value: s, textContent: s })));
form.addEventListener("input", () => run(loadList));
form.addEventListener("submit", (e) => e.preventDefault());
run(loadList);
