// Course reminders: the chapters, their usual mistakes, and the page that lists them all.

import { api, errorBox, getMode, h, marked, readMarks, rich } from "./common.js";
import { Player } from "./player.js";

/** Where an example is played. Asking again for the same one closes it. */
function playground() {
  const slot = h("div", { class: "playground" });
  let shown = null;
  const play = async (sql, title) => {
    if (shown === sql) { shown = null; slot.replaceChildren(); return; }
    const result = await api("/api/run", { sql, mode: getMode() });
    shown = sql;
    if (result.error) {
      slot.replaceChildren(h("p", {}, "Cette requête est refusée :"), errorBox(result.error, sql));
    } else {
      const stage = h("section");
      slot.replaceChildren(stage);
      new Player(stage, { compact: true }).load(result, sql, title);
    }
    slot.scrollIntoView({ block: "nearest" });
  };
  return { slot, play };
}

function mistakeView(mistake, kind) {
  const { slot, play } = playground();
  const side = (text, good) => {
    const { plain, spans } = readMarks(text);
    return h("div", {},
      h("p", { class: good ? "label right-label" : "label" }, good ? "Juste" : mistake.same ? "À éviter" : "Faux"),
      h("pre", { class: good ? "right" : "wrong" }, marked(plain, spans)),
      kind === "sql" && h("button", { class: "link",
        onclick: () => play(plain, `${mistake.title}, ${good ? "version juste" : "version fausse"}`) }, "Dérouler"));
  };
  return h("article", {},
    h("h5", {}, mistake.title),
    h("p", {}, rich(mistake.why)),
    h("div", { class: "versus" }, side(mistake.wrong, false), side(mistake.right, true)),
    slot);
}

/** One chapter, folded: its title and the idea in one sentence stay visible. */
export function chapterView(chapter, { open = false, questions = [] } = {}) {
  const { slot, play } = playground();
  const { example, table, mistakes } = chapter;
  const body = () => [
    h("ul", { class: "points" }, chapter.points.map((p) => h("li", {}, rich(p)))),
    table && h("div", { class: "scroll" }, h("table", { class: "costs" },
      h("thead", {}, h("tr", {}, table.head.map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, table.rows.map((r) => h("tr", {}, r.map((t) => h("td", {}, rich(t)))))))),
    example && [h("h4", {}, "Exemple"), h("p", {}, rich(example.text)), h("pre", {}, example.code)],
    example && chapter.kind === "sql" && h("div", { class: "actions" },
      h("button", { onclick: () => play(example.code, "Exemple, pas à pas") }, "Dérouler l'exemple")),
    slot,
    h("h4", {}, "Erreurs fréquentes"),
    mistakes.map((m) => mistakeView(m, chapter.kind)),
    questions.length && h("p", { class: "practise" }, "À pratiquer : ",
      questions.flatMap((id, i) => [i ? ", " : "", h("a", { href: `#${id}` }, `question ${id}`)])),
  ];
  const content = h("div", { class: "chapter-body" });
  const details = h("details", { class: "chapter", "data-chapter": chapter.id, ontoggle: (e) => {
    if (e.target === details && details.open && !content.firstChild) {
      content.append(...h("div", {}, body()).childNodes);
    }
  } }, h("summary", {}, h("b", {}, chapter.title), h("span", {}, rich(chapter.summary))), content);
  details.open = open;
  return details;
}

export const allChapters = (course) => course.parts.flatMap((p) => p.chapters);

/** The whole course. `target` is the chapter to open. */
export function coursePage(course, target) {
  const practised = (id) => Object.entries(course.questions)
    .filter(([q, ids]) => q !== "libre" && ids.includes(id)).map(([q]) => q);
  return h("section", { class: "course" },
    h("h2", {}, "Rappels de cours"),
    h("p", {}, "Pour chaque notion : l'essentiel, un exemple et les erreurs fréquentes. Les exemples SQL s'exécutent pas à pas sur les mêmes tables que les questions."),
    course.parts.map((part) => [h("h3", {}, part.title),
      part.chapters.map((c) => chapterView(c, { open: c.id === target, questions: practised(c.id) }))]));
}
