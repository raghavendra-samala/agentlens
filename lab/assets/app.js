import {
  el,
  div,
  btn,
  link,
  money,
  ms,
  pct,
  num,
  date,
  pill,
  json,
  panel,
  table,
  select,
  notice,
  field,
  dialog,
  inspect,
} from "./ui.js";

const app = document.querySelector("#app");
const routes = {
  Overview: "▦",
  Traces: "≋",
  Sessions: "◷",
  Evaluations: "✓",
  Datasets: "▤",
  Experiments: "⇄",
  Alerts: "◇",
  Settings: "⚙",
  Quickstart: "?",
};
let account,
  project,
  route,
  content,
  epoch = 0,
  page = 1;
let filters = {
  days: "7",
  environment: "",
  model: "",
  status: "",
  q: "",
  sort: "start",
};
document.documentElement.dataset.theme =
  localStorage.getItem("theme") || "light";
const brand = () =>
  div(
    "brand",
    el("span", { class: "mark", "aria-hidden": "true" }, "⌁"),
    "AgentLens",
  );
const optionList = (arr) => arr.map((v) => [v, v]);
const path = (section, id = "") =>
  "#" + section + (id ? "/" + encodeURIComponent(id) : "");
const api = (name, options) =>
  request("/api/p/" + project.id + "/" + name, options);
async function request(url, data) {
  const options = { headers: { Accept: "application/json" } };
  if (data !== undefined)
    Object.assign(options, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken":
          document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] || "",
      },
      body: JSON.stringify(data),
    });
  const response = await fetch(url, options);
  const value = await response
    .json()
    .catch(() => ({ error: "Request failed (" + response.status + ")" }));
  if (!response.ok)
    throw Object.assign(new Error(value.error || "Request failed"), {
      status: response.status,
    });
  return value;
}
function loginPage(register = false) {
  const error = div("form-error");
  const form = el(
    "form",
    {
      onsubmit: async (e) => {
        e.preventDefault();
        const button = form.querySelector("button");
        button.disabled = true;
        try {
          await request(
            "/auth/" + (register ? "register" : "login"),
            Object.fromEntries(new FormData(form)),
          );
          await boot();
        } catch (err) {
          error.textContent = err.message;
        } finally {
          button.disabled = false;
        }
      },
    },
    brand(),
    el("h1", {}, register ? "Create a workspace" : "Sign in to your workspace"),
    field("username", "Username"),
    field("password", "Password", "", "password"),
    error,
    div(
      "actions",
      el(
        "button",
        { class: "primary" },
        register ? "Create account" : "Sign in",
      ),
      btn(register ? "Back to sign in" : "Register", () =>
        loginPage(!register),
      ),
    ),
  );
  app.replaceChildren(div("login", form));
}
async function boot() {
  try {
    account = await request("/api/projects");
    project =
      account.projects.find(
        (p) => p.id === Number(localStorage.getItem("project")),
      ) || account.projects[0];
    await render();
  } catch (err) {
    if (err.status === 401) loginPage();
    else
      app.replaceChildren(
        panel("Workspace unavailable", err.message, btn("Retry", boot)),
      );
  }
}
function shell(section) {
  const side = el("aside", { class: "side" }, brand());
  for (const [i, [name, icon]] of Object.entries(routes).entries()) {
    const group = { 0: "Observe", 3: "Evaluate", 6: "Workspace" }[i];
    if (group) side.append(div("group", group));
    side.append(
      el(
        "a",
        {
          class: "nav " + (section === name ? "active" : ""),
          href: path(name),
          "aria-current": section === name ? "page" : undefined,
        },
        el("span", { class: "glyph", "aria-hidden": "true" }, icon),
        name,
      ),
    );
  }
  side.append(
    div(
      "account",
      div("", account.user),
      btn("Sign out", async () => {
        try {
          await request("/auth/logout", {});
          account = null;
          loginPage();
        } catch (e) {
          notice(e.message);
        }
      }),
    ),
  );
  const projectSelect = select(
    "Project",
    account.projects.map((x) => [x.id, x.name]),
    project.id,
    (id) => {
      localStorage.setItem("project", id);
      project = account.projects.find((p) => p.id === Number(id));
      filters = {
        days: "7",
        environment: "",
        model: "",
        status: "",
        q: "",
        sort: "start",
      };
      page = 1;
      if (location.hash === "#Overview") render();
      else location.hash = path("Overview");
    },
  );
  content = el("main", { class: "content", id: "main" });
  const header = el(
    "header",
    { class: "top" },
    div(
      "",
      btn("Menu", () => side.classList.toggle("open"), "rail"),
      div("muted", project.workspace__name),
      " / ",
      projectSelect,
    ),
    div(
      "",
      btn("Theme", () => {
        const mode =
          document.documentElement.dataset.theme === "light" ? "dark" : "light";
        document.documentElement.dataset.theme = mode;
        localStorage.setItem("theme", mode);
      }),
      btn("Refresh", render),
    ),
  );
  app.replaceChildren(div("layout", side, div("main", header, content)));
}
function head(title, description, ...controls) {
  return div(
    "",
    div("titlebar", el("h1", {}, title), div("actions", ...controls)),
    el("p", { class: "subtitle" }, description),
  );
}
const query = () => new URLSearchParams(filters).toString();
function change(k, v) {
  filters[k] = v;
  page = 1;
  render();
}
function filterBar(data, extended = false) {
  const items = [
    select(
      "Time range",
      [
        [1, "Last 24 hours"],
        [7, "Last 7 days"],
        [30, "Last 30 days"],
        [365, "Last year"],
      ],
      filters.days,
      (v) => change("days", v),
    ),
    select(
      "Environment",
      [["", "All environments"], ...optionList(data.environments)],
      filters.environment,
      (v) => change("environment", v),
    ),
    select(
      "Model",
      [["", "All models"], ...optionList(data.model_choices)],
      filters.model,
      (v) => change("model", v),
    ),
  ];
  if (extended) {
    const search = el("input", {
      type: "search",
      value: filters.q,
      placeholder: "Search name or trace ID",
      "aria-label": "Search traces",
    });
    items.push(
      select(
        "Status",
        [
          ["", "All statuses"],
          ["ok", "Success"],
          ["error", "Error"],
        ],
        filters.status,
        (v) => change("status", v),
      ),
      select(
        "Sort by",
        [
          ["start", "Newest first"],
          ["duration", "Longest first"],
          ["cost", "Highest cost"],
        ],
        filters.sort,
        (v) => change("sort", v),
      ),
      el(
        "form",
        {
          onsubmit: (e) => {
            e.preventDefault();
            change("q", search.value);
          },
        },
        search,
      ),
    );
  }
  return div("filters", items);
}
function traceTable(rows) {
  return table(
    [
      "Execution",
      "Environment",
      "Status",
      "Duration",
      "Spans",
      "Est. cost",
      "Started",
    ],
    rows.map((r) => [
      link(r.name, path("Traces", r.uid)),
      r.environment,
      pill(r.status),
      ms(r.duration),
      num(r.span_count),
      money(r.cost),
      date(r.start),
    ]),
  );
}
const metric = (label, value, sub) =>
  div("card", div("metric", label), div("value", value), el("small", {}, sub));
