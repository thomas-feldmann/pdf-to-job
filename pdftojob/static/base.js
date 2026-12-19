"use strict";
// Shared by both pages. Build elements only with textContent: ads come from other websites and must never run as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

// On the public test page this page runs in a frame, and the page around it keeps all data in its memory.
const online = parent !== window && parent.pdfToJobOnline;

async function api(path, body) {
  if (online) return online(path, body);
  const options = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
