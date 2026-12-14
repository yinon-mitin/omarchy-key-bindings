const assert = require("assert"), load = require("./load")
const C = load("Chord.js")

// scan codes: Space 65, Return 36, Esc 9, K 45, Super_L 133, Shift_L 50
const kb = (ctx, code, mods) => C.press(ctx, code, mods)
let s = C.create()

// Super+Space
let r = kb(s, 133, C.QT_META); assert.strictEqual(r.chord, false); assert.strictEqual(r.mask, C.SUPER)
r = kb(s, 65, C.QT_META)
assert.strictEqual(r.canonical, "SUPER + SPACE")
assert.strictEqual(C.label(r.mask, r.key, "pc"), "Super + Space")
assert.strictEqual(C.label(r.mask, r.key, "mac"), "Cmd + Space")

// Super+Shift+K, modifiers already held before the window opened (Qt flags only)
s = C.create()
r = kb(s, 45, C.QT_META | C.QT_SHIFT)
assert.strictEqual(r.canonical, "SUPER SHIFT + K")

// ALT is shown as Opt in mac style
assert.strictEqual(C.label(C.ALT, "F", "mac"), "Opt + F")

// Releasing a modifier drops it
s = C.create(); kb(s, 133, C.QT_META); kb(s, 50, C.QT_META | C.QT_SHIFT)
C.release(s, 50); assert.strictEqual(s.mask, C.SUPER)
C.release(s, 133); assert.strictEqual(s.mask, 0)

// Bare Escape closes; Super+Escape is a chord
s = C.create(); r = kb(s, 9, 0); assert.ok(C.isBareEscape(r))
s = C.create(); kb(s, 133, C.QT_META); r = kb(s, 9, C.QT_META); assert.ok(!C.isBareEscape(r)); assert.strictEqual(r.canonical, "SUPER + ESCAPE")

// Bare Enter copies; Super+Enter is a chord
s = C.create(); r = kb(s, 36, 0); assert.ok(C.isBareEnter(r))
s = C.create(); r = kb(s, 36, C.QT_META); assert.ok(!C.isBareEnter(r)); assert.strictEqual(r.canonical, "SUPER + RETURN"); assert.strictEqual(C.label(r.mask, r.key), "Super + Enter")

// Letters and digits, whatever the layout: the code decides
s = C.create(); assert.strictEqual(kb(s, 24, 0).key, "Q"); assert.strictEqual(kb(s, 10, 0).key, "1"); assert.strictEqual(kb(s, 19, 0).key, "0")
assert.strictEqual(kb(s, 52, 0).key, "Z"); assert.strictEqual(kb(s, 58, 0).key, "M"); assert.strictEqual(kb(s, 38, 0).key, "A")
assert.strictEqual(kb(s, 67, 0).key, "F1"); assert.strictEqual(kb(s, 76, 0).key, "F10"); assert.strictEqual(kb(s, 95, 0).key, "F11")

// Unknown code is reported, not guessed
r = kb(C.create(), 250, 0); assert.strictEqual(r.known, false); assert.strictEqual(r.key, "KEY250")

// Arrow, punctuation labels
assert.strictEqual(C.label(C.SUPER, "LEFT"), "Super + ←")
assert.strictEqual(C.label(C.SUPER | C.SHIFT, "COMMA"), "Super + Shift + ,")
assert.strictEqual(C.label(0, "XF86AudioMute"), "Audio Mute")
console.log("chord ok")

// F6 on this MacBook sends code 599
{
  const st = C.create(); const r = C.press(st, 599, 0)
  assert.strictEqual(r.key, "XF86DoNotDisturb"); assert.ok(r.known)
  // a code the table lacks is named from the system keymap
  const map = C.parseKeymap("xkb_keycodes {\n <MUTE> = 121;\n <I777> = 777;\n};\nxkb_symbols {\n key <I777> { [ XF86Fancy ] };\n key <MUTE> { [ XF86AudioMute ] };\n};")
  assert.deepStrictEqual(map, { 777: "XF86Fancy" })
  st.extra = map; assert.strictEqual(C.press(st, 777, 0).key, "XF86Fancy")
  assert.strictEqual(C.press(C.create(), 778, 0).known, false)
  console.log("chord extras ok")
}
assert.strictEqual(C.label(0, "XF86SLEEP"), "Sleep"); assert.strictEqual(C.label(0, "CODE:150"), "Key 150")

// Bare Backspace is the "delete this shortcut" key; only keys that type nothing can be bound without a modifier
{
  let st = C.create()
  assert.ok(C.isBareBackspace(C.press(st, 22, 0)))
  st = C.create(); assert.ok(!C.isBareBackspace(C.press(st, 22, C.QT_META)))
  const bindable = (code, mods) => C.isBindable(C.press(C.create(), code, mods))
  assert.ok(!bindable(38, 0), "a bare A"); assert.ok(!bindable(65, 0), "a bare Space"); assert.ok(!bindable(36, 0), "a bare Enter"); assert.ok(!bindable(113, 0), "a bare arrow")
  assert.ok(bindable(65, C.QT_META), "Super+Space"); assert.ok(bindable(38, C.QT_SHIFT), "Shift+A is still a modified chord")
  assert.ok(bindable(67, 0), "a bare F1"); assert.ok(bindable(599, 0), "a bare Do Not Disturb"); assert.ok(bindable(250, 0), "an unknown media code")
  console.log("chord bindable ok")
}
