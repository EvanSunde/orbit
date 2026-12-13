const $ = (s) => document.querySelector(s),
  dialog = $("dialog"),
  esc = (v) =>
    String(v ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll('"', "&quot;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
const icon = (n) =>
  n === "heart"
    ? '<svg class="icon heart" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" stroke-linejoin="round" aria-hidden="true"><path d="M20.8 4.9a5.5 5.5 0 0 0-7.8 0L12 6l-1-1.1a5.5 5.5 0 1 0-7.8 7.8L12 21.5l8.8-8.8a5.5 5.5 0 0 0 0-7.8Z"/></svg>'
    : n
      ? '<img class="icon" src="icons/' + n + '.svg">'
      : "";
const btn = (t, a, i = "", c = "", disabled = false) =>
  '<button class="' +
  c +
  '" data-a="' +
  esc(a) +
  '" ' +
  (disabled ? "disabled" : "") +
  ' title="' +
  esc(t || a) +
  '">' +
  icon(i) +
  esc(t) +
  "</button>";
const primary = (t, a, i, d) => btn(t, a, i, "primary", d),
  plain = (t, a, i) => btn(t, a, i, "plain");
const line = (a, b = "") =>
    '<div class="line"><div>' + a + "</div>" + b + "</div>",
  panel = (title, body) =>
    '<div class="panel"><h2>' + esc(title) + "</h2>" + body + "</div>";
const para = (s) => "<p>" + esc(s) + "</p>",
  badge = (s, b) =>
    '<span class="badge"><span class="dot ' +
    (b ? "ok" : "") +
    '"></span>' +
    esc(s) +
    "</span>";
const duration = (s) =>
    s < 60
      ? s + "s"
      : (s >= 3600 ? Math.floor(s / 3600) + "h " : "") +
        Math.floor((s % 3600) / 60) +
        "m",
  date = (t) => (t ? new Date(t * 1000).toLocaleDateString() : "Never");
const field = (title, k, v = "", browse = "") =>
  '<label class="field">' +
  title +
  '<div class="row"><input id="' +
  k +
  '" value="' +
  esc(v) +
  '">' +
  (browse ? btn("", browse, "folder-open") : "") +
  "</div></label>";
const options = (values, current) =>
  values
    .map(
      ([v, t]) =>
        '<option value="' +
        esc(v) +
        '" ' +
        (v === current ? "selected" : "") +
        ">" +
        esc(t) +
        "</option>",
    )
    .join("");
const toggle = (label, k, checked, manual = false) =>
  '<label class="line"><span>' +
  label +
  '</span><input type="checkbox" ' +
  (manual ? "id" : "data-config") +
  '="' +
  k +
  '" ' +
  (checked ? "checked" : "") +
  "></label>";
let state,
  cfg,
  games,
  bridge,
  last = "",
  page = "Library",
  selected = 0,
  sort = "Title",
  genre = "",
  timer,
  busy,
  ready,
  runner,
  query = "";
const game = () => state.games.find((g) => g.id === selected),
  sessions = (i) => state.sessions.filter((s) => !i || s[0] === i),
  sum = (ss) => ss.reduce((n, s) => n + s[2], 0),
  total = (i) =>
    i ? totals.get(i) || 0 : [...totals.values()].reduce((a, b) => a + b, 0),
  latest = (i) => playedAt.get(i) || 0;
const totals = new Map(),
  playedAt = new Map(),
  titleCounts = new Map();
let saveSelection,
  inspectTimer,
  inspection = "";
function toast(m) {
  clearTimeout(timer);
  $("#toast").textContent = m;
  $("#toast").style.display = "block";
  timer = setTimeout(() => ($("#toast").style.display = "none"), 6200);
}
function send(a, x = null, done = () => {}) {
  bridge.call(JSON.stringify([a, x]), (r) => {
    done(r);
    poll();
  });
}
function poll() {
  bridge.call(JSON.stringify(["poll", !state]), (r) => {
    if (!r) return;
    const data = JSON.parse(r);
    if (data.messages.length) toast(data.messages.join(" · "));
    if (last === r) return;
    last = r;
    state = data;
    cfg = data.cfg;
    busy = data.closing || !!data.jobs.runtime;
    runner = cfg.runner.split("/").pop();
    ready = data.versions.includes(cfg.runner) && data.tools["umu-run"];
    titleCounts.clear();
    totals.clear();
    playedAt.clear();
    for (const g of data.games) {
      titleCounts.set(g.title, (titleCounts.get(g.title) || 0) + 1);
      totals.set(g.id, g.priorSeconds || 0);
    }
    for (const [id, start, seconds] of data.sessions) {
      totals.set(id, (totals.get(id) || 0) + seconds);
      if (!playedAt.has(id)) playedAt.set(id, start);
    }
    games = data.games.filter((g) => !g.hidden && !g.excluded);
    render();
    results();
    if ($("#saveStatus") && game())
      $("#saveStatus").innerHTML = saveStatus(game());
  });
}
const tool = (name, action, img, c = "") =>
  '<button class="tool ' +
  c +
  '" title="' +
  esc(name) +
  '" aria-label="' +
  esc(name) +
  '" data-a="' +
  esc(action) +
  '">' +
  icon(img) +
  "</button>";
dialog.addEventListener("close", () => {
  if (state) render();
});
let filtered = [],
  sceneKey = "",
  gameKey = "",
  starred = false,
  shot = 0;
const tags = (g) =>
  [g.collection, ...(g.genre || "").split(/,\s*/)].filter(Boolean);
function render() {
  $("#pending").innerHTML = state.closing
    ? "<span>Orbit will quit after " +
      esc(Object.values(state.jobs).join(" · ") || "saving") +
      "</span>" +
      btn("Cancel quit", "cancelQuit", "undo-2")
    : "";

  const order = (a, b) =>
    sort === "Recent"
      ? latest(b.id) - latest(a.id)
      : sort === "Playtime"
        ? total(b.id) - total(a.id)
        : sort === "Added"
          ? b.added - a.added
          : a.title.localeCompare(b.title);
  filtered = games
    .filter(
      (g) =>
        (!starred || g.favorite) &&
        (!genre || tags(g).includes(genre)) &&
        [g.title, g.genre, g.developer, g.collection]
          .join(" ")
          .toLowerCase()
          .includes(query),
    )
    .sort(order);
  if (!dialog.open && !filtered.some((g) => g.id === selected))
    selected =
      filtered.find((g) => g.id === cfg.selected)?.id ||
      [...filtered].sort((a, b) => latest(b.id) - latest(a.id))[0]?.id ||
      0;
  const g = game();
  if (!$("#brand").childElementCount)
    $("#brand").innerHTML =
      '<img src="orbit.svg"><b>ORBIT</b><span></span>' +
      tool("Add games", "plus", "plus");
  const filters =
    "<strong>" +
    esc(genre || (starred ? "Favorites" : "Library")) +
    "</strong><small>" +
    filtered.length +
    "</small><span></span>" +
    tool("Favorites", "stars", "heart", starred ? "on" : "") +
    tool("Sort and filter", "filters", "sliders-horizontal", genre ? "on" : "");
  const filterBar = $("#filters");
  if (filterBar._html !== filters) {
    filterBar.innerHTML = filters;
    filterBar._html = filters;
  }
  // Keep existing thumbnails, hover, focus and scroll position during updates.
  const nav = $("nav");
  if (!filtered.length) {
    nav.innerHTML = games.length
      ? "<p>No results</p>" + plain("Clear filters", "clear")
      : "";
  } else {
    if (nav.firstElementChild && !nav.firstElementChild.matches(".entry"))
      nav.replaceChildren();
    const existing = new Map(
      Array.from(nav.children, (node) => [node.dataset.a, node]),
    );
    let cursor = nav.firstElementChild;
    for (const o of filtered) {
      const action = "game:" + o.id,
        thumb = o.cover || o.art;
      const title =
        o.title +
        (titleCounts.get(o.title) > 1
          ? " · " + (o.released?.match(/\d{4}/)?.[0] || o.id)
          : "");
      const badge = o.id === state.playing ? "play" : o.favorite ? "heart" : "";
      const node = existing.get(action) || document.createElement("button");
      existing.delete(action);
      node.dataset.a = action;
      node.title = o.title;
      node.classList.add("entry");
      node.classList.toggle("current", selected === o.id && page === "Library");
      if (node._thumb !== thumb || !node.firstChild) {
        node.innerHTML =
          (thumb
            ? '<img class="thumb" loading="lazy" src="' + esc(thumb) + '">'
            : '<span class="thumb">' + icon("gamepad-2") + "</span>") +
          "<span></span>";
        node._thumb = thumb;
        node._badge = "";
      }
      if (node.children[1].textContent !== title)
        node.children[1].textContent = title;
      if (node._badge !== badge) {
        node.children[2]?.remove();
        if (badge) node.insertAdjacentHTML("beforeend", icon(badge));
        node._badge = badge;
      }
      if (node !== cursor) nav.insertBefore(node, cursor);
      cursor = node.nextElementSibling;
    }
    for (const node of existing.values()) node.remove();
  }
  if (!$("footer").childElementCount)
    $("footer").innerHTML =
      btn("Settings", "go:Settings", "settings", "tool") +
      tool("Statistics", "go:Statistics", "chart-no-axes-column") +
      tool("Scan folders", "scan", "refresh-cw");
  $("#job").textContent = Object.entries(state.jobs)
    .filter(([k]) => k !== "saveSearch" && (k !== "runtime" || !state.playing))
    .map(([, v]) => v)
    .join(" · ");
  const modelKey = JSON.stringify([
    g?.id,
    g?.title,
    g?.steam,
    g?.gog,
    g?.prefix,
    g?.isolated,
    g?.saveDir,
    g?.path,
    cfg.defaultPrefix,
  ]);
  if (inspection !== modelKey) {
    inspection = modelKey;
    clearTimeout(inspectTimer);
    if (g) inspectTimer = setTimeout(() => send("inspectSaves", g.id), 650);
  }
  const key = g?.art || "none";
  if (key !== sceneKey) {
    sceneKey = key;
    const old = $("#scene").lastElementChild;
    const el = document.createElement("div");
    el.className = "layer";
    const show = () => {
      if (sceneKey !== key) return;
      $("#scene").append(el);
      if (old) setTimeout(() => old.remove(), 550);
    };
    if (g?.art) {
      const im = new Image();
      im.onload = () => {
        if (sceneKey !== key) return;
        el.append(im);
        tint(im);
        show();
      };
      im.onerror = () => {
        el.innerHTML = "<canvas></canvas>";
        landscape(el.firstChild);
        show();
      };
      im.src = g.art;
    } else {
      el.innerHTML = "<canvas></canvas>";
      landscape(el.firstChild);
      document.body.style.setProperty("--accent", "#8cd6fa");
      show();
    }
  }
  document.body.classList.toggle("manage", page !== "Library");
  if (page !== "Library") {
    const views = {
      Settings: settings,
      Runners: runners,
      Prefixes: prefixes,
      Statistics: stats,
    };
    const prefs =
      '<div class="prefs"><div class="row tabs">' +
      tool("Library", "go:Library", "chevron-left") +
      Object.keys(views)
        .map((v) => btn(v, "go:" + v, "", page === v ? "on" : ""))
        .join("") +
      "</div>" +
      views[page]() +
      plain("Open logs", "open:logs", "logs") +
      "</div>";
    if (gameKey !== prefs) {
      $("section").innerHTML = prefs;
      gameKey = prefs;
    }
    return;
  }
  const next = JSON.stringify([
    g
      ? {
          ...g,
          saveLocations: null,
          saveCount: null,
          candidates: g.candidates?.length,
        }
      : g,
    state.playing === selected ? 0 : total(selected),
    latest(selected),
    !!busy,
    state.playing,
    cfg.online,
    cfg.setup,
    g ? true : games.length,
    ready,
  ]);
  if (gameKey !== next) {
    const changed = $("section").dataset.selected !== String(selected);
    $("section").dataset.selected = String(selected);
    gameKey = next;
    const focus = document.activeElement?.dataset.a;
    $("section").innerHTML = g ? detail(g) : empty();
    if (focus && document.body.classList.contains("pad"))
      Array.from(document.querySelectorAll("section button"))
        .find((b) => b.dataset.a === focus)
        ?.focus({ preventScroll: true });
    if (!changed && $("article")) $("article").style.animation = "none";
    const logo = $(".logo");
    if (logo) logo.onerror = () => logo.remove();
  }
}
function tint(img) {
  try {
    const cv = document.createElement("canvas");
    cv.width = 40;
    cv.height = 20;
    const ctx = cv.getContext("2d");
    ctx.drawImage(img, 0, 0, 40, 20);
    const pixels = ctx.getImageData(0, 0, 40, 20).data;
    let best = 0,
      rgb = [130, 211, 255];
    for (let i = 0; i < pixels.length; i += 4) {
      const c = Array.from(pixels.slice(i, i + 3)),
        hi = Math.max(...c),
        lo = Math.min(...c),
        score = (hi - lo) * hi;
      if (score > best) {
        best = score;
        rgb = c.map((x) => Math.round(100 + (x * 155) / hi));
      }
    }
    document.body.style.setProperty("--accent", "rgb(" + rgb.join(",") + ")");
  } catch {
    document.body.style.setProperty("--accent", "#8cd6fa");
  }
}
function empty() {
  if (games.length)
    return (
      '<div class="empty"><h1>No matching games</h1>' +
      btn("Clear filters", "clear") +
      "</div>"
    );
  return (
    '<div class="empty"><h1>Your library</h1>' +
    para("Choose a games folder to start scanning, or add a single game.") +
    toggle(
      "Look up game titles and artwork on GOG and Steam",
      "online",
      cfg.online,
    ) +
    '<div class="flex">' +
    primary("Add folder", "root", "folder-plus") +
    btn("Add game", "add", "plus") +
    "</div>" +
    (!cfg.setup ? plain("Set up GE-Proton", "setup", "cpu") : "") +
    "</div>"
  );
}
function detail(g) {
  const played = latest(g.id);
  const when = !played
    ? "Never"
    : state.playing === g.id
      ? "Now"
      : date(played) === date(Date.now() / 1000)
        ? "Today"
        : date(played) === date(Date.now() / 1000 - 86400)
          ? "Yesterday"
          : date(played);
  const meta = [
    g.released?.match(/\d{4}/)?.[0],
    ...(g.genre || "").split(/,\s*/),
  ].filter(Boolean);
  const info = (i, t, v) =>
    '<div class="fact">' +
    icon(i) +
    "<div><small>" +
    t +
    "</small><b>" +
    esc(v) +
    "</b></div></div>";
  return (
    '<article><div class="title">' +
    (g.logo
      ? '<img class="logo" alt="' +
        esc(g.title) +
        '" src="' +
        esc(g.logo) +
        '">'
      : "") +
    "<h1>" +
    esc(g.title) +
    '</h1></div><div class="controls">' +
    primary(
      state.playing === g.id ? "Playing" : "Play",
      "play:" + g.id,
      "play",
      busy,
    ) +
    tool(
      g.favorite ? "Remove favorite" : "Add favorite",
      "favorite",
      "heart",
      g.favorite ? "on" : "",
    ) +
    tool("Game settings", "edit:" + g.id, "settings") +
    tool("Open saves", "saves", "folder-open") +
    tool("Back up saves", "saveBackup", "archive") +
    tool("More", "more", "ellipsis") +
    '<div class="facts">' +
    info("clock-3", "Playtime", playtime(g.id)) +
    info("history", "Last played", when) +
    '</div></div><div class="summary">' +
    (meta.length
      ? '<div class="meta">' + meta.map(esc).join("<i></i>") + "</div>"
      : "") +
    (!g.art || g.paused
      ? '<div class="resolve">' +
        (g.looking
          ? '<span class="finding">Finding artwork…</span>'
          : btn(
              g.candidates?.length
                ? "Review matches (" + g.candidates.length + ")"
                : "Find artwork",
              "find",
              "images",
            )) +
        (!cfg.online ? btn("Enable automatic lookup", "enable") : "") +
        "</div>"
      : "") +
    para(g.description || g.developer || "") +
    "</div>" +
    (g.shots?.length
      ? '<div class="gallery">' +
        g.shots
          .map(
            (url, i) =>
              '<button data-a="shot:' +
              i +
              '"><img alt="Screenshot ' +
              (i + 1) +
              '" src="' +
              esc(url) +
              '"></button>',
          )
          .join("") +
        "</div>"
      : "") +
    '<div class="below">' +
    plain("Match game", "find", "images") +
    (g.previous ? plain("Undo match", "undo", "undo-2") : "") +
    "</div></article>"
  );
}
function go(p) {
  page = p;
  $("main").scrollTop = 0;
  render();
  $(".current")?.scrollIntoView({ block: "nearest" });
}
function choose(id) {
  selected = id;
  go("Library");
  clearTimeout(saveSelection);
  saveSelection = setTimeout(() => send("config", { selected: id }), 180);
}
function gallery(n) {
  shot = (n + game().shots.length) % game().shots.length;
  modal(
    game().title,
    '<img class="full" src="' +
      esc(game().shots[shot]) +
      '"><div class="row">' +
      tool("Previous", "prev", "chevron-left") +
      (shot + 1) +
      " / " +
      game().shots.length +
      tool("Next", "next", "chevron-right") +
      "</div>",
  );
}
const metric = (i, t, v) =>
  '<div class="metric"><span class="tile">' +
  icon(i) +
  "</span><div><small>" +
  t +
  "</small><b>" +
  esc(v) +
  "</b></div></div>";
const metrics = () =>
  '<div class="metrics">' +
  metric("gamepad-2", "Total games", games.length) +
  metric("clock-3", "Total playtime", duration(total())) +
  metric(
    "history",
    "Last 7 days",
    duration(
      sum(state.sessions.filter((s) => s[1] > Date.now() / 1000 - 604800)),
    ),
  ) +
  "</div>";
function stats() {
  let bars = [],
    max = 1;
  for (let i = 6; i >= 0; i--) {
    let d = new Date();
    d.setDate(d.getDate() - i);
    let n = sum(
      state.sessions.filter((s) => date(s[1]) === date(d.getTime() / 1000)),
    );
    bars.push([d.toLocaleDateString(undefined, { weekday: "short" }), n]);
    max = Math.max(max, n);
  }
  return (
    metrics() +
    panel(
      "Daily activity",
      '<div class="bars">' +
        bars
          .map(
            ([t, n]) =>
              '<div class="bar"><small>' +
              duration(n) +
              '</small><div style="height:' +
              Math.max(2, (118 * n) / max) +
              'px"></div>' +
              t +
              "</div>",
          )
          .join("") +
        "</div>",
    ) +
    panel(
      "Most played",
      games
        .filter((g) => total(g.id))
        .sort((a, b) => total(b.id) - total(a.id))
        .map((g) => line(esc(g.title), duration(total(g.id))))
        .join("") || para("Launch a game to start tracking."),
    ) +
    panel(
      "Recent sessions",
      state.sessions
        .slice(0, 20)
        .map(([i, t, n]) =>
          line(
            esc(state.games.find((g) => g.id === i)?.title),
            date(t) + " · " + duration(n),
          ),
        )
        .join("") || para("No sessions yet."),
    )
  );
}
function runners() {
  return (
    panel(
      "GE-Proton",
      para(
        "Includes DXVK and VKD3D-Proton. Orbit retains previous versions so you can switch back.",
      ) +
        line("Recommended", esc(cfg.latest || "Check for updates")) +
        line("Last checked", date(cfg.checked)) +
        toggle("Automatically check and install daily", "auto", cfg.auto) +
        '<div class="flex">' +
        primary("Update now", "update", "download", busy) +
        btn("Check for updates", "check", "refresh-cw", "", busy) +
        "</div>",
    ) +
    panel(
      "Installed runners",
      state.versions
        .map((v, i) =>
          line(
            esc(v),
            v === cfg.runner
              ? badge("Active", true)
              : btn("Use version", "runner:" + i, "", "", busy),
          ),
        )
        .join("") ||
        para(
          "Download GE-Proton above, or add a local build to the runners folder.",
        ),
    ) +
    '<div class="flex">' +
    btn("Runners folder", "open:runners", "folder-open") +
    "</div>" +
    panel(
      "System tools",
      line(
        esc(state.gpu || "Vulkan devices"),
        btn("Check Vulkan", "vulkan", "monitor", "", !state.tools.vulkaninfo),
      ) +
        Object.entries(state.tools)
          .map(([t, b]) => line(t, badge(b ? "Detected" : "Missing", b)))
          .join("") +
        para(
          "Arch packages are managed by pacman. Install optional tools with your usual system update.",
        ) +
        "<code>sudo pacman -Syu --needed umu-launcher gamemode mangohud gamescope vulkan-tools</code>",
    )
  );
}
function prefixes() {
  return (
    panel(
      "Default Wine prefix",
      para(cfg.defaultPrefix || state.managedPrefix) +
        '<div class="flex">' +
        btn(
          "Choose existing prefix",
          "browseDefault",
          "folder-open",
          "",
          busy,
        ) +
        (cfg.defaultPrefix
          ? btn("Use Orbit shared", "resetDefault", "undo-2", "", busy)
          : "") +
        "</div>" +
        (cfg.defaultPrefix
          ? para(
              "External prefix. Back it up separately before using Proton or installing dependencies.",
            )
          : "") +
        para(
          "Windows games share one environment by default. Run only trusted programs. Prefix changes affect all games using it.",
        ) +
        line(
          "Status",
          badge(
            cfg.defaultPrefix
              ? "External"
              : state.ready
                ? "Initialized"
                : "Not created",
            !!cfg.defaultPrefix || state.ready,
          ),
        ) +
        '<div class="flex">' +
        primary("Initialize", "init", "layers", busy || !ready) +
        btn(
          "Open folder",
          "open:" + (cfg.defaultPrefix || state.managedPrefix),
          "folder-open",
        ) +
        btn("Run installer", "installer", "play", "", busy || !ready) +
        "</div>",
    ) +
    panel(
      "Dependencies",
      para(
        "Install a Winetricks component in the default prefix. Back up first. Some components can conflict.",
      ) +
        '<div class="flex"><select id="verb">' +
        options(
          [
            "vcrun2022",
            "vcrun2013",
            "d3dx9",
            "d3dcompiler_47",
            "corefonts",
            "dotnet48",
            "winecfg",
          ].map((x) => [x, x]),
        ) +
        "</select>" +
        btn("Run Winetricks", "verb", "", "", busy || !ready) +
        "</div>",
    ) +
    panel(
      "Orbit shared prefix backups",
      toggle(
        "Back up Orbit shared before global runner changes",
        "backup",
        cfg.backup,
      ) +
        '<div class="flex">' +
        btn("Create backup", "backup", "download", "", busy || !state.ready) +
        btn("Browse backups", "open:backups", "folder-open") +
        "</div>" +
        state.backups
          .map((x) =>
            line(esc(x), btn("Restore", "restore:" + x, "undo-2", "", busy)),
          )
          .join(""),
    )
  );
}
function settings() {
  return (
    panel(
      "Games folders",
      cfg.roots
        .map((r, i) => line(esc(r), btn("Stop watching", "remove:" + i)))
        .join("") +
        '<div class="flex">' +
        btn("Add folder", "root", "folder-plus") +
        btn("Scan now", "scan", "refresh-cw") +
        "</div>" +
        toggle("Scan folders every minute", "watch", cfg.watch) +
        toggle(
          "Send unmatched titles to GOG and Steam for metadata and artwork",
          "online",
          cfg.online,
        ),
    ) +
    panel(
      "Excluded folders",
      btn("Exclude folder", "exclude", "folder-plus") +
        cfg.excluded
          .map((p, i) => line(esc(p), btn("Include", "include:" + i)))
          .join(""),
    ) +
    panel(
      "Game saves",
      toggle(
        "Automatically back up changed saves after playing",
        "autoSaves",
        cfg.autoSaves,
      ) +
        para(
          "Searches local save paths in the active prefix or Linux profile. ZIP backups stay on this computer.",
        ),
    ) +
    panel(
      "Desktop",
      toggle("Close window to system tray", "closeToTray", cfg.closeToTray) +
        para(
          state.tray
            ? "Right-click the tray icon to launch games. Ctrl+Q quits Orbit."
            : "No system tray detected. Closing the window will quit Orbit.",
        ) +
        line(
          "Finish active tasks before exiting",
          btn(
            state.closing ? "Cancel quit" : "Quit Orbit",
            state.closing ? "cancelQuit" : "quit",
          ),
        ),
    ) +
    panel(
      "Environment",
      toggle("Automatically update GE-Proton daily", "auto", cfg.auto) +
        line("Setup assistant", btn("Open setup", "setup")) +
        line("Data and logs", btn("Open folder", "open:.", "folder-open")),
    ) +
    panel(
      "Hidden games",
      state.games
        .filter((g) => g.hidden)
        .map((g) => line(esc(g.title), btn("Show", "unhide:" + g.id)))
        .join("") || para("No hidden games."),
    )
  );
}
function saveStatus(g) {
  const dirs = g.saveLocations || [];
  return (
    para(
      state.jobs.saveSearch
        ? "Searching for saves…"
        : g.saveCount === 0
          ? "No saves detected. Try again after saving in-game."
          : g.saveCount
            ? g.saveCount + " files found"
            : "Search for save files in this game’s profile.",
    ) +
    dirs
      .map((d) => line(esc(d), tool("Open folder", "open:" + d, "folder-open")))
      .join("")
  );
}
function modal(title, body) {
  dialog.innerHTML =
    line("<h2>" + esc(title) + "</h2>", plain("", "close", "x")) + body;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
function edit() {
  let g = game();
  modal(
    "Game settings",
    btn("Find artwork and editions", "find", "images") +
      field("Title", "title", g.title) +
      field("Executable", "path", g.path, "exe") +
      '<div class="field">Wine prefix<div class="row"><select id="prefixMode">' +
      options(
        [
          ["default", "Default"],
          ["isolated", "Isolated"],
          ["custom", "Custom"],
        ],
        g.prefix ? "custom" : g.isolated ? "isolated" : "default",
      ) +
      "</select>" +
      btn("Browse…", "browsePrefix", "folder-open") +
      '</div><small id="prefixPath" data-value="' +
      esc(g.prefix || "") +
      '"></small></div>' +
      toggle(
        "Back up saves after playing",
        "autoGame",
        g.autoSaves !== false,
        true,
      ) +
      "<details><summary>Library details</summary>" +
      field(
        "Hours played outside Orbit",
        "priorHours",
        (g.priorSeconds || 0) / 3600,
      ) +
      field("Local artwork (file URL)", "art", g.art, "art") +
      '<div class="split">' +
      field("Genres (comma separated)", "genreEdit", g.genre) +
      field("Collection", "collection", g.collection) +
      "</div>" +
      "</details><details><summary>Launch options</summary>" +
      field("Working directory (optional)", "cwd", g.cwd) +
      field("Launch arguments", "args", g.args) +
      '<label class="field">Environment variables, one NAME=value per line<textarea id="env">' +
      esc(g.env) +
      '</textarea></label><label class="field">Windows runner<select id="runner">' +
      options(
        [["", "Global default"], ...state.versions.map((v) => [v, v])],
        g.runner,
      ) +
      "</select></label>" +
      field("UMU game ID for compatibility fixes (optional)", "umu", g.umu) +
      [
        ["mode", "GameMode"],
        ["hud", "MangoHud"],
        ["scope", "Gamescope fullscreen"],
      ]
        .map(([k, l]) => toggle(l, k, g[k], true))
        .join("") +
      '</details><div class="flex">' +
      primary("Save changes", "save", "check") +
      "</div>" +
      "<details><summary>Match by Steam ID</summary>" +
      panel(
        "Steam metadata",
        field(
          "App ID (leave blank to search by saved title)",
          "steam",
          g.steam,
        ) +
          para("Matching replaces saved metadata. Save other edits first.") +
          btn("Match on Steam", "match", "search"),
      ) +
      "</details>",
  );
}
function prefixLabel() {
  const mode = $("#prefixMode").value,
    p = $("#prefixPath");
  p.textContent =
    mode === "custom"
      ? (p.dataset.value || "Choose an existing prefix.") +
        " · Proton may modify its files."
      : mode === "isolated"
        ? "Orbit will use a separate prefix for this game."
        : cfg.defaultPrefix || state.managedPrefix;
}
function setup() {
  modal(
    "Set up Orbit",
    para(
      "Download the latest eligible GE-Proton release from GitHub and initialize the default prefix with UMU. The first run may download several gigabytes including the runtime.",
    ) +
      line(
        "UMU Launcher",
        badge(
          state.tools["umu-run"] ? "Found" : "Install umu-launcher first",
          state.tools["umu-run"],
        ),
      ) +
      toggle("Keep GE-Proton updated daily", "autoSetup", true, true) +
      toggle(
        "Look up game titles and artwork on GOG and Steam",
        "onlineSetup",
        true,
        true,
      ) +
      para(
        "Add a folder after setup to start scanning. You can change these options later.",
      ) +
      '<div class="flex">' +
      primary("Auto setup", "auto", "download", !state.tools["umu-run"]) +
      btn("Manual setup", "manual") +
      plain("Skip", "skip") +
      "</div>",
  );
}
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-a]");
  if (!el) return;
  let [a, ...parts] = el.dataset.a.split(":"),
    x = parts.join(":");
  const close = closeDialog,
    val = (id) => $("#" + id).value.trim(),
    checked = (id) => $("#" + id).checked;
  if (a === "browsePrefix")
    send(a, null, (path) => {
      if (path) {
        $("#prefixMode").value = "custom";
        $("#prefixPath").dataset.value = path;
        prefixLabel();
      }
    });
  else if (a === "resetDefault") send("config", { defaultPrefix: "" });
  else if (a === "findSaves") {
    send(a, selected);
  } else if (a === "autoFolder") {
    close();
    send("edit", { id: selected, saveDir: "" });
  } else if (a === "find") findGame();
  else if (a === "lookup" || a === "restart") {
    const term =
      a === "restart" ? game().original || game().title : val("term");
    if (term) {
      $("#term").value = term;
      send("search", [selected, term]);
    }
  } else if (a === "pick") {
    close();
    send("pick", [selected, +x]);
  } else if (a === "undo") {
    close();
    send("undo", selected);
  } else if (a === "enable") send("config", { online: true });
  else if (["chooseSaves", "saves", "saveBackup"].includes(a)) {
    close();
    send(a, selected);
  } else if (a === "include")
    send("config", { excluded: cfg.excluded.filter((_, i) => i !== +x) });
  else if (a === "go") go(x);
  else if (a === "game") choose(+x);
  else if (a === "stars") {
    starred = !starred;
    go("Library");
  } else if (a === "clear") {
    starred = false;
    genre = query = $(".search input").value = "";
    go("Library");
  } else if (a === "filters")
    modal(
      "Library",
      '<label class="field">Sort by<select id="sort">' +
        options(
          ["Title", "Recent", "Added", "Playtime"].map((v) => [v, v]),
          sort,
        ) +
        '</select></label><label class="field">Genre or collection<select id="genre">' +
        options(
          [
            ["", "All games"],
            ...[...new Set(games.flatMap(tags))].sort().map((x) => [x, x]),
          ],
          genre,
        ) +
        "</select></label>" +
        primary("Done", "close", "check"),
    );
  else if (a === "plus")
    modal(
      "Add to library",
      '<div class="flex">' +
        primary("Add folder", "root", "folder-plus") +
        btn("Add game", "add", "plus") +
        "</div>" +
        toggle(
          "Look up artwork and details on GOG and Steam",
          "online",
          cfg.online,
        ),
    );
  else if (a === "more") {
    const g = game();
    modal(
      g.title,
      '<div class="flex">' +
        btn(
          "Open folder",
          "open:" + g.path.slice(0, g.path.lastIndexOf("/")),
          "folder-open",
        ) +
        btn("Match game", "find", "images") +
        btn("Hide game", "hide") +
        "</div>" +
        panel(
          "Game saves",
          '<div id="saveStatus">' +
            saveStatus(g) +
            "</div>" +
            '<div class="flex">' +
            btn("Search now", "findSaves", "search") +
            btn("Choose folder", "chooseSaves", "folder-search") +
            (g.saveDir ? btn("Use automatic detection", "autoFolder") : "") +
            (g.lastBackup
              ? btn("View backups", "open:save-backups/" + selected, "archive")
              : "") +
            "</div>" +
            para(
              (g.lastBackup
                ? "Last backup · " + g.lastBackup
                : "No backups yet") +
                (cfg.autoSaves && g.autoSaves !== false
                  ? " · Auto backup on"
                  : " · Auto backup off"),
            ),
        ) +
        para(g.developer || "") +
        para(g.path),
    );
  } else if (a === "shot") gallery(+x);
  else if (a === "next" || a === "prev")
    gallery(shot + (a === "next" ? 1 : -1));
  else if (a === "root" || a === "add") {
    close();
    send(a);
  } else if (a === "setup") setup();
  else if (a === "close") close();
  else if (a === "auto") {
    const auto = checked("autoSetup");
    send(
      "config",
      { setup: true, online: checked("onlineSetup"), auto: false },
      () => send("update", [true, true], () => send("config", { auto })),
    );
    close();
    go("Runners");
  } else if (["skip", "manual"].includes(a)) {
    close();
    send("config", { setup: true });
    if (a === "manual") go("Runners");
  } else if (a === "edit") {
    selected = +x;
    edit();
    prefixLabel();
  } else if (a === "save") {
    let fields = { id: selected, genre: val("genreEdit"), matched: true };
    for (let k of [
      "title",
      "path",
      "collection",
      "art",
      "cwd",
      "args",
      "env",
      "runner",
      "umu",
    ])
      fields[k] = val(k);
    fields.prefix =
      val("prefixMode") === "custom" ? $("#prefixPath").dataset.value : "";
    if (val("prefixMode") === "custom" && !fields.prefix) {
      $("#prefixPath").textContent = "Browse to select an existing prefix.";
      return;
    }
    fields.isolated = val("prefixMode") === "isolated";
    fields.autoSaves = checked("autoGame");
    for (let k of ["mode", "hud", "scope"]) fields[k] = checked(k);
    if (
      !fields.title ||
      !fields.path.startsWith("/") ||
      (fields.art && !fields.art.startsWith("file:///"))
    ) {
      $("#title").focus();
      $("#title").setCustomValidity(
        "Enter a title, absolute executable path and local artwork only.",
      );
      $("#title").reportValidity();
      return;
    }
    const hours = Number(val("priorHours"));
    if (!Number.isFinite(hours) || hours < 0 || hours > 1e6) {
      $("#priorHours").setCustomValidity("Enter hours as a positive number");
      $("#priorHours").reportValidity();
      return;
    }
    fields.priorSeconds = Math.round(3600 * hours);
    if (fields.title !== game().title) fields.logo = "";
    fields.genre = [
      ...new Set(
        fields.genre
          .split(",")
          .map((v) => v.trim())
          .filter(Boolean),
      ),
    ].join(", ");
    send("edit", fields);
    close();
  } else if (a === "match") {
    if (!val("steam")) return findGame();
    send("pick", [selected, val("steam")]);
    close();
  } else if (a === "art" || a === "exe")
    send(a, null, (r) => {
      if (r) $(a === "art" ? "#art" : "#path").value = r;
    });
  else if (a === "favorite") {
    const next = !game().favorite;
    el.classList.toggle("on", next);
    el.setAttribute("aria-pressed", String(next));
    send("edit", { id: selected, favorite: next });
  } else if (a === "hide") {
    close();
    go("Library");
    send("edit", { id: selected, hidden: true });
  } else if (a === "unhide") send("edit", { id: +x, hidden: false });
  else if (a === "remove")
    send("config", { roots: cfg.roots.filter((_, i) => i !== +x) });
  else if (a === "play") {
    if (game().path.toLowerCase().endsWith(".exe") && !game().runner && !ready)
      setup();
    else send(a, +x);
  } else if (a === "runner") send("runner", state.versions[+x]);
  else if (a === "update" || a === "check") send("update", [a === "update"]);
  else if (a === "init") send("tool", ["createprefix"]);
  else if (a === "verb") send("tool", ["winetricks", val("verb")]);
  else if (a === "restore")
    modal(
      "Restore shared prefix?",
      para(
        "The current prefix will be backed up and replaced with " + x + ".",
      ) + primary("Restore backup", "confirm:" + x),
    );
  else if (a === "confirm") {
    close();
    send("restore", x);
  } else send(a, x);
});
document.addEventListener("change", (e) => {
  if (e.target.id === "prefixMode") prefixLabel();
  const k = e.target.dataset.config;
  if (k) send("config", { [k]: e.target.checked });
  if (e.target.id === "genre") {
    genre = e.target.value;
    render();
  }
  if (e.target.id === "sort") {
    sort = e.target.value;
    render();
  }
});
$(".search").innerHTML =
  icon("search") +
  '<input type="search" placeholder="Search games…"><kbd>Ctrl K</kbd>';
