// The question window: statement, answer, checking, correction.

import { api, count, errorBox, getMode, h, marked, modePicker, plainTable, readMarks, rich, tableView } from "./common.js";
import { allChapters, chapterView, coursePage } from "./course.js";
import { Player } from "./player.js";

const $ = (id) => document.getElementById(id);
const sheet = $("sheet");
let exam, answers, tables, current, player;

const answerOf = (id) => answers[id] ||= { text: "", justification: "", status: "" };

async function save(question) {
  const { text, justification, status } = answerOf(question.id);
  const result = await api("/api/answer", { question: question.id, text, justification, status });
  const mark = $("saved");
  if (mark) mark.textContent = result.error ? result.error.message : "Réponse enregistrée";
  drawRail();
  return result;
}
let timer;
const saveSoon = (question) => {
  clearTimeout(timer);
  $("saved").textContent = "";
  timer = setTimeout(() => save(question), 500);
};

function drawRail() {
  $("questions").replaceChildren(...Object.entries(exam.intro.exercises).flatMap(([n, title]) => [
    h("h2", {}, n === "libre" ? title : `${n}. ${title}`),
    h("ul", {}, exam.questions.filter((q) => q.id.startsWith(n)).map((q) => {
      const saved = answerOf(q.id);
      const state = { juste: "Juste", revoir: "À revoir" }[saved.status] || (saved.text ? "Commencée" : "");
      return h("li", {}, h("a", { href: `#${q.id}`, "aria-current": q === current ? "page" : null },
        h("b", {}, q.type === "libre" ? "" : q.id), h("span", {}, q.skills),
        h("small", { class: saved.status }, q.type === "libre" ? "" : state)));
    })),
  ]));
}

// ---- one question ---------------------------------------------------------
function open(question) {
  current = question;
  const saved = answerOf(question.id);
  const n = question.id.split(".")[0];
  const free = question.type === "libre";
  drawRail();
  document.title = free ? "Requête libre, SQL pas à pas" : `Question ${question.id}, SQL pas à pas`;
  const verdict = h("div", { id: "verdict" });
  const correction = h("div", { id: "correction" });
  const stage = h("section", { id: "player" });
  player = new Player(stage);
  const statement = question.text.split("\n").map((p) => h("p", {}, p));
  sheet.replaceChildren(
    h("section", { class: "statement" },
      h("h2", {}, free ? "Requête libre" : `Question ${question.id}`),
      statement,
      question.list && h("ol", {}, question.list.map((t) => h("li", {}, t))),
      question.subject_figure && h("img", { src: question.subject_figure, alt: "Schéma entité-association de la base de données" }),
      h("p", { class: "consigne" }, exam.intro.instructions[n])),
    question.type === "tables" ? tableChoice(question) : answerField(question),
    verdict, h("div", { id: "lessons" }), correction,
    h("div", { id: "mistakes" }), stage);
  sheet.scrollTop = 0;
  window.scrollTo(0, 0);
  $("saved").textContent = saved.text ? "Réponse enregistrée" : "";
}

/** All the chapters, with the one named in the address open. */
function openCourse(target) {
  current = null;
  player?.clear();
  drawRail();
  document.title = "Rappels de cours, SQL pas à pas";
  sheet.replaceChildren(h("div", { id: "verdict" }), coursePage(exam.course, target));
  window.scrollTo(0, 0);
  if (target) sheet.querySelector(`[data-chapter="${CSS.escape(target)}"]`)?.scrollIntoView({ block: "start" });
}

const lessonsButton = (question) => h("button", { onclick: () => {
  if ($("lessons").firstChild) $("lessons").replaceChildren();
  else showLessons(question);
} }, "Rappels de cours");

/** The chapters useful for this question, next to the answer. `wanted` is opened. */
function showLessons(question, wanted = null) {
  const ids = [...new Set([...exam.course.questions[question.id], ...(wanted ? [wanted] : [])])];
  const chapters = allChapters(exam.course);
  $("lessons").replaceChildren(h("section", { class: "course" },
    h("h3", {}, "Rappels de cours"),
    ids.map((id) => chapterView(chapters.find((c) => c.id === id), { open: id === (wanted || ids[0]) })),
    h("p", {}, h("a", { href: "#cours" }, "Tous les rappels de cours"))));
  ($("lessons").querySelector(`[data-chapter="${wanted || ids[0]}"]`)).scrollIntoView({ block: "start" });
}

