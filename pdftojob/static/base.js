"use strict";
// Shared by both pages. Build elements only with textContent: ads come from other websites and must never run as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

// Splits a text and puts the words that fit the CV into <mark>.
function marked(text, words) {
  if (!words.length) return [text];
  const any = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).sort((a, b) => b.length - a.length).join("|");
  return text.split(new RegExp(`(?<![\\p{L}\\p{N}_])(${any})(?![\\p{L}\\p{N}_])`, "giu"))
    .map((part, i) => (i % 2 ? el("mark", { textContent: part }) : part));
}

// On the public test page this page runs in a frame, and the page around it keeps all data in its memory.
const online = parent !== window && parent.pdfToJobOnline;
if (online) document.body.classList.add("framed");

async function api(path, body) {
  if (online) return online(path, body);
  const options = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
