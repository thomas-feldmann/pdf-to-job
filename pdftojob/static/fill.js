"use strict";
// Fills in application forms from the CV. The CV page turns fillPage and the details of profileFrom into a bookmark:
// clicked on the application page of a company, it fills in name, e-mail, phone, address and links. It never sends the form.

// ---------- The details a form asks for, read from the CV
function profileFrom(cv) {
  const p = {};
  const strip = (line) => line.replace(/^[\p{L} .()/-]{1,24}:\s*/u, "").trim();
  let name = cv.name.trim().replace(/\s+/g, " ");
  if (/^[^,]+,\s*[^,]+$/.test(name)) name = name.split(/,\s*/).reverse().join(" "); // "Example, Alex"
  if (name) {
    p.name = name;
    const words = name.replace(/^((dr|prof|mag|dipl)\.?(-\S+)?\s+)+/i, "").split(" ");
    if (words.length > 1) {
      p.given = words.slice(0, -1).join(" ");
      p.family = words[words.length - 1];
      // "von", "van", "de" belong to the family name.
      const particle = words.findIndex((w, i) => i > 0 && /^(von|van|de|del|della|der|den|da|di|du|le|la|zu|ten|ter)$/i.test(w));
      if (particle > 0) { p.given = words.slice(0, particle).join(" "); p.family = words.slice(particle).join(" "); }
    }
  }
  const lines = cv.contact.split("\n").map((l) => l.trim()).filter(Boolean);
  const rest = [];
  for (const line of lines) {
    const value = strip(line);
    const mail = line.match(/[\w.+-]+@[\w-]+(\.[\w-]+)+/);
    const link = line.match(/(https?:\/\/)?(www\.)?[\w-]+(\.[\w-]+)*\.[a-z]{2,}(\/\S*)?/i);
    if (mail && !p.email) p.email = mail[0];
    else if (/linkedin\.com/i.test(line)) p.linkedin = link[0];
    else if (/github\.com/i.test(line)) p.github = link[0];
    else if (/xing\.com/i.test(line)) p.xing = link[0];
    else if (/^(born|geb(oren|urtsdatum)?\.?|date of birth|birthday)(?![\p{L}])/iu.test(line)) p.birthday = value;
    else if (/^\+?[\d ()/.-]{7,}$/.test(value) && value.replace(/\D/g, "").length >= 7 && !/^\d\d?\.\d\d?\.\d{2,4}$/.test(value) && !p.phone) p.phone = value;
    else if (link && !/\s/.test(value) && !p.website) p.website = /^https?:/i.test(value) ? value : `https://${value}`;
    else rest.push(value);
  }
  for (const key of ["linkedin", "github", "xing"]) if (p[key] && !/^https?:/i.test(p[key])) p[key] = `https://${p[key]}`;
  // Address: "Street 1, 12345 Town", or the street in the line above "12345 Town". Also "1234 AB Town" and "Town, ST 12345".
  const town = /^(?:[A-Z]{1,2}-)?(\d{4} ?[A-Z]{2}(?= )|\d{4,5})\s+(\p{L}[\p{L} .'-]*)$/u;
  const usTown = /^(\p{L}[\p{L} .'-]*),\s*([A-Z]{2})\s+(\d{5})$/u;
  for (const [i, line] of rest.entries()) {
    const parts = line.split(/\s*,\s*/);
    for (const [n, part] of parts.entries()) {
      const found = part.match(town);
      const us = !found && parts.slice(n, n + 2).join(", ").match(usTown);
      if (!found && !us) continue;
      if (found) { p.postal = found[1]; p.city = found[2].trim(); } else { p.city = us[1]; p.region = us[2]; p.postal = us[3]; }
      const street = n > 0 ? parts.slice(0, n).join(", ") : i > 0 ? rest[i - 1] : "";
      if (/\p{L}.*\d|\d.*\p{L}/u.test(street)) p.street = street;
      const country = parts[n + (us ? 2 : 1)] || rest[i + 1];
      if (country && /^\p{L}[\p{L} ]{2,30}$/u.test(country)) p.country = country;
      break;
    }
    if (p.postal) break;
  }
  // Current job and employer only from a job that still goes on, and not from own projects.
  const jobs = cv.sections.filter((s) => /experience|erfahrung|beruf|employment|career|werdegang|work/i.test(s.heading)).flatMap((s) => s.entries);
  const job = jobs.find((e) => e.show !== false && /\b(seit|since|today|heute|present|now|aktuell|current|jetzt)\b|[–-]\s*$/i.test(e.period)
    && !/privat|private|personal|eigene|own projects/i.test(`${e.title} ${e.place}`));
  if (job) {
    if (job.title) p.title = job.title;
    if (job.place) p.company = job.place.split(/\s*[,·|]\s*/)[0];
  }
  return p;
}

// ---------- Runs on the application page. Uses nothing from outside, because the bookmark carries it alone.
function fillPage(p) {
  // Rules in order: the first that fits a field wins. Words in English, German, French, Spanish and Dutch.
  const rules = [
    ["email", /e-?mail|courriel|correo/, /confirm|repeat|wiederhol|bestätig/],
    ["email", /e-?mail/, null],
    ["linkedin", /linkedin/], ["github", /github/], ["xing", /xing/],
    ["given", /first.?name|given.?name|fore.?name|vorname|pr[ée]nom|voornaam|nombre(?!.*apellido)|fname/],
    ["family", /last.?name|family.?name|sur.?name|nach.?name|familienname|nom de famille|^nom$|apellido|achternaam|lname/],
    ["name", /full.?name|^name$|your.?name|ihr name|dein name|vor- und nach|nom complet|nombre completo|naam|candidate.?name|\bname\b/,
      /company|firma|unternehm|user|file|datei|school|schule|employer|arbeitgeber|referen|manager|contact.?person|ansprech|nick|event|middle|job|position|title|pronoun|pronunc|aussprache|preferred|bevorzugt|signature|unterschrift/],
    ["phone", /phone|tel(?:e|\b|ef)|mobil|handy|t[ée]l[ée]phone|tel[ée]fono|telefoon|portable|cell/, /country|code|vorwahl|type|ext/],
    ["street", /street|stra(ß|ss)e|address.?(line)?.?1|^address$|adresse|anschrift|rue|calle|straat|direcci[óo]n/, /e-?mail|line.?2|zusatz|web/],
    ["postal", /zip|postal|post.?code|plz|postleitzahl|code postal|c[óo]digo postal/],
    ["city", /city|town|\bort\b|wohnort|stadt|ville|ciudad|plaats|woonplaats|localit/, /birth|geburt/],
    ["region", /state|province|region|bundesland|kanton/, /status|statement|country/],
    ["country", /country|^land$|\bland\b|staat|pays|pa[íi]s/, /code|phone|tel|vorwahl|birth|citizen|national/],
    ["birthday", /birth|geburts|naissance|nacimiento/],
    ["company", /current.?(company|employer)|company.?name|aktuelle[rn]? arbeitgeber|employer|derzeitige[rn]? arbeitgeber/, /referen|previous|former|früher|vorherig/],
    ["title", /current.?(job.?)?title|current.?position|job.?title|berufsbezeichnung|aktuelle position|headline/, /apply|bewirbst|bewerben|desired|gewünscht/],
    ["website", /website|homepage|portfolio|webseite|site.?web|personal.?(url|site)|^url$/],
  ];
  const tokens = { "given-name": "given", "family-name": "family", name: "name", email: "email", tel: "phone", "tel-national": "phone",
    "street-address": "street", "address-line1": "street", "postal-code": "postal", "address-level2": "city", "address-level1": "region",
    "country-name": "country", country: "country", url: "website", organization: "company", "organization-title": "title", bday: "birthday" };
  const text = (node) => (node ? node.textContent.replace(/\s+/g, " ").trim().slice(0, 120) : "");
  const describe = (field) => {
    const doc = field.ownerDocument;
    const labels = [...(field.labels || [])].map(text);
    for (const id of (field.getAttribute("aria-labelledby") || "").split(/\s+/)) if (id) labels.push(text(doc.getElementById(id)));
    if (!labels.join("")) {
      // A text just before the field, as in forms without <label>.
      let node = field;
      for (let up = 0; up < 3 && node && !labels.join(""); up++) {
        let before = node.previousElementSibling;
        while (before && !text(before)) before = before.previousElementSibling;
        if (before && !before.querySelector("input, select, textarea")) labels.push(text(before));
        node = node.parentElement;
      }
    }
    // Names in code such as "firstName" become "first name". Texts for people stay as they are, such as "LinkedIn".
    const code = [field.name, field.id, field.getAttribute("data-automation-id"), field.getAttribute("data-testid")]
      .filter(Boolean).map((w) => w.replace(/([a-z])([A-Z])/g, "$1 $2"));
    return [...code, field.placeholder, field.getAttribute("aria-label"), ...labels].filter(Boolean).join(" | ").toLowerCase();
  };
  const kindOf = (field) => {
    const token = (field.getAttribute("autocomplete") || "").toLowerCase().split(/\s+/).pop();
    if (tokens[token]) return tokens[token];
    if (field.type === "email") return "email";
    if (field.type === "tel") return "phone";
    const words = describe(field);
    // Short descriptions are matched as a whole, such as "Name" or "Land".
    for (const [kind, yes, no] of rules) {
      const parts = words.split(" | ");
      if (parts.some((w) => yes.test(w)) && !(no && no.test(words))) return kind;
    }
    return "";
  };
  const visible = (field) => {
    const box = field.getBoundingClientRect();
    const style = getComputedStyle(field);
    // Helper fields of some pages are invisible and hidden from screen readers.
    return box.width > 0 && box.height > 0 && style.visibility !== "hidden" && Number(style.opacity) > 0 && field.getAttribute("aria-hidden") !== "true";
  };
  // Pages built with React and similar notice a value only through the setter of the browser and an input event.
  const put = (field, value) => {
    const proto = Object.getPrototypeOf(field);
    const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
    field.focus();
    if (setter) setter.call(field, value); else field.value = value;
    for (const type of ["input", "change"]) field.dispatchEvent(new Event(type, { bubbles: true }));
    field.blur();
  };
  const countries = { germany: ["deutschland", "de", "deu", "allemagne", "alemania", "duitsland"], austria: ["österreich", "at", "aut", "autriche"],
    switzerland: ["schweiz", "ch", "che", "suisse", "suiza", "zwitserland"], netherlands: ["niederlande", "nl", "nld", "nederland", "pays-bas"],
    "united kingdom": ["uk", "gb", "gbr", "great britain", "großbritannien", "vereinigtes königreich", "england"],
    "united states": ["usa", "us", "united states of america", "vereinigte staaten", "états-unis"], france: ["frankreich", "fr", "fra"],
    spain: ["spanien", "es", "esp", "españa", "espagne"], italy: ["italien", "it", "ita", "italia"], sweden: ["schweden", "se", "swe", "sverige"] };
  const sameCountry = (a, b) => {
    a = a.trim().toLowerCase(); b = b.trim().toLowerCase();
    if (a === b) return true;
    return Object.entries(countries).some(([en, other]) => [en, ...other].includes(a) && [en, ...other].includes(b));
  };
  const choose = (select, value) => {
    const option = [...select.options].find((o) => o.value && (sameCountry(o.text, value) || sameCountry(o.value, value)))
      || [...select.options].find((o) => o.value && o.text.trim().toLowerCase().startsWith(value.toLowerCase()));
    if (!option) return false;
    put(select, option.value);
    return true;
  };
  const filled = [];
  const done = new Set();
  const documents = [document];
  for (const frame of document.querySelectorAll("iframe")) {
    try { if (frame.contentDocument) documents.push(frame.contentDocument); } catch { /* A frame of another site cannot be reached. */ }
  }
  for (const doc of documents) {
    for (const field of doc.querySelectorAll("input, textarea, select")) {
      if (field.disabled || field.readOnly || !visible(field)) continue;
      if (field.tagName === "INPUT" && !/^(text|email|tel|url|search|date|)$/.test(field.type)) continue;
      if (field.type === "search" || field.closest("[role=search]")) continue;
      // Lists that suggest while typing would only open their menu. The user picks there.
      if (field.getAttribute("role") === "combobox" || field.hasAttribute("aria-autocomplete")) continue;
      if (field.tagName !== "SELECT" && field.value.trim()) continue; // Never overwrite what the page or the user wrote.
      let kind = kindOf(field);
      // A name field when the form already has a separate field for the first name is the family name.
      if (kind === "name" && done.has("given") && !done.has("family") && p.family) kind = "family";
      if (!kind || !p[kind]) continue;
      if (field.type === "date" && !/^\d{4}-\d\d-\d\d$/.test(p[kind])) continue;
      if (field.tagName === "SELECT") { if (field.selectedIndex > 0 || !choose(field, p[kind])) continue; } else put(field, p[kind]);
      field.style.outline = "3px solid #2f9e60";
      field.style.outlineOffset = "1px";
      done.add(kind);
      filled.push(field);
    }
  }
  // A note at the top, in the language of the page.
  const german = /^de/i.test(document.documentElement.lang || navigator.language);
  const old = document.getElementById("pdf-to-job-note");
  if (old) old.remove();
  const note = document.createElement("div");
  note.id = "pdf-to-job-note";
  note.setAttribute("role", "status");
  note.style.cssText = "position:fixed;z-index:2147483647;top:12px;right:12px;max-width:360px;padding:12px 40px 12px 14px;background:#fffdf5;color:#111;"
    + "border:2px solid #111;border-radius:6px;font:15px/1.4 system-ui,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,.25)";
  note.textContent = filled.length
    ? (german ? `PDF-to-Job hat ${filled.length} Felder ausgefüllt (grün markiert). Prüfe sie, hänge deinen Lebenslauf an und schicke das Formular selbst ab.`
      : `PDF-to-Job filled in ${filled.length} fields (marked in green). Check them, attach your CV and send the form yourself.`)
    : (german ? "PDF-to-Job hat hier kein leeres Feld gefunden, das es kennt. Ist das Formular schon offen?"
      : "PDF-to-Job found no empty field here that it knows. Is the form open yet?");
  const close = document.createElement("button");
  close.type = "button";
  close.textContent = "×";
  close.setAttribute("aria-label", german ? "Schließen" : "Close");
  close.style.cssText = "position:absolute;top:4px;right:6px;border:0;background:none;font:22px/1 system-ui;cursor:pointer;color:#111";
  close.onclick = () => note.remove();
  note.append(close);
  document.body.append(note);
  if (filled[0]) filled[0].scrollIntoView({ block: "center" });
  return filled.length;
}

// The bookmark: the function above with the details of this CV.
function fillBookmark(cv) {
  return "javascript:" + encodeURIComponent(`(${fillPage})(${JSON.stringify(profileFrom(cv))});void 0`);
}

if (typeof module === "object") module.exports = { profileFrom, fillPage, fillBookmark };
