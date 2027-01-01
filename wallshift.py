#!/usr/bin/python3
"""wallshift: theme the whole system from the current wallpaper.

  wallshift                     open (or close) the picker
  wallshift set FILE [OUTPUT]   apply a wallpaper to all monitors, or just one (e.g. DP-1)
  wallshift next | random
  wallshift find                search wallhaven.cc for new wallpapers, with the colors each one would give
  wallshift mode auto|dark|light   auto = light theme for bright wallpapers
  wallshift accent N|auto       use the Nth color found in the wallpaper (remembered per wallpaper)
  wallshift daily on|off        bright wallpapers from 07:00, dark ones from 19:00
  wallshift group NAME          use only dark, bright, calm or colorful wallpapers, or those in a subfolder (all = everything)
  wallshift scheme save NAME | use NAME | delete NAME | off | list    keep colors you like and use them with any wallpaper
  wallshift lead OUTPUT         which monitor's wallpaper sets the colors
  wallshift apply               rebuild the theme (after editing templates)
  wallshift login FILE|desktop  login screen wallpaper (desktop = same as the desktop)
  wallshift boot                choose the boot animation
  wallshift play                show video wallpapers (run by wallshift-video.service)
  wallshift slack               print the current colors for Slack's custom theme box
  wallshift sync                re-theme if something changed elsewhere (e.g. COSMIC Settings)
  wallshift palette FILE        print the palette without applying it
"""
import colorsys, fcntl, hashlib, json, math, os, random, re, shutil, signal, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

H = Path.home()
WALLS = H / "Pictures/Wallpapers"
BASE = H / ".local/share/wallshift"
TPL = BASE / "templates"
CACHE = H / ".cache/wallshift"
STATE = BASE / "state.json"
COSMIC = H / ".config/cosmic"
BGS = [COSMIC / "com.system76.CosmicBackground.Dark/v1", COSMIC / "com.system76.CosmicBackground.Light/v1"]
if not any(d.is_dir() for d in BGS): BGS = [COSMIC / "com.system76.CosmicBackground/v1"] * 2      # COSMIC versions that keep one wallpaper for both modes
MODE = COSMIC / "com.system76.CosmicTheme.Mode/v1/is_dark"
ICONS = H / ".local/share/icons"
EXTS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".jxl", ".heic", ".bmp", ".tiff", ".tif", ".gif", ".qoi"}
VIDEO = {".mp4", ".webm", ".mkv", ".mov"}   # shown with mpvpaper; a still from the video is the wallpaper for everything else
BRIGHT = .65   # average lightness (0-1) above which "auto" picks a light theme
NATIVE = {".png", ".jpg", ".jpeg", ".webp"}   # anything else is converted to PNG for the compositor

MOCHA = dict(rosewater="f5e0dc", flamingo="f2cdcd", pink="f5c2e7", mauve="cba6f7", red="f38ba8", maroon="eba0ac",
    peach="fab387", yellow="f9e2af", green="a6e3a1", teal="94e2d5", sky="89dceb", sapphire="74c7ec", blue="89b4fa",
    lavender="b4befe", text="cdd6f4", subtext1="bac2de", subtext0="a6adc8", overlay2="9399b2", overlay1="7f849c",
    overlay0="6c7086", surface2="585b70", surface1="45475a", surface0="313244", base="1e1e2e", mantle="181825", crust="11111b")
LATTE = dict(rosewater="dc8a78", flamingo="dd7878", pink="ea76cb", mauve="8839ef", red="d20f39", maroon="e64553",
    peach="fe640b", yellow="df8e1d", green="40a02b", teal="179299", sky="04a5e5", sapphire="209fb5", blue="1e66f5",
    lavender="7287fd", text="4c4f69", subtext1="5c5f77", subtext0="6c6f85", overlay2="7c7f93", overlay1="8c8fa1",
    overlay0="9ca0b0", surface2="acb0be", surface1="bcc0cc", surface0="ccd0da", base="eff1f5", mantle="e6e9ef", crust="dce0e8")
ROLE = {**{v: k for k, v in LATTE.items()}, **{v: k for k, v in MOCHA.items()}}
NEUTRAL = ("text subtext1 subtext0 overlay2 overlay1 overlay0 surface2 surface1 surface0 base mantle crust").split()
ACCENTS = [k for k in MOCHA if k not in NEUTRAL]

# ---------- colour maths (OKLCH) ----------
def lin(c): return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
def gam(c): return 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055
def to_lch(r, g, b):
    r, g, b = lin(r), lin(g), lin(b)
    l = (.4122214708*r + .5363325363*g + .0514459929*b) ** (1/3)
    m = (.2119034982*r + .6806995451*g + .1073969566*b) ** (1/3)
    s = (.0883024619*r + .2817188376*g + .6299787005*b) ** (1/3)
    L = .2104542553*l + .7936177850*m - .0040720468*s
    A = 1.9779984951*l - 2.4285922050*m + .4505937099*s
    B = .0259040371*l + .7827717662*m - .8086757660*s
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360
def to_hex(L, C, h):
    while True:   # lower chroma until the colour fits sRGB
        a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
        l, m, s = (L+.3963377774*a+.2158037573*b)**3, (L-.1055613458*a-.0638541728*b)**3, (L-.0894841775*a-1.2914855480*b)**3
        rgb = (4.0767416621*l-3.3077115913*m+.2309699292*s, -1.2684380046*l+2.6097574011*m-.3413193965*s, -.0041960863*l-.7034186147*m+1.7076147010*s)
        if C < .002 or all(-.0005 <= c <= 1.0005 for c in rgb): break
        C -= .002
    return "".join(f"{round(gam(min(1, max(0, c))) * 255):02x}" for c in rgb)
def hx(s): return to_lch(*(int(s[i:i+2], 16) / 255 for i in (0, 2, 4)))
def hdist(a, b): return abs((a - b + 180) % 360 - 180)
def toward(h, target, most):
    d = (target - h + 180) % 360 - 180
    return (h + max(-most, min(most, d * .3))) % 360

def analyse(path):
    path = still(path)
    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 96, 96, True)
    px, n, rs, w, h = pb.get_pixels(), pb.get_n_channels(), pb.get_rowstride(), pb.get_width(), pb.get_height()
    vivid, area, csum, lsum = [0.0] * 36, [0.0] * 36, 0.0, 0.0
    for y in range(h):
        for x in range(w):
            i = y * rs + x * n
            L, C, hue = to_lch(px[i]/255, px[i+1]/255, px[i+2]/255)
            csum += C; lsum += L
            if C < .015: continue
            b = int(hue // 10) % 36
            area[b] += C
            if .25 < L < .97: vivid[b] += C ** 2 * (1 - abs(L - .68))
    smooth = lambda v: [v[i-1]*.5 + v[i] + v[(i+1) % 36]*.5 for i in range(36)]
    vivid, area = smooth(vivid), smooth(area)
    grey = csum / (w * h) < .012 or max(vivid) == 0
    acc = 265.0 if grey else vivid.index(max(vivid)) * 10 + 5.0
    tint = acc if max(area) == 0 else area.index(max(area)) * 10 + 5.0
    # second accent: strongest hue in the image clearly different from the first
    far = [(v, i*10+5.0) for i, v in enumerate(vivid) if hdist(i*10+5, acc) >= 45]
    v2, second = max(far) if far else (0, 0)
    if grey or v2 < max(vivid) * .04: second = (acc - 50) % 360
    hues = [acc]   # accent choices: up to four clearly different colours that are really in the image
    for v, hu in sorted(((v, i*10+5.0) for i, v in enumerate(vivid)), reverse=True):
        if not grey and len(hues) < 4 and v > max(vivid) * .01 and all(hdist(hu, o) >= 35 for o in hues): hues.append(hu)
    found = len(hues)
    for d in (60, 300, 180):   # few colours in the image: offer hues that go well with the main one
        if len(hues) < 3 and all(hdist(acc + d, o) >= 35 for o in hues): hues.append((acc + d) % 360)
    return dict(chroma=csum / (w * h), acc=acc, tint=tint, second=second, k=.15 if grey else 1.0, bright=lsum / (w * h), hues=hues, found=found)
def scheme(c=None):
    """The saved colors in use, if any"""
    c = c or config(); return c.get("schemes", {}).get(c.get("scheme"))
def choice(img, info=None):
    """analyse(), with the accent the user picked for this wallpaper"""
    i = dict(info or analyse(img)); h = config().get("accents", {}).get(str(img))
    if h in i["hues"] and h != i["acc"]:
        i["second"] = next((o for o in i["hues"] if hdist(o, h) >= 45), (h - 50) % 360); i["acc"] = h
    return {**i, **(scheme() or {})}
def palette(path, light=False, info=None):
    i = info or analyse(path); acc, tint, second, k = i["acc"], i["tint"], i["second"], i["k"]
    src, P = (LATTE if light else MOCHA), {}
    for name in NEUTRAL:
        L, C, _ = hx(src[name]); P[name] = to_hex(L - (.06 if light and name.startswith(("text", "sub")) else 0), min(C, .02 if light else .028) * k, tint)
    for name in "red maroon peach yellow green teal sky".split():
        L, C, hu = hx(src[name]); P[name] = to_hex(min(L, .56) if light else L, C, toward(hu, acc, 12))
    #            light (L, C)   dark (L, C)   hue
    for name, l, d, hu in (("mauve", (.50, .17), (.79, .125), acc), ("lavender", (.56, .13), (.83, .085), acc + 12),
            ("pink", (.58, .15), (.86, .075), acc + 30), ("rosewater", (.60, .06), (.92, .025), acc), ("flamingo", (.58, .09), (.88, .04), acc),
            ("blue", (.50, .15), (.77, .115), second), ("sapphire", (.55, .11), (.80, .095), second + 12)):
        L, C = l if light else d; P[name] = to_hex(L, C * k, hu % 360)
    return P

# ---------- file helpers ----------
def write(path, text):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".ws-")
    with os.fdopen(fd, "w") as f: f.write(text)
    os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else 0o644)
    os.replace(tmp, path)
