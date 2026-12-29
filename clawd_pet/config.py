"""Configuration constants, HD scale presets, and 60 FPS behavior tuning for Clawd Pet."""

from dataclasses import dataclass


# High-definition logical pixel grid (rendered crisp with integer nearest-neighbor scaling)
# Clawd is 36x24 logical px (exact 12x8 official Claude mascot unit grid at 3px/unit)
CANVAS_W = 128
CANVAS_H = 128

# Baseline foot Y inside the 128x128 logical grid (bottom row of feet = FOOT_Y)
# Leaves ~96 logical px above for HD parachute, raincloud, bubbles, sparkles,
# and 8 logical px below for subtle soft contact shadow & squash room.
FOOT_Y = 120
CENTER_X = 64

# Smooth 60 FPS animation & physics tick rate
FPS = 60
FRAME_MS = 16


@dataclass(frozen=True)
class ScalePreset:
    key: str
    label_ru: str
    pixel_size: int  # Integer screen pixels per HD logical pixel

    @property
    def window_width(self) -> int:
        return CANVAS_W * self.pixel_size

    @property
    def window_height(self) -> int:
        return CANVAS_H * self.pixel_size


SCALE_PRESETS: dict[str, ScalePreset] = {
    "small": ScalePreset(key="small", label_ru="Маленький (1x)", pixel_size=1),
    "medium": ScalePreset(key="medium", label_ru="Средний (2x)", pixel_size=2),
    "large": ScalePreset(key="large", label_ru="Крупный (3x)", pixel_size=3),
}

DEFAULT_SCALE = "medium"

# Real-time idle pause range (seconds) between random scenes (lively pace!)
IDLE_MIN_SEC = 1.0
IDLE_MAX_SEC = 2.8

# Blink interval range (seconds)
BLINK_MIN_SEC = 1.8
BLINK_MAX_SEC = 4.2

# Physics constants (in HD logical pixels per second, scaled dynamically by pixel_size)
WALK_SPEED_LPX = 56.0
ROAM_SPEED_LPX = 70.0
CLIMB_SPEED_LPX = 54.0
BUG_CHASE_SPEED_LPX = 88.0
ROCKET_SPEED_LPX = 148.0
GRAVITY_LPX = 560.0
MAX_FREEFALL_SPEED_LPX = 340.0
PARACHUTE_TRIGGER_DELAY_SEC = 0.22
PARACHUTE_MIN_DROP_LPX = 28.0
PARACHUTE_DESCENT_SPEED_LPX = 72.0
PARACHUTE_SWAY_AMPLITUDE_LPX = 24.0
PARACHUTE_SWAY_FREQ_HZ = 0.65

# Mouse interaction thresholds
DRAG_THRESHOLD_PX = 5
PET_MOTION_THRESHOLD_PX = 36.0
PET_COOLDOWN_SEC = 2.2
