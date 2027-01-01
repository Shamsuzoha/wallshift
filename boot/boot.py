#!/usr/bin/python3
"""Boot animation chooser. Built-in designs are drawn in the current wallpaper's colors;
GIFs in ~/Pictures/Boot animations are offered too. Plymouth always plays one loop in 2 seconds."""
import io, json, math, os, shutil, subprocess, sys
from pathlib import Path
import cairo, gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

H = Path.home(); HERE = H / ".local/share/wallshift/boot"; GIFS = H / "Pictures/Boot animations"
OUT = H / ".cache/wallshift/boot"; N, LOOP, SZ, TAU = 60, 2.0, 160, 2 * math.pi
sys.path.insert(0, str(HERE.parent)); sys.dont_write_bytecode = True
import wallshift as ws

def colors():
    """Boot is always dark: use the dark palette of the wallpaper that currently sets the colors."""
    try: return ws.palette(ws.load()["applied"][0], False)
    except Exception: return dict(ws.MOCHA)
def rgb(h): return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
def mix(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))

# every design draws frame time t in [0,1) and must join up again at t=1
def moon(c, t, A, B, W):
    for s in range(150):
        u = s / 150; a = TAU * (t - u * .75); c.set_source_rgba(*mix(A, B, u), (1 - u) ** 1.6)
        c.arc(80 + 52 * math.cos(a), 80 + 52 * math.sin(a), 1.4 + 3 * (1 - u), 0, TAU); c.fill()
    m = .8 + .2 * math.sin(TAU * t)
    g = cairo.RadialGradient(80, 80, 8, 80, 80, 40); g.add_color_stop_rgba(0, *W, .28 * m); g.add_color_stop_rgba(1, *W, 0); c.set_source(g); c.paint()
    c.push_group(); c.set_source_rgba(*W, .85 + .15 * m); c.arc(80, 80, 20, 0, TAU); c.fill()
    c.set_operator(cairo.OPERATOR_CLEAR); c.arc(91, 73, 19, 0, TAU); c.fill(); c.pop_group_to_source(); c.paint()
def orbit(c, t, A, B, W):
    g = cairo.RadialGradient(80, 80, 2, 80, 80, 26); g.add_color_stop_rgba(0, *W, .6); g.add_color_stop_rgba(1, *A, 0); c.set_source(g); c.paint()
    c.set_source_rgb(*W); c.arc(80, 80, 9, 0, TAU); c.fill()
    for r, turns, size, col, ph in ((26, 3, 3.6, B, 0), (44, 2, 5, A, .35), (64, 1, 4.2, mix(A, W, .5), .7)):
        c.set_line_width(1); c.set_source_rgba(*W, .14); c.arc(80, 80, r, 0, TAU); c.stroke()
        for s in range(24):
            a = TAU * (t * turns + ph) - s * .045; k = 1 - s / 24
            c.set_source_rgba(*col, k ** 2); c.arc(80 + r * math.cos(a), 80 + r * math.sin(a), size * (.45 + .55 * k), 0, TAU); c.fill()
def equalizer(c, t, A, B, W):
    for i in range(7):
        h = 16 + 30 * (1 + math.sin(TAU * (t + i * .17)) * .6 + math.sin(TAU * (2 * t + i * .29)) * .4) * (1 - abs(i - 3) * .13)
        c.set_source_rgb(*mix(A, B, i / 6)); x = 32 + i * 16; c.set_line_width(8); c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.move_to(x, 80 - h / 2); c.line_to(x, 80 + h / 2); c.stroke()
def ridges(c, t, A, B, W):
    P = [(8, 112), (34, 78), (46, 90), (76, 44), (98, 76), (110, 64), (152, 112)]
    c.set_source_rgba(*W, .9); c.arc(118, 40, 9, 0, TAU); c.fill()
    c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(*P[0]); [c.line_to(*p) for p in P[1:]]; c.close_path(); c.set_source_rgba(*A, .10); c.fill()
    c.move_to(*P[0]); [c.line_to(*p) for p in P[1:]]; c.set_source_rgba(*A, .28); c.set_line_width(3); c.stroke()
    seg = [(p, q, math.dist(p, q)) for p, q in zip(P, P[1:])]; total = sum(s[2] for s in seg)
    def at(d):
        for p, q, l in seg:
            if d <= l: return p[0] + (q[0] - p[0]) * d / l, p[1] + (q[1] - p[1]) * d / l
            d -= l
        return P[-1]
    for s in range(110):
        d = t * (total + 110) - s
        if 0 <= d <= total: c.set_source_rgba(*mix(W, A, min(1, s / 40)), (1 - s / 110) ** 1.5); c.arc(*at(d), 2.6, 0, TAU); c.fill()