def recolour(text, P):
    m = {h: P[k] for h, k in ROLE.items()}
    text = re.sub(r"(?i)(#|%23|\b)([0-9a-f]{6})(?=[0-9a-f]{2}\b|\b)", lambda x: x[1] + m.get(x[2].lower(), x[2]), text)
    def rgb(x):
        n = m.get("%02x%02x%02x" % tuple(int(x[i]) for i in (2, 3, 4)))
        return x[0] if not n else x[1] + ", ".join(str(int(n[i:i+2], 16)) for i in (0, 2, 4))
    return re.sub(r"(rgba?\()(\d{1,3}), ?(\d{1,3}), ?(\d{1,3})", rgb, text)
def tpl(name, light=False):
    f = TPL / name; alt = f.with_name(f.stem + "-light" + f.suffix)
    return (alt if light and alt.exists() else f).read_text()
def run(*cmd, timeout=60): return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
def nearest(P):
    L, C, h = hx(P["mauve"])
    if C < .04: return "lavender"
    return min((a for a in ACCENTS if a not in ("rosewater", "flamingo")), key=lambda a: hdist(hx(MOCHA[a])[2], h))
def is_light(P): return hx(P["base"])[0] > .6
def procs(name): return [int(p) for p in run("pgrep", "-u", os.getuid(), "-x", name).stdout.split()]
def tell(name, sig):
    """Signal every running NAME that handles the signal. One that does not handle it would be killed by it, so it is left alone."""
    for pid in procs(name):
        try:
            m = re.search(r"(?m)^SigCgt:\s*([0-9a-f]+)", Path(f"/proc/{pid}/status").read_text())
            if m and int(m[1], 16) >> (sig - 1) & 1: os.kill(pid, sig)
        except OSError: pass

# ---------- targets ----------
def t_folders(P, near):
    for size in ("22x22", "24x24", "32x32", "48x48", "64x64"):
        d = ICONS / "Papirus" / size / "places"
        for f in d.glob(f"*-cat-mocha-{near}*.svg"):
            link = d / f.name.replace(f"-cat-mocha-{near}", "")
            if link.exists() and not link.is_symlink(): continue
            tmp = d / (".ws-" + link.name); tmp.unlink(missing_ok=True)
            tmp.symlink_to(f.name); os.replace(tmp, link)
def t_cosmic(P, near, both):
    for light, pal in both.items():
        t = recolour(tpl("cosmic.ron"), pal).replace("catppuccin-mocha-mauve-cursors", f"catppuccin-mocha-{near}-cursors")
        t = t.replace('"Catppuccin Mocha Mauve"', '"Wallpaper Light"' if light else '"Wallpaper Dark"')
        if light: t = t.replace("palette: Dark((", "palette: Light((").replace('"Papirus-Dark"', '"Papirus-Light"')
        write(BASE / ("theme-light.ron" if light else "theme.ron"), t)
    light = is_light(P); files = [BASE / f for f in (("theme.ron", "theme-light.ron") if light else ("theme-light.ron", "theme.ron"))]
    try: import_fast(files)
    except Exception as e:
        print(f"wallshift: fast import failed ({e}); using the normal one", file=sys.stderr)
        for f in files:
            r = run("cosmic-settings", "appearance", "import", f)
            if r.returncode: raise RuntimeError(r.stderr[-300:])
    want = "false" if light else "true"
    if not MODE.exists() or MODE.read_text().strip() != want: write(MODE, want)
def import_fast(files):
    """COSMIC's importer flushes ~40 files to disk one by one (8 s here). Run it in RAM, then copy the results."""
    conf = H / ".config"; names = [f"cosmic/com.system76.CosmicTheme.{n}" for n in ("Dark.Builder", "Light.Builder", "Dark", "Light")]
    with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR", "/dev/shm")) as t:
        t = Path(t)
        for d in names + ["cosmic/com.system76.CosmicTheme.Mode"]:
            if (conf / d).exists(): shutil.copytree(conf / d, t / d)
        for f in files:
            r = subprocess.run(["cosmic-settings", "appearance", "import", str(f)], env={**os.environ, "XDG_CONFIG_HOME": str(t)}, capture_output=True, text=True, timeout=30)
            if r.returncode: raise RuntimeError(r.stderr[-300:])
        for d in names[2:]:
            n = t / d / "v2/name"
            if '"Wallpaper' not in n.read_text(): raise RuntimeError(f"importer did not write {d}")
            n.write_text(f'"Wallpaper {d.rsplit(".", 1)[1]}"')   # COSMIC numbers duplicate names; keep ours stable
        for d in names + ["gtk-4.0/cosmic", "qt5ct/colors", "qt6ct/colors"]:
            for f in (t / d).rglob("*"):
                if f.is_symlink() or not f.is_file(): continue
                dst = conf / f.relative_to(t); new = f.read_text()
                if not dst.exists() or dst.read_text() != new: write(dst, new)
def t_kitty(P, near):
    write(H / ".config/kitty/wallpaper-theme.conf", recolour(tpl("kitty.conf", is_light(P)), P))
    for pid in procs("kitty"):
        if os.path.basename(os.readlink(f"/proc/{pid}/exe")).startswith("kitty"): os.kill(pid, signal.SIGUSR1)
def t_shell(P, near):
    write(BASE / "shell.zsh", recolour(tpl("shell.zsh", is_light(P)), P))
    p = H / ".config/starship.toml"
    if p.exists():
        s = p.read_text()
        for k in MOCHA: s = re.sub(rf'(?m)^{k} = "#[0-9a-fA-F]{{6}}"', f'{k} = "#{P[k]}"', s)
        write(p, s)
    write(H / ".config/btop/themes/wallpaper.theme", recolour(tpl("btop.theme"), P))
    tell("btop", signal.SIGUSR2)      # btop: read the config and theme again
    c = lambda k: "38;2;" + ";".join(str(int(P[k][i:i+2], 16)) for i in (0, 2, 4))
    f = tpl("fastfetch.jsonc")
    for k in MOCHA:
        f = f.replace("38;2;" + ";".join(str(int(MOCHA[k][i:i+2], 16)) for i in (0, 2, 4)) + '"', c(k) + '"')
    write(H / ".config/fastfetch/config.jsonc", f)
def t_bat(P, near):
    write(H / ".config/bat/themes/Wallpaper.tmTheme", recolour(tpl("bat.tmTheme", is_light(P)), P))
    bat = shutil.which("bat", path=f"{H}/.local/bin:{os.environ.get('PATH', '')}") or shutil.which("batcat")
    if bat: run(bat, "cache", "--build")