/** Buttons to the chapters that would have helped. */
function reviewLinks(question, ids) {
  if (!ids.length) return "";
  const chapters = allChapters(exam.course);
  return h("p", {}, "Revoir le cours : ", ids.map((id, i) => [i ? ", " : "",
    h("button", { type: "button", class: "link", onclick: () => showLessons(question, id) },
      chapters.find((c) => c.id === id).title)]));
}

function hintButton(question) {
  if (!question.hints) return null;
  let given = 0;
  const list = h("ul", { class: "hints" });
  const button = h("button", { onclick: () => {
    list.append(h("li", {}, question.hints[given]));
    given += 1;
    if (given === question.hints.length) button.disabled = true;
    else button.textContent = "Autre indice";
  } }, "Indice");
  return { button, list };
}

function answerField(question) {
  const saved = answerOf(question.id);
  const exercise = question.type === "sql";
  const sql = exercise || question.type === "libre";
  const placeholder = sql ? "SELECT …" : question.type === "python" ? "def …" : "Votre réponse";
  const field = h("textarea", { id: "answer", class: `copy${question.type === "texte" ? " prose" : ""}`,
    spellcheck: question.type === "texte" ? "true" : "false", rows: sql ? 8 : 10, placeholder });
  field.value = saved.text;
  field.addEventListener("input", () => {
    saved.text = field.value;
    if (exercise && saved.status) {  // it was for the previous text
      saved.status = "";
      $("verdict").replaceChildren();
    }
    saveSoon(question);
  });
  field.addEventListener("keydown", (e) => {
    if (sql && e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runAnswer(question); }
    if (question.type === "python" && e.key === "Tab" && !e.shiftKey) {
      e.preventDefault();
      field.setRangeText("    ", field.selectionStart, field.selectionEnd, "end");
      field.dispatchEvent(new Event("input"));
    }
  });
  const hint = hintButton(question);
  const why = question.justify && h("textarea", { id: "why", class: "copy prose", rows: 2,
    placeholder: "Pourquoi des doublons sont-ils possibles ?" });
  if (why) {
    why.value = saved.justification;
    why.addEventListener("input", () => { saved.justification = why.value; saveSoon(question); });
  }
  return h("section", { class: "answer" },
    h("h3", {}, h("label", { for: "answer" }, exercise || !sql ? "Votre réponse" : "Votre requête"), h("small", { id: "saved" })),
    field,
    why && h("label", { for: "why" }, "Justification du DISTINCT"), why,
    h("div", { class: "actions" },
      sql && h("button", { class: "main", onclick: () => runAnswer(question) }, "Exécuter pas à pas"),
      exercise && h("button", { onclick: () => checkAnswer(question) }, "Vérifier"),
      hint?.button,
      question.solution && h("button", { class: "red", onclick: () => showCorrection(question) }, "Voir la correction"),
      exercise && h("button", { onclick: () => openCompare(question) }, "Comparer avec la correction"),
      lessonsButton(question),
      mistakesButton(question),
      sql && modePicker(() => { player.again?.(); })),
    hint?.list);
}

