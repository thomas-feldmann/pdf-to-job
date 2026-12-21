"use strict";
const job = new URLSearchParams(location.search).get("job");
const editor = document.getElementById("editor");
const pages = document.getElementById("pages");
const state = document.getElementById("state");
const warning = document.getElementById("warning");
let cv = null;
let ad = null; // The ad this version is for, with its text.
let timer = 0;
let saving = Promise.resolve();
let unsaved = false;

// ---------- Saving: shortly after the last change, one request after the other
function changed() {
  unsaved = true;
  state.textContent = "Not saved yet…";
  clearTimeout(timer);
  timer = setTimeout(save, 700);
  draw();
}

function save() {
  clearTimeout(timer);
  saving = saving.then(async () => {
    if (!unsaved) return;
    unsaved = false;
    try {
      await api("/api/cv", { job: job && Number(job), cv });
      if (!unsaved) state.textContent = "Saved";
      if (job) showWhich(true);
    } catch (e) {
      unsaved = true;
      state.textContent = `Not saved: ${e.message}`;
    }
  });
  return saving;
}

addEventListener("beforeunload", (e) => { if (unsaved) e.preventDefault(); });

// ---------- Which skills does the ad mention?
function inAd(words) {
  if (!ad || !words.trim()) return false;
  const escaped = words.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(?<![\\p{L}\\p{N}])${escaped}(?![\\p{L}\\p{N}])`, "iu").test(`${ad.title} ${ad.text}`);
}

// "Linux (Debian, Ubuntu)" counts if the ad mentions any of its parts.
const mentioned = (item) => item.split(/[(),;/]/).some((part) => inAd(part));

// ---------- Editor
function bind(object, key, label, props = {}) {
  const input = el(props.rows ? "textarea" : "input", { ...props, value: object[key] });
  input.addEventListener("input", () => { object[key] = input.value; changed(); });
  return el("label", {}, label, input);
}

function button(text, label, onclick) {
  const node = el("button", { type: "button", textContent: text, onclick });
  if (label) node.setAttribute("aria-label", label);
  if (label) node.title = label;
  if (label) node.className = "icon";
  return node;
}

// Buttons to move and remove an element of a list. The editor is built again afterwards.
function arrange(list, index, name) {
  const move = (to) => () => {
    list.splice(to, 0, ...list.splice(index, 1));
    build();
    changed();
  };
  const up = button("↑", `Move ${name} up`, move(index - 1));
  const down = button("↓", `Move ${name} down`, move(index + 1));
  up.disabled = index === 0;
  down.disabled = index === list.length - 1;
  return [up, down, button("✕", `Remove ${name}`, () => { list.splice(index, 1); build(); changed(); })];
}

function adder(text, list, make) {
  return button(text, "", () => { list.push(make()); build(); changed(); });
}

function shown(object, label, after = () => {}) {
  const box = el("input", { type: "checkbox", checked: object.show });
  box.addEventListener("change", () => { object.show = box.checked; after(); changed(); });
  if (!label) box.setAttribute("aria-label", "Show in this CV");
  if (!label) box.title = "Show in this CV";
  return label ? el("label", { className: "check" }, box, label) : box;
}

const opened = new Set();

function entryBox(entry, list, index) {
  const title = el("summary", { textContent: entry.title || "New entry" });
  const box = el("details", { className: "entry", open: opened.has(entry) }, title);
  const mark = () => { box.dataset.show = entry.show; };
  mark();
  box.addEventListener("toggle", () => { if (box.open) opened.add(entry); else opened.delete(entry); });
  const name = bind(entry, "title", "Title");
  name.addEventListener("input", () => { title.textContent = entry.title || "New entry"; });
  box.append(el("div", {}, name, bind(entry, "place", "Company, school or link"), bind(entry, "period", "Period"),
    bind(entry, "text", "Description. Lines that start with \"- \" become a list", { rows: 5 }),
    el("div", { className: "row" }, shown(entry, "Show in this CV", mark), ...arrange(list, index, "entry"))));
  return box;
}

function itemRow(item, list, index) {
  const input = el("input", { value: item.text });
  input.setAttribute("aria-label", "List item");
  const hit = el("mark", { className: "hit", textContent: mentioned(item.text) ? "in the ad" : "" });
  input.addEventListener("input", () => {
    item.text = input.value;
    hit.textContent = mentioned(item.text) ? "in the ad" : "";
    changed();
  });
  return el("div", { className: "row" }, shown(item), input, hit, ...arrange(list, index, "item"));
}

const lastGroup = (list) => list.items.at(-1)?.group || "";

// Items of a list, each group under its own name. Renaming a group renames it for all its items.
function listRows(list) {
  const rows = [];
  let into = rows; // Items of a group go into its block.
  for (const [n, item] of list.items.entries()) {
    const group = item.group || "";
    if (n === 0 || (list.items[n - 1].group || "") !== group) into = rows;
    if (group && (n === 0 || (list.items[n - 1].group || "") !== group)) {
      const name = el("input", { value: group, className: "group-name" });
      name.setAttribute("aria-label", "Group");
      name.addEventListener("change", () => {
        for (let k = n; k < list.items.length && (list.items[k].group || "") === group; k++) {
          if (name.value.trim()) list.items[k].group = name.value.trim(); else delete list.items[k].group;
        }
        build();
        changed();
      });
      const block = el("div", { className: "subgroup" }, el("label", {}, "Group", name));
      rows.push(block);
      into = { push: (node) => block.append(node) };
    }
    into.push(itemRow(item, list.items, n));
  }
  return rows;
}

let byHand = false;
const isEmpty = (data) => !["name", "headline", "contact", "summary", "photo"].some((key) => data[key]) && !data.sections.some((s) => s.entries.length)
  && !data.lists.some((l) => l.items.length);

function build() {
  const box = (title, ...content) => el("div", { className: "box" }, el("h2", { textContent: title }), ...content);
  const style = cv.style;
  const pick = (key, label, options) => {
    const select = el("select", {}, ...options.map(([v, t]) => el("option", { value: v, textContent: t })));
    select.value = style[key];
    select.addEventListener("change", () => { style[key] = select.value; changed(); });
    return el("label", {}, label, select);
  };
  const range = (key, label, min, max, step) => {
    const input = el("input", { type: "range", min, max, step, value: style[key] });
    input.addEventListener("input", () => { style[key] = Number(input.value); changed(); });
    return el("label", {}, label, input);
  };
  const photo = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp" });
  photo.addEventListener("change", async () => {
    try { cv.photo = await shrink(photo.files[0]); } catch { state.textContent = "This picture cannot be read."; return; }
    build();
    changed();
  });

  const parts = [];
  const start = !ad && !draft && !byHand && isEmpty(cv);
  document.body.classList.toggle("start", start);
  document.body.classList.toggle("checking", Boolean(draft));
  if (start) {
    editor.replaceChildren(el("h1", { textContent: "Upload your CV. See the jobs that fit." }), uploadBox(box));
    return;
  }
  parts.push(ad ? adBox(box) : uploadBox(box));
  if (draft) {
    editor.replaceChildren(...parts);
    return;
  }
  parts.push(box("Change the design", el("div", { className: "grid" },
    pick("layout", "Layout", [["sidebar", "Coloured sidebar"], ["light", "Light sidebar"], ["right", "Sidebar on the right"],
      ["band", "Coloured header"], ["simple", "One column"], ["centered", "One column, centred"], ["dates", "Dates on the left"]]),
    pick("font", "Font", [["sans", "Plain"], ["serif", "Classic"], ["modern", "Modern"]]),
    range("size", "Font size", 8, 13, 0.25), range("margin", "Margin", 8, 25, 1), bind(style, "color", "Colour", { type: "color" }))));
  parts.push(box("About you", bind(cv, "name", "Name"), bind(cv, "headline", "Line below the name"),
    bind(cv, "contact", "Contact, one detail per line", { rows: 4 }), bind(cv, "summary", "Short introduction", { rows: 4 }),
    el("label", {}, "Photo", photo), ...(cv.photo ? [button("Remove photo", "", () => { cv.photo = ""; build(); changed(); })] : [])));
  parts.push(fillBox(box));
  for (const [i, section] of cv.sections.entries()) {
    parts.push(box(section.heading || "Section", bind(section, "heading", "Heading"),
      ...section.entries.map((e, n) => entryBox(e, section.entries, n)),
      el("div", { className: "row" }, adder("Add entry", section.entries, () => {
        const entry = { title: "", place: "", period: "", text: "", show: true };
        opened.add(entry);
        return entry;
      }), ...arrange(cv.sections, i, "section"))));
  }
  for (const [i, list] of cv.lists.entries()) {
    parts.push(box(list.heading || "List", bind(list, "heading", "Heading"), ...listRows(list),
      el("div", { className: "row" }, adder("Add item", list.items, () => ({ text: "", show: true, ...(lastGroup(list) ? { group: lastGroup(list) } : {}) })),
        adder("Add group", list.items, () => ({ text: "", show: true, group: "New group" })), ...arrange(cv.lists, i, "list"))));
  }
  parts.push(el("div", { className: "row" }, adder("Add section", cv.sections, () => ({ heading: "New section", entries: [] })),
    adder("Add list", cv.lists, () => ({ heading: "New list", items: [] }))));
  editor.replaceChildren(...parts);
}

// ---------- Read an existing CV, let the user check the result, then search for jobs that fit it
let draft = null;

function uploadBox(box) {
  const message = el("p", {});
  message.setAttribute("role", "status");
  const read = async (body) => {
    message.textContent = "Reading your CV…";
    try {
      draft = await api("/api/cv/read", body);
      build();
      draw();
      editor.querySelector("h2").scrollIntoView({ block: "center" });
    } catch (e) { message.textContent = `That did not work: ${e.message}`; }
  };
  if (draft) return checkBox(box, message);
  const file = el("input", { type: "file", id: "upload", accept: "application/pdf" });
  readFile = async (chosen) => {
    if (!chosen) return;
    if (chosen.size > 10e6) { message.textContent = "This file is larger than 10 MB."; return; }
    const url = await new Promise((done) => {
      const reader = new FileReader();
      reader.onload = () => done(reader.result);
      reader.readAsDataURL(chosen);
    });
    await read({ pdf: url.slice(url.indexOf(",") + 1) });
  };
  file.addEventListener("change", () => readFile(file.files[0]));
  const start = isEmpty(cv) && !byHand;
  const text = el("textarea", { rows: 5 });
  return box("Start with your own CV", el("p", { textContent: "PDF-to-Job reads your job title and skills from it and looks for jobs that match. "
    + (online ? "The server reads the file in its memory and does not store it." : "The file stays on this computer.") }),
    el("div", { className: "choose" }, file, el("label", { className: "button main", htmlFor: "upload", textContent: "Choose your CV (PDF)" }),
      el("span", { className: "muted", textContent: "or drop it on this page" })), message,
    el("details", {}, el("summary", { textContent: "Paste text instead" }), el("label", {}, "Text of your CV", text),
      button("Read this text", "", () => read({ text: text.value }))),
    ...(start ? [el("p", { className: "other" }, "No CV yet? ", el("button", { type: "button", className: "quiet", textContent: "Write one here", onclick: () => {
      byHand = true;
      build();
      draw();
    } }))] : []));
}

// A PDF may be dropped anywhere on the page, as long as the upload is shown.
let readFile = null;
const droppable = (e) => readFile && !draft && !ad && e.dataTransfer?.types.includes("Files");
addEventListener("dragover", (e) => {
  if (!droppable(e)) return;
  e.preventDefault();
  document.body.classList.add("drop");
});
addEventListener("dragleave", (e) => { if (!e.relatedTarget) document.body.classList.remove("drop"); });
addEventListener("drop", (e) => {
  document.body.classList.remove("drop");
  if (!droppable(e)) return;
  e.preventDefault();
  readFile(e.dataTransfer.files[0]);
});

function checkBox(box, message) {
  const area = (list) => el("textarea", { value: list.join("\n"), rows: Math.min(10, Math.max(2, list.length + 1)) });
  const lines = (node) => node.value.split("\n").map((w) => w.trim()).filter(Boolean);
  const title = el("input", { value: draft.title, id: "job-title" });
  const others = area(draft.titles.filter((t) => t !== draft.title));
  // One line per group, such as "Storage: RAID / mdadm, LVM, iSCSI". The search gets every skill on its own.
  const skills = area((draft.skill_groups || [["", draft.skills]]).flatMap(([g, list]) => (g ? [`${g}: ${list.join(", ")}`] : list)));
  const skillList = () => lines(skills).flatMap((line) => line.replace(/^[^:,()]{1,60}:\s*/, "").split(/,(?![^(]*\))/))
    .map((w) => w.trim()).filter(Boolean);
  const near = area(draft.near);
  const everywhere = el("option", { value: "", textContent: "All countries" });
  const country = el("select", {}, everywhere, ...draft.countries.map(([code, text]) => el("option", { value: code, textContent: text })));
  country.value = (navigator.language.match(/-([A-Z]{2})\b/) || [])[1] || "";
  if (!country.value) country.value = "";
  const search = el("input", { type: "checkbox", checked: true });
  const go = el("button", { type: "button", className: "main", textContent: "Use this CV and find jobs" });
  go.addEventListener("click", async () => {
    go.disabled = true;
    try {
      clearTimeout(timer);
      unsaved = false;
      await saving;
      await api("/api/cv/use", { cv: draft.cv, title: title.value, titles: lines(others), skills: skillList(), near: lines(near),
        search: search.checked, country: country.value });
      const status = await api("/api/fetch");
      if (!status.demo) await api("/api/fetch", {});
      location.href = "./?stars=1";
    } catch (e) {
      message.textContent = `That did not work: ${e.message}`;
      go.disabled = false;
    }
  });
  const count = draft.cv.sections.reduce((n, s) => n + s.entries.length, 0);
  return box("Please check what was found", el("p", { textContent: `Found ${count} entries and ${draft.skills.length} skills${(draft.skill_groups || []).filter(([g]) => g).length ? ` in ${draft.skill_groups.filter(([g]) => g).length} groups` : ""}. Programs misread some layouts, so correct what is wrong.` }),
    el("label", {}, "Current job title. Jobs with exactly this title come first", title),
    el("label", {}, "Earlier job titles, one per line", others), el("label", {}, "Skills, one group per line, such as \"Storage: RAID, LVM\"", skills),
    el("label", {}, "Places you can reach, one per line. Leave empty for everywhere", near),
    el("label", {}, "Country you want to work from", country),
    el("label", { className: "check" }, search, "Search for this title on job sites"),
    el("p", { className: "muted", textContent: "Himalayas, Jobicy, Remote OK and Working Nomads list remote jobs worldwide. Some countries have more sites with jobs on site: Germany, Switzerland, the UK, the USA, France, the Netherlands, Sweden and Spain (Catalonia). "
      + (online ? "If you run PDF-to-Job yourself, it also reads the job boards of the companies you choose." : "You can add the job boards of companies under Settings.") }),
    el("p", { className: "muted", hidden: Boolean(online), textContent: "This replaces your general CV and your rating rules with positive points. The old settings are kept in config.toml.before-cv." }),
    el("div", { className: "row go" }, go, button("Cancel", "", () => { draft = null; build(); draw(); })), message);
}

function adBox(box) {
  const own = [cv.headline, cv.summary, ...cv.sections.flatMap((s) => s.entries.flatMap((e) => [e.title, e.text])),
    ...cv.lists.flatMap((l) => l.items.map((i) => i.text))].join(" ").toLowerCase();
  const missing = ad.words.filter((w) => inAd(w) && !own.includes(w.toLowerCase()));
  return box("This ad", el("p", { textContent: "Changes here apply only to this ad. Your general CV stays as it is." }),
    el("div", { className: "row" }, button("Move matching items to the top", "", () => {
      for (const list of cv.lists) list.items.sort((a, b) => mentioned(b.text) - mentioned(a.text));
      build();
      changed();
    })),
    ...(missing.length ? [el("p", { textContent: `Words from your rules that are in the ad but not in this CV: ${missing.join(", ")}. Add them only if they are true.` })] : []));
}

// Photos from a phone are far too large, so store a small copy.
async function shrink(file) {
  const picture = await createImageBitmap(file);
  const scale = Math.min(1, 700 / Math.max(picture.width, picture.height));
  const canvas = el("canvas", { width: Math.round(picture.width * scale), height: Math.round(picture.height * scale) });
  const paint = canvas.getContext("2d");
  paint.fillStyle = "#fff";
  paint.fillRect(0, 0, canvas.width, canvas.height);
  paint.drawImage(picture, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.88);
}

// ---------- Preview: fill fixed pages block by block, so that the PDF looks exactly like it
function linked(line) {
  const word = line.trim();
  const address = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(word) ? `mailto:${word}`
    : /^https?:\/\/\S+$/i.test(word) ? word : /^(?:www\.)?[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:\/\S*)?$/i.test(word) ? `https://${word}` : "";
  return address ? el("a", { href: address, textContent: word }) : word;
}