def t_vscode(P, near):
    p = H / ".var/app/com.visualstudio.code/config/Code/User/settings.json"
    if not p.exists(): return
    try: s = json.loads(p.read_text() or "{}")
    except ValueError: raise RuntimeError("settings.json has comments or a syntax error; left untouched")
    light = is_light(P); name = "Catppuccin Latte" if light else "Catppuccin Mocha"; key = f"[{name}]"
    t = json.loads(recolour(tpl("vscode.json", light), P))
    if s.get("workbench.colorTheme") in ("Catppuccin Latte", "Catppuccin Mocha"):
        s["workbench.colorTheme"] = name; s["workbench.iconTheme"] = "catppuccin-latte" if light else "catppuccin-mocha"
    s.setdefault("workbench.colorCustomizations", {})[key] = t["colors"]
    s.setdefault("editor.tokenColorCustomizations", {})[key] = {"textMateRules": t["tokenColors"]}
    s.setdefault("editor.semanticTokenColorCustomizations", {})[key] = {"enabled": True, "rules": t["semanticTokenColors"]}
    write(p, json.dumps(s, indent=4, ensure_ascii=False))
def t_discord(P, near):
    d = H / ".var/app/com.discordapp.Discord/config/Vencord"
    if d.exists(): write(d / "themes/catppuccin-mocha-mauve.theme.css", recolour(tpl("discord.css"), P))
def t_spotify(P, near):
    d = H / ".config/spicetify/Themes/catppuccin"
    if not d.exists(): return
    write(d / "color.ini", recolour(tpl("spotify.ini"), P))
    r = run(H / ".local/bin/spicetify", "refresh")
    if r.returncode: raise RuntimeError((r.stderr or r.stdout)[-200:])

def t_tools(P, near):
    c = H / ".config"
    write(c / "yazi/theme.toml", recolour(tpl("yazi.toml"), P))
    write(c / "lazygit/wallpaper.yml", recolour(tpl("lazygit.yml"), P))
    write(c / "nvim/colors/wallpaper.lua", recolour(tpl("nvim.lua"), P).replace("@BG@", "light" if is_light(P) else "dark"))
    write(c / "cava/themes/wallpaper", recolour(tpl("cava.ini"), P))
    tell("cava", signal.SIGUSR2)      # cava: reload colours only
    nvim = shutil.which("nvim", path=f"{H}/.local/bin:{os.environ.get('PATH', '')}")
    for sock in Path(os.environ.get("XDG_RUNTIME_DIR") or "/nonexistent").glob("nvim.*.0") if nvim else ():      # every open Neovim that uses the theme loads it again
        try: run(nvim, "--server", sock, "--remote-expr", "get(g:, 'colors_name', '') ==# 'wallpaper' ? execute('colorscheme wallpaper') : ''", timeout=3)
        except (subprocess.TimeoutExpired, OSError): pass
def t_obsidian(P, near):
    for reg in (H / ".var/app/md.obsidian.Obsidian/config/obsidian/obsidian.json", H / ".config/obsidian/obsidian.json"):
        if not reg.exists(): continue
        for v in json.loads(reg.read_text()).get("vaults", {}).values():
            d = Path(v.get("path", "")) / ".obsidian"
            if not d.is_dir(): continue
            write(d / "snippets/wallpaper.css", recolour(tpl("obsidian.css"), P))
            a = d / "appearance.json"; j = json.loads(a.read_text()) if a.exists() else {}
            on = j.setdefault("enabledCssSnippets", [])
            if "wallpaper" not in on and not (d / "snippets/.wallshift").exists():   # enable once; respect it if turned off later
                on.append("wallpaper"); write(a, json.dumps(j, indent=2))
            write(d / "snippets/.wallshift", "")
def t_obs(P, near):
    d = H / ".var/app/com.obsproject.Studio/config/obs-studio"
    if not d.is_dir(): return
    light = is_light(P); g = "overlay0 surface2 surface1 surface0 base mantle crust crust".split() if not light else "overlay1 base base mantle mantle crust surface0 surface1".split()
    v = {f"grey{i+1}": P[k] for i, k in enumerate(g)}
    L, C, h = hx(P["mauve"]); off = (0, -.10, -.26, -.34, -.42) if not light else (.20, .26, .30, .24, .18)
    v.update(zip(("primary_lighter", "primary_light", "primary", "primary_dark", "primary_darker"), (to_hex(L + o, C, h) for o in off)))
    v.update(text=P["text"], text_light=P["subtext1"], text_muted=P["subtext0"])
    f = d / "themes/Wallpaper.ovt"; first = not f.exists()
    write(f, "@OBSThemeMeta {\n    name: 'Wallpaper';\n    id: 'io.github.wallshift.obs';\n    extends: 'com.obsproject.Yami%s';\n    author: 'wallshift';\n    dark: '%s';\n}\n\n@OBSThemeVars {\n" % (".Light" if light else "", "false" if light else "true")
        + "".join(f"    --{k}: #{c};\n" for k, c in v.items()) + "}\n")
    ini = d / "user.ini"
    if first and ini.exists() and not procs("obs"):    # select it once; a later choice in OBS is respected
        t = ini.read_text(); bom = "\ufeff" if t.startswith("\ufeff") else ""; t = t[len(bom):]
        if not re.search(r"(?m)^Theme=", t):
            t = re.sub(r"(?m)^\[Appearance\]\n", "[Appearance]\nTheme=io.github.wallshift.obs\n", t) if "[Appearance]" in t else t + "\n[Appearance]\nTheme=io.github.wallshift.obs\n"
            write(ini, bom + t)
def mix(a, b, k): return "".join(f"{round(int(a[i:i+2], 16) * k + int(b[i:i+2], 16) * (1 - k)):02x}" for i in (0, 2, 4))
def t_terminal(P, near):
    c, light = H / ".config", is_light(P)
    write(H / ".atuin/themes/wallpaper.toml", recolour(tpl("atuin.toml"), P))
    write(c / "MangoHud/MangoHud.conf", recolour(tpl("mangohud.conf"), P))
    write(c / "zellij/themes/wallpaper.kdl", recolour(tpl("zellij.kdl"), P))
    z = c / "zellij/config.kdl"
    if z.exists(): os.utime(z)      # running sessions reload when their config changes
    m = lambda k, a: "#" + mix(P[k], P["base"], a)
    write(c / "delta/wallpaper.gitconfig", f"""# Generated by wallshift
[delta "wallpaper"]
	{"light" if light else "dark"} = true
	syntax-theme = Wallpaper
	minus-style = syntax "{m('red', .16)}"
	minus-emph-style = syntax "{m('red', .36)}"
	plus-style = syntax "{m('green', .16)}"
	plus-emph-style = syntax "{m('green', .36)}"
	line-numbers-minus-style = "#{P['red']}"
	line-numbers-plus-style = "#{P['green']}"
	line-numbers-zero-style = "#{P['overlay0']}"
	line-numbers-left-style = "#{P['surface2']}"
	line-numbers-right-style = "#{P['surface2']}"
	file-style = bold "#{P['mauve']}"
	file-decoration-style = "#{P['surface2']}" ul
	hunk-header-style = syntax
	hunk-header-decoration-style = "#{P['surface2']}" box
""")
def ini_set(text, section, key, value):
    """Set one key in a KDE-style config file, leaving everything else alone"""
    line = f"{key}={value}"; m = re.search(rf"(?ms)^\[{re.escape(section)}\]\n(.*?)(?=^\[|\Z)", text)
    if not m: return text.rstrip("\n") + f"\n\n[{section}]\n{line}\n"
    body = re.sub(rf"(?m)^{re.escape(key)}=.*$", lambda _: line, m[1]) if re.search(rf"(?m)^{re.escape(key)}=", m[1]) else f"{line}\n{m[1]}"
    return text[:m.start(1)] + body + text[m.end(1):]
def t_kate(P, near):
    v = H / ".var/app/org.kde.kate"
    if not v.is_dir(): return
    t = re.sub(r'"#([0-9a-fA-F]{2})([0-9a-fA-F]{6})"', lambda m: f'"#{m[1]}{P.get(ROLE.get(m[2].lower()), m[2])}"', tpl("kate.theme", is_light(P)))   # #AARRGGBB
    f = v / "data/org.kde.syntax-highlighting/themes/wallpaper.theme"; first = not f.exists()
    write(f, re.sub(r'"name": "Catppuccin \w+"', '"name": "Wallpaper"', recolour(t, P)))
    write(v / "data/color-schemes/Wallpaper.colors", kde_colors(P))
    rc = v / "config/katerc"
    if first and not procs("kate"):     # select it once; a later choice in Kate is respected
        s = rc.read_text() if rc.exists() else ""
        for a in (("KTextEditor Renderer", "Auto Color Theme Selection", "false"), ("KTextEditor Renderer", "Color Theme", "Wallpaper"), ("UiSettings", "ColorScheme", "Wallpaper")): s = ini_set(s, *a)
        write(rc, s)
    elif first: f.unlink()      # Kate is open and would overwrite its settings: try again at the next switch
