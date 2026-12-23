// Plays a query step by step: pipeline, highlighted source, AST, tables before and after.

import { h, number, rich, tableView } from "./common.js";

const WHY = { filter: "Test", having: "Test", distinct: "Doublon ?", group: "Groupe", join: "Test",
  outer: "Test", sort: "Tri", aggregate: "Calcul" };

export class Player {
  constructor(root, { compact = false, onstep = null } = {}) {
    this.root = root;
    this.compact = compact;
    this.onstep = onstep;
    root.classList.add("player");
    if (compact) root.classList.add("compact");
    root.tabIndex = -1;
    root.addEventListener("keydown", (event) => {
      if (event.target.closest("textarea, input, select, .scroll")) return;
      if (event.key === "ArrowRight") this.go(this.index + 1);
      else if (event.key === "ArrowLeft") this.go(this.index - 1);
      else return;
      event.preventDefault();
    });
  }

  clear() { this.stop(); this.root.replaceChildren(); }

  load(result, sql, title) {
    this.stop();
    this.steps = result.steps;
    this.sql = sql;
    this.ast = result.ast;
    this.strip = h("ol", { class: "strip", "aria-label": "Étapes" }, this.steps.map((s, i) => this.chip(s, i)));
    this.previous = h("button", { onclick: () => this.go(this.index - 1) }, "Étape précédente");
    this.next = h("button", { class: "main", onclick: () => this.go(this.index + 1) }, "Étape suivante");
    this.play = h("button", { onclick: () => (this.timer ? this.stop() : this.start()) }, "Lecture automatique");
    this.position = h("span", { class: "position", "aria-live": "polite" });
    this.source = h("pre", { class: "source" });
    this.tree = h("div", { class: "ast" });
    this.stage = h("div", { class: "stage" });
    const reading = [h("h4", {}, "Requête"), this.source, h("h4", {}, "Arbre de syntaxe (AST)"), this.tree];
    this.root.replaceChildren(
      title ? h("h3", {}, title) : "",
      this.strip,
      h("div", { class: "actions" }, this.previous, this.next, this.play, this.position),
      h("div", { class: "player-body" },
        this.compact
          ? h("details", { class: "reading" }, h("summary", {}, "Requête et arbre de syntaxe"), reading)
          : h("div", { class: "reading" }, reading),
        this.stage));
    this.go(0, false);
  }

  /** One step in the strip. The bar shows how many rows are left after it. */
  chip(step, i) {
    const most = Math.max(...this.steps.map((s) => s.output.total), 1);
    const height = step.output.total ? Math.max(6, 100 * Math.sqrt(step.output.total / most)) : 0;
    const label = { scan: "Lire", derived: "Lire", join: "Joindre", outer: "Joindre", product: "Produit",
      filter: "Filtrer", group: "Grouper", aggregate: "Calculer", having: "Filtrer", project: "Colonnes",
      distinct: "Doublons", sort: "Trier", limit: "Limiter", set: "Combiner", insert: "Ajouter",
      update: "Modifier", delete: "Supprimer" }[step.kind] || step.kind;
    return h("li", { class: step.depth ? "nested" : "" },
      h("button", { onclick: () => this.go(i), title: step.context ? `${step.context} : ${step.title}` : step.title },
        h("span", { class: "level" }, h("i", { style: { height: `${height}%` } })),
        h("span", { class: "rows" }, number(step.output.total)),
        h("b", {}, label), h("span", { class: "clause" }, step.clause)));
  }

  start() {
    if (this.index >= this.steps.length - 1) this.go(0);
    this.play.textContent = "Pause";
    this.timer = setInterval(() => {
      if (this.index >= this.steps.length - 1) this.stop();
      else this.go(this.index + 1, true, true);
    }, 3500);
  }

  stop() {
    clearInterval(this.timer);
    this.timer = null;
    if (this.play) this.play.textContent = "Lecture automatique";
  }

  go(index, notify = true, playing = false) {
    if (!this.steps || index < 0 || index >= this.steps.length) return;
    if (!playing) this.stop();
    this.index = index;
    const step = this.steps[index];
    [...this.strip.children].forEach((li, i) => {
      li.classList.toggle("done", i < index);
      li.firstChild.toggleAttribute("aria-current", i === index);
    });
    const chip = this.strip.children[index];
    this.strip.scrollTo({ left: chip.offsetLeft - this.strip.clientWidth / 2 });
    this.previous.disabled = index === 0;
    this.next.disabled = index === this.steps.length - 1;
    this.position.textContent = `Étape ${index + 1} sur ${this.steps.length}`;
    this.showSource(step);
    this.showTree(index);
    this.showStage(step);
    if (notify) this.onstep?.(index);
  }

  showSource(step) {
    const marked = new Uint8Array(this.sql.length);
    for (const [a, b] of step.spans) marked.fill(1, a, b);
    const parts = [];
    for (let i = 0; i < this.sql.length;) {
      let j = i;
      while (j < this.sql.length && marked[j] === marked[i]) j += 1;
      const text = this.sql.slice(i, j);
      parts.push(marked[i] ? h("mark", {}, text) : text);
      i = j;
    }
    this.source.replaceChildren(...parts);
  }