function paragraphs(text) {
  const node = el("div", { className: "text" });
  let list = null;
  for (const line of text.split("\n")) {
    if (/^\s*[-•]\s+/.test(line)) {
      if (!list) node.append(list = el("ul"));
      list.append(el("li", { textContent: line.replace(/^\s*[-•]\s+/, "") }));
    } else {
      list = null;
      if (line.trim()) node.append(el("p", { textContent: line }));
    }
  }
  return node;
}

function entryPart(entry) {
  const part = el("div", { className: "part job" }, el("div", { className: "top" }, el("h3", { textContent: entry.title }),
    el("span", { className: "period", textContent: entry.period })));
  if (entry.place.trim()) part.append(el("p", { className: "place" }, linked(entry.place)));
  if (entry.text.trim()) part.append(paragraphs(entry.text));
  return part;
}

// While an uploaded CV is being checked, the preview shows that one.
const current = () => (draft ? draft.cv : cv);

// Layouts with a second column. All others have one.
const hasSide = (data) => ["sidebar", "light", "right"].includes(data.style.layout);

function blocks(data) {
  const simple = !hasSide(data);
  const photo = () => (data.photo ? [el("img", { src: data.photo, alt: "" })] : []);
  const contact = el("div", { className: "contact" },
    ...data.contact.split("\n").filter((l) => l.trim()).map((l) => el("p", {}, linked(l))));
  const head = el("div", {}, el("h1", { textContent: data.name }), ...(data.headline ? [el("p", { className: "headline", textContent: data.headline })] : []));
  const main = [];
  const side = [];
  let band = null;
  if (simple) {
    head.append(contact);
    const top = el("div", { className: "part head" }, head, ...photo());
    if (data.style.layout === "band") band = top;
    else main.push(top);
  } else {
    main.push(el("div", { className: "part" }, head));
    if (data.photo) side.push(el("div", { className: "part" }, ...photo()));
    if (data.contact.trim()) side.push(el("div", { className: "part" }, contact));
  }
  if (data.summary.trim()) main.push(el("div", { className: "part" }, paragraphs(data.summary)));
  for (const section of data.sections) {
    const parts = section.entries.filter((e) => e.show).map(entryPart);
    if (!parts.length) continue;
    // The heading stays together with its first entry.
    main.push(el("div", {}, el("h2", { textContent: section.heading }), parts[0]), ...parts.slice(1));
  }
  for (const list of data.lists) {
    const items = list.items.filter((i) => i.show && i.text.trim());
    if (!items.length) continue;
    // Items with a group are shown as "Storage" and below it "RAID · LVM · iSCSI".
    const groups = [];
    for (const item of items) {
      const group = item.group || "";
      if (!groups.length || groups.at(-1).name !== group) groups.push({ name: group, items: [] });
      groups.at(-1).items.push(item.text);
    }
    const body = groups.map((g) => (g.name
      ? el("div", { className: "sub" }, el("h3", { textContent: g.name }), el("p", { textContent: g.items.join(" · ") }))
      : el("ul", {}, ...g.items.map((t) => el("li", { textContent: t })))));
    (simple ? main : side).push(el("div", { className: "part list" }, el("h2", { textContent: list.heading }), ...body));
  }
  return { main, side, band };
}

