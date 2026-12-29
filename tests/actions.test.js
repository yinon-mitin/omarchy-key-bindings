const assert = require("assert"), load = require("./load")
const A = load("Actions.js")
const apps = [
  { id: "firefox.desktop", name: "Firefox", exec: "firefox", wmClass: "firefox", terminal: false },
  { id: "org.gnome.Nautilus.desktop", name: "Files", exec: "nautilus", comment: "Browse files", terminal: false },
  { id: "btop.desktop", name: "btop++", exec: "btop", terminal: true },
  { id: "telegram.desktop", name: "Telegram Desktop", exec: "Telegram", wmClass: "org.telegram.desktop", terminal: false },
]
assert.strictEqual(A.filterApps(apps, "").length, 4)
assert.deepStrictEqual(A.filterApps(apps, "fi").map(a => a.id), ["firefox.desktop", "org.gnome.Nautilus.desktop"])  // prefix first, then comment match
assert.strictEqual(A.filterApps(apps, "desk")[0].id, "telegram.desktop")                                            // word prefix
assert.strictEqual(A.filterApps(apps, "zzz").length, 0)

assert.deepStrictEqual(A.fromApp(apps[0], true), { action: { type: "launch", value: "firefox.desktop", focus: "^firefox$" }, label: "Firefox", desktopId: "firefox.desktop" })
assert.deepStrictEqual(A.fromApp(apps[0], false).action, { type: "launch", value: "firefox.desktop" })
assert.strictEqual(A.fromApp(apps[3], true).action.focus, "^(telegram|org\\.telegram\\.desktop)$")   // dots escaped for the focus regex
assert.deepStrictEqual(A.fromApp(apps[2], true).action, { type: "tui", value: "btop", focus: true })   // Terminal=true runs in the terminal

// The focus pattern, matched the way omarchy-launch-or-focus does it: against a window's class or title.
function finds(app, text) {
  return new RegExp("\\b" + A.fromApp(app, true).action.focus + "\\b", "i").test(text)
}
// StartupWMClass is the X11 name; on Wayland the window is usually named after the desktop file
const telegram = { id: "org.telegram.desktop.desktop", exec: "Telegram --", wmClass: "TelegramDesktop" }
assert.ok(finds(telegram, "org.telegram.desktop"), "Wayland class is the desktop file name")
assert.ok(finds(telegram, "TelegramDesktop"), "X11 class is StartupWMClass")
assert.ok(finds({ id: "org.qbittorrent.qBittorrent.desktop", exec: "qbittorrent", wmClass: "qbittorrent" }, "org.qbittorrent.qBittorrent"))
assert.ok(finds({ id: "org.gnome.Nautilus.desktop", exec: "nautilus" }, "nautilus"), "no StartupWMClass: the program name still counts")
assert.ok(finds({ id: "org.gnome.Papers.desktop", exec: "env GSK_RENDERER=gl papers" }, "org.gnome.Papers"))
// A window that only mentions the app in its title is not the app
assert.ok(!finds(telegram, "How to install org.telegram.desktop - Chromium"))
assert.ok(!finds({ id: "obsidian.desktop", exec: "obsidian", wmClass: "obsidian" }, "obsidian notes - foot"))

assert.deepStrictEqual(A.fromText("webapp", "youtube.com", true), { action: { type: "webapp", value: "https://youtube.com", focus: true }, label: "youtube.com" })
assert.strictEqual(A.fromText("tui", "lazydocker", false).label, "lazydocker")
assert.deepStrictEqual(A.fromText("command", "notify-send hi", false).action, { type: "command", value: "notify-send hi" })
assert.strictEqual(A.fromText("command", "   ", false), null)
assert.strictEqual(A.summary({ type: "launch", value: "firefox.desktop" }), "App · firefox")
assert.strictEqual(A.summary({ type: "webapp", value: "https://www.youtube.com/x" }), "Web app · youtube.com")
const plugins = [
  { id: "yinon.translate", name: "Translator", enabled: true },
  { id: "yinon.keygen", name: "Key generator", enabled: false },
  { id: "omarchy.emojis", name: "Emojis", enabled: true },
]
assert.strictEqual(A.filterPlugins(plugins, "").length, 3)
assert.deepStrictEqual(A.filterPlugins(plugins, "trans").map(p => p.id), ["yinon.translate"])
assert.deepStrictEqual(A.filterPlugins(plugins, "yinon").map(p => p.id), ["yinon.translate", "yinon.keygen"])   // the id matches too
assert.strictEqual(A.filterPlugins(plugins, "key", "off")[0].comment, "yinon.keygen · off")                     // a switched-off plugin says so
assert.strictEqual(A.filterPlugins(plugins, "emo", "off")[0].comment, "omarchy.emojis")
assert.deepStrictEqual(A.fromPlugin(plugins[0]), { action: { type: "panel", value: "yinon.translate" }, label: "Translator" })
assert.strictEqual(A.summary({ type: "panel", value: "yinon.translate" }), "Panel · yinon.translate")
console.log("actions ok")
