# wallshift

Pick a wallpaper, and your whole [COSMIC](https://system76.com/cosmic) desktop takes its colors: panels, windows, terminal, editors, music player, even the cursor and folder icons.

![Hovering over wallpapers in the picker previews the theme each one gives](docs/demo.gif)

- **See it before you pick it.** Each wallpaper shows its palette, and hovering tries the colors on the picker.
- **Readable colors.** Colors are built in OKLCH at fixed lightness, so text keeps its contrast whatever the image. Red stays red and green stays green, only tinted toward the wallpaper.
- **Light and dark.** Bright images give a light theme, dark ones a dark theme, or choose one yourself.
- **Several monitors.** Different wallpapers per screen, with one of them setting the colors.
- **Day and night.** Optionally, bright wallpapers from 07:00 and dark ones from 19:00.
- **Video wallpapers.** MP4, WebM, MKV and MOV files work too, and take their colors from a still. They pause on battery and while a game runs.
- **Smooth changes.** The old wallpaper fades into the new one (needs `gir1.2-gtklayershell-0.1`; without it the change is instant).
- **Small.** One Python file using GTK, which is already on most desktops. No build step. The only thing left running is a small service that plays video wallpapers; `systemctl --user disable --now wallshift-video` turns it off.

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
4. Apps that can reload are told to, so open terminals change color right away.

A systemd path unit notices when the wallpaper is changed from COSMIC Settings and updates the theme too.

## Good to know

- Made and used on Pop!_OS 26.04. Other distributions with COSMIC should work but are untested.
- The optional boot animation (`wallshift boot`) installs a Plymouth theme and asks for your password. It is made for Debian-based systems.

## Credits

Templates are based on [Catppuccin](https://github.com/catppuccin) themes (MIT, see `templates/LICENSE-catppuccin.txt`). Demo images are from NASA; Orion nebula by NASA, ESA, M. Robberto (STScI/ESA) and the Hubble Space Telescope Orion Treasury Project Team; Tarantula nebula by NASA/JPL-Caltech.

MIT licensed.
