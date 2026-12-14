.pragma library

// Key chords: turn raw key events into the names Hyprland and `omarchy menu
// keybindings --print` use, and back into a label for the screen.
//
// Pure ES5, no Qt types: the panels pass in what Qt gave them (a scan code and
// the modifier flags), and tests/chord.test.js runs this file under node.
//
// A key is named by its XKB keycode (evdev code + 8), not by the symbol it
// types, so Super+Space is the same chord in the Russian layout as in English.

var SUPER = 1, SHIFT = 2, CTRL = 4, ALT = 8
var MOD_ORDER = [SUPER, SHIFT, CTRL, ALT]
var MOD_NAME = {}
MOD_NAME[SUPER] = "SUPER"; MOD_NAME[SHIFT] = "SHIFT"; MOD_NAME[CTRL] = "CTRL"; MOD_NAME[ALT] = "ALT"

// Qt::KeyboardModifier flag values. They are part of Qt's stable ABI.
var QT_SHIFT = 0x02000000, QT_CTRL = 0x04000000, QT_ALT = 0x08000000, QT_META = 0x10000000

// Modifier scan codes -> bit (left and right of each)
var MOD_CODES = { 37: CTRL, 105: CTRL, 50: SHIFT, 62: SHIFT, 64: ALT, 108: ALT, 133: SUPER, 134: SUPER }

// Scan code -> key name as `omarchy menu keybindings --print` spells it.
var KEYS = {
  9: "ESCAPE", 20: "MINUS", 21: "EQUAL", 22: "BACKSPACE", 23: "TAB",
  34: "BRACKETLEFT", 35: "BRACKETRIGHT", 36: "RETURN", 47: "SEMICOLON", 48: "APOSTROPHE",
  49: "GRAVE", 51: "BACKSLASH", 59: "COMMA", 60: "PERIOD", 61: "SLASH", 65: "SPACE",
  66: "CAPS_LOCK", 94: "LESS", 110: "HOME", 111: "UP", 112: "PRIOR", 113: "LEFT",
  114: "RIGHT", 115: "END", 116: "DOWN", 117: "NEXT", 118: "INSERT", 119: "DELETE",
  95: "F11", 96: "F12", 135: "MENU", 107: "PRINT",
  121: "XF86AudioMute", 122: "XF86AudioLowerVolume", 123: "XF86AudioRaiseVolume",
  124: "XF86PowerOff", 128: "XF86LaunchA", 150: "XF86Sleep", 171: "XF86AudioNext",
  172: "XF86AudioPlay", 173: "XF86AudioPrev", 225: "XF86Search", 232: "XF86MonBrightnessDown",
  233: "XF86MonBrightnessUp", 256: "XF86AudioMicMute", 599: "XF86DoNotDisturb"
}
;(function () {
  var digits = "1234567890"
  for (var i = 0; i < digits.length; i++) KEYS[10 + i] = digits.charAt(i)
  var rows = [["QWERTYUIOP", 24], ["ASDFGHJKL", 38], ["ZXCVBNM", 52]]
  for (var r = 0; r < rows.length; r++)
    for (var j = 0; j < rows[r][0].length; j++) KEYS[rows[r][1] + j] = rows[r][0].charAt(j)
  for (var f = 1; f <= 10; f++) KEYS[66 + f] = "F" + f
})()

// How a key is written on screen.
var PRETTY = {
  SPACE: "Space", RETURN: "Enter", ESCAPE: "Esc", TAB: "Tab", BACKSPACE: "Backspace",
  DELETE: "Delete", UP: "↑", DOWN: "↓", LEFT: "←", RIGHT: "→", HOME: "Home", END: "End",
  PRIOR: "Page Up", NEXT: "Page Down", INSERT: "Insert", MINUS: "-", EQUAL: "=",
  COMMA: ",", PERIOD: ".", SLASH: "/", SEMICOLON: ";", APOSTROPHE: "'", GRAVE: "`",
  BACKSLASH: "\\", BRACKETLEFT: "[", BRACKETRIGHT: "]", LESS: "<", CAPS_LOCK: "Caps Lock",
  MENU: "Menu", PRINT: "PrtSc"
}

var LABELS = {
  pc: { SUPER: "Super", SHIFT: "Shift", CTRL: "Ctrl", ALT: "Alt" },
  mac: { SUPER: "Cmd", SHIFT: "Shift", CTRL: "Ctrl", ALT: "Opt" }
}

function prettyKey(name) {
  if (!name) return ""
  if (PRETTY[name]) return PRETTY[name]
  if (/^XF86/i.test(name)) {
    var rest = name.replace(/^XF86/i, "")
    if (rest === rest.toUpperCase()) rest = rest.charAt(0) + rest.slice(1).toLowerCase()   // Omarchy prints XF86SLEEP
    return rest.replace(/([a-z])([A-Z])/g, "$1 $2")
  }
  if (/^CODE:/i.test(name)) return "Key " + name.slice(5)
  return name.length === 1 ? name : name.charAt(0) + name.slice(1).toLowerCase()
}

