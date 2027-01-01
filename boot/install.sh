#!/usr/bin/env bash
# Boot splash + login screen font. Normally started by "wallshift boot".
#   sudo bash install.sh [THEME_FOLDER]      undo:  sudo bash install.sh --undo
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Please run this with sudo."; exit 1; }
SRC="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"; THEME="$SRC/wallshift"
[ -n "${1:-}" ] && [ "$1" != "--undo" ] && THEME="$1"
DST=/usr/share/plymouth/themes/wallshift; FONTS=/usr/local/share/fonts/wallshift-inter
LINK=/usr/share/plymouth/themes/default.plymouth
if [ "${1:-}" = "--undo" ]; then
  update-alternatives --remove default.plymouth "$DST/wallshift.plymouth" || true
  rm -rf "$DST" "$FONTS"
else
  [ -f "$THEME/wallshift.plymouth" ] && [ -f "$THEME/throbber-0001.png" ] || { echo "Theme files are missing."; exit 1; }
  rm -rf "$DST"; install -d -m755 "$DST" "$FONTS"
  install -m644 "$THEME"/* "$DST/"
  for f in "$SRC"/../../fonts/Inter/InterVariable*.ttf; do [ -f "$f" ] && install -m644 "$f" "$FONTS/"; done   # optional
  true
  # priority below Pop's own 200, then selected explicitly
  update-alternatives --install "$LINK" default.plymouth "$DST/wallshift.plymouth" 150
  update-alternatives --set default.plymouth "$DST/wallshift.plymouth"
fi
fc-cache -f
echo "Rebuilding the boot image (takes a minute)..."
update-initramfs -u
echo; echo "Done. Boot splash is now: $(basename "$(readlink -f "$LINK")" .plymouth)"