function chart(data) {
  const body = div("");
  const format = { count: num, errors: num, p95: ms, cost: money };
  const draw = (k) => {
    const rows = data.trend,
      max = Math.max(...rows.map((r) => r[k] || 0), Number.EPSILON);
    body.replaceChildren(
      rows.length
        ? div(
            "",
            div(
              "chart",
              rows.map((r) => {
                const label = r.day + " · " + format[k](r[k]);
                return div(
                  "barcol",
                  el(
                    "small",
                    { class: "chart-label" },
                    rows.length < 12 ? format[k](r[k]) : "",
                  ),
                  el("button", {
                    class: "bar",
                    title: label,
                    "aria-label": label,
                    style: {
                      height: Math.max(1, (85 * (r[k] || 0)) / max) + "%",
                    },
                    onclick: () => notice(label),
                  }),
                );
              }),
            ),
            div(
              "axis",
              rows.map((r, i) =>
                el(
                  "span",
                  {},
                  rows.length < 10 || i % 5 === 0 ? r.day.slice(5) : "",
                ),
              ),
            ),
          )
        : div("empty", "No executions in this period."),
    );
  };
  draw("count");
  return el(
    "section",
    { class: "panel" },
    div(
      "barhead",
      el("h2", {}, "Execution trends"),
      select(
        "Trend metric",
        [
          ["count", "Volume"],
          ["errors", "Errors"],
          ["p95", "P95 latency"],
          ["cost", "Est. cost"],
        ],
        "count",
        draw,
      ),
    ),
    body,
  );
}
async function overview() {
  const d = await api("overview?" + query());
  return [
    head("Overview", "Execution health, latency and inference spend."),
    filterBar(d),
    div(
      "cards",
      metric("Total executions", num(d.count), num(d.spans) + " spans"),
      metric(
        "Success rate",
        pct(d.error_rate === null ? null : 100 - d.error_rate),
        num(d.errors) + " failed executions",
      ),
      metric("P95 latency", ms(d.p95), "Median " + ms(d.p50)),
      metric(
        "Estimated cost",
        money(d.cost),
        num(d.sessions) + " active sessions",
      ),
    ),
    div(
      "split",
      chart(d),
      panel(
        "Model usage",
        d.models.length
          ? d.models.map((m) =>
              div(
                "model-row",
                div(
                  "barhead",
                  el("span", {}, m.model || "Unspecified"),
                  el("strong", {}, num(m.n)),
                ),
                div("track", div("fill", [])),
              ),
            )
          : div("empty", "No model spans."),
      ),
    ),
    panel("Recent executions", traceTable(d.recent)),
    div(
      "split",
      panel(
        "Usage and latency",
        table(
          ["Metric", "Value"],
          [
            ["Input tokens", num(d.input_tokens)],
            ["Output tokens", num(d.output_tokens)],
            ["Average latency", ms(d.avg)],
            ["P99 latency", ms(d.p99)],
            ["Error rate", pct(d.error_rate)],
          ],
        ),
      ),
      panel(
        "Failing operations",
        table(
          ["Operation", "Errors"],
          d.failures.map((x) => [x.name, x.n]),
        ),
      ),
    ),
  ].map((node) => {
    node
      .querySelectorAll(".fill")
      .forEach(
        (bar, i) =>
          (bar.style.width = (100 * d.models[i].n) / d.models[0].n + "%"),
      );
    return node;
  });
}
async function traceList(session = "") {
  const params =
    query() +
    "&page=" +
    page +
    (session ? "&session=" + encodeURIComponent(session) : "");
  const [data, choices] = await Promise.all([
    api("traces?" + params),
    api("overview?" + query()),
  ]);
  const prev = btn("Previous", () => {
      page--;
      render();
    }),
    next = btn("Next", () => {
      page++;
      render();
    });
  prev.disabled = data.page <= 1;
  next.disabled = data.page >= data.pages;
  return [
    head(
      session || "Trace explorer",
      session
        ? "Session timeline · most recent executions first"
        : "Search executions and inspect their span relationships.",
    ),
    filterBar(choices, true),
    panel(
      num(data.total) + " executions",
      traceTable(data.rows),
      session
        ? div(
            "stack",
            data.rows.map((row) =>
              el(
                "details",
                {},
                el("summary", {}, row.name + " · " + date(row.start)),
                json(row.turn_details),
              ),
            ),
          )
        : null,
      div("pager", prev, "Page " + data.page + " of " + data.pages, next),
    ),
  ];
}
async function traceDetail(uid) {
  const d = await api("traces/" + encodeURIComponent(uid));
  const times = [d, ...d.spans],
    start = Math.min(...times.map((x) => Date.parse(x.start))),
    end = Math.max(...times.map((x) => Date.parse(x.end)));
  const width = Math.max(1, end - start),
    groups = new Map(),
    ids = new Set(d.spans.map((s) => s.uid));
  for (const span of d.spans) {
    const p = ids.has(span.parent) ? span.parent : "";
    if (!groups.has(p)) groups.set(p, []);
    groups.get(p).push(span);
  }
  const stack = (groups.get("") || []).map((s) => [s, 0]).reverse(),
    rows = [];
  while (stack.length) {
    const [s, l] = stack.pop(),
      duration = Date.parse(s.end) - Date.parse(s.start);
    rows.push(
      div(
        "water",
        el(
          "button",
          {
            style: { paddingLeft: Math.min(l, 5) * 12 + 4 + "px" },
            onclick: () => inspect(s.name, json(s)),
          },
          s.name + (s.status === "error" ? " · error" : ""),
        ),
        div(
          "lane",
          el("span", {
            class: "segment " + s.status,
            style: {
              left: (100 * (Date.parse(s.start) - start)) / width + "%",
              width: (100 * duration) / width + "%",
            },
          }),
        ),
        ms(duration),
      ),
    );
    const children = groups.get(s.uid) || [];
    for (let i = children.length - 1; i >= 0; i--)
      stack.push([children[i], l + 1]);
  }
  return [
    link("← All traces", path("Traces")),
    head(
      d.name,
      d.uid,
      btn("Export JSON", () => download(d, d.uid + ".json")),
    ),
    div(
      "cards",
      metric("Status", pill(d.status), d.environment),
      metric("Elapsed time", ms(d.duration), "Wall clock"),
      metric("Span count", num(d.span_count), "Recorded operations"),
      metric("Estimated cost", money(d.cost), "USD"),
    ),
    panel(
      "Execution waterfall",
      div(
        "muted",
        "Select an operation to inspect its payload and attributes.",
      ),
      rows,
    ),
    panel(
      "Trace details",
      d.session ? link(d.session, path("Sessions", d.session)) : null,
      json(
        Object.fromEntries(Object.entries(d).filter(([k]) => k !== "spans")),
      ),
    ),
  ];
}
function download(value, name) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  const a = el("a", { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function sessions() {
  const list = await api("sessions?" + query());
  return [
    head("Sessions", "Follow multi-turn executions across a conversation."),
    panel(
      "Conversation timelines",
      table(
        [
          "Session",
          "Executions",
          "Errors",
          "Average latency",
          "Est. cost",
          "Latest",
        ],
        list.map((x) => [
          link(x.session, path("Sessions", x.session)),
          x.count,
          x.errors,
          ms(x.avg),
          money(x.cost),
          date(x.latest),
        ]),
      ),
    ),
  ];
}
const sample = JSON.stringify(
  [
    {
      id: "case-1",
      input: "Refund request",
      expected: "billing",
      outputs: { baseline: "billing", candidate: "returns" },
    },
  ],
  null,
  2,
);
function datasetForm(ds, cases) {
  const fields = ds ? [] : [field("name", "Dataset name")];
  dialog(
    ds ? "Create dataset revision" : "Create dataset",
    [
      ...fields,
      field(
        "format",
        "Import format",
        "json",
        "select",
        optionList(["json", "csv"]),
      ),
      field(
        "cases",
        "Test cases",
        cases ? JSON.stringify(cases, null, 2) : sample,
        "textarea",
      ),
    ],
    async (values) => {
      await api("datasets", { ...values, id: ds?.id });
      await render();
      notice("Revision saved");
    },
    "Save revision",
  );
}
async function datasets() {
  const list = await api("datasets");
  return [
    head(
      "Datasets",
      "Immutable revisions of test cases and recorded target outputs.",
      btn("Create dataset", () => datasetForm(), "primary"),
    ),
    ...list.map((ds) =>
      panel(
        ds.name,
        table(
          ["Revision", "Cases", "Created", "Actions"],
          ds.versions.map((v) => [
            v.id,
            v.count,
            date(v.created),
            div(
              "actions",
              link(
                "Export JSON",
                "/api/p/" + project.id + "/revisions/" + v.id,
              ),
              btn("Edit as new revision", async () => {
                try {
                  datasetForm(ds, await api("revisions/" + v.id));
                } catch (err) {
                  notice(err.message);
                }
              }),
            ),
          ]),
        ),
      ),
    ),
    !list.length
      ? panel(
          "Dataset library",
          div("empty", "Create a dataset to start evaluating responses."),
        )
      : null,
  ];
}
async function evaluations() {
  const [data, sets] = await Promise.all([api("runs"), api("datasets")]);
  const versions = sets.flatMap((d) =>
    d.versions.map((v) => [v.id, d.name + " · revision " + v.id]),
  );
  const launch = () =>
    dialog(
      "Queue evaluation",
      [
        field(
          "revision",
          "Dataset revision",
          versions[0]?.[0],
          "select",
          versions,
        ),
        field("target", "Recorded target", "candidate"),
        field("prompt", "Prompt version", "v1"),
        field(
          "evaluator",
          "Evaluator",
          "normalized",
          "select",
          optionList(data.evaluators),
        ),
      ],
      async (v) => {
        await api("runs", v);
        await render();
      },
      "Queue run",
    );
  return [
    head(
      "Evaluations",
      "Score recorded responses against a dataset revision.",
      btn(
        "Queue evaluation",
        () => (versions.length ? launch() : notice("Create a dataset first")),
        "primary",
      ),
    ),
    panel(
      "Evaluation runs",
      table(
        ["Run", "Dataset", "Target", "Evaluator", "Status", "Score", "Actions"],
        data.runs.map((r) => [
          r.id,
          r.revision__dataset__name,
          r.target,
          r.evaluator,
          pill(r.status),
          pct(r.score == null ? null : r.score * 100),
          div(
            "actions",
            btn("Inspect", async () => {
              try {
                inspect("Run " + r.id, json(await api("runs/" + r.id)));
              } catch (err) {
                notice(err.message);
              }
            }),
            ["running", "queued"].includes(r.status)
              ? btn("Cancel", () =>
                  mutate("runs", { action: "cancel", id: r.id }),
                )
              : btn("Review", () =>
                  dialog(
                    "Human review",
                    [
                      field("score", "Score (0–1)", "1", "number"),
                      field("note", "Reviewer note"),
                    ],
                    async (v) => {
                      await api("runs", { action: "review", id: r.id, ...v });
                      notice("Review saved");
                    },
                  ),
                ),
          ),
        ]),
      ),
    ),
  ];
}
async function experiments() {
  const data = await api("runs");
  const runs = data.runs.filter((r) => r.status === "complete");
  const options = runs.map((r) => [
    r.id,
    "#" + r.id + " · " + r.target + " · " + r.prompt,
  ]);
  const result = div(
    "empty",
    "Select completed runs from the same dataset revision.",
  );
  const form = el(
    "form",
    {
      onsubmit: async (e) => {
        e.preventDefault();
        const v = Object.fromEntries(new FormData(e.target));
        try {
          const d = await api(
            "runs/" + v.candidate + "?baseline=" + v.baseline,
          );
          result.replaceChildren(
            div(
              "cards",
              metric(
                "Score change",
                pct(100 * d.score_delta),
                "Percentage points",
              ),
              metric(
                "Scoring latency change",
                ms(d.latency_delta_ms),
                "Worker time",
              ),
              metric(
                "Target cost change",
                money(d.estimated_target_cost_delta),
                "Recorded estimate",
              ),
              metric(
                "Target latency change",
                ms(d.target_delta.latency_ms),
                "Mean per case",
              ),
            ),
            table(
              ["Case", "Baseline", "Candidate", "Change"],
              d.comparison.map((x) => [
                x.id,
                pct(100 * x.baseline),
                pct(100 * x.candidate),
                x.new_failure
                  ? "New failure"
                  : x.delta > 0
                    ? "Improved"
                    : x.delta < 0
                      ? "Regressed"
                      : "Unchanged",
              ]),
            ),
          );
        } catch (err) {
          result.textContent = err.message;
        }
      },
    },
    field(
      "baseline",
      "Baseline run",
      options[1]?.[0] || options[0]?.[0],
      "select",
      options,
    ),
    field("candidate", "Candidate run", options[0]?.[0], "select", options),
    el("button", { class: "primary" }, "Compare runs"),
  );
  return [
    head("Experiments", "Compare prompts and inspect case-level regressions."),
    panel(
      "Baseline comparison",
      runs.length >= 2
        ? form
        : div("empty", "Complete two evaluation runs to compare them."),
      result,
    ),
  ];
}
async function mutate(name, data) {
  try {
    await api(name, data);
    await render();
  } catch (err) {
    notice(err.message);
  }
}
async function alerts() {
  const d = await api("alerts");
  return [
    head(
      "Alerts",
      "Inspect threshold crossings and acknowledge incidents.",
      btn(
        "Create rule",
        () =>
          dialog(
            "Create alert rule",
            [
              field(
                "metric",
                "Metric",
                "error_rate",
                "select",
                optionList(["error_rate", "p95", "cost", "score_drop"]),
              ),
              field("threshold", "Threshold", "5", "number"),
              field("minutes", "Window and cooldown (minutes)", "60", "number"),
            ],
            async (v) => {
              await api("alerts", v);
              await render();
            },
          ),
        "primary",
      ),
    ),
    panel(
      "Alert history",
      table(
        ["Metric", "Observed", "Fired", "State"],
        d.events.map((a) => [
          a.rule__metric,
          Number(a.value).toFixed(2),
          date(a.created),
          a.acknowledged
            ? "Acknowledged"
            : btn("Acknowledge", () =>
                mutate("alerts", { action: "ack", id: a.id }),
              ),
        ]),
      ),
    ),
    panel(
      "Rules",
      table(
        ["Metric", "Threshold", "Window", "State", "Action"],
        d.rules.map((r) => [
          r.metric,
          r.threshold,
          r.minutes + " min",
          r.enabled ? "Enabled" : "Disabled",
          btn(r.enabled ? "Disable" : "Enable", () =>
            mutate("alerts", {
              action: "toggle",
              id: r.id,
              enabled: !r.enabled,
            }),
          ),
        ]),
      ),
    ),
  ];
}
async function settings() {
  const d = await api("settings");
  return [
    head("Settings", "Manage project access and ingestion credentials."),
    panel(
      "Workspace and project",
      div(
        "actions",
        btn("Create workspace", () =>
          dialog(
            "Create workspace",
            [field("name", "Workspace name")],
            async (v) => {
              await request("/api/projects", v);
              await boot();
            },
          ),
        ),
        btn("Create project", () =>
          dialog(
            "Create project",
            [field("name", "Project name")],
            async (v) => {
              const p = await request("/api/projects", {
                ...v,
                workspace_id: project.workspace_id,
              });
              localStorage.setItem("project", p.id);
              await boot();
            },
          ),
        ),
        btn("Rename project", () =>
          dialog(
            "Rename project",
            [field("name", "Project name", project.name)],
            async (v) => {
              await api("settings", { ...v, action: "rename" });
              await boot();
            },
          ),
        ),
        btn("Set workspace role", () =>
          dialog(
            "Set workspace role",
            [
              field("username", "Existing username"),
              field(
                "role",
                "Role",
                "viewer",
                "select",
                optionList(["viewer", "editor"]),
              ),
            ],
            async (v) => {
              await api("settings", { ...v, action: "member" });
              notice("Membership saved");
            },
          ),
        ),
      ),
    ),
    panel(
      "Project API keys",
      btn(
        "Generate API key",
        async () => {
          try {
            const d = await api("settings", { action: "issue" });
            await render();
            inspect("Copy this key now", el("pre", {}, d.secret));
          } catch (err) {
            notice(err.message);
          }
        },
        "primary",
      ),
      table(
        ["Prefix", "Status", "Action"],
        d.keys.map((k) => [
          k.prefix,
          k.revoked ? "Revoked" : "Active",
          k.revoked
            ? "—"
            : btn("Revoke", () =>
                mutate("settings", { action: "revoke", id: k.id }),
              ),
        ]),
      ),
    ),
  ];
}
function quickstart() {
  return [
    head("Quickstart", "Send a Python execution to this project."),
    panel(
      "1. Install the SDK",
      el("pre", {}, "python -m pip install ./packages/python-sdk"),
    ),
    panel(
      "2. Create a project key",
      link("Open project settings", path("Settings")),
      el("p", {}, "Set AGENTLENS_API_KEY in your terminal environment."),
    ),
    panel(
      "3. Run a deterministic workflow",
      el("pre", {}, "python examples/workflows.py research"),
    ),
    panel(
      "4. Inspect your execution",
      link("Open the trace explorer", path("Traces")),
    ),
  ];
}
async function render() {
  if (!account) return;
  const seq = ++epoch;
  let [section = "Overview", id] = location.hash.slice(1).split("/");
  if (!Object.hasOwn(routes, section)) section = "Overview";
  if (id) id = decodeURIComponent(id);
  if (route !== section) {
    page = 1;
    filters.status = "";
    filters.q = "";
  }
  route = section;
  shell(section);
  content.append(div("empty", "Loading " + section.toLowerCase() + "…"));
  try {
    const pages = {
      Overview: overview,
      Traces: () => (id ? traceDetail(id) : traceList()),
      Sessions: () => (id ? traceList(id) : sessions()),
      Evaluations: evaluations,
      Datasets: datasets,
      Experiments: experiments,
      Alerts: alerts,
      Settings: settings,
      Quickstart: quickstart,
    };
    const nodes = await pages[section]();
    if (seq === epoch) content.replaceChildren(...nodes.filter(Boolean));
  } catch (err) {
    if (seq !== epoch) return;
    if (err.status === 401) loginPage();
    else
      content.replaceChildren(
        panel(
          "Unable to load " + section,
          el("p", {}, err.message),
          btn("Retry", render),
        ),
      );
  }
}
window.addEventListener("hashchange", render);
boot();
