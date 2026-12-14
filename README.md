# Key bindings for Omarchy

Every shortcut of the desktop in one searchable list: Omarchy's and your own. Move, copy or switch off a system binding, and add new ones for apps, web apps, terminal apps, commands and the panels of other shell plugins. Open it with <kbd>Super</kbd> <kbd>Shift</kbd> <kbd>Ctrl</kbd> <kbd>K</kbd>.

Plugin id: `io.github.yinon-mitin.keybind` · kind: `panel` · Omarchy 4.5 / 4.6+

## Install

```bash
omarchy plugin add https://github.com/yinon-mitin/omarchy-key-bindings --enable
~/.config/omarchy/plugins/io.github.yinon-mitin.keybind/install.sh
```

The second step finishes the setup: it links the command line tool `omarchy-keys` into `~/.local/bin`, generates the Hyprland bindings (including the hotkey that opens the panel), and installs a health check that runs after `omarchy update` and a few seconds after login. From a checkout, `./install.sh` copies the plugin into place first.

## Use it

| Key | Does |
|:--|:--|
| <kbd>Super</kbd> <kbd>Shift</kbd> <kbd>Ctrl</kbd> <kbd>K</kbd> | open the panel |
| type | search by action, description or keys; searching in the Russian layout works too |
| press a shortcut | find what is bound to it (any chord, F-keys and media keys too) |
| <kbd>Tab</kbd> | filter All / Yours / System |
| <kbd>Enter</kbd> | record new keys for the selected row (a system binding is moved, one of yours is re-keyed; <kbd>Backspace</kbd> while recording removes it, <kbd>Esc</kbd> cancels) |
| <kbd>Backspace</kbd> / <kbd>Del</kbd> | remove the row (a system binding is only switched off) |
| <kbd>→</kbd> | more: a second shortcut for the same action, switch off, bring back, change what it runs, delete |
| <kbd>Ctrl</kbd>+<kbd>N</kbd> | new binding: press the keys, then pick **App**, **Web app**, **Terminal app**, **Command** or **Plugin panel** (<kbd>Tab</kbd> switches the kind) |
| <kbd>Esc</kbd> | close |

A shortcut on a plain key (a bare letter, Space, Enter) is refused: it would break typing in every app. Every change says what it replaces, reloads Hyprland and rolls back if Hyprland rejects it.

**Plugin panel** lists every installed shell plugin that has a panel (yours, third-party and Omarchy's own). Pick one and its panel opens on your shortcut; a plugin that is switched off is switched on when you save.

Chords are recognised by key position, not by the letter typed, so they read the same in the Russian layout. Key names show as Cmd/Opt (`"labels": "mac"` in `binds.json`) or Super/Alt (`"pc"`).

## Where things live

| File | What |
|:--|:--|
| `~/.config/omarchy/keys/binds.json` | your bindings and settings: the only thing you own |
| `~/.config/hypr/yinon_keys.lua` | generated from it, never edited by hand |
| `~/.config/hypr/bindings.lua` | one added line: `pcall(require, "hypr.yinon_keys")` |
| `~/.local/state/omarchy-keys/` | `errors.log` (Lua errors), `tested-with` (last Omarchy version that passed `doctor`) |

## Dependencies

Omarchy 4.5 or newer, `python3` (standard library only), `wl-clipboard`. No network access, no sudo.

## Remove

```bash
omarchy-keys uninstall            # removes the generated Lua, the line in bindings.lua and the health-check hooks; binds.json stays
omarchy plugin remove io.github.yinon-mitin.keybind
rm -f ~/.local/bin/omarchy-keys
```

## Why it should survive Omarchy updates

Plugins that clone Omarchy internals break when Omarchy changes them. This one:

1. **Clones nothing.** Only Quickshell's public modules, `hyprctl`, `omarchy menu keybindings --print`, `omarchy-shell shell toggle|hide` and the documented `o.bind` forms (`tests/test_static.py`).
2. **Has one adapter for Omarchy internals.** Only `Shell.qml` imports `qs.*`; `Theme.qml` falls back to plain colors if it fails.
3. **Keeps Hyprland isolated.** Its own generated file, one line in `bindings.lua`, every binding under `pcall`, an `hl.bind` fallback when Omarchy's `o` helpers change, and a rollback when `hyprctl configerrors` complains.
4. **Never lies.** If the list of bindings can't be read, it says so instead of "nothing is bound".
5. **Has a way out that doesn't need the shell.** The capture submap has its own `ESCAPE` bind in the compositor.
6. **Checks itself after updates.** `omarchy-keys doctor --fix --notify --smoke` verifies the config, the `bindings.lua` line, the registered bindings, `omarchy plugin validate`, the capture submap, opens and closes the panel for real, and reads the shell log. It repairs what an update rewrote and sends a notification naming the first thing it can't.

The external surface is listed in [`docs/api-surface.md`](docs/api-surface.md).

## Development

```bash
tests/run.sh                                  # node + python tests, no desktop needed
./install.sh                                  # then, on a real session:
python3 tests/uinput_keys.py LEFTMETA+SPACE   # types chords on a virtual keyboard
```

MIT, see [LICENSE](LICENSE).