$(".search input").oninput = (e) => {
  page = "Library";
  query = e.target.value.toLowerCase();
  $("main").scrollTop = 0;
  render();
};
document.onkeydown = (e) => {
  if (dialog.open) {
    if (e.key === "Enter" && e.target.id === "term")
      return $('[data-a="lookup"]').click();
    if ($(".full") && ["ArrowRight", "ArrowLeft"].includes(e.key))
      gallery(shot + (e.key === "ArrowRight" ? 1 : -1));
    return;
  }
  if (e.ctrlKey && e.key === "k") {
    $(".search input").focus();
    return;
  }
  if (e.key === "Escape") {
    go("Library");
    return;
  }
  if (page !== "Library" || !filtered.length) return;
  if (["ArrowUp", "ArrowDown"].includes(e.key)) {
    e.preventDefault();
    choose(
      filtered[
        Math.min(
          filtered.length - 1,
          Math.max(
            0,
            filtered.findIndex((g) => g.id === selected) +
              (e.key === "ArrowUp" ? -1 : 1),
          ),
        )
      ].id,
    );
  } else if (e.key === "Enter" && document.activeElement.tagName !== "BUTTON")
    $(".controls .primary")?.click();
};
$("nav").oncontextmenu = (e) => {
  const row = e.target.closest(".entry");
  if (row) {
    e.preventDefault();
    choose(+row.dataset.a.split(":")[1]);
    $(".controls [data-a=more]").click();
  }
};
new QWebChannel(qt.webChannelTransport, (ch) => {
  bridge = ch.objects.orbit;
  poll();
  setInterval(() => {
    if (!document.hidden) poll();
  }, 400);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) poll();
  });
});
let resultKey = "",
  padIndex = 0;
