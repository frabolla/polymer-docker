// Translation lookup, HTML escaping and the small markdown renderer.

import { state } from "./store.js";

export function t(key, vars) {
  const raw = (state.strings && state.strings[key]) || key;
  if (!vars) return raw;
  return raw.replace(/\{(\w+)(?::([^}]+))?\}/g, (_, k, fmt) => {
    if (vars[k] === undefined || vars[k] === null) return `{${k}}`;
    const v = vars[k];
    if (fmt) {
      const m = fmt.match(/^\.(\d+)f$/);
      if (m) {
        const num = Number(v);
        if (!Number.isNaN(num)) return num.toFixed(Number(m[1]));
      }
    }
    return String(v);
  });
}

export function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function inlineMd(escaped) {
  const tokens = [];
  // Code spans first: nothing inside them is a link or emphasis.
  let s = escaped.replace(/\u0000/g, "").replace(/`([^`]+)`/g, (_, code) => {
    tokens.push(`<code>${code}</code>`);
    return `\u0000LINK${tokens.length - 1}\u0000`;
  });
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
    const idx = tokens.length;
    tokens.push(`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
    return `\u0000LINK${idx}\u0000`;
  });
  s = s.replace(/(https?:\/\/[^\s<]+)/g, (url) => {
    // Escaped quotes and brackets after the address are not part of it.
    const clean = url.replace(/(?:&quot;|&#39;|&lt;|&gt;|[.,;!?)])+$/, "");
    const trail = url.slice(clean.length);
    const idx = tokens.length;
    tokens.push(`<a href="${clean}" target="_blank" rel="noopener noreferrer">${clean}</a>`);
    return `\u0000LINK${idx}\u0000${trail}`;
  });
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
  // Twice: a link label may itself hold a code span.
  for (let i = 0; i < 2; i += 1) s = s.replace(/\u0000LINK(\d+)\u0000/g, (_, idx) => tokens[Number(idx)]);
  return s;
}

export function md(text) {
  const lines = esc(text || "").split("\n");
  const html = [];
  let listType = null;
  let para = [];
  const flushPara = () => {
    if (para.length) {
      html.push(`<p>${para.map(inlineMd).join("<br>")}</p>`);
      para = [];
    }
  };
  const closeList = () => {
    if (listType) {
      html.push(listType === "ol" ? "</ol>" : "</ul>");
      listType = null;
    }
  };
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      flushPara();
      closeList();
      continue;
    }
    const ol = trimmed.match(/^(\d+)\.\s+(.*)$/);
    const ul = trimmed.match(/^[-*]\s+(.*)$/);
    if (ol || ul) {
      flushPara();
      const want = ol ? "ol" : "ul";
      if (listType !== want) {
        closeList();
        html.push(`<${want}>`);
        listType = want;
      }
      html.push(`<li>${inlineMd(ol ? ol[2] : ul[1])}</li>`);
    } else {
      closeList();
      para.push(trimmed);
    }
  }
  flushPara();
  closeList();
  return html.join("");
}