function tableChoice(question) {
  const saved = answerOf(question.id);
  const chosen = new Set(saved.text.split(", ").filter(Boolean));
  const hint = hintButton(question);
  return h("section", { class: "answer" },
    h("h3", {}, "Tables nécessaires", h("small", { id: "saved" })),
    h("div", { class: "choices" }, tables.map((t) => h("label", { class: `t-${t.name.toLowerCase()}` },
      h("input", { type: "checkbox", checked: chosen.has(t.name), onchange: (e) => {
        e.target.checked ? chosen.add(t.name) : chosen.delete(t.name);
        saved.text = [...chosen].join(", ");
        saveSoon(question);
      } }), t.name))),
    h("div", { class: "actions" },
      h("button", { class: "main", onclick: () => {
        const extra = [...chosen].filter((t) => !question.tables.includes(t));
        const missing = question.tables.filter((t) => !chosen.has(t));
        const right = !extra.length && !missing.length;
        finish(question, right);
        $("verdict").replaceChildren(h("div", { class: `verdict ${right ? "good" : "bad"}`, role: "status" },
          h("strong", {}, right ? "Juste : ce sont exactement les tables utiles."
            : [missing.length && `Il manque ${count(missing.length, "table")}.`,
              extra.length && `${count(extra.length, "table")} en trop.`].filter(Boolean).join(" ")),
          right ? "" : reviewLinks(question, ["tables"])));
      } }, "Vérifier"),
      hint.button,
      h("button", { class: "red", onclick: () => showCorrection(question) }, "Voir la correction"),
      lessonsButton(question),
      mistakesButton(question)),
    hint.list);
}

const mistakesButton = (question) => exam.mistakes[question.id]
  && h("button", { onclick: () => showMistakes(question) }, "Exemples de réponses fausses");

/** Wrong answers: first find the error alone, then open the explanation. */
function showMistakes(question) {
  const slot = $("mistakes");
  if (slot.firstChild) return slot.replaceChildren();
  slot.replaceChildren(h("section", { class: "mistakes" },
    h("h3", {}, "Exemples de réponses fausses"),
    h("p", {}, "Cherchez l'erreur avant d'ouvrir l'explication, qui montre aussi la correction."),
    exam.mistakes[question.id].map((example, number) => mistakeCard(question, example, number))));
  slot.scrollIntoView({ block: "start" });
}

function mistakeCard(question, example, position) {
  const sql = question.type === "sql";
  const { plain, spans } = readMarks(example.text);
  const code = h("pre", { class: `wrong${question.type === "texte" ? " prose" : ""}` }, plain);
  const detail = h("div", { class: "why-wrong" });
  const open = async () => {
    if (detail.firstChild) return;
    detail.append(h("p", {}, h("strong", {}, `${example.title}. `), example.why));
    if (!sql) {
      code.replaceChildren(...marked(plain, spans));
      return;
    }
    const data = await api("/api/compare", { a: plain, b: question.solution, mode: getMode() });
    const right = h("pre", { class: "right" }, question.solution);
    if (data.marks) {
      code.replaceChildren(...marked(plain, data.marks.a));
      right.replaceChildren(...marked(question.solution, data.marks.b));
    }
    detail.append(h("p", { class: "label" }, "Correction"), right);
    const refused = data.error || data.errors?.[0];
    if (refused) {
      detail.append(errorBox(refused, plain));
      return;
    }
    const { result } = data;
    detail.append(h("p", {}, result.kind === "same"
      ? "Le résultat est le même, mais la réponse n'est pas celle attendue."
      : `Résultat : ${count(data.a.total, "ligne")} au lieu de ${data.b.total}.`));
    detail.append(h("div", { class: "extra-missing" },
      result.extra?.length ? plainTable("En trop", data.b.columns, result.extra) : "",
      result.missing?.length ? plainTable("Absentes", data.b.columns, result.missing) : ""));
  };
  const play = async () => {
    const result = await api("/api/run", { sql: plain, mode: getMode() });
    if (current !== question) return;
    if (result.error) { detail.parentNode.open = true; return; }
    showPlayer(result, plain, `Réponse fausse n° ${position + 1}, pas à pas`, play);
    $("player").scrollIntoView({ block: "start" });
  };
  return h("article", {},
    h("h4", {}, `Exemple ${position + 1}`), code,
    sql && h("div", { class: "actions" },
      h("button", { onclick: play }, "Dérouler cet exemple"),
      h("button", { onclick: () => openCompare(question, position) }, "Comparer avec la correction")),
    h("details", { ontoggle: (e) => e.target.open && open() }, h("summary", {}, "Où est l'erreur ?"), detail));
}

function finish(question, right) {
  const saved = answerOf(question.id);
  saved.status = right ? "juste" : "revoir";
  save(question);
}

function showPlayer(result, sql, title, again) {
  player.load(result, sql, title);
  player.again = again;
}

