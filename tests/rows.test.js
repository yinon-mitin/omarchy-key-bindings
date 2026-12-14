const assert = require("assert"), fs = require("fs"), path = require("path"), load = require("./load")
const R = load("Rows.js"), Res = load("Resolve.js"), C = load("Chord.js")
const system = Res.parseRecords(fs.readFileSync(path.join(__dirname, "fixtures", "records.txt"), "utf8"))
const summary = a => a.type + ":" + a.value

let rows = R.build([], system, summary)
assert.strictEqual(rows.length, system.length - 1, "all but our own capture Escape")
assert.ok(rows.every(r => r.source === "system"))
const term = rows.find(r => r.keys === "SUPER + RETURN")
assert.strictEqual(term.label, "Terminal"); assert.ok(term.movable)
assert.ok(!rows.find(r => r.label === "Universal copy").movable, "sendshortcut has no action to copy")

// disable
let binds = R.disable([], term)
assert.deepStrictEqual(binds, [{ keys: "SUPER + RETURN", label: "Terminal", action: { type: "unbind", value: "" }, enabled: true, replace: false }])
rows = R.build(binds, system, summary)
assert.strictEqual(rows[0].source, "disabled"); assert.ok(!rows.some(r => r.source === "system" && r.keys === "SUPER + RETURN"), "the system row is covered")
// restore
assert.deepStrictEqual(R.restore(binds, rows[0]), [])

// copy
const flags = { locked: true, repeating: true }
binds = R.copyTo([], term, "SUPER ALT + RETURN", false, flags)
assert.deepStrictEqual(binds[0].action, { type: "command", value: "omarchy-launch-terminal" })
assert.ok(binds[0].locked && binds[0].repeating && !binds[0].from)
assert.strictEqual(R.copyTo([], rows.find(r => r.label === "Universal copy"), "SUPER + F1", false), null)
const lua = system.find(r => r.kind === "lua")
assert.strictEqual(R.copyTo([], { entry: lua, label: lua.desc, keys: lua.keys }, "SUPER + F1", true)[0].action.type, "lua")

// move: the new binding, and the old one switched off, linked by `from`
binds = R.moveTo([], term, "SUPER + T", true, null)
assert.deepStrictEqual(binds.map(b => [b.keys, b.action.type]), [["SUPER + T", "command"], ["SUPER + RETURN", "unbind"]])
assert.strictEqual(binds[0].from, "SUPER + RETURN"); assert.strictEqual(binds[0].replace, true)
rows = R.build(binds, system, summary)
assert.deepStrictEqual(rows.slice(0, 2).map(r => r.source), ["own", "disabled"])
// deleting the moved binding brings the original back
assert.deepStrictEqual(R.remove(binds, rows[0]), [])

// rekey / toggle / remove on own bindings
const mine = [{ keys: "SUPER + Y", label: "YT", action: { type: "webapp", value: "https://youtube.com" }, enabled: true, replace: false }]
const moved = R.rekey(mine, R.build(mine, [], summary)[0], "SUPER + U", true)
assert.deepStrictEqual([moved[0].keys, moved[0].replace, moved[0].label], ["SUPER + U", true, "YT"])
assert.strictEqual(R.toggle(mine, { keys: "SUPER + Y" })[0].enabled, false)
assert.strictEqual(R.toggle(R.toggle(mine, { keys: "SUPER + Y" }), { keys: "SUPER + Y" })[0].enabled, true)
// a disabled own binding stops hiding the system one
const off = R.toggle([R.copyTo([], term, "SUPER + T", false)[0]], { keys: "SUPER + T" })
assert.strictEqual(R.build(off, system, summary)[0].enabled, false)
// an own binding on a system chord hides the system row; switched off it shows again
const over = [{ keys: "SUPER + RETURN", label: "mine", action: { type: "command", value: "x" }, enabled: true }]
assert.ok(!R.build(over, system, summary).some(r => r.source === "system" && r.keys === "SUPER + RETURN"))
assert.ok(R.build(R.toggle(over, { keys: "SUPER + RETURN" }), system, summary).some(r => r.source === "system" && r.keys === "SUPER + RETURN"))

// search and filter
rows = R.build(R.disable([], term), system, summary)
assert.ok(R.filter(rows, "all", "terminal").some(r => r.label === "Terminal"))
assert.ok(R.filter(rows, "mine", "").every(r => r.source !== "system"))
assert.ok(R.filter(rows, "system", "").every(r => r.source === "system"))
assert.strictEqual(R.filter(rows, "all", "zzzzz").length, 0)
assert.ok(R.filter(rows, "all", "super ret").length >= 1)                                   // words match in any order, in keys too
assert.ok(R.filter(rows, "all", "cmd", r => "Cmd + Space").length === rows.length)         // a chord label (Cmd/Opt names) is searchable
assert.strictEqual(R.fromRussian("ыздше"), "split")
assert.ok(R.filter(R.build([], system, summary), "all", "ыздше").some(r => r.label === "Toggle window split"))     // typed in the Russian layout
// this project's own hotkeys: shown once, as your rows, not as system rows
{
  const builtins = [{ field: "checkerKeys", keys: "SUPER SHIFT + K", label: "Key checker" }, { field: "binderKeys", keys: "SUPER SHIFT CTRL + K", label: "Key binder" }]
  const sys = system.concat([{ mask: C.SUPER | C.SHIFT, key: "K", keys: "SUPER SHIFT + K", desc: "Key checker", kind: "lua", arg: "hl.dsp.global(\"x\")", source: "system" }])
  const rs = R.build([], sys, a => a ? "x" : "Panel", builtins)
  assert.deepStrictEqual(rs.slice(0, 2).map(r => [r.builtin, r.source]), [["checkerKeys", "own"], ["binderKeys", "own"]])
  assert.strictEqual(rs.filter(r => r.label === "Key checker").length, 1)
  assert.ok(!rs[0].movable && rs[0].bind === null)
}
// Without --records (the flag went away) the list is built from --print: everything shows, nothing can be moved
{
  const printed = Res.parsePrint(fs.readFileSync(path.join(__dirname, "fixtures", "print.txt"), "utf8"))
  const rs = R.build([], printed, summary)
  assert.ok(rs.length > 100 && rs.every(r => r.source === "system" && r.movable === false))
  assert.strictEqual(R.disable([], rs[0])[0].action.type, "unbind")        // switching off still works
  assert.strictEqual(R.moveTo([], rs[0], "SUPER + F1", false, null), null)  // moving is refused, not guessed
}
// pressing a shortcut looks it up: exactly the rows on that chord, whatever case the key name has
{
  const rs = R.build([], system, summary)
  const hit = R.filter(rs, "all", "", null, { mask: C.SUPER, key: "SPACE" })
  assert.deepStrictEqual(hit.map(r => r.label), ["Omarchy menu"])
  assert.strictEqual(R.filter(rs, "all", "", null, { mask: C.SUPER | C.SHIFT | C.CTRL | C.ALT, key: "Q" }).length, 0)
  assert.ok(R.filter(rs, "all", "", null, { mask: 0, key: "XF86Sleep" }).length >= 1)                 // Omarchy prints XF86SLEEP
  assert.strictEqual(R.filter(rs, "system", "", null, { mask: C.SUPER, key: "K" })[0].label, "Keybindings")
}
console.log("rows ok")
