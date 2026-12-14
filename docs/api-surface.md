# External surface

Everything this project relies on that it does not own. When Omarchy updates, check these.
`omarchy-keys doctor` covers each of them.

## Omarchy
| Dependency | Used by | Checked by |
|:--|:--|:--|
| plugin manifest `schemaVersion: 1`, `kinds: ["panel"]`, `keepLoaded`, `entryPoints.panel` | the plugin | `omarchy plugin validate` |
| panel contract: root `Item` with `shell`, `manifest`, `opened`, `open(payload)`, `close()`; `shell.hide(id)` | Panel.qml | doctor: shell loaded the plugin; manual open |
| `omarchy-shell shell toggle <id>`, `shell hide <id>`, `shell listPlugins`, `shell reloadPlugins` | hotkeys, `omarchy-keys close/doctor` | doctor |
| `omarchy menu keybindings --print`, lines `MODS + KEY → description` | the panel (what a chord does, conflicts) | doctor counts parsable lines; the panel says "can't read" instead of "free" when 0 |
| `omarchy-menu-keybindings --records` (undocumented): the action behind each binding, as `exec` or a `hl.dsp.…` Lua expression | binder: move / copy a system binding | panel works without it: the list still shows, moving and copying are not offered. Copies store the action in `binds.json`, so they keep working if it disappears |
| `o.bind(keys, description, action)` and the forms `{ launch \| webapp \| tui \| menu \| panel }` | `yinon_keys.lua` | falls back to `hl.bind` + `exec_cmd` per binding |
| `omarchy plugin enable/validate`, `omarchy hook install`, `omarchy version` | install.sh, doctor | doctor |
| `omarchy-notification-send` | doctor `--notify` | — |
| `~/.config/hypr/bindings.lua` loads user bindings | the one added line | doctor re-adds it |
| `uwsm-app -- <desktop-id>`, `omarchy-launch-or-focus`, `omarchy-launch-webapp`, `omarchy-launch-tui` | what the generated bindings run (through `o.bind`) | by hand: bind something and press it |

## Shell internals (only in `Shell.qml`)
`qs.Commons`: `Color` (`menu.*`, `accent`, `urgent`), `Style` (`font.menuFamily`, `cornerRadius`, `space()`, `duration()`), `Translations`.
If any of these change, `Theme.qml` falls back to plain values and the panel keeps working; fix `Shell.qml`.

## Quickshell (public)
`PanelWindow`, `WlrLayershell`, `Process`/`StdioCollector`, `Quickshell.execDetached`, `Quickshell.Hyprland` (`Hyprland.onRawEvent`, event `submap`).

## Hyprland 0.57 (Lua)
`hl.define_submap(name, fn)`, `hl.bind`, `hl.unbind`, `hl.dispatch`, `hl.dsp.submap`, `hl.dsp.exec_cmd`; `hyprctl dispatch 'hl.dsp.submap("…")'`, `hyprctl binds -j`, `hyprctl configerrors`, `hyprctl reload`.
Key strings in the Lua API are `SUPER + SHIFT + K` (every modifier joined by ` + `), unlike the `SUPER SHIFT + K` Omarchy prints: `hypr_keys()` in `bin/omarchy-keys` converts.
A submap must be defined before it can be entered (the old keymap widget broke on this).

## System
`python3` (stdlib only; a hard dependency of the omarchy package), `wl-copy`, `wl-paste`, `xkbcli` (names for keys the built-in table lacks; Omarchy's own keybinding list needs it too).
