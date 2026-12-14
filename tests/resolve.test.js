const assert = require("assert"), fs = require("fs"), path = require("path"), load = require("./load")
const R = load("Resolve.js"), C = load("Chord.js")
const fx = n => fs.readFileSync(path.join(__dirname, "fixtures", n), "utf8")

// combos
assert.deepStrictEqual(R.parseCombo("SUPER SHIFT + F"), { mask: C.SUPER | C.SHIFT, key: "F" })
assert.deepStrictEqual(R.parseCombo("SUPER + ~"), { mask: C.SUPER, key: "GRAVE" })
assert.deepStrictEqual(R.parseCombo("Super+Enter"), { mask: C.SUPER, key: "RETURN" })
assert.deepStrictEqual(R.parseCombo("F1"), { mask: 0, key: "F1" })
assert.deepStrictEqual(R.parseCombo("ALT + TAB"), { mask: C.ALT, key: "TAB" })
assert.strictEqual(R.parseCombo(""), null)

// the real output of this machine
const print = R.parsePrint(fx("print.txt"))
assert.ok(print.length > 100, "parsed " + print.length)
const by = (mask, key) => R.lookup({ own: [], print, hypr: null }, mask, key)
assert.strictEqual(by(C.SUPER, "K").items[0].desc, "Keybindings")
assert.strictEqual(by(C.SUPER, "SPACE").items[0].desc, "Omarchy menu")
assert.strictEqual(by(C.SUPER, "RETURN").items[0].desc, "Terminal")
assert.strictEqual(by(C.SUPER, "ESCAPE").items[0].desc, "System menu")
// "SUPER + W / SUPER + Q  → Close window": both halves
assert.strictEqual(by(C.SUPER, "W").items[0].desc, "Close window")
assert.strictEqual(by(C.SUPER, "Q").items[0].desc, "Close window")
// a chord nothing uses is free, with a readable list
assert.strictEqual(by(C.SUPER | C.CTRL | C.SHIFT | C.ALT, "Q").state, "free")

// unreadable: never claim "free"
assert.strictEqual(R.lookup({ own: [], print: [], hypr: null }, C.SUPER, "Z").state, "unknown")
assert.strictEqual(R.lookup({ own: null, print: null, hypr: null }, C.SUPER, "Z").state, "unknown")
assert.strictEqual(R.parsePrint("garbage with no arrows").length, 0)

// own binds win and are listed first
const own = R.parseOwn(JSON.stringify({ schema: 1, binds: [{ keys: "SUPER + ALT + T", label: "Telegram", action: { type: "launch", value: "telegram-desktop" } }, { keys: "SUPER + B", label: "off", enabled: false }] }))
assert.strictEqual(own.length, 1)
const hit = R.lookup({ own, print, hypr: null }, C.SUPER | C.ALT, "T")
assert.strictEqual(hit.items[0].desc, "Telegram"); assert.strictEqual(hit.items[0].source, "own")
assert.strictEqual(R.parseOwn("{bad json"), null)

// hyprctl binds -j fallback
const hypr = R.parseBinds(fx("binds.json"))
assert.ok(Array.isArray(hypr) && hypr.length > 0)
assert.strictEqual(R.parseBinds("nope"), null)
assert.strictEqual(R.maskFromHypr(64 | 1), C.SUPER | C.SHIFT)
console.log("resolve ok")

// records: the action behind each binding
{
  const recs = R.parseRecords(fx("records.txt"))
  assert.ok(recs.length > 100, "records " + recs.length)
  const find = (m, k) => recs.find(r => r.mask === m && r.key === k)
  assert.deepStrictEqual([find(C.SUPER, "RETURN").kind, find(C.SUPER, "RETURN").arg], ["exec", "omarchy-launch-terminal"])
  assert.strictEqual(find(C.SUPER, "F").kind, "lua")
  assert.ok(find(C.SUPER, "Q").arg.startsWith("hl.dsp."), "second half of 'SUPER + W / SUPER + Q'")
  assert.strictEqual(R.parseRecords("SUPER + A → x").length, 0)       // no action columns: not records
  assert.strictEqual(R.parseRecords("").length, 0)
  console.log("records ok")
}
// XF86 names match whatever case they are printed in
assert.strictEqual(R.lookup({ own: [], print: R.parsePrint("XF86SLEEP    → Toggle silencing notifications"), hypr: null }, 0, "XF86Sleep").items[0].desc, "Toggle silencing notifications")
{
  const flags = R.parseFlags(JSON.stringify([{ modmask: 0, key: "XF86AudioRaiseVolume", locked: true, repeat: true, submap: "" }, { modmask: 64, key: "K", locked: false, repeat: false, submap: "" }, { modmask: 0, key: "ESCAPE", submap: "yinon_capture" }]))
  assert.deepStrictEqual(flags["0|XF86AUDIORAISEVOLUME"], { locked: true, repeating: true })
  assert.strictEqual(Object.keys(flags).length, 2)
  assert.deepStrictEqual(R.parseFlags("nope"), {})
  assert.strictEqual(R.parsePrint("SUPER + K → Keybindings")[0].keys, "SUPER + K")
}
