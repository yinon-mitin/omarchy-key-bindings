import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "Chord.js" as Chord
import "Resolve.js" as Resolve
import "Actions.js" as Actions
import "Rows.js" as Rows

// Key bindings: every shortcut of the desktop, Omarchy's and yours, in one list.
// Search by typing, Enter on a row for what you can do with it: move it to other
// keys, bind it to a second shortcut, switch it off, bring it back; and for your
// own bindings change the keys or the action, turn them off or delete them.
//
//   list     rows, search, filter
//   menu     what to do with the selected row
//   capture  press the shortcut (keys are captured, see Capture.qml)
//   confirm  the new shortcut, what it replaces; Enter applies
//   action   what a new or edited binding runs
//
// Changes pipe the whole document to `omarchy-keys apply --stdin`, which
// validates it, writes ~/.config/omarchy/keys/binds.json and the generated
// Hyprland Lua, reloads Hyprland and rolls back if Hyprland rejects it. This
// panel never writes a Hyprland file itself.
Item {
  id: root

  property var shell: null
  property var manifest: null
  property bool opened: false

  Theme { id: themeProvider }
  readonly property var theme: themeProvider.theme

  // ---- state ------------------------------------------------------------------

  property string step: "list"       // list | menu | capture | confirm | action
  property var binds: []             // binds.json
  property var settings: ({})
  property string labels: "mac"

  property var printed: null           // Resolve.parsePrint(...)  (null until read)
  property var records: null         // Resolve.parseRecords(...) (null until read, [] when unsupported)
  property var hypr: null            // Resolve.parseBinds(...)
  property var flags: ({})           // Resolve.parseFlags(...)

  property string filterName: "all"  // all | mine | system
  property string search: ""
  property var chordSearch: null     // { mask, key }: a shortcut pressed to see what it is bound to
  property int sel: 0
  property int menuSel: 0

  // What is being done: { mode: "new" | "move" | "copy" | "rekey" | "edit", row }
  property var job: null
  property var chord: null           // { mask, key, canonical } of the new shortcut
  property string kind: "app"
  property string query: ""
  property int appIdx: 0
  property bool focusOpen: true
  property var apps: null
  property var plugins: null         // shell plugins with a panel: [{ id, name, enabled }]
  property string message: ""
  property bool messageBad: false
  property bool busy: false

  readonly property var kinds: ["app", "webapp", "tui", "command", "panel"]
  readonly property var filters: ["all", "mine", "system"]
  readonly property var shownApps: root.kind === "app" && root.apps ? Actions.filterApps(root.apps, root.query)
    : root.kind === "panel" && root.plugins ? Actions.filterPlugins(root.plugins, root.query, root.tr("action.off", "off")) : []
  readonly property bool listKind: root.kind === "app" || root.kind === "panel"

  function tr(key, fallback) { return root.theme.tr(key, fallback) }
  function chordLabel(mask, key) { return Chord.label(mask, key, root.labels) }

  readonly property var systemEntries: root.records && root.records.length > 0 ? root.records : (root.printed || [])
  readonly property bool ready: root.records !== null && root.printed !== null
  readonly property bool actionsKnown: root.records !== null && root.records.length > 0

  // This tool's own hotkey: shown as your rows; changing one changes a setting
  readonly property var builtins: [
    { field: "binderKeys", keys: root.settings.binderKeys || "SUPER SHIFT CTRL + K", desc: "Key binder", label: root.tr("builtin.binder", "Key bindings panel") }
  ]

  readonly property var rows: Rows.build(root.binds, root.systemEntries, function (a) {
    if (!a) return root.tr("builtin.detail", "Opens this tool: change the keys here")
    return Actions.summary(a, { app: root.tr("type.app", "App"), webapp: root.tr("type.webapp", "Web app"), tui: root.tr("type.tui", "Terminal app"), command: root.tr("type.command", "Command") })
  }, root.builtins)
  readonly property var shown: Rows.filter(root.rows, root.filterName, root.search, function (r) { return root.chordLabel(r.mask, r.key) }, root.chordSearch)
  readonly property var current: root.shown.length > 0 ? root.shown[Math.max(0, Math.min(root.sel, root.shown.length - 1))] : null

  // What the chosen chord is bound to today. Omarchy's own list includes your bindings.
  readonly property var conflict: root.chord
    ? Resolve.lookup({ own: [], print: root.printed, hypr: root.hypr }, root.chord.mask, root.chord.key)
    : null
  readonly property bool replacing: !!(root.conflict && root.conflict.state === "bound")

  // The line under a new shortcut. One binding, every part read from `conflict` itself,
  // so it can never see a half-updated pair of properties.
  readonly property string conflictText: {
    var c = root.conflict
    if (!c) return ""
    if (c.state === "bound" && c.items && c.items.length > 0)
      return root.tr("conflict", "Already used by: %1 — it will be replaced").replace("%1", c.items[0].desc)
    return c.state === "free" ? root.tr("free", "This shortcut is free") : root.tr("conflict.unknown", "Can't tell whether this shortcut is taken")
  }

  function say(text, bad) {
    root.message = text
    root.messageBad = !!bad
    messageTimer.restart()
  }
  Timer { id: messageTimer; interval: 4000; onTriggered: root.message = "" }

  // ---- data -------------------------------------------------------------------

  function reload() {
    ownProc.running = false; ownProc.running = true
    printProc.running = false; printProc.running = true
    recordsProc.running = false; recordsProc.running = true
    hyprProc.running = false; hyprProc.running = true
  }

  Process {
    id: ownProc
    command: ["sh", "-c", 'cat "${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/keys/binds.json" 2>/dev/null']
    stdout: StdioCollector {
      onStreamFinished: {
        var doc = ({})
        try { doc = JSON.parse(text) } catch (e) {}
        root.binds = Array.isArray(doc.binds) ? doc.binds.filter(function (b) { return b && b.action && b.keys }) : []
        root.settings = doc.settings || ({})
        root.labels = root.settings.labels === "pc" ? "pc" : "mac"
      }
    }
  }
  Process {
    id: printProc
    command: ["omarchy", "menu", "keybindings", "--print"]
    stdout: StdioCollector { onStreamFinished: root.printed = Resolve.parsePrint(text) }
  }
  // Not documented by Omarchy: with it the list knows each binding's action. Without it
  // (the flag went away, the format changed) the list still shows everything, and the
  // actions that need it are not offered.
  Process {
    id: recordsProc
    command: ["omarchy-menu-keybindings", "--records"]
    stdout: StdioCollector { onStreamFinished: root.records = Resolve.parseRecords(text) }
    onExited: function(code) { if (code !== 0 && root.records === null) root.records = [] }
  }
  Process {
    id: hyprProc
    command: ["hyprctl", "binds", "-j"]
    stdout: StdioCollector {
      onStreamFinished: { root.hypr = Resolve.parseBinds(text); root.flags = Resolve.parseFlags(text) }
    }
  }
  // The command line tool ships inside the plugin folder (bin/omarchy-keys); $OMARCHY_KEYS overrides it,
  // and the copy install.sh links into ~/.local/bin is the last resort.
  readonly property string cli: String(Qt.resolvedUrl("bin/omarchy-keys")).replace(/^(file|qs):\/\//, "")
  readonly property string cliPick: 'k=; for c in "$OMARCHY_KEYS" "$1" "$HOME/.local/bin/omarchy-keys"; do [ -x "$c" ] && { k=$c; break; }; done; shift; '
  Process {
    id: appsProc
    command: ["sh", "-c", root.cliPick + 'exec "$k" apps', "sh", root.cli]
    stdout: StdioCollector {
      onStreamFinished: { try { root.apps = JSON.parse(text) } catch (e) { root.apps = [] } }
    }
  }
  Process {
    id: pluginsProc
    command: ["sh", "-c", root.cliPick + 'exec "$k" plugins', "sh", root.cli]
    stdout: StdioCollector {
      onStreamFinished: { try { root.plugins = JSON.parse(text) } catch (e) { root.plugins = [] } }
    }
  }
  function loadLists() {
    if (root.apps === null) appsProc.running = true
    if (root.plugins === null) pluginsProc.running = true
  }
  Process {
    id: pasteProc
    command: ["wl-paste", "-n"]
    stdout: StdioCollector { onStreamFinished: root.typeText(text.replace(/[\r\n]+/g, " ").slice(0, 2000)) }
  }
  Process {
    id: pasteSearch
    command: ["wl-paste", "-n"]
    stdout: StdioCollector { onStreamFinished: { root.search += text.replace(/[\r\n]+/g, " ").slice(0, 200); root.sel = 0 } }
  }

  Process {
    id: applyProc
    property string payload: ""
    property string done: ""
    command: ["sh", "-c", root.cliPick + 'printf %s "$1" | "$k" apply --stdin --json', "sh", root.cli, payload]
    stdout: StdioCollector {
      onStreamFinished: {
        root.busy = false
        var out = null
        try { out = JSON.parse(text) } catch (e) {}
        if (out && out.ok) {
          root.say(applyProc.done, false)
        } else {
          var errors = out && out.errors ? out.errors : []
          var rolled = errors.some(function (e) { return /rolled back/.test(e) })
          root.say(root.tr("failed", "Not applied") + ": " + (errors.length ? errors.filter(function (e) { return !/rolled back/.test(e) }).join("; ") : "omarchy-keys did not answer") + (rolled ? " — " + root.tr("rolled", "Hyprland rejected it; the previous bindings are back") : ""), true)
        }
        root.reload()
      }
    }
  }

  function apply(newBinds, doneText, newSettings) {
    if (root.busy || newBinds === null) return
    root.busy = true
    applyProc.done = doneText
    applyProc.payload = JSON.stringify({ schema: 1, settings: newSettings || root.settings, binds: newBinds })
    applyProc.running = false
    applyProc.running = true
  }

  function flagsFor(row) { return root.flags[row.mask + "|" + row.key] || null }

  // ---- lifecycle --------------------------------------------------------------

  function open(payloadJson) {
    root.step = "list"
    root.message = ""
    root.search = ""
    root.chordSearch = null
    root.filterName = "all"
    root.sel = 0
    root.printed = null
    root.records = null
    root.reload()
    root.opened = true
  }

  function close() { root.opened = false }

  function dismiss() {
    if (root.shell && typeof root.shell.hide === "function")
      root.shell.hide((root.manifest && root.manifest.id) || "io.github.yinon-mitin.keybind")
    else root.close()
  }

  // Hyprland takes shortcuts before any window sees them, so while the panel is open the
  // session sits in the capture submap: that is what lets you press a shortcut here to look it up.
  onOpenedChanged: {
    if (root.opened) { keys.forceActiveFocus(); capture.start() }
    else { capture.stop(); root.step = "list" }
  }

  // ---- what you can do with a row ---------------------------------------------

  readonly property var menuItems: {
    var r = root.current
    if (!r) return []
    var items = []
    if (r.builtin) {
      items.push({ id: "rekey", label: root.tr("menu.rekey", "Change keys…") })
    } else if (r.source === "system") {
      if (r.movable && root.actionsKnown) {
        items.push({ id: "move", label: root.tr("menu.move", "Move to other keys…") })
        items.push({ id: "copy", label: root.tr("menu.copy", "Also bind another shortcut…") })
      }
      items.push({ id: "disable", label: root.tr("menu.disable", "Switch off") })
    } else if (r.source === "disabled") {
      items.push({ id: "restore", label: root.tr("menu.restore", "Bring back") })
    } else {
      items.push({ id: "rekey", label: root.tr("menu.rekey", "Change keys…") })
      items.push({ id: "edit", label: root.tr("menu.edit", "Change what it runs…") })
      items.push({ id: "toggle", label: r.enabled ? root.tr("menu.off", "Turn off") : root.tr("menu.on", "Turn on") })
      items.push({ id: "delete", label: root.tr("menu.delete", "Delete") })
    }
    return items
  }

  function openMenu() {
    if (!root.current) return
    root.menuSel = 0
    root.step = "menu"
  }

  function runMenu(id) {
    var r = root.current
    if (!r) return
    root.step = "list"
    var label = root.chordLabel(r.mask, r.key)
    if (id === "disable") root.apply(Rows.disable(root.binds, r), root.tr("done.disabled", "Switched off") + ": " + label)
    else if (id === "restore") root.apply(Rows.restore(root.binds, r), root.tr("done.restored", "Back") + ": " + label)
    else if (id === "toggle") root.apply(Rows.toggle(root.binds, r), root.tr("saved", "Saved"))
    else if (id === "delete") root.apply(Rows.remove(root.binds, r), root.tr("removed", "Removed") + ": " + label)
    else if (id === "edit") root.startEdit(r)
    else root.startCapture(id, r)   // move | copy | rekey
  }

  function quickRemove() {
    var r = root.current
    if (!r || r.builtin) return
    root.runMenu(r.source === "system" ? "disable" : r.source === "disabled" ? "restore" : "delete")
  }

  // ---- capture, confirm, action -----------------------------------------------

  function startCapture(mode, row) {
    root.job = { mode: mode, row: row }
    root.chord = null
    root.step = "capture"
  }

  function startNew() { root.startCapture("new", null) }

  function startEdit(row) {
    root.job = { mode: "edit", row: row }
    var c = Resolve.parseCombo(row.keys)
    root.chord = { mask: c.mask, key: c.key, canonical: row.keys }
    var t = row.bind.action.type
    root.kind = t === "webapp" ? "webapp" : t === "tui" ? "tui" : t === "panel" ? "panel" : t === "command" || t === "lua" ? "command" : "app"
    root.query = root.kind === "app" ? "" : row.bind.action.value
    root.appIdx = 0
    root.loadLists()
    root.step = "action"
  }

  Capture {
    id: capture
    onChord: function(result) {
      if (root.step !== "capture") return
      if (!Chord.isBindable(result)) {   // a bare letter, Space or Enter would be taken from every app
        root.say(root.tr("needs.modifier", "Add Cmd, Ctrl, Opt or Shift: a shortcut on a plain key would break typing"), true)
        return
      }
      root.chord = result
      if (root.job.mode === "new") {
        root.kind = "app"
        root.query = ""
        root.appIdx = 0
        root.loadLists()
        root.step = "action"
      } else {
        root.step = "confirm"
      }
    }
    // Escape: the compositor takes it inside the capture submap and ends the submap
    onCloseRequested: root.goBack()
    onTimeout: root.dismiss()
    // Backspace while recording: remove the shortcut being changed (or cancel a new one)
    onDeleteRequested: {
      if (root.step !== "capture") return
      var row = root.job && root.job.row
      root.step = "list"
      if (row && !row.builtin) root.quickRemove()
    }
  }

  // Esc: close from the list, one step back from anywhere else. The compositor's Escape ended
  // the capture submap, so a step back goes in again.
  function goBack() {
    if (root.step === "list") { root.dismiss(); return }
    root.step = "list"
    if (root.opened) capture.start()
  }

  // Enter on a row: record new keys for it, with no menu in between.
  function recordForCurrent() {
    var r = root.current
    if (!r) return
    if (r.builtin || r.source === "own") root.startCapture("rekey", r)
    else if (r.source === "disabled") root.runMenu("restore")
    else if (r.movable && root.actionsKnown) root.startCapture("move", r)
    else root.openMenu()              // a system binding Omarchy does not describe: it can only be switched off
  }

  // Backspace: erase search text; with nothing to erase, remove the selected shortcut.
  // Not right after erasing text, so holding Backspace to clear the box cannot remove a binding.
  property double editedAt: 0
  function backspace() {
    if (root.search !== "") { root.search = root.search.slice(0, -1); root.sel = 0; root.editedAt = Date.now() }
    else if (root.chordSearch !== null) { root.chordSearch = null; root.sel = 0; root.editedAt = Date.now() }
    else if (Date.now() - root.editedAt > 800) root.quickRemove()
  }

  function confirm() {
    var j = root.job, r = j.row, keys = root.chord.canonical
    var label = root.chordLabel(root.chord.mask, root.chord.key)
    if (j.mode === "move") root.apply(Rows.moveTo(root.binds, r, keys, root.replacing, root.flagsFor(r)), root.tr("done.moved", "Moved to") + ": " + label)
    else if (j.mode === "copy") root.apply(Rows.copyTo(root.binds, r, keys, root.replacing, root.flagsFor(r)), root.tr("saved", "Saved") + ": " + label)
    else if (j.mode === "rekey" && r.builtin) {
      var changed = JSON.parse(JSON.stringify(root.settings))
      changed[r.builtin] = keys
      root.apply(root.binds, root.tr("saved", "Saved") + ": " + label, changed)
    }
    else if (j.mode === "rekey") root.apply(Rows.rekey(root.binds, r, keys, root.replacing), root.tr("saved", "Saved") + ": " + label)
    root.step = "list"
  }

  function typeText(s) {
    if (root.step !== "action") return
    root.query += s
    root.appIdx = 0
  }

  function save() {
    if (!root.chord || root.busy) return
    var made = null
    if (root.kind === "app") {
      var app = root.shownApps[root.appIdx]
      if (!app) return
      made = Actions.fromApp(app, root.focusOpen)
    } else if (root.kind === "panel") {
      var plugin = root.shownApps[root.appIdx]
      if (!plugin) return
      made = Actions.fromPlugin(plugin)
    } else {
      made = Actions.fromText(root.kind, root.query, root.focusOpen)
    }
    if (!made) return
    var keys = root.chord.canonical
    var editing = root.job && root.job.mode === "edit"
    var bind = { keys: keys, label: made.label, action: made.action, enabled: true, replace: editing ? !!root.job.row.bind.replace : root.replacing }
    if (made.desktopId) bind.desktopId = made.desktopId
    if (editing && root.job.row.bind.from) bind.from = root.job.row.bind.from
    var next = root.binds.filter(function (b) { return b.keys !== keys }).concat([bind])
    root.apply(next, root.tr("saved", "Saved") + ": " + root.chordLabel(root.chord.mask, root.chord.key))
    root.step = "list"
    root.search = ""
  }

  function cycleKind(delta) {
    var i = root.kinds.indexOf(root.kind)
    root.kind = root.kinds[(i + delta + root.kinds.length) % root.kinds.length]
    root.query = ""
    root.appIdx = 0
  }

  function cycleFilter() {
    root.filterName = root.filters[(root.filters.indexOf(root.filterName) + 1) % root.filters.length]
    root.sel = 0
  }

  function move(delta) {
    if (root.shown.length === 0) return
    root.sel = Math.max(0, Math.min(root.shown.length - 1, root.sel + delta))
  }

  readonly property var navKeys: [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Escape,
    Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Insert]

  // A pressed shortcut to look up, rather than a key for the panel itself: anything with Super or
  // Alt, Ctrl+Shift, or a key that types nothing (F-keys, media keys, F6's Do Not Disturb).
  // Plain Ctrl chords stay the panel's own (Ctrl+N, Ctrl+U, Ctrl+V).
  function isLookup(r, event) {
    if (!r || !r.chord) return false
    if (r.mask & (Chord.SUPER | Chord.ALT)) return true
    if ((r.mask & Chord.CTRL) && (r.mask & Chord.SHIFT)) return true
    var typesNothing = event.text.length === 0 || event.text.charCodeAt(0) < 32
    return typesNothing && (r.mask === 0 || r.mask === Chord.SHIFT) && root.navKeys.indexOf(event.key) < 0
  }

  function handleKey(event, tracked) {
    var ctrl = (event.modifiers & Qt.ControlModifier) !== 0
    var key = event.key

    if (root.step === "list" && root.isLookup(tracked, event)) {
      root.chordSearch = { mask: tracked.mask, key: tracked.key }
      root.search = ""
      root.sel = 0
      return
    }

    if (root.step === "list") {
      if (key === Qt.Key_Escape) root.goBack()
      else if (key === Qt.Key_Return || key === Qt.Key_Enter) root.recordForCurrent()
      else if (key === Qt.Key_Right) root.openMenu()
      else if (key === Qt.Key_Down) root.move(1)
      else if (key === Qt.Key_Up) root.move(-1)
      else if (key === Qt.Key_PageDown) root.move(8)
      else if (key === Qt.Key_PageUp) root.move(-8)
      else if (key === Qt.Key_Home) root.sel = 0
      else if (key === Qt.Key_End) root.sel = Math.max(0, root.shown.length - 1)
      else if (key === Qt.Key_Tab) root.cycleFilter()
      else if (key === Qt.Key_Delete) root.quickRemove()
      else if (key === Qt.Key_Backspace) root.backspace()
      else if (ctrl && key === Qt.Key_N) root.startNew()
      else if (ctrl && key === Qt.Key_U) { root.search = ""; root.chordSearch = null; root.sel = 0 }
      else if (ctrl && key === Qt.Key_V) { pasteSearch.running = false; pasteSearch.running = true }
      else if (!ctrl && !(event.modifiers & Qt.MetaModifier) && event.text.length === 1 && event.text.charCodeAt(0) >= 32) { root.chordSearch = null; root.search += event.text; root.sel = 0; root.editedAt = Date.now() }
      return
    }

    if (root.step === "menu") {
      var n = root.menuItems.length
      if (key === Qt.Key_Escape) root.goBack()
      else if (n === 0) return
      else if (key === Qt.Key_Down) root.menuSel = (root.menuSel + 1) % n
      else if (key === Qt.Key_Up) root.menuSel = (root.menuSel + n - 1) % n
      else if (key === Qt.Key_Return || key === Qt.Key_Enter) root.runMenu(root.menuItems[root.menuSel].id)
      else if (key >= Qt.Key_1 && key <= Qt.Key_9 && key - Qt.Key_1 < n) root.runMenu(root.menuItems[key - Qt.Key_1].id)
      return
    }

    if (root.step === "confirm") {
      if (key === Qt.Key_Escape) root.goBack()
      else if (key === Qt.Key_Return || key === Qt.Key_Enter) root.confirm()
      return
    }

    // action
    if (key === Qt.Key_Escape) { root.goBack(); return }
    if (key === Qt.Key_Return || key === Qt.Key_Enter) { root.save(); return }
    if (key === Qt.Key_Tab) { root.cycleKind(1); return }
    if (key === Qt.Key_Backtab) { root.cycleKind(-1); return }
    if (key === Qt.Key_Down) { root.appIdx = Math.min(Math.max(0, root.shownApps.length - 1), root.appIdx + 1); return }
    if (key === Qt.Key_Up) { root.appIdx = Math.max(0, root.appIdx - 1); return }
    if (key === Qt.Key_Backspace) { root.query = root.query.slice(0, -1); root.appIdx = 0; return }
    if (ctrl && key === Qt.Key_F) { root.focusOpen = !root.focusOpen; return }
    if (ctrl && key === Qt.Key_U) { root.query = ""; root.appIdx = 0; return }
    if (ctrl && key === Qt.Key_V || key === Qt.Key_Insert && (event.modifiers & Qt.ShiftModifier)) {
      pasteProc.running = false; pasteProc.running = true
      return
    }
    var t = event.text
    if (!ctrl && !(event.modifiers & Qt.MetaModifier) && t.length === 1 && t.charCodeAt(0) >= 32) root.typeText(t)
  }

  // ---- window -----------------------------------------------------------------

  PanelWindow {
    id: window
    visible: root.opened
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    WlrLayershell.namespace: "omarchy-keybind"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    exclusionMode: ExclusionMode.Ignore
    onVisibleChanged: if (visible) keys.forceActiveFocus()

    Rectangle { anchors.fill: parent; color: root.theme.scrim }
    MouseArea { anchors.fill: parent; onClicked: if (root.step === "list") root.dismiss() }

    Item {
      id: keys
      anchors.fill: parent
      focus: true
      Keys.priority: Keys.BeforeItem
      Keys.onPressed: function(event) {
        if (root.step === "capture") event.accepted = capture.press(event)
        else { root.handleKey(event, capture.track(event)); event.accepted = true }
      }
      Keys.onReleased: function(event) { event.accepted = capture.release(event) }
    }

    Rectangle {
      id: card
      anchors.centerIn: parent
      width: Math.min(window.width - root.theme.space(48), root.theme.space(980))
      height: Math.min(window.height - root.theme.space(80), root.theme.space(700))
      radius: root.theme.radius
      color: root.theme.bg
      border.width: 1
      border.color: root.theme.border
      MouseArea { anchors.fill: parent }

      ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.theme.space(26)
        spacing: root.theme.space(14)

        // ---------------- header ----------------
        RowLayout {
          Layout.fillWidth: true
          spacing: root.theme.space(18)
          Text {
            text: root.tr("title", "Key bindings")
            textFormat: Text.PlainText
            color: root.theme.text
            font.family: root.theme.font
            font.pixelSize: root.theme.space(20)
            font.bold: true
          }
          Repeater {
            model: root.filters
            delegate: Rectangle {
              visible: root.step === "list" || root.step === "menu"
              implicitWidth: tabText.implicitWidth + root.theme.space(26)
              implicitHeight: tabText.implicitHeight + root.theme.space(12)
              radius: root.theme.radius
              color: modelData === root.filterName ? root.theme.softFill : "transparent"
              border.width: 1
              border.color: modelData === root.filterName ? root.theme.accent : root.theme.border
              Text {
                id: tabText
                anchors.centerIn: parent
                text: root.tr("filter." + modelData, modelData)
                textFormat: Text.PlainText
                color: modelData === root.filterName ? root.theme.text : root.theme.dim
                font.family: root.theme.font
                font.pixelSize: root.theme.space(14)
              }
              MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.filterName = modelData; root.sel = 0 } }
            }
          }
          Item { Layout.fillWidth: true }
          Text {
            visible: root.step === "list"
            text: root.tr("new", "New") + "  Ctrl+N"
            textFormat: Text.PlainText
            color: root.theme.accent
            font.family: root.theme.font
            font.pixelSize: root.theme.space(14)
            font.bold: true
            MouseArea { anchors.fill: parent; anchors.margins: -8; cursorShape: Qt.PointingHandCursor; onClicked: root.startNew() }
          }
        }

        // ---------------- list ----------------
        ColumnLayout {
          visible: root.step === "list" || root.step === "menu"
          Layout.fillWidth: true
          Layout.fillHeight: true
          spacing: root.theme.space(10)

          Rectangle {
            Layout.fillWidth: true
            implicitHeight: searchText.implicitHeight + root.theme.space(18)
            radius: root.theme.radius
            color: "transparent"
            border.width: 1
            border.color: root.search !== "" || root.chordSearch !== null ? root.theme.accent : root.theme.border
            Text {
              id: searchText
              anchors.verticalCenter: parent.verticalCenter
              anchors.left: parent.left
              anchors.right: countText.left
              anchors.margins: root.theme.space(12)
              elide: Text.ElideLeft
              textFormat: Text.PlainText
              text: root.chordSearch !== null ? "⌨  " + root.chordLabel(root.chordSearch.mask, root.chordSearch.key)
                : root.search !== "" ? root.search + (root.step === "list" ? "▏" : "") : root.tr("search", "Type to search, or press a shortcut")
              color: root.chordSearch !== null ? root.theme.accent : root.search !== "" ? root.theme.text : root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(16)
            }
            Text {
              id: countText
              anchors.verticalCenter: parent.verticalCenter
              anchors.right: parent.right
              anchors.rightMargin: root.theme.space(12)
              text: root.ready ? String(root.shown.length) : "…"
              textFormat: Text.PlainText
              color: root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(13)
            }
          }

          ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: root.theme.space(4)
            model: root.shown
            currentIndex: root.sel
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)

            delegate: Rectangle {
              id: rowItem
              readonly property bool selected: index === root.sel
              width: list.width
              height: root.theme.space(48)
              radius: root.theme.radius
              color: selected ? root.theme.softFill : "transparent"
              border.width: selected ? 1 : 0
              border.color: root.theme.accent
              opacity: modelData.source === "disabled" || modelData.enabled === false ? 0.5 : 1

              RowLayout {
                anchors.fill: parent
                anchors.leftMargin: root.theme.space(14)
                anchors.rightMargin: root.theme.space(14)
                spacing: root.theme.space(14)
                Text {
                  Layout.preferredWidth: root.theme.space(330)
                  text: root.chordLabel(modelData.mask, modelData.key)
                  textFormat: Text.PlainText
                  color: modelData.source === "system" ? root.theme.text : root.theme.accent
                  font.family: root.theme.font
                  font.pixelSize: root.theme.space(15)
                  font.bold: true
                  elide: Text.ElideRight
                }
                ColumnLayout {
                  Layout.fillWidth: true
                  spacing: 0
                  Text {
                    Layout.fillWidth: true
                    text: modelData.label
                    textFormat: Text.PlainText
                    color: modelData.source === "system" ? root.theme.dim : root.theme.text
                    font.family: root.theme.font
                    font.pixelSize: root.theme.space(15)
                    font.strikeout: modelData.source === "disabled"
                    elide: Text.ElideRight
                  }
                  Text {
                    visible: modelData.detail !== ""
                    Layout.fillWidth: true
                    text: modelData.detail
                    textFormat: Text.PlainText
                    color: root.theme.dim
                    font.family: root.theme.font
                    font.pixelSize: root.theme.space(12)
                    elide: Text.ElideRight
                  }
                }
                Text {
                  visible: modelData.source !== "system"
                  text: modelData.source === "disabled" || modelData.enabled === false ? root.tr("badge.off", "switched off") : modelData.builtin ? root.tr("badge.tool", "this tool") : root.tr("badge.yours", "yours")
                  textFormat: Text.PlainText
                  color: root.theme.dim
                  font.family: root.theme.font
                  font.pixelSize: root.theme.space(12)
                }
              }
              MouseArea {
                anchors.fill: parent
                onClicked: root.sel = index
                onDoubleClicked: { root.sel = index; root.openMenu() }
              }
            }

            Text {
              anchors.centerIn: parent
              visible: root.shown.length === 0
              text: !root.ready ? root.tr("loading", "Loading…")
                : root.chordSearch !== null ? root.tr("empty.chord", "Nothing is bound to %1").replace("%1", root.chordLabel(root.chordSearch.mask, root.chordSearch.key))
                : root.tr("empty", "Nothing matches")
              textFormat: Text.PlainText
              color: root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(16)
            }
          }
        }

        // ---------------- capture ----------------
        Item {
          visible: root.step === "capture"
          Layout.fillWidth: true
          Layout.fillHeight: true

          ColumnLayout {
            anchors.centerIn: parent
            spacing: root.theme.space(22)
            Text {
              Layout.alignment: Qt.AlignHCenter
              horizontalAlignment: Text.AlignHCenter
              text: root.job && root.job.row ? root.job.row.label : ""
              visible: text !== ""
              textFormat: Text.PlainText
              color: root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(16)
            }
            Text {
              Layout.alignment: Qt.AlignHCenter
              text: root.tr("capture.title", "Press the shortcut you want")
              textFormat: Text.PlainText
              color: root.theme.text
              font.family: root.theme.font
              font.pixelSize: root.theme.space(24)
            }
            RowLayout {
              Layout.alignment: Qt.AlignHCenter
              spacing: root.theme.space(12)
              Repeater {
                model: capture.heldMask !== 0 ? Chord.parts(capture.heldMask, "", root.labels) : []
                delegate: KeyCap { theme: root.theme; label: modelData; size: 70 }
              }
              KeyCap { theme: root.theme; label: "?"; ghost: true; size: 70 }
            }
            Text {
              Layout.alignment: Qt.AlignHCenter
              visible: !capture.captureOk
              text: root.tr("banner.capture", "Key capture is off: run `omarchy-keys apply`")
              textFormat: Text.PlainText
              color: root.theme.urgent
              font.family: root.theme.font
              font.pixelSize: root.theme.space(14)
            }
          }
        }

        // ---------------- confirm ----------------
        Item {
          visible: root.step === "confirm"
          Layout.fillWidth: true
          Layout.fillHeight: true

          ColumnLayout {
            anchors.centerIn: parent
            width: parent.width - root.theme.space(40)
            spacing: root.theme.space(18)
            Text {
              Layout.alignment: Qt.AlignHCenter
              text: root.job && root.job.row ? root.job.row.label : ""
              textFormat: Text.PlainText
              color: root.theme.text
              font.family: root.theme.font
              font.pixelSize: root.theme.space(22)
              font.bold: true
            }
            RowLayout {
              Layout.alignment: Qt.AlignHCenter
              spacing: root.theme.space(12)
              Text {
                visible: root.job !== null && root.job.mode !== "copy"
                text: root.job && root.job.row ? root.chordLabel(root.job.row.mask, root.job.row.key) + "  →" : ""
                textFormat: Text.PlainText
                color: root.theme.dim
                font.family: root.theme.font
                font.pixelSize: root.theme.space(20)
                font.strikeout: root.job !== null && root.job.mode === "move"
              }
              Text {
                text: root.chord ? root.chordLabel(root.chord.mask, root.chord.key) : ""
                textFormat: Text.PlainText
                color: root.theme.accent
                font.family: root.theme.font
                font.pixelSize: root.theme.space(26)
                font.bold: true
              }
            }
            Text {
              Layout.alignment: Qt.AlignHCenter
              Layout.maximumWidth: parent.width
              horizontalAlignment: Text.AlignHCenter
              wrapMode: Text.WordWrap
              text: root.conflictText
              textFormat: Text.PlainText
              color: root.replacing ? root.theme.urgent : root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(16)
            }
          }
        }

        // ---------------- action ----------------
        ColumnLayout {
          visible: root.step === "action"
          Layout.fillWidth: true
          Layout.fillHeight: true
          spacing: root.theme.space(12)

          RowLayout {
            spacing: root.theme.space(10)
            Text {
              text: root.chord ? root.chordLabel(root.chord.mask, root.chord.key) : ""
              textFormat: Text.PlainText
              color: root.theme.accent
              font.family: root.theme.font
              font.pixelSize: root.theme.space(22)
              font.bold: true
            }
            Text {
              Layout.fillWidth: true
              elide: Text.ElideRight
              text: (root.job && root.job.mode === "edit") ? "" : root.conflictText
              textFormat: Text.PlainText
              color: root.replacing ? root.theme.urgent : root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(14)
            }
          }

          RowLayout {
            spacing: root.theme.space(8)
            Repeater {
              model: root.kinds
              delegate: Rectangle {
                implicitWidth: kindText.implicitWidth + root.theme.space(28)
                implicitHeight: kindText.implicitHeight + root.theme.space(14)
                radius: root.theme.radius
                color: modelData === root.kind ? root.theme.softFill : "transparent"
                border.width: 1
                border.color: modelData === root.kind ? root.theme.accent : root.theme.border
                Text {
                  id: kindText
                  anchors.centerIn: parent
                  text: root.tr("type." + modelData, modelData)
                  textFormat: Text.PlainText
                  color: modelData === root.kind ? root.theme.text : root.theme.dim
                  font.family: root.theme.font
                  font.pixelSize: root.theme.space(15)
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { root.kind = modelData; root.query = ""; root.appIdx = 0 } }
              }
            }
          }

          Rectangle {
            Layout.fillWidth: true
            implicitHeight: queryText.implicitHeight + root.theme.space(20)
            radius: root.theme.radius
            color: "transparent"
            border.width: 1
            border.color: root.theme.border
            Text {
              id: queryText
              anchors.verticalCenter: parent.verticalCenter
              anchors.left: parent.left
              anchors.right: parent.right
              anchors.margins: root.theme.space(12)
              elide: Text.ElideLeft
              textFormat: Text.PlainText
              text: root.query !== "" ? root.query + "▏"
                : root.kind === "app" ? root.tr("action.search", "Type to search apps")
                : root.kind === "webapp" ? root.tr("action.url", "Type or paste the address")
                : root.kind === "tui" ? root.tr("action.tui", "Type the terminal program, e.g. btop")
                : root.kind === "panel" ? root.tr("action.panel", "Type to search plugins")
                : root.tr("action.command", "Type or paste the command")
              color: root.query !== "" ? root.theme.text : root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(17)
            }
          }

          ListView {
            id: appList
            visible: root.listKind
            Layout.fillWidth: true
            Layout.fillHeight: root.listKind
            Layout.preferredHeight: root.listKind ? -1 : 0
            clip: true
            model: root.shownApps
            currentIndex: root.appIdx
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: Rectangle {
              width: appList.width
              height: root.theme.space(36)
              radius: root.theme.radius
              color: index === root.appIdx ? root.theme.softFill : "transparent"
              Text {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: root.theme.space(12)
                text: modelData.name + (modelData.comment ? "   " + modelData.comment : "")
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: index === root.appIdx ? root.theme.text : root.theme.dim
                font.family: root.theme.font
                font.pixelSize: root.theme.space(15)
              }
              MouseArea { anchors.fill: parent; onClicked: root.appIdx = index; onDoubleClicked: { root.appIdx = index; root.save() } }
            }
            Text {
              anchors.centerIn: parent
              visible: root.shownApps.length === 0
              text: (root.kind === "panel" ? root.plugins : root.apps) === null ? root.tr("action.loading", "Loading apps…") : root.tr("action.noapps", "No apps match")
              textFormat: Text.PlainText
              color: root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(15)
            }
          }
          Item { visible: !root.listKind; Layout.fillHeight: true }

          Text {
            text: (root.focusOpen ? "☑  " : "☐  ") + root.tr("action.focus", "Focus the window if it is already open")
            visible: root.kind !== "command" && root.kind !== "panel"
            textFormat: Text.PlainText
            color: root.theme.dim
            font.family: root.theme.font
            font.pixelSize: root.theme.space(14)
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.focusOpen = !root.focusOpen }
          }
        }

        // ---------------- footer ----------------
        Text {
          Layout.fillWidth: true
          horizontalAlignment: Text.AlignHCenter
          wrapMode: Text.WordWrap
          visible: root.message !== ""
          text: root.message
          textFormat: Text.PlainText
          color: root.messageBad ? root.theme.urgent : root.theme.accent
          font.family: root.theme.font
          font.pixelSize: root.theme.space(14)
        }
        Text {
          Layout.fillWidth: true
          horizontalAlignment: Text.AlignHCenter
          wrapMode: Text.WordWrap
          text: root.step === "list" ? root.tr("hint.list", "Enter record new keys · Backspace remove · → more · Tab filter · Ctrl+N new · press a shortcut to find it · Esc close")
            : root.step === "menu" ? root.tr("hint.menu", "↑↓ or 1–9 · Enter · Esc back")
            : root.step === "capture" ? root.tr("capture.hint", "Esc goes back · Backspace removes this shortcut")
            : root.step === "confirm" ? root.tr("hint.confirm", "Enter applies · Esc cancels")
            : root.tr("action.hint", "Tab switches kind · Enter saves · Ctrl+F focus if open · Esc back")
          textFormat: Text.PlainText
          color: root.theme.dim
          font.family: root.theme.font
          font.pixelSize: root.theme.space(13)
        }
      }
    }

    // The actions for the selected row, over the list
    Rectangle {
      visible: root.step === "menu" && root.current !== null
      anchors.centerIn: card
      width: root.theme.space(460)
      height: menuColumn.implicitHeight + 2 * root.theme.space(22)
      radius: root.theme.radius
      color: root.theme.bg
      border.width: 1
      border.color: root.theme.accent
      MouseArea { anchors.fill: parent }

      ColumnLayout {
        id: menuColumn
        anchors.fill: parent
        anchors.margins: root.theme.space(22)
        spacing: root.theme.space(6)
        Text {
          Layout.fillWidth: true
          text: root.current ? root.chordLabel(root.current.mask, root.current.key) : ""
          textFormat: Text.PlainText
          color: root.theme.accent
          font.family: root.theme.font
          font.pixelSize: root.theme.space(17)
          font.bold: true
          elide: Text.ElideRight
        }
        Text {
          Layout.fillWidth: true
          Layout.bottomMargin: root.theme.space(8)
          text: root.current ? root.current.label : ""
          textFormat: Text.PlainText
          color: root.theme.text
          font.family: root.theme.font
          font.pixelSize: root.theme.space(15)
          elide: Text.ElideRight
        }
        Repeater {
          model: root.menuItems
          delegate: Rectangle {
            Layout.fillWidth: true
            implicitHeight: root.theme.space(38)
            radius: root.theme.radius
            color: index === root.menuSel ? root.theme.softFill : "transparent"
            Text {
              anchors.verticalCenter: parent.verticalCenter
              anchors.left: parent.left
              anchors.leftMargin: root.theme.space(12)
              text: (index + 1) + "   " + modelData.label
              textFormat: Text.PlainText
              color: index === root.menuSel ? root.theme.text : root.theme.dim
              font.family: root.theme.font
              font.pixelSize: root.theme.space(15)
            }
            MouseArea { anchors.fill: parent; onClicked: root.runMenu(modelData.id) }
          }
        }
        Text {
          visible: root.current !== null && root.current.source === "system" && !root.actionsKnown
          Layout.fillWidth: true
          wrapMode: Text.WordWrap
          text: root.tr("menu.noactions", "This Omarchy version does not say what its bindings run, so they can be switched off but not moved.")
          textFormat: Text.PlainText
          color: root.theme.dim
          font.family: root.theme.font
          font.pixelSize: root.theme.space(12)
        }
      }
    }
  }
}
