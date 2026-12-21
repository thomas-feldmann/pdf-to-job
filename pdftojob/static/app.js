"use strict";
const STATUSES = ["new", "saved", "applied", "interview", "offer", "rejected", "hidden"];
const form = document.getElementById("filter");
const list = document.getElementById("list");
const detail = document.getElementById("detail");
const progress = document.getElementById("progress");
const fetchButton = document.getElementById("fetch");
let current = null;
let loadNumber = 0;
let listTop = 0;
const narrow = matchMedia("(max-width: 50rem)");

function stars(n) {
  const node = el("span", { className: "stars" }, "★".repeat(n), el("i", { textContent: "★".repeat(5 - n) }));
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
    const more = [job.status !== "new" && job.status, job.closed && "closed", job.places > 1 && `${job.places - 1} more ${job.places > 2 ? "places" : "place"}`,
      job.site && `from ${job.site}`].filter(Boolean).join(", ");
    const button = el("button", { type: "button", onclick: () => run(() => open(job.id, true)) },
      el("strong", {}, el("span", { textContent: job.title })), stars(job.shown_stars), el("span", { className: "where", textContent: line }));
    if (more) button.append(el("span", { className: "more", textContent: more[0].toUpperCase() + more.slice(1) }));
    button.dataset.id = job.id;
    button.setAttribute("aria-current", job.id === current);
    return el("li", {}, button);
  }));
  if (!jobs.length) {
    const filtered = [...new FormData(form).values()].some((v) => v && v !== "0");
    list.append(el("li", { className: "empty", textContent: !progress.hidden && fetchButton.disabled ? "The first ads appear here as soon as they are found."
      : filtered ? "No ad fits these filters. Try a lower rating or another word." : "No ads yet. Upload your CV on the CV page to start the search." }));
  }
  if (current === null && jobs.length && !narrow.matches) await open(jobs[0].id);
}

// "+2.5 title: storage" becomes the points and the word, marked like in the ad.
function reasons(job) {
  const places = { title: " in the title", text: " in the ad", "close by": " is close by" };
  return el("dl", { className: "why" }, ...job.reasons.split("\n").filter(Boolean).flatMap((line) => {
    const [, points = "", rest = line] = line.match(/^([+-][\d.]+) (.*)$/) || [];
    const [, where, word] = rest.match(/^(title|text|close by): (.*)$/) || [];
    return [el("dt", { textContent: points }), el("dd", {}, ...(word ? [points.startsWith("-") ? word : el("mark", { textContent: word }), places[where]] : [rest]))];
  }));
}

// The words that brought points. They are marked in the title and the text.
const hits = (job) => [...job.reasons.matchAll(/^\+[\d.]+ (?:title|text): (.+)$/gm)].map((m) => m[1]);

function choice(label, options, value, onchange) {
  const select = el("select", { onchange: () => onchange(select.value) },
    ...options.map(([v, text]) => el("option", { value: v, textContent: text })));
  select.value = value;
  return el("label", {}, label, select);
}

async function open(id, chosen) {
  const job = await api(`/api/jobs/${id}`);
  current = id;
  for (const b of list.querySelectorAll("button")) b.setAttribute("aria-current", Number(b.dataset.id) === id);
  const save = (change) => run(async () => { await api(`/api/jobs/${id}`, change); await loadList(); });
  const money = (n) => n.toLocaleString("en");
  const pay = [...new Set([job.salary_from, job.salary_to].filter(Boolean))].map(money).join(" to ");
  const facts = [job.company, job.location, job.remote && !/remote/i.test(job.location) && "remote", pay && `${pay} ${job.currency}`,
    job.posted && `posted ${job.posted}`].filter(Boolean).join(", ");
  const note = el("textarea", { value: job.note, onchange: () => save({ note: note.value }) });
  const words = hits(job);
  const actions = el("div", { className: "actions" }, applyBox(job, save),
    el("a", { className: "button cv-link", href: `cv?job=${id}`, textContent: job.has_cv ? "Open the CV for this job" : "Adapt your CV to this job" }));
  if (/^https?:\/\//i.test(job.url)) {
    actions.append(el("a", { href: job.url, target: "_blank", rel: job.site ? "noopener" : "noopener noreferrer", textContent: job.site ? `Source: ${job.site}` : new URL(job.url).host }));
  }
  const side = el("aside", {},
    el("section", {}, el("h3", { textContent: "Why this rating?" }), stars(job.shown_stars), reasons(job)),
    el("section", { className: "controls" },
      choice("Status", STATUSES.map((s) => [s, s]), job.status, (v) => save({ status: v })),
      choice("Your rating", [["", "automatic"], ...[0, 1, 2, 3, 4, 5].map((n) => [String(n), String(n)])],
        String(job.own_stars ?? ""), (v) => run(async () => {
          await api(`/api/jobs/${id}`, { own_stars: v === "" ? null : Number(v) });
          await loadList();
          await open(id);
        })),
      el("label", {}, "Note", note)));
  if (job.others.length) {
    side.append(el("section", {}, el("h3", { textContent: "Same job in other places" }), el("ul", { className: "places" },
      ...job.others.map((o) => el("li", {}, el("button", { type: "button", onclick: () => run(() => open(o.id, true)),
        textContent: (o.location || o.title) + (o.status === "new" ? "" : ` (${o.status})`) }))))));
  }
  detail.replaceChildren(el("button", { type: "button", id: "back", className: "quiet", textContent: "Back to the list", onclick: () => {
    document.body.classList.remove("reading");
    scrollTo(0, listTop);
  } }), el("h2", {}, ...marked(job.title, words)), el("p", { className: "facts muted", textContent: facts }), actions,
  el("div", { className: "sheet" }, el("div", { className: "text" }, ...marked(job.text.replace(/^[ \u00a0](?=\S)/gm, "") || "No text stored.", words)), side));
  detail.scrollTop = 0;
  // On a phone the ad replaces the list.
  if (chosen && narrow.matches) {
    if (!document.body.classList.contains("reading")) listTop = scrollY;
    document.body.classList.add("reading");
    scrollTo(0, 0);
  }
}