function isLight(color) {
  const [r, g, b] = [1, 3, 5].map((i) => (parseInt(color.slice(i, i + 2), 16) / 255) ** 2.2);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.3;
}

function newPage(target, data) {
  const style = data.style;
  const page = el("div", { className: "page" });
  Object.assign(page.dataset, { layout: style.layout, columns: hasSide(data) ? "two" : "one", font: style.font });
  page.style.setProperty("--size", `${style.size}pt`);
  page.style.setProperty("--margin", `${style.margin}mm`);
  page.style.setProperty("--tint", style.color);
  page.style.setProperty("--tint-ink", isLight(style.color) ? "#22282b" : "#fff");
  page.style.setProperty("--title", isLight(style.color) ? "#22282b" : style.color);
  if (hasSide(data)) page.append(el("div", { className: "side" }, el("div", { className: "col" })));
  page.append(el("div", { className: "main-part" }, el("div", { className: "col body" })));
  target.append(page);
  return page;
}

function fill(target, data, queue, selector) {
  let number = 0;
  let cut = false;
  const column = () => (target.children[number] || newPage(target, data)).querySelector(selector);
  const tooFull = (col) => col.scrollHeight > col.clientHeight + 1;
  for (const block of queue) {
    let col = column();
    col.append(block);
    if (tooFull(col) && col.children.length > 1) {
      number += 1;
      col = column();
      col.append(block);
    }
    cut = cut || tooFull(col);
  }
  return cut;
}