def kde_colors(P):
    """A complete KDE color scheme"""
    c = lambda k: ",".join(str(int(P[k][i:i+2], 16)) for i in (0, 2, 4))
    def group(bg, alt, fg="text", dim="subtext0", acc="mauve"):
        return "".join(f"{k}={c(x)}\n" for k, x in dict(BackgroundNormal=bg, BackgroundAlternate=alt, DecorationFocus="mauve", DecorationHover="mauve", ForegroundActive=acc,
            ForegroundInactive=dim, ForegroundLink="blue", ForegroundNegative="red", ForegroundNeutral="peach", ForegroundNormal=fg, ForegroundPositive="green", ForegroundVisited="lavender").items())
    g = {"Button": group("surface0", "surface1"), "Complementary": group("mantle", "crust"), "Header": group("mantle", "base"), "Header][Inactive": group("mantle", "base"),
        "Selection": group("mauve", "lavender", "crust", "crust", "crust"), "Tooltip": group("surface0", "surface1"), "View": group("base", "mantle"), "Window": group("mantle", "base")}
    return ("[General]\nColorScheme=Wallpaper\nName=Wallpaper\n\n[KDE]\ncontrast=4\n\n" + "\n".join(f"[Colors:{k}]\n{b}" for k, b in g.items())
        + f"\n[WM]\nactiveBackground={c('mantle')}\nactiveForeground={c('text')}\ninactiveBackground={c('mantle')}\ninactiveForeground={c('subtext0')}\n")
def t_kde(P, near):
    """VLC, KDE Connect and other KDE/Qt apps read their colors from kdeglobals"""
    f = H / ".config/kdeglobals"; old = f.read_text() if f.exists() else ""
    if old and "Generated by wallshift" not in old: return      # somebody else's settings
    write(f, "# Generated by wallshift\n" + kde_colors(P))
def t_fuzzel(P, near):
    write(H / ".config/fuzzel/wallpaper.ini", "# Generated by wallshift\n[colors]\n" + "".join(f"{k}={P[c]}{a}\n" for k, c, a in (("background", "base", "f2"), ("text", "text", "ff"), ("prompt", "mauve", "ff"), ("placeholder", "overlay1", "ff"),
        ("input", "text", "ff"), ("match", "mauve", "ff"), ("selection", "surface1", "ff"), ("selection-text", "text", "ff"), ("selection-match", "mauve", "ff"), ("counter", "overlay1", "ff"), ("border", "mauve", "ff"))))
def t_telegram(P, near):
    d = H / ".var/app/org.telegram.desktop/data"
    if d.is_dir(): write(d / "wallpaper.tdesktop-theme", recolour(tpl("telegram.theme", is_light(P)), P))     # chosen once in Telegram, then re-read when it starts
def t_qbittorrent(P, near):
    d = H / ".var/app/org.qbittorrent.qBittorrent"
    if not (H / ".local/share/flatpak/app/org.qbittorrent.qBittorrent").exists() and not Path("/var/lib/flatpak/app/org.qbittorrent.qBittorrent").exists(): return
    f = d / "data/wallpaper-theme/config.json"; first = not f.exists(); write(f, recolour(tpl("qbittorrent.json", is_light(P)), P))
    rc = d / "config/qBittorrent/qBittorrent.conf"
    if first and not procs("qbittorrent"):
        s = rc.read_text() if rc.exists() else ""
        for k, x in (("General\\UseCustomUITheme", "true"), ("General\\CustomUIThemePath", str(f))): s = ini_set(s, "Preferences", k, x)
        write(rc, s)
    elif first: f.unlink()
def slack(P): return ",".join("#" + P[k].upper() for k in ("mantle", "mauve", "green", "red"))

def apply_theme(img, light):
    info = choice(img); both = {l: palette(img, l, info) for l in (False, True)}
    P = both[light]; near = nearest(both[False])
    errs = {}
    def go(fn):
        try: fn(P, near, both) if fn is t_cosmic else fn(P, near)
        except Exception as e: errs[fn.__name__[2:]] = str(e)
    write(BASE / "palette.json", json.dumps(P, indent=1))
    go(t_folders)
    with ThreadPoolExecutor(12) as ex: list(ex.map(go, (t_cosmic, t_kitty, t_shell, t_bat, t_vscode, t_discord, t_spotify, t_tools, t_obsidian, t_obs, t_terminal, t_kate, t_kde, t_fuzzel, t_telegram, t_qbittorrent)))
    for k, v in errs.items(): print(f"wallshift: {k}: {v}", file=sys.stderr)
    return not errs

# ---------- wallpaper ----------
def outputs():
    """Connected monitors: {name: resolution}"""
    r = {}
    for d in sorted(Path("/sys/class/drm").glob("card*-*")):
        try:
            if (d / "status").read_text().strip() == "connected": r[d.name.split("-", 1)[1]] = ((d / "modes").read_text().split() or [""])[0]
        except OSError: pass
    return r
def is_dark(): return not MODE.exists() or MODE.read_text().strip() == "true"
def config():
    try: c = json.loads((BASE / "settings.json").read_text())
    except (OSError, ValueError): c = {}
    outs = outputs()
    if c.get("mode") not in ("auto", "dark", "light"): c["mode"] = "auto"
    if c.get("lead") not in outs:    # default: the biggest monitor
        c["lead"] = max(outs, key=lambda o: math.prod(map(int, re.findall(r"\d+", outs[o])[:2] or [0])), default=None)
    return c
def sources():
    """{monitor: wallpaper} as COSMIC currently has it"""
    d = BGS[0 if is_dark() else 1]
    def src(f):
        if not f.exists(): return None
        m = re.search(r'source: Path\("((?:[^"\\]|\\.)*)"\)', f.read_text())
        return json.loads(f'"{m[1]}"') if m else None
    same = (d / "same-on-all").exists() and (d / "same-on-all").read_text().strip() == "true"
    return {o: (None if same else src(d / f"output.{o}")) or src(d / "all") for o in outputs()}
def write_bg(srcs, lead):
    for d in BGS:
        def entry(out, path):
            f = d / ("all" if out == "all" else f"output.{out}")
            t = next((x for x in (f, d / "all", BGS[0] / "all") if x.exists()), None)
            if not t: sys.exit("wallshift: COSMIC has no wallpaper settings yet. Set any wallpaper once in COSMIC Settings, then run this again.")
            t = t.read_text()
            q = json.dumps(path, ensure_ascii=False)
            t = re.sub(r'output: "[^"]*"', lambda m: f'output: "{out}"', t)
            write(f, re.sub(r"source: \w+\(.*\),(?=\n)", lambda m: f"source: Path({q}),", t))
        entry("all", srcs[lead])
        for o, p in srcs.items(): entry(o, p)
        write(d / "backgrounds", json.dumps(list(srcs)))
        write(d / "same-on-all", "false")
def still(img):
    """A video's stand-in picture: a typical frame from its first seconds"""
    img = Path(img)
    if img.suffix.lower() not in VIDEO: return img
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / (hashlib.sha1(f"{img}{img.stat().st_mtime}".encode()).hexdigest() + "-still.png")
    if not out.exists():
        tmp = out.with_name(f".{os.getpid()}-{out.name}")
        r = run("ffmpeg", "-nostdin", "-v", "error", "-y", "-i", img, "-t", "8", "-vf", "thumbnail=100", "-frames:v", "1", tmp)
        if r.returncode or not tmp.exists(): raise ValueError(f"cannot read the video {img.name}: {r.stderr.strip()[-200:]}")
        os.replace(tmp, out)
    return out
def native(img):
    if img.suffix.lower() in VIDEO: return still(img)
    if img.suffix.lower() in NATIVE: return img
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / (hashlib.sha1(f"{img}{img.stat().st_mtime}".encode()).hexdigest() + "-full.png")
    if not out.exists(): GdkPixbuf.Pixbuf.new_from_file(str(img)).savev(str(out), "png", [], [])
    return out
def load():
    try: return json.loads(STATE.read_text())
    except (OSError, ValueError): return {}
def locked():
    BASE.mkdir(parents=True, exist_ok=True); f = open(BASE / "lock", "w"); fcntl.flock(f, fcntl.LOCK_EX); return f