// One click opens the application page. Only the user knows whether the application was really sent.
function applyBox(job, save) {
  const box = el("div", { className: "apply" });
  if (!/^https?:\/\//i.test(job.url) || !["new", "saved", "hidden"].includes(job.status)) return box;
  box.append(el("a", { className: "button main", href: job.url, target: "_blank", rel: "noopener noreferrer", textContent: "Apply", onclick: () => setTimeout(() => {
    box.replaceChildren("The application page is open in a new tab. Your bookmark from the ", el("a", { href: "cv", textContent: "CV page" }),
      " fills in the form there. Did you send your application? ",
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

async function follow() {
  fetchButton.disabled = true;
  progress.hidden = false;
  try {
    for (;;) {
      const s = await api("/api/fetch");
      if (!s.running) {
        progress.hidden = Boolean(online) && !s.errors.length; // The list itself is the answer.
        progress.textContent = online ? s.errors.join("; ") : `Finished: ${s.done} of ${s.total} sources read.` + (s.errors.length ? ` Problems: ${s.errors.join("; ")}` : "");
        break;
      }
      progress.textContent = online ? "Searching the job sites. This can take a minute." : `Reading job boards… ${s.done + s.errors.length} of ${s.total} done. This can take a few minutes.`;
      await loadList();
      await new Promise((r) => setTimeout(r, 2000));
    }
    fetchButton.disabled = false;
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
  const group = (title, hint, ...content) => el("section", { className: "group" },
    el("div", {}, el("h3", { textContent: title }), el("p", { className: "muted", textContent: hint })), el("div", {}, ...content));
  const ruleBox = (key, title, hint) => {
    rules[key] = el("div", {}, ...(old[key] || []).map(ruleRow));
    return group(title, hint, rules[key],
      el("button", { type: "button", className: "add", textContent: "Add rule", onclick: () => rules[key].append(ruleRow({ words: [], points: 1 })) }));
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
    group("Companies and job sites", "Their ads are read when you press \"Look for new ads\".", finder, sources),
    ruleBox("title", "Points for words in the title", "An ad needs at least one rule with positive points here, otherwise it gets 0 stars."),
    ruleBox("text", "Points for words in the title or text", "Each rule counts once per ad."),
    group("Never show me", "Ads with one of these words get 0 stars.", el("div", { className: "grid" },
      field("Words in the title, one per line", lists.exclude_title), field("Words in the text, one per line", lists.exclude_text))),
    group("Places and salary", "", el("div", { className: "grid" }, field("Places you can reach, one per line", lists.near),
      field("Points for a place you can reach", numbers.near_points), field("Points for remote jobs", numbers.remote_points),
      field("Most stars for jobs too far away", numbers.far_limit), field("Lowest yearly salary", numbers.min_salary), field("Currency", currency))),
    group("Messages", data.messages ? "Messages are switched on." : "Messages are off. Set up Discord or email under [notify] in config.toml.",
      field("Send a message from this many stars", minStars)),
    el("div", { className: "save" }, saveButton, message));
}

toggle.addEventListener("click", () => run(async () => {
  const show = panel.hidden;
  if (show) await showSettings();
  panel.hidden = !show;
  document.querySelector("main").hidden = show;
  toggle.setAttribute("aria-expanded", show);
  document.getElementById("ads-tab").toggleAttribute("aria-current", false);
  if (!show) document.getElementById("ads-tab").setAttribute("aria-current", "page");
}));

if (online) fetchButton.hidden = toggle.hidden = true; // There is nothing to set up on the test page.
form.elements.status.append(...STATUSES.map((s) => el("option", { value: s, textContent: s })));
const wish = new URLSearchParams(location.search);
for (const key of ["q", "stars", "status"]) if (wish.has(key)) form.elements[key].value = wish.get(key);
api("/api/fetch").then((s) => { if (s.running) follow(); }, () => {});
form.addEventListener("input", () => run(loadList));
form.addEventListener("submit", (e) => e.preventDefault());
run(loadList);
