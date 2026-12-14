# omarchy-key-bindings

Key bindings panel for the Omarchy shell (`io.github.yinon-mitin.keybind`). See README.md for what it does and why it is built this way.

- The repository root is the plugin (marketplace layout): `manifest.json`, QML, JS, `i18n/`. `bin/omarchy-keys` (Python, stdlib only) is the command line tool and the single place that validates `binds.json` and generates the Hyprland Lua. The panel never writes Hyprland files.
- Only `Shell.qml` may `import qs.*`, and it imports `qs.Commons as Commons`. Nothing here may clone an `omarchy.*` plugin.
- Hyprland Lua key strings are `SUPER + SHIFT + K`; Omarchy prints `SUPER SHIFT + K`. The canonical form stored in `binds.json` is the printed one.
- One plugin per repository, no symlinks, no pipe-to-shell (`tests/test_static.py` enforces the marketplace rules).
- Run `tests/run.sh` before committing. For anything touching QML, test on the live session: `./install.sh`, `omarchy restart shell` (a reload does not always refresh changed QML), then drive it with `tests/uinput_keys.py` and `grim` screenshots.
- `omarchy-menu-keybindings --records` is undocumented: treat it as optional (see `Resolve.parseRecords`, the panel falls back to `--print`).
- Never run live tests against the real `~/.config/omarchy/keys/binds.json` without backing it up first: it holds the user's bindings.
- Do not publish a release or submit to the marketplace without asking.
