#!/usr/bin/env bash
# Install wallshift for the current user. No root needed.
#   ./install.sh              install or update
#   ./install.sh --uninstall  remove it and put the saved configs back
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"; BASE="$HOME/.local/share/wallshift"; BACKUP="$BASE/backup"
UNITS="$HOME/.config/systemd/user"; APPS="$HOME/.local/share/applications"
# Files wallshift replaces as a whole. Everything else it writes is a new file or a single setting.
OWNED=(.config/fastfetch/config.jsonc .config/yazi/theme.toml .config/MangoHud/MangoHud.conf)
if [ "${1:-}" = "--uninstall" ]; then
  systemctl --user disable --now wallshift.path wallshift-daily.timer wallshift-login.service 2>/dev/null || true
  rm -f "$UNITS"/wallshift{.path,.service,-daily.timer,-daily.service,-login.service} "$APPS"/io.github.wallshift{,.Button,.Boot}.desktop "$HOME/.local/bin/wallshift"
  for f in "${OWNED[@]}"; do [ -f "$BACKUP/$f" ] && cp "$BACKUP/$f" "$HOME/$f"; done
  echo "Removed. Your saved COSMIC theme is $BACKUP/cosmic (pick a theme in COSMIC Settings > Appearance to replace the colors)."
  echo "Delete $BASE when you no longer need the backup."; exit 0
fi
python3 -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("GdkPixbuf", "2.0")' 2>/dev/null || { echo "Missing: python3-gi and gir1.2-gtk-3.0"; exit 1; }
command -v cosmic-settings >/dev/null || echo "Warning: cosmic-settings was not found. wallshift is made for the COSMIC desktop."
mkdir -p "$BASE" "$BACKUP" "$UNITS" "$APPS" "$HOME/.local/bin" "$HOME/Pictures/Wallpapers"
if [ ! -e "$BACKUP/.done" ]; then
  for f in "${OWNED[@]}"; do [ -f "$HOME/$f" ] && { mkdir -p "$BACKUP/$(dirname "$f")"; cp "$HOME/$f" "$BACKUP/$f"; }; done
  mkdir -p "$BACKUP/cosmic"; cp -r "$HOME"/.config/cosmic/com.system76.Cosmic{Theme,Background}* "$BACKUP/cosmic/" 2>/dev/null || true
  touch "$BACKUP/.done"
fi
cp "$SRC/wallshift.py" "$BASE/"; chmod +x "$BASE/wallshift.py"; cp -r "$SRC/templates" "$SRC/boot" "$BASE/"
ln -sf "$BASE/wallshift.py" "$HOME/.local/bin/wallshift"
cp "$SRC"/systemd/* "$UNITS/"
for f in "$SRC"/applications/*.desktop; do sed "s|@HOME@|$HOME|" "$f" > "$APPS/$(basename "$f")"; done
systemctl --user daemon-reload; systemctl --user enable --now wallshift.path wallshift-daily.timer wallshift-login.service
echo "Installed. Put images in ~/Pictures/Wallpapers and run: wallshift"
