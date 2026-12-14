.pragma library

// Which bindings exist, and what a chord is bound to.
//
// Three sources, strongest first:
//   own     ~/.config/omarchy/keys/binds.json   (what the binder saved)
//   print   `omarchy menu keybindings --print`  (Omarchy's own list, Lua binds included)
//   hypr    `hyprctl binds -j`                  (only what has a description)
//
// A source that could not be read is `null`, and the answer for a chord is then
// "unknown", never "free": the panel must not claim nothing is bound just
// because a command changed its output.

var SUPER = 1, SHIFT = 2, CTRL = 4, ALT = 8

var MOD_WORD = {
  SUPER: SUPER, WIN: SUPER, LOGO: SUPER, MOD4: SUPER, SHIFT: SHIFT,
  CTRL: CTRL, CONTROL: CTRL, ALT: ALT, OPT: ALT, MOD1: ALT
}

var KEY_ALIAS = {
  ENTER: "RETURN", ESC: "ESCAPE", PAGEUP: "PRIOR", PAGE_UP: "PRIOR", PAGEDOWN: "NEXT",
  PAGE_DOWN: "NEXT", "~": "GRAVE", "`": "GRAVE", ",": "COMMA", ".": "PERIOD", "/": "SLASH",
  "-": "MINUS", "=": "EQUAL", ";": "SEMICOLON", "'": "APOSTROPHE", "\\": "BACKSLASH",
  "[": "BRACKETLEFT", "]": "BRACKETRIGHT", "<": "LESS", CAPSLOCK: "CAPS_LOCK", DEL: "DELETE",
  BKSP: "BACKSPACE", PRIOR: "PRIOR", PGUP: "PRIOR", PGDN: "NEXT"
}

// Upper case for everything: Hyprland takes key names in any case, and Omarchy
// prints XF86Sleep as XF86SLEEP.
function normKey(name) {
  var key = String(name || "").trim()
  var upper = key.toUpperCase()
  return KEY_ALIAS[upper] || KEY_ALIAS[key] || upper
}

function parseMods(text) {
  var mask = 0
  var words = String(text || "").trim().split(/[\s,+&]+/)
  for (var i = 0; i < words.length; i++) mask |= MOD_WORD[words[i].toUpperCase()] || 0
  return mask
}

// "SUPER SHIFT + F" / "SUPER + ALT + T" / "SUPER + ~" / "F1" -> { mask, key } or null.
// Leading modifier words are the mask; whatever is left is the key.
function parseCombo(text) {
  var tokens = String(text || "").trim().split(/[\s+]+/).filter(function (t) { return t !== "" })
  var mask = 0
  while (tokens.length > 1 && MOD_WORD[tokens[0].toUpperCase()]) mask |= MOD_WORD[tokens.shift().toUpperCase()]
  if (!tokens.length) return null
  return { mask: mask, key: normKey(tokens.join(" ")) }
}

// Output of `omarchy menu keybindings --print`:
//   SUPER SHIFT + F      → File manager
//   SUPER + W / SUPER + Q → Close window
// Returns [] when nothing in the text looks like a binding.
function parsePrint(text) {
  var out = []
  var lines = String(text || "").split("\n")
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i]
    var arrow = line.indexOf("→")
    var skip = 1
    if (arrow < 0) { arrow = line.indexOf("->"); skip = 2 }
    if (arrow < 0) continue
    var desc = line.slice(arrow + skip).trim()
    var combos = line.slice(0, arrow).split(" / ")
    for (var c = 0; c < combos.length; c++) {
      var combo = parseCombo(combos[c])
      if (combo && desc) out.push({ mask: combo.mask, key: combo.key, keys: combos[c].replace(/\s+/g, " ").trim(), desc: desc, kind: "", arg: "", source: "print" })
    }
  }
  return out
}

