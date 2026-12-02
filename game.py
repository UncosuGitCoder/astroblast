# -*- coding: utf-8 -*-
"""AstroBlast: minijuego arcade para Windows.

Hecho con Python + Tkinter, sin dependencias externas.
Sobrevive a la lluvia de asteroides todo lo que puedas.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

try:
    import winsound
except Exception:  # pragma: no cover - solo Windows
    winsound = None

APP_NAME = "AstroBlast"
VERSION = "1.0"
WIDTH, HEIGHT = 960, 640
BG = "#050914"

CYAN = "#35d6ff"
CYAN_SOFT = "#8ef0ff"
WHITE = "#eaf8ff"
GOLD = "#ffd166"
RED = "#ff5d73"
DIM = "#607a99"
PANEL = "#081120"

ROCK_PALETTES = (
    ("#415066", "#5d7088"),
    ("#4a4a5e", "#6e6e8a"),
    ("#3f4d5c", "#5c6f82"),
    ("#4d5360", "#6b7a8f"),
)
FIRE_COLORS = ("#ffd166", "#ff8c42", "#ff5d73", "#ffffff")
CYAN_SPARKS = ("#8ef0ff", "#35d6ff", "#ffffff", "#66e0c8")


def _fade(color: str, amount: float) -> str:
    """Mezcla un color con el fondo (0 = fondo, 1 = color original)."""
    amount = max(0.0, min(1.0, amount))
    c = color.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return "#{:02x}{:02x}{:02x}".format(
        int(5 + (r - 5) * amount),
        int(9 + (g - 9) * amount),
        int(20 + (b - 20) * amount),
    )


def _dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _data_file() -> Path:
    """Ruta del archivo de récord/configuración."""
    override = os.environ.get("ASTROBLAST_DATA_DIR")
    if override:
        base = Path(override)
    else:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / APP_NAME if appdata else Path.home() / ".astroblast"
    base.mkdir(parents=True, exist_ok=True)
    return base / "save.json"


def _work_area() -> tuple[int, int, int, int]:
    """Área útil del escritorio (sin la barra de tareas) en Windows."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(
                0x0030, 0, ctypes.byref(rect), 0
            ):
                return (
                    rect.left,
                    rect.top,
                    rect.right - rect.left,
                    rect.bottom - rect.top,
                )
        except Exception:
            pass
    return 0, 0, 0, 0


def resource_path(relative: str) -> str:
    """Ruta de un recurso, también cuando corre empaquetado con PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def log(*args) -> None:
    if sys.stdout is not None:
        print(*args)


def enable_dpi_awareness() -> None:
    """Texto nítido en pantallas con escalado de Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