def retheme(st, force=False):
    """Theme from the lead monitor's wallpaper, unless that is already what is applied."""
    c = config(); img = Path(st["images"].get(c["lead"]) or "")
    if not img.is_file(): return True
    light = c["mode"] == "light" or (c["mode"] == "auto" and analyse(img)["bright"] > BRIGHT)
    key = [str(img), img.stat().st_mtime, light, c.get("accents", {}).get(str(img))] + ([scheme(c)] if scheme(c) else [])
    if key == st.get("applied") and not force: return True
    st["applied"], st["dark"] = key, not light
    write(STATE, json.dumps(st))
    return apply_theme(img, light)
def fresh():
    """Saved state, corrected with what COSMIC really shows"""
    st = load(); now = sources(); old = st.get("sources", {}); im = st.get("images", {})
    st["images"] = {o: (im.get(o) if im.get(o) and old.get(o) == p else p) for o, p in now.items() if p}
    st["sources"] = {o: p for o, p in now.items() if p}
    return st
def set_wall(img, out=None):
    img = Path(img).expanduser().resolve()
    GdkPixbuf.Pixbuf.new_from_file_at_scale(str(still(img)), 16, 16, True)   # raises if it is not a readable image
    if out and out not in outputs(): sys.exit(f"No monitor called {out}. Connected: {', '.join(outputs())}")
    with locked():
        use, st = str(native(img)), fresh(); cover = fade_from({o: p for o, p in st["sources"].items() if (not out or o == out) and p != use and not {Path(st["images"].get(o, "")).suffix.lower(), img.suffix.lower()} & VIDEO})
        for o in ([out] if out else outputs()): st["images"][o] = str(img); st["sources"][o] = use
        write(STATE, json.dumps(st)); write_bg(st["sources"], config()["lead"])
        if cover: cover.stdin.close()      # the new wallpaper is set: fade the old one out
        return retheme(st)