def ripple(c, t, A, B, W):
    for i in range(3):
        u = (t + i / 3) % 1; c.set_source_rgba(*mix(A, B, u), (1 - u) ** 1.4 * min(1, u * 8)); c.set_line_width(4.5 * (1 - u) + .8); c.arc(80, 80, 10 + 62 * u, 0, TAU); c.stroke()
    c.set_source_rgb(*W); c.arc(80, 80, 7 + 1.5 * math.sin(TAU * t * 3), 0, TAU); c.fill()
def dots(c, t, A, B, W):
    for i in range(5):
        u = max(0, math.sin(TAU * (t - i * .09))) ** 2; c.set_source_rgba(*mix(A, B, i / 4), .35 + .65 * u); c.arc(36 + i * 22, 80 - 16 * u, 5.5 + 1.5 * u, 0, TAU); c.fill()
DESIGNS = {"Moon": moon, "Orbit": orbit, "Equalizer": equalizer, "Ridges": ridges, "Ripple": ripple, "Dots": dots}

def draw(name, i, P):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, SZ, SZ); DESIGNS[name](cairo.Context(s), i / N, rgb(P["mauve"]), rgb(P["blue"]), rgb(P["rosewater"])); return s
def pixbuf(surface):
    b = io.BytesIO(); surface.write_to_png(b); l = GdkPixbuf.PixbufLoader(); l.write(b.getvalue()); l.close(); return l.get_pixbuf()
def gif_frames(path, box=480):
    """Resample a GIF to 2 s. Short loops repeat to keep their speed; longer ones play faster. Returns (pixbufs, seconds)."""
    an = GdkPixbuf.PixbufAnimation.new_from_file(str(path))
    if an.is_static_image(): return [an.get_static_image()], 0
    tv = GLib.TimeVal(); tv.tv_sec = 1000; tv.tv_usec = 0; it = an.get_iter(tv); fr, now = [], 0
    while now < 20000 and len(fr) < 600:
        d = it.get_delay_time()
        if d < 0: fr.append((it.get_pixbuf().copy(), 100)); now += 100; break
        d = max(d, 20); pb = it.get_pixbuf().copy()
        if len(fr) > 1 and pb.get_pixels() == fr[0][0].get_pixels(): break   # back at the start
        fr.append((pb, d)); now += d; tv.tv_sec, tv.tv_usec = 1000 + now // 1000, now % 1000 * 1000; it.advance(tv)
    secs = now / 1000; reps = max(1, round(LOOP / secs)); out = []
    w, h = fr[0][0].get_width(), fr[0][0].get_height(); k = min(1, box / max(w, h))
    scaled = [f[0].scale_simple(max(1, int(w * k)), max(1, int(h * k)), GdkPixbuf.InterpType.BILINEAR) if k < 1 else f[0] for f in fr]
    for i in range(N):
        ms = (i / N * reps % 1) * now; j = 0
        while j < len(fr) - 1 and ms >= fr[j][1]: ms -= fr[j][1]; j += 1
        out.append(scaled[j])
    return out, secs
def build(name, gif=None):
    """Write a complete plymouth theme to OUT, ready for install.sh"""
    P = colors(); shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir(parents=True)
    fr = gif_frames(gif)[0] if gif else [draw(name, i, P) for i in range(N)]
    for i, f in enumerate(fr, 1):
        for kind in ("throbber", "animation"):
            p = str(OUT / f"{kind}-{i:04d}.png"); f.savev(p, "png", [], []) if gif else f.write_to_png(p)
    for f in ("bullet.png", "capslock.png", "entry.png", "lock.png"): shutil.copy(f"/usr/share/plymouth/themes/spinner/{f}", OUT)
    t = (HERE / "wallshift/wallshift.plymouth").read_text().replace("0x11111b", "0x" + P["crust"]).replace("0x313244", "0x" + P["surface0"]).replace("0xcba6f7", "0x" + P["mauve"])
    (OUT / "wallshift.plymouth").write_text(t); (OUT / "NAME").write_text(name); return OUT
def current():
    if "wallshift" not in os.path.realpath("/usr/share/plymouth/themes/default.plymouth"): return "Pop!_OS default"
    try: return Path("/usr/share/plymouth/themes/wallshift/NAME").read_text()
    except OSError: return "Moon"

