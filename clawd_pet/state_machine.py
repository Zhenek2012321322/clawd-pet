"""Real-time autonomous behavior, physics, window docking, and user reactions."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from . import config as cfg
from .sprites import RenderState
from .win_surfaces import (
    Surface,
    find_surface_below,
    get_monitor_for_point,
    get_primary_work_area,
    refresh_window_surface,
)


# Weighted autonomous scenes played between calm idle pauses
SCENE_WEIGHTS: list[tuple[str, float]] = [
    ("walk", 2.4),
    ("look_around", 1.5),
    ("coding", 1.5),
    ("coffee", 1.2),
    ("terminal", 1.3),
    ("error_fix", 1.1),
    ("bug_hunt", 1.1),
    ("sunglasses", 1.0),
    ("headphones", 1.1),
    ("dance", 0.9),
    ("rain_umbrella", 0.9),
    ("sleep", 1.0),
]

ACTIVE_SCENES = [
    "coding",
    "coffee",
    "terminal",
    "error_fix",
    "bug_hunt",
    "sunglasses",
    "headphones",
    "dance",
    "rain_umbrella",
]


@dataclass
class PetController:
    """Drives Clawd's position, physics, state transitions, and reactions."""

    pixel_size: int = cfg.SCALE_PRESETS[cfg.DEFAULT_SCALE].pixel_size
    dock_to_windows: bool = True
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
    state_duration: float = 3.5
    total_time: float = 0.0
    last_scene: str = ""

    # Parachute & drop tracking
    drop_start_y: float = 0.0
    parachute_anchor_x: float = 0.0
    target_surface: Surface | None = None
    current_surface: Surface | None = None

    # Blinking & micro-expressions
    is_blinking: bool = False
    blink_timer: float = 0.0
    next_blink_in: float = 2.6
    look_dir: int = 0

    # Drag & petting
    drag_sway: float = 0.0
    pet_timer: float = 0.0
    pet_cooldown: float = 0.0
    pet_accum_motion: float = 0.0

    # Bug hunt mini-scene state
    bug_offset_x: float = 16.0
    bug_dir: int = 1
    bug_squashed: bool = False

    # Periodic window-surface validation timer
    _surface_check_accum: float = 0.0

    def __post_init__(self) -> None:
        self.reset_to_taskbar()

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
            # Gently drop with parachute down to the taskbar!
            self._start_drop()

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    # --- Window placement helper ---
    def window_top_left(self) -> tuple[int, int]:
        """Convert Clawd's feet-center world coords to the Qt window top-left."""
        wx = int(round(self.center_x - cfg.CENTER_X * self.pixel_size))
        wy = int(round(self.feet_y - cfg.FOOT_Y * self.pixel_size))
        return wx, wy

    # --- State Transitions ---
    def _enter_idle(self) -> None:
        self.state = "idle"
        self.state_time = 0.0
        self.state_duration = random.uniform(cfg.IDLE_MIN_SEC, cfg.IDLE_MAX_SEC)
        self.vx = 0.0
        self.vy = 0.0
        self.look_dir = 0

    def trigger_scene(self, scene_name: str) -> None:
        """Immediately start a specific animation scene (e.g. from menu or double-click)."""
        if self.state in ("grabbed", "falling", "parachute"):
            return
        self._start_scene(scene_name)

    def trigger_random_scene(self) -> None:
        """Start a random active scene (avoiding immediate repeat)."""
        choices = [s for s in ACTIVE_SCENES if s != self.last_scene]
        self._start_scene(random.choice(choices))

    def _pick_next_autonomous_scene(self) -> None:
        names = [n for n, _ in SCENE_WEIGHTS if n != self.last_scene]
        weights = [w for n, w in SCENE_WEIGHTS if n != self.last_scene]
        chosen = random.choices(names, weights=weights, k=1)[0]
        self._start_scene(chosen)

    def _start_scene(self, name: str) -> None:
        self.state = name
        self.state_time = 0.0
        self.last_scene = name
        self.vx = 0.0
        self.vy = 0.0
        self.look_dir = 0
        self.bug_squashed = False

        if name == "walk":
            self.state_duration = random.uniform(2.6, 5.8)
            surf = self._ensure_surface()
            # Bias away from edges so walks feel purposeful
            pad = 40 * self.pixel_size // 3
            if self.center_x <= surf.left + pad:
                self.facing = 1
            elif self.center_x >= surf.right - pad:
                self.facing = -1
            else:
                self.facing = random.choice((-1, 1))
        elif name == "look_around":
            self.state_duration = random.uniform(2.4, 3.4)
        elif name == "coding":
            self.state_duration = random.uniform(5.2, 6.8)
            self.facing = 1
        elif name == "sleep":
            self.state_duration = random.uniform(5.5, 8.5)
        elif name == "coffee":
            self.state_duration = random.uniform(4.2, 5.8)
            self.facing = 1
        elif name == "terminal":
            self.state_duration = random.uniform(3.4, 4.8)
        elif name == "error_fix":
            self.state_duration = 4.3
        elif name == "bug_hunt":
            self.state_duration = 4.8
            surf = self._ensure_surface()
            # Choose direction with room to chase
            room_right = surf.right - self.center_x
            room_left = self.center_x - surf.left
            self.facing = 1 if room_right >= room_left else -1
            self.bug_dir = self.facing
            self.bug_offset_x = float(self.facing * 18)
            self.bug_squashed = False
        elif name == "sunglasses":
            self.state_duration = random.uniform(3.4, 4.6)
        elif name == "headphones":
            self.state_duration = random.uniform(4.5, 6.2)
        elif name == "dance":
            self.state_duration = random.uniform(3.6, 4.8)
        elif name == "rain_umbrella":
            self.state_duration = random.uniform(4.6, 6.2)
        elif name == "hop_react":
            self.state_duration = 0.65
        elif name == "wave_react":
            self.state_duration = 1.45
        else:
            self._enter_idle()

    # --- User Interactions ---
    def on_pet_hover(self, motion_px: float) -> None:
        """React with ^ ^ eyes and floating heart when hovered / petted."""
        if self.state in ("grabbed", "falling", "parachute"):
            return
        self.pet_accum_motion += motion_px
        if self.pet_cooldown <= 0.0 and self.pet_accum_motion >= cfg.PET_MOTION_THRESHOLD_PX:
            self.pet_timer = 1.8
            self.pet_cooldown = cfg.PET_COOLDOWN_SEC
            self.pet_accum_motion = 0.0

    def on_hover_enter(self) -> None:
        """Gentle initial hover greeting if not on cooldown."""
        if self.state in ("grabbed", "falling", "parachute"):
            return
        if self.pet_cooldown <= 0.0 and self.state in ("idle", "walk", "look_around"):
            self.pet_timer = 1.6
            self.pet_cooldown = cfg.PET_COOLDOWN_SEC

    def on_single_click(self) -> None:
        """Random charming reaction to a regular left-click."""
        if self.state in ("grabbed", "falling", "parachute"):
            return
        reaction = random.choice(("hop_react", "wave_react", "sunglasses", "terminal"))
        self._start_scene(reaction)

    def on_double_click(self) -> None:
        """Immediately launch the laptop coding scene (or another active scene if coding)."""
        if self.state in ("grabbed", "falling", "parachute"):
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
        # Smooth pendulum sway opposite to drag motion
        target_sway = max(-1.0, min(1.0, -dx / max(4.0, 12.0 * self.pixel_size / 3.0)))
        blend = min(1.0, dt * 14.0)
        self.drag_sway += (target_sway - self.drag_sway) * blend

    def on_grab_release(self) -> None:
        self._start_drop()

    def _start_drop(self) -> None:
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
            # Released right near a surface -> gentle settle directly on it
            self.feet_y = float(surf.y)
            self.current_surface = surf
            self.state = "landing"
            self.state_time = 0.0
            self.state_duration = 0.34
            self.vy = 0.0
            self.vx = 0.0
            return

        # Released at height -> brief free-fall before popping the pixel parachute!
        self.state = "falling"
        self.state_time = 0.0
        self.state_duration = 10.0
        self.drop_start_y = self.feet_y
        self.vy = 20.0 * self.pixel_size
        self.vx = 0.0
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

        # Natural random blinking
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
            # Window closed, minimized, or covered — deploy parachute safely!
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
        self.feet_y += self.vy * dt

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

        # Deploy terracotta-cream pixel parachute after the brief freefall beat!
        if self.state_time >= cfg.PARACHUTE_TRIGGER_DELAY_SEC:
            self.state = "parachute"
            self.state_time = 0.0
            self.parachute_anchor_x = self.center_x
            self.vy = cfg.PARACHUTE_DESCENT_SPEED_LPX * self.pixel_size

    def _tick_parachute(self, dt: float) -> None:
        # Smooth controlled parachute descent + gentle sinusoidal sway
        descent = cfg.PARACHUTE_DESCENT_SPEED_LPX * self.pixel_size
        self.feet_y += descent * dt

        sway_amp = cfg.PARACHUTE_SWAY_AMPLITUDE_LPX * self.pixel_size
        sway_x = math.sin(self.state_time * 2.0 * math.pi * cfg.PARACHUTE_SWAY_FREQ_HZ) * sway_amp
        candidate_x = self.parachute_anchor_x + sway_x

        mon = get_monitor_for_point(int(candidate_x), int(self.feet_y))
        margin = 18 * self.pixel_size
        self.center_x = max(float(mon.left + margin), min(float(mon.right - margin), candidate_x))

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
        surf = self._ensure_surface()
        speed = cfg.WALK_SPEED_LPX * self.pixel_size
        self.center_x += self.facing * speed * dt

        margin = 12 * self.pixel_size
        hit_left = self.center_x <= surf.left + margin
        hit_right = self.center_x >= surf.right - margin

        if hit_left or hit_right:
            # If walking on an elevated window ledge, occasionally step off and parachute!
            if not surf.is_taskbar and random.random() < 0.30:
                self.center_x += self.facing * (margin + 6)
                self._start_drop()
                return
            self.center_x = float(surf.left + margin if hit_left else surf.right - margin)
            self.facing *= -1

        if self.state_time >= self.state_duration:
            self._enter_idle()

    def _tick_bug_hunt(self, dt: float) -> None:
        surf = self._ensure_surface()
        margin = 14 * self.pixel_size

        if not self.bug_squashed:
            # Chase the green pixel bug across the ledge
            speed = cfg.BUG_CHASE_SPEED_LPX * self.pixel_size
            next_x = self.center_x + self.facing * speed * dt
            if surf.left + margin <= next_x <= surf.right - margin:
                self.center_x = next_x
            # Bug closes in relative to Clawd as he catches up
            self.bug_offset_x -= self.facing * (10.5 * dt)
            if abs(self.bug_offset_x) <= 9.0 or self.state_time >= 2.8:
                self.bug_squashed = True
                self.bug_offset_x = float(self.facing * 9.0)
                self.state_time = max(self.state_time, self.state_duration - 1.45)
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
            bug_squashed=self.bug_squashed,
            on_ground=self.state not in ("grabbed", "falling", "parachute"),
            paused=self.paused,
        )