// Fills target with pages. Returns true if something is cut off.
function render(target, data) {
  target.replaceChildren();
  const { main, side, band } = blocks(data);
  const first = newPage(target, data);
  if (band) first.prepend(band);
  const cut = fill(target, data, main, ".body");
  return (side.length > 0 && fill(target, data, side, ".side .col")) || cut;
}

// ---------- A bookmark that fills in application forms with the details of this CV (see fill.js)
let fillLink = null;
let fillList = null;
const FILLED = [["name", "name"], ["email", "e-mail"], ["phone", "phone"], ["street", "street"], ["postal", "postal code"], ["city", "town"],
  ["country", "country"], ["linkedin", "LinkedIn"], ["github", "GitHub"], ["xing", "XING"], ["website", "website"], ["birthday", "date of birth"],
  ["title", "current job"], ["company", "current employer"]];

function fillBox(box) {
  fillLink = el("a", { className: "button main fill", textContent: "Fill in with PDF-to-Job", onclick: (e) => {
    e.preventDefault();
    fillList.textContent = "Drag the button to your bookmarks bar, then click the bookmark on the application page.";
  } });
  fillList = el("p", { className: "muted" });
  fillList.setAttribute("role", "status");
  updateFill();
  return box("Fill in application forms", el("p", { textContent: "Drag this button to the bookmarks bar of your browser. On the application page of a company, "
    + "click the bookmark: it fills in the empty fields it knows with the details of this CV and marks them in green. "
    + "You check them, attach your CV and send the form yourself. The bookmark never sends anything." }), fillLink, fillList,
  el("p", { className: "muted", textContent: "The bookmark carries the details itself and sends them nowhere. After you change them here, drag the button again." }));
}