// Output of `omarchy menu keybindings --records`: the same lines with the action
// after tabs, `KEYS → description<TAB>exec|lua|sendshortcut<TAB>command or Lua`.
// Not documented, so everything that needs it must work without it: an empty
// result means "use parsePrint and offer no moving or copying"; an entry with kind "" is listed without an action.
function parseRecords(text) {
  var out = []
  var lines = String(text || "").split("\n")
  for (var i = 0; i < lines.length; i++) {
    var cols = lines[i].split("\t")
    if (cols.length < 3) continue
    var arrow = cols[0].indexOf("→")
    if (arrow < 0) continue
    var desc = cols[0].slice(arrow + 1).trim()
    var kind = cols[1].trim(), arg = cols.slice(2).join("\t").trim()
    // A binding whose action Omarchy cannot read has empty columns: it is listed, but cannot be copied
    if (!desc || (kind !== "" && kind !== "exec" && kind !== "lua" && kind !== "sendshortcut") || (kind !== "" && !arg)) continue
    var combos = cols[0].slice(0, arrow).split(" / ")
    for (var c = 0; c < combos.length; c++) {
      var combo = parseCombo(combos[c])
      if (combo) out.push({ mask: combo.mask, key: combo.key, keys: combos[c].replace(/\s+/g, " ").trim(), desc: desc, kind: kind, arg: arg, source: "system" })
    }
  }
  return out
}

// Hyprland's modmask bits
function maskFromHypr(modmask) {
  var mask = 0
  if (modmask & 64) mask |= SUPER
  if (modmask & 1) mask |= SHIFT
  if (modmask & 4) mask |= CTRL
  if (modmask & 8) mask |= ALT
  return mask
}

// Output of `hyprctl binds -j`. Only the default submap, and only binds that
// carry a description: a Lua bind's dispatcher is not readable from here.
function parseBinds(text) {
  var list
  try { list = JSON.parse(text) } catch (e) { return null }
  if (!Array.isArray(list)) return null
  var out = []
  for (var i = 0; i < list.length; i++) {
    var b = list[i]
    if (!b || b.catch_all || b.mouse || (b.submap && b.submap !== "")) continue
    if (!b.key || !(b.has_description || b.description)) continue
    out.push({ mask: maskFromHypr(b.modmask | 0), key: normKey(b.key), desc: String(b.description), source: "hypr" })
  }
  return out
}

// `hyprctl binds -j` -> { "mask|KEY": { locked, repeating } }: how a binding behaves,
// so a copied volume key still repeats and a copied hardware key still works when locked.
function parseFlags(text) {
  var list, out = {}
  try { list = JSON.parse(text) } catch (e) { return out }
  if (!Array.isArray(list)) return out
  for (var i = 0; i < list.length; i++) {
    var b = list[i]
    if (!b || b.catch_all || b.mouse || (b.submap && b.submap !== "") || !b.key) continue
    out[maskFromHypr(b.modmask | 0) + "|" + normKey(b.key)] = { locked: !!b.locked, repeating: !!b["repeat"] }
  }
  return out
}

// binds.json (the binder's file) -> entries
function parseOwn(text) {
  var doc
  try { doc = JSON.parse(text) } catch (e) { return null }
  if (!doc || !Array.isArray(doc.binds)) return null
  var out = []
  for (var i = 0; i < doc.binds.length; i++) {
    var b = doc.binds[i]
    var combo = b && parseCombo(b.keys)
    if (!combo || b.enabled === false) continue
    out.push({ mask: combo.mask, key: combo.key, desc: String(b.label || (b.action && b.action.value) || ""), source: "own" })
  }
  return out
}

// sources: { own: [...]|null, print: [...]|null, hypr: [...]|null }
// -> { state: "bound"|"free"|"unknown", items: [{ desc, source }] }
function lookup(sources, mask, key) {
  var want = normKey(key)
  var items = [], seen = {}
  var order = ["own", "print", "hypr"]
  for (var s = 0; s < order.length; s++) {
    var list = sources[order[s]]
    if (!list) continue
    for (var i = 0; i < list.length; i++) {
      var e = list[i]
      if (e.mask === mask && e.key === want && !seen[e.desc]) { seen[e.desc] = true; items.push({ desc: e.desc, source: e.source }) }
    }
  }
  if (items.length) return { state: "bound", items: items }
  // `own` alone is not the whole picture: the system list must have been readable.
  var systemReadable = (sources.print && sources.print.length > 0) || (sources.hypr && sources.hypr.length > 0)
  return { state: systemReadable ? "free" : "unknown", items: [] }
}

if (typeof module !== "undefined") {
  module.exports = {
    normKey: normKey, parseCombo: parseCombo, parsePrint: parsePrint, parseRecords: parseRecords, parseBinds: parseBinds, parseFlags: parseFlags,
    parseOwn: parseOwn, lookup: lookup, maskFromHypr: maskFromHypr
  }
}
