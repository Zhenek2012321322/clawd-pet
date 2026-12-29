"""Real-time autonomous behavior, train-jump window physics, rich reactions, audio vibe, and opt-in chaos."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from . import chaos_actions as chaos
from . import config as cfg
from .audio_monitor import SystemAudioMonitor
from .sprites import RenderState
from .win_surfaces import (
    Surface,
    find_surface_below,
    get_cursor_pos,
    get_monitor_for_point,
    get_primary_work_area,
    get_window_ledge_fast,
    get_window_ledges,
    refresh_window_surface,
)


# Weighted autonomous scenes when free_roam is enabled (active across the entire screen!)
FREE_ROAM_WEIGHTS: list[tuple[str, float]] = [
    ("roam", 3.6),
    ("bug_hunt", 1.7),
    ("curious_approach", 1.6),
    ("climb_edge", 1.4),
    ("window_hop", 1.4),
    ("rocket", 1.1),
    ("walk", 1.4),
    ("coding", 1.2),
    ("error_fix", 1.0),
    ("terminal", 1.0),
    ("pizza", 0.9),
    ("gaming", 0.9),
    ("reading", 0.9),
    ("juggle", 0.9),
    ("fishing", 0.8),
    ("dance", 0.9),
    ("coffee", 0.8),
    ("sunglasses", 0.8),
    ("headphones", 0.8),
    ("rain_umbrella", 0.7),
    ("look_around", 0.6),
    # Rich emotional moments
    ("excited", 0.8),
    ("love", 0.7),
    ("laugh", 0.7),
    ("confused", 0.7),
    ("shy", 0.6),
    ("angry", 0.5),
    ("yawn", 0.6),
    ("sleep", 0.45),
]

# Weighted autonomous scenes when restricted to taskbar / window edges only
SURFACE_ONLY_WEIGHTS: list[tuple[str, float]] = [
    ("walk", 2.8),
    ("bug_hunt", 1.5),
    ("window_hop", 1.5),
    ("rocket", 1.0),
    ("coding", 1.3),
    ("error_fix", 1.0),
    ("terminal", 1.0),
    ("pizza", 0.9),
    ("gaming", 0.9),
    ("reading", 0.9),
    ("juggle", 0.9),
    ("fishing", 0.9),
    ("dance", 0.9),
    ("coffee", 0.8),
    ("sunglasses", 0.8),
    ("headphones", 0.8),
    ("rain_umbrella", 0.8),
    ("look_around", 0.7),
    ("excited", 0.8),
    ("love", 0.7),
    ("laugh", 0.7),
    ("confused", 0.7),
    ("shy", 0.6),
    ("angry", 0.5),
    ("yawn", 0.6),
    ("sleep", 0.5),
]

ACTIVE_SCENES = [
    "roam",
    "coding",
    "coffee",
    "pizza",
    "gaming",
    "reading",
    "juggle",
    "fishing",
    "rocket",
    "terminal",
    "error_fix",
    "bug_hunt",
    "sunglasses",
    "headphones",
    "dance",
    "rain_umbrella",
    "climb_edge",
    "love",
    "angry",
    "confused",
    "shy",
    "excited",
    "yawn",
    "laugh",
    "dizzy",
]


@dataclass
class PetController:
    """Drives Clawd's position, train-jump window physics, rich reactions, and opt-in chaos."""

    pixel_size: int = cfg.SCALE_PRESETS[cfg.DEFAULT_SCALE].pixel_size
    dock_to_windows: bool = True
    free_roam: bool = True
    paused: bool = False
    own_hwnd: int = 0

    # Opt-in experimental dangerous settings (ALL STRICTLY OFF by default!)
    allow_typing: bool = False
    allow_clicking: bool = False
    allow_close_windows: bool = False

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
    _pending_after_landing: str | None = None

    # 2D roaming / climbing / window-hop / rocket targets
    target_x: float = 0.0
    target_y: float = 0.0
    hop_start_x: float = 0.0
    hop_start_y: float = 0.0
    hop_peak_height: float = 90.0
    hop_target_surface: Surface | None = None
    climb_side: int = 1
    climb_phase: str = "approach"
    climb_target_y: float = 200.0
    jump_arc: float = 0.0
    rocket_target_y: float = 140.0

    # Parachute, surface & per-frame window delta tracking ("train jump" physics)
    drop_start_y: float = 0.0
    parachute_anchor_x: float = 0.0
    target_surface: Surface | None = None
    current_surface: Surface | None = None
    _tracked_win_top: int | None = None
    _tracked_win_left: int | None = None
    _z_occlusion_accum: float = 0.0

    # Audio reaction & loud-spike startle state
    audio_monitor: SystemAudioMonitor = field(default_factory=SystemAudioMonitor)
    audio_peak: float = 0.0
    _prev_audio_peak: float = 0.0
    _audio_poll_accum: float = 0.0
    _music_react_cooldown: float = 8.0
    _startle_cooldown: float = 15.0
    _music_triggered_scene: bool = False

    # AFK user cursor activity tracker
    _last_cursor_pos: tuple[int, int] | None = None
    _cursor_idle_sec: float = 0.0
    _afk_poll_accum: float = 0.0

    # Opt-in chaos action timers & queues
    _chaos_check_accum: float = 0.0
    _type_cooldown: float = 6.0
    _click_cooldown: float = 8.0
    _close_cooldown: float = 14.0
    _pending_type_chars: list[str] = field(default_factory=list)
    _type_char_timer: float = 0.0
    _pending_click_pos: tuple[int, int] | None = None
    _did_click_this_scene: bool = False
    _pending_close_hwnd: int = 0
    _did_close_this_scene: bool = False

    # Blinking & micro-expressions
    is_blinking: bool = False
    blink_timer: float = 0.0
    next_blink_in: float = 2.4
    look_dir: int = 0

    # Drag, throw momentum, shake-to-dizzy, petting & spam-click reactions
    drag_sway: float = 0.0
    _drag_vx: float = 0.0
    _last_drag_dir: int = 0
    _shake_count: int = 0
    _shake_decay_timer: float = 0.0
    pet_timer: float = 0.0
    pet_cooldown: float = 0.0
    pet_accum_motion: float = 0.0
    _pet_streak: int = 0
    _recent_click_times: list[float] = field(default_factory=list)

    # Bug hunt mini-scene state (supports 2D chase!)
    bug_offset_x: float = 16.0
    bug_offset_y: float = 0.0
    bug_dir_x: float = 1.0
    bug_dir_y: float = 0.0
    bug_squashed: bool = False

    def __post_init__(self) -> None:
        self.reset_to_taskbar()
        self.state_duration = random.uniform(0.8, 1.5)

    def shutdown(self) -> None:
        self.audio_monitor.close()

    def reset_to_taskbar(self) -> None:
        """Place Clawd safely on the primary monitor's taskbar work area."""
        area = get_primary_work_area()
        margin = 140
        min_x = area.left + margin
        max_x = max(min_x, area.right - margin)
        self.center_x = float(random.randint(min_x, max_x))
        self.feet_y = float(area.bottom)
        self._set_surface(
            Surface(
                left=area.left,
                right=area.right,
                y=area.bottom,
                is_taskbar=True,
                hwnd=0,
            )
        )
        self.vx = 0.0
        self.vy = 0.0
        self._pending_after_landing = None
        self._enter_idle()

    def _set_surface(self, surf: Surface | None) -> None:
        self.current_surface = surf
        if surf is not None and not surf.is_taskbar and surf.hwnd:
            self._tracked_win_top = surf.y
            self._tracked_win_left = surf.left
        else:
            self._tracked_win_top = None
            self._tracked_win_left = None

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

    def set_allow_typing(self, enabled: bool) -> None:
        self.allow_typing = bool(enabled)
        if not self.allow_typing:
            self._pending_type_chars.clear()
        else:
            self._type_cooldown = random.uniform(3.0, 8.0)

    def set_allow_clicking(self, enabled: bool) -> None:
        self.allow_clicking = bool(enabled)
        if not self.allow_clicking:
            self._pending_click_pos = None
        else:
            self._click_cooldown = random.uniform(4.0, 9.0)

    def set_allow_close_windows(self, enabled: bool) -> None:
        self.allow_close_windows = bool(enabled)
        if not self.allow_close_windows:
            self._pending_close_hwnd = 0
        else:
            self._close_cooldown = random.uniform(5.0, 11.0)

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    # --- Window placement helper ---
    def window_top_left(self) -> tuple[int, int]:
        wx = int(round(self.center_x - cfg.CENTER_X * self.pixel_size))
        wy = int(round(self.feet_y - cfg.FOOT_Y * self.pixel_size))
        return wx, wy

    def _work_bounds(self) -> tuple[int, int, int, int]:
        mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
        pad_x = max(28, 22 * self.pixel_size)
        pad_top = max(84, 58 * self.pixel_size)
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
        self._music_triggered_scene = False

    def trigger_scene(self, scene_name: str) -> None:
        if self.state in ("grabbed", "falling", "parachute"):
            return
        if scene_name == "parachute_drop":
            self._trigger_self_parachute()
            return
        self._start_scene(scene_name)

    def _trigger_self_parachute(self) -> None:
        left, top, right, bottom = self._work_bounds()
        if bottom - self.feet_y < 140:
            self.feet_y = float(random.randint(top + 20, top + max(40, (bottom - top) // 3)))
            self.center_x = float(max(left + 40, min(right - 40, int(self.center_x))))
        self._set_surface(None)
        self._start_drop()

    def trigger_random_scene(self) -> None:
        choices = [s for s in ACTIVE_SCENES if s != self.last_scene]
        self._start_scene(random.choice(choices))

    def _pick_next_autonomous_scene(self) -> None:
        # When user has been AFK for >75s, Clawd gets cozy and sleepy/focused!
        if self._cursor_idle_sec >= 75.0 and random.random() < 0.45:
            cozy = random.choice(("yawn", "sleep", "coding", "reading", "fishing"))
            self._start_scene(cozy)
            return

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
        self._music_triggered_scene = False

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
        elif name == "rocket":
            self._init_rocket()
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
        elif name == "pizza":
            self.state_duration = random.uniform(3.6, 5.0)
            self.facing = 1
        elif name == "gaming":
            self.state_duration = random.uniform(4.2, 5.8)
        elif name == "reading":
            self.state_duration = random.uniform(4.4, 5.8)
        elif name == "juggle":
            self.state_duration = random.uniform(3.8, 5.2)
        elif name == "fishing":
            self.state_duration = random.uniform(4.6, 6.0)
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
            self.state_duration = random.uniform(4.2, 6.2)
        elif name == "dance":
            self.state_duration = random.uniform(3.4, 5.0)
        elif name == "rain_umbrella":
            self.state_duration = random.uniform(4.0, 5.4)
        elif name == "love":
            self.state_duration = random.uniform(2.8, 4.0)
        elif name == "angry":
            self.state_duration = random.uniform(2.6, 3.6)
        elif name == "confused":
            self.state_duration = random.uniform(2.4, 3.4)
        elif name == "shy":
            self.state_duration = random.uniform(2.5, 3.5)
        elif name == "excited":
            self.state_duration = random.uniform(2.4, 3.4)
        elif name == "yawn":
            self.state_duration = random.uniform(2.3, 3.0)
        elif name == "laugh":
            self.state_duration = random.uniform(2.4, 3.4)
        elif name == "dizzy":
            self.state_duration = random.uniform(2.6, 3.4)
        elif name == "startled":
            self.state_duration = 1.25
        elif name == "mischief_type":
            self.state_duration = 2.2
        elif name == "mischief_click":
            self.state_duration = 0.95
            self._did_click_this_scene = False
        elif name == "mischief_close_approach":
            self._set_surface(None)
            self.state_duration = 5.0
        elif name == "mischief_close":
            self.state_duration = 1.15
            self._did_close_this_scene = False
        elif name == "hop_react":
            self.state_duration = 0.60
        elif name == "wave_react":
            self.state_duration = 1.35
        else:
            self._enter_idle()

    def _init_roam(self) -> None:
        self.state = "roam"
        self._set_surface(None)
        left, top, right, bottom = self._work_bounds()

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

        side = -1 if self.center_x < cx else 1
        offset_x = side * max(72, 28 * self.pixel_size)
        offset_y = random.randint(-20, 35)
        tx = float(max(left, min(right, cx + offset_x)))
        ty = float(max(top, min(bottom, cy + offset_y)))

        self.state = "curious_approach"
        self._set_surface(None)
        self.target_x = tx
        self.target_y = ty
        self.facing = 1 if tx >= self.center_x else -1
        travel = math.hypot(tx - self.center_x, ty - self.feet_y)
        speed = cfg.ROAM_SPEED_LPX * self.pixel_size * 1.1
        self.state_duration = max(1.0, min(6.5, travel / max(1.0, speed) + 0.5))
        return True

    def _init_climb_edge(self) -> None:
        left, top, right, bottom = self._work_bounds()
        dist_left = abs(self.center_x - left)
        dist_right = abs(right - self.center_x)
        if random.random() < 0.65:
            self.climb_side = -1 if dist_left <= dist_right else 1
        else:
            self.climb_side = random.choice((-1, 1))

        self.state = "climb_edge"
        self._set_surface(None)
        self.climb_phase = "approach"
        self.target_x = float(left if self.climb_side < 0 else right)
        self.target_y = float(min(bottom, max(self.feet_y, top + int((bottom - top) * 0.65))))
        self.climb_target_y = float(
            random.randint(top + 10, top + max(40, int((bottom - top) * 0.42)))
        )
        self.facing = 1 if self.target_x >= self.center_x else -1
        self.state_duration = 12.0

    def _init_rocket(self) -> None:
        """Fire mini pixel jetpack upward across the screen, then parachute back down!"""
        self.state = "rocket"
        self._set_surface(None)
        left, top, right, bottom = self._work_bounds()
        self.rocket_target_y = float(
            random.randint(top + 12, top + max(45, int((bottom - top) * 0.28)))
        )
        # Slight playful horizontal drift while jetpacking
        self.vx = random.choice((-1, 1)) * random.uniform(20.0, 48.0) * self.pixel_size
        self.facing = 1 if self.vx >= 0 else -1
        self.state_duration = 3.2

    def _init_window_hop(self) -> bool:
        if not self.dock_to_windows:
            return False
        ledges = get_window_ledges(own_hwnd=self.own_hwnd)
        cur_hwnd = self.current_surface.hwnd if self.current_surface else -1
        candidates = [s for s in ledges if s.hwnd != cur_hwnd and s.width >= 140]
        if not candidates:
            return False

        target = random.choice(candidates)
        pad = min(40, target.width // 4)
        tx = float(random.randint(target.left + pad, target.right - pad))
        ty = float(target.y)

        self.state = "window_hop"
        self._set_surface(None)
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
        self.state_duration = 4.6
        self.bug_squashed = False
        if self.free_roam:
            self._set_surface(None)
            left, top, right, bottom = self._work_bounds()
            angle = random.uniform(0.0, 2.0 * math.pi)
            dx = math.cos(angle)
            dy = math.sin(angle)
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
            self.bug_offset_x = self.bug_dir_x * 38.0
            self.bug_offset_y = self.bug_dir_y * 24.0
        else:
            surf = self._ensure_surface()
            room_right = surf.right - self.center_x
            room_left = self.center_x - surf.left
            self.facing = 1 if room_right >= room_left else -1
            self.bug_dir_x = float(self.facing)
            self.bug_dir_y = 0.0
            self.bug_offset_x = float(self.facing * 36)
            self.bug_offset_y = 0.0

    # --- User Interactions ---
    def on_pet_hover(self, motion_px: float) -> None:
        if self.state in ("grabbed", "falling", "parachute", "climb_edge", "window_hop", "rocket"):
            return
        self.pet_accum_motion += motion_px
        if self.pet_cooldown <= 0.0 and self.pet_accum_motion >= cfg.PET_MOTION_THRESHOLD_PX:
            self.pet_timer = 1.8
            self.pet_cooldown = cfg.PET_COOLDOWN_SEC
            self.pet_accum_motion = 0.0
            self._pet_streak += 1
            # Long affectionate petting triggers full heart-eyes love mode!
            if self._pet_streak >= 2 and self.state in ("idle", "walk", "roam", "look_around"):
                self._pet_streak = 0
                self._start_scene("love")

    def on_hover_enter(self) -> None:
        if self.state in ("grabbed", "falling", "parachute", "climb_edge", "window_hop", "rocket"):
            return
        if self.pet_cooldown <= 0.0 and self.state in ("idle", "walk", "roam", "look_around"):
            self.pet_timer = 1.6
            self.pet_cooldown = cfg.PET_COOLDOWN_SEC

    def on_single_click(self) -> None:
        if self.state in ("grabbed", "falling", "parachute", "window_hop", "rocket"):
            return
        # Track rapid click spam -> tickled laugh or grumpy angry!
        now = self.total_time
        self._recent_click_times = [t for t in self._recent_click_times if now - t <= 2.4]
        self._recent_click_times.append(now)

        if len(self._recent_click_times) >= 4:
            self._recent_click_times.clear()
            self._start_scene(random.choice(("laugh", "angry", "dizzy")))
            return

        reaction = random.choice(
            (
                "hop_react",
                "wave_react",
                "sunglasses",
                "terminal",
                "love",
                "excited",
                "laugh",
                "shy",
                "confused",
                "juggle",
            )
        )
        self._start_scene(reaction)

    def on_double_click(self) -> None:
        if self.state in ("grabbed", "falling", "parachute", "window_hop", "rocket"):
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
        self._drag_vx = 0.0
        self._last_drag_dir = 0
        self._shake_count = 0
        self._shake_decay_timer = 0.0
        self._set_surface(None)
        self.pet_timer = 0.0
        self._pending_type_chars.clear()
        self._pending_click_pos = None
        self._pending_close_hwnd = 0

    def on_grab_move(self, new_center_x: float, new_feet_y: float, dt: float) -> None:
        dx = new_center_x - self.center_x
        self.center_x = new_center_x
        self.feet_y = new_feet_y

        # Track smooth throw velocity & detect rapid shaking (triggers dizzy!)
        inst_vx = dx / max(0.012, dt)
        self._drag_vx = self._drag_vx * 0.55 + inst_vx * 0.45

        if abs(dx) >= 10.0:
            cur_dir = 1 if dx > 0 else -1
            if self._last_drag_dir != 0 and cur_dir != self._last_drag_dir:
                self._shake_count += 1
                self._shake_decay_timer = 0.55
            self._last_drag_dir = cur_dir

        target_sway = max(-1.0, min(1.0, -dx / max(4.0, 12.0 * self.pixel_size / 3.0)))
        blend = min(1.0, dt * 14.0)
        self.drag_sway += (target_sway - self.drag_sway) * blend

    def on_grab_release(self) -> None:
        # If shaken vigorously while held, Clawd will get dizzy upon landing!
        if self._shake_count >= 4:
            self._pending_after_landing = "dizzy"
        self._shake_count = 0

        # Preserve throw momentum if user tossed Clawd sideways!
        throw_vx = 0.0
        if abs(self._drag_vx) >= 180.0:
            throw_vx = max(-520.0, min(520.0, self._drag_vx * 0.55))
        self._drag_vx = 0.0
        self._start_drop(initial_vx=throw_vx)

    def _start_drop(self, initial_vx: float = 0.0) -> None:
        surf = find_surface_below(
            int(self.center_x),
            int(self.feet_y),
            own_hwnd=self.own_hwnd,
            include_windows=self.dock_to_windows,
            tolerance_above=8,
        )
        drop_dist_px = surf.y - self.feet_y
        min_drop_px = cfg.PARACHUTE_MIN_DROP_LPX * self.pixel_size

        if drop_dist_px <= min_drop_px and abs(initial_vx) < 120.0:
            self.feet_y = float(surf.y)
            self._set_surface(surf)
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
        self._set_surface(None)

    def _ensure_surface(self) -> Surface:
        if self.current_surface is not None:
            return self.current_surface
        mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
        surf = Surface(left=mon.left, right=mon.right, y=mon.bottom, is_taskbar=True, hwnd=0)
        self._set_surface(surf)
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
            if self._shake_decay_timer > 0.0:
                self._shake_decay_timer -= dt
                if self._shake_decay_timer <= 0.0:
                    self._shake_count = 0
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
                follow = self._pending_after_landing
                self._pending_after_landing = None
                if follow:
                    self._start_scene(follow)
                else:
                    self._enter_idle()
            return

        if self.paused:
            return

        self.state_time += dt

        # Per-frame (30 FPS) train-jump window physics check — ZERO teleportation!
        if not self._check_docked_window_physics(dt):
            return

        # Poll Windows audio meter (~10 Hz) for music vibe & loud-spike startle
        self._tick_audio_reaction(dt)

        # Track AFK cursor movement so Clawd gets sleepy when idle & waves on return
        self._tick_afk_cursor(dt)

        # Opt-in experimental dangerous mischief actions (strictly skipped when all OFF!)
        if self.allow_typing or self.allow_clicking or self.allow_close_windows:
            self._tick_opt_in_chaos(dt)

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
        elif self.state == "rocket":
            self._tick_rocket(dt)
        elif self.state == "window_hop":
            self._tick_window_hop(dt)
        elif self.state == "bug_hunt":
            self._tick_bug_hunt(dt)
        elif self.state == "mischief_type":
            self._tick_mischief_type(dt)
        elif self.state == "mischief_click":
            self._tick_mischief_click()
        elif self.state == "mischief_close_approach":
            self._tick_mischief_close_approach(dt)
        elif self.state == "mischief_close":
            self._tick_mischief_close()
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

    def _tick_afk_cursor(self, dt: float) -> None:
        self._afk_poll_accum += dt
        if self._afk_poll_accum < 0.5:
            return
        step = self._afk_poll_accum
        self._afk_poll_accum = 0.0

        pos = get_cursor_pos()
        if pos is None:
            return
        if self._last_cursor_pos is None:
            self._last_cursor_pos = pos
            return

        moved = math.hypot(pos[0] - self._last_cursor_pos[0], pos[1] - self._last_cursor_pos[1])
        self._last_cursor_pos = pos

        if moved >= 12.0:
            was_afk = self._cursor_idle_sec >= 75.0
            self._cursor_idle_sec = 0.0
            # Welcome user back if Clawd was napping during long AFK!
            if was_afk and self.state in ("sleep", "yawn", "idle"):
                self._start_scene(random.choice(("wave_react", "excited")))
        else:
            self._cursor_idle_sec = min(600.0, self._cursor_idle_sec + step)

    def _check_docked_window_physics(self, dt: float) -> bool:
        """Train-jump window physics on EVERY frame (30 FPS)."""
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

        fresh = get_window_ledge_fast(surf.hwnd)
        if fresh is None:
            if random.random() < 0.45:
                self._pending_after_landing = "confused"
            self._start_drop()
            return False

        prev_top = self._tracked_win_top if self._tracked_win_top is not None else surf.y
        dy = fresh.y - prev_top

        # 1. Window pulled DOWN -> stay in mid-air and fall immediately (train jump!)
        if dy > 3:
            if random.random() < 0.50:
                self._pending_after_landing = random.choice(("confused", "angry"))
            self._start_drop()
            return False

        # 2. Window pulled LEFT / RIGHT out from under Clawd's feet -> stay at world X and fall!
        if self.center_x < fresh.left + 4 or self.center_x > fresh.right - 4:
            if random.random() < 0.50:
                self._pending_after_landing = random.choice(("confused", "angry"))
            self._start_drop()
            return False

        # 3. Window pushed UP -> smoothly ride roof upward (sharp flick launches him!)
        if dy < 0:
            self.feet_y = float(fresh.y)
            if dy <= -18:
                self.feet_y -= 32.0
                if random.random() < 0.50:
                    self._pending_after_landing = "dizzy"
                self._start_drop()
                return False

        self.current_surface = fresh
        self._tracked_win_top = fresh.y
        self._tracked_win_left = fresh.left

        self._z_occlusion_accum += dt
        if self._z_occlusion_accum >= 0.35:
            self._z_occlusion_accum = 0.0
            visible = refresh_window_surface(surf.hwnd, int(self.center_x), own_hwnd=self.own_hwnd)
            if visible is None:
                self._start_drop()
                return False

        return True

    def _tick_audio_reaction(self, dt: float) -> None:
        self._music_react_cooldown = max(0.0, self._music_react_cooldown - dt)
        self._startle_cooldown = max(0.0, self._startle_cooldown - dt)
        self._audio_poll_accum += dt
        if self._audio_poll_accum < 0.10:
            return
        poll_dt = self._audio_poll_accum
        self._audio_poll_accum = 0.0

        peak, is_music = self.audio_monitor.poll(poll_dt)
        prev = self._prev_audio_peak
        self._prev_audio_peak = peak
        self.audio_peak = peak

        # Occasional startled jump on sudden loud sound spike after silence!
        if (
            prev < 0.035
            and peak >= 0.38
            and self._startle_cooldown <= 0.0
            and self.state in ("idle", "sleep", "reading", "coffee", "fishing")
        ):
            self._startle_cooldown = random.uniform(25.0, 55.0)
            if random.random() < 0.35:
                self._start_scene("startled")
                return

        if self._music_triggered_scene and not is_music and self.state in ("headphones", "dance"):
            self.state_duration = min(self.state_duration, self.state_time + 1.2)
            return

        # Natural probability check — Clawd does NOT always react to music!
        if (
            is_music
            and self._music_react_cooldown <= 0.0
            and self.state in ("idle", "walk", "roam", "look_around")
        ):
            self._music_react_cooldown = random.uniform(22.0, 50.0)
            if random.random() < 0.38:
                vibe = random.choices(("headphones", "dance", "excited"), weights=(3.0, 2.0, 1.0), k=1)[0]
                self._start_scene(vibe)
                self.state_duration = random.uniform(5.2, 8.2)
                self._music_triggered_scene = True

    def _tick_opt_in_chaos(self, dt: float) -> None:
        """Rare, playful opt-in typing, clicking, or window-closing when explicitly enabled."""
        self._type_cooldown = max(0.0, self._type_cooldown - dt)
        self._click_cooldown = max(0.0, self._click_cooldown - dt)
        self._close_cooldown = max(0.0, self._close_cooldown - dt)

        self._chaos_check_accum += dt
        if self._chaos_check_accum < 1.2:
            return
        self._chaos_check_accum = 0.0

        if self.state not in ("idle", "roam", "walk", "coding", "terminal"):
            return

        # 1. Playful typing in nearby active input fields (not always!)
        if self.allow_typing and self._type_cooldown <= 0.0:
            caret = chaos.find_nearby_input_caret(self.center_x, self.feet_y, own_hwnd=self.own_hwnd)
            if caret is not None:
                self._type_cooldown = random.uniform(22.0, 48.0)
                if random.random() < 0.42:
                    snippet = chaos.pick_playful_snippet()
                    self._pending_type_chars = list(snippet)
                    self._type_char_timer = 0.18
                    self._start_scene("mischief_type")
                    self.state_duration = max(1.6, len(snippet) * 0.12 + 0.8)
                    return

        # 2. Playful button poke near Clawd (not always!)
        if self.allow_clicking and self._click_cooldown <= 0.0:
            btn = chaos.find_nearby_button(self.center_x, self.feet_y, own_hwnd=self.own_hwnd)
            if btn is not None:
                self._click_cooldown = random.uniform(26.0, 58.0)
                if random.random() < 0.36:
                    self._pending_click_pos = btn
                    self._start_scene("mischief_click")
                    return

        # 3. Playful polite window close (not always — approaches [X], slaps it, parachutes & laughs!)
        if self.allow_close_windows and self._close_cooldown <= 0.0:
            target = chaos.find_closable_window(own_hwnd=self.own_hwnd)
            if target is not None:
                self._close_cooldown = random.uniform(42.0, 90.0)
                if random.random() < 0.32:
                    hwnd, cx_btn, cy_btn = target
                    left, top, right, bottom = self._work_bounds()
                    self._pending_close_hwnd = hwnd
                    self.target_x = float(max(left, min(right, cx_btn - 24)))
                    self.target_y = float(max(top, min(bottom, cy_btn + 8)))
                    self._set_surface(None)
                    self._start_scene("mischief_close_approach")
                    return

    def _tick_mischief_type(self, dt: float) -> None:
        if not self.allow_typing:
            self._pending_type_chars.clear()
            self._enter_idle()
            return
        if self._pending_type_chars:
            self._type_char_timer -= dt
            if self._type_char_timer <= 0.0:
                ch = self._pending_type_chars.pop(0)
                chaos.send_unicode_char(ch)
                self._type_char_timer = random.uniform(0.08, 0.15)
        if self.state_time >= self.state_duration and not self._pending_type_chars:
            self._enter_idle()

    def _tick_mischief_click(self) -> None:
        if not self.allow_clicking:
            self._pending_click_pos = None
            self._enter_idle()
            return
        if not self._did_click_this_scene and self.state_time >= 0.25:
            self._did_click_this_scene = True
            if self._pending_click_pos is not None:
                bx, by = self._pending_click_pos
                self._pending_click_pos = None
                chaos.click_screen_point_dip(bx, by)
        if self.state_time >= self.state_duration:
            self._enter_idle()

    def _tick_mischief_close_approach(self, dt: float) -> None:
        if not self.allow_close_windows or not self._pending_close_hwnd:
            self._pending_close_hwnd = 0
            self._enter_idle()
            return

        dx = self.target_x - self.center_x
        dy = self.target_y - self.feet_y
        dist = math.hypot(dx, dy)
        speed = cfg.ROAM_SPEED_LPX * self.pixel_size * 1.25

        if dist <= max(12.0, speed * dt * 1.2) or self.state_time >= self.state_duration:
            self.center_x = self.target_x
            self.feet_y = self.target_y
            self.facing = 1
            self._start_scene("mischief_close")
            return

        step = speed * dt
        self.center_x += (dx / dist) * step
        self.feet_y += (dy / dist) * step
        if abs(dx) > 3.0:
            self.facing = 1 if dx > 0 else -1

    def _tick_mischief_close(self) -> None:
        if not self.allow_close_windows:
            self._pending_close_hwnd = 0
            self._enter_idle()
            return
        if not self._did_close_this_scene and self.state_time >= 0.42:
            self._did_close_this_scene = True
            hwnd = self._pending_close_hwnd
            self._pending_close_hwnd = 0
            if hwnd:
                chaos.close_window_politely(hwnd, own_hwnd=self.own_hwnd)
        if self.state_time >= self.state_duration:
            # Giggle victoriously after parachuting down!
            self._pending_after_landing = "laugh"
            self._start_drop(initial_vx=-30.0 * self.pixel_size)

    def _tick_rocket(self, dt: float) -> None:
        """Zoom upward with roaring pixel jetpack, then deploy parachute at peak!"""
        left, top, right, _ = self._work_bounds()
        climb_speed = cfg.ROCKET_SPEED_LPX * self.pixel_size
        self.feet_y -= climb_speed * dt
        self.center_x += self.vx * dt

        if self.center_x <= left:
            self.center_x = float(left)
            self.vx = abs(self.vx)
            self.facing = 1
        elif self.center_x >= right:
            self.center_x = float(right)
            self.vx = -abs(self.vx)
            self.facing = -1

        if self.feet_y <= max(float(top), self.rocket_target_y) or self.state_time >= self.state_duration:
            self.feet_y = max(float(top), self.feet_y)
            self._start_drop(initial_vx=self.vx * 0.5)

    def _tick_falling(self, dt: float) -> None:
        self.vy = min(
            cfg.MAX_FREEFALL_SPEED_LPX * self.pixel_size,
            self.vy + cfg.GRAVITY_LPX * self.pixel_size * dt,
        )
        self.center_x += self.vx * dt
        self.feet_y += self.vy * dt

        # Bounce playfully off screen edges if thrown!
        left, _, right, _ = self._work_bounds()
        if self.center_x <= left:
            self.center_x = float(left)
            self.vx = abs(self.vx) * 0.65
        elif self.center_x >= right:
            self.center_x = float(right)
            self.vx = -abs(self.vx) * 0.65

        surf = find_surface_below(
            int(self.center_x),
            int(self.feet_y),
            own_hwnd=self.own_hwnd,
            include_windows=self.dock_to_windows,
            tolerance_above=10,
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
        self._set_surface(surf)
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
            mon = get_monitor_for_point(int(self.center_x), int(self.feet_y))
            if abs(self.feet_y - mon.bottom) <= 14:
                self.feet_y = float(mon.bottom)
                self._set_surface(
                    Surface(left=mon.left, right=mon.right, y=mon.bottom, is_taskbar=True, hwnd=0)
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
            greeting = random.choice(
                ("wave_react", "terminal", "hop_react", "excited", "love", "confused", "juggle")
            )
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
            climb_speed = cfg.CLIMB_SPEED_LPX * self.pixel_size
            self.feet_y -= climb_speed * dt
            if self.feet_y <= self.climb_target_y or self.state_time >= self.state_duration:
                self.feet_y = max(self.feet_y, self.climb_target_y)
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
                fresh = get_window_ledge_fast(self.hop_target_surface.hwnd)
                if (
                    fresh is not None
                    and fresh.left <= self.center_x <= fresh.right
                    and abs(fresh.y - self.feet_y) <= 24
                ):
                    self._touch_down(fresh)
                else:
                    self._start_drop()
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
                if nx < left or nx > right:
                    self.bug_dir_x *= -1.0
                    self.facing = 1 if self.bug_dir_x >= 0 else -1
                    nx = max(float(left), min(float(right), nx))
                if ny < top or ny > bottom:
                    self.bug_dir_y *= -1.0
                    ny = max(float(top), min(float(bottom), ny))
                self.center_x = nx
                self.feet_y = ny
                dist = math.hypot(self.bug_offset_x, self.bug_offset_y)
                next_dist = max(16.0, dist - 17.0 * dt)
                self.bug_offset_x = self.bug_dir_x * next_dist
                self.bug_offset_y = self.bug_dir_y * (next_dist * 0.65)
                if next_dist <= 18.0 or self.state_time >= 2.7:
                    self.bug_squashed = True
                    self.bug_offset_x = float(self.facing * 18.0)
                    self.bug_offset_y = 0.0
                    self.state_time = max(self.state_time, self.state_duration - 1.35)
            else:
                surf = self._ensure_surface()
                margin = 24 * self.pixel_size
                next_x = self.center_x + self.facing * speed * dt
                if surf.left + margin <= next_x <= surf.right - margin:
                    self.center_x = next_x
                self.bug_offset_x -= self.facing * (21.0 * dt)
                if abs(self.bug_offset_x) <= 18.0 or self.state_time >= 2.7:
                    self.bug_squashed = True
                    self.bug_offset_x = float(self.facing * 18.0)
                    self.state_time = max(self.state_time, self.state_duration - 1.35)
        else:
            if self.state_time >= self.state_duration:
                self._enter_idle()

    def snapshot(self) -> RenderState:
        render_state = "roam" if self.state == "mischief_close_approach" else self.state
        return RenderState(
            state=render_state,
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
            audio_peak=self.audio_peak,
            on_ground=self.state
            not in ("grabbed", "falling", "parachute", "climb_edge", "window_hop", "rocket"),
            paused=self.paused,
        )