function updateFill() {
  if (!fillLink?.isConnected) return;
  const p = profileFrom(cv);
  fillLink.href = fillBookmark(cv);
  const known = FILLED.filter(([key]) => p[key]).map(([, label]) => label);
  fillList.textContent = known.length ? `It fills in: ${known.join(", ")}.` : "Add your name and contact details above first.";
}

function draw() {
  updateFill();
  const pane = document.getElementById("preview");
  const top = scrollY;
  const paneTop = pane.scrollTop;
  pages.style.zoom = 1;
  warning.textContent = render(pages, current()) ? "One part is longer than a page and is cut off. Please shorten or split it." : "";
  fit();
  scrollTo(scrollX, top);
  pane.scrollTop = paneTop;
  clearTimeout(designTimer);
  designTimer = setTimeout(drawDesigns, designs.childElementCount ? 400 : 0);
}

// ---------- Suggested designs, each shown with the first page of this CV
const DESIGNS = [
  ["Sidebar", { layout: "sidebar", color: "#24483c", font: "sans", size: 10, margin: 14 }],
  ["Light", { layout: "light", color: "#2b5c8a", font: "modern", size: 9.75, margin: 14 }],
  ["Right", { layout: "right", color: "#4a3358", font: "sans", size: 10, margin: 14 }],
  ["Header", { layout: "band", color: "#1f3a5f", font: "modern", size: 10, margin: 16 }],
  ["Plain", { layout: "simple", color: "#22282b", font: "sans", size: 10.5, margin: 18 }],
  ["Classic", { layout: "centered", color: "#6b1f2a", font: "serif", size: 11, margin: 20 }],
  ["Dates", { layout: "dates", color: "#0f5f6b", font: "sans", size: 10, margin: 16 }],
  ["Compact", { layout: "simple", color: "#1f6b4f", font: "modern", size: 9, margin: 11 }],
];
const designs = document.getElementById("designs");
const bench = document.getElementById("bench"); // Pages are measured here in full size.
let designTimer = 0;