def fade_from(old):
    """Cover the wallpaper with a picture of the old one, so that the change underneath can be faded in. None if that is not possible (it needs GtkLayerShell)."""
    import select
    old = {o: p for o, p in old.items() if Path(p).is_file()}
    if not old or not os.environ.get("WAYLAND_DISPLAY"): return None
    p = subprocess.Popen([sys.executable, __file__, "_fade", json.dumps(old)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    if select.select([p.stdout], [], [], 2)[0] and p.stdout.readline(): return p
    p.kill(); p.wait(); return None
def fade(old):
    try: gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); gi.require_version("GtkLayerShell", "0.1")
    except ValueError: return True
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell as LS
    WAIT, TIME = .6, .7; d = Gdk.Display.get_default(); start = [None]; wins = []
    t = re.sub(r"\x1b\[[0-9;]*m", "", run("cosmic-randr", "list").stdout); at = {n: (int(x), int(y)) for n, x, y in re.findall(r"(?m)^(\S+) \(enabled\)[\s\S]*?Position: (-?\d+),(-?\d+)", t)}
    for m in (d.get_monitor(i) for i in range(d.get_n_monitors())):
        g = m.get_geometry(); o = next((o for o in old if at.get(o) == (g.x, g.y)), None)
        if not o: continue
        w, h = g.width, g.height; pb = GdkPixbuf.Pixbuf.new_from_file(old[o]); z = max(w / pb.get_width(), h / pb.get_height()); pb = pb.scale_simple(max(w, round(pb.get_width() * z)), max(h, round(pb.get_height() * z)), 2)
        pb = pb.new_subpixbuf((pb.get_width() - w) // 2, (pb.get_height() - h) // 2, w, h); im = Gtk.Image.new_from_pixbuf(pb)
        win = Gtk.Window(app_paintable=True); win.set_visual(win.get_screen().get_rgba_visual()); LS.init_for_window(win); LS.set_namespace(win, "wallshift-fade"); LS.set_layer(win, LS.Layer.BACKGROUND); LS.set_monitor(win, m); LS.set_exclusive_zone(win, -1)
        for e in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT): LS.set_anchor(win, e, True)
        win.add(im); win.show_all(); wins.append(im)
    if not wins: return True
    def step(*_):
        x = min(1, max(0, (time.monotonic() - start[0] - WAIT) / TIME)); [w.set_opacity(1 - x * x * (3 - 2 * x)) for w in wins]
        if time.monotonic() - start[0] > WAIT + TIME: Gtk.main_quit()
        return True
    def go(*_): start[0] = time.monotonic(); GLib.timeout_add(16, step); return False
    GLib.timeout_add(120, lambda: print("ready", flush=True)); GLib.io_add_watch(0, GLib.IO_HUP | GLib.IO_IN, go); GLib.timeout_add_seconds(8, Gtk.main_quit); Gtk.main(); return True
LIST = H / ".local/state/cosmic/com.system76.CosmicBackground/v1/wallpapers"   # what the login screen reads
def write_list(srcs):
    if LIST.parent.is_dir(): write(LIST, "[\n" + "".join(f"    ({json.dumps(o)}, Path({json.dumps(p, ensure_ascii=False)})),\n" for o, p in srcs.items()) + "]")
def set_login(img):
    if img != "desktop":
        img = Path(img).expanduser().resolve(); GdkPixbuf.Pixbuf.new_from_file_at_scale(str(still(img)), 16, 16, True); img = str(img)
    with locked(): write(BASE / "settings.json", json.dumps({**config(), "login": None if img == "desktop" else img}))
    return True
def session(what):
    """The login screen shows whatever COSMIC's wallpaper list says, so swap it as the session ends and put it back at login."""
    img = config().get("login")
    if what == "end" and img and Path(img).is_file(): write_list({o: str(native(Path(img))) for o in outputs()})
    elif what == "start" and sources(): write_list({o: p for o, p in sources().items() if p}); return daily()
    return True
def set_config(**kw):
    with locked():
        write(BASE / "settings.json", json.dumps({**config(), **kw})); return retheme(fresh())
def sync():
    with locked():
        st = fresh()
        if "dark" in st and st["dark"] != is_dark():    # dark mode was toggled in COSMIC: follow it
            write(BASE / "settings.json", json.dumps({**config(), "mode": "dark" if is_dark() else "light"}))
        write(STATE, json.dumps(st)); return retheme(st)
def set_scheme(do, name=None):
    with locked():
        st = fresh(); c = config(); S = dict(c.get("schemes", {})); now = c.get("scheme")
        if do == "save": i = choice(st["images"][c["lead"]]); S[name] = {k: i[k] for k in ("acc", "tint", "second", "k")}; now = name
        elif do == "off": now = None
        elif name not in S: sys.exit(f"No saved colors called {name}")
        elif do == "use": now = name
        else: del S[name]; now = None if now == name else now
        write(BASE / "settings.json", json.dumps({**c, "schemes": S, "scheme": now})); return retheme(st)
def set_accent(n):
    with locked():
        st = fresh(); c = config(); img = st["images"][c["lead"]]; hues = analyse(img)["hues"]; acc = dict(c.get("accents", {})); acc.pop(img, None)
        if n != "auto":
            if not n.isdigit() or not 1 <= int(n) <= len(hues): sys.exit(f"This wallpaper has {len(hues)} accent choice(s): 1-{len(hues)}, or auto")
            if int(n) > 1: acc[img] = hues[int(n) - 1]
        write(BASE / "settings.json", json.dumps({**c, "accents": acc})); return retheme(st)
def period(): return "day" if 7 <= time.localtime().tm_hour < 19 else "night"
MOODS = ("dark", "bright", "calm", "colorful")
def moods(ps):
    """(wallpaper, [lightness, colorfulness])"""
    f = CACHE / "moods.json"
    try: old = json.loads(f.read_text())
    except (OSError, ValueError): old = {}
    new = {}
    for p in ps:
        k = f"{p}|{p.stat().st_mtime}"
        try: new[k] = old[k] if k in old else [(i := analyse(p))["bright"], i["chroma"]]
        except Exception: continue      # unreadable image
        yield p, new[k]
    if set(new) - set(old): write(f, json.dumps({**{k: v for k, v in old.items() if Path(k.rsplit("|", 1)[0]).exists()}, **new}))
def pools():
    """The folder split in two by brightness: (night, day)"""
    w = [p for p, _ in sorted(moods(walls()), key=lambda x: x[1][0])]; n = (len(w) + 1) // 2
    return w[:n], w[n:] or w
def daily(what=None):
    with locked():
        c = config(); now = period()
        if what: write(BASE / "settings.json", json.dumps({**c, "daily": what == "on", "period": now})); return True
        if not c.get("daily") or c.get("period") == now: return True
        write(BASE / "settings.json", json.dumps({**c, "period": now}))
        cur = load().get("images", {}).get(c["lead"]); pool = pools()[now == "day"]
    pick = [p for p in pool if str(p.resolve()) != cur] or pool
    return set_wall(random.choice(pick)) if pick else True
def images(d):
    """Wallpapers in the folder and its subfolders; hidden ones are skipped"""
    ok = EXTS | VIDEO if shutil.which("mpvpaper") and shutil.which("ffmpeg") else EXTS
    return sorted((p for p in d.rglob("*") if p.suffix.lower() in ok and not any(x.startswith(".") for x in p.relative_to(d).parts) and p.is_file()), key=lambda p: p.name.lower())
def folders(): return sorted((d.name for d in WALLS.iterdir() if d.is_dir() and not d.name.startswith(".")), key=str.lower) if WALLS.is_dir() else []
def set_group(name):
    with locked(): write(BASE / "settings.json", json.dumps({**config(), "group": name}))
    return True
def walls(group=None):
    """The wallpapers in the chosen group. The moods are halves of the collection, so they always hold something."""
    if group is None:
        try: group = json.loads((BASE / "settings.json").read_text()).get("group", "all")
        except (OSError, ValueError): group = "all"
    if group in folders(): return images(WALLS / group)
    every = images(WALLS)
    if group not in MOODS: return every
    w = [p for p, _ in sorted(moods(every), key=lambda x: x[1][group in ("calm", "colorful")], reverse=group in ("bright", "colorful"))]
    return sorted(w[:(len(w) + 1) // 2], key=lambda p: p.name.lower())

def play():
    """Keep video wallpapers running (wallshift-video.service). They stop, leaving the still picture, on battery and while a game runs."""
    from gi.repository import Gio, GLib
    procs_, bus = {}, Gio.bus_get_sync(Gio.BusType.SESSION)
    def gaming():
        try: return bus.call_sync("com.feralinteractive.GameMode", "/com/feralinteractive/GameMode", "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", ("com.feralinteractive.GameMode", "ClientCount")), None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()[0] > 0
        except GLib.Error: return False      # gamemode is not running
    def battery(): return any((d / "type").read_text().strip() == "Mains" and (d / "online").read_text().strip() == "0" for d in Path("/sys/class/power_supply").glob("*") if (d / "online").exists())
    def check(*_):
        im = load().get("images", {}); want = {} if not shutil.which("mpvpaper") or gaming() or battery() else {o: p for o, p in im.items() if o in outputs() and Path(p).suffix.lower() in VIDEO and Path(p).is_file()}
        for o, (p, proc) in list(procs_.items()):
            if want.get(o) != p or proc.poll() is not None: proc.terminate(); proc.wait(); del procs_[o]
        for o, p in want.items():
            if o not in procs_: procs_[o] = (p, subprocess.Popen(["mpvpaper", "-p", "-o", "no-audio loop hwdec=auto-safe panscan=1.0 no-config", o, p], stdout=subprocess.DEVNULL))
        return True
    def bye(): [x.terminate() for _, x in procs_.values()]; loop.quit()
    mon = Gio.File.new_for_path(str(STATE)).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None); mon.connect("changed", lambda *_: GLib.timeout_add(300, lambda: check() and False))
    check(); GLib.timeout_add_seconds(5, check); loop = GLib.MainLoop(); GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, bye); loop.run()

# ---------- picker ----------
def picker():
    gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gio, GLib, Gtk
    TW, TH = 256, 144
    def thumb(p):
        CACHE.mkdir(parents=True, exist_ok=True)
        out = CACHE / (hashlib.sha1(f"{p}{p.stat().st_mtime}{TW}".encode()).hexdigest() + ".png")
        if not out.exists():
            p = still(p); _, w, h = GdkPixbuf.Pixbuf.get_file_info(str(p))
            k = max(TW / w, TH / h) if w > 0 and h > 0 else None
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(p), max(TW, math.ceil(w*k)), max(TH, math.ceil(h*k)), False) if k else GdkPixbuf.Pixbuf.new_from_file(str(p))
            x, y = (pb.get_width() - TW) // 2, (pb.get_height() - TH) // 2
            tmp = out.with_name(f".{os.getpid()}-{out.name}")
            pb.new_subpixbuf(max(0, x), max(0, y), min(TW, pb.get_width()), min(TH, pb.get_height())).savev(str(tmp), "png", [], [])
            os.replace(tmp, out)
        return str(out)
    class App(Gtk.Application):
        def __init__(s): super().__init__(application_id="io.github.wallshift"); s.win = None; s.css = None; s.target = None; s.infos, s.pals, s.hover, s.shown = {}, {}, 0, None
        def do_activate(s):
            if s.win: s.quit(); return      # clicking the bar button again closes the picker
            s.style()
            s.win = w = Gtk.ApplicationWindow(application=s, title="Wallpapers", icon_name="preferences-desktop-wallpaper")
            w.set_type_hint(Gdk.WindowTypeHint.DIALOG)
            w.set_size_request(920, 640); w.set_resizable(False)   # fixed size keeps COSMIC from tiling it
            hb = Gtk.HeaderBar(title="Wallpapers", show_close_button=True); w.set_titlebar(hb)
            b = Gtk.Button(label="Open folder"); b.connect("clicked", lambda *_: Gio.AppInfo.launch_default_for_uri(WALLS.as_uri(), None)); hb.pack_start(b)
            b = Gtk.Button(label="Find more"); b.connect("clicked", lambda *_: (subprocess.Popen([sys.executable, __file__, "find"], start_new_session=True), s.quit())); hb.pack_start(b)
            b = Gtk.Button(label="Surprise me"); b.connect("clicked", lambda *_: walls() and s.choose(random.choice(walls()))); hb.pack_start(b)
            g = Gtk.ComboBoxText(tooltip_text="Which wallpapers to show and to pick from")
            for k, t in [("all", "All wallpapers"), *((m, m.capitalize()) for m in MOODS), *((f, f) for f in folders() if f not in MOODS)]: g.append(k, t)
            g.set_active_id(config().get("group", "all")) or g.set_active(0); g.connect("changed", lambda g: (set_group(g.get_active_id()), s.fill())); hb.pack_start(g)
            b = Gtk.Button(label="Boot animation"); b.connect("clicked", lambda *_: (subprocess.Popen([sys.executable, str(BASE / "boot/boot.py")], start_new_session=True), s.quit())); hb.pack_end(b)
            sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True); col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); w.add(col); col.add(sw); col.add(s.bar()); col.add(s.bar2())
            s.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3, max_children_per_line=3, row_spacing=8, column_spacing=8, margin=14, valign=Gtk.Align.START)
            sw.add(s.flow); s.pool = ThreadPoolExecutor(4)
            w.connect("key-press-event", lambda _, e: e.keyval == Gdk.KEY_Escape and s.quit())
            w.connect("destroy", lambda *_: s.quit())
            s.mon = Gio.File.new_for_path(str(WALLS)).monitor_directory(Gio.FileMonitorFlags.NONE, None); s.pending = 0
            s.mon.connect("changed", s.changed)
            s.fill(); w.show_all(); w.present()
        def style(s, P=None):
            """Color the picker; with P, try another wallpaper's colors on it"""
            if s.css: Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), s.css)
            P = P or {**MOCHA, **(json.loads((BASE / "palette.json").read_text()) if (BASE / "palette.json").exists() else {})}
            css = s.css = Gtk.CssProvider(); css.load_from_data(f"""
              window, scrolledwindow, viewport, flowbox {{ background: #{P['base']}; color: #{P['text']}; }}
              headerbar {{ background: #{P['mantle']}; color: #{P['text']}; border: none; box-shadow: none; }}
              headerbar button, .bar button, .bar combobox button, headerbar combobox button {{ background: #{P['surface0']}; color: #{P['text']}; border: none; border-radius: 10px; box-shadow: none; text-shadow: none; }}
              .bar {{ background: #{P['mantle']}; padding: 8px 14px; }} .bar label {{ color: #{P['subtext0']}; }}
              menu, menuitem, .menu {{ background: #{P['surface0']}; color: #{P['text']}; }} menuitem:hover {{ background: #{P['mauve']}; color: #{P['crust']}; }}
              headerbar button:hover, .bar button:hover {{ background: #{P['mauve']}; color: #{P['crust']}; }}
              .bar button.swatch {{ border: 3px solid transparent; border-radius: 13px; padding: 0; min-height: 20px; }} .bar button.swatch.on {{ border-color: #{P['text']}; }}
              .bar switch {{ background: #{P['surface1']}; border: none; }} .bar switch:checked {{ background: #{P['mauve']}; }} .bar switch slider {{ background: #{P['text']}; border: none; }}
              button.wall {{ background: #{P['mantle']}; border: 3px solid transparent; border-radius: 14px; padding: 5px; box-shadow: none; color: #{P['subtext0']}; }}
              button.wall:hover, button.wall:focus {{ background: #{P['surface0']}; border-color: #{P['overlay0']}; color: #{P['text']}; }}
              button.current {{ border-color: #{P['mauve']}; }}""".encode())
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
        def preview(s, p=None):
            if s.hover: GLib.source_remove(s.hover)
            def go():
                s.hover = 0
                if p != s.shown: s.shown = p; s.style(s.pals.get(p))
                return False
            s.hover = GLib.timeout_add(150, go)
        def strip(s, p, im):
            """The theme this wallpaper would give, as a row of colors"""
            k = (str(p), p.stat().st_mtime); i = s.infos.get(k) or analyse(p); s.infos[k] = i; c = config()
            P = palette(p, c["mode"] == "light" or (c["mode"] == "auto" and i["bright"] > BRIGHT), choice(str(p.resolve()), i))
            keys = ("base", "surface1", "text", "mauve", "blue", "green", "yellow", "red"); w = TW // len(keys)
            pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, TW, 10)
            for n, key in enumerate(keys): pb.new_subpixbuf(n * w, 0, w, 10).fill(int(P[key] + "ff", 16))
            def show(): s.pals[p] = P; im.set_from_pixbuf(pb); return False
            GLib.idle_add(show)
        def bar(s):
            c = config(); outs = outputs(); bar = Gtk.Box(spacing=8); bar.get_style_context().add_class("bar")
            def combo(label, items, active, cb):
                bar.add(Gtk.Label(label=label)); w = Gtk.ComboBoxText()
                for k, t in items: w.append(k, t)
                w.set_active_id(active); w.connect("changed", lambda w: cb(w.get_active_id())); bar.add(w)
            names = [(o, f"{o} ({m})") for o, m in outs.items()]
            if len(outs) > 1:
                pass
            def target(v):
                if v == "desktop": s.command("login", "desktop"); GLib.timeout_add(600, s.refill)
                s.target = None if v in ("all", "desktop") else v
            combo("Apply to", [("all", "Desktop")] + (names if len(outs) > 1 else []) + [("login", "Login screen"), ("desktop", "Login screen: same as desktop")], "all", target)
            if len(outs) > 1:
                combo("   Colors from", names, c["lead"], lambda v: s.command("lead", v))
            combo("   Theme", [("auto", "Auto"), ("dark", "Dark"), ("light", "Light")], c["mode"], lambda v: s.command("mode", v))
            return bar
        def bar2(s):
            b = Gtk.Box(spacing=8); b.get_style_context().add_class("bar"); b.add(Gtk.Label(label="Accent"))
            s.sw = Gtk.Box(spacing=8); b.add(s.sw); s.swatches()
            s.sc = Gtk.ComboBoxText(tooltip_text="Keep these colors, or use saved ones with any wallpaper"); b.add(Gtk.Label(label="   Colors")); b.add(s.sc); s.schemes(); s.sc.connect("changed", s.scheme)
            t = Gtk.Switch(active=bool(config().get("daily")), valign=Gtk.Align.CENTER); t.connect("notify::active", lambda w, _: s.command("daily", "on" if w.get_active() else "off"))
            b.pack_end(t, False, False, 0); b.pack_end(Gtk.Label(label="Bright wallpapers by day, dark ones at night"), False, False, 0)
            return b
        def schemes(s):
            s.busy = True; c = config(); s.sc.remove_all(); s.sc.append("off", "From the wallpaper"); [s.sc.append("use " + n, n) for n in c.get("schemes", {})]
            s.sc.append("save", "Save these colors"); scheme(c) and s.sc.append("delete", "Delete these saved colors"); s.sc.set_active_id("use " + c["scheme"] if scheme(c) else "off"); s.busy = False
        def scheme(s, w):
            v = w.get_active_id()
            if s.busy or not v: return
            c = config(); img = load().get("images", {}).get(c["lead"]) or "Colors"
            if v == "save":
                n = base = Path(img).stem[:30]; k = 2
                while n in c.get("schemes", {}): n = f"{base} {k}"; k += 1
                s.command("scheme", "save", n)
            elif v == "delete": s.command("scheme", "delete", c["scheme"])
            else: s.command("scheme", *v.split(" ", 1))
        def swatches(s):
            for c in s.sw.get_children(): s.sw.remove(c)
            c = config(); img = load().get("images", {}).get(c["lead"])
            try: i = analyse(img)
            except Exception: return
            cur = c.get("accents", {}).get(img, i["acc"])
            for n, h in enumerate(i["hues"], 1):
                b = Gtk.Button(tooltip_text="Automatic" if n == 1 else (f"Color {n} from this wallpaper" if n <= i["found"] else "Matching color")); b.set_size_request(44, 26); st = b.get_style_context(); st.add_class("swatch")
                if h == cur: st.add_class("on")
                p = Gtk.CssProvider(); p.load_from_data(f"button.swatch {{ background: #{to_hex(.79, .125 * i['k'], h)}; }}".encode()); st.add_provider(p, 900)
                b.connect("clicked", lambda _, n=n: s.command("accent", str(n))); s.sw.add(b)
            s.sw.show_all()
        def command(s, *a):
            p = subprocess.Popen([sys.executable, __file__, *a], start_new_session=True)
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT, p.pid, lambda *_: (s.style(), s.swatches(), a[0] == "scheme" and s.schemes(), a[0] in ("mode", "accent", "scheme") and s.fill()))
        def changed(s, *_):
            if s.pending: GLib.source_remove(s.pending)
            s.pending = GLib.timeout_add(400, s.refill)
        def refill(s): s.pending = 0; s.fill(); return False
        def fill(s):
            for c in s.flow.get_children(): s.flow.remove(c)
            cur, items = load().get("images", {}), walls()
            if not items: s.flow.add(Gtk.Label(label="No wallpapers yet. Use “Open folder” and drop some images in."))
            for p in items:
                im = Gtk.Image(); im.set_size_request(TW, TH)
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5); box.add(im); pal = Gtk.Image(); pal.set_size_request(TW, 10); box.add(pal)
                on = [o for o, i in cur.items() if i == str(p.resolve())]
                login = "  ·  login" if str(p.resolve()) == config().get("login") else ""
                box.add(Gtk.Label(label=("▶  " if p.suffix.lower() in VIDEO else "") + p.stem + (f"  ·  {on[0]}" if on and len(on) < len(cur) else "") + login, ellipsize=3, max_width_chars=26))
                b = Gtk.Button(tooltip_text=p.name); b.add(box); b.get_style_context().add_class("wall")
                if on: b.get_style_context().add_class("current")
                b.connect("clicked", lambda _, p=p: s.choose(p)); s.flow.add(b)
                b.connect("enter-notify-event", lambda _, e, p=p: s.preview(p) and False); b.connect("leave-notify-event", lambda *_: s.preview() and False)
                def job(p=p, im=im, pal=pal):
                    try: f = thumb(p); GLib.idle_add(lambda: im.set_from_file(f) and False)
                    except Exception: GLib.idle_add(lambda: im.set_from_icon_name("image-missing", 6) and False); return
                    s.strip(p, pal)
                s.pool.submit(job)
            s.flow.show_all()
        def choose(s, p):
            subprocess.Popen([sys.executable, __file__, *(["login", str(p)] if s.target == "login" else ["set", str(p), *([s.target] if s.target else [])])], start_new_session=True); s.quit()
    App().run([])

