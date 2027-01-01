# <img src="docs/icon.svg" width="34" align="top" alt=""> wallshift

Pick a wallpaper, and your whole [COSMIC](https://system76.com/cosmic) desktop takes its colors: panels, windows, terminal, editors, music player, even the cursor and folder icons.

![Seven wallpapers set one after another from a terminal. Each time the panel, dock, terminals, editor, file manager and system monitor take that wallpaper's colors, dark or light.](docs/desktop.webp)

Recorded in real time, nothing sped up. The [full-size video](https://github.com/Shamsuzoha/wallshift/releases/tag/v1.0.0) is on the release page.

- **See it before you pick it.** Each wallpaper shows its palette, and hovering tries the colors on the picker.
- **Readable colors.** Colors are built in OKLCH at fixed lightness, so text keeps its contrast whatever the image. Red stays red and green stays green, only tinted toward the wallpaper.
- **Light and dark.** Bright images give a light theme, dark ones a dark theme, or choose one yourself.
- **Several monitors.** Different wallpapers per screen, with one of them setting the colors.
- **Day and night.** Optionally, bright wallpapers from 07:00 and dark ones from 19:00.
- **Video wallpapers.** MP4, WebM, MKV and MOV files work too, and take their colors from a still. They pause on battery and while a game runs.
- **Smooth changes.** The old wallpaper fades into the new one (needs `gir1.2-gtklayershell-0.1`; without it the change is instant).
- **Small.** One Python file using GTK, which is already on most desktops. No build step. The only thing left running is a small service that plays video wallpapers; `systemctl --user disable --now wallshift-video` turns it off.

## The picker

![Hovering over wallpapers in the picker previews the theme each one gives](docs/demo.gif)

`wallshift` opens it. Hovering over a wallpaper tries its colors on the picker itself.

## Install

Needs COSMIC, Python 3 and GTK 3 bindings (`sudo apt install python3-gi gir1.2-gtk-3.0`).

```bash
git clone https://github.com/Shamsuzoha/wallshift
cd wallshift && ./install.sh
```

Put images in `~/Pictures/Wallpapers` and run `wallshift`. To open it with a key, add a custom shortcut for `wallshift` in COSMIC Settings. `./install.sh --uninstall` removes it and puts back the configs it replaced.

### Video wallpapers

These need [mpvpaper](https://github.com/GhostNaN/mpvpaper) and `ffmpeg`. Once both are installed, videos in `~/Pictures/Wallpapers` show up in the picker with a ▶. Playback stops on battery and, if you use [GameMode](https://github.com/FeralInteractive/gamemode), during games.

## What gets themed

![The same desktop with six different wallpapers](docs/themes.webp)

The same desktop after `wallshift set` with six wallpapers: the panel, the dock, kitty, fastfetch, cava, Neovim, COSMIC Files and btop all follow.

These work without any setup: COSMIC, GTK apps, Papirus folders and Catppuccin cursors (if installed), OBS, Kate, Obsidian, Discord (Vencord), Spotify (Spicetify with the Catppuccin theme), VS Code (with the Catppuccin extension), yazi, fastfetch, MangoHud, qBittorrent, and KDE apps that read `kdeglobals` (only if you do not already have that file). qBittorrent, OBS, Kate, Obsidian, Discord and VS Code are looked for as Flatpaks.

These need one line in their own config:

| App | Add this |
|---|---|
| kitty | `include wallpaper-theme.conf` |
| zsh, fzf | `source ~/.local/share/wallshift/shell.zsh` |
| btop | `color_theme = "wallpaper"` |
| bat | `export BAT_THEME=Wallpaper` |
| Neovim | `vim.cmd.colorscheme("wallpaper")` |
| Zellij | `theme "wallpaper"` |
| cava | `theme = 'wallpaper'` under `[color]` |
| Atuin | `name = "wallpaper"` under `[theme]` |
| lazygit | add `~/.config/lazygit/wallpaper.yml` to `LG_CONFIG_FILE` |
| delta | `git config --global include.path '~/.config/delta/wallpaper.gitconfig'` and `git config --global delta.features wallpaper` |
| fuzzel | `include=~/.config/fuzzel/wallpaper.ini` |
| Telegram (Flatpak) | open `~/.var/app/org.telegram.desktop/data/wallpaper.tdesktop-theme` in Telegram once |
| Flatpak KDE apps, such as VLC | `flatpak override --user --env=QT_QPA_PLATFORMTHEME=kde org.videolan.VLC` |
| Starship | a palette with the Catppuccin color names; wallshift fills in the values |

`wallshift slack` prints colors to paste into Slack's custom theme box.

## Commands

```
wallshift                    open the picker
wallshift set FILE [OUTPUT]  use a wallpaper everywhere, or on one monitor
wallshift next | random
wallshift find               search wallhaven.cc for more, with the colors each picture would give
wallshift mode auto|dark|light
wallshift accent N|auto      use another color from the wallpaper
wallshift daily on|off       bright by day, dark by night
wallshift group NAME         only dark, bright, calm or colorful wallpapers, or one subfolder (all = everything)
wallshift scheme save NAME   keep the current colors; "scheme use NAME" puts them on any wallpaper, "scheme off" stops
wallshift palette FILE       show the colors without applying them
```

Run `wallshift help` for the rest.

## How it works

1. The image is scaled to 96 px and every pixel goes into a hue histogram, weighted toward vivid colors of medium lightness. The strongest hue becomes the accent, and the next clearly different one the second accent.
2. A palette of 26 colors is built around those hues, with the lightness of each role fixed.
3. The files in `templates/` are ordinary Catppuccin themes. Each Catppuccin color in them is swapped for the matching role, which is why adding an app usually means dropping in its Catppuccin theme.
4. Apps that can reload are told to, so open kitty windows, btop, cava and Neovim change color right away.

A systemd path unit notices when the wallpaper is changed from COSMIC Settings and updates the theme too.

The current colors are also written to `~/.local/share/wallshift/palette.json`, so your own scripts can follow along. The clock, weather and calendar on the desktop in the recording are such a script and not part of wallshift.

## Good to know

- Made and used on Pop!_OS 26.04 with COSMIC 1.0. Other distributions with COSMIC should work but are untested.
- COSMIC needs a moment to load a very large wallpaper (about two seconds for a 4K PNG here), so the new picture can appear just after the new colors.
- The optional boot animation (`wallshift boot`) installs a Plymouth theme and asks for your password. It is made for Debian-based systems.

## Credits

Templates are based on [Catppuccin](https://github.com/catppuccin) themes (MIT, see `templates/LICENSE-catppuccin.txt`).

The wallpapers in the recordings ship with COSMIC: Dunes, Mirror Grove, Still Peaks and the COSMIC wallpaper by System76 (CC BY-SA 4.0), the Webb-inspired wallpaper by System76 (CC BY 4.0), the Orion nebula by NASA, ESA, M. Robberto (STScI/ESA) and the Hubble Space Telescope Orion Treasury Project Team, the phytoplankton bloom by NASA Earth Observatory, and the Tarantula nebula by NASA/JPL-Caltech. The recordings in `docs/` show that artwork and are shared under CC BY-SA 4.0.

The code is MIT licensed.
