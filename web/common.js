// Shared by the two windows: server calls, small DOM helpers, table rendering.

export async function api(path, body) {
  try {
    const response = await fetch(path, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return await response.json();
  } catch {  // no answer, or an error page from the host instead of JSON
    const local = ["localhost", "127.0.0.1"].includes(location.hostname);
    return { error: { message: local ? "Le programme ne répond plus." : "Le site ne répond pas.",
      hint: local ? "Relancez python3 main.py, puis rechargez cette page." : "Attendez un instant, puis rechargez cette page." } };
  }
}

/** h("p", {class: "x", onclick: f}, "text", childNode, ...) */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "style" && typeof value === "object") {
      for (const [name, v] of Object.entries(value)) node.style.setProperty(name, v);
    } else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/** `code` is the only markup used in explanations. */
export function rich(text) {
  return text.split("`").map((part, i) => (i % 2 ? h("code", {}, part) : part));
}

export const number = (n) => n.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
export const count = (n, word) => `${number(n)} ${word}${n > 1 ? "s" : ""}`;

const KNOWN = ["Etudiant", "P2i", "Departement", "Enseignant", "Participation", "Intervention"];
export const tint = (base) => (KNOWN.includes(base) ? `t-${base.toLowerCase()}` : "t-none");

export function errorBox(error, sql) {
  const box = h("div", { class: "error", role: "alert" }, h("strong", {}, error.message));
  if (error.span && sql) {
    const [a, b] = error.span;
    const from = sql.lastIndexOf("\n", a - 1) + 1;
    const next = sql.indexOf("\n", b);
    box.append(h("pre", {}, sql.slice(from, a), h("mark", {}, sql.slice(a, b) || " "),
      sql.slice(b, next < 0 ? undefined : next)));
  }
  if (error.hint) box.append(h("p", {}, error.hint));
  return box;
}

const cell = (value) => (value === null
  ? h("td", { class: "null" }, "NULL")
  : h("td", typeof value === "number" ? { class: "num" } : {}, String(value)));

/** The header has one row for the origin of the columns, one for their names. */
function header(columns, extra, used) {
  const origins = [];
  for (const column of columns) {
    const last = origins.at(-1);
    if (last && last.table === column.table) last.span += 1;
    else origins.push({ table: column.table, base: column.base, span: 1 });
  }
  const starts = new Set();
  let position = 0;
  for (const o of origins) { starts.add(position); position += o.span; }
  return {
    starts,
    head: h("thead", {},
      origins.some((o) => o.table) && h("tr", { class: "origin" },
        origins.map((o) => h("th", { colspan: o.span, class: tint(o.base) }, o.table || "calculé")),
        extra && h("th", { class: "t-none" })),
      h("tr", {}, columns.map((c, i) => h("th", {
        scope: "col", class: tint(c.base) + (starts.has(i) ? " start" : "") + (used.has(i) ? " used" : ""),
      }, c.name)), extra && h("th", { class: "why" }, extra))),
  };
}

/** table = {title, columns, rows: [{i, v, keep, why, group}], total} */
export function tableView(table, { whyLabel = "", title = table.title, side = "", used = [] } = {}) {
  let rows = table.rows;
  const grouped = rows.some((r) => r.group !== undefined);
  if (grouped) rows = [...rows].sort((a, b) => a.group - b.group || a.i - b.i);
  const showWhy = rows.some((r) => r.why);
  const key = (t, name) => `${t}.${name}`.toLowerCase();
  const wanted = new Set(used.map(([t, name]) => key(t, name)));
  const marked = new Set(table.columns.flatMap((c, i) => (wanted.has(key(c.table, c.name)) ? [i] : [])));
  const { head, starts } = header(table.columns, showWhy && (whyLabel || "Détail"), marked);
  const body = h("tbody");
  let previous = -1;
  for (const row of rows) {
    if (!grouped && row.i > previous + 1 && previous >= 0) {
      body.append(gap(table, row.i - previous - 1));
    }
    const classes = [
      row.keep === false && "out", row.keep === true && "kept",
      grouped && `g${row.group % 6}`,
      grouped && previous >= 0 && rows[rows.indexOf(row) - 1]?.group !== row.group && "new-group",
    ].filter(Boolean).join(" ");
    const line = h("tr", { class: classes, "data-i": row.i });
    row.v.forEach((value, i) => {
      const td = cell(value);
      if (starts.has(i)) td.classList.add("start");
      if (marked.has(i)) td.classList.add("used");
      line.append(td);
    });
    if (showWhy) line.append(h("td", { class: "why" }, row.why || ""));
    body.append(line);
    previous = row.i;
  }
  const hidden = table.total - rows.length;
  if (grouped ? hidden > 0 : previous < table.total - 1 && table.total > 0) {
    body.append(gap(table, grouped ? hidden : table.total - 1 - previous));
  }
  if (!table.total) body.append(h("tr", { class: "gap" },
    h("td", { colspan: table.columns.length + 1 }, "Aucune ligne")));
  return h("figure", { class: `table ${side}` },
    h("figcaption", {}, h("strong", {}, title), " ", h("span", {}, count(table.total, "ligne"))),
    h("div", { class: "scroll", tabindex: 0 }, h("table", {}, head, body)));
}

