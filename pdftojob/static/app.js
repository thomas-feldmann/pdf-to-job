"use strict";
const STATUSES = ["new", "saved", "applied", "interview", "offer", "rejected", "hidden"];
const form = document.getElementById("filter");
const list = document.getElementById("list");
const detail = document.getElementById("detail");
let current = null;
let loadNumber = 0;

function stars(n) {
  const node = el("span", { className: "stars", textContent: "★".repeat(n) + "☆".repeat(5 - n) });
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", `${n} of 5 stars`);
  return node;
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
    if (job.places > 1) button.append(el("span", { className: "tag", textContent: `+${job.places - 1} more` }));
    if (job.site) button.append(el("span", { className: "tag", textContent: job.site }));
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
    if (job.site) parts.push(el("p", {}, "Source: ", el("a", { href: job.url, target: "_blank", rel: "noopener", textContent: job.site })));
  }
  parts.push(applyBox(job, save));
  parts.push(el("p", {}, el("a", { className: "cv-link", href: `cv?job=${id}`, textContent: job.has_cv ? "Open the CV for this job" : "Adapt your CV to this job" })));
  parts.push(el("div", { className: "controls" },
    choice("Status", STATUSES.map((s) => [s, s]), job.status, (v) => save({ status: v })),
    choice("Your rating", [["", "automatic"], ...[0, 1, 2, 3, 4, 5].map((n) => [String(n), String(n)])],
      String(job.own_stars ?? ""), (v) => run(async () => {
        await api(`/api/jobs/${id}`, { own_stars: v === "" ? null : Number(v) });
        await loadList();
        await open(id);
      }))));
  if (job.others.length) {
    parts.push(el("h3", { textContent: "Same job in other places" }), el("ul", { className: "places" },
      ...job.others.map((o) => el("li", {}, el("button", { type: "button", onclick: () => run(() => open(o.id)),
        textContent: (o.location || o.title) + (o.status === "new" ? "" : ` (${o.status})`) })))));
  }
  parts.push(el("h3", { textContent: "Note" }), note, el("h3", { textContent: "Why this rating?" }),
    el("ul", {}, ...job.reasons.split("\n").filter(Boolean).map((r) => el("li", { textContent: r }))),
    el("h3", { textContent: "Ad" }), el("div", { className: "text", textContent: job.text || "No text stored." }));
  detail.replaceChildren(...parts);
  // On small screens the ad is below the list, so move there.
  if (matchMedia("(max-width: 50rem)").matches) detail.scrollIntoView();
}