class AstroBlast:
    MAX_LIVES = 5
    KILLS_PER_LEVEL = 16

    def __init__(self, root: tk.Tk, start_loop: bool = True) -> None:
        self.root = root
        self.root.title(f"{APP_NAME} · Minijuego arcade")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self._center_window()

        self.canvas = tk.Canvas(
            root,
            width=WIDTH,
            height=HEIGHT,
            bg=BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self._apply_icon()

        families = set(tkfont.families(root))

        def pick(*names: str) -> str:
            for name in names:
                if name in families:
                    return name
            return "Segoe UI"

        self.F_TITLE = pick("Bahnschrift", "Segoe UI Black", "Segoe UI")
        self.F_UI = pick("Segoe UI Semibold", "Segoe UI", "Tahoma")
        self.F_BODY = pick("Segoe UI", "Tahoma")
        self.F_NUM = pick("Consolas", "Cascadia Mono", "Courier New")

        self.state = "menu"
        self.time = 0.0
        self.keys: set[str] = set()
        self.mouse_down = False
        self.last_time = time.perf_counter()
        self._after_id = None

        self.banner_text = ""
        self.banner_life = 0.0
        self.banner_max = 1.0
        self.banner_color = CYAN

        self.data: dict = {}
        self.high_score = 0
        self.muted = False
        self._load_data()
        self.run_best_before = self.high_score

        self._reset_world()
        self.stars = self._make_stars()
        self.deco = self._make_deco()
        self._bind_events()

        if start_loop:
            self._after_id = self.root.after(16, self.loop)
            self.root.after(150, self._grab_focus)

    # ------------------------------------------------------------------
    # Ventana, datos y eventos
    # ------------------------------------------------------------------
    def _center_window(self) -> None:
        self.root.update_idletasks()
        left, top, width, height = _work_area()
        if not width or not height:
            left, top = 0, 0
            width = self.root.winfo_screenwidth()
            height = self.root.winfo_screenheight()
        x = left + max(0, (width - WIDTH - 16) // 2)
        y = top + max(0, (height - HEIGHT - 40) // 2)
        self.root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")

    def _apply_icon(self) -> None:
        try:
            icon = resource_path(os.path.join("assets", "astroblast.ico"))
            if os.path.exists(icon):
                self.root.iconbitmap(default=icon)
        except Exception:
            pass

    def _load_data(self) -> None:
        try:
            raw = json.loads(_data_file().read_text(encoding="utf-8"))
            self.high_score = max(0, int(raw.get("high_score", 0) or 0))
            self.muted = bool(raw.get("muted", False))
        except Exception:
            self.high_score = 0
            self.muted = False

    def save_data(self) -> None:
        try:
            payload = {
                "high_score": int(self.high_score),
                "muted": bool(self.muted),
            }
            _data_file().write_text(
                json.dumps(payload, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def _bind_events(self) -> None:
        self.root.bind("<KeyPress>", self._on_key_down)
        self.root.bind("<KeyRelease>", self._on_key_up)
        self.canvas.bind("<ButtonPress-1>", self._on_click)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.root.bind("<FocusOut>", self._on_focus_out)
        self.root.protocol("WM_DELETE_WINDOW", self._quit)

    def _grab_focus(self) -> None:
        try:
            self.root.focus_force()
            self.canvas.focus_set()
        except tk.TclError:
            pass

    def _on_key_down(self, event: tk.Event) -> None:
        key = event.keysym.lower()
        first_press = key not in self.keys
        self.keys.add(key)
        if not first_press:
            return

        if key in ("return", "kp_enter"):
            if self.state in ("menu", "gameover"):
                self.start_game()
            elif self.state == "paused":
                self.toggle_pause()
        elif key == "space":
            if self.state == "menu":
                self.start_game()
        elif key == "p":
            self.toggle_pause()
        elif key == "m":
            self.toggle_mute()
        elif key == "escape":
            self._on_escape()

    def _on_key_up(self, event: tk.Event) -> None:
        self.keys.discard(event.keysym.lower())

    def _on_click(self, event: tk.Event) -> None:
        try:
            self.canvas.focus_set()
        except tk.TclError:
            pass
        if self.state == "menu":
            self.start_game()
        elif self.state == "gameover":
            self.start_game()
        elif self.state == "paused":
            self.toggle_pause()
        elif self.state == "playing":
            self.mouse_down = True

    def _on_release(self, event: tk.Event) -> None:
        self.mouse_down = False

    def _on_focus_out(self, event: tk.Event) -> None:
        self.keys.clear()
        self.mouse_down = False
        if self.state == "playing":
            self.state = "paused"

    def _quit(self) -> None:
        self.save_data()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _on_escape(self) -> None:
        if self.state == "playing":
            self.state = "paused"
            self.keys.clear()
            self.mouse_down = False
        elif self.state in ("paused", "gameover"):
            self.state = "menu"
            self.keys.clear()
            self.mouse_down = False

    def toggle_mute(self) -> None:
        self.muted = not self.muted
        self.save_data()
        if not self.muted:
            self.sound("toggle")

    def sound(self, kind: str) -> None:
        if self.muted or winsound is None:
            return
        tones = {
            "start": 0x40,
            "toggle": 0x40,
            "pickup": 0x40,
            "level": 0x30,
            "record": 0x30,
            "hit": 0x10,
            "gameover": 0x10,
        }
        try:
            winsound.MessageBeep(tones.get(kind, 0x40))
        except Exception:
            pass

    def banner(self, text: str, frames: float = 80.0, color: str = CYAN) -> None:
        self.banner_text = text
        self.banner_life = frames
        self.banner_max = max(1.0, frames)
        self.banner_color = color

    # ------------------------------------------------------------------
    # Bucle principal
    # ------------------------------------------------------------------
    def loop(self) -> None:
        now = time.perf_counter()
        dt = (now - self.last_time) * 60.0
        self.last_time = now
        dt = _clamp(dt, 0.0, 3.0)
        self.time += dt

        if self.state == "playing":
            self.update_game(dt)
            self.update_stars(dt, 2.1)
        elif self.state == "menu":
            self.update_menu(dt)
            self.update_stars(dt, 0.8)
        elif self.state == "gameover":
            self.update_stars(dt, 0.35)

        self.render()
        self._after_id = self.root.after(16, self.loop)

    def step(self, dt: float = 1.0) -> None:
        """Avanza la simulación sin bucle (usado por el autotest)."""
        self.time += dt
        if self.state == "playing":
            self.update_game(dt)
        if self.state in ("playing", "menu"):
            self.update_stars(dt, 1.0)
        self.render()

    def update_stars(self, dt: float, scale: float = 1.0) -> None:
        for star in self.stars:
            star["y"] += star["speed"] * dt * scale
            if star["y"] > HEIGHT + 2:
                star["y"] = -2
                star["x"] = random.uniform(0, WIDTH)
                star["phase"] = random.uniform(0, math.tau)

    def update_menu(self, dt: float) -> None:
        for rock in self.deco:
            rock["x"] += rock["vx"] * dt
            rock["y"] += rock["vy"] * dt
            rock["ang"] += rock["spin"] * dt
            if rock["x"] < -90:
                rock["x"] = WIDTH + 90
            elif rock["x"] > WIDTH + 90:
                rock["x"] = -90
            if rock["y"] < 90:
                rock["y"] = HEIGHT - 100
            elif rock["y"] > HEIGHT - 80:
                rock["y"] = 110

    # ------------------------------------------------------------------
    # Mundo y partida
    # ------------------------------------------------------------------
    def _reset_world(self) -> None:
        self.score = 0
        self.lives = 3
        self.level = 1
        self.kills = 0
        self.player = {"x": WIDTH / 2, "y": HEIGHT - 62, "bank": 0.0}
        self.asteroids: list[dict] = []
        self.bullets: list[dict] = []
        self.particles: list[dict] = []
        self.floaters: list[dict] = []
        self.pickups: list[dict] = []
        self.cooldown = 0.0
        self.spawn_timer = 45.0
        self.invuln = 0.0
        self.shake = 0.0
        self.run_time = 0.0
        self.star_timer = 420.0
        self.banner_text = ""
        self.banner_life = 0.0
        self.mouse_down = False
        self.new_record = False

    def start_game(self) -> None:
        self._reset_world()
        self.run_best_before = self.high_score
        self.state = "playing"
        self.keys.clear()
        self.last_time = time.perf_counter()
        self.banner("¡A LA CARGA!", 90, CYAN_SOFT)
        self.sound("start")

    def toggle_pause(self) -> None:
        if self.state == "playing":
            self.state = "paused"
            self.keys.clear()
            self.mouse_down = False
        elif self.state == "paused":
            self.state = "playing"
            self.last_time = time.perf_counter()

    def _make_stars(self) -> list[dict]:
        stars = []
        colors = ("#cfeaff", "#8fb7d9", "#6de3ff", "#ffe9b5")
        for _ in range(92):
            size = random.choices((1, 2, 3), weights=(50, 38, 12))[0]
            speed = {1: 0.12, 2: 0.35, 3: 0.7}[size] * random.uniform(0.7, 1.6)
            stars.append(
                {
                    "x": random.uniform(0, WIDTH),
                    "y": random.uniform(0, HEIGHT),
                    "speed": speed,
                    "size": size,
                    "color": random.choice(colors),
                    "phase": random.uniform(0, math.tau),
                }
            )
        return stars

    def _make_deco(self) -> list[dict]:
        rocks = []
        layout = ((130, 255, 24), (825, 235, 18), (178, 420, 15), (802, 430, 27))
        for x, y, r in layout:
            count = 9
            verts = [
                (
                    r * random.uniform(0.8, 1.12),
                    math.tau * i / count + random.uniform(-0.18, 0.18),
                )
                for i in range(count)
            ]
            rocks.append(
                {
                    "x": x,
                    "y": y,
                    "r": r,
                    "vx": random.uniform(-0.08, 0.08),
                    "vy": random.uniform(-0.05, 0.05),
                    "ang": random.uniform(0, math.tau),
                    "spin": random.uniform(-0.004, 0.004),
                    "verts": verts,
                    "craters": [],
                    "palette": random.choice(ROCK_PALETTES),
                }
            )
        return rocks

    def _make_asteroid(
        self,
        size: str | None = None,
        x: float | None = None,
        y: float | None = None,
        vx: float | None = None,
        vy: float | None = None,
        r: float | None = None,
    ) -> dict:
        if size is None:
            size = random.choices(("big", "small"), weights=(60, 40))[0]
        big = size == "big"
        if r is None:
            r = random.uniform(21, 32) if big else random.uniform(10, 16)
        if x is None:
            x = random.uniform(r + 24, WIDTH - r - 24)
        if y is None:
            y = -r - 24
        if vx is None:
            vx = random.uniform(-0.9, 0.9) * (1 + self.level * 0.02)
        if vy is None:
            if big:
                vy = random.uniform(1.3, 2.3) + self.level * 0.12
            else:
                vy = random.uniform(1.7, 2.9) + self.level * 0.14
        n = random.randint(8, 10)
        verts = [
            (
                r * random.uniform(0.78, 1.12),
                math.tau * i / n + random.uniform(-0.2, 0.2),
            )
            for i in range(n)
        ]
        craters = []
        if big:
            for _ in range(random.randint(1, 3)):
                craters.append(
                    (
                        random.uniform(-r * 0.45, r * 0.45),
                        random.uniform(-r * 0.35, r * 0.45),
                        random.uniform(2.5, max(3.0, r * 0.22)),
                    )
                )
        return {
            "x": x,
            "y": y,
            "vx": vx,
            "vy": vy,
            "r": r,
            "size": size,
            "ang": random.uniform(0, math.tau),
            "spin": random.uniform(-0.018, 0.018),
            "verts": verts,
            "craters": craters,
            "palette": random.choice(ROCK_PALETTES),
            "dead": False,
        }

    def _make_pickup(
        self, kind: str, x: float | None = None, y: float | None = None
    ) -> dict:
        if x is None:
            x = random.uniform(60, WIDTH - 60)
        if y is None:
            y = -24
        return {
            "kind": kind,
            "x": x,
            "y": y,
            "vy": 1.25 if kind == "star" else 1.6,
            "ang": random.uniform(0, math.tau),
            "spin": 0.028 if kind == "star" else 0.0,
            "dead": False,
        }

    def _explode(
        self,
        x: float,
        y: float,
        radius: float,
        colors=None,
        count: int = 18,
    ) -> None:
        colors = colors or FIRE_COLORS
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(0.8, 4.4) * (0.65 + radius / 40)
            life = random.uniform(14, 32)
            self.particles.append(
                {
                    "x": x,
                    "y": y,
                    "vx": math.cos(angle) * speed,
                    "vy": math.sin(angle) * speed,
                    "life": life,
                    "max": life,
                    "size": random.uniform(1.2, 3.2),
                    "color": random.choice(colors),
                }
            )
        if len(self.particles) > 260:
            del self.particles[: len(self.particles) - 260]

    def _floater(self, x: float, y: float, text: str, color: str) -> None:
        self.floaters.append(
            {
                "x": x,
                "y": y,
                "text": text,
                "color": color,
                "life": 50.0,
                "max": 50.0,
            }
        )

    def _add_score(self, points: int) -> None:
        self.score += points
        if self.score > self.high_score:
            self.high_score = self.score

    def _fire(self) -> None:
        offsets: tuple[float, ...] = (0.0,)
        if self.level >= 6:
            offsets = (-11.0, 0.0, 11.0)
        elif self.level >= 3:
            offsets = (-9.0, 9.0)
        for offset in offsets:
            self.bullets.append(
                {
                    "x": self.player["x"] + offset,
                    "y": self.player["y"] - 24,
                    "speed": 12.0,
                }
            )

    def _collide_bullets(self) -> None:
        survivors = []
        for bullet in self.bullets:
            hit = False
            for rock in self.asteroids:
                if rock.get("dead"):
                    continue
                if (
                    _dist(bullet["x"], bullet["y"], rock["x"], rock["y"])
                    < rock["r"] * 0.85 + 4
                ):
                    self._hit_asteroid(rock)
                    hit = True
                    break
            if not hit:
                survivors.append(bullet)
        self.bullets = survivors
        self.asteroids = [a for a in self.asteroids if not a.get("dead")]

    def _hit_asteroid(self, rock: dict) -> None:
        rock["dead"] = True
        big = rock["size"] == "big"
        self._explode(
            rock["x"],
            rock["y"],
            rock["r"],
            colors=FIRE_COLORS,
            count=16 if big else 10,
        )
        self.shake = max(self.shake, 5.0 if big else 2.5)
        if big:
            self._add_score(20)
            for sign in (-1, 1):
                self.asteroids.append(
                    self._make_asteroid(
                        size="small",
                        x=rock["x"],
                        y=rock["y"],
                        vx=sign * random.uniform(0.9, 1.8),
                        vy=max(1.4, rock["vy"] * 0.9 + 0.4),
                        r=random.uniform(10, 16),
                    )
                )
        else:
            self._add_score(15)
            if self.lives < self.MAX_LIVES and random.random() < 0.05:
                self.pickups.append(
                    self._make_pickup("heart", rock["x"], rock["y"])
                )
        self._register_kill()

    def _register_kill(self) -> None:
        self.kills += 1
        if self.kills % self.KILLS_PER_LEVEL != 0:
            return
        self.level += 1
        text = f"NIVEL {self.level}"
        color = CYAN_SOFT
        if self.level % 4 == 0 and self.lives < self.MAX_LIVES:
            self.lives += 1
            text += "  ·  +1 VIDA"
            color = GOLD
        self.banner(text, 100, color)
        self.sound("level")

    def _lose_life(self, rock: dict) -> None:
        rock["dead"] = True
        self.asteroids = [a for a in self.asteroids if not a.get("dead")]
        self.lives -= 1
        self.invuln = 110.0
        self.shake = 16.0
        self._explode(rock["x"], rock["y"], rock["r"], FIRE_COLORS, 18)
        self._explode(
            self.player["x"],
            self.player["y"],
            24,
            CYAN_SPARKS,
            26,
        )
        self.sound("hit")
        if self.lives <= 0:
            self._game_over()

    def _game_over(self) -> None:
        self.state = "gameover"
        self.mouse_down = False
        self.new_record = self.score > self.run_best_before and self.score > 0
        if self.score > self.high_score:
            self.high_score = self.score
        self.save_data()
        self.sound("record" if self.new_record else "gameover")

    def _collect(self, pickup: dict) -> None:
        pickup["dead"] = True
        if pickup["kind"] == "star":
            self._add_score(100)
            self._floater(pickup["x"], pickup["y"], "+100", GOLD)
            self._explode(
                pickup["x"],
                pickup["y"],
                12,
                ("#ffd166", "#fff1b8", "#ffb703", "#ffffff"),
                14,
            )
        else:
            if self.lives < self.MAX_LIVES:
                self.lives += 1
            self._floater(pickup["x"], pickup["y"], "+1 VIDA", RED)
            self._explode(
                pickup["x"],
                pickup["y"],
                10,
                ("#ff5d73", "#ffb3c0", "#ffffff"),
                12,
            )
        self.sound("pickup")

    def update_game(self, dt: float) -> None:
        self.run_time += dt
        self.cooldown = max(0.0, self.cooldown - dt)
        if self.invuln > 0:
            self.invuln = max(0.0, self.invuln - dt)
        if self.shake > 0:
            self.shake = max(0.0, self.shake - 0.55 * dt)
        if self.banner_life > 0:
            self.banner_life = max(0.0, self.banner_life - dt)
            if self.banner_life <= 0:
                self.banner_text = ""

        player = self.player
        direction = 0
        if "left" in self.keys or "a" in self.keys:
            direction -= 1
        if "right" in self.keys or "d" in self.keys:
            direction += 1
        player["x"] = _clamp(player["x"] + direction * 7.0 * dt, 34, WIDTH - 34)
        player["bank"] += (direction - player["bank"]) * min(1.0, 0.18 * dt)

        if ("space" in self.keys or self.mouse_down) and self.cooldown <= 0:
            self._fire()
            self.cooldown = 9.0

        for bullet in self.bullets:
            bullet["y"] -= bullet["speed"] * dt
        self.bullets = [b for b in self.bullets if b["y"] > -30]

        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            if len(self.asteroids) < 16 + min(8, self.level):
                self.asteroids.append(self._make_asteroid())
            base = max(26.0, 66.0 - self.level * 4.0)
            self.spawn_timer = random.uniform(base, base + 22.0)

        self.star_timer -= dt
        if self.star_timer <= 0:
            self.pickups.append(self._make_pickup("star"))
            self.star_timer = random.uniform(540.0, 900.0)

        for rock in self.asteroids:
            rock["x"] += rock["vx"] * dt
            rock["y"] += rock["vy"] * dt
            rock["ang"] += rock["spin"] * dt
            if rock["x"] < rock["r"] and rock["vx"] < 0:
                rock["vx"] *= -0.8
            elif rock["x"] > WIDTH - rock["r"] and rock["vx"] > 0:
                rock["vx"] *= -0.8
        self.asteroids = [
            a for a in self.asteroids if a["y"] < HEIGHT + 90 and not a.get("dead")
        ]

        self._collide_bullets()

        if self.invuln <= 0:
            for rock in self.asteroids:
                if (
                    _dist(player["x"], player["y"], rock["x"], rock["y"])
                    < rock["r"] * 0.8 + 17
                ):
                    self._lose_life(rock)
                    break

        for pickup in self.pickups:
            pickup["y"] += pickup["vy"] * dt
            pickup["ang"] += pickup["spin"] * dt
            if _dist(player["x"], player["y"], pickup["x"], pickup["y"]) < 36:
                self._collect(pickup)
        self.pickups = [
            p
            for p in self.pickups
            if not p.get("dead") and p["y"] < HEIGHT + 50
        ]

        for particle in self.particles:
            particle["x"] += particle["vx"] * dt
            particle["y"] += particle["vy"] * dt
            drag = 0.985 ** dt
            particle["vx"] *= drag
            particle["vy"] = particle["vy"] * drag + 0.035 * dt
            particle["life"] -= dt
        self.particles = [p for p in self.particles if p["life"] > 0]

        for floater in self.floaters:
            floater["y"] -= 0.7 * dt
            floater["life"] -= dt
        self.floaters = [f for f in self.floaters if f["life"] > 0]

    # ------------------------------------------------------------------
    # Primitivas de dibujo
    # ------------------------------------------------------------------
    def _text(self, x: float, y: float, text: str, **kw) -> int:
        kw.setdefault("anchor", "center")
        kw["tags"] = ("frame",)
        return self.canvas.create_text(x, y, text=text, **kw)

    def _line(self, *coords, **kw) -> int:
        kw["tags"] = ("frame",)
        return self.canvas.create_line(*coords, **kw)

    def _rect(self, x1: float, y1: float, x2: float, y2: float, **kw) -> int:
        kw["tags"] = ("frame",)
        return self.canvas.create_rectangle(x1, y1, x2, y2, **kw)

    def _oval(self, x1: float, y1: float, x2: float, y2: float, **kw) -> int:
        kw["tags"] = ("frame",)
        return self.canvas.create_oval(x1, y1, x2, y2, **kw)

    def _poly(self, points, **kw) -> int:
        coords = [value for point in points for value in point]
        kw["tags"] = ("frame",)
        return self.canvas.create_polygon(*coords, **kw)

    def _glow_text(
        self,
        x: float,
        y: float,
        text: str,
        font,
        fill: str,
        glow: str | None = None,
        radius: int = 2,
        **kw,
    ) -> None:
        glow = glow or _fade(CYAN, 0.25)
        for dx, dy in (
            (-radius, 0),
            (radius, 0),
            (0, -radius),
            (0, radius),
        ):
            self._text(x + dx, y + dy, text, font=font, fill=glow, **kw)
        self._text(x, y, text, font=font, fill=fill, **kw)

    def _chamfer(
        self,
        cx: float,
        cy: float,
        w: float,
        h: float,
        cut: float = 16,
        **kw,
    ) -> int:
        x1, y1 = cx - w / 2, cy - h / 2
        x2, y2 = cx + w / 2, cy + h / 2
        points = [
            (x1 + cut, y1),
            (x2 - cut, y1),
            (x2, y1 + cut),
            (x2, y2 - cut),
            (x2 - cut, y2),
            (x1 + cut, y2),
            (x1, y2 - cut),
            (x1, y1 + cut),
        ]
        return self._poly(points, **kw)

    def _star_points(
        self,
        x: float,
        y: float,
        outer: float,
        inner: float,
        points: int = 5,
        rotation: float = 0.0,
    ) -> list[tuple[float, float]]:
        result = []
        for i in range(points * 2):
            angle = rotation - math.pi / 2 + i * math.pi / points
            radius = outer if i % 2 == 0 else inner
            result.append((x + math.cos(angle) * radius, y + math.sin(angle) * radius))
        return result

    def _ship_points(
        self, x: float, y: float, scale: float = 1.0, bank: float = 0.0
    ) -> list[tuple[float, float]]:
        b = bank * 5.0 * scale
        return [
            (x + b, y - 25 * scale),
            (x + 11 * scale, y - 2 * scale),
            (x + 23 * scale, y + 14 * scale),
            (x + 12 * scale, y + 10 * scale),
            (x + 8 * scale, y + 17 * scale),
            (x - 8 * scale, y + 17 * scale),
            (x - 12 * scale, y + 10 * scale),
            (x - 23 * scale, y + 14 * scale),
            (x - 11 * scale, y - 2 * scale),
        ]

    def _draw_ship(
        self,
        x: float,
        y: float,
        scale: float = 1.0,
        bank: float = 0.0,
        thrust: bool = True,
    ) -> None:
        if thrust:
            flicker = (
                0.75
                + 0.25 * math.sin(self.time * 0.9)
                + random.uniform(-0.12, 0.12)
            )
            flame = 18.0 * scale * flicker
            self._poly(
                [
                    (x - 7 * scale, y + 16 * scale),
                    (x, y + 16 * scale + flame),
                    (x + 7 * scale, y + 16 * scale),
                ],
                fill="#ff8c42",
                outline="",
            )
            self._poly(
                [
                    (x - 3.5 * scale, y + 16 * scale),
                    (x, y + 16 * scale + flame * 0.6),
                    (x + 3.5 * scale, y + 16 * scale),
                ],
                fill="#ffd166",
                outline="",
            )

        points = self._ship_points(x, y, scale, bank)
        halo = [
            (x + (px - x) * 1.12, y + (py - y) * 1.12) for px, py in points
        ]
        self._poly(
            halo,
            fill="",
            outline=_fade(CYAN, 0.35),
            width=max(2, int(3 * scale)),
        )
        self._poly(
            points,
            fill="#e8fbff",
            outline=CYAN,
            width=max(1, int(2 * scale)),
        )
        cockpit = [
            (x + bank * 3.0 * scale, y - 12 * scale),
            (x + 6 * scale, y - 2 * scale),
            (x + bank * 3.0 * scale, y + 4 * scale),
            (x - 6 * scale, y - 2 * scale),
        ]
        self._poly(cockpit, fill="#0a3a4d", outline=_fade(CYAN, 0.7), width=1)
        self._line(
            x + 11 * scale,
            y + 3 * scale,
            x + 18 * scale,
            y + 11 * scale,
            fill=_fade(CYAN, 0.7),
            width=1,
        )
        self._line(
            x - 11 * scale,
            y + 3 * scale,
            x - 18 * scale,
            y + 11 * scale,
            fill=_fade(CYAN, 0.7),
            width=1,
        )

    def _draw_asteroid(self, rock: dict, dim: bool = False) -> None:
        fill, outline = rock["palette"]
        if dim:
            fill = _fade(fill, 0.35)
            outline = _fade(outline, 0.4)
        cos_a = math.cos(rock["ang"])
        sin_a = math.sin(rock["ang"])
        points = []
        for radius, angle in rock["verts"]:
            absolute = angle + rock["ang"]
            points.append(
                (
                    rock["x"] + math.cos(absolute) * radius,
                    rock["y"] + math.sin(absolute) * radius,
                )
            )
        self._poly(
            points,
            fill=fill,
            outline=outline,
            width=1 if dim else 2,
        )
        if not dim:
            for dx, dy, crater in rock.get("craters", []):
                cx = rock["x"] + dx * cos_a - dy * sin_a
                cy = rock["y"] + dx * sin_a + dy * cos_a
                self._oval(
                    cx - crater,
                    cy - crater,
                    cx + crater,
                    cy + crater,
                    fill=_fade("#26303d", 0.9),
                    outline="",
                )

    # ------------------------------------------------------------------
    # Fondo, menú y objetos
    # ------------------------------------------------------------------
    def _draw_background(self) -> None:
        self._rect(0, 0, WIDTH, HEIGHT, fill=BG, outline="")
        self._oval(-260, -240, 460, 320, fill="#071125", outline="")
        self._oval(
            WIDTH - 320,
            HEIGHT - 280,
            WIDTH + 260,
            HEIGHT + 220,
            fill="#06101f",
            outline="",
        )
        self._oval(
            WIDTH * 0.35,
            -320,
            WIDTH * 0.8,
            80,
            fill="#061022",
            outline="",
        )

    def _draw_planet(self) -> None:
        cx, cy, r = WIDTH - 90, HEIGHT - 100, 230
        self._oval(
            cx - r,
            cy - r,
            cx + r,
            cy + r,
            fill="#0a192d",
            outline="#0f2742",
            width=2,
        )
        self._oval(
            cx - r * 0.5,
            cy - r * 0.7,
            cx + r * 0.85,
            cy + r * 0.45,
            fill="#071322",
            outline="",
        )
        self._oval(
            cx - r * 1.35,
            cy - r * 0.28,
            cx + r * 1.35,
            cy + r * 0.28,
            outline="#123252",
            width=2,
        )

    def _draw_stars(self) -> None:
        for star in self.stars:
            twinkle = 0.55 + 0.45 * math.sin(
                self.time * 0.03 + star["phase"]
            )
            color = _fade(star["color"], 0.3 + 0.7 * twinkle)
            size = star["size"]
            self._oval(
                star["x"] - size,
                star["y"] - size,
                star["x"] + size,
                star["y"] + size,
                fill=color,
                outline="",
            )

    def _draw_menu(self) -> None:
        cx = WIDTH / 2
        for rock in self.deco:
            self._draw_asteroid(rock, dim=True)

        self._text(
            cx,
            84,
            "U N   M I N I J U E G O   A R C A D E",
            font=(self.F_UI, 10, "bold"),
            fill=DIM,
        )
        self._glow_text(
            cx,
            152,
            "ASTROBLAST",
            (self.F_TITLE, 72, "bold"),
            WHITE,
            glow=_fade(CYAN, 0.25),
            radius=3,
        )
        self._rect(
            cx - 190,
            199,
            cx + 190,
            201,
            fill=_fade(CYAN, 0.55),
            outline="",
        )
        self._poly(
            [(cx, 191), (cx + 7, 200), (cx, 209), (cx - 7, 200)],
            fill=CYAN,
            outline="",
        )
        self._text(
            cx,
            228,
            "Sobrevive a la lluvia de asteroides",
            font=(self.F_BODY, 13),
            fill="#9db4ce",
        )

        bob = math.sin(self.time * 0.045) * 8.0
        self._draw_ship(
            cx,
            320 + bob,
            scale=1.7,
            bank=math.sin(self.time * 0.02) * 0.5,
            thrust=True,
        )

        pulse = 0.5 + 0.5 * math.sin(self.time * 0.09)
        self._text(
            cx,
            420,
            "PULSA  ENTER  O  HAZ  CLIC  PARA  JUGAR",
            font=(self.F_UI, 15, "bold"),
            fill=_fade(CYAN_SOFT, 0.45 + 0.55 * pulse),
        )
        self._text(
            cx,
            452,
            f"RÉCORD   {self.high_score:06d}",
            font=(self.F_NUM, 14, "bold"),
            fill=_fade(GOLD, 0.8),
        )

        panel_cy = 535
        self._chamfer(
            cx,
            panel_cy,
            720,
            110,
            cut=16,
            fill=PANEL,
            outline="#16304a",
            width=2,
        )
        self._text(
            cx,
            498,
            "C O N T R O L E S",
            font=(self.F_UI, 9, "bold"),
            fill=DIM,
        )
        columns = (
            (cx - 230, "MOVER", "← →   /   A D"),
            (cx, "DISPARAR", "ESPACIO  /  clic"),
            (cx + 230, "PAUSA", "P"),
        )
        for x, label, keys in columns:
            self._text(x, 526, label, font=(self.F_BODY, 10), fill="#7d93ad")
            self._text(
                x,
                552,
                keys,
                font=(self.F_UI, 12, "bold"),
                fill=CYAN_SOFT,
            )
        self._text(
            cx,
            576,
            "M  sonido          ESC  menú          ENTER  empezar",
            font=(self.F_BODY, 10),
            fill="#526a86",
        )

        self._text(
            26,
            HEIGHT - 18,
            f"{APP_NAME} v{VERSION}  ·  Python + Tkinter",
            font=(self.F_BODY, 9),
            fill="#3f526b",
            anchor="w",
        )
        sound_state = "SONIDO: ACTIVADO" if not self.muted else "SONIDO: SILENCIADO"
        self._text(
            WIDTH - 26,
            HEIGHT - 18,
            f"M  ·  {sound_state}",
            font=(self.F_BODY, 9),
            fill="#3f526b",
            anchor="e",
        )

    def _draw_pickups(self) -> None:
        for pickup in self.pickups:
            x, y = pickup["x"], pickup["y"]
            if pickup["kind"] == "star":
                pulse = 1.0 + 0.12 * math.sin(
                    self.time * 0.16 + pickup["ang"]
                )
                rotation = pickup["ang"]
                halo = self._star_points(
                    x, y, 24 * pulse, 11 * pulse, 5, rotation
                )
                self._poly(halo, fill=_fade(GOLD, 0.18), outline="")
                star = self._star_points(
                    x, y, 15 * pulse, 6.8 * pulse, 5, rotation
                )
                self._poly(star, fill=GOLD, outline="#fff1b8", width=1)
            else:
                pulse = 1.0 + 0.08 * math.sin(self.time * 0.2)
                s = 1.25 * pulse
                shape = (
                    (-12, -2),
                    (-12, -8),
                    (-7, -13),
                    (0, -6),
                    (7, -13),
                    (12, -8),
                    (12, -2),
                    (0, 12),
                )
                self._poly(
                    [(x + dx * s, y + dy * s) for dx, dy in shape],
                    fill=RED,
                    outline="#ffb3c0",
                    width=1,
                )
                self._oval(
                    x - 3 * s,
                    y - 9 * s,
                    x + 2 * s,
                    y - 4 * s,
                    fill="#ffb3c0",
                    outline="",
                )

    def _draw_bullets(self) -> None:
        for bullet in self.bullets:
            self._line(
                bullet["x"],
                bullet["y"] - 12,
                bullet["x"],
                bullet["y"] + 5,
                fill=_fade(CYAN, 0.35),
                width=6,
                capstyle="round",
            )
            self._line(
                bullet["x"],
                bullet["y"] - 12,
                bullet["x"],
                bullet["y"] + 5,
                fill=CYAN_SOFT,
                width=2,
                capstyle="round",
            )

    def _draw_particles(self) -> None:
        for particle in self.particles:
            fraction = max(0.0, particle["life"] / particle["max"])
            color = _fade(particle["color"], 0.2 + 0.8 * fraction)
            size = particle["size"] * (0.5 + 0.5 * fraction)
            self._oval(
                particle["x"] - size,
                particle["y"] - size,
                particle["x"] + size,
                particle["y"] + size,
                fill=color,
                outline="",
            )

    def _draw_floaters(self) -> None:
        for floater in self.floaters:
            fraction = floater["life"] / floater["max"]
            self._text(
                floater["x"],
                floater["y"],
                floater["text"],
                font=(self.F_NUM, 13, "bold"),
                fill=_fade(floater["color"], 0.25 + 0.75 * fraction),
            )

    def _draw_game(self) -> None:
        self._draw_pickups()
        for rock in self.asteroids:
            self._draw_asteroid(rock)
        self._draw_bullets()

        player = self.player
        invulnerable = self.invuln > 0
        if not invulnerable or int(self.time / 4) % 2 == 0:
            self._draw_ship(
                player["x"],
                player["y"],
                1.0,
                player["bank"],
                thrust=True,
            )
        if invulnerable:
            radius = 34 + math.sin(self.time * 0.2) * 3
            self._oval(
                player["x"] - radius,
                player["y"] - radius,
                player["x"] + radius,
                player["y"] + radius,
                outline=_fade(CYAN, 0.75),
                width=2,
                dash=(5, 5),
            )

        self._draw_particles()
        self._draw_floaters()

    def _draw_hud(self) -> None:
        self._rect(0, 0, WIDTH, 66, fill="#060c18", outline="")
        self._rect(0, 65, WIDTH, 66, fill="#102338", outline="")

        self._text(
            26,
            9,
            "PUNTOS",
            font=(self.F_UI, 9, "bold"),
            fill=DIM,
            anchor="nw",
        )
        self._text(
            26,
            22,
            f"{self.score:06d}",
            font=(self.F_NUM, 24, "bold"),
            fill=WHITE,
            anchor="nw",
        )
        self._text(
            155,
            10,
            "RÉCORD",
            font=(self.F_UI, 9, "bold"),
            fill=DIM,
            anchor="nw",
        )
        self._text(
            155,
            24,
            f"{self.high_score:06d}",
            font=(self.F_NUM, 16, "bold"),
            fill=GOLD,
            anchor="nw",
        )

        self._chamfer(
            WIDTH / 2,
            33,
            150,
            32,
            cut=9,
            fill="#0a1728",
            outline="#173a57",
            width=1,
        )
        self._text(
            WIDTH / 2,
            33,
            f"NIVEL {self.level}",
            font=(self.F_UI, 12, "bold"),
            fill=CYAN_SOFT,
        )

        self._text(
            WIDTH - 26,
            9,
            "VIDAS",
            font=(self.F_UI, 9, "bold"),
            fill=DIM,
            anchor="ne",
        )
        for i in range(self.lives):
            self._draw_ship(
                WIDTH - 36 - i * 30,
                44,
                scale=0.55,
                thrust=False,
            )

    def _draw_banner(self) -> None:
        if self.banner_life <= 0 or not self.banner_text:
            return
        fraction = self.banner_life / self.banner_max
        alpha = min(1.0, fraction * 5.0)
        color = _fade(self.banner_color, 0.2 + 0.8 * alpha)
        self._glow_text(
            WIDTH / 2,
            150,
            self.banner_text,
            (self.F_TITLE, 34, "bold"),
            color,
            glow=_fade(CYAN, 0.2),
            radius=2,
        )

    def _draw_paused(self) -> None:
        self._rect(
            0,
            0,
            WIDTH,
            HEIGHT,
            fill="#02060e",
            stipple="gray50",
            outline="",
        )
        cx, cy = WIDTH / 2, 350
        self._chamfer(
            cx,
            cy,
            560,
            250,
            cut=22,
            fill=PANEL,
            outline="#1d4568",
            width=2,
        )
        self._glow_text(
            cx,
            289,
            "PAUSA",
            (self.F_TITLE, 46, "bold"),
            WHITE,
            glow=_fade(CYAN, 0.3),
            radius=2,
        )
        self._text(
            cx,
            328,
            "La partida está en pausa",
            font=(self.F_BODY, 12),
            fill="#93a9c2",
        )
        self._text(
            cx,
            362,
            f"PUNTOS  {self.score:06d}",
            font=(self.F_NUM, 15, "bold"),
            fill=GOLD,
        )
        pulse = 0.5 + 0.5 * math.sin(self.time * 0.1)
        self._text(
            cx,
            401,
            "P  o  CLIC  para continuar",
            font=(self.F_UI, 12, "bold"),
            fill=_fade(CYAN_SOFT, 0.45 + 0.55 * pulse),
        )
        self._text(
            cx,
            433,
            "ESC  volver al menú",
            font=(self.F_BODY, 10),
            fill="#5e7592",
        )

    def _draw_gameover(self) -> None:
        self._rect(
            0,
            0,
            WIDTH,
            HEIGHT,
            fill="#02060e",
            stipple="gray50",
            outline="",
        )
        cx, cy = WIDTH / 2, 365
        self._chamfer(
            cx,
            cy,
            620,
            460,
            cut=24,
            fill=PANEL,
            outline="#25384e",
            width=2,
        )
        self._glow_text(
            cx,
            205,
            "FIN DE LA PARTIDA",
            (self.F_TITLE, 38, "bold"),
            "#ff9db0",
            glow=_fade(RED, 0.28),
            radius=2,
        )
        self._rect(
            cx - 170,
            233,
            cx + 170,
            234,
            fill="#1d3b58",
            outline="",
        )
        self._text(
            cx,
            254,
            "PUNTUACIÓN",
            font=(self.F_UI, 9, "bold"),
            fill=DIM,
        )
        self._text(
            cx,
            298,
            f"{self.score:06d}",
            font=(self.F_NUM, 54, "bold"),
            fill=WHITE,
        )
        self._text(
            cx,
            342,
            f"RÉCORD   {self.high_score:06d}",
            font=(self.F_NUM, 16, "bold"),
            fill=GOLD,
        )
        if self.new_record:
            pulse = 0.55 + 0.45 * math.sin(self.time * 0.12)
            self._text(
                cx,
                369,
                "¡NUEVO RÉCORD!",
                font=(self.F_UI, 13, "bold"),
                fill=_fade(GOLD, 0.55 + 0.45 * pulse),
            )
        self._text(
            cx,
            402,
            f"NIVEL {self.level}   ·   {self.kills} ASTEROIDES",
            font=(self.F_BODY, 10),
            fill="#5f7693",
        )
        pulse = 0.5 + 0.5 * math.sin(self.time * 0.1)
        self._text(
            cx,
            480,
            "ENTER  /  CLIC  para jugar de nuevo",
            font=(self.F_UI, 13, "bold"),
            fill=_fade(CYAN_SOFT, 0.4 + 0.6 * pulse),
        )
        self._text(
            cx,
            516,
            "ESC  volver al menú",
            font=(self.F_BODY, 10),
            fill="#5e7592",
        )

    def render(self) -> None:
        self.canvas.delete("frame")
        self._draw_background()
        if self.state == "menu":
            self._draw_planet()
        self._draw_stars()

        if self.state == "menu":
            self._draw_menu()
        else:
            self._draw_game()
            self._draw_hud()
            if self.state == "playing":
                self._draw_banner()
            elif self.state == "paused":
                self._draw_paused()
            elif self.state == "gameover":
                self._draw_gameover()

        if self.shake > 0.3 and self.state == "playing":
            offset = self.shake * 0.6
            self.canvas.move(
                "frame",
                random.uniform(-offset, offset),
                random.uniform(-offset, offset),
            )

# ----------------------------------------------------------------------
# Autotest y arranque
# ----------------------------------------------------------------------
def run_selftest() -> int:
    os.environ["ASTROBLAST_DATA_DIR"] = tempfile.mkdtemp(prefix="astroblast_test_")
    root = tk.Tk()
    root.withdraw()
    app = AstroBlast(root, start_loop=False)
    app.muted = True

    checks: list[tuple[str, bool]] = []

    def check(name: str, condition: bool) -> None:
        checks.append((name, bool(condition)))
        log(("OK   " if condition else "FAIL ") + name)

    check("estado inicial: menú", app.state == "menu")
    app.render()
    check("dibujo del menú", len(app.canvas.find_all()) > 20)

    app.start_game()
    check(
        "inicio de partida",
        app.state == "playing" and app.lives == 3 and app.score == 0,
    )
    app.render()
    check("dibujo de la partida", len(app.canvas.find_all()) > 20)

    app.spawn_timer = 9999
    app.star_timer = 9999
    app.keys.add("space")
    for _ in range(15):
        app.step(1.0)
    check("los disparos se generan", len(app.bullets) > 0)
    app.keys.discard("space")
    app.bullets.clear()

    px, py = app.player["x"], app.player["y"]
    app.asteroids = [
        app._make_asteroid(size="small", x=px, y=py - 150, vx=0, vy=0, r=12)
    ]
    app.cooldown = 0
    app.keys.add("space")
    for _ in range(40):
        app.step(1.0)
    app.keys.discard("space")
    check("impacto y puntuación", app.score > 0 and app.kills > 0)

    app.bullets.clear()
    app.asteroids.clear()
    app.invuln = 0
    app.asteroids.append(
        app._make_asteroid(size="small", x=px, y=py, vx=0, vy=0, r=14)
    )
    app.step(1.0)
    check(
        "colisión resta una vida",
        app.lives == 2 and app.invuln > 0,
    )

    app.toggle_pause()
    check("pausa", app.state == "paused")
    app.render()
    check("dibujo de la pausa", len(app.canvas.find_all()) > 20)
    app.toggle_pause()
    check("reanudar", app.state == "playing")

    app.kills = app.KILLS_PER_LEVEL - 1
    app._register_kill()
    check("subida de nivel", app.level == 2)

    app.toggle_mute()
    check("alternar sonido", app.muted is False)
    app.toggle_mute()
    check("restaurar sonido", app.muted is True)

    app.lives = 1
    app.invuln = 0
    app.asteroids.clear()
    app.bullets.clear()
    app.asteroids.append(
        app._make_asteroid(
            size="small",
            x=app.player["x"],
            y=app.player["y"],
            vx=0,
            vy=0,
            r=12,
        )
    )
    app.step(1.0)
    check("fin de partida", app.state == "gameover" and app.lives == 0)
    app.render()
    check("dibujo de fin de partida", len(app.canvas.find_all()) > 20)
    check("récord guardado", app.high_score >= 15)

    saved = app.high_score
    app.start_game()
    check(
        "reinicio",
        app.state == "playing"
        and app.score == 0
        and app.lives == 3
        and app.high_score == saved,
    )
    app.state = "menu"
    app.render()
    check("vuelta al menú", app.state == "menu")

    root.destroy()
    failed = [name for name, ok in checks if not ok]
    log(f"\nAutotest: {len(checks) - len(failed)}/{len(checks)} comprobaciones OK")
    if failed:
        log("Fallos: " + ", ".join(failed))
        return 1
    return 0


def main() -> int:
    args = {arg.lower() for arg in sys.argv[1:]}
    if "--selftest" in args:
        try:
            return run_selftest()
        except Exception:
            import traceback

            traceback.print_exc()
            return 2

    enable_dpi_awareness()
    root = tk.Tk()
    try:
        AstroBlast(root)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        try:
            from tkinter import messagebox

            messagebox.showerror(
                APP_NAME, f"No se pudo iniciar el juego:\n\n{exc}"
            )
        except Exception:
            pass
        try:
            root.destroy()
        except tk.TclError:
            pass
        return 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