function modifierNames(mask) {
  var out = []
  for (var i = 0; i < MOD_ORDER.length; i++) if (mask & MOD_ORDER[i]) out.push(MOD_NAME[MOD_ORDER[i]])
  return out
}

// "SUPER SHIFT + K": the form `omarchy menu keybindings --print` and bindings.lua use.
function canonical(mask, key) {
  var mods = modifierNames(mask)
  if (!key) return mods.join(" ")
  return mods.length ? mods.join(" ") + " + " + key : key
}

// Parts for drawing a chord as separate key caps: ["Super", "Shift", "K"].
function parts(mask, key, style) {
  var names = LABELS[style] || LABELS.pc
  var out = modifierNames(mask).map(function (m) { return names[m] })
  if (key) out.push(prettyKey(key))
  return out
}

function label(mask, key, style) { return parts(mask, key, style).join(" + ") }

function maskFromQt(flags) {
  var mask = 0
  if (flags & QT_META) mask |= SUPER
  if (flags & QT_SHIFT) mask |= SHIFT
  if (flags & QT_CTRL) mask |= CTRL
  if (flags & QT_ALT) mask |= ALT
  return mask
}

// ---- live state ------------------------------------------------------------

function create() { return { codes: {}, mask: 0, extra: {} } }

function reset(state) { state.codes = {}; state.mask = 0 }

// Names for keys the table above lacks, read from the keymap the system uses
// (`xkbcli compile-keymap`): an XF86 key a new kernel or keyboard starts
// sending is named correctly without a release of this project.
// Returns { scanCode: "XF86Name" }.
function parseKeymap(text) {
  var codes = {}, out = {}, m
  var codeRe = /<([A-Za-z0-9_]+)>\s*=\s*(\d+)\s*;/g
  while ((m = codeRe.exec(text)) !== null) codes[m[1]] = parseInt(m[2], 10)
  var symRe = /key\s*<([A-Za-z0-9_]+)>\s*\{[^}]*?\[\s*([A-Za-z0-9_]+)/g
  while ((m = symRe.exec(text)) !== null) {
    if (/^XF86/.test(m[2]) && codes[m[1]] !== undefined && !KEYS[codes[m[1]]]) out[codes[m[1]]] = m[2]
  }
  return out
}

function codesMask(state) {
  var mask = 0
  for (var code in state.codes) mask |= MOD_CODES[code] || 0
  return mask
}

// A key went down. Returns { chord: true, mask, key, canonical } for a
// non-modifier key, or { chord: false, mask } when only a modifier moved.
// Qt's modifier flags at the press are the truth, which also covers modifiers
// that were already down when the window opened.
function press(state, scanCode, qtModifiers) {
  var bit = MOD_CODES[scanCode] || 0
  if (bit) state.codes[scanCode] = true
  state.mask = maskFromQt(qtModifiers || 0) | codesMask(state)
  if (bit) return { chord: false, mask: state.mask }
  var name = KEYS[scanCode] || (state.extra && state.extra[scanCode])
  var key = name || ("KEY" + scanCode)
  return { chord: true, mask: state.mask, key: key, code: scanCode, known: !!name, canonical: canonical(state.mask, key) }
}

function release(state, scanCode) {
  if (MOD_CODES[scanCode]) {
    delete state.codes[scanCode]
    state.mask = (state.mask & ~MOD_CODES[scanCode]) | codesMask(state)
  }
  return state.mask
}

// The bare Escape closes the checker; with any modifier it is just a chord.
function isBareEscape(result) { return !!result.chord && result.key === "ESCAPE" && result.mask === 0 }
function isBareEnter(result) { return !!result.chord && result.key === "RETURN" && result.mask === 0 }
function isBareBackspace(result) { return !!result.chord && result.key === "BACKSPACE" && result.mask === 0 }

// A chord that can be bound. Without a modifier only keys that type nothing qualify (F-keys, media
// keys, F6's Do Not Disturb): a binding on a bare letter, Space or Enter would steal it from every app.
function isBindable(result) {
  if (!result.chord) return false
  if (result.mask !== 0) return true
  return /^(F([1-9]|1[0-9]|2[0-4])|XF86.+|KEY[0-9]+|PRINT|MENU)$/.test(result.key)
}

if (typeof module !== "undefined") {
  module.exports = {
    SUPER: SUPER, SHIFT: SHIFT, CTRL: CTRL, ALT: ALT, KEYS: KEYS, MOD_CODES: MOD_CODES,
    QT_SHIFT: QT_SHIFT, QT_CTRL: QT_CTRL, QT_ALT: QT_ALT, QT_META: QT_META,
    prettyKey: prettyKey, modifierNames: modifierNames, canonical: canonical, parts: parts, label: label,
    maskFromQt: maskFromQt, parseKeymap: parseKeymap, create: create, reset: reset, press: press, release: release,
    isBareEscape: isBareEscape, isBareEnter: isBareEnter, isBareBackspace: isBareBackspace, isBindable: isBindable
  }
}