function results() {
  if (!$("#matches")) return;
  const g = game(),
    key = JSON.stringify([
      g.candidates,
      g.looking,
      g.previous,
      state.jobs.lookup,
    ]);
  if (resultKey === key) return;
  resultKey = key;
  $("#matches").innerHTML =
    (g.looking || state.jobs.lookup
      ? '<div class="finding">Searching catalogs…</div>'
      : "") +
    (g.candidates || [])
      .map(
        (o, i) =>
          '<button class="edition" data-a="pick:' +
          i +
          '" ' +
          (state.jobs.lookup || g.looking ? "disabled" : "") +
          "><div><b>" +
          esc(o.title) +
          "</b><small>" +
          esc([o.developer, o.genre].filter(Boolean).join(" · ")) +
          "</small></div><div><b>" +
          esc(o.released || "—") +
          "</b><small>" +
          esc(o.gog ? "GOG · " + o.gog : "Steam · " + o.steam) +
          "</small></div></button>",
      )
      .join("") +
    (!g.candidates?.length && !g.looking && !state.jobs.lookup
      ? para("Try another title or enter a Steam app ID in game settings.")
      : "");
}
function findGame() {
  const g = game();
  resultKey = "";
  modal(
    "Match game",
    '<div class="row"><input id="term" aria-label="Game title" value="' +
      esc(g.searchTerm || g.original || g.title) +
      '">' +
      primary("Search", "lookup", "search") +
      '</div><div class="flex">' +
      btn("Start over", "restart", "rotate-ccw") +
      (g.previous ? btn("Undo match", "undo", "undo-2") : "") +
      '</div><div id="matches"></div>',
  );
  results();
  if (!g.candidates && !g.looking) send("search", [selected, $("#term").value]);
}
function playtime(i) {
  let seconds = total(i);
  if (state.playing === i && latest(i))
    seconds += Math.max(
      0,
      Math.floor(Date.now() / 1000) - latest(i) - sessions(i)[0][2],
    );
  return state.playing === i
    ? Math.floor(seconds / 3600) +
        "h " +
        String(Math.floor(seconds / 60) % 60).padStart(2, "0") +
        "m " +
        String(seconds % 60).padStart(2, "0") +
        "s"
    : duration(seconds);
}
setInterval(() => {
  if (state?.playing && $(".fact b"))
    $(".fact b").textContent = playtime(selected);
}, 500);
window.orbitPad = (key) => {
  if (!state || state.playing) return;
  document.body.classList.add("pad");
  if (key === "back") {
    if (dialog.open) closeDialog();
    else go("Library");
    return;
  }
  if (dialog.open && $(".full") && ["left", "right"].includes(key)) {
    gallery(shot + (key === "left" ? -1 : 1));
    return;
  }
  const library = !dialog.open && page === "Library" && game();
  if (library) {
    if (key === "favorite") return $(".controls [data-a=favorite]").click();
    if (key === "options") {
      edit();
      prefixLabel();
      return;
    }
    if (key === "menu") return go("Settings");
    if (key === "up" || key === "down") {
      padIndex = 0;
      const i = filtered.findIndex((g) => g.id === selected);
      choose(
        filtered[
          (i + (key === "up" ? -1 : 1) + filtered.length) % filtered.length
        ].id,
      );
      $(".controls button")?.focus();
      return;
    }
  }
  const scope = dialog.open ? dialog : $("section");
  const buttons = [
    ...scope.querySelectorAll(
      "button:not(:disabled),summary,input[type=checkbox],select",
    ),
  ].filter((b) => b.offsetWidth);
  if (!buttons.length) return;
  const focus = buttons.indexOf(document.activeElement);
  if (key === "accept") {
    const b = buttons[Math.max(0, focus)];
    if (b.tagName === "SELECT") {
      b.selectedIndex = (b.selectedIndex + 1) % b.options.length;
      b.dispatchEvent(new Event("change", { bubbles: true }));
    } else b.click();
    return;
  }
  if (!["left", "right", "up", "down"].includes(key)) return;
  padIndex =
    (Math.max(0, focus) +
      (["left", "up"].includes(key) ? -1 : 1) +
      buttons.length) %
    buttons.length;
  buttons[padIndex].focus({ preventScroll: true });
  buttons[padIndex].scrollIntoView({ block: "nearest" });
};
document.addEventListener("pointerdown", (e) => {
  document.body.classList.remove("pad");
  const b = e.target.closest("button");
  if (
    !b ||
    b.disabled ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  )
    return;
  const r = b.getBoundingClientRect();
  const pulse = document.createElement("i");
  pulse.className = "pulse";
  pulse.style.left = e.clientX - r.left + "px";
  pulse.style.top = e.clientY - r.top + "px";
  b.append(pulse);
  setTimeout(() => pulse.remove(), 450);
});
// Surface the action immediately, including for gamepad focus.
const hint = document.createElement("div");
hint.className = "hint";
document.body.append(hint);
function showHint(e) {
  const b = e.target.closest(
    ".controls .tool,footer .tool,#filters .tool,#brand .tool",
  );
  if (!b || !b.isConnected || dialog.open) return;
  const r = b.getBoundingClientRect();
  hint.textContent = b.getAttribute("aria-label") || b.title;
  hint.style.top = (r.top > 60 ? r.top - 37 : r.bottom + 7) + "px";
  hint.style.left =
    Math.max(
      8,
      Math.min(
        innerWidth - hint.offsetWidth - 8,
        r.left + r.width / 2 - hint.offsetWidth / 2,
      ),
    ) + "px";
  hint.classList.add("visible");
}
for (const event of ["pointerover", "focusin"])
  document.addEventListener(event, showHint);
for (const event of [
  "pointerout",
  "focusout",
  "pointerdown",
  "click",
  "scroll",
  "keydown",
])
  document.addEventListener(
    event,
    () => hint.classList.remove("visible"),
    true,
  );

function closeDialog() {
  if (!dialog.open) return;
  if (matchMedia("(prefers-reduced-motion:reduce)").matches) {
    dialog.close();
    return;
  }
  const a = dialog.animate(
    [
      { opacity: 1, transform: "none" },
      { opacity: 0, transform: "translateY(6px) scale(.985)" },
    ],
    { duration: 120, easing: "ease-in" },
  );
  a.onfinish = () => dialog.close();
}
dialog.addEventListener("cancel", (e) => {
  e.preventDefault();
  closeDialog();
});
window.orbitMotion = (opening) => {
  document.body.classList.toggle("leaving", !opening);
  if (opening) {
    document.body.classList.remove("arrive");
    void document.body.offsetHeight;
    document.body.classList.add("arrive");
  }
};
window.orbitMotion(true);
