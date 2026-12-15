#!/bin/bash
# Key bindings for Omarchy: finish the install. Safe to run again.
#
#   omarchy plugin add https://github.com/yinon-mitin/omarchy-key-bindings --enable
#   ~/.config/omarchy/plugins/io.github.yinon-mitin.keybind/install.sh
#
# or, from a checkout:  ./install.sh   (copies the plugin into place first)
#
# It links the command line tool into ~/.local/bin, adds the generated Hyprland
# bindings (Super+Shift+Ctrl+K opens the panel), installs the after-update
# health check, and turns the plugin on.
set -euo pipefail
id=io.github.yinon-mitin.keybind
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
config=${XDG_CONFIG_HOME:-$HOME/.config}
target=$config/omarchy/plugins/$id
bin=$HOME/.local/bin

for tool in omarchy python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required" >&2; exit 1; }
done
mkdir -p "$bin" "$config/omarchy/plugins"

if [[ $here != "$target" ]]; then
  # Always a copy: the shell refuses QML that is a symlink out of its config folder.
  # Build and validate the new copy beside the plugins folder (the shell would
  # load a half-built one from inside it), then swap it in. The installed copy is
  # only touched once the replacement is known to be good, and it is put back if
  # the swap itself fails.
  stage=$(mktemp -d "$config/omarchy/.keys-stage.XXXXXX")
  # The staging folder holds the previous copy during the swap, so it is only
  # deleted once nothing in it is needed any more.
  keep_stage=0
  trap '[[ $keep_stage == 1 ]] || rm -rf "${stage:?}"' EXIT
  mkdir "$stage/new"
  cp -r "$here"/{manifest.json,README.md,LICENSE,bin,hooks,i18n} "$stage/new"/
  cp "$here"/*.qml "$here"/*.js "$stage/new"/
  [[ -f $here/preview.png ]] && cp "$here/preview.png" "$stage/new"/
  omarchy plugin validate "$stage/new" >/dev/null
  if [[ -e $target ]]; then
    mv -T "$target" "$stage/previous"
    if ! mv -T "$stage/new" "$target"; then
      if mv -T "$stage/previous" "$target"; then
        echo "Could not replace $target; the installed copy was kept" >&2
      else
        keep_stage=1
        echo "Could not replace $target, and could not put the old copy back." >&2
        echo "The old copy is kept at $stage/previous: move it to $target." >&2
      fi
      exit 1
    fi
  else
    mv -T "$stage/new" "$target"
  fi
else
  omarchy plugin validate "$target" >/dev/null
fi

ln -sfn "$target/bin/omarchy-keys" "$bin/omarchy-keys"

# The generated bindings, the capture submap, and the bindings you set up
"$bin/omarchy-keys" apply

# After an update or login: check, repair what an update rewrote, notify if broken
omarchy hook install post-update "$target/hooks/post-update.d/yinon-keys"
omarchy hook install post-boot "$target/hooks/post-update.d/yinon-keys"

# A plugin the shell has not seen yet cannot be enabled: let it look first
omarchy-shell -q shell rescanPlugins >/dev/null 2>&1 || true
omarchy plugin enable "$id" >/dev/null 2>&1 || echo "Could not enable $id: run \`omarchy plugin enable $id\`" >&2
omarchy-shell -q shell reloadPlugins || true
"$bin/omarchy-keys" doctor --no-live || true
echo "Installed. Super+Shift+Ctrl+K opens the key bindings panel."
