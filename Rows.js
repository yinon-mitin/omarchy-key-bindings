.pragma library
.import "Resolve.js" as Resolve

// The binder's list: your own bindings and Omarchy's, as rows, and every change
// you can make to a row as a function from the current binds.json bindings to
// the new ones. Pure data in, pure data out: the panel only draws rows and
// hands the result to `omarchy-keys apply`.
//
// A row is { id, source: "own" | "system" | "disabled", keys, mask, key, label,
//            detail, bind?, entry?, movable, enabled }
//   own       a binding in binds.json (an `unbind` entry is "disabled", below)
//   system    a binding Omarchy or the user's config has, with its action when `--records` gave it
//   disabled  a system binding you switched off (an `unbind` entry)

function actionOf(entry) {
  if (!entry) return null
  if (entry.kind === "exec") return { type: "command", value: entry.arg }
  if (entry.kind === "lua") return { type: "lua", value: entry.arg }
  return null
}

function sameChord(a, b) { return a.mask === b.mask && a.key === b.key }

// own: the bindings of binds.json (normalized); system: Resolve.parseRecords or
// parsePrint entries. summary(action) -> string, passed in by the panel.
// builtins: [{ field, keys, label, desc }] (desc: the description its generated binding has), this project's own hotkey (settings.binderKeys).
// They are rows of yours that change a setting, not a binding in binds.json, and their
// generated bindings are hidden from the system list so each shows once.
function build(own, system, summary, builtins) {
  var rows = [], mine = [], disabled = [], i
  var hidden_desc = {}
  for (i = 0; i < (builtins || []).length; i++) {
    var bc = Resolve.parseCombo(builtins[i].keys)
    if (!bc) continue
    hidden_desc[builtins[i].desc || builtins[i].label] = true
    mine.push({ id: "builtin:" + builtins[i].field, source: "own", builtin: builtins[i].field, keys: builtins[i].keys, mask: bc.mask, key: bc.key,
                label: builtins[i].label, detail: summary(null), bind: null, movable: false, enabled: true })
  }
  var parsedOwn = []
  for (i = 0; i < own.length; i++) {
    var c = Resolve.parseCombo(own[i].keys)
    if (c) parsedOwn.push({ bind: own[i], mask: c.mask, key: c.key })
  }
  for (i = 0; i < parsedOwn.length; i++) {
    var p = parsedOwn[i], b = p.bind
    if (b.action.type === "unbind") {
      disabled.push({ id: "off:" + b.keys, source: "disabled", keys: b.keys, mask: p.mask, key: p.key, label: b.label, detail: "", bind: b, movable: false, enabled: false })
    } else {
      mine.push({ id: "own:" + b.keys, source: "own", keys: b.keys, mask: p.mask, key: p.key, label: b.label, detail: summary(b.action), bind: b, movable: true, enabled: b.enabled !== false })
    }
  }
  var sys = []
  for (i = 0; i < system.length; i++) {
    var e = system[i], hidden = e.desc === "Leave key capture" || hidden_desc[e.desc] === true   // our own capture submap's Escape and hotkeys
    for (var j = 0; j < parsedOwn.length; j++) {
      // Covered by something of yours: switched off, or replaced
      if (!hidden && sameChord(parsedOwn[j], e) && (parsedOwn[j].bind.action.type === "unbind" || parsedOwn[j].bind.enabled !== false)) { hidden = true; break }
    }
    if (hidden) continue
    sys.push({ id: "sys:" + e.keys + ":" + i, source: "system", keys: e.keys || "", mask: e.mask, key: e.key, label: e.desc, detail: "", entry: e, movable: !!actionOf(e), enabled: true })
  }
  return mine.concat(disabled, sys)
}

// What the same keys type on a US layout: searching "ыздше" in the Russian layout finds "split"
var RU = "йцукенгшщзхъфывапролджэячсмитьбю", EN = "qwertyuiop[]asdfghjkl;'zxcvbnm,."
function fromRussian(text) {
  var out = ""
  for (var i = 0; i < text.length; i++) {
    var at = RU.indexOf(text.charAt(i))
    out += at >= 0 ? EN.charAt(at) : text.charAt(i)
  }
  return out
}

