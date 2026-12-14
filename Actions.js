.pragma library

// What a binding can run, and how the binder talks about it.
// The data shapes match binds.json (see bin/omarchy-keys): { type, value, focus? }.

var TYPES = ["app", "webapp", "tui", "command", "panel"]

// Rank desktop apps for what was typed: name starts with it, a word of the name
// does, the name contains it, then the command or comment does.
function filterApps(apps, query) {
  var q = String(query || "").trim().toLowerCase()
  if (!q) return apps.slice(0, 300)
  var scored = []
  for (var i = 0; i < apps.length; i++) {
    var a = apps[i], name = String(a.name).toLowerCase(), score = 0
    if (name.indexOf(q) === 0) score = 4
    else if ((" " + name).indexOf(" " + q) >= 0) score = 3
    else if (name.indexOf(q) >= 0) score = 2
    else if (String(a.exec).toLowerCase().indexOf(q) >= 0 || String(a.comment || "").toLowerCase().indexOf(q) >= 0) score = 1
    if (score) scored.push({ app: a, score: score, i: i })
  }
  scored.sort(function (x, y) { return y.score - x.score || x.i - y.i })
  return scored.slice(0, 300).map(function (s) { return s.app })
}

// Shell plugins with a panel, ranked like apps; matches the name or the id.
// Each result gets a `comment`: the id, and `offLabel` when the plugin is switched off
// (saving the binding switches it on).
function filterPlugins(plugins, query, offLabel) {
  var q = String(query || "").trim().toLowerCase()
  var scored = []
  for (var i = 0; i < plugins.length; i++) {
    var p = plugins[i], name = String(p.name).toLowerCase(), id = String(p.id).toLowerCase(), score = 0
    if (!q) score = 1
    else if (name.indexOf(q) === 0) score = 4
    else if ((" " + name).indexOf(" " + q) >= 0) score = 3
    else if (name.indexOf(q) >= 0) score = 2
    else if (id.indexOf(q) >= 0) score = 1
    if (score) scored.push({ p: p, score: score, i: i })
  }
  scored.sort(function (x, y) { return y.score - x.score || x.i - y.i })
  return scored.slice(0, 300).map(function (s) {
    return { id: s.p.id, name: s.p.name, enabled: s.p.enabled !== false, comment: s.p.id + (s.p.enabled === false && offLabel ? " · " + offLabel : "") }
  })
}

// A plugin -> an action: toggles its panel.
function fromPlugin(plugin) {
  return { action: { type: "panel", value: plugin.id }, label: plugin.name }
}

function basename(command) {
  var first = String(command || "").trim().split(/\s+/)[0] || ""
  return first.split("/").pop()
}

// A desktop entry -> an action. Terminal apps run in the default terminal.
// `focus`: bring the window forward when the app is already open.
function fromApp(app, focus) {
  var pattern = app.wmClass || basename(app.exec)
  if (app.terminal) {
    var tui = { type: "tui", value: app.exec }
    if (focus) tui.focus = true
    return { action: tui, label: app.name, desktopId: app.id }
  }
  var action = { type: "launch", value: app.id }
  if (focus && pattern) action.focus = pattern.replace(/[.+*?^${}()|[\]\\]/g, "\\$&")
  return { action: action, label: app.name, desktopId: app.id }
}

function host(url) {
  var m = String(url).match(/^https?:\/\/([^\/?#]+)/i)
  return m ? m[1].replace(/^www\./, "") : String(url)
}

// Build the action for the three typed kinds.
function fromText(kind, text, focus) {
  var value = String(text || "").trim()
  if (!value) return null
  if (kind === "webapp") {
    if (!/^https?:\/\//i.test(value)) value = "https://" + value
    var web = { type: "webapp", value: value }
    if (focus) web.focus = true
    return { action: web, label: host(value) }
  }
  if (kind === "tui") {
    var t = { type: "tui", value: value }
    if (focus) t.focus = true
    return { action: t, label: basename(value) }
  }
  return { action: { type: "command", value: value }, label: basename(value) }
}

// One line for the list: "App · firefox.desktop", "Web app · youtube.com"
function summary(action, strings) {
  var s = strings || {}
  switch (action.type) {
    case "launch": return (s.app || "App") + " · " + action.value.replace(/\.desktop$/, "")
    case "tui": return (s.tui || "Terminal app") + " · " + action.value
    case "webapp": return (s.webapp || "Web app") + " · " + host(action.value)
    case "menu": return "Omarchy menu · " + action.value
    case "panel": return "Panel · " + action.value
    case "lua": return (s.system || "Omarchy action") + " · " + action.value.replace(/^hl\.dsp\./, "")
    case "unbind": return s.unbind || "Disabled"
    default: return (s.command || "Command") + " · " + action.value
  }
}

if (typeof module !== "undefined") {
  module.exports = { TYPES: TYPES, filterApps: filterApps, fromApp: fromApp, fromText: fromText, summary: summary, filterPlugins: filterPlugins, fromPlugin: fromPlugin, host: host, basename: basename }
}