// One click opens the application page. Only the user knows whether the application was really sent.
function applyBox(job, save) {
  const box = el("p", { className: "apply" });
  if (!/^https?:\/\//i.test(job.url) || !["new", "saved", "hidden"].includes(job.status)) return box;
  box.append(el("a", { className: "button main", href: job.url, target: "_blank", rel: "noopener noreferrer", textContent: "Apply", onclick: () => setTimeout(() => {
    box.replaceChildren("The application page is open in a new tab. Did you send your application? ",
      el("button", { type: "button", textContent: "Yes, mark as applied", onclick: async () => {
        await save({ status: "applied" });
        await run(() => open(job.id));
      } }));
  }) }));
  return box;
}

async function run(action) {
  try { await action(); } catch (e) {
    document.getElementById("count").textContent = `Something went wrong: ${e.message}`;
  }
}

// Reading the job boards runs in the background on the server.
const progress = document.getElementById("progress");
const fetchButton = document.getElementById("fetch");

async function follow() {
  fetchButton.disabled = true;
  progress.hidden = false;
  try {
    for (;;) {
      const s = await api("/api/fetch");
      if (!s.running) {
        progress.textContent = `Finished: ${s.done} of ${s.total} sources read.` + (s.errors.length ? ` Problems: ${s.errors.join("; ")}` : "");
        break;
      }
      progress.textContent = `Reading job boards… ${s.done + s.errors.length} of ${s.total} done. This can take a few minutes.`;
      await loadList();
      await new Promise((r) => setTimeout(r, 2000));
    }
    await loadList();
  } catch (e) { progress.textContent = `Something went wrong: ${e.message}`; }
  fetchButton.disabled = false;
}

fetchButton.addEventListener("click", async () => {
  try { await api("/api/fetch", {}); } catch (e) {
    progress.hidden = false;
    progress.textContent = `That did not work: ${e.message}`;
    return;
  }
  await follow();
});

// Settings: the page keeps a copy, changes it and sends it back as a whole when you press "Save".
const panel = document.getElementById("settings");
const toggle = document.getElementById("toggle");

function field(label, input) {
  return el("label", {}, label, input);
}

function words(value) {
  return el("textarea", { value: (value || []).join("\n"), rows: Math.min(8, Math.max(2, (value || []).length + 1)), spellcheck: false });
}

const lines = (area) => area.value.split("\n").map((w) => w.trim()).filter(Boolean);

function numberInput(value, step) {
  return el("input", { type: "number", step, value: value ?? "" });
}

function ruleRow(rule) {
  const points = numberInput(rule.points, "any");
  const area = words(rule.words);
  const row = el("div", { className: "rule" }, field("Points", points), field("Words, one per line", area));
  row.append(el("button", { type: "button", textContent: "Remove", onclick: () => row.remove() }));
  row.read = () => ({ words: lines(area), points: Number(points.value) });
  return row;
}

function countryList(countries, value) {
  const list = el("select", {}, el("option", { value: "", textContent: "All countries" }),
    ...countries.map(([code, text]) => el("option", { value: code, textContent: text })));
  list.value = value || "";
  return list;
}

function sourceRow(source, data) {
  const name = el("input", { value: source.name || "" });
  const row = el("div", { className: "source" }, field(`${source.type}: ${source.board}`, name));
  if (data.with_country.includes(source.type)) {
    row.country = countryList(data.countries, source.country);
    row.append(field("Country you want to work from", row.country));
  }
  if (data.searches.includes(source.type)) {
    row.search = el("input", { value: source.search || "" });
    row.append(field("Only ads found with", row.search));
  }
  row.append(el("button", { type: "button", textContent: "Remove", onclick: () => row.remove() }));
  row.read = () => {
    const result = { ...source, name: name.value.trim() || source.board };
    if (row.search) result.search = row.search.value.trim();
    if (row.country) result.country = row.country.value;
    return result;
  };
  return row;
}

async function showSettings() {
  const data = await api("/api/settings");
  const old = data.rating;
  const message = el("p", { className: "message" });
  message.setAttribute("role", "status");
  const attempt = async (button, action) => {
    button.disabled = true;
    try { await action(); } catch (e) { message.textContent = `That did not work: ${e.message}`; }
    button.disabled = false;
  };

  const sources = el("div", {}, ...data.sources.map((s) => sourceRow(s, data)));
  const address = el("input", { type: "text", inputMode: "url", placeholder: "https://jobs.example.com/company" });
  const find = el("button", { type: "submit", textContent: "Find and add" });
  const finder = el("form", { onsubmit: (e) => {
    e.preventDefault();
    if (!address.value.trim()) return;
    attempt(find, async () => {
      message.textContent = "Looking for the job board…";
      const found = await api("/api/find", { url: address.value });
      if ([...sources.children].some((r) => r.read().type === found.type && r.read().board === found.board)) {
        message.textContent = `${found.name} is already in the list.`;
        return;
      }
      sources.append(sourceRow({ type: found.type, board: found.board, name: found.name }, data));
      address.value = "";
      message.textContent = `Found ${found.name} (${found.type})` +
        (found.has_ads ? "." : ", but it has no ads at the moment. Check that this is the right company.") + " Press Save to keep it.";
    });
  } }, field("Address of a careers page or of one of its ads", address), find);

  const rules = { title: null, text: null };
  const ruleBox = (key, title, hint) => {
    rules[key] = el("div", {}, ...(old[key] || []).map(ruleRow));
    return [el("h3", { textContent: title }), el("p", { className: "muted", textContent: hint }), rules[key],
      el("button", { type: "button", textContent: "Add rule", onclick: () => rules[key].append(ruleRow({ words: [], points: 1 })) })];
  };
  const lists = { exclude_title: words(old.exclude_title), exclude_text: words(old.exclude_text), near: words(old.near) };
  const numbers = { near_points: numberInput(old.near_points ?? 0.5, "any"), remote_points: numberInput(old.remote_points ?? 0.5, "any"),
    far_limit: numberInput(old.far_limit ?? 3, 1), min_salary: numberInput(old.min_salary, 1) };
  const currency = el("input", { value: old.currency || "EUR", maxLength: 3 });
  const minStars = el("input", { type: "number", min: 1, max: 5, value: data.min_stars });

  const saveButton = el("button", { type: "button", className: "main", textContent: "Save", onclick: () => attempt(saveButton, async () => {
    const rating = { ...old, currency: currency.value.trim().toUpperCase() || "EUR" };
    for (const key in lists) rating[key] = lines(lists[key]);
    for (const key in numbers) {
      if (numbers[key].value === "") delete rating[key]; else rating[key] = Number(numbers[key].value);
    }
    for (const key in rules) rating[key] = [...rules[key].children].map((r) => r.read()).filter((r) => r.words.length);
    await api("/api/settings", { rating, sources: [...sources.children].map((r) => r.read()), min_stars: Number(minStars.value) });
    message.textContent = "Saved. All stored ads were rated again. Companies you added or removed change when you press \"Look for new ads\".";
    await loadList();
  }) });

  panel.replaceChildren(
    el("h2", { textContent: "Settings" }),
    el("h3", { textContent: "Companies and job sites" }), finder, sources,
    ...ruleBox("title", "Points for words in the title", "An ad needs at least one rule with positive points here, otherwise it gets 0 stars."),
    ...ruleBox("text", "Points for words in the title or text", "Each rule counts once per ad."),
    el("h3", { textContent: "Never show me" }),
    el("div", { className: "grid" }, field("Words in the title, one per line", lists.exclude_title), field("Words in the text, one per line", lists.exclude_text)),
    el("h3", { textContent: "Places and salary" }),
    el("div", { className: "grid" }, field("Places you can reach, one per line", lists.near),
      field("Points for a place you can reach", numbers.near_points), field("Points for remote jobs", numbers.remote_points),
      field("Most stars for jobs too far away", numbers.far_limit), field("Lowest yearly salary", numbers.min_salary), field("Currency", currency)),
    el("h3", { textContent: "Messages" }),
    el("p", { className: "muted", textContent: data.messages ? "Messages are switched on."
      : "Messages are off. Set up Discord or email under [notify] in config.toml." }),
    field("Send a message from this many stars", minStars),
    el("div", { className: "save" }, saveButton, message));
}

toggle.addEventListener("click", () => run(async () => {
  const show = panel.hidden;
  if (show) await showSettings();
  panel.hidden = !show;
  document.querySelector("main").hidden = show;
  form.hidden = show;
  toggle.textContent = show ? "Back to the ads" : "Settings";
  toggle.setAttribute("aria-expanded", show);
}));

if (online) fetchButton.hidden = toggle.hidden = true; // There is nothing to set up on the test page.
form.elements.status.append(...STATUSES.map((s) => el("option", { value: s, textContent: s })));
const wish = new URLSearchParams(location.search);
for (const key of ["q", "stars", "status"]) if (wish.has(key)) form.elements[key].value = wish.get(key);
api("/api/fetch").then((s) => { if (s.running) follow(); }, () => {});
form.addEventListener("input", () => run(loadList));
form.addEventListener("submit", (e) => e.preventDefault());
run(loadList);