async function runAnswer(question) {
  const sql = answerOf(question.id).text;
  const result = await api("/api/run", { sql, mode: getMode() });
  if (current !== question) return;
  if (result.error) {
    player.clear();
    $("verdict").replaceChildren(errorBox(result.error, sql));
    return;
  }
  $("verdict").replaceChildren();
  // Switching the reading mode replays a SELECT, but must never repeat a change of the data.
  showPlayer(result, sql, "Votre requête, pas à pas", result.type === "select" ? () => runAnswer(question) : null);
  if (result.type === "change") {
    $("verdict").replaceChildren(h("div", { class: "verdict good", role: "status" },
      h("strong", {}, result.message), h("p", {}, "La modification est enregistrée dans la base. « Réinitialiser les données » remet les lignes de départ.")));
    tables = await api("/api/tables");
  }
  $("player").scrollIntoView({ block: "start" });
}

async function checkAnswer(question) {
  const sql = answerOf(question.id).text;
  const result = await api("/api/check", { question: question.id, sql, mode: getMode() });
  if (current !== question) return;
  if (result.error) {
    player.clear();
    $("verdict").replaceChildren(errorBox(result.error, sql));
    return;
  }
  const { comparison } = result;
  const right = comparison.kind === "same";
  finish(question, right);
  const box = h("div", { class: `verdict ${right ? "good" : "bad"}`, role: "status" });
  if (right) {
    box.append(h("strong", {}, `Juste : ${count(result.total, "ligne")}, comme la correction.`),
      h("p", {}, "Le résultat a aussi été vérifié sur 40 autres jeux de données."));
  } else if (comparison.counterexample) {
    box.append(h("strong", {}, "Presque : le résultat est bon ici, mais par chance."),
      h("p", {}, `Avec d'autres données, la requête se trompe. ${comparison.message}`));
  } else {
    box.append(h("strong", {}, comparison.message));
  }
  for (const position of result.recognised) {
    const example = exam.mistakes[question.id][position];
    box.append(h("div", { class: "recognised" },
      h("p", {}, h("b", {}, `Erreur fréquente reconnue : ${example.title}.`)), h("p", {}, example.why)));
  }
  for (const remark of result.review.useless) box.append(h("p", {}, remark));
  box.append(reviewLinks(question, result.review.chapters));
  if (comparison.note) box.append(h("p", {}, comparison.note));
  const columns = result.expected_columns;
  if (comparison.missing?.length) box.append(plainTable("Lignes attendues et absentes", columns, comparison.missing));
  if (comparison.extra?.length) box.append(plainTable("Lignes en trop", columns, comparison.extra));
  if (comparison.counterexample) {
    box.append(h("details", {}, h("summary", {}, "Voir ce jeu de données"),
      comparison.counterexample.tables.map((t) => tableView(t))));
  }
  $("verdict").replaceChildren(box);
  showPlayer(result, sql, "Votre requête, pas à pas", () => checkAnswer(question));
}

function showCorrection(question) {
  const isSql = question.type === "sql";
  const demo = isSql ? question.solution : question.demo;
  const run = async () => {
    const result = await api("/api/run", { sql: demo, mode: getMode() });
    if (current !== question) return;
    showPlayer(result, demo, isSql ? "La correction, pas à pas" : "Une requête possible, pas à pas", run);
    $("player").scrollIntoView({ block: "start" });
  };
  const explained = exam.corrections[question.id];
  const prose = question.type === "texte";
  $("correction").replaceChildren(h("section", { class: "correction" },
    h("h3", {}, "Correction"),
    h("p", {}, h("b", {}, "Démarche. "), rich(explained.method)),
    annotated(explained.parts, prose),
    question.justification && h("p", {}, h("b", {}, "Justification du DISTINCT. "), question.justification),
    explained.more.length > 0 && [h("h4", {}, explained.more_title), annotated(explained.more, prose && question.id[0] === "2")],
    explained.variants.length > 0 && [h("h4", {}, "Autre réponse juste"),
      explained.variants.map((v) => [h("p", {}, rich(v.why)), h("pre", {}, v.text)])],
    question.figure && h("img", { src: question.figure, alt: "Schéma corrigé : entité GroupeProjet, associations appartient, concerne et classe" }),
    question.demo && [h("p", {}, "La requête n'est pas demandée. En voici une qui utilise ces quatre tables, ajoutée par ce programme :"), h("pre", {}, question.demo)],
    demo && h("button", { class: "red", onclick: run }, isSql ? "Dérouler la correction" : "Dérouler cette requête")));
  $("correction").scrollIntoView({ block: "nearest" });
}

