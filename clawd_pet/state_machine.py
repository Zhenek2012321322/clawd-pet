"""Real-time autonomous behavior, full-screen 2D roaming, physics, and user reactions."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from . import config as cfg
from .sprites import RenderState
from .win_surfaces import (
    Surface,
    find_surface_below,
    get_cursor_pos,
    get_monitor_for_point,
    get_primary_work_area,
    get_window_ledges,
    refresh_window_surface,
)


# Weighted autonomous scenes when free_roam is enabled (active across the entire screen!)
FREE_ROAM_WEIGHTS: list[tuple[str, float]] = [
    ("roam", 4.0),
    ("bug_hunt", 2.0),
    ("curious_approach", 1.8),
    ("climb_edge", 1.6),
    ("window_hop", 1.5),
    ("walk", 1.6),
    ("coding", 1.3),
    ("error_fix", 1.1),
    ("terminal", 1.1),
    ("dance", 1.1),
    ("coffee", 0.9),
    ("sunglasses", 0.9),
    ("headphones", 1.0),
    ("rain_umbrella", 0.8),
    ("look_around", 0.9),
    ("sleep", 0.5),
]

# Weighted autonomous scenes when restricted to taskbar / window edges only
SURFACE_ONLY_WEIGHTS: list[tuple[str, float]] = [
    ("walk", 3.2),
    ("bug_hunt", 1.8),
    ("window_hop", 1.6),
    ("coding", 1.4),
    ("error_fix", 1.2),
    ("terminal", 1.2),
    ("dance", 1.1),
    ("coffee", 1.0),
    ("sunglasses", 1.0),
    ("headphones", 1.0),
    ("rain_umbrella", 0.9),
    ("look_around", 1.0),
    ("sleep", 0.6),
]

ACTIVE_SCENES = [
    "roam",
    "coding",
    "coffee",
    "terminal",
    "error_fix",
    "bug_hunt",
    "sunglasses",
    "headphones",
    "dance",
    "rain_umbrella",
    "climb_edge",
]


@dataclass
class PetController:
    """Drives Clawd's position, full-screen roaming, physics, and reactions."""

    pixel_size: int = cfg.SCALE_PRESETS[cfg.DEFAULT_SCALE].pixel_size
    dock_to_windows: bool = True
    free_roam: bool = True
    paused: bool = False
    own_hwnd: int = 0

    # World position of Clawd's feet center in virtual screen coordinates (px)
    center_x: float = 0.0
    feet_y: float = 0.0

    # Kinematics
    vx: float = 0.0
    vy: float = 0.0
    facing: int = 1

    # State machine
    state: str = "idle"
    state_time: float = 0.0
    state_duration: float = 1.4
    total_time: float = 0.0
    last_scene: str = ""

    # 2D roaming / climbing / window-hop targets
    target_x: float = 0.0
    target_y: float = 0.0
    hop_start_x: float = 0.0
    hop_start_y: float = 0.0
    hop_peak_height: float = 90.0
    hop_target_surface: Surface | None = None
    climb_side: int = 1  # -1 left edge, +1 right edge
    climb_phase: str = "approach"  # "approach" -> "climbing"
    climb_target_y: float = 200.0
    jump_arc: float = 0.0

    # Parachute & drop tracking
    drop_start_y: float = 0.0
    parachute_anchor_x: float = 0.0
    target_surface: Surface | None = None
    current_surface: Surface | None = None

    # Blinking & micro-expressions
    is_blinking: bool = False
    blink_timer: float = 0.0
    next_blink_in: float = 2.4
    look_dir: int = 0

    # Drag & petting
    drag_sway: float = 0.0
    pet_timer: float = 0.0
    pet_cooldown: float = 0.0
    pet_accum_motion: float = 0.0

    # Bug hunt mini-scene state (supports 2D chase!)
    bug_offset_x: float = 16.0
    bug_offset_y: float = 0.0
    bug_dir_x: float = 1.0
    bug_dir_y: float = 0.0
    bug_squashed: bool = False

    # Periodic window-surface validation timer
    _surface_check_accum: float = 0.0

    def __post_init__(self) -> None:
        self.reset_to_taskbar()
        # Start active quickly after launch so Clawd immediately feels alive
        self.state_duration = random.uniform(0.8, 1.5)

    def reset_to_taskbar(self) -> None:
        """Place Clawd safely on the primary monitor's taskbar work area."""
        area = get_primary_work_area()
        margin = 140
        min_x = area.left + margin
        max_x = max(min_x, area.right - margin)
        self.center_x = float(random.randint(min_x, max_x))
        self.feet_y = float(area.bottom)
        self.current_surface = Surface(
            left=area.left,
            right=area.right,
            y=area.bottom,
            is_taskbar=True,
            hwnd=0,
        )
        self.vx = 0.0
        self.vy = 0.0
        self._enter_idle()

    def set_pixel_size(self, pixel_size: int) -> None:
        self.pixel_size = pixel_size

    def set_dock_to_windows(self, enabled: bool) -> None:
        self.dock_to_windows = enabled
        if not enabled and self.current_surface and not self.current_surface.is_taskbar:
            self._start_drop()

    def set_free_roam(self, enabled: bool) -> None:
        self.free_roam = enabled
        if not enabled and self.current_surface is None and self.state not in (
            "grabbed",
            "falling",
            "parachute",
        ):
            self._start_drop()

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    # --- Window placement helper ---
    def window_top_left(self) -> tuple[int, int]:
        """Convert Clawd's feet-center world coords to the Qt window top-left."""
        wx = int(round(self.center_x - cfg.CENTER_X * self.pixel_size))
        wy = int(round(self.feet_y - cfg.FOOT_Y * self.pixel_size))
        return wx, wy

    def _work_bounds(self) -> tuple[int, int, int, int]:
        """Safe clamped movement rectangle (left, top, right, bottom) on current monitor."""
        mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
        pad_x = max(24, 14 * self.pixel_size)
        pad_top = max(72, 34 * self.pixel_size)
        left = mon.left + pad_x
        right = max(left + 40, mon.right - pad_x)
        top = mon.top + pad_top
        bottom = max(top + 40, mon.bottom)
        return left, top, right, bottom

    # --- State Transitions ---
    def _enter_idle(self) -> None:
        self.state = "idle"
        self.state_time = 0.0
        self.state_duration = random.uniform(cfg.IDLE_MIN_SEC, cfg.IDLE_MAX_SEC)
        self.vx = 0.0
        self.vy = 0.0
        self.look_dir = 0
        self.jump_arc = 0.0

    def trigger_scene(self, scene_name: str) -> None:
        """Immediately start a specific animation scene (e.g. from menu or double-click)."""
        if self.state in ("grabbed", "falling", "parachute"):
            return
        if scene_name == "parachute_drop":
            self._trigger_self_parachute()
            return
        self._start_scene(scene_name)

    def _trigger_self_parachute(self) -> None:
        """Lift up or hop off high to do a playful parachute glide right away."""
        left, top, right, bottom = self._work_bounds()
        if bottom - self.feet_y < 140:
            # Launch up into the upper third of the screen to glide down
            self.feet_y = float(random.randint(top + 20, top + max(40, (bottom - top) // 3)))
            self.center_x = float(max(left + 40, min(right - 40, int(self.center_x))))
        self.current_surface = None
        self._start_drop()

    def trigger_random_scene(self) -> None:
        """Start a random active scene (avoiding immediate repeat)."""
        choices = [s for s in ACTIVE_SCENES if s != self.last_scene]
        self._start_scene(random.choice(choices))

    def _pick_next_autonomous_scene(self) -> None:
        table = FREE_ROAM_WEIGHTS if self.free_roam else SURFACE_ONLY_WEIGHTS
        names = [n for n, _ in table if n != self.last_scene]
        weights = [w for n, w in table if n != self.last_scene]
        chosen = random.choices(names, weights=weights, k=1)[0]
        self._start_scene(chosen)

    def _start_scene(self, name: str) -> None:
        self.state = name
        self.state_time = 0.0
        self.last_scene = name
        self.vx = 0.0
        self.vy = 0.0
        self.look_dir = 0
        self.jump_arc = 0.0
        self.bug_squashed = False
        self.bug_offset_y = 0.0

        if name == "roam":
            self._init_roam()
        elif name == "curious_approach":
            if not self._init_curious_approach():
                self._init_roam()
        elif name == "climb_edge":
            self._init_climb_edge()
        elif name == "window_hop":
            if not self._init_window_hop():
                if self.free_roam:
                    self._init_roam()
                else:
                    self._start_scene("walk")
        elif name == "walk":
            self.state_duration = random.uniform(2.2, 4.8)
            if self.current_surface is not None:
                surf = self.current_surface
                pad = 40 * self.pixel_size // 3
                if self.center_x <= surf.left + pad:
                    self.facing = 1
                elif self.center_x >= surf.right - pad:
                    self.facing = -1
                else:
                    self.facing = random.choice((-1, 1))
            else:
                left, _, right, _ = self._work_bounds()
                if self.center_x <= left + 80:
                    self.facing = 1
                elif self.center_x >= right - 80:
                    self.facing = -1
                else:
                    self.facing = random.choice((-1, 1))
        elif name == "look_around":
            self.state_duration = random.uniform(1.8, 2.8)
        elif name == "coding":
            self.state_duration = random.uniform(4.8, 6.2)
            self.facing = 1
        elif name == "sleep":
            self.state_duration = random.uniform(4.5, 6.8)
        elif name == "coffee":
            self.state_duration = random.uniform(3.6, 5.0)
            self.facing = 1
        elif name == "terminal":
            self.state_duration = random.uniform(2.8, 4.2)
        elif name == "error_fix":
            self.state_duration = 4.2
        elif name == "bug_hunt":
            self._init_bug_hunt()
        elif name == "sunglasses":
            self.state_duration = random.uniform(3.0, 4.2)
        elif name == "headphones":
            self.state_duration = random.uniform(4.0, 5.4)
        elif name == "dance":
            self.state_duration = random.uniform(3.2, 4.4)
        elif name == "rain_umbrella":
            self.state_duration = random.uniform(4.0, 5.4)
        elif name == "hop_react":
            self.state_duration = 0.60
        elif name == "wave_react":
            self.state_duration = 1.35
        else:
            self._enter_idle()

    def _init_roam(self) -> None:
        """Pick an energetic random destination anywhere across the full screen."""
        self.state = "roam"
        self.current_surface = None
        left, top, right, bottom = self._work_bounds()

        # Pick a point that's meaningfully far from our current spot so Clawd explores!
        tx, ty = self.center_x, self.feet_y
        for _ in range(6):
            cand_x = float(random.randint(left, right))
            cand_y = float(random.randint(top, bottom))
            if math.hypot(cand_x - self.center_x, cand_y - self.feet_y) >= 220.0:
                tx, ty = cand_x, cand_y
                break
        else:
            tx = float(random.randint(left, right))
            ty = float(random.randint(top, bottom))

        self.target_x = tx
        self.target_y = ty
        self.facing = 1 if tx >= self.center_x else -1
        dist = math.hypot(tx - self.center_x, ty - self.feet_y)
        speed = cfg.ROAM_SPEED_LPX * self.pixel_size
        self.state_duration = max(1.0, min(8.5, dist / max(1.0, speed) + 0.6))

    def _init_curious_approach(self) -> bool:
        """Walk curiously near the mouse cursor without blocking clicks."""
        pos = get_cursor_pos()
        if pos is None:
            return False
        cx, cy = pos
        left, top, right, bottom = self._work_bounds()
        if not (left - 60 <= cx <= right + 60 and top - 80 <= cy <= bottom + 40):
            return False
        dist = math.hypot(cx - self.center_x, cy - self.feet_y)
        if dist < 110.0:
            return False

        # Stop politely to the left or right of the cursor so we never get in the way
        side = -1 if self.center_x < cx else 1
        offset_x = side * max(72, 28 * self.pixel_size)
        offset_y = random.randint(-20, 35)
        tx = float(max(left, min(right, cx + offset_x)))
        ty = float(max(top, min(bottom, cy + offset_y)))

        self.state = "curious_approach"
        self.current_surface = None
        self.target_x = tx
        self.target_y = ty
        self.facing = 1 if tx >= self.center_x else -1
        travel = math.hypot(tx - self.center_x, ty - self.feet_y)
        speed = cfg.ROAM_SPEED_LPX * self.pixel_size * 1.1
        self.state_duration = max(1.0, min(6.5, travel / max(1.0, speed) + 0.5))
        return True

    def _init_climb_edge(self) -> None:
        """Run to the left or right screen wall, climb up high, and parachute off!"""
        left, top, right, bottom = self._work_bounds()
        # Pick whichever edge is closer (with 35% chance to pick the far edge for variety)
        dist_left = abs(self.center_x - left)
        dist_right = abs(right - self.center_x)
        if random.random() < 0.65:
            self.climb_side = -1 if dist_left <= dist_right else 1
        else:
            self.climb_side = random.choice((-1, 1))

        self.state = "climb_edge"
        self.current_surface = None
        self.climb_phase = "approach"
        self.target_x = float(left if self.climb_side < 0 else right)
        self.target_y = float(min(bottom, max(self.feet_y, top + int((bottom - top) * 0.65))))
        self.climb_target_y = float(
            random.randint(top + 10, top + max(40, int((bottom - top) * 0.42)))
        )
        self.facing = 1 if self.target_x >= self.center_x else -1
        self.state_duration = 12.0

    def _init_window_hop(self) -> bool:
        """Leap smoothly onto a visible window's top edge (or another elevated spot)."""
        if not self.dock_to_windows:
            return False
        ledges = get_window_ledges(own_hwnd=self.own_hwnd)
        # Prefer a different window than the one we're already on
        cur_hwnd = self.current_surface.hwnd if self.current_surface else -1
        candidates = [s for s in ledges if s.hwnd != cur_hwnd and s.width >= 140]
        if not candidates:
            return False

        target = random.choice(candidates)
        pad = min(40, target.width // 4)
        tx = float(random.randint(target.left + pad, target.right - pad))
        ty = float(target.y)

        self.state = "window_hop"
        self.current_surface = None
        self.hop_start_x = self.center_x
        self.hop_start_y = self.feet_y
        self.target_x = tx
        self.target_y = ty
        self.hop_target_surface = target
        self.facing = 1 if tx >= self.center_x else -1
        dist = math.hypot(tx - self.center_x, ty - self.feet_y)
        self.hop_peak_height = max(70.0, min(220.0, dist * 0.28 + 60.0))
        self.state_duration = max(0.65, min(1.55, dist / (165.0 * self.pixel_size) + 0.45))
        return True

    def _init_bug_hunt(self) -> None:
        """Spawn a lively green pixel bug and chase it (in 2D if free_roam is enabled!)."""
        self.state_duration = 4.6
        self.bug_squashed = False
        if self.free_roam:
            self.current_surface = None
            left, top, right, bottom = self._work_bounds()
            angle = random.uniform(0.0, 2.0 * math.pi)
            dx = math.cos(angle)
            dy = math.sin(angle)
            # Bias inward away from walls
            if self.center_x < left + 160 and dx < 0:
                dx = abs(dx)
            elif self.center_x > right - 160 and dx > 0:
                dx = -abs(dx)
            if self.feet_y < top + 140 and dy < 0:
                dy = abs(dy)
            elif self.feet_y > bottom - 120 and dy > 0:
                dy = -abs(dy)
            mag = max(0.001, math.hypot(dx, dy))
            self.bug_dir_x = dx / mag
            self.bug_dir_y = dy / mag
            self.facing = 1 if self.bug_dir_x >= 0 else -1
            self.bug_offset_x = self.bug_dir_x * 19.0
            self.bug_offset_y = self.bug_dir_y * 12.0
        else:
            surf = self._ensure_surface()
            room_right = surf.right - self.center_x
            room_left = self.center_x - surf.left
            self.facing = 1 if room_right >= room_left else -1
            self.bug_dir_x = float(self.facing)
            self.bug_dir_y = 0.0
            self.bug_offset_x = float(self.facing * 18)
            self.bug_offset_y = 0.0

    # --- User Interactions ---
    def on_pet_hover(self, motion_px: float) -> None:
        """React with ^ ^ eyes and floating heart when hovered / petted."""
        if self.state in ("grabbed", "falling", "parachute", "climb_edge", "window_hop"):
            return
        self.pet_accum_motion += motion_px
        if self.pet_cooldown <= 0.0 and self.pet_accum_motion >= cfg.PET_MOTION_THRESHOLD_PX:
            self.pet_timer = 1.8
            self.pet_cooldown = cfg.PET_COOLDOWN_SEC
            self.pet_accum_motion = 0.0

    def on_hover_enter(self) -> None:
        """Gentle initial hover greeting if not on cooldown."""
        if self.state in ("grabbed", "falling", "parachute", "climb_edge", "window_hop"):
            return
        if self.pet_cooldown <= 0.0 and self.state in ("idle", "walk", "roam", "look_around"):
            self.pet_timer = 1.6
            self.pet_cooldown = cfg.PET_COOLDOWN_SEC

    def on_single_click(self) -> None:
        """Random charming reaction to a regular left-click."""
        if self.state in ("grabbed", "falling", "parachute", "window_hop"):
            return
        reaction = random.choice(("hop_react", "wave_react", "sunglasses", "terminal"))
        self._start_scene(reaction)

    def on_double_click(self) -> None:
        """Immediately launch the laptop coding scene (or another active scene if coding)."""
        if self.state in ("grabbed", "falling", "parachute", "window_hop"):
            return
        if self.state == "coding":
            self.trigger_random_scene()
        else:
            self._start_scene("coding")

    def on_grab_start(self) -> None:
        self.state = "grabbed"
        self.state_time = 0.0
        self.state_duration = 999.0
        self.vx = 0.0
        self.vy = 0.0
        self.drag_sway = 0.0
        self.current_surface = None
        self.pet_timer = 0.0

    def on_grab_move(self, new_center_x: float, new_feet_y: float, dt: float) -> None:
        dx = new_center_x - self.center_x
        self.center_x = new_center_x
        self.feet_y = new_feet_y
        target_sway = max(-1.0, min(1.0, -dx / max(4.0, 12.0 * self.pixel_size / 3.0)))
        blend = min(1.0, dt * 14.0)
        self.drag_sway += (target_sway - self.drag_sway) * blend

    def on_grab_release(self) -> None:
        self._start_drop()

    def _start_drop(self, initial_vx: float = 0.0) -> None:
        surf = find_surface_below(
            int(self.center_x),
            int(self.feet_y),
            own_hwnd=self.own_hwnd,
            include_windows=self.dock_to_windows,
            tolerance_above=12,
        )
        drop_dist_px = surf.y - self.feet_y
        min_drop_px = cfg.PARACHUTE_MIN_DROP_LPX * self.pixel_size

        if drop_dist_px <= min_drop_px:
            self.feet_y = float(surf.y)
            self.current_surface = surf
            self.state = "landing"
            self.state_time = 0.0
            self.state_duration = 0.34
            self.vy = 0.0
            self.vx = 0.0
            return

        self.state = "falling"
        self.state_time = 0.0
        self.state_duration = 10.0
        self.drop_start_y = self.feet_y
        self.vy = 20.0 * self.pixel_size
        self.vx = initial_vx
        self.target_surface = surf
        self.current_surface = None

    def _ensure_surface(self) -> Surface:
        if self.current_surface is not None:
            return self.current_surface
        mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
        surf = Surface(left=mon.left, right=mon.right, y=mon.bottom, is_taskbar=True, hwnd=0)
        self.current_surface = surf
        return surf

    # --- Main Simulation Tick ---
    def tick(self, dt: float) -> None:
        dt = min(dt, 0.1)
        self.total_time += dt

        if self.pet_timer > 0.0:
            self.pet_timer = max(0.0, self.pet_timer - dt)
        if self.pet_cooldown > 0.0:
            self.pet_cooldown = max(0.0, self.pet_cooldown - dt)
        self.pet_accum_motion = max(0.0, self.pet_accum_motion - dt * 28.0)

        self._tick_blink(dt)

        if self.state == "grabbed":
            self.state_time += dt
            self.drag_sway *= max(0.0, 1.0 - dt * 6.0)
            return

        if self.state == "falling":
            self.state_time += dt
            self._tick_falling(dt)
            return

        if self.state == "parachute":
            self.state_time += dt
            self._tick_parachute(dt)
            return

        if self.state == "landing":
            self.state_time += dt
            if self.state_time >= self.state_duration:
                self._enter_idle()
            return

        if self.paused:
            return

        self.state_time += dt

        # Periodically verify window ledge if docked on an application window
        self._surface_check_accum += dt
        if self._surface_check_accum >= 0.25:
            self._surface_check_accum = 0.0
            if not self._validate_current_surface():
                return

        if self.state == "idle":
            if self.state_time >= self.state_duration:
                self._pick_next_autonomous_scene()
        elif self.state == "walk":
            self._tick_walk(dt)
        elif self.state == "roam":
            self._tick_roam(dt)
        elif self.state == "curious_approach":
            self._tick_curious_approach(dt)
        elif self.state == "climb_edge":
            self._tick_climb_edge(dt)
        elif self.state == "window_hop":
            self._tick_window_hop(dt)
        elif self.state == "bug_hunt":
            self._tick_bug_hunt(dt)
        else:
            if self.state_time >= self.state_duration:
                self._enter_idle()

    def _tick_blink(self, dt: float) -> None:
        if self.is_blinking:
            self.blink_timer += dt
            if self.blink_timer >= 0.14:
                self.is_blinking = False
                self.blink_timer = 0.0
                self.next_blink_in = random.uniform(cfg.BLINK_MIN_SEC, cfg.BLINK_MAX_SEC)
        else:
            self.next_blink_in -= dt
            if self.next_blink_in <= 0.0:
                self.is_blinking = True
                self.blink_timer = 0.0

    def _validate_current_surface(self) -> bool:
        """Keep Clawd aligned with a docked window top edge, or parachute if gone."""
        surf = self.current_surface
        if surf is None:
            # Free-roaming anywhere on the desktop is valid!
            return True

        if surf.is_taskbar:
            mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
            self.current_surface = Surface(
                left=mon.left, right=mon.right, y=mon.bottom, is_taskbar=True, hwnd=0
            )
            self.feet_y = float(mon.bottom)
            return True

        if not self.dock_to_windows:
            self._start_drop()
            return False

        updated = refresh_window_surface(surf.hwnd, int(self.center_x), own_hwnd=self.own_hwnd)
        if updated is None:
            self._start_drop()
            return False

        self.current_surface = updated
        self.feet_y = float(updated.y)
        margin = 10 * self.pixel_size
        if self.center_x < updated.left + margin:
            self.center_x = float(updated.left + margin)
        elif self.center_x > updated.right - margin:
            self.center_x = float(updated.right - margin)
        return True

    def _tick_falling(self, dt: float) -> None:
        self.vy = min(
            cfg.MAX_FREEFALL_SPEED_LPX * self.pixel_size,
            self.vy + cfg.GRAVITY_LPX * self.pixel_size * dt,
        )
        self.center_x += self.vx * dt
        self.feet_y += self.vy * dt

        left, _, right, _ = self._work_bounds()
        self.center_x = max(float(left), min(float(right), self.center_x))

        surf = find_surface_below(
            int(self.center_x),
            int(self.feet_y),
            own_hwnd=self.own_hwnd,
            include_windows=self.dock_to_windows,
            tolerance_above=14,
        )

        if self.feet_y >= surf.y:
            self._touch_down(surf)
            return

        if self.state_time >= cfg.PARACHUTE_TRIGGER_DELAY_SEC:
            self.state = "parachute"
            self.state_time = 0.0
            self.parachute_anchor_x = self.center_x
            self.vy = cfg.PARACHUTE_DESCENT_SPEED_LPX * self.pixel_size

    def _tick_parachute(self, dt: float) -> None:
        descent = cfg.PARACHUTE_DESCENT_SPEED_LPX * self.pixel_size
        self.feet_y += descent * dt
        # Gentle horizontal drift if pushed off a wall
        if abs(self.vx) > 1.0:
            self.parachute_anchor_x += self.vx * dt * 0.45
            self.vx *= max(0.0, 1.0 - dt * 1.4)

        sway_amp = cfg.PARACHUTE_SWAY_AMPLITUDE_LPX * self.pixel_size
        sway_x = math.sin(self.state_time * 2.0 * math.pi * cfg.PARACHUTE_SWAY_FREQ_HZ) * sway_amp
        candidate_x = self.parachute_anchor_x + sway_x

        left, _, right, _ = self._work_bounds()
        self.center_x = max(float(left), min(float(right), candidate_x))

        surf = find_surface_below(
            int(self.center_x),
            int(self.feet_y),
            own_hwnd=self.own_hwnd,
            include_windows=self.dock_to_windows,
            tolerance_above=8,
        )
        if self.feet_y >= surf.y:
            self._touch_down(surf)

    def _touch_down(self, surf: Surface) -> None:
        self.feet_y = float(surf.y)
        self.current_surface = surf
        self.vy = 0.0
        self.vx = 0.0
        self.state = "landing"
        self.state_time = 0.0
        self.state_duration = 0.36

    def _tick_walk(self, dt: float) -> None:
        speed = cfg.WALK_SPEED_LPX * self.pixel_size
        self.center_x += self.facing * speed * dt

        if self.current_surface is not None:
            surf = self.current_surface
            margin = 12 * self.pixel_size
            hit_left = self.center_x <= surf.left + margin
            hit_right = self.center_x >= surf.right - margin

            if hit_left or hit_right:
                if not surf.is_taskbar and random.random() < 0.40:
                    self.center_x += self.facing * (margin + 6)
                    self._start_drop(initial_vx=self.facing * 26.0 * self.pixel_size)
                    return
                self.center_x = float(surf.left + margin if hit_left else surf.right - margin)
                self.facing *= -1
        else:
            left, _, right, _ = self._work_bounds()
            if self.center_x <= left:
                self.center_x = float(left)
                self.facing = 1
            elif self.center_x >= right:
                self.center_x = float(right)
                self.facing = -1

        if self.state_time >= self.state_duration:
            self._enter_idle()

    def _tick_roam(self, dt: float) -> None:
        dx = self.target_x - self.center_x
        dy = self.target_y - self.feet_y
        dist = math.hypot(dx, dy)
        speed = cfg.ROAM_SPEED_LPX * self.pixel_size

        if dist <= max(8.0, speed * dt * 1.1) or self.state_time >= self.state_duration:
            self.center_x = self.target_x
            self.feet_y = self.target_y
            # Snap cleanly onto taskbar if we arrived right at the bottom edge
            mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
            if abs(self.feet_y - mon.bottom) <= 14:
                self.feet_y = float(mon.bottom)
                self.current_surface = Surface(
                    left=mon.left, right=mon.right, y=mon.bottom, is_taskbar=True, hwnd=0
                )
            self._enter_idle()
            return

        step = speed * dt
        self.center_x += (dx / dist) * step
        self.feet_y += (dy / dist) * step
        if abs(dx) > 4.0:
            self.facing = 1 if dx > 0 else -1

    def _tick_curious_approach(self, dt: float) -> None:
        dx = self.target_x - self.center_x
        dy = self.target_y - self.feet_y
        dist = math.hypot(dx, dy)
        speed = cfg.ROAM_SPEED_LPX * self.pixel_size * 1.1

        if dist <= max(10.0, speed * dt * 1.2) or self.state_time >= self.state_duration:
            self.center_x = self.target_x
            self.feet_y = self.target_y
            pos = get_cursor_pos()
            if pos is not None:
                self.facing = 1 if pos[0] >= self.center_x else -1
            # Cute greeting once he arrives near the cursor!
            greeting = random.choice(("wave_react", "terminal", "hop_react"))
            self._start_scene(greeting)
            return

        step = speed * dt
        self.center_x += (dx / dist) * step
        self.feet_y += (dy / dist) * step
        if abs(dx) > 4.0:
            self.facing = 1 if dx > 0 else -1

    def _tick_climb_edge(self, dt: float) -> None:
        if self.climb_phase == "approach":
            dx = self.target_x - self.center_x
            dy = self.target_y - self.feet_y
            dist = math.hypot(dx, dy)
            speed = cfg.ROAM_SPEED_LPX * self.pixel_size * 1.15
            if dist <= max(10.0, speed * dt * 1.2):
                self.center_x = self.target_x
                self.feet_y = self.target_y
                self.climb_phase = "climbing"
                self.facing = self.climb_side
                return
            step = speed * dt
            self.center_x += (dx / dist) * step
            self.feet_y += (dy / dist) * step
            if abs(dx) > 3.0:
                self.facing = 1 if dx > 0 else -1
        else:
            # Scramble straight up the screen edge!
            climb_speed = cfg.CLIMB_SPEED_LPX * self.pixel_size
            self.feet_y -= climb_speed * dt
            if self.feet_y <= self.climb_target_y or self.state_time >= self.state_duration:
                self.feet_y = max(self.feet_y, self.climb_target_y)
                # Push off the wall inward and parachute across the desktop!
                inward = -self.climb_side
                self.facing = inward
                self.center_x += inward * 24.0
                self._start_drop(initial_vx=inward * 48.0 * self.pixel_size)

    def _tick_window_hop(self, dt: float) -> None:
        prog = min(1.0, self.state_time / max(0.1, self.state_duration))
        self.jump_arc = math.sin(prog * math.pi)
        self.center_x = self.hop_start_x + (self.target_x - self.hop_start_x) * prog
        linear_y = self.hop_start_y + (self.target_y - self.hop_start_y) * prog
        self.feet_y = linear_y - self.jump_arc * self.hop_peak_height

        if prog >= 1.0:
            self.center_x = self.target_x
            self.feet_y = self.target_y
            self.jump_arc = 0.0
            if self.hop_target_surface is not None:
                self._touch_down(self.hop_target_surface)
                self.hop_target_surface = None
            else:
                self._enter_idle()

    def _tick_bug_hunt(self, dt: float) -> None:
        if not self.bug_squashed:
            speed = cfg.BUG_CHASE_SPEED_LPX * self.pixel_size
            if self.free_roam:
                left, top, right, bottom = self._work_bounds()
                nx = self.center_x + self.bug_dir_x * speed * dt
                ny = self.feet_y + self.bug_dir_y * speed * dt
                # Bounce gently off screen edges during the chase
                if nx < left or nx > right:
                    self.bug_dir_x *= -1.0
                    self.facing = 1 if self.bug_dir_x >= 0 else -1
                    nx = max(float(left), min(float(right), nx))
                if ny < top or ny > bottom:
                    self.bug_dir_y *= -1.0
                    ny = max(float(top), min(float(bottom), ny))
                self.center_x = nx
                self.feet_y = ny
                # Gradually close the gap to catch the bug!
                dist = math.hypot(self.bug_offset_x, self.bug_offset_y)
                next_dist = max(8.0, dist - 8.5 * dt)
                self.bug_offset_x = self.bug_dir_x * next_dist
                self.bug_offset_y = self.bug_dir_y * (next_dist * 0.65)
                if next_dist <= 9.0 or self.state_time >= 2.7:
                    self.bug_squashed = True
                    self.bug_offset_x = float(self.facing * 9.0)
                    self.bug_offset_y = 0.0
                    self.state_time = max(self.state_time, self.state_duration - 1.35)
            else:
                surf = self._ensure_surface()
                margin = 14 * self.pixel_size
                next_x = self.center_x + self.facing * speed * dt
                if surf.left + margin <= next_x <= surf.right - margin:
                    self.center_x = next_x
                self.bug_offset_x -= self.facing * (10.5 * dt)
                if abs(self.bug_offset_x) <= 9.0 or self.state_time >= 2.7:
                    self.bug_squashed = True
                    self.bug_offset_x = float(self.facing * 9.0)
                    self.state_time = max(self.state_time, self.state_duration - 1.35)
        else:
            if self.state_time >= self.state_duration:
                self._enter_idle()

    def snapshot(self) -> RenderState:
        return RenderState(
            state=self.state,
            state_time=self.state_time,
            state_duration=self.state_duration,
            total_time=self.total_time,
            facing=self.facing,
            is_blinking=self.is_blinking,
            look_dir=self.look_dir,
            drag_sway=self.drag_sway,
            pet_timer=self.pet_timer,
            bug_offset_x=self.bug_offset_x,
            bug_offset_y=self.bug_offset_y,
            bug_squashed=self.bug_squashed,
            climb_side=self.climb_side,
            jump_arc=self.jump_arc,
            on_ground=self.state not in ("grabbed", "falling", "parachute", "climb_edge", "window_hop"),
            paused=self.paused,
        )