function allWords(hay, q) {
  var words = q.split(/\s+/)
  for (var i = 0; i < words.length; i++) if (words[i] !== "" && hay.indexOf(words[i]) < 0) return false
  return true
}

function matches(row, query, chordText) {
  var q = String(query || "").trim().toLowerCase()
  if (!q) return true
  var hay = (row.label + " " + row.detail + " " + row.keys + " " + (chordText || "")).toLowerCase()
  return allWords(hay, q) || (/[а-яё]/.test(q) && allWords(hay, fromRussian(q)))
}

// filter: "all" | "mine" (own + disabled) | "system"
// chord: { mask, key } when the person pressed a shortcut to look it up: only rows on exactly that chord
function filter(rows, which, query, chordText, chord) {
  var out = []
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i]
    if (which === "mine" && r.source === "system") continue
    if (which === "system" && r.source !== "system") continue
    if (chord && !(r.mask === chord.mask && r.key === Resolve.normKey(chord.key))) continue
    if (matches(r, query, chordText ? chordText(r) : "")) out.push(r)
  }
  return out
}

// ---- changes ---------------------------------------------------------------

function without(binds, keys) { return binds.filter(function (b) { return b.keys !== keys }) }

// flags: { locked, repeating } of the original, from `hyprctl binds -j`, so a copied volume key keeps repeating
function flagsOf(flags) {
  var out = {}
  if (flags && flags.locked) out.locked = true
  if (flags && flags.repeating) out.repeating = true
  return out
}

function copyBind(row, keys, replace, flags, from) {
  var action = actionOf(row.entry)
  if (!action) return null
  var bind = { keys: keys, label: row.label, action: action, enabled: true, replace: !!replace }
  var f = flagsOf(flags)
  for (var k in f) bind[k] = f[k]
  if (from) bind.from = from
  return bind
}

// A system binding also on another chord. Null when its action is unknown.
function copyTo(binds, row, keys, replace, flags) {
  var bind = copyBind(row, keys, replace, flags, "")
  return bind ? without(binds, keys).concat([bind]) : null
}

// A system binding moved to another chord: the new one, and the old one switched off.
function moveTo(binds, row, keys, replace, flags) {
  var bind = copyBind(row, keys, replace, flags, row.keys)
  if (!bind) return null
  return without(without(binds, keys), row.keys).concat([bind, disableBind(row)])
}

function disableBind(row) { return { keys: row.keys, label: row.label, action: { type: "unbind", value: "" }, enabled: true, replace: false } }

function disable(binds, row) { return without(binds, row.keys).concat([disableBind(row)]) }

// Back to Omarchy's own binding on that chord.
function restore(binds, row) { return without(binds, row.keys) }

// An own binding on other keys; the same action.
function rekey(binds, row, keys, replace) {
  var next = []
  for (var i = 0; i < binds.length; i++) {
    if (binds[i].keys === keys) continue
    if (binds[i].keys === row.keys) {
      var copy = JSON.parse(JSON.stringify(binds[i]))
      copy.keys = keys
      copy.replace = !!replace
      next.push(copy)
    } else next.push(binds[i])
  }
  return next
}

// Deleting a moved binding also brings back the system binding it was moved from.
function remove(binds, row) {
  var out = without(binds, row.keys)
  if (row.bind && row.bind.from) out = without(out, row.bind.from)
  return out
}

function toggle(binds, row) {
  return binds.map(function (b) {
    if (b.keys !== row.keys) return b
    var copy = JSON.parse(JSON.stringify(b))
    copy.enabled = b.enabled === false
    return copy
  })
}

if (typeof module !== "undefined") {
  module.exports = { fromRussian: fromRussian, actionOf: actionOf, build: build, filter: filter, copyTo: copyTo, moveTo: moveTo, disable: disable, restore: restore, rekey: rekey, remove: remove, toggle: toggle }
}
