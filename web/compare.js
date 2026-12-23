// The comparison tab: two queries side by side, clause by clause.

import { api, count, errorBox, getMode, h, marked, modePicker, number, plainTable } from "./common.js";
import { Player } from "./player.js";

const $ = (id) => document.getElementById(id);
const fields = { a: $("sql-a"), b: $("sql-b") };
let phases = [];
const players = {
  a: new Player($("player-a"), { compact: true, onstep: (i) => follow("a", i) }),
  b: new Player($("player-b"), { compact: true, onstep: (i) => follow("b", i) }),
};

/** When a query lacks this clause, its table is still the one of the clause before. */
function goTo(side, row) {
  const reached = phases.slice(0, row + 1).findLast((p) => p[side] !== null);
  if (reached) players[side].go(reached[side], false);
}

/** Highlights the rows that the other query does not have at the same moment. */
function showRowDifferences(row) {
  for (const side of ["a", "b"]) {
    const only = phases[row][`only_${side}`];
    const figure = $(`player-${side}`).querySelector(".after");
    if (!figure) continue;
    const other = side === "a" ? "B" : "A";
    figure.querySelector("figcaption").append(h("em", { class: only?.length ? "only" : "" },
      only === null ? "colonnes différentes, lignes non comparées"
        : only.length ? `${count(only.length, "ligne")} absente${only.length > 1 ? "s" : ""} de ${other}`
          : `toutes présentes dans ${other}`));
    const wanted = new Set(only || []);
    figure.querySelectorAll("tr[data-i]").forEach((tr) => tr.classList.toggle("only", wanted.has(Number(tr.dataset.i))));
  }
}

function clearMarks() {
  $("marks-a").replaceChildren();
  $("marks-b").replaceChildren();
}

/** The fields grow with their text, so that the highlights stay aligned without scrolling. */
function fit(side) {
  fields[side].style.height = "auto";
  fields[side].style.height = `${Math.max(fields[side].scrollHeight + 2, 254)}px`;
}

/** Moving one side to a clause moves the other side to the same clause. */
function follow(side, index) {
  const row = phases.findIndex((p) => p[side] === index);
  if (row < 0) return;
  goTo(side === "a" ? "b" : "a", row);
  select(row);
  showRowDifferences(row);
}

function select(row) {
  document.querySelectorAll(".phases tbody tr").forEach((tr, i) => tr.toggleAttribute("aria-current", i === row));
}

function showPhase(row) {
  goTo("a", row);
  goTo("b", row);
  showRowDifferences(row);
  select(row);
}