# ---------- finder ----------
def find():
    """Search wallhaven.cc (safe-for-work only, at least as large as the biggest monitor); clicking a picture saves it in the wallpaper folder"""
    import urllib.parse, urllib.request
    gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gio, GLib, Gtk
    P = {**MOCHA, **(json.loads((BASE / "palette.json").read_text()) if (BASE / "palette.json").exists() else {})}; pool = ThreadPoolExecutor(5); st = {"run": 0, "page": 1, "last": 1}
    size = max((tuple(map(int, re.findall(r"\d+", m)[:2])) for m in outputs().values()), key=math.prod, default=(1920, 1080))
    def get(u, n=60_000_000): return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "wallshift"}), timeout=40).read(n)
    def start(app):
        if app.get_windows(): app.get_windows()[0].present(); return
        css = Gtk.CssProvider(); css.load_from_data(f"""window, scrolledwindow, viewport, flowbox {{ background: #{P['base']}; color: #{P['text']}; }} headerbar, .bar {{ background: #{P['mantle']}; color: #{P['text']}; border: none; }} entry {{ background: #{P['surface0']}; color: #{P['text']}; border: none; border-radius: 10px; box-shadow: none; }}
          button {{ background: #{P['surface0']}; color: #{P['text']}; border: 3px solid transparent; border-radius: 12px; box-shadow: none; text-shadow: none; }} button:hover, button:focus {{ border-color: #{P['mauve']}; }}""".encode()); Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
        w = Gtk.ApplicationWindow(application=app, title="Find wallpapers", icon_name="preferences-desktop-wallpaper"); w.set_type_hint(Gdk.WindowTypeHint.DIALOG); w.set_size_request(960, 700); w.set_resizable(False); w.connect("key-press-event", lambda _, e: e.keyval == Gdk.KEY_Escape and (w.close() or True))
        hb = Gtk.HeaderBar(title="Find wallpapers", show_close_button=True); w.set_titlebar(hb); q = Gtk.SearchEntry(placeholder_text="Mountains, space, anime city…", width_chars=34); hb.set_custom_title(q); col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); w.add(col)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True); col.add(sw); fl = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3, max_children_per_line=3, row_spacing=8, column_spacing=8, margin=14, valign=Gtk.Align.START); sw.add(fl)
        bar = Gtk.Box(spacing=10); bar.get_style_context().add_class("bar"); bar.set_border_width(8); msg = Gtk.Label(label="", xalign=0); bar.pack_start(msg, True, True, 6); more = Gtk.Button(label="More"); bar.add(more); col.add(bar)
        def card(d, run):
            im = Gtk.Image(); im.set_size_request(270, 152); pal = Gtk.Image(); b = Gtk.Button(tooltip_text=f"{d['resolution']}, {d['file_size'] / 1e6:.1f} MB. Click to save it"); x = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5); x.add(im); x.add(pal); b.add(x); lab = Gtk.Label(label=d["resolution"]); x.add(lab); b.connect("clicked", lambda *_: save(d, b, lab)); fl.add(b); b.show_all()
            def job():
                try:
                    if st["run"] != run: return
                    CACHE.mkdir(parents=True, exist_ok=True); f = CACHE / f"find-{re.sub(r'[^a-z0-9]', '', d['id'])}.jpg"
                    if not f.exists(): f.write_bytes(get(d["thumbs"]["small"], 3_000_000))
                    c = config(); i = analyse(f); R = palette(f, c["mode"] == "light" or (c["mode"] == "auto" and i["bright"] > BRIGHT), i); pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(f), 270, 152, False); row = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 270, 10); keys = ("base", "surface1", "text", "mauve", "blue", "green", "yellow", "red")
                    for n, k in enumerate(keys): row.new_subpixbuf(n * 33, 0, 39 if n == 7 else 33, 10).fill(int(R[k] + "ff", 16))
                    GLib.idle_add(lambda: (im.set_from_pixbuf(pb), pal.set_from_pixbuf(row)) and False)
                except Exception: GLib.idle_add(lambda: im.set_from_icon_name("image-missing", 6) and False)
            pool.submit(job)
        def save(d, b, lab):
            u = d["path"]; f = WALLS / Path(urllib.parse.urlparse(u).path).name
            if f.exists(): subprocess.Popen([sys.executable, __file__, "set", str(f)], start_new_session=True); msg.set_text("Applying it now"); return
            if urllib.parse.urlparse(u).hostname != "w.wallhaven.cc" or f.suffix.lower() not in (".jpg", ".png"): return
            b.set_sensitive(False); lab.set_text("Saving…")
            def job():
                try:
                    t = f.with_name(f".{f.name}.part"); t.write_bytes(get(u)); ok = GdkPixbuf.Pixbuf.get_file_info(str(t))[0] is not None
                    if not ok: t.unlink(); raise ValueError
                    t.replace(f); GLib.idle_add(lambda: (b.set_sensitive(True), lab.set_text("Saved. Click again to use it")) and False)
                except Exception: GLib.idle_add(lambda: (b.set_sensitive(True), lab.set_text("Could not be saved")) and False)
            pool.submit(job)
        def search(page=1):
            t = q.get_text().strip(); st["run"] += 1; run = st["run"]; msg.set_text("Searching…"); more.set_sensitive(False); page == 1 and [c.destroy() for c in fl.get_children()]
            def job():
                try: r = json.loads(get("https://wallhaven.cc/api/v1/search?" + urllib.parse.urlencode({"q": t, "categories": "110", "purity": "100", "atleast": "%dx%d" % size, "ratios": "landscape", "sorting": "relevance" if t else "toplist", "page": page})))
                except Exception: GLib.idle_add(lambda: msg.set_text("wallhaven.cc did not answer. Try again in a minute.") and False); return
                def show():
                    if st["run"] != run: return False
                    l = [d for d in r["data"] if d["purity"] == "sfw"]; st.update(page=page, last=r["meta"]["last_page"]); [card(d, run) for d in l]; msg.set_text("Click a picture to save it. Pictures from wallhaven.cc" if l or page > 1 else "Nothing found"); more.set_sensitive(page < st["last"]); return False
                GLib.idle_add(show)
            threading.Thread(target=job, daemon=True).start()
        q.connect("activate", lambda *_: search()); more.connect("clicked", lambda *_: search(st["page"] + 1)); w.show_all(); q.grab_focus(); search()
    app = Gtk.Application(application_id=os.environ.get("WALLSHIFT_FIND_ID", "io.github.wallshift.Find")); app.connect("activate", start); app.run([])

