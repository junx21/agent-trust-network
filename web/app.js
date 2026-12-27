// Draws what the server reports and sends the human's orders back. It decides nothing itself.

const $ = (selector) => document.querySelector(selector);
const SVG = "http://www.w3.org/2000/svg";
const PROVEN = 30; // same as in atn/trust.py
const VAN_COLOURS = { "Van 1": "var(--van-1)", "Van 2": "var(--van-2)", "Van 3": "var(--van-3)" };
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

let city;
let state;
let log = [];
let selected = null;
let drawnRoutes = "";
const nodes = new Map();

// Small helpers ------------------------------------------------------------

function svg(tag, attributes = {}, ...children) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  element.append(...children);
  return element;
}

function html(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  element.append(...children);
  return element;
}

async function order(path) {
  const response = await fetch(`/api/${path}`, { method: "POST" });
  if (!response.ok) say((await response.json()).detail, "warning");
  await refresh();
}

function say(text, tone = "") {
  if ($("#status").textContent === text) return;
  $("#status").textContent = text;
  $("#status").className = tone;
}

// Map ----------------------------------------------------------------------

function drawLand() {
  const [x, y] = city.depot;
  $("#map").append(
    svg("path", { class: "flood", d: "M100 22C90 24 82 27 72 31C58 34 50 37 43 41C34 46 33 54 38 64H100Z" }),
    svg("path", { class: "river", d: "M100 2C93 8 94 16 92 24C90 32 95 38 90 46C87 52 82 55 80 64H87C89 57 95 53 97 47C100 40 96 33 98 26C99 21 100 18 100 16Z" }),
    svg("g", { id: "route-lines" }),
    svg("g", { class: "depot place", transform: `translate(${x} ${y})` },
      svg("rect", { x: -1.8, y: -1.8, width: 3.6, height: 3.6, rx: .4 }),
      svg("text", { x: -1.8, y: -3 }, "Relief depot")),
    svg("g", { id: "places" }),
    svg("g", { id: "vans" }),
  );
}

function drawPlaces() {
  const requests = new Map(state.mission.requests.map((one) => [one.place, one]));
  $("#places").replaceChildren(...Object.entries(city.places).map(([name, [x, y]]) => {
    const request = requests.get(name);
    const radius = request ? 1.7 + Math.sqrt(request.people) * .32 : .9;
    const place = svg("g", { class: `place ${request?.urgency ?? ""}`, transform: `translate(${x} ${y})` },
      svg("title", {}, request
        ? `${name}: ${request.people} people need ${request.needs.join(" and ")} (${request.urgency})`
        : name),
      svg("circle", { r: radius }),
      svg("text", { y: radius + 2.4, "text-anchor": "middle" }, name));
    if (request) place.append(svg("text", { class: "count", y: .75 }, request.people));
    return place;
  }));
}

function drawRoutes() {
  const key = state.run_id + JSON.stringify(state.mission.routes);
  if (key === drawnRoutes) return;
  drawnRoutes = key;
  const lines = [], vans = [], list = [];
  for (const route of state.mission.routes) {
    const points = [city.depot, ...route.stops.map((stop) => city.places[stop])];
    const line = svg("path", { class: "route", d: `M${points.map((point) => point.join(" ")).join("L")}` });
    line.style.stroke = VAN_COLOURS[route.van];
    const box = svg("rect", { x: -1.9, y: -1.5, width: 3.8, height: 3, rx: .5 });
    box.style.fill = VAN_COLOURS[route.van];
    const van = svg("g", { class: "van" }, box, svg("text", { y: .85 }, route.van.split(" ")[1]));
    lines.push(line);
    vans.push(van);
    drive(van, line, key);
    const name = html("b", {}, route.van);
    name.style.background = VAN_COLOURS[route.van];
    const stops = route.stops.map((stop, index) => `${stop} in ${Math.round(route.minutes[index])} min`);
    list.push(html("li", {}, name, html("span", {}, stops.join(", "))));
  }
  $("#route-lines").replaceChildren(...lines);
  $("#vans").replaceChildren(...vans);
  $("#routes").replaceChildren(...list);
}