const gap = (table, n) => h("tr", { class: "gap" },
  h("td", { colspan: table.columns.length + 1 }, `${count(n, "autre")} ligne${n > 1 ? "s" : ""}`));

/** A plain table from rows of values. */
export const plainTable = (title, columns, rows, total = rows.length) =>
  tableView({ title, columns, rows: rows.map((v, i) => ({ i, v })), total });

/** Text with some [start, end] positions highlighted. */
export function marked(text, spans) {
  const parts = [];
  let at = 0;
  for (const [a, b] of spans) {
    parts.push(text.slice(at, a), h("mark", {}, text.slice(a, b)));
    at = b;
  }
  return [...parts, text.slice(at)];
}

/** "a [[b]] c" -> the text without markers, and where they were. */
export function readMarks(text) {
  const spans = [];
  let plain = "", from = -1;
  for (let i = 0; i < text.length;) {
    if (from < 0 && text.startsWith("[[", i)) { from = plain.length; i += 2; }
    // "x[y]]]": the first bracket belongs to the code, the last two are the marker.
    else if (from >= 0 && text.startsWith("]]", i) && !text.startsWith("]]]", i)) {
      spans.push([from, plain.length]);
      from = -1;
      i += 2;
    } else { plain += text[i]; i += 1; }
  }
  return { plain, spans };
}

const MODE_HELP = [
  ["Pourquoi deux lectures ?", "Avec FROM A, B WHERE A.x = B.x, les deux lectures donnent toujours le même résultat. Seul le chemin change."],
  ["Produit cartésien d'abord", "C'est la définition de SQL. FROM associe chaque ligne de A à chaque ligne de B, puis WHERE élimine les mauvais couples. À la question 1.1 : 5 départements × 9 participations = 45 couples, dont 9 sont cohérents, dont 3 concernent le p2i 8. Cette lecture montre pourquoi oublier une condition de jointure donne trop de lignes."],
  ["Par jointures", "La condition de jointure est appliquée dès que les deux tables sont lues : on passe directement à 9 lignes. C'est ce qu'on écrit avec JOIN … ON, et c'est plus proche de ce que fait un vrai SGBD."],
  ["En réalité", "Un SGBD ne construit presque jamais le produit complet. Son optimiseur applique les conditions au plus tôt, utilise des index et choisit l'ordre des tables. Avec 10 000 étudiants et 10 000 interventions, le produit aurait 100 millions de lignes."],
];

function explainModes() {
  const dialog = h("dialog", { class: "data help", onclose: () => dialog.remove() },
    MODE_HELP.map(([title, text], i) => [h(i ? "h3" : "h2", {}, title), h("p", {}, text)]),
    h("form", { method: "dialog" }, h("button", { class: "main" }, "Fermer")));
  document.body.append(dialog);
  dialog.showModal();
}

export function modePicker(onchange) {
  const name = `mode-${Math.random()}`;
  const option = (value, label, help) => h("label", { title: help },
    h("input", { type: "radio", name, value, checked: value === getMode(),
      onchange: () => { localStorage.setItem("lecture", value); onchange?.(value); } }), label);
  return h("fieldset", { class: "mode" }, h("legend", {}, "Lecture du FROM"),
    option("cartesien", "produit cartésien d'abord", "Tous les couples sont formés, puis WHERE les filtre un par un."),
    option("jointure", "par jointures", "Chaque condition de jointure est appliquée dès que les deux tables sont lues."),
    h("button", { type: "button", class: "link", onclick: explainModes }, "Quelle différence ?"));
}
export const getMode = () => localStorage.getItem("lecture") || "cartesien";
