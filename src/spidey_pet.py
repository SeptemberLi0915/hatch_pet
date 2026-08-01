import tkinter as tk
import math
import time
import random
from pathlib import Path
try:
    from PIL import Image, ImageTk
except Exception:
    Image = None

WIDTH = 220
HEIGHT = 260


class SpideyPet:
    def __init__(self, root):
        self.root = root
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.trans_color = "#ff00ff"
        try:
            self.root.attributes("-transparentcolor", self.trans_color)
        except Exception:
            pass
        # Force 1:1 pixel rendering on HiDPI to avoid automatic scaling
        try:
            self.root.tk.call("tk", "scaling", 1.0)
        except Exception:
            pass
        self.root.geometry(f"{WIDTH}x{HEIGHT}+140+100")

        self.canvas = tk.Canvas(
            root, width=WIDTH, height=HEIGHT, bg=self.trans_color, highlightthickness=0
        )
        self.canvas.pack()

        self._offset_x = 0
        self._offset_y = 0
        self.theta = 0.5
        self.omega = 0.0
        self.alpha = 0.0
        self.g = 0.045
        self.length = 90
        self.top = 6
        # Display scale (keep aspect ratio). 0.75 = 75% of original size.
        self.scale = 0.5
        # Extra left padding so the bubble at the left side never clips
        self.left_pad_for_bubble = 320
        # Tap-swing parameters (no continuous drive by default)
        self.damping = 0.997
        self.drive_amp = 0.0
        self.drive_t = 0.0
        self._down_time = 0.0
        self._dragging = False
        self._bubble_items = []
        self.last_end = (0, 0)
        # Tap (click) swing state: small-angle damped cosine for about 2 cycles
        self.tap_active = False
        self.tap_t = 0.0
        self.tap_base_amp = 0.35  # radians (~20 degrees)
        self.tap_freq = 2.2       # Hz
        self.tap_damp = 3.2       # per second
        self.tap_sign = 1.0
        self._last_ts = time.time()
        self._single_click_after_id = None
        self._dbl_fired = False
        self._suppress_single_until = 0.0
        self.double_click_ms = 450
        # Auto swing scheduler (no click needed)
        self.auto_period = 30.0      # seconds between auto swings
        self.auto_amp = 0.5          # radians (~28.6°)
        self.auto_freq = 1.6         # Hz
        self.auto_damp = 0.9         # per second
        self.auto_duration = 5.0     # seconds of auto swing
        self.auto_active = False
        self.auto_t = 0.0
        self.auto_sign = 1.0
        self.auto_next_ts = time.time() + self.auto_period
        # Alternating auto modes: 'swing' then 'bob' (vertical move)
        self.next_auto_mode = 'swing'
        self.auto_mode = 'swing'
        self.bob_amp = 60.0          # pixels downward at peak
        self.bob_duration = 5.0      # seconds: 2.5s down, 2.5s up
        self.yoffset = 0.0           # current vertical offset applied to end_y
        self.dynamic_resize = False   # keep canvas size fixed to avoid artifacts
        self.sprite_pil = None
        self.sprite = self._try_load_sprite()
        self._rot_cache = {}
        # Place the physical pivot a bit ABOVE the feet (top of the sprite if倒立)
        self.pivot_up_px = 24

        # Dynamic sizing based on sprite to avoid cropping
        if self.sprite is not None:
            sw, sh = self.sprite.width(), self.sprite.height()
        else:
            sw, sh = 80, 120
        self.w = max(WIDTH, sw + 40 + self.left_pad_for_bubble)
        # Pre-allocate enough height for vertical bobbing to avoid runtime resize
        self.h = max(HEIGHT, self.top + self.length + sh + int(self.bob_amp) + 160)
        self.canvas.config(width=self.w, height=self.h)
        self.root.geometry(f"{self.w}x{self.h}+140+100")

        self.canvas.bind("<Button-1>", self._start_drag)
        self.canvas.bind("<B1-Motion>", self._do_drag)
        self.canvas.bind("<ButtonRelease-1>", self._end_drag_or_click)
        self.canvas.bind("<Button-3>", self._show_menu)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)

        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="Exit", command=root.destroy)

        self._animate()

    def _start_drag(self, event):
        self._offset_x = event.x
        self._offset_y = event.y
        self._down_time = time.time()
        self._dragging = False

    def _do_drag(self, event):
        self._dragging = True
        x = self.root.winfo_pointerx() - self._offset_x
        y = self.root.winfo_pointery() - self._offset_y
        self.root.geometry(f"+{x}+{y}")

    def _show_menu(self, event):
        self.menu.post(event.x_root, event.y_root)

    def _end_drag_or_click(self, event):
        now = time.time()
        if not self._dragging and (now - self._down_time) < 0.45:
            # If a double-click was just fired, suppress single-click
            if (now < self._suppress_single_until) or self._dbl_fired:
                self._dragging = False
                return
            if self._single_click_after_id:
                self.root.after_cancel(self._single_click_after_id)
            def single_action():
                # Only show task bubble if no double-click occurred during wait
                if (not self._dbl_fired) and (time.time() >= self._suppress_single_until):
                    self._show_task()
                self._single_click_after_id = None
            self._single_click_after_id = self.root.after(self.double_click_ms, single_action)
        self._dragging = False

    def _on_double_click(self, event):
        self._dbl_fired = True
        self._suppress_single_until = time.time() + (self.double_click_ms / 1000.0)
        if self._single_click_after_id:
            self.root.after_cancel(self._single_click_after_id)
            self._single_click_after_id = None
        # Double click: show quote bubble only (no swing)
        self._show_quote()
        try:
            self.root.after(self.double_click_ms, self._clear_double_flag)
        except Exception:
            self._dbl_fired = False
            self._suppress_single_until = 0.0

    def _clear_double_flag(self):
        self._dbl_fired = False
        self._suppress_single_until = 0.0

    def _impulse(self, event):
        cx = self.w // 2 if hasattr(self, 'w') else self.canvas.winfo_width() // 2
        direction = 1.0 if event.x > cx else -1.0
        self.omega += 0.7 * direction

    def _start_tap(self, event):
        cx = self.w // 2 if hasattr(self, 'w') else self.canvas.winfo_width() // 2
        direction = 1.0 if event.x > cx else -1.0
        self.tap_active = True
        self.tap_t = 0.0
        self.tap_sign = direction
        # Initial angle on tap is +-tap_base_amp (cosine at t=0)
        self.theta = self.tap_base_amp * direction

    def _start_auto(self):
        # Alternate mode each period
        self.auto_mode = self.next_auto_mode
        self.next_auto_mode = 'bob' if self.auto_mode == 'swing' else 'swing'
        self.auto_active = True
        self.auto_t = 0.0
        self.auto_sign = 1.0
        self.yoffset = 0.0

    def _show_bubble(self, text: str, duration_ms: int = 4000):
        for it in self._bubble_items:
            self.canvas.delete(it)
        self._bubble_items.clear()
        ex, ey = self.last_end
        # Place bubble to the LEFT and slightly BELOW the sprite end (initial guess)
        right_x = ex - 56
        top_y = ey + 130
        # Choose wrap width so left edge never goes past 8px (right_x is fixed)
        pad_x, pad_y, radius = 10, 8, 10
        max_text_width = max(80, int(right_x - 8 - pad_x))
        wrap_w = min(300, max_text_width)
        text_id = self.canvas.create_text(
            right_x,
            top_y,
            text=text,
            fill="#ffffff",
            font=("Segoe UI", 11, "bold"),
            anchor="ne",
            width=wrap_w,
            justify="left",
        )
        # Compute bubble rect and vertically clamp if needed (no horizontal shift)
        bx0, by0, bx1, by1 = self.canvas.bbox(text_id) or (right_x - 10, top_y, right_x, top_y + 10)
        x0, y0, x1, y1 = bx0 - pad_x, by0 - pad_y, bx1 + pad_x, by1 + pad_y
        dy = 0
        if y0 < 8:
            dy = 8 - y0
        elif y1 > self.h - 8:
            dy = (self.h - 8) - y1
        if dy:
            self.canvas.move(text_id, 0, dy)
            bx0, by0, bx1, by1 = self.canvas.bbox(text_id) or (right_x - 10, top_y, right_x, top_y + 10)
            x0, y0, x1, y1 = bx0 - pad_x, by0 - pad_y, bx1 + pad_x, by1 + pad_y

        # Tail on the RIGHT side pointing to (ex, ey)
        tyc = max(y0 + 10, min(y1 - 10, ey))
        tail = [x1, tyc - 7, x1 + 12, tyc, x1, tyc + 7]
        tail_id = self.canvas.create_polygon(tail, fill="#000000", outline="#000000")

        # Rounded rectangle bubble
        rr_ids = self._rounded_rect(x0, y0, x1, y1, radius, fill="#000000", outline="#333333", width=2)

        # Ensure layering: tail under rounded rect, text on top
        try:
            for rid in rr_ids:
                self.canvas.tag_raise(rid)
            self.canvas.tag_raise(text_id)
        except Exception:
            pass
        self._bubble_items.extend([tail_id] + rr_ids + [text_id])
        self.root.after(duration_ms, self._clear_bubble)

    def _rounded_rect(self, x0, y0, x1, y1, r, fill="#000000", outline="#333333", width=2):
        ids = []
        # center rects
        ids.append(self.canvas.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline=""))
        ids.append(self.canvas.create_rectangle(x0, y0 + r, x1, y1 - r, fill=fill, outline=""))
        # corner circles
        ids.append(self.canvas.create_oval(x0, y0, x0 + 2 * r, y0 + 2 * r, fill=fill, outline=""))
        ids.append(self.canvas.create_oval(x1 - 2 * r, y0, x1, y0 + 2 * r, fill=fill, outline=""))
        ids.append(self.canvas.create_oval(x0, y1 - 2 * r, x0 + 2 * r, y1, fill=fill, outline=""))
        ids.append(self.canvas.create_oval(x1 - 2 * r, y1 - 2 * r, x1, y1, fill=fill, outline=""))
        # outline path (simple rectangle to give edge; rounded illusion kept by fill)
        ids.append(self.canvas.create_rectangle(x0, y0, x1, y1, outline=outline, width=width))
        return ids

    def _clear_bubble(self):
        for it in self._bubble_items:
            self.canvas.delete(it)
        self._bubble_items.clear()

    def _show_task(self):
        text = self._read_next_task()
        self._show_bubble(text, duration_ms=4500)

    def _show_quote(self):
        quotes = self._read_quotes()
        if quotes:
            self._show_bubble(random.choice(quotes), duration_ms=5500)
        else:
            self._show_bubble("友谊和责任。", duration_ms=4500)

    def _read_next_task(self) -> str:
        # Look for memo files in CWD first, then script directory
        candidates = [
            Path.cwd() / "todo.txt",
            Path.cwd() / "memo.txt",
            Path.cwd() / "备忘录.txt",
            Path.cwd() / "next.txt",
            Path(__file__).with_name("todo.txt"),
            Path(__file__).with_name("memo.txt"),
            Path(__file__).with_name("备忘录.txt"),
            Path(__file__).with_name("next.txt"),
        ]
        for p in candidates:
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            s = line.strip()
                            if not s or s.startswith("#"):
                                continue
                            # Skip completed tasks like [x] ...
                            ls = s.lower()
                            if ls.startswith("[x]") or ls.startswith("x "):
                                continue
                            # Drop markers
                            if s.startswith("- [ ]"):
                                s = s[5:].strip()
                            elif s.startswith("- "):
                                s = s[2:].strip()
                            return s
                except Exception:
                    pass
        return "今天要做什么？点两下看语录~"

    def _read_quotes(self):
        paths = [
            Path.cwd() / "quotes.txt",
            Path.cwd() / "spidey_quotes.txt",
            Path(__file__).with_name("quotes.txt"),
            Path(__file__).with_name("spidey_quotes.txt"),
        ]
        for p in paths:
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8", errors="ignore") as f:
                        qs = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith('#')]
                        if qs:
                            return qs
                except Exception:
                    pass
        # Fallback short lines（可被本地文件覆盖）
        return [
            "能力越大，责任越大。",
            "不放弃，就是我的超能力。",
            "每个人心中都有一个英雄。",
        ]

    def _try_load_sprite(self):
        # Prefer already-processed transparent sprite if present
        candidates = [
            Path(__file__).with_name("spidey.png"),
            Path(__file__).with_name("spidey.auto.png"),
            Path(__file__).parent / "assets" / "spidey.png",
            Path(__file__).parent / "assets" / "spidey.auto.png",
            Path.cwd() / "src" / "spidey.png",
            Path.cwd() / "src" / "spidey.auto.png",
            Path.cwd() / "assets" / "spidey.png",
            Path.cwd() / "assets" / "spidey.auto.png",
            Path.cwd() / "spidey.png",
            Path.cwd() / "spidey.auto.png",
        ]

        # 1) Try to load an existing image directly
        for p in candidates:
            try:
                if p.exists():
                    if Image is not None:
                        # Use Pillow path for all formats to avoid libpng console warnings
                        try:
                            im = Image.open(str(p))
                            # If no alpha or fully opaque, generate auto-transparent version first
                            need_auto = (im.mode != "RGBA")
                            if not need_auto and "A" in im.getbands():
                                a_min, a_max = im.getchannel("A").getextrema()
                                need_auto = (a_min == 255)
                            if need_auto and p.suffix.lower() == ".png":
                                out_p = p.with_name("spidey.auto.png")
                                self._extract_transparent_sprite(p, out_p, tol=10)
                                im = Image.open(str(out_p)).convert("RGBA")
                            else:
                                im = im.convert("RGBA")
                            # Scale down if requested
                            if 0 < self.scale < 1.0:
                                nw = max(1, int(im.width * self.scale))
                                nh = max(1, int(im.height * self.scale))
                                im = im.resize((nw, nh), resample=Image.NEAREST)
                            self.sprite_pil = im
                            return ImageTk.PhotoImage(im)
                        except Exception:
                            pass
                    # Fallback to Tk only if Pillow is unavailable or failed
                    return tk.PhotoImage(file=str(p))
            except Exception:
                pass
        # Attempt auto-extraction from a raw screenshot if Pillow is available
        if Image is not None:
            raw_candidates = [
                Path(__file__).with_name("spidey_raw.png"),
                Path(__file__).with_name("spidey_raw.jpg"),
                Path(__file__).parent / "assets" / "spidey_raw.png",
                Path(__file__).parent / "assets" / "spidey_raw.jpg",
                Path.cwd() / "src" / "spidey_raw.png",
                Path.cwd() / "src" / "spidey_raw.jpg",
                Path.cwd() / "assets" / "spidey_raw.png",
                Path.cwd() / "assets" / "spidey_raw.jpg",
                Path.cwd() / "spidey_raw.png",
                Path.cwd() / "spidey_raw.jpg",
            ]
            for rp in raw_candidates:
                if rp.exists():
                    out_path = rp.with_name("spidey.png")
                    try:
                        self._extract_transparent_sprite(rp, out_path)
                        im = Image.open(str(out_path)).convert("RGBA")
                        if 0 < self.scale < 1.0:
                            nw = max(1, int(im.width * self.scale))
                            nh = max(1, int(im.height * self.scale))
                            im = im.resize((nw, nh), resample=Image.NEAREST)
                        self.sprite_pil = im
                        return ImageTk.PhotoImage(im)
                    except Exception:
                        pass
        return None

    def _draw_spidey(self, x, y, scale=1.0, angle=0.0):
        c = self.canvas
        s = scale
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)

        def r(px, py):
            rx = x + (px * cos_a - py * sin_a) * s
            ry = y + (px * sin_a + py * cos_a) * s
            return rx, ry

        red = "#e1493e"
        blue = "#4e6fa8"
        dark = "#2a2a2a"
        white = "#f5f8ff"

        # head
        hx0, hy0 = r(-22, -28)
        hx1, hy1 = r(22, 18)
        c.create_oval(hx0, hy0, hx1, hy1, fill=red, outline=dark, width=3, tags=("scene",))

        # shoulders (blue)
        sx0, sy0 = r(-22, 16)
        sx1, sy1 = r(22, 34)
        c.create_rectangle(sx0, sy0, sx1, sy1, fill=blue, outline=dark, width=3, tags=("scene",))

        # torso
        tx0, ty0 = r(-18, 18)
        tx1, ty1 = r(18, 54)
        c.create_oval(tx0, ty0, tx1, ty1, fill=red, outline=dark, width=3, tags=("scene",))

        # eyes (large white with dark border)
        exl0, eyl0 = r(-16, -10)
        exl1, eyl1 = r(-2, 10)
        exr0, eyr0 = r(2, -10)
        exr1, eyr1 = r(16, 10)
        c.create_oval(exl0, eyl0, exl1, eyl1, fill=white, outline=dark, width=3, tags=("scene",))
        c.create_oval(exr0, eyr0, exr1, eyr1, fill=white, outline=dark, width=3, tags=("scene",))

        # simple webbing hints
        for dy in (-18, -6, 6):
            x0, y0 = r(-18, dy)
            x1, y1 = r(18, dy)
            c.create_line(x0, y0, x1, y1, fill=dark, tags=("scene",))
        for dx in (-12, 0, 12):
            x0, y0 = r(dx, -22)
            x1, y1 = r(dx, 14)
            c.create_line(x0, y0, x1, y1, fill=dark, tags=("scene",))

    def _draw(self):
        # Clear only the animated scene; keep bubbles and UI elements
        self.canvas.delete("scene")
        cx = self.w // 2
        top = self.top

        # Time step
        now = time.time()
        dt = now - self._last_ts if hasattr(self, "_last_ts") else 0.016
        self._last_ts = now
        # Trigger auto swing on schedule (if idle)
        if (not self.tap_active) and (not self.auto_active) and (now >= self.auto_next_ts):
            self._start_auto()

        # Small swing if just clicked; otherwise auto animation on schedule
        if self.tap_active:
            self.tap_t += dt
            amp = self.tap_base_amp
            self.theta = self.tap_sign * amp * math.cos(2 * math.pi * self.tap_freq * self.tap_t)
            # After ~2 cycles, stop swinging
            if self.tap_t >= (2.05 / self.tap_freq):
                self.tap_active = False
                self.theta = 0.0
        elif self.auto_active:
            self.auto_t += dt
            if self.auto_mode == 'swing':
                amp = self.auto_amp
                self.theta = self.auto_sign * amp * math.sin(2 * math.pi * self.auto_freq * self.auto_t)
                self.yoffset = 0.0
                if self.auto_t >= self.auto_duration:
                    self.auto_active = False
                    self.auto_next_ts = now + self.auto_period
                    self.theta = 0.0
            else:  # 'bob' vertical move
                # 0..bob_duration: down then up, using smooth sinus
                T = self.bob_duration
                t = min(self.auto_t, T)
                self.theta = 0.0
                self.yoffset = self.bob_amp * math.sin(math.pi * (t / T))
                if self.auto_t >= self.bob_duration:
                    self.auto_active = False
                    self.auto_next_ts = now + self.auto_period
                    self.yoffset = 0.0
        else:
            # Idle: no motion
            self.theta = 0.0
            self.yoffset = 0.0

        end_x = cx + self.length * math.sin(self.theta)
        end_y = top + self.length * math.cos(self.theta)
        ey = end_y + self.yoffset
        self.last_end = (end_x, ey)
        # Keep canvas size fixed (pre-allocated); skip dynamic resize to avoid artifacts

        # web line removed per request

        # shadow removed

        if self.sprite is not None:
            # Rotate sprite around its top-center so the body visibly tilts with swing
            photo, px, py = self._get_rotated_sprite(self.theta)
            if photo is self.sprite:
                # No rotation available; use original anchored at top-center
                self.canvas.create_image(end_x, ey, image=photo, anchor="n", tags=("scene",))
            else:
                # Draw rotated image with its computed top-left offset so that (end_x,ey) stays as pivot
                self.canvas.create_image(end_x - px, ey - py, image=photo, anchor="nw", tags=("scene",))
        else:
            # Fallback vector drawing
            bx = end_x
            by = ey + 36
            self._draw_spidey(bx, by, scale=1.0, angle=self.theta)

        # Always keep bubble above the animated scene
        if self._bubble_items:
            for it in self._bubble_items:
                try:
                    self.canvas.tag_raise(it)
                except Exception:
                    pass

    def _extract_transparent_sprite(self, raw_path: Path, out_path: Path, tol: int = 36):
        if Image is None:
            raise RuntimeError("Pillow not available for sprite extraction")
        img = Image.open(str(raw_path)).convert("RGBA")
        w, h = img.size
        px = img.load()

        # Collect background seed colors from the image border
        seeds = []
        for x in range(w):
            seeds.append(px[x, 0][:3])
            seeds.append(px[x, h - 1][:3])
        for y in range(h):
            seeds.append(px[0, y][:3])
            seeds.append(px[w - 1, y][:3])

        def is_bg(rgb):
            r, g, b = rgb
            for sr, sg, sb in seeds[:: max(1, len(seeds) // 200)]:  # sample seeds to limit cost
                if abs(r - sr) + abs(g - sg) + abs(b - sb) <= tol * 3:
                    return True
            return False

        # Build a 'colored' mask (not background by color) and a protected ring sized by logical pixel size
        ring = max(7, int(self._estimate_cell_size(img)))
        print(f"ring={ring}")
        colored = [[False] * w for _ in range(h)]
        for y in range(h):
            for x in range(w):
                colored[y][x] = not is_bg(px[x, y][:3])

        protected = [[False] * w for _ in range(h)]
        for y in range(h):
            for x in range(w):
                if colored[y][x]:
                    for dy in range(-ring, ring + 1):
                        yy = y + dy
                        if yy < 0 or yy >= h:
                            continue
                        for dx in range(-ring, ring + 1):
                            xx = x + dx
                            if xx < 0 or xx >= w:
                                continue
                            protected[yy][xx] = True

        # Flood fill from the border to build background mask, but do NOT cross protected ring
        from collections import deque

        mask = Image.new("L", (w, h), 0)
        mpx = mask.load()
        q = deque()
        for x in range(w):
            q.append((x, 0))
            q.append((x, h - 1))
        for y in range(h):
            q.append((0, y))
            q.append((w - 1, y))

        visited = [[False] * w for _ in range(h)]
        while q:
            x, y = q.popleft()
            if x < 0 or y < 0 or x >= w or y >= h:
                continue
            if visited[y][x]:
                continue
            visited[y][x] = True
            if is_bg(px[x, y][:3]) and not protected[y][x]:
                mpx[x, y] = 255
                q.append((x + 1, y))
                q.append((x - 1, y))
                q.append((x, y + 1))
                q.append((x, y - 1))

        # Compose alpha: background -> 0, foreground -> 255
        out = Image.new("RGBA", (w, h))
        for y in range(h):
            for x in range(w):
                r, g, b, _ = px[x, y]
                a = 0 if mpx[x, y] == 255 else 255
                out.putpixel((x, y), (r, g, b, a))

        out.save(str(out_path), "PNG")

    def _estimate_cell_size(self, im: 'Image.Image') -> float:
        # Heuristic: estimate the dominant run-length of color changes along rows/cols
        w, h = im.size
        px = im.load()
        runs = []
        # sample a few middle rows/cols
        for y in [h//4, h//2, (3*h)//4]:
            last = px[0, y][:3]
            run = 1
            for x in range(1, w):
                cur = px[x, y][:3]
                if cur == last:
                    run += 1
                else:
                    runs.append(run)
                    last = cur
                    run = 1
            runs.append(run)
        for x in [w//4, w//2, (3*w)//4]:
            last = px[x, 0][:3]
            run = 1
            for y in range(1, h):
                cur = px[x, y][:3]
                if cur == last:
                    run += 1
                else:
                    runs.append(run)
                    last = cur
                    run = 1
            runs.append(run)
        if not runs:
            return 2.0
        # choose the 40th percentile as typical cell size, clamp to [1,6]
        runs.sort()
        k = runs[max(0, int(len(runs)*0.4)-1)]
        return float(max(1, min(6, k)))

    def _get_rotated_sprite(self, angle_rad):
        # If Pillow not available or no PIL sprite stored, fall back to original (no rotation)
        if Image is None or self.sprite_pil is None:
            return self.sprite, 0, 0
        # If angle is effectively zero but pivot is above feet, we still need offset
        if abs(angle_rad) < 1e-4 and getattr(self, 'pivot_up_px', 0) == 0:
            return self.sprite, 0, 0
        # Cache by degree to avoid creating too many frames and keep performance high
        deg = int(round(math.degrees(angle_rad)))
        if deg in self._rot_cache:
            return self._rot_cache[deg]
        im = self.sprite_pil
        w, h = im.size
        # Pivot at top-center but lifted above the feet by pivot_up_px (can be outside image)
        cx, cy = w / 2.0, -float(getattr(self, 'pivot_up_px', 0))
        # Tk Y-axis goes down; to tilt right for positive theta, rotate image by -theta
        a = -angle_rad
        cos_a = math.cos(a)
        sin_a = math.sin(a)
        def rot_pt(x, y):
            xr = (x - cx) * cos_a - (y - cy) * sin_a
            yr = (x - cx) * sin_a + (y - cy) * cos_a
            return xr, yr
        # Compute new bounding box around rotated corners to align top-left
        pts = [rot_pt(0, 0), rot_pt(w, 0), rot_pt(w, h), rot_pt(0, h)]
        min_x = min(p[0] for p in pts)
        min_y = min(p[1] for p in pts)
        px = -min_x
        py = -min_y
        rim = im.rotate(math.degrees(a), resample=Image.NEAREST, expand=True, center=(cx, cy))
        photo = ImageTk.PhotoImage(rim)
        result = (photo, int(round(px)), int(round(py)))
        self._rot_cache[deg] = result
        return result

    def _animate(self):
        self._draw()
        self.root.after(16, self._animate)


def main():
    root = tk.Tk()
    SpideyPet(root)
    root.mainloop()



if __name__ == "__main__":
    main()