function drive(van, line, key) {
  const seconds = calm ? 0 : 9;
  const start = performance.now();
  const step = (now) => {
    if (key !== drawnRoutes) return;
    const done = seconds ? Math.min((now - start) / 1000 / seconds, 1) : 1;
    const { x, y } = line.getPointAtLength(line.getTotalLength() * done);
    van.setAttribute("transform", `translate(${x} ${y - 2.6})`);
    if (done < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// Network ------------------------------------------------------------------

const RING = 31;

function drawRing() {
  $("#network").append(
    svg("circle", { class: "ring", r: RING }),
    svg("text", { class: "ring-name", y: -RING - 2 }, "Trusted with missions"),
    svg("g", { id: "links" }),
    svg("g", { id: "agents" }),
  );
}

// More reputation means closer to the centre. Expelled agents end up on the edge.
function distance(agent) {
  if (agent.status === "expelled") return 45;
  if (agent.reputation < PROVEN) return 43 - (agent.reputation / PROVEN) * 6;
  return 26 - ((agent.reputation - PROVEN) / (100 - PROVEN)) * 12;
}

function position(agent, index) {
  // The five vouched agents share the circle; later ones go in the gaps between them.
  let angle = index < 5 ? -90 + index * 72 : 90 + (index - 5) * 72;
  if (isFan(agent)) angle = 186 + (index - 7) * 12;
  const radius = distance(agent);
  return [radius * Math.cos((angle * Math.PI) / 180), radius * Math.sin((angle * Math.PI) / 180)];
}

const isFan = (agent) => agent.name.startsWith("Fan ");

function createNode(agent) {
  const size = isFan(agent) ? 1.8 : 5;
  const human = agent.skills.length === 0;
  const shape = (extra) => human
    ? svg("rect", { x: -size, y: -size, width: size * 2, height: size * 2, rx: 1.2, ...extra })
    : svg("circle", { r: size, ...extra });
  const clip = `level-${agent.id}`;
  const node = svg("g", { class: "agent", tabindex: 0, role: "button" },
    svg("title"),
    svg("clipPath", { id: clip }, shape({})),
    shape({ class: "glass" }),
    svg("g", { "clip-path": `url(#${clip})` },
      svg("rect", { class: "level", x: -size, y: size, width: size * 2, height: size * 2 })),
    shape({ class: "rim" }));
  if (!isFan(agent)) {
    node.append(svg("text", { class: "number", y: 1.4 }), svg("text", { class: "label", y: size + 3.4 }, agent.name));
  }
  const choose = () => { selected = agent.id; drawNetwork(); drawDetails(); };
  node.addEventListener("click", choose);
  node.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); }
  });
  node.dataset.size = size;
  $("#agents").append(node);
  return node;
}

function drawNetwork() {
  const places = new Map();
  state.agents.forEach((agent, index) => {
    if (!nodes.has(agent.id)) nodes.set(agent.id, createNode(agent));
    const node = nodes.get(agent.id);
    const [x, y] = position(agent, index);
    const size = Number(node.dataset.size);
    places.set(agent.id, [x, y]);
    node.style.transform = `translate(${x}px, ${y}px)`;
    node.setAttribute("class", ["agent", agent.status, agent.caught && "caught", agent.id === selected && "selected"].filter(Boolean).join(" "));
    node.querySelector(".level").style.y = `${size - (agent.reputation / 100) * size * 2}px`;
    node.querySelector("title").textContent = `${agent.name}, reputation ${Math.round(agent.reputation)}, ${agent.status}`;
    const number = node.querySelector(".number");
    if (number) number.textContent = Math.round(agent.reputation);
  });
  $("#links").replaceChildren(...state.contracts.map((contract) => {
    const [x1, y1] = places.get(contract.client), [x2, y2] = places.get(contract.worker);
    return svg("line", { class: `link ${contract.status}`, x1, y1, x2, y2 });
  }));
}

// Log and details ------------------------------------------------------------

function drawLog(fresh) {
  for (const entry of fresh) {
    const item = html("li", { class: entry.level },
      html("span", { class: "who" }, `${entry.actor} `), html("span", { class: "what" }, entry.text));
    if (entry.why) item.append(html("div", { class: "why" }, entry.why));
    $("#log").prepend(item);
  }
  $("#integrity").textContent = state.log_intact
    ? `${log.length} entries, chained so that nobody can edit them unnoticed.`
    : "Warning: somebody changed this log.";
}

function drawDetails() {
  const agent = state.agents.find((one) => one.id === selected);
  const panel = $("#details");
  const key = JSON.stringify([selected, agent, state.report]);
  if (panel.dataset.key === key) return;
  panel.dataset.key = key;
  panel.hidden = !agent && !state.report;
  if (agent) panel.replaceChildren(profile(agent));
  else if (state.report) panel.replaceChildren(report(state.report));
}