class App(Gtk.Application):
    def __init__(s): super().__init__(application_id="io.github.wallshift.Boot"); s.win = None; s.busy = False; s.gif = {}; s.cache = {}
    def do_activate(s):
        if s.win: s.win.present(); return
        GIFS.mkdir(parents=True, exist_ok=True); P = s.P = colors(); css = Gtk.CssProvider()
        css.load_from_data(f"""window, window.background, .body, scrolledwindow, viewport, flowbox {{ background: #{P['base']}; color: #{P['text']}; }}
          headerbar {{ background: #{P['mantle']}; color: #{P['text']}; border: none; box-shadow: none; }}
          headerbar button {{ background: #{P['surface0']}; color: #{P['text']}; border: none; border-radius: 10px; box-shadow: none; text-shadow: none; }}
          flowbox {{ padding: 14px; }} button.wall {{ background: #{P['crust']}; border: 3px solid transparent; border-radius: 14px; padding: 8px; box-shadow: none; color: #{P['subtext0']}; }}
          button.wall:hover {{ border-color: #{P['overlay0']}; color: #{P['text']}; }} button.current {{ border-color: #{P['mauve']}; }}
          .status {{ background: #{P['mantle']}; color: #{P['subtext0']}; padding: 10px; }}""".encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, 800)
        w = s.win = Gtk.ApplicationWindow(application=s); w.set_type_hint(Gdk.WindowTypeHint.DIALOG); w.set_size_request(760, 640); w.set_resizable(False)
        hb = Gtk.HeaderBar(title="Boot animation", show_close_button=True); w.set_titlebar(hb)
        b = Gtk.Button(label="Add your own GIFs"); b.connect("clicked", lambda *_: Gio.AppInfo.launch_default_for_uri(GIFS.as_uri(), None)); hb.pack_start(b)
        b = Gtk.Button(label="Pop!_OS default"); b.connect("clicked", lambda *_: s.install(None)); hb.pack_start(b)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); col.get_style_context().add_class("body"); w.add(col); sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True); col.add(sw)
        s.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3, max_children_per_line=3, row_spacing=10, column_spacing=10, valign=Gtk.Align.START); sw.add(s.flow)
        s.status = Gtk.Label(label=f"Now: {current()}.  Click one to use it. You'll be asked for your password.", xalign=0); s.status.get_style_context().add_class("status"); col.add(s.status)
        s.mon = Gio.File.new_for_path(str(GIFS)).monitor_directory(Gio.FileMonitorFlags.NONE, None); s.pending = 0
        def ch(*_):
            if s.pending: GLib.source_remove(s.pending)
            s.pending = GLib.timeout_add(500, s.fill)
        s.mon.connect("changed", ch); s.start = GLib.get_monotonic_time(); s.areas = []; s.fill(); GLib.timeout_add(33, s.tick)
        w.connect("key-press-event", lambda _, e: e.keyval == Gdk.KEY_Escape and s.quit()); w.show_all()
    def tick(s):
        for a, fr in s.areas: a.set_from_pixbuf(fr[s.frame() % len(fr)])
        return True
    def preview(s, name):
        if name not in s.cache: s.cache[name] = [pixbuf(draw(name, i, s.P)) for i in range(N)]
        return s.cache[name]
    def frame(s): return int((GLib.get_monotonic_time() - s.start) / 1e6 % LOOP / LOOP * N)
    def fill(s):
        s.pending = 0; s.areas = []; [s.flow.remove(c) for c in s.flow.get_children()]; now = current()
        items = [(n, None, "") for n in DESIGNS]
        for g in sorted(GIFS.glob("*.[gG][iI][fF]")):
            try: fr, secs = gif_frames(g, 170); items.append((g.stem, g, "" if secs <= 2.3 else f" ({secs / 2:.1f}x speed)")); s.gif[g] = fr
            except Exception as e: print("skipped", g.name, e, file=sys.stderr)
        for name, gif, note in items:
            a = Gtk.Image(); a.set_size_request(200, 176); s.areas.append((a, s.gif[gif] if gif else s.preview(name)))
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4); box.add(a); box.add(Gtk.Label(label=name + note, ellipsize=3, max_width_chars=24))
            b = Gtk.Button(); b.add(box); b.get_style_context().add_class("wall"); name == now and b.get_style_context().add_class("current")
            b.connect("clicked", lambda _, n=name, g=gif: s.install(n, g)); s.flow.add(b)
        s.flow.show_all(); return False
    def install(s, name, gif=None):
        if s.busy: return
        s.busy = True; s.status.set_text("Installing. After your password this can take a minute or two; please don't shut down…")
        try: arg = "--undo" if name is None else str(build(name, gif))
        except Exception as e: s.busy = False; s.status.set_text(f"Couldn't use that one: {e}"); return
        p = Gio.Subprocess.new(["pkexec", "bash", str(HERE / "install.sh"), arg], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE); s.hold()
        def done(p, r):
            _, out, _ = p.communicate_utf8_finish(r); s.busy = False; s.release(); ok = p.get_successful()
            s.status.set_text(f"Done. You'll see “{name or 'Pop!_OS default'}” the next time you start your PC." if ok else "Cancelled; nothing was changed." if p.get_if_exited() and p.get_exit_status() in (126, 127) else "Something went wrong: " + (out or "").strip()[-160:]); s.fill()
        p.communicate_utf8_async(None, None, done)
if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]: print(build(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
    else: App().run([])
