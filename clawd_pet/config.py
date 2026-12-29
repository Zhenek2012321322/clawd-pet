"""Configuration constants, scale presets, and behavior tuning for Clawd Pet."""

from dataclasses import dataclass


# Logical pixel grid dimensions (rendered crisp with integer nearest-neighbor scaling)
CANVAS_W = 64
CANVAS_H = 64

# Clawd's baseline foot Y inside the 64x64 logical grid (bottom row of feet = FOOT_Y)
# Leaves ~44 logical px above for parachute, raincloud, terminal bubble, Zzz, sparkles,
# and 4 logical px below for subtle drop shadow / squash room.
FOOT_Y = 60
CENTER_X = 32

# Animation / simulation tick rate
FPS = 30
FRAME_MS = int(1000 / FPS)


@dataclass(frozen=True)
class ScalePreset:
    key: str
    label_ru: str
    pixel_size: int  # Integer screen pixels per logical pixel

    @property
    def window_width(self) -> int:
        return CANVAS_W * self.pixel_size

    @property
    def window_height(self) -> int:
        return CANVAS_H * self.pixel_size


SCALE_PRESETS: dict[str, ScalePreset] = {
    "small": ScalePreset(key="small", label_ru="Маленький", pixel_size=2),
    "medium": ScalePreset(key="medium", label_ru="Средний", pixel_size=3),
    "large": ScalePreset(key="large", label_ru="Крупный", pixel_size=4),
}

DEFAULT_SCALE = "medium"

# Real-time idle pause range (seconds) between random scenes (lively pace!)
IDLE_MIN_SEC = 1.0
IDLE_MAX_SEC = 2.8

# Blink interval range (seconds)
BLINK_MIN_SEC = 1.8
BLINK_MAX_SEC = 4.2

# Physics constants (in logical pixels per second, scaled dynamically by pixel_size)
WALK_SPEED_LPX = 36.0
ROAM_SPEED_LPX = 44.0
CLIMB_SPEED_LPX = 34.0
BUG_CHASE_SPEED_LPX = 56.0
GRAVITY_LPX = 360.0
MAX_FREEFALL_SPEED_LPX = 210.0
PARACHUTE_TRIGGER_DELAY_SEC = 0.22
PARACHUTE_MIN_DROP_LPX = 18.0
PARACHUTE_DESCENT_SPEED_LPX = 46.0
PARACHUTE_SWAY_AMPLITUDE_LPX = 16.0
PARACHUTE_SWAY_FREQ_HZ = 0.65

# Mouse interaction thresholds
DRAG_THRESHOLD_PX = 5
PET_MOTION_THRESHOLD_PX = 36.0
PET_COOLDOWN_SEC = 2.2