function drawDesigns() {
  const focused = [...designs.children].indexOf(document.activeElement);
  designs.replaceChildren(...DESIGNS.map(([name, style]) => {
    render(bench, { ...current(), style });
    const picture = el("div", { className: "mini", inert: true }, bench.firstElementChild);
    const choice = el("button", { type: "button", onclick: () => {
      Object.assign(current().style, style);
      if (draft) draw();
      else { build(); changed(); }
      mark();
    } }, picture, el("span", { textContent: name }));
    choice.setAttribute("aria-label", `Design ${name}`);
    return choice;
  }));
  bench.replaceChildren();
  mark();
  if (focused >= 0) designs.children[focused].focus({ preventScroll: true });
}

function mark() {
  const now = current().style;
  [...designs.children].forEach((node, i) => node.setAttribute("aria-pressed", Object.entries(DESIGNS[i][1]).every(([k, v]) => now[k] === v)));
}

function fit() {
  pages.style.zoom = 1;
  const page = pages.firstElementChild;
  if (page) {
    const pane = getComputedStyle(pages.parentElement);
    const room = pages.parentElement.clientWidth - parseFloat(pane.paddingLeft) - parseFloat(pane.paddingRight);
    pages.style.zoom = Math.max(0.1, Math.min(1.15, room / page.offsetWidth));
  }
}

// ---------- Start
document.getElementById("print").addEventListener("click", async () => {
  await save();
  print();
});
document.getElementById("general").addEventListener("click", async () => {
  if (!confirm("Discard the version for this ad and use your general CV again?")) return;
  clearTimeout(timer);
  unsaved = false;
  await saving;
  try { await api("/api/cv", { job: Number(job), cv: null }); await start(); } catch (e) { state.textContent = `Something went wrong: ${e.message}`; }
});
addEventListener("resize", () => { if (cv) fit(); });

function showWhich(adapted) {
  document.getElementById("general").hidden = !adapted;
  document.getElementById("which").textContent = !ad ? "General version"
    : `For: ${ad.title}, ${ad.company}` + (adapted ? "" : " (same as your general CV until you change something)");
}

async function start() {
  const data = await api("/api/cv" + (job ? `?job=${encodeURIComponent(job)}` : ""));
  ({ cv, ad } = data);
  showWhich(data.adapted);
  // Browsers suggest the page title as the name of the PDF file.
  document.title = ["CV", cv.name, ad && ad.company].filter(Boolean).join(" ");
  state.textContent = "";
  build();
  draw();
}

start().catch((e) => { state.textContent = `Something went wrong: ${e.message}`; });