def main():
    a = sys.argv[1:]; WALLS.mkdir(parents=True, exist_ok=True)
    if not a: return picker()
    if a[0] == "set" and len(a) in (2, 3): ok = set_wall(*a[1:])
    elif a[0] == "mode" and a[1:] and a[1] in ("auto", "dark", "light"): ok = set_config(mode=a[1])
    elif a[0] == "lead" and a[1:] and a[1] in outputs(): ok = set_config(lead=a[1])
    elif a[0] == "accent" and len(a) == 2: ok = set_accent(a[1])
    elif a[0] == "daily" and (len(a) == 1 or a[1] in ("on", "off")): ok = daily(*a[1:2])
    elif a[0] == "group" and len(a) == 2 and a[1] in ("all", *MOODS, *folders()): ok = set_group(a[1])
    elif a[0] == "scheme" and (a[1:] in (["off"], ["list"]) or len(a) == 3 and a[1] in ("save", "use", "delete")):
        if a[1] == "list": c = config(); print("\n".join(("* " if n == c.get("scheme") else "  ") + n for n in c.get("schemes", {})) or "No saved colors yet"); ok = True
        else: ok = set_scheme(*a[1:])
    elif a[0] == "login" and len(a) == 2: ok = set_login(a[1])
    elif a[0] == "session" and len(a) == 2: ok = session(a[1])
    elif a[0] == "boot": os.execv(sys.executable, [sys.executable, str(BASE / "boot/boot.py")])
    elif a[0] == "apply":
        with locked(): ok = retheme(fresh(), force=True)
    elif a[0] == "play": return play()
    elif a[0] == "find": return find()
    elif a[0] == "_fade": return fade(json.loads(a[1]))
    elif a[0] == "slack": print(slack(json.loads((BASE / "palette.json").read_text()))); ok = True
    elif a[0] in ("next", "random"):
        w = walls(); cur = load().get("images", {}).get(config()["lead"]); names = [str(p.resolve()) for p in w]
        if not w: sys.exit(f"No wallpapers in {WALLS}")
        ok = set_wall(w[(names.index(cur) + 1) % len(w) if cur in names else 0] if a[0] == "next" else random.choice([p for p in w if str(p.resolve()) != cur] or w))
    elif a[0] == "sync": ok = sync()
    elif a[0] == "palette" and len(a) == 2:
        i = analyse(a[1]); P = palette(a[1], i["bright"] > BRIGHT, i); print("nearest:", nearest(P), "brightness: %.2f" % i["bright"])
        for k, v in P.items(): print(f"\x1b[48;2;{int(v[:2],16)};{int(v[2:4],16)};{int(v[4:],16)}m    \x1b[0m #{v} {k}")
        ok = True
    else: sys.exit(__doc__)
    sys.exit(0 if ok else 1)
if __name__ == "__main__": main()