  showTree(index) {
    const active = new Set(this.steps[index].nodes);
    const done = new Set(this.steps.slice(0, index).flatMap((s) => s.nodes));
    const draw = (node, depth) => {
      const on = node.id && active.has(node.id);
      const before = node.id && done.has(node.id);
      const label = h("span", { class: `node${on ? " on" : before ? " done" : ""}` },
        h("b", {}, node.label), node.detail && node.detail !== node.label ? h("code", {}, node.detail) : "");
      if (!node.children.length) return h("li", {}, label);
      const children = h("ul", {}, node.children.map((c) => draw(c, depth + 1)));
      // Operands of a condition are folded: the condition itself is what runs.
      const leaf = !/^(Requête|SELECT|FROM|WHERE|GROUP BY|HAVING|ORDER BY|LIMIT|AND|OR|NOT|(NOT )?IN|EXISTS|Sous-requête|Table dérivée|UNION.*|INTERSECT|EXCEPT|.* JOIN|ANY|ALL|INSERT|UPDATE|DELETE)$/.test(node.label);
      return h("li", {}, h("details", { open: !leaf }, h("summary", {}, label), children));
    };
    this.tree.replaceChildren(h("ul", {}, draw(this.ast, 0)));
  }

  showStage(step) {
    const inputs = step.inputs.map((t, i) => tableView(t, {
      whyLabel: WHY[step.kind], side: "before", used: step.used,
      title: step.inputs.length === 2 ? `${i ? "À droite" : "À gauche"} : ${t.title}` : `Avant : ${t.title}`,
    }));
    const output = tableView(step.output, {
      whyLabel: WHY[step.kind === "group" ? "aggregate" : step.kind], side: "after", used: ["join", "outer", "sort"].includes(step.kind) ? step.used : [],
      title: step.inputs.length ? `Après : ${step.output.title}` : step.output.title,
    });
    const linked = step.output.rows.some((r) => r.src);
    this.stage.replaceChildren(
      h("div", { class: "explain" },
        step.context && h("p", { class: "context" }, step.context),
        h("h3", {}, h("span", { class: "symbol", "aria-hidden": "true" }, step.symbol), step.title),
        h("p", {}, rich(step.text)),
        step.notes.map((n) => h("p", { class: n.startsWith("Attention") || n.startsWith("Piège") ? "note warn" : "note" }, rich(n))),
        step.lesson && h("details", { class: "lesson" }, h("summary", {}, "À retenir"), h("p", {}, rich(step.lesson)))),
      h("div", { class: `tables n${step.inputs.length}` },
        inputs.length ? h("div", { class: "inputs" }, inputs) : "", output),
      linked ? h("p", { class: "tip" }, "Survolez ou touchez une ligne pour voir d'où elle vient et ce qu'elle devient.") : "");
    if (linked) this.linkRows(step, inputs, output);
    for (const figure of [...inputs, output]) showUsed(figure);
  }

  /** Pointing at a row highlights the rows it comes from, or the rows it produces. */
  linkRows(step, inputs, output) {
    const find = (figure, i) => figure.querySelector(`tr[data-i="${i}"]`);
    const links = step.output.rows.flatMap((r) => (r.src || []).map(([n, i]) => ({ n, i, out: r.i })));
    const all = [...inputs, output];
    const clear = () => all.forEach((f) => {
      f.classList.remove("tracing");
      f.querySelectorAll("tr.linked").forEach((r) => r.classList.remove("linked"));
    });
    const show = (related, origin) => {
      clear();
      if (!related.length) return;
      all.forEach((f) => f.classList.add("tracing"));
      origin.classList.add("linked");
      const scrolled = new Set();
      for (const [figure, i] of related) {
        const row = find(figure, i);
        if (!row) continue;
        row.classList.add("linked");
        if (!scrolled.has(figure) && !figure.contains(origin)) {
          scrolled.add(figure);
          const box = figure.querySelector(".scroll");
          const top = row.offsetTop;
          if (top < box.scrollTop + 60 || top > box.scrollTop + box.clientHeight - 30) box.scrollTop = top - box.clientHeight / 2;
        }
      }
    };
    all.forEach((figure, n) => {
      const isOutput = figure === output;
      const react = (event) => {
        const row = event.target.closest("tr[data-i]");
        if (!row) return clear();
        const i = Number(row.dataset.i);
        const related = isOutput
          ? links.filter((l) => l.out === i).map((l) => [inputs[l.n], l.i])
          : links.filter((l) => l.n === n && l.i === i).map((l) => [output, l.out]);
        show(related, row);
      };
      figure.addEventListener("mouseover", react);
      figure.addEventListener("click", react);
      figure.addEventListener("mouseleave", clear);
    });
  }
}

/** Scrolls a wide table sideways until the columns used by the step are visible. */
function showUsed(figure) {
  const box = figure.querySelector(".scroll");
  const cells = figure.querySelectorAll("thead tr:last-child th.used");
  if (!cells.length) return;
  const why = figure.querySelector("thead tr:last-child th.why")?.offsetWidth || 0;
  const last = cells[cells.length - 1];
  const end = last.offsetLeft + last.offsetWidth;
  if (end > box.clientWidth - why) {
    box.scrollLeft = Math.min(cells[0].offsetLeft - 20, end - box.clientWidth + why + 20);
  }
}