function phaseTable(result) {
  const most = Math.max(...phases.flatMap((p) => [p.rows_a ?? 0, p.rows_b ?? 0]), 1);
  const bar = (n, used) => h("td", { class: `level${used ? "" : " unused"}` },
    h("i", { style: { width: `${n ? Math.max(2, 100 * Math.sqrt(n / most)) : 0}%` } }),
    h("span", {}, used ? number(n ?? 0) : "absent"));
  const first = phases.find((p) => p.first_difference);
  return h("section", {}, h("h3", {}, "Lignes restantes après chaque clause"),
    result.kind !== "same" && h("p", {}, first
      ? `Les deux tables ne sont plus les mêmes à partir de ${first.phase}. Cliquez sur une clause pour voir les deux tables à ce moment.`
      : "Les lignes sont les mêmes partout : la différence est dans les colonnes ou dans l'ordre."),
    h("table", { class: "phases" },
      h("thead", {}, h("tr", {}, ["Clause", "A", "B"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, phases.map((p, i) => h("tr", { class: p.first_difference ? "diverge" : "", onclick: () => showPhase(i) },
        h("th", { scope: "row" }, h("button", {}, p.phase)), bar(p.rows_a, p.a !== null), bar(p.rows_b, p.b !== null))))));
}

function structureTable(rows) {
  const list = (items, kind) => h("td", {}, items.map((t) => h("code", { class: kind }, t)));
  return h("section", {}, h("h3", {}, "Ce que chaque requête écrit"),
    h("table", { class: "structure" },
      h("thead", {}, h("tr", {}, ["", "Seulement A", "Dans les deux", "Seulement B"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, rows.map((r) => h("tr", {}, h("th", { scope: "row" }, r.label), list(r.a, "only-a"), list(r.common, ""), list(r.b, "only-b"))))));
}

async function compare() {
  const sql = { a: fields.a.value, b: fields.b.value };
  const data = await api("/api/compare", { ...sql, mode: getMode() });
  $("error-a").replaceChildren();
  $("error-b").replaceChildren();
  $("players").hidden = true;
  clearMarks();
  if (data.error) return $("result").replaceChildren(errorBox(data.error));
  data.errors.forEach((e, i) => e && $(i ? "error-b" : "error-a").replaceChildren(errorBox(e, i ? sql.b : sql.a)));
  if (!data.result) return $("result").replaceChildren();

  const { result } = data;
  $("marks-a").replaceChildren(...marked(sql.a, data.marks.a));
  $("marks-b").replaceChildren(...marked(sql.b, data.marks.b));
  const harmless = !data.marks.a.length && !data.marks.b.length;
  phases = data.phases;
  const same = result.kind === "same";
  const box = h("div", { class: `verdict ${same ? "good" : "bad"}`, role: "status" },
    h("strong", {}, same ? `Même résultat sur ces données : ${number(data.a.total)} ligne${data.a.total > 1 ? "s" : ""}.` : result.message),
    h("p", {}, harmless ? "Les deux requêtes disent la même chose : aucune différence à surligner."
      : "Les différences sont surlignées dans les deux requêtes."),
    result.note && h("p", {}, "Les colonnes ne sont pas dans le même ordre."));
  if (result.extra?.length || result.missing?.length) {
    box.append(h("div", { class: "pair" },
      plainTable("Seulement dans A", data.b.columns, result.extra),
      plainTable("Seulement dans B", data.b.columns, result.missing)));
  }
  $("result").replaceChildren(box, h("div", { class: "pair summary" }, phaseTable(result), structureTable(data.structure)));
  $("players").hidden = false;
  players.a.load(data.a, sql.a, "A, pas à pas");
  players.b.load(data.b, sql.b, "B, pas à pas");
  const first = phases.findIndex((p) => p.first_difference);
  showPhase(first < 0 ? phases.length - 1 : first);
}

async function start() {
  $("mode-slot").replaceWith(modePicker(() => { if (!$("players").hidden) compare(); }));
  $("go").onclick = compare;
  $("swap").onclick = () => {
    [fields.a.value, fields.b.value] = [fields.b.value, fields.a.value];
    fit("a");
    fit("b");
    [$("from-a").textContent, $("from-b").textContent] = [$("from-b").textContent, $("from-a").textContent];
    compare();
  };
  for (const side of ["a", "b"]) {
    fields[side].addEventListener("input", () => {
      $(`from-${side}`).textContent = "";
      clearMarks();  // they were for the previous text
      fit(side);
    });
    fields[side].addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); compare(); }
    });
  }
  window.addEventListener("resize", () => { fit("a"); fit("b"); });
  $("open-exam").onclick = () => window.open(`/#${$("question").value || "1.1"}`, "sqlpas-questions");
  const exam = await api("/api/questions");
  if (exam.error) return $("result").replaceChildren(errorBox(exam.error));
  const questions = exam.questions.filter((q) => q.type === "sql");
  $("question").append(...questions.map((q) => h("option", { value: q.id }, `${q.id}, ${q.skills}`)));
  const load = (id, example = null) => {
    const question = questions.find((q) => q.id === id);
    if (!question) return;
    $("question").value = id;
    const mistake = example !== null && exam.mistakes[id]?.[example];
    fields.a.value = mistake ? mistake.text : exam.answers[id]?.text || "";
    fields.b.value = question.solution;
    fit("a");
    fit("b");
    clearMarks();
    $("from-a").textContent = mistake ? `réponse fausse n° ${Number(example) + 1} à la question ${id}` : fields.a.value ? `votre réponse à la question ${id}` : `pas encore de réponse à la question ${id}`;
    $("from-b").textContent = `correction de la question ${id}`;
    $("result").replaceChildren();
    $("players").hidden = true;
    $("error-a").replaceChildren();
    $("error-b").replaceChildren();
    if (fields.a.value.trim()) compare();
    else fields.a.focus();
  };
  $("question").onchange = async (e) => {
    const fresh = await api("/api/questions");
    if (!fresh.error) exam.answers = fresh.answers;
    load(e.target.value);
  };
  const asked = new URLSearchParams(location.search);
  load(asked.get("q"), asked.get("exemple"));
}
start();
