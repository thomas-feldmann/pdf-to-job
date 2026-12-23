"use strict";
// The public test page. All data lives in the variables below: no cookies, no browser storage, nothing on the server.
// Closing or reloading the page deletes everything.
const frame = document.getElementById("frame");
const german = navigator.language.toLowerCase().startsWith("de");
const testing = new URLSearchParams(location.search).has("test"); // Own tests with ?test are not counted.
let memory = null;

const VPN_WARN = german
  ? "Suche nicht möglich: Bitte deaktiviere dein VPN und lade die Seite neu."
  : "Search not possible: please turn off your VPN and reload the page.";
function showVpnWarning(on) {
  const el = document.getElementById("vpn-warn");
  if (!el) return;
  el.textContent = VPN_WARN;
  el.hidden = !on;
}

async function ask(path, body) {
  const options = body && { method: "POST", headers: { "Content-Type": "application/json", ...(testing && { "X-Test": "1" }) }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  let data = {};
  try { data = await response.json(); } catch { /* An answer of the web server in front, without JSON */ }
  if (response.ok) return data;
  const error = new Error(data.error || (response.status === 429 || response.status === 503 ? "Too many requests. Please try again in a minute"
    : response.status === 413 ? "This file is too large" : `The server answered with ${response.status}`));
  error.status = response.status;
  throw error;
}

function search(wishes) {
  const mine = memory;
  showVpnWarning(false);
  mine.fetch = { running: true, done: 0, total: 1, errors: [] };
  ask("api/search", wishes).then((found) => {
    mine.jobs = found.jobs.map((job, i) => ({ ...job, id: i + 1, status: "new", closed: 0, places: 1, own_stars: null, note: "", others: [] }));
    mine.words = found.words;
    mine.fetch = { running: false, done: 1, total: 1, errors: found.errors };
  }, (e) => { if (e.status === 403) showVpnWarning(true); mine.fetch = { running: false, done: 0, total: 1, errors: [e.message] }; });
}

function jobOf(id) {
  const job = memory.jobs.find((j) => j.id === Number(id));
  if (!job) throw new Error("unknown ad");
  return job;
}

// Answers the same requests as the JSON interface of a normal installation.
window.pdfToJobOnline = async (path, body) => {
  const url = new URL(path, "http://memory");
  const copy = (value) => JSON.parse(JSON.stringify(value));
  if (url.pathname === "/api/cv/read") return ask("api/cv/read", body);
  if (url.pathname === "/api/cv/use") {
    memory.cv = { "": copy(body.cv) };
    memory.jobs = [];
    if (body.search) search({ title: body.title, titles: body.titles, skills: body.skills, near: body.near, country: body.country });
    return {};
  }
  if (url.pathname === "/api/fetch") return { ...memory.fetch, demo: false };
  if (url.pathname === "/api/cv") {
    const key = (body ? body.job : url.searchParams.get("job")) || "";
    if (body) {
      if (body.cv) memory.cv[key] = copy(body.cv); else delete memory.cv[key];
      return {};
    }
    const job = key && jobOf(key);
    return { cv: copy(memory.cv[key] || memory.cv[""]), adapted: Boolean(key && memory.cv[key]),
      ad: job ? { title: job.title, company: job.company, text: job.text, words: memory.words } : null };
  }
  if (url.pathname === "/api/jobs") {
    const q = Object.fromEntries(url.searchParams);
    const words = (q.q || "").toLowerCase().split(/\s+/).filter(Boolean);
    return copy(memory.jobs.filter((j) => j.shown_stars >= Number(q.stars || 0) && (q.status ? j.status === q.status : j.status !== "hidden")
      && (!q.remote || j.remote) && words.every((w) => `${j.title} ${j.company} ${j.location} ${j.text}`.toLowerCase().includes(w)))
      .sort((a, b) => b.shown_stars - a.shown_stars));
  }
  if (url.pathname.startsWith("/api/jobs/")) {
    const job = jobOf(url.pathname.split("/").pop());
    if (!body) return { ...copy(job), has_cv: Boolean(memory.cv[job.id]) };
    if ("own_stars" in body) {
      job.automatic ??= job.shown_stars;
      job.shown_stars = body.own_stars ?? job.automatic;
    }
    Object.assign(job, body);
    return {};
  }
  throw new Error("this is not part of the test page");
};

// ---------- Texts around it
const TEXTS = german ? {
  promise: ["Dein Lebenslauf wird nicht gespeichert.", " Er bleibt in diesem Browser-Tab und ist gelöscht, sobald du die Seite schließt."],
  wipe: "Jetzt löschen", more: "Einzelheiten", source: "GitHub", privacy: "Datenschutz", imprint: "Impressum",
  explain: ["Der Server liest deine PDF nur im Arbeitsspeicher, schickt das Ergebnis an deinen Browser zurück und vergisst beides sofort. Er hat keine Datenbank und speichert nichts davon. Er zählt nur, wie viele Lebensläufe pro Tag gelesen und wie viele Suchen gestartet werden, ohne Bezug zu dir. Das Auslesen geht nach festen Regeln, ohne KI.",
    "Für die Suche gehen Jobtitel, frühere Titel, Kenntnisse, Orte und Land an diesen Server. Nur den aktuellen Jobtitel und das Land schickt er weiter, an Himalayas, Jobicy und Adzuna. Bei „All countries“ und Schweden geht der Jobtitel auch an die schwedische Arbetsförmedlingen. Von den anderen Stellenseiten holt er nur deren neueste Anzeigen.",
    "Beim Neuladen ist ebenfalls alles weg. Speichere dein Ergebnis vorher als PDF. Die Oberfläche ist auf Englisch."],
} : {
  promise: ["Your CV is not stored.", " It stays in this browser tab and is deleted as soon as you close the page."],
  wipe: "Delete now", more: "Details", source: "GitHub", privacy: "Privacy", imprint: "Legal notice",
  explain: ["The server reads your PDF only in its memory, sends the result back to your browser and forgets both at once. It has no database and stores none of it. It only counts how many CVs are read and how many searches are run per day, with no link to you. Reading works with plain rules, without AI.",
    "For the search, your job title, earlier titles, skills, places and country go to this server. It passes on only the current job title and the country, to Himalayas, Jobicy and Adzuna. For \"All countries\" and Sweden, the job title also goes to the Swedish Arbetsförmedlingen. From the other job sites it only reads their newest ads.",
    "Reloading the page deletes everything as well. Save your result as a PDF first."],
};

async function start() {
  const { cv, links } = await ask("api/start");
  memory = { cv: { "": cv }, jobs: [], words: [], fetch: { running: false, done: 0, total: 0, errors: [] } };
  document.getElementById("links").replaceChildren(...Object.entries(links).map(([key, href]) =>
    Object.assign(document.createElement("a"), { href, textContent: TEXTS[key], target: "_blank", rel: "noopener" })));
  frame.src = "app/cv";
}

function wipe() {
  memory = null;
  frame.remove(); // With everything that is written in its fields
}

if (german) document.documentElement.lang = "de";
const strong = Object.assign(document.createElement("strong"), { textContent: TEXTS.promise[0] });
document.getElementById("promise").replaceChildren(strong, TEXTS.promise[1]);
document.getElementById("wipe").textContent = TEXTS.wipe;
document.getElementById("more").textContent = TEXTS.more;
document.getElementById("explain").replaceChildren(...TEXTS.explain.map((t) => Object.assign(document.createElement("p"), { textContent: t })));
document.getElementById("wipe").addEventListener("click", () => { wipe(); location.reload(); });
// Some browsers keep a closed page for the "back" button. Empty it, and start again if it is shown once more.
addEventListener("pagehide", wipe);
addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
start().catch((e) => { document.getElementById("promise").textContent = `Something went wrong: ${e.message}`; });