/** The answer on the left, as a teacher would write it, and the reason of each line beside it. */
const annotated = (parts, prose) => h("dl", { class: `annotated${prose ? " prose" : ""}` },
  parts.map((p) => h("div", {}, h("dt", {}, prose ? p.text : p.text.split("\n").map(codeLine)), h("dd", {}, rich(p.why)))));

/** A long line continues under itself, further right, so that the indentation stays readable. */
function codeLine(line) {
  const shift = line.search(/\S|$/) + 6;  // not 4, the indentation of a block
  return h("span", { style: { "padding-left": `${shift}ch`, "text-indent": `-${shift}ch` } }, `${line}\n`);
}

/** Always the same browser tab. `example` loads a wrong answer instead of the student's. */
async function openCompare(question, example = null) {
  // Opened first: browsers block tabs that open after a wait.
  const other = window.open("", "sqlpas-comparaison");
  if (question) { clearTimeout(timer); await save(question); }
  const url = `/compare.html${question ? `?q=${question.id}${example === null ? "" : `&exemple=${example}`}&t=${Date.now()}` : ""}`;
  if (other) { other.location = url; other.focus(); } else location.href = url;
}

// ---- tables and schema ----------------------------------------------------
async function openData() {
  tables = await api("/api/tables");
  const schema = h("div", { class: "relations" }, tables.map((t) => h("p", {},
    h("b", { class: `t-${t.name.toLowerCase()}` }, t.name), "(",
    t.columns.flatMap((c, i) => [i ? ", " : "", h(c.key ? "u" : "span", c.ref ? { title: `Clé étrangère vers ${c.ref}`, class: "fk" } : {}, c.name)]), ")")));
  $("data").replaceChildren(
    h("header", {}, h("h2", {}, "Tables et schéma"), h("form", { method: "dialog" }, h("button", {}, "Fermer"))),
    h("p", {}, "Les clés primaires sont soulignées, les clés étrangères sont en pointillés. Le sujet ne donne que le schéma : les lignes ont été inventées pour l'exercice."),
    schema,
    h("details", {}, h("summary", {}, "Schéma entité-association (figure 1 du sujet)"), h("img", { src: "schema-ea.png", alt: "Schéma entité-association" })),
    h("div", { class: "all-tables" }, tables.map((t) => plainTable(t.name,
      t.columns.map((c) => ({ name: c.name, table: t.name, base: t.name })), t.rows))));
  $("data").showModal();
}

// ---- start ----------------------------------------------------------------
async function start() {
  window.name = "sqlpas-questions";  // lets the comparison tab come back to this one
  [exam, tables] = await Promise.all([api("/api/questions"), api("/api/tables")]);
  if (exam.error) return sheet.replaceChildren(errorBox(exam.error));
  answers = exam.answers;
  const route = () => {
    const [name, target] = location.hash.slice(1).split("/");
    if (name === "cours") openCourse(target);
    else open(exam.questions.find((q) => q.id === name) || exam.questions[0]);
  };
  window.addEventListener("hashchange", route);
  $("open-course").onclick = () => { location.hash = "cours"; };
  $("open-data").onclick = openData;
  $("open-compare").onclick = () => openCompare(current?.type === "sql" ? current : null);
  $("reset").onclick = async () => {
    if (!confirm("Remettre les six tables dans leur état de départ ? Vos réponses sont conservées.")) return;
    const result = await api("/api/reset", {});
    tables = await api("/api/tables");
    $("verdict").replaceChildren(result.error ? errorBox(result.error)
      : h("div", { class: "verdict good", role: "status" }, h("strong", {}, "Les tables ont retrouvé leurs lignes de départ.")));
  };
  route();
}
start();
