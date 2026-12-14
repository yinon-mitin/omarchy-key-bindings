import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "Chord.js" as Chord

// Key capture for a panel: puts the session in the empty `yinon_capture` submap
// (generated into ~/.config/hypr/yinon_keys.lua) so Hyprland stops taking
// shortcuts and every chord reaches the panel's window, and turns key events
// into chords.
//
// Leaving is never left to the panel alone:
//   - Escape is bound inside the submap by the generated Lua, in the compositor;
//     when the submap ends without our asking, `closeRequested` is emitted;
//   - stop(), Component.onDestruction and a safety timer all reset the submap;
//   - the power button is handled by logind and never reaches Hyprland's binds.
//
// Only Quickshell's own public modules and Chord.js are used here.
Item {
  id: root

  readonly property string submap: "yinon_capture"
  property bool active: false
  property bool captureOk: true      // false when Hyprland did not enter the submap
  property int safetySeconds: 180

  property int heldMask: 0           // modifiers down right now
  property bool chordSinceDown: false // a key was pressed since the modifiers went down

  signal chord(var result)           // { mask, key, canonical, known, code }
  signal closeRequested()            // bare Escape, from the window or (the usual way) from the compositor
  signal copyRequested()             // bare Enter reached the window
  signal deleteRequested()           // bare Backspace
  signal timeout()                   // no key for `safetySeconds` while capturing

  property var chordState: Chord.create()
  property bool keymapLoaded: false

  // Names for keys the built-in table lacks (an XF86 key a new kernel starts sending)
  Process {
    id: keymapProc
    command: ["sh", "-c", "xkbcli compile-keymap --layout us 2>/dev/null"]
    stdout: StdioCollector {
      onStreamFinished: {
        root.chordState.extra = Chord.parseKeymap(text)
        root.keymapLoaded = text.length > 0
      }
    }
  }
  property bool seen: false

  function start() {
    if (!keymapLoaded) { keymapProc.running = false; keymapProc.running = true }
    Chord.reset(root.chordState)
    root.heldMask = 0
    root.chordSinceDown = false
    root.seen = false
    root.captureOk = true
    root.active = true
    root.dispatch(root.submap)
    probe.restart()
    safety.restart()
  }

  function stop() {
    if (!root.active) return
    root.active = false
    root.seen = false
    probe.stop()
    safety.stop()
    root.dispatch("reset")
  }

  function dispatch(name) {
    Quickshell.execDetached(["hyprctl", "dispatch", 'hl.dsp.submap("' + name + '")'])
  }

  // Follow a key press without acting on it: the chord it makes ({ chord: false } for a
  // modifier alone), or null for key repeat. For panels that read keys as text too.
  function track(event) {
    if (event.isAutoRepeat) return null
    safety.restart()
    var before = root.heldMask
    var result = Chord.press(root.chordState, event.nativeScanCode, event.modifiers)
    root.heldMask = result.mask
    if (before === 0 && result.mask !== 0) root.chordSinceDown = false
    if (result.chord) root.chordSinceDown = true
    return result
  }

  // From the window's Keys handlers when every key is a chord. Returns true when the event is handled.
  function press(event) {
    var result = root.track(event)
    if (result === null || !result.chord) return true
    if (Chord.isBareEscape(result)) { root.closeRequested(); return true }
    if (Chord.isBareEnter(result)) { root.copyRequested(); return true }
    if (Chord.isBareBackspace(result)) { root.deleteRequested(); return true }
    root.chord(result)
    return true
  }

  function release(event) {
    if (event.isAutoRepeat) return true
    root.heldMask = Chord.release(root.chordState, event.nativeScanCode)
    return true
  }

  Connections {
    target: Hyprland
    function onRawEvent(event) {
      if (!root.active || !event || String(event.name) !== "submap") return
      if (String(event.data) === root.submap) { root.seen = true; root.captureOk = true }
      else if (root.seen) { root.seen = false; root.closeRequested() }
    }
  }

  // If the submap never arrives the generated Lua is missing: say so, and keep
  // working for the keys Hyprland does not take.
  Timer { id: probe; interval: 700; onTriggered: if (root.active && !root.seen) root.captureOk = false }

  // Never leave the session stuck in the empty submap: idle too long, and the panel closes.
  Timer { id: safety; onTriggered: root.timeout() }
  onSafetySecondsChanged: safety.interval = safetySeconds * 1000
  Component.onCompleted: safety.interval = safetySeconds * 1000

  Component.onDestruction: if (root.active) root.dispatch("reset")
}
