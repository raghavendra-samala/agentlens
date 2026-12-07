export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key === "style") Object.assign(node.style, value);
    else if (value !== undefined && value !== false)
      node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((x) => x !== null && x !== undefined));
  return node;
}
export const div = (cls, ...kids) => el("div", { class: cls }, ...kids);
export const btn = (name, fn, cls = "") =>
  el("button", { type: "button", class: cls, onclick: fn }, name);
export const link = (label, href) => el("a", { href }, label);
export const money = (x) =>
  x == null ? "Unknown" : "$" + Number(x).toFixed(4);
export const ms = (x) =>
  x == null
    ? "Unknown"
    : x >= 1000
      ? (x / 1000).toFixed(2) + " s"
      : Math.round(x) + " ms";
export const pct = (x) => (x == null ? "Unknown" : Number(x).toFixed(1) + "%");
export const num = (x) => (x == null ? "Unknown" : Number(x).toLocaleString());
export const date = (x) =>
  new Date(x).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
export const pill = (x) =>
  el(
    "span",
    {
      class:
        "pill " +
        (x === "ok" || x === "complete"
          ? "good"
          : x === "error" || x === "failed"
            ? "bad"
            : ""),
    },
    x,
  );
export const json = (x) => el("pre", {}, JSON.stringify(x, null, 2));
export const panel = (title, ...kids) =>
  el("section", { class: "panel" }, el("h2", {}, title), ...kids);
export function table(headers, rows, empty = "No records in this view.") {
  if (!rows.length) return div("empty", empty);
  return div(
    "table-wrap",
    el(
      "table",
      {},
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          headers.map((x) => el("th", {}, x)),
        ),
      ),
      el(
        "tbody",
        {},
        rows.map((row) =>
          el(
            "tr",
            {},
            row.map((v) => el("td", {}, v)),
          ),
        ),
      ),
    ),
  );
}
export function select(label, choices, value, onchange) {
  const node = el(
    "select",
    { "aria-label": label, onchange: (e) => onchange(e.target.value) },
    choices.map(([v, n]) => el("option", { value: v }, n)),
  );
  node.value = String(value);
  return node;
}
let noticeTimer;
export function notice(text) {
  const n = document.getElementById("notice");
  n.textContent = text;
  n.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => {
    n.hidden = true;
  }, 3500);
}
export function field(name, label, value = "", type = "text", choices = []) {
  let input;
  if (type === "select") input = select(label, choices, value, () => {});
  else if (type === "textarea") {
    input = el("textarea", { rows: 7, required: true });
    input.value = value;
  } else
    input = el("input", {
      type,
      value,
      required: true,
      step: type === "number" ? "any" : undefined,
    });
  input.name = name;
  return el("label", {}, label, input);
}
export function dialog(title, fields, submit, action = "Save") {
  const error = div("form-error");
  error.setAttribute("role", "alert");
  const ok = el("button", { class: "primary" }, action);
  const box = el(
    "dialog",
    {},
    el(
      "form",
      {
        onsubmit: async (e) => {
          e.preventDefault();
          ok.disabled = true;
          try {
            await submit(Object.fromEntries(new FormData(e.target)));
            box.close();
          } catch (err) {
            error.textContent = err.message;
          } finally {
            ok.disabled = false;
          }
        },
      },
      el("h2", {}, title),
      fields,
      error,
      div(
        "actions",
        btn("Cancel", () => box.close()),
        ok,
      ),
    ),
  );
  document.body.append(box);
  box.addEventListener("close", () => box.remove());
  box.showModal();
}
export function inspect(title, content) {
  const box = el(
    "dialog",
    {},
    el("h2", {}, title),
    content,
    btn("Close", () => box.close()),
  );
  document.body.append(box);
  box.addEventListener("close", () => box.remove());
  box.showModal();
}