function profile(agent) {
  const facts = html("dl");
  const rows = {
    Owner: agent.owner,
    "Can do": agent.skills.map((one) => one.replaceAll("_", " ")).join(", ") || "Hires agents for the human team",
    "Allowed to": agent.permissions.join(", ") || "Nothing sensitive",
    Status: agent.status,
  };
  for (const [name, value] of Object.entries(rows)) facts.append(html("dt", {}, name), html("dd", {}, value));

  const changes = html("ul");
  for (const one of agent.history.slice(-5).reverse()) {
    const sign = one.change > 0 ? "+" : "";
    changes.append(html("li", {}, `${one.score.toFixed(0)} (${sign}${one.change.toFixed(1)}) ${one.reason}`));
  }

  const buttons = html("div", { class: "buttons" });
  if (agent.status !== "expelled") {
    const action = agent.status === "paused" ? "resume" : "pause";
    const button = html("button", { class: "primary" }, `${action === "pause" ? "Pause" : "Resume"} ${agent.name}`);
    button.addEventListener("click", () => order(`agents/${agent.id}/${action}`));
    buttons.append(button);
  }
  const close = html("button", {}, state.report ? "Back to the report" : "Close");
  close.addEventListener("click", () => { selected = null; drawNetwork(); drawDetails(); });
  buttons.append(close);

  return html("div", { class: "profile" },
    html("div", {}, html("h3", {}, agent.name), html("p", {}, agent.description), facts),
    html("div", {}, html("h3", {}, "Reputation"), changes),
    buttons);
}

function report(result) {
  const title = html("h3", { class: result.survived ? "" : "lost" }, `${result.attack}: `,
    html("span", {}, result.survived ? "the network survived" : "the attack got through"));
  const attempts = html("ol");
  for (const one of result.attempts) {
    attempts.append(html("li", {}, one.tried, html("div", { class: "answer" }, one.response)));
  }
  const table = html("table", {}, html("thead", {}, html("tr", {},
    html("th", { scope: "col" }, "Reputation"), html("th", { scope: "col", class: "num" }, "Before"),
    html("th", { scope: "col", class: "num" }, "After"))));
  const body = html("tbody");
  for (const row of result.reputation) {
    body.append(html("tr", {}, html("th", { scope: "row" }, row.name),
      html("td", {}, String(row.before)), html("td", {}, String(row.after))));
  }
  table.append(body);
  return html("div", { class: "report" }, title, attempts,
    html("div", {}, table, html("p", { class: "hint" }, result.honest_note)));
}

function drawStatus() {
  const names = {
    mission: "The agents are working on the mission.",
    impersonation: "Shadow is trying to pass as Route Planner.",
    fake_reviews: "Five Star Routes is buying its own fame.",
    bad_work: "Quick Routes is earning trust that it plans to break.",
  };
  const { mission } = state;
  if (state.stopped) say("Every agent is stopped. Nothing happens until you let them work again.", "warning");
  else if (state.running) say(names[state.running]);
  else if (state.notice) say(state.notice, "warning");
  else if (mission.status === "completed") say(`Mission completed. ${mission.note}`, "good");
  else if (mission.status !== "waiting") say(`Mission ${mission.status}. ${mission.note}`, "warning");
  else say(`Twelve messages are waiting after the flood. Run the mission to get help moving. Reader mode: ${state.reader_mode}.`);
}

function drawButtons() {
  document.querySelectorAll("[data-run]").forEach((button) => {
    button.disabled = Boolean(state.running) || (state.stopped && button.dataset.run === "mission");
  });
  $("#reset").disabled = Boolean(state.running);
  $("#stop").textContent = state.stopped ? "Let agents work again" : "Stop every agent";
  $("#stop").classList.toggle("stopped", state.stopped);
}

// Refresh loop ----------------------------------------------------------------

let refreshing = Promise.resolve();
function refresh() {
  refreshing = refreshing.then(update).catch(() => say("The server is not answering. Is it still running?", "warning"));
  return refreshing;
}

async function update() {
  const ask = async (after) => (await fetch(`/api/state?after=${after}`)).json();
  let next = await ask(log.length);
  if (state && next.run_id !== state.run_id) {
    log = [];
    selected = null;
    nodes.forEach((node) => node.remove());
    nodes.clear();
    $("#log").replaceChildren();
    next = await ask(0);
  }
  const fresh = next.log;
  state = next;
  log.push(...fresh);
  drawPlaces();
  drawRoutes();
  drawNetwork();
  drawLog(fresh);
  drawDetails();
  drawStatus();
  drawButtons();
}

document.querySelectorAll("[data-run]").forEach((button) => {
  button.addEventListener("click", () => order(`run/${button.dataset.run}`));
});
$("#reset").addEventListener("click", () => order("reset"));
$("#stop").addEventListener("click", () => order(state.stopped ? "allow" : "stop"));

city = await (await fetch("/api/city")).json();
drawLand();
drawRing();
await refresh();
setInterval(refresh, 400);
