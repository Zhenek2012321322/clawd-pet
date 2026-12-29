"""Pure pixel-art renderer for Clawd and all animations/props.

Every sprite is drawn onto the 64x64 logical PixelCanvas using integer pixel
coordinates and the Claude Code warm terracotta palette.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtGui import QIcon, QPixmap

from . import palette as pal
from .config import CANVAS_H, CANVAS_W, CENTER_X, FOOT_Y
from .pixel_canvas import PixelCanvas


@dataclass
class RenderState:
    """Immutable snapshot of Clawd's current visual animation state."""

    state: str = "idle"
    state_time: float = 0.0
    state_duration: float = 4.0
    total_time: float = 0.0
    facing: int = 1  # 1 = right, -1 = left
    is_blinking: bool = False
    look_dir: int = 0  # -1 = left, 0 = center, 1 = right
    drag_sway: float = 0.0  # -1..1 horizontal sway while grabbed
    pet_timer: float = 0.0  # > 0 while showing happy ^ ^ + floating heart
    bug_offset_x: float = 0.0  # logical pixel offset of bug relative to Clawd
    bug_offset_y: float = 0.0  # logical vertical offset of bug relative to Clawd
    bug_squashed: bool = False
    climb_side: int = 1  # -1 = left screen edge, 1 = right screen edge
    jump_arc: float = 0.0  # 0..1 height factor during leaps / window hops
    audio_peak: float = 0.0  # 0..1 live Windows audio meter peak for music vibe
    on_ground: bool = True
    paused: bool = False


def _draw_heart(canvas: PixelCanvas, cx: int, cy: int, scale: int = 1) -> None:
    """Draw a crisp 5x5 pixel heart centered at (cx, cy)."""
    rows = [
        ".R.R.",
        "RLRRR",
        "RRRRR",
        ".RRR.",
        "..D..",
    ]
    cmap = {"R": pal.HEART_MAIN, "L": pal.HEART_LIGHT, "D": pal.HEART_DARK}
    if scale == 1:
        canvas.blit(cx - 2, cy - 2, rows, cmap)
    else:
        for dy, row in enumerate(rows):
            for dx, ch in enumerate(row):
                col = cmap.get(ch)
                if col is not None:
                    canvas.rect(cx - 5 + dx * 2, cy - 5 + dy * 2, 2, 2, col)


def _draw_sparkle(canvas: PixelCanvas, cx: int, cy: int, phase: int = 0) -> None:
    """Draw a 5x5 pixel cross sparkle."""
    if phase % 2 == 0:
        canvas.px(cx, cy, pal.SPARKLE_WHITE)
        canvas.px(cx - 1, cy, pal.SPARKLE_GOLD)
        canvas.px(cx + 1, cy, pal.SPARKLE_GOLD)
        canvas.px(cx, cy - 1, pal.SPARKLE_GOLD)
        canvas.px(cx, cy + 1, pal.SPARKLE_GOLD)
        canvas.px(cx - 2, cy, pal.SPARKLE_WHITE)
        canvas.px(cx + 2, cy, pal.SPARKLE_WHITE)
        canvas.px(cx, cy - 2, pal.SPARKLE_WHITE)
        canvas.px(cx, cy + 2, pal.SPARKLE_WHITE)
    else:
        canvas.px(cx, cy, pal.SPARKLE_GOLD)
        canvas.px(cx - 1, cy - 1, pal.SPARKLE_WHITE)
        canvas.px(cx + 1, cy - 1, pal.SPARKLE_WHITE)
        canvas.px(cx - 1, cy + 1, pal.SPARKLE_WHITE)
        canvas.px(cx + 1, cy + 1, pal.SPARKLE_WHITE)


def _draw_ground_shadow(canvas: PixelCanvas, cx: int, y: int, width: int = 16) -> None:
    half = width // 2
    canvas.hline(cx - half + 1, y, width - 2, pal.GROUND_SHADOW)
    canvas.hline(cx - half + 3, y + 1, max(2, width - 6), pal.GROUND_SHADOW)


def _draw_clawd_body(
    canvas: PixelCanvas,
    cx: int,
    foot_y: int,
    *,
    eye_mode: str = "normal",
    look_x: int = 0,
    left_arm_dy: int = 0,
    right_arm_dy: int = 0,
    leg_mode: str = "idle",
    leg_phase: float = 0.0,
    squash_x: int = 0,
    squash_y: int = 0,
    blush: bool = False,
    body_tilt_x: int = 0,
    arms_up: bool = False,
) -> tuple[int, int, int, int]:
    """Draw iconic blocky Claude Code Clawd mascot.

    Returns (body_left, body_top, body_width, body_height) for attaching props.
    """
    bw = 16 + squash_x * 2
    bh = max(7, 10 - squash_y)
    leg_h = 2 if squash_y > 0 else 3

    bx = cx - bw // 2 + body_tilt_x
    by = foot_y - leg_h - bh

    # --- 4 Pixel Legs (two pairs underneath body) ---
    leg_offsets = [1, 4, bw - 6, bw - 3]
    for i, ox in enumerate(leg_offsets):
        lx = bx + ox
        ly = by + bh
        lh = leg_h
        dx = 0
        dy = 0

        if leg_mode == "walk":
            step = math.sin(leg_phase * 2.0 * math.pi + (0.0 if i % 2 == 0 else math.pi))
            if step > 0.25:
                dy = -1
                lh = max(2, leg_h - 1)
            elif step < -0.25:
                dx = 1 if i < 2 else -1
        elif leg_mode == "dangle_kick":
            # Rapid funny kicking when grabbed!
            kick = math.sin(leg_phase * 18.0 + i * 1.65)
            dx = int(round(kick * 1.4))
            dy = 1 if kick > 0.35 else (0 if kick > -0.35 else -1)
            lh = 3
        elif leg_mode == "parachute_dangle":
            # Gentle peaceful swinging legs under parachute
            sway = math.sin(leg_phase * 4.0 + i * 0.7)
            dx = int(round(sway * 1.0))
            dy = 0 if i in (0, 3) else 1
            lh = 3
        elif leg_mode == "tuck":
            # Mid-jump / freefall tucked legs
            dy = -1
            lh = 2
            dx = -1 if i < 2 else 1
        elif leg_mode == "dance":
            step = math.sin(leg_phase * 10.0 + i * 1.4)
            if step > 0.2:
                dy = -1
                lh = 2
            dx = int(round(math.cos(leg_phase * 5.0) * 1.0))

        # Top joint in shadow color, lower foot in leg color
        canvas.rect(lx + dx, ly + dy, 2, 1, pal.BODY_SHADOW)
        canvas.rect(lx + dx, ly + dy + 1, 2, max(1, lh - 1), pal.LEGS)

    # --- Main Chunky Terracotta Torso ---
    canvas.rect(bx, by, bw, bh, pal.BODY_MAIN)
    # Top highlight band
    canvas.hline(bx + 1, by, bw - 2, pal.BODY_HIGHLIGHT)
    canvas.hline(bx + 2, by + 1, bw - 4, pal.BODY_HIGHLIGHT)
    # Subtle warm corner pixels
    canvas.px(bx, by, pal.BODY_MAIN)
    canvas.px(bx + bw - 1, by, pal.BODY_MAIN)
    # Bottom shadow band
    canvas.hline(bx, by + bh - 2, bw, pal.BODY_SHADOW)
    canvas.hline(bx + 1, by + bh - 1, bw - 2, pal.BODY_SHADOW)
    canvas.px(bx, by + bh - 1, pal.LEGS)
    canvas.px(bx + bw - 1, by + bh - 1, pal.LEGS)

    # --- Stubby Pixel Side Arms ---
    arm_base_y = by + max(2, bh // 2 - 1)
    if arms_up:
        # Raised arms (celebration / parachute grip / panic)
        canvas.rect(bx - 2, by + left_arm_dy, 2, 3, pal.BODY_MAIN)
        canvas.px(bx - 2, by + left_arm_dy, pal.BODY_HIGHLIGHT)
        canvas.px(bx - 2, by + 2 + left_arm_dy, pal.BODY_SHADOW)

        canvas.rect(bx + bw, by + right_arm_dy, 2, 3, pal.BODY_MAIN)
        canvas.px(bx + bw + 1, by + right_arm_dy, pal.BODY_HIGHLIGHT)
        canvas.px(bx + bw + 1, by + 2 + right_arm_dy, pal.BODY_SHADOW)
    else:
        # Left arm
        ly_a = arm_base_y + left_arm_dy
        canvas.rect(bx - 2, ly_a, 2, 3, pal.BODY_MAIN)
        canvas.hline(bx - 2, ly_a, 2, pal.BODY_HIGHLIGHT)
        canvas.hline(bx - 2, ly_a + 2, 2, pal.BODY_SHADOW)
        # Right arm
        ry_a = arm_base_y + right_arm_dy
        canvas.rect(bx + bw, ry_a, 2, 3, pal.BODY_MAIN)
        canvas.hline(bx + bw, ry_a, 2, pal.BODY_HIGHLIGHT)
        canvas.hline(bx + bw, ry_a + 2, 2, pal.BODY_SHADOW)

    # --- Expressive Pixel Eyes (#0c0b0a) ---
    eye_y = by + 3 if bh >= 9 else by + 2
    left_ex = bx + 3 + look_x
    right_ex = bx + bw - 5 + look_x

    if eye_mode == "normal":
        canvas.rect(left_ex, eye_y, 2, 3, pal.EYES)
        canvas.rect(right_ex, eye_y, 2, 3, pal.EYES)
    elif eye_mode == "blink" or eye_mode == "sleep":
        canvas.hline(left_ex, eye_y + 1, 2, pal.EYES)
        canvas.hline(right_ex, eye_y + 1, 2, pal.EYES)
    elif eye_mode == "happy":
        # Cute pixel ^ ^ eyes
        for ex in (left_ex, right_ex):
            canvas.px(ex - 1, eye_y + 2, pal.EYES)
            canvas.px(ex, eye_y + 1, pal.EYES)
            canvas.px(ex + 1, eye_y + 1, pal.EYES)
            canvas.px(ex + 2, eye_y + 2, pal.EYES)
    elif eye_mode == "surprised":
        # Wide startled eyes (grabbed / falling / error panic)
        for ex in (left_ex, right_ex):
            canvas.rect(ex, eye_y - 1, 3, 4, pal.EYES)
            canvas.px(ex + 1, eye_y, pal.SPARKLE_WHITE)
        # Tiny startled 'o' mouth
        mx = bx + bw // 2 - 1
        canvas.rect(mx, eye_y + 3, 2, 2, pal.OUTLINE_SOFT)
    elif eye_mode == "focused":
        # Concentrated coding eyes (slightly narrower, looking toward screen)
        canvas.rect(left_ex, eye_y + 1, 2, 2, pal.EYES)
        canvas.rect(right_ex, eye_y + 1, 2, 2, pal.EYES)
    elif eye_mode == "cozy":
        # Soft content arc eyes (coffee / umbrella)
        for ex in (left_ex, right_ex):
            canvas.hline(ex, eye_y + 1, 2, pal.EYES)
            canvas.px(ex - 1, eye_y + 2, pal.EYES)
            canvas.px(ex + 2, eye_y + 2, pal.EYES)
    elif eye_mode == "angry":
        # Furrowed V-shaped eyebrows + fierce squinted eyes
        canvas.rect(left_ex, eye_y + 1, 2, 2, pal.EYES)
        canvas.rect(right_ex, eye_y + 1, 2, 2, pal.EYES)
        # Slanted angry brows (\ /)
        canvas.px(left_ex - 1, eye_y - 1, pal.EYES)
        canvas.px(left_ex, eye_y, pal.EYES)
        canvas.px(left_ex + 1, eye_y, pal.EYES)
        canvas.px(right_ex + 2, eye_y - 1, pal.EYES)
        canvas.px(right_ex + 1, eye_y, pal.EYES)
        canvas.px(right_ex, eye_y, pal.EYES)
        # Grumpy frown
        mx = bx + bw // 2 - 1
        canvas.hline(mx, eye_y + 4, 2, pal.MOUTH_DARK)
    elif eye_mode == "love":
        # Cute pixel heart-shaped rosy eyes!
        for ex in (left_ex, right_ex):
            canvas.px(ex - 1, eye_y, pal.HEART_MAIN)
            canvas.px(ex + 1, eye_y, pal.HEART_MAIN)
            canvas.rect(ex - 1, eye_y + 1, 3, 1, pal.HEART_MAIN)
            canvas.px(ex, eye_y + 2, pal.HEART_DARK)
    elif eye_mode == "confused":
        # One wide eye, one tiny squinted eye + crooked mouth
        canvas.rect(left_ex, eye_y, 2, 3, pal.EYES)
        canvas.hline(right_ex, eye_y + 1, 2, pal.EYES)
        canvas.px(bx + bw // 2, eye_y + 4, pal.OUTLINE_SOFT)
        canvas.px(bx + bw // 2 + 1, eye_y + 3, pal.OUTLINE_SOFT)
    elif eye_mode == "starry":
        # Excited golden star eyes!
        for ex in (left_ex, right_ex):
            canvas.px(ex, eye_y, pal.STAR_EYE)
            canvas.hline(ex - 1, eye_y + 1, 3, pal.STAR_EYE)
            canvas.px(ex, eye_y + 2, pal.STAR_EYE)
            canvas.px(ex, eye_y + 1, pal.SPARKLE_WHITE)
        # Happy open smile
        mx = bx + bw // 2 - 1
        canvas.rect(mx, eye_y + 3, 2, 2, pal.MOUTH_DARK)
        canvas.px(mx, eye_y + 4, pal.MOUTH_TONGUE)
    elif eye_mode == "yawn":
        # Sleepy closed lines + big wide open yawning mouth
        canvas.hline(left_ex, eye_y + 1, 2, pal.EYES)
        canvas.hline(right_ex, eye_y + 1, 2, pal.EYES)
        mx = bx + bw // 2 - 2
        canvas.rect(mx, eye_y + 2, 4, 4, pal.MOUTH_DARK)
        canvas.hline(mx + 1, eye_y + 5, 2, pal.MOUTH_TONGUE)
    elif eye_mode == "laugh" or eye_mode == "mischief":
        # Cheeky > < squinting eyes!
        canvas.px(left_ex - 1, eye_y, pal.EYES)
        canvas.px(left_ex, eye_y + 1, pal.EYES)
        canvas.px(left_ex - 1, eye_y + 2, pal.EYES)

        canvas.px(right_ex + 2, eye_y, pal.EYES)
        canvas.px(right_ex + 1, eye_y + 1, pal.EYES)
        canvas.px(right_ex + 2, eye_y + 2, pal.EYES)
        if eye_mode == "laugh":
            mx = bx + bw // 2 - 1
            canvas.rect(mx, eye_y + 3, 2, 2, pal.MOUTH_DARK)
            canvas.px(mx + 1, eye_y + 4, pal.MOUTH_TONGUE)
        else:
            # Mischievous little cat-grin :3
            mx = bx + bw // 2 - 2
            canvas.px(mx, eye_y + 3, pal.EYES)
            canvas.px(mx + 1, eye_y + 4, pal.EYES)
            canvas.px(mx + 2, eye_y + 3, pal.EYES)
            canvas.px(mx + 3, eye_y + 4, pal.EYES)
    elif eye_mode == "dizzy":
        # Spinning spiral / @ @ dizzy eyes!
        phase = int(leg_phase * 10.0) % 4
        for ex in (left_ex, right_ex):
            canvas.rect(ex - 1, eye_y, 3, 3, pal.EYES)
            # Rotating bright pixel inside eye to sell spinning dizziness
            offs = ((0, 0), (2, 0), (2, 2), (0, 2))[phase]
            canvas.px(ex - 1 + offs[0], eye_y + offs[1], pal.BODY_HIGHLIGHT)
        # Wobbly mouth
        mx = bx + bw // 2 - 1
        canvas.px(mx, eye_y + 4, pal.MOUTH_DARK)
        canvas.px(mx + 1, eye_y + 3, pal.MOUTH_DARK)
        canvas.px(mx + 2, eye_y + 4, pal.MOUTH_DARK)

    # Optional rosy pixel cheeks
    if blush:
        canvas.hline(bx + 1, eye_y + 3, 2, pal.BLUSH)
        canvas.hline(bx + bw - 3, eye_y + 3, 2, pal.BLUSH)

    return bx, by, bw, bh


def _draw_parachute(
    canvas: PixelCanvas,
    canopy_cx: int,
    canopy_top: int,
    left_hand: tuple[int, int],
    right_hand: tuple[int, int],
) -> None:
    """Draw a terracotta-and-cream striped pixel parachute + crisp cords."""
    # Canopy shape: 28px wide, 11px tall scalloped dome
    rows = [
        "........TTTTTTTTTTTT........",
        ".....TTTTTTCCCCCCtttttt.....",
        "...TTTTTTTCCCCCCCCttttttt...",
        "..TTTTTTTCCCCCCCCCCttttttt..",
        ".TTTTTTTCCCCCCCCCCCCttttttt.",
        ".TTTTTTCCCCCCCCCCCCCCtttttt.",
        "TTTTTTCCCCCCCCCCCCCCCCtttttt",
        "TTTTTTCCCCCCCCCCCCCCCCtttttt",
        "ttttttccccccccccccccccdddddd",
        "dddddd..cccccccccccc..dddddd",
        "..dd......cc....cc......dd..",
    ]
    # Add terracotta side panels & cream center panels with crisp shading
    cmap = {
        "T": pal.CHUTE_TERRA,
        "t": pal.CHUTE_TERRA_DARK,
        "C": pal.CHUTE_CREAM,
        "c": pal.CHUTE_CREAM_SHADE,
        "d": pal.CHUTE_RIM,
    }
    x0 = canopy_cx - len(rows[0]) // 2
    y0 = canopy_top

    # Draw cords behind canopy rim so rim overlaps cleanly
    rim_y = y0 + 9
    canvas.line(x0 + 2, rim_y, left_hand[0], left_hand[1], pal.CHUTE_CORD)
    canvas.line(x0 + 10, rim_y, left_hand[0] + 1, left_hand[1], pal.CHUTE_CORD)
    canvas.line(x0 + 17, rim_y, right_hand[0] - 1, right_hand[1], pal.CHUTE_CORD)
    canvas.line(x0 + 25, rim_y, right_hand[0], right_hand[1], pal.CHUTE_CORD)

    canvas.blit(x0, y0, rows, cmap)
    # Top sunlight highlight pixels
    canvas.hline(x0 + 10, y0, 8, pal.BODY_HIGHLIGHT)
    canvas.hline(x0 + 11, y0 + 1, 6, pal.SPARKLE_WHITE)


def _draw_laptop(canvas: PixelCanvas, x: int, foot_y: int, t: float, celebrate: bool) -> None:
    """Draw a cute pixel laptop with animated blinking green & peach code."""
    # Laptop base sitting on floor
    base_y = foot_y - 3
    canvas.rect(x, base_y, 16, 3, pal.LAPTOP_BODY)
    canvas.hline(x + 1, base_y, 14, pal.LAPTOP_LIGHT)
    canvas.hline(x, base_y + 2, 16, pal.LAPTOP_DARK)
    # Tiny keyboard keys row
    for kx in range(x + 2, x + 13, 2):
        canvas.px(kx, base_y + 1, pal.LAPTOP_DARK)

    # Raised screen angled open on the right side of the laptop
    sx = x + 3
    sy = base_y - 11
    canvas.rect(sx, sy, 13, 11, pal.LAPTOP_DARK)
    canvas.hline(sx + 1, sy, 11, pal.LAPTOP_LIGHT)
    canvas.rect(sx + 1, sy + 1, 11, 9, pal.LAPTOP_SCREEN)

    if celebrate:
        # Commit success check mark on screen!
        canvas.text(sx + 4, sy + 3, "✓", pal.CODE_GREEN)
        # Little green status bar
        canvas.hline(sx + 2, sy + 8, 9, pal.CODE_MINT)
    else:
        # Animated scrolling / blinking green & peach pixel code lines
        step = int(t * 7.0)
        code_lines = [
            (0, 6, pal.CODE_PEACH),
            (1, 8, pal.CODE_GREEN),
            (1, 5, pal.CODE_PEACH_LIGHT),
            (0, 7, pal.CODE_MINT),
            (2, 6, pal.CODE_PEACH),
            (1, 7, pal.CODE_GREEN),
        ]
        for row_idx in range(4):
            indent, length, col = code_lines[(row_idx + step // 3) % len(code_lines)]
            ly = sy + 2 + row_idx * 2
            # Last line "types" out dynamically
            if row_idx == 3:
                typed = 1 + (step % max(2, length))
                canvas.hline(sx + 2 + indent, ly, min(typed, 9 - indent), col)
                if (step % 2) == 0:
                    cx_cur = min(sx + 2 + indent + typed, sx + 10)
                    canvas.px(cx_cur, ly, pal.SPARKLE_WHITE)
            else:
                canvas.hline(sx + 2 + indent, ly, min(length, 9 - indent), col)


def _draw_coffee_mug(canvas: PixelCanvas, x: int, y: int, t: float) -> None:
    """Draw a pixel coffee mug with rising curling steam."""
    # Mug body
    canvas.rect(x, y, 7, 6, pal.MUG_WHITE)
    canvas.vline(x + 6, y, 6, pal.MUG_SHADE)
    canvas.hline(x, y + 5, 7, pal.MUG_SHADE)
    # Coffee surface at top
    canvas.hline(x + 1, y, 5, pal.MUG_COFFEE)
    # Mug handle on right
    canvas.px(x + 7, y + 1, pal.MUG_WHITE)
    canvas.px(x + 8, y + 2, pal.MUG_WHITE)
    canvas.px(x + 8, y + 3, pal.MUG_SHADE)
    canvas.px(x + 7, y + 4, pal.MUG_SHADE)
    # Little terracotta Stripe on mug
    canvas.hline(x + 1, y + 3, 5, pal.BODY_MAIN)

    # Animated curling steam wisps rising above mug
    phase = t * 3.5
    for i in range(2):
        base_x = x + 2 + i * 3
        for dy in range(1, 7):
            wave = int(round(math.sin(phase - dy * 0.8 + i * 2.0) * 0.9))
            sy = y - dy - int((phase * 0.8 + i) % 2)
            col = pal.STEAM_1 if dy < 4 else pal.STEAM_2
            if (dy + int(phase)) % 2 == 0 or dy < 3:
                canvas.px(base_x + wave, sy, col)


def _draw_terminal_bubble(canvas: PixelCanvas, cx: int, top_y: int, t: float) -> None:
    """Draw a dark Claude Code terminal speech bubble with >_ and blinking cursor."""
    bw, bh = 22, 12
    x0 = cx - bw // 2
    y0 = top_y

    # Outer terracotta border & dark screen
    canvas.rect(x0 + 1, y0, bw - 2, bh, pal.TERM_BORDER)
    canvas.rect(x0, y0 + 1, bw, bh - 2, pal.TERM_BORDER)
    canvas.rect(x0 + 1, y0 + 1, bw - 2, bh - 2, pal.TERM_BG)

    # Little speech pointer tail at bottom center
    canvas.rect(cx - 1, y0 + bh, 3, 1, pal.TERM_BORDER)
    canvas.px(cx, y0 + bh, pal.TERM_BG)
    canvas.px(cx, y0 + bh + 1, pal.TERM_BORDER)

    # Tiny window dots top-left
    canvas.px(x0 + 2, y0 + 2, pal.BODY_MAIN)
    canvas.px(x0 + 4, y0 + 2, pal.SPARKLE_GOLD)
    canvas.px(x0 + 6, y0 + 2, pal.CODE_GREEN)

    # Prompt `>`
    canvas.text(x0 + 3, y0 + 5, ">", pal.TERM_PROMPT)

    # Blinking `_` cursor + occasional mini typed command bars
    step = int(t * 3.2)
    bars = step % 4
    for i in range(bars):
        canvas.hline(x0 + 8 + i * 2, y0 + 7, 1, pal.TERM_TEXT)
    if int(t * 2.8) % 2 == 0:
        cur_x = x0 + 8 + bars * 2
        canvas.hline(cur_x, y0 + 9, 3, pal.TERM_CURSOR)


def _draw_sunglasses(canvas: PixelCanvas, bx: int, by: int, bw: int, drop_y: int, t: float) -> None:
    """Draw cool dark pixel sunglasses with animated diagonal shine glint."""
    gy = by + 2 + drop_y
    # Full horizontal bridge + frames
    canvas.hline(bx + 1, gy, bw - 2, pal.GLASSES_FRAME)
    # Left & right dark lenses
    canvas.rect(bx + 2, gy, 5, 4, pal.GLASSES_LENS)
    canvas.rect(bx + bw - 7, gy, 5, 4, pal.GLASSES_LENS)
    # Bridge
    canvas.hline(bx + 7, gy + 1, bw - 14, pal.GLASSES_FRAME)

    # Sweeping diagonal white/ice glint across lenses
    sweep = int((t * 14.0) % 18)
    for lx_start in (bx + 2, bx + bw - 7):
        for dy in range(4):
            gx = lx_start + sweep - dy - 2
            if lx_start <= gx < lx_start + 5:
                canvas.px(gx, gy + dy, pal.GLASSES_GLINT)
            if lx_start <= gx - 1 < lx_start + 5:
                canvas.px(gx - 1, gy + dy, pal.GLASSES_GLINT_SOFT)


def _draw_headphones(canvas: PixelCanvas, bx: int, by: int, bw: int, t: float) -> None:
    """Draw chunky pixel headphones over Clawd + floating musical notes."""
    # Arching headband above Clawd's head
    canvas.hline(bx + 2, by - 3, bw - 4, pal.HP_BAND)
    canvas.hline(bx + 1, by - 2, bw - 2, pal.HP_BAND)
    canvas.hline(bx + 4, by - 3, bw - 8, pal.LAPTOP_LIGHT)
    canvas.vline(bx, by - 1, 4, pal.HP_BAND)
    canvas.vline(bx + bw - 1, by - 1, 4, pal.HP_BAND)

    # Left & right earcups
    canvas.rect(bx - 2, by + 2, 2, 5, pal.HP_CUP)
    canvas.px(bx - 2, by + 2, pal.HP_CUP_HI)
    canvas.vline(bx, by + 2, 5, pal.HP_PAD)

    canvas.rect(bx + bw, by + 2, 2, 5, pal.HP_CUP)
    canvas.px(bx + bw + 1, by + 2, pal.HP_CUP_HI)
    canvas.vline(bx + bw - 1, by + 2, 5, pal.HP_PAD)

    # Floating pixel music notes ♪
    note_colors = (pal.NOTE_YELLOW, pal.NOTE_PEACH, pal.NOTE_BLUE)
    for i in range(3):
        cycle = (t * 0.9 + i * 0.35) % 1.0
        ny = int(by - 5 - cycle * 15)
        nx = int(bx + 2 + i * 6 + math.sin(t * 4.0 + i * 2.0) * 3.0)
        canvas.text(nx, ny, "♪", note_colors[i])


def _draw_umbrella_and_rain(canvas: PixelCanvas, cx: int, by: int, t: float) -> None:
    """Draw a pixel raincloud, falling raindrops, and terracotta-cream umbrella."""
    # Raincloud near top of canvas
    cloud_x = cx - 10
    cloud_y = 6
    canvas.rect(cloud_x + 4, cloud_y, 12, 4, pal.CLOUD_MAIN)
    canvas.rect(cloud_x + 1, cloud_y + 2, 18, 4, pal.CLOUD_MAIN)
    canvas.hline(cloud_x + 5, cloud_y, 10, pal.CLOUD_LIGHT)
    canvas.hline(cloud_x + 2, cloud_y + 5, 16, pal.CLOUD_SHADE)

    # Umbrella canopy held cleanly above Clawd (stick held in right paw so face is clear)
    umb_cx = cx + 2
    umb_top = by - 12
    umb_rows = [
        "........TT........",
        ".....TTTCCttt.....",
        "...TTTCCCCCCttt...",
        "..TTTCCCCCCCCttt..",
        ".TTTCCCCCCCCCCttt.",
        "TTTCCCCCCCCCCCCttt",
        "ttt..cccccccc..ddd",
    ]
    cmap = {
        "T": pal.CHUTE_TERRA,
        "t": pal.CHUTE_TERRA_DARK,
        "C": pal.CHUTE_CREAM,
        "c": pal.CHUTE_CREAM_SHADE,
        "d": pal.CHUTE_RIM,
    }
    # Umbrella handle runs down Clawd's right paw (outside his face)
    stick_x = cx + 9
    canvas.line(umb_cx, umb_top + 6, stick_x, umb_top + 11, pal.UMBRELLA_HANDLE)
    canvas.vline(stick_x, umb_top + 11, 7, pal.UMBRELLA_HANDLE)
    canvas.px(stick_x - 1, umb_top + 17, pal.UMBRELLA_HANDLE)
    canvas.blit(umb_cx - len(umb_rows[0]) // 2, umb_top, umb_rows, cmap)

    # Falling blue pixel raindrops (stopped by umbrella canopy!)
    for i in range(10):
        rx = cx - 18 + (i * 4)
        speed = 26.0 + (i % 3) * 6.0
        ry = int((cloud_y + 6) + ((t * speed + i * 7.3) % (FOOT_Y - cloud_y - 6)))
        # Don't draw raindrops inside the dry zone under the umbrella
        if umb_cx - 9 <= rx <= umb_cx + 9 and ry >= umb_top + 3:
            continue
        canvas.px(rx, ry, pal.RAIN_DROP)
        if ry - 1 >= cloud_y + 6:
            canvas.px(rx, ry - 1, pal.RAIN_LIGHT)


def _draw_green_bug(canvas: PixelCanvas, x: int, foot_y: int, t: float, squashed: bool) -> None:
    """Draw a tiny scurrying green pixel bug."""
    if squashed:
        # Little green splat + celebratory pop
        canvas.hline(x - 2, foot_y - 1, 5, pal.BUG_BODY)
        canvas.px(x, foot_y - 2, pal.BUG_LIGHT)
        _draw_sparkle(canvas, x, foot_y - 4, int(t * 10) % 2)
        return

    # Cute 6x4 green beetle
    bob = int(t * 12) % 2
    by = foot_y - 4
    canvas.rect(x - 2, by, 5, 3, pal.BUG_BODY)
    canvas.hline(x - 1, by, 3, pal.BUG_LIGHT)
    canvas.hline(x - 2, by + 2, 5, pal.BUG_DARK)
    # Antennae
    canvas.px(x + 2, by - 1, pal.BUG_LEG)
    canvas.px(x + 3, by - 1 - bob, pal.BUG_LEG)
    # Tiny scurrying legs
    canvas.px(x - 2 + bob, foot_y - 1, pal.BUG_LEG)
    canvas.px(x + 1 - bob, foot_y - 1, pal.BUG_LEG)


def _draw_error_or_fix_banner(
    canvas: PixelCanvas, cx: int, top_y: int, is_fixed: bool, t: float
) -> None:
    """Draw red 'ERROR !' alert or green '✓' fix badge."""
    if not is_fixed:
        blink = int(t * 8.0) % 2 == 0
        border = pal.ERR_RED if blink else pal.ERR_LIGHT
        label = "ERROR !"
        tw = canvas.measure_text(label)
        bw = tw + 6
        bh = 9
        x0 = cx - bw // 2
        canvas.rect(x0, top_y, bw, bh, border)
        canvas.rect(x0 + 1, top_y + 1, bw - 2, bh - 2, pal.ERR_BG)
        canvas.text(x0 + 3, top_y + 2, label, pal.ERR_LIGHT if blink else pal.ERR_RED)
    else:
        bw, bh = 13, 11
        x0 = cx - bw // 2
        canvas.rect(x0 + 1, top_y, bw - 2, bh, pal.FIX_GREEN)
        canvas.rect(x0, top_y + 1, bw, bh - 2, pal.FIX_GREEN)
        canvas.rect(x0 + 1, top_y + 1, bw - 2, bh - 2, pal.FIX_BG)
        canvas.text(x0 + 4, top_y + 3, "✓", pal.FIX_LIGHT)
        _draw_sparkle(canvas, x0 - 3, top_y + 2, int(t * 8) % 2)
        _draw_sparkle(canvas, x0 + bw + 2, top_y + 4, (int(t * 8) + 1) % 2)


def render_clawd(canvas: PixelCanvas, rs: RenderState) -> None:
    """Render the complete current animation frame onto the logical PixelCanvas."""
    canvas.clear()

    t = rs.total_time
    st = rs.state_time
    dur = max(0.1, rs.state_duration)
    state = rs.state
    cx = CENTER_X
    fy = FOOT_Y

    # Default parameters
    eye_mode = "blink" if rs.is_blinking else "normal"
    look_x = rs.look_dir
    left_arm_dy = 0
    right_arm_dy = 0
    leg_mode = "idle"
    leg_phase = t
    squash_x = 0
    squash_y = 0
    blush = False
    body_tilt_x = 0
    arms_up = False
    y_offset = 0

    # --- State-specific animation choreography ---
    if state == "idle":
        # Gentle subtle idle breathing every ~2.6s
        if math.sin(t * 2.4) > 0.72:
            y_offset = 1
        _draw_ground_shadow(canvas, cx, fy, 16)
        _draw_clawd_body(
            canvas,
            cx,
            fy + y_offset,
            eye_mode="happy" if rs.pet_timer > 0 else eye_mode,
            look_x=look_x,
            blush=rs.pet_timer > 0,
        )

    elif state in ("walk", "roam", "curious_approach"):
        fast = state in ("roam", "curious_approach")
        rate = 11.0 if fast else 8.5
        bob = -1 if int(t * rate) % 2 == 0 else 0
        look_x = rs.facing
        arm_swing = 1 if int(t * rate) % 2 == 0 else -1
        _draw_ground_shadow(canvas, cx, fy, 15 if bob else 16)
        _draw_clawd_body(
            canvas,
            cx,
            fy + bob,
            eye_mode="happy" if rs.pet_timer > 0 else eye_mode,
            look_x=look_x,
            left_arm_dy=arm_swing,
            right_arm_dy=-arm_swing,
            leg_mode="walk",
            leg_phase=t * (3.6 if fast else 2.8),
            blush=rs.pet_timer > 0,
        )
        # Cute pixel dust puffs behind feet when trotting fast across the screen
        if fast and int(t * 10.0) % 2 == 0:
            dust_x = cx - rs.facing * 11
            canvas.px(dust_x, fy - 1, pal.STEAM_1)
            canvas.px(dust_x - rs.facing * 2, fy - 2, pal.STEAM_2)

    elif state == "climb_edge":
        # Clawd scrambling enthusiastically up the left or right screen edge!
        step = int(t * 10.0) % 2
        look_x = rs.climb_side
        left_dy = -2 if step == 0 else 1
        right_dy = 1 if step == 0 else -2
        _draw_clawd_body(
            canvas,
            cx,
            fy - 2,
            eye_mode="focused",
            look_x=look_x,
            left_arm_dy=left_dy,
            right_arm_dy=right_dy,
            leg_mode="walk",
            leg_phase=t * 3.8,
            arms_up=True,
        )
        # Little effort sparks near climbing wall
        if step == 0:
            wx = cx + rs.climb_side * 12
            canvas.px(wx, fy - 11, pal.BODY_HIGHLIGHT)
            canvas.px(wx, fy - 6, pal.STEAM_2)

    elif state == "window_hop":
        # Joyful energetic leap arc onto a window edge or across the screen!
        arc = rs.jump_arc
        _draw_clawd_body(
            canvas,
            cx,
            fy - 2,
            eye_mode="happy" if arc < 0.7 else "surprised",
            look_x=rs.facing,
            leg_mode="tuck",
            arms_up=True,
            blush=True,
        )
        if arc > 0.35:
            _draw_sparkle(canvas, cx - rs.facing * 11, fy - 4, int(t * 12) % 2)

    elif state == "look_around":
        frac = st / dur
        if frac < 0.30:
            look_x = -1
        elif frac < 0.45:
            look_x = 0
            eye_mode = "blink"
        elif frac < 0.78:
            look_x = 1
        else:
            look_x = 0
        _draw_ground_shadow(canvas, cx, fy, 16)
        _draw_clawd_body(canvas, cx, fy, eye_mode=eye_mode, look_x=look_x)

    elif state == "grabbed":
        # Dangling from cursor, kicking legs frantically, arms flailing, surprised eyes!
        sway_px = int(round(rs.drag_sway * 2.5))
        arm_flail = -1 if int(t * 14.0) % 2 == 0 else 1
        # Slightly raised vertically so he hangs comfortably from the cursor
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - 8,
            eye_mode="surprised",
            look_x=0,
            left_arm_dy=arm_flail,
            right_arm_dy=-arm_flail,
            leg_mode="dangle_kick",
            leg_phase=t,
            body_tilt_x=sway_px,
            arms_up=True,
        )
        # Cute startled motion lines beside arms
        if int(t * 12) % 2 == 0:
            canvas.px(bx - 4, by + 1, pal.BODY_HIGHLIGHT)
            canvas.px(bx + bw + 3, by + 3, pal.BODY_HIGHLIGHT)

    elif state == "falling":
        # Brief shocked free-fall right before parachute deploys!
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - 6,
            eye_mode="surprised",
            leg_mode="tuck",
            arms_up=True,
        )
        # Speed lines above
        canvas.vline(bx + 2, by - 6, 3, pal.STEAM_2)
        canvas.vline(bx + bw - 3, by - 8, 4, pal.STEAM_2)

    elif state == "parachute":
        # Gently swaying under terracotta-and-cream pixel parachute
        sway = math.sin(st * 4.1)
        body_dx = int(round(sway * 2.0))
        canopy_dx = int(round(math.sin(st * 4.1 - 0.45) * 3.0))

        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + body_dx,
            fy - 2,
            eye_mode="cozy" if st > 0.35 else "surprised",
            look_x=1 if sway > 0.3 else (-1 if sway < -0.3 else 0),
            leg_mode="parachute_dangle",
            leg_phase=st,
            arms_up=True,
        )
        left_hand = (bx - 1, by + 1)
        right_hand = (bx + bw, by + 1)
        _draw_parachute(canvas, cx + canopy_dx, by - 22, left_hand, right_hand)

    elif state == "landing":
        # Soft squash-and-stretch settle after parachute touch-down
        frac = min(1.0, st / max(0.05, dur))
        if frac < 0.45:
            squash_x = 2
            squash_y = 2
        elif frac < 0.78:
            squash_x = 1
            squash_y = 1
        _draw_ground_shadow(canvas, cx, fy, 18 if squash_x else 16)
        _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="happy" if frac > 0.3 else "blink",
            squash_x=squash_x,
            squash_y=squash_y,
            blush=True,
        )

    elif state == "coding":
        # Mandatory laptop coding scene -> typing -> commit celebration with sparkle!
        celebrate = (st / dur) >= 0.76
        clawd_x = cx - 9
        laptop_x = cx + 2
        _draw_ground_shadow(canvas, clawd_x, fy, 16)
        _draw_ground_shadow(canvas, laptop_x + 7, fy, 16)

        if celebrate:
            hop = -3 if int(st * 10) % 2 == 0 else 0
            bx, by, bw, _ = _draw_clawd_body(
                canvas,
                clawd_x,
                fy + hop,
                eye_mode="happy",
                look_x=1,
                arms_up=True,
                blush=True,
            )
            _draw_laptop(canvas, laptop_x, fy, st, celebrate=True)
            _draw_sparkle(canvas, clawd_x + 2, by - 6, int(st * 8) % 2)
            _draw_sparkle(canvas, laptop_x + 10, fy - 19, (int(st * 8) + 1) % 2)
        else:
            tap = int(st * 14.0) % 2
            _draw_clawd_body(
                canvas,
                clawd_x,
                fy,
                eye_mode="focused",
                look_x=1,
                left_arm_dy=tap,
                right_arm_dy=1 - tap,
            )
            _draw_laptop(canvas, laptop_x, fy, st, celebrate=False)
            # Subtle typing motion sparks near keyboard
            if tap == 0:
                canvas.px(laptop_x + 1, fy - 5, pal.CODE_PEACH_LIGHT)

    elif state == "sleep":
        # Cozy sleep with slow breathing & rising Zzz letters
        breath = 1 if math.sin(st * 2.2) > 0.1 else 0
        _draw_ground_shadow(canvas, cx, fy, 18)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="sleep",
            squash_x=1 if breath else 0,
            squash_y=1 if breath else 0,
            blush=True,
        )
        # Rising floating pixel Zzz (well-spaced)
        for i, ch in enumerate(("z", "z", "Z")):
            prog = (st * 0.42 + i * 0.33) % 1.0
            zy = int(by - 5 - prog * 24)
            zx = int(bx + bw - 1 + prog * 9 + math.sin(prog * 5.0 + i) * 1.5)
            col = pal.ZZZ_BRIGHT if prog < 0.65 else pal.ZZZ_MAIN
            canvas.text(zx, zy, ch, col, shadow=pal.ZZZ_SHADOW)

    elif state == "coffee":
        # Cozy mug of steaming coffee + occasional sipping animation
        sip = (int(st * 0.8) % 3 == 1) and (st % 1.25 < 0.45)
        _draw_ground_shadow(canvas, cx, fy, 18)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx - 3,
            fy,
            eye_mode="cozy" if sip else ("happy" if rs.pet_timer > 0 else eye_mode),
            look_x=1,
            right_arm_dy=-1 if sip else 0,
            blush=sip,
        )
        mug_x = bx + bw + 1
        mug_y = fy - 7 - (2 if sip else 0)
        _draw_coffee_mug(canvas, mug_x, mug_y, st)

    elif state == "terminal":
        # Claude Code terminal bubble `>_` with blinking cursor
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode=eye_mode,
            look_x=0,
        )
        _draw_terminal_bubble(canvas, cx, by - 17, st)

    elif state == "error_fix":
        # 3-act mini-story: ERROR ! -> panic with sweat -> fast green fix ✓
        if st < 0.95:
            # Act 1: Shocked discovery
            _draw_ground_shadow(canvas, cx, fy, 16)
            bx, by, bw, _ = _draw_clawd_body(canvas, cx, fy, eye_mode="surprised")
            _draw_error_or_fix_banner(canvas, cx, by - 14, is_fixed=False, t=st)
        elif st < 2.35:
            # Act 2: Panic! Rapid shake + flailing arms + sweat drop
            jitter = -1 if int(st * 24) % 2 == 0 else 1
            flail = -1 if int(st * 16) % 2 == 0 else 1
            _draw_ground_shadow(canvas, cx, fy, 16)
            bx, by, bw, _ = _draw_clawd_body(
                canvas,
                cx + jitter,
                fy,
                eye_mode="surprised",
                left_arm_dy=flail,
                right_arm_dy=-flail,
                arms_up=True,
            )
            # Bouncing blue sweat drop
            drop_y = by + 1 + int((st * 10) % 4)
            canvas.rect(bx + bw + 2, drop_y, 2, 3, pal.SWEAT)
            canvas.px(bx + bw + 2, drop_y, pal.SPARKLE_WHITE)
            _draw_error_or_fix_banner(canvas, cx, by - 14, is_fixed=False, t=st)
        else:
            # Act 3: Fixed! Green check + happy celebration
            hop = -2 if (st - 2.35) < 0.25 else 0
            _draw_ground_shadow(canvas, cx, fy, 16)
            bx, by, bw, _ = _draw_clawd_body(
                canvas,
                cx,
                fy + hop,
                eye_mode="happy",
                arms_up=True,
                blush=True,
            )
            _draw_error_or_fix_banner(canvas, cx, by - 15, is_fixed=True, t=st)

    elif state == "bug_hunt":
        # Chasing & catching a green pixel bug in 2D across the screen!
        bug_x = int(cx + rs.bug_offset_x)
        bug_y = int(fy + rs.bug_offset_y)
        bug_x = max(6, min(CANVAS_W - 6, bug_x))
        bug_y = max(10, min(CANVAS_H - 2, bug_y))
        _draw_ground_shadow(canvas, cx, fy, 16)
        if rs.bug_squashed:
            hop = -2 if int(st * 10) % 2 == 0 else 0
            _draw_clawd_body(
                canvas,
                cx,
                fy + hop,
                eye_mode="happy",
                look_x=rs.facing,
                arms_up=True,
                blush=True,
            )
            _draw_green_bug(canvas, bug_x, bug_y, st, squashed=True)
        else:
            bob = -1 if int(st * 12) % 2 == 0 else 0
            _draw_clawd_body(
                canvas,
                cx,
                fy + bob,
                eye_mode="focused",
                look_x=rs.facing,
                left_arm_dy=-1,
                right_arm_dy=1,
                leg_mode="walk",
                leg_phase=st * 4.6,
            )
            _draw_green_bug(canvas, bug_x, bug_y, st, squashed=False)

    elif state == "sunglasses":
        # Cool pixel sunglasses slide down + shine sweep
        drop = max(0, int((0.28 - st) * 32)) if st < 0.28 else 0
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="normal",
            look_x=0,
            right_arm_dy=-1 if st > 0.35 else 0,
        )
        _draw_sunglasses(canvas, bx, by, bw, -drop, st)
        if st > 0.45 and int(st * 4) % 2 == 0:
            _draw_sparkle(canvas, bx + bw + 3, by - 2, int(st * 8) % 2)

    elif state == "headphones":
        # Headphones with rhythmic groove (extra bounce when live PC audio peaks!)
        audio_boost = -1 if rs.audio_peak > 0.12 else 0
        beat = (-1 if math.sin(st * 7.5) > 0.25 else 0) + audio_boost
        tilt = 1 if math.sin(st * 3.75) > 0 else -1
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + beat,
            eye_mode="cozy",
            look_x=tilt,
            left_arm_dy=beat,
            right_arm_dy=-beat,
            blush=True,
        )
        _draw_headphones(canvas, bx, by, bw, st)

    elif state == "dance":
        # Energetic happy pixel dance + colorful falling confetti (extra pop on audio beat!)
        beat = int(st * 8.0)
        extra_hop = -2 if rs.audio_peak > 0.18 else 0
        hop = (-3 if beat % 2 == 0 else 0) + extra_hop
        sway = -2 if (beat // 2) % 2 == 0 else 2
        _draw_ground_shadow(canvas, cx + sway, fy, 14 if hop else 16)
        _draw_clawd_body(
            canvas,
            cx + sway,
            fy + hop,
            eye_mode="happy",
            left_arm_dy=-1 if beat % 2 == 0 else 1,
            right_arm_dy=1 if beat % 2 == 0 else -1,
            leg_mode="dance",
            leg_phase=st,
            arms_up=True,
            blush=True,
        )
        # Colorful pixel confetti particles fluttering down
        for i in range(12):
            col = pal.CONFETTI_COLORS[i % len(pal.CONFETTI_COLORS)]
            px_x = int(8 + ((i * 19 + int(math.sin(st * 4.0 + i) * 5)) % (CANVAS_W - 16)))
            px_y = int(4 + ((st * (22 + (i % 4) * 5) + i * 9) % (FOOT_Y - 8)))
            canvas.rect(px_x, px_y, 2, 1 if (i + beat) % 2 == 0 else 2, col)

    elif state == "love":
        # Lovestruck heart eyes + blush + fountain of rising pixel hearts!
        bob = -1 if int(st * 5.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + bob,
            eye_mode="love",
            left_arm_dy=-1 if bob else 0,
            right_arm_dy=-1 if bob else 0,
            blush=True,
        )
        for i in range(3):
            prog = (st * 0.75 + i * 0.33) % 1.0
            hy = int(by - 4 - prog * 20)
            hx = int(cx + (i - 1) * 7 + math.sin(prog * 6.0 + i) * 2.5)
            _draw_heart(canvas, hx, hy, scale=1)

    elif state == "angry":
        # Grumpy furrowed brows, stomping feet, pulsing red anger vein + steam puffs!
        stomp = -1 if int(st * 10.0) % 2 == 0 else 0
        shake = -1 if int(st * 18.0) % 2 == 0 else 1
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + (shake if int(st * 3) % 2 == 0 else 0),
            fy + stomp,
            eye_mode="angry",
            left_arm_dy=1,
            right_arm_dy=1,
            leg_mode="walk",
            leg_phase=st * 3.5,
        )
        # Pulsing red pixel anger symbol 💢 near top-right corner
        vx, vy = bx + bw + 1, by - 5
        pulse = int(st * 6.0) % 2 == 0
        col = pal.ANGRY_RED if pulse else pal.ANGRY_DARK
        canvas.px(vx, vy, col)
        canvas.px(vx + 1, vy + 1, col)
        canvas.px(vx + 3, vy, col)
        canvas.px(vx + 2, vy + 1, col)
        canvas.px(vx, vy + 3, col)
        canvas.px(vx + 1, vy + 2, col)
        canvas.px(vx + 3, vy + 3, col)
        canvas.px(vx + 2, vy + 2, col)
        # Angry little steam puffs on both sides
        steam_y = int(by - 2 - (st * 14.0 % 8))
        canvas.rect(bx - 4, steam_y, 2, 2, pal.ANGRY_STEAM)
        canvas.rect(bx + bw + 2, steam_y + 2, 2, 2, pal.ANGRY_STEAM)

    elif state == "confused":
        # Puzzled expression + bobbing golden pixel '?' above head
        look = -1 if int(st * 1.6) % 2 == 0 else 1
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="confused",
            look_x=look,
            right_arm_dy=-2,
        )
        qy = by - 11 + int(round(math.sin(st * 4.5) * 1.5))
        canvas.text(cx - 1, qy, "?", pal.QUESTION_GOLD, shadow=pal.QUESTION_SHADOW)

    elif state == "shy":
        # Bashful blushing, glancing aside, fidgeting paws + sweat drop
        fidget = 1 if int(st * 6.0) % 2 == 0 else -1
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="normal",
            look_x=-1,
            left_arm_dy=fidget,
            right_arm_dy=-fidget,
            blush=True,
        )
        # Extra rosy pixel highlight + bashful blue sweat drop
        canvas.px(bx + 2, by + 6, pal.HEART_LIGHT)
        canvas.px(bx + bw - 3, by + 6, pal.HEART_LIGHT)
        drop_y = by + int((st * 6.0) % 3)
        canvas.rect(bx + bw + 1, drop_y, 2, 3, pal.TEAR_BLUE)
        canvas.px(bx + bw + 1, drop_y, pal.SPARKLE_WHITE)

    elif state == "excited":
        # Starry golden eyes + joyful bouncy hops + bursts of sparkles!
        hop = -4 if int(st * 9.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 13 if hop else 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + hop,
            eye_mode="starry",
            leg_mode="tuck" if hop else "idle",
            arms_up=True,
            blush=True,
        )
        phase = int(st * 10.0) % 2
        _draw_sparkle(canvas, bx - 5, by - 4, phase)
        _draw_sparkle(canvas, bx + bw + 4, by - 6, 1 - phase)
        _draw_sparkle(canvas, cx, by - 11, phase)

    elif state == "yawn":
        # Big cozy stretch & yawn!
        stretch = st > 0.35 and st < dur - 0.4
        _draw_ground_shadow(canvas, cx, fy, 15 if stretch else 16)
        _draw_clawd_body(
            canvas,
            cx,
            fy - (1 if stretch else 0),
            eye_mode="yawn" if stretch else "blink",
            arms_up=stretch,
            blush=True,
        )

    elif state == "laugh":
        # Giggling > < bounce with happy little blue tears of joy!
        bounce = -2 if int(st * 12.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 15 if bounce else 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + bounce,
            eye_mode="laugh",
            left_arm_dy=-1 if bounce else 1,
            right_arm_dy=-1 if bounce else 1,
            blush=True,
        )
        # Cute little tears of laughter flying off both sides
        arc = int((st * 10.0) % 4)
        canvas.px(bx - 2 - arc // 2, by + 3 - arc // 2, pal.TEAR_BLUE)
        canvas.px(bx + bw + 1 + arc // 2, by + 3 - arc // 2, pal.TEAR_BLUE)

    elif state == "mischief_type":
        # Cheeky Clawd typing a playful snippet into a nearby text box!
        tap = int(st * 16.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="mischief",
            left_arm_dy=tap,
            right_arm_dy=1 - tap,
            blush=True,
        )
        _draw_terminal_bubble(canvas, cx, by - 17, st * 2.2)

    elif state == "mischief_click":
        # Cheeky paw poke downward/sideways with golden click ring!
        poke = st < dur * 0.55
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (1 if poke else 0),
            eye_mode="mischief",
            right_arm_dy=2 if poke else -1,
            blush=True,
        )
        if poke:
            px_c, py_c = bx + bw + 4, fy - 3
            canvas.px(px_c, py_c, pal.POKE_FLASH)
            canvas.px(px_c - 2, py_c, pal.SPARKLE_WHITE)
            canvas.px(px_c + 2, py_c, pal.SPARKLE_WHITE)
            canvas.px(px_c, py_c - 2, pal.SPARKLE_WHITE)
            canvas.px(px_c, py_c + 2, pal.SPARKLE_WHITE)

    elif state == "mischief_close":
        # Cheeky Clawd slapping a bright red [X] close badge!
        slap = st >= dur * 0.35 and st <= dur * 0.80
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (2 if slap else 0),
            eye_mode="mischief",
            left_arm_dy=-1 if slap else 0,
            right_arm_dy=-2 if slap else 1,
            arms_up=slap,
            blush=True,
        )
        # Red pixel [X] close badge above right paw
        rx, ry = bx + bw + 1, by - 9
        canvas.rect(rx, ry, 9, 9, pal.ANGRY_RED if slap else pal.ANGRY_DARK)
        canvas.rect(rx + 1, ry + 1, 7, 7, pal.ERR_BG)
        canvas.text(rx + 3, ry + 2, "X", pal.SPARKLE_WHITE if slap else pal.ERR_LIGHT)
        if slap:
            _draw_sparkle(canvas, rx + 4, ry - 3, int(st * 12) % 2)

    elif state == "dizzy":
        # Wobbling left & right with spinning eyes + 3 orbiting golden stars!
        wobble = int(round(math.sin(st * 7.0) * 2.0))
        _draw_ground_shadow(canvas, cx + wobble, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + wobble,
            fy,
            eye_mode="dizzy",
            leg_phase=st,
            left_arm_dy=1 if wobble > 0 else -1,
            right_arm_dy=-1 if wobble > 0 else 1,
            blush=True,
        )
        # 3 stars orbiting elliptically above Clawd's head
        for i in range(3):
            ang = st * 4.6 + i * (2.0 * math.pi / 3.0)
            sx = int(cx + wobble + math.cos(ang) * 11.0)
            sy = int(by - 7 + math.sin(ang) * 3.0)
            canvas.px(sx, sy, pal.STAR_EYE)
            canvas.px(sx - 1, sy, pal.SPARKLE_WHITE)
            canvas.px(sx + 1, sy, pal.SPARKLE_WHITE)
            canvas.px(sx, sy - 1, pal.SPARKLE_WHITE)
            canvas.px(sx, sy + 1, pal.SPARKLE_WHITE)

    elif state == "startled":
        # Sudden jump of surprise with bright '!' overhead!
        prog = min(1.0, st / max(0.1, dur))
        hop = -int(round(math.sin(min(1.0, prog * 2.2) * math.pi) * 9.0)) if prog < 0.45 else 0
        _draw_ground_shadow(canvas, cx, fy, 12 if hop else 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + hop,
            eye_mode="surprised",
            leg_mode="tuck" if hop < -2 else "idle",
            arms_up=True,
        )
        # Bright exclamation mark above head
        canvas.rect(cx - 1, by - 11, 2, 5, pal.ERR_RED)
        canvas.rect(cx - 1, by - 5, 2, 2, pal.ERR_RED)
        canvas.px(cx - 1, by - 11, pal.SPARKLE_WHITE)

    elif state == "pizza":
        # Delicious pixel pizza slice snack with munching animation & crumbs!
        munch = int(st * 6.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 18)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx - 2,
            fy,
            eye_mode="happy" if munch == 0 else "cozy",
            look_x=1,
            right_arm_dy=-1 - munch,
            blush=True,
        )
        # Pixel pizza slice held in right paw
        px_p, py_p = bx + bw + 1, by + 1 - munch
        pizza_rows = [
            "CCCCCCC",
            ".YYYYY.",
            ".YPYYP.",
            "..YYY..",
            "..YPY..",
            "...Y...",
        ]
        cmap = {
            "C": pal.PIZZA_CRUST,
            "Y": pal.PIZZA_CHEESE,
            "P": pal.PIZZA_PEPPERONI,
        }
        canvas.blit(px_p, py_p, pizza_rows, cmap)
        # Falling tiny crumbs
        crumb_y = fy - 1 - int((st * 12) % 6)
        canvas.px(px_p + 2, crumb_y, pal.PIZZA_CRUST)
        canvas.px(px_p + 4, crumb_y + 2, pal.PIZZA_CHEESE)

    elif state == "gaming":
        # Retro pixel gamepad + frantic button mashing + floating pixel heart/sparks!
        mash = int(st * 14.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (1 if int(st * 7) % 3 == 0 else 0),
            eye_mode="focused",
            left_arm_dy=mash,
            right_arm_dy=1 - mash,
        )
        # Cute pixel controller held in front of Clawd
        gx, gy = cx - 6, by + 6
        canvas.rect(gx, gy, 12, 5, pal.PAD_BODY)
        canvas.hline(gx + 1, gy, 10, pal.PAD_LIGHT)
        # D-pad left
        canvas.px(gx + 2, gy + 2, pal.SPARKLE_WHITE)
        canvas.px(gx + 1, gy + 2, pal.PAD_LIGHT)
        canvas.px(gx + 3, gy + 2, pal.PAD_LIGHT)
        canvas.px(gx + 2, gy + 1, pal.PAD_LIGHT)
        canvas.px(gx + 2, gy + 3, pal.PAD_LIGHT)
        # A / B buttons right (flashing as Clawd mashes!)
        canvas.px(gx + 8, gy + 2, pal.SPARKLE_WHITE if mash == 0 else pal.PAD_BTN_A)
        canvas.px(gx + 10, gy + 1, pal.SPARKLE_WHITE if mash == 1 else pal.PAD_BTN_B)
        # Pixel extra-life heart floating above during win streak
        if st > dur * 0.55:
            _draw_heart(canvas, cx, by - 7 - int((st * 6) % 4), scale=1)

    elif state == "reading":
        # Reading a pixel book/docs -> eureka golden lightbulb idea at the end!
        eureka = (st / dur) >= 0.65
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (1 if eureka else 0),
            eye_mode="excited" if False else ("happy" if eureka else "focused"),
            look_x=0 if eureka else (-1 if int(st * 1.5) % 2 == 0 else 1),
            left_arm_dy=-1 if eureka else 1,
            right_arm_dy=-1 if eureka else 1,
            blush=eureka,
        )
        # Open pixel book held in front
        bk_x, bk_y = cx - 6, by + 6
        canvas.rect(bk_x, bk_y, 12, 6, pal.BOOK_COVER)
        canvas.rect(bk_x + 1, bk_y + 1, 4, 4, pal.BOOK_PAGE)
        canvas.rect(bk_x + 7, bk_y + 1, 4, 4, pal.BOOK_PAGE)
        canvas.vline(bk_x + 5, bk_y, 6, pal.BOOK_DARK)
        canvas.vline(bk_x + 6, bk_y, 6, pal.BOOK_DARK)
        # Tiny text lines on pages
        canvas.hline(bk_x + 2, bk_y + 2, 2, pal.LAPTOP_LIGHT)
        canvas.hline(bk_x + 8, bk_y + 2, 2, pal.LAPTOP_LIGHT)
        canvas.hline(bk_x + 8, bk_y + 4, 2, pal.BODY_MAIN)

        if eureka:
            # Glowing pixel lightbulb 💡 above head!
            lx, ly = cx - 2, by - 13
            canvas.rect(lx + 1, ly, 3, 1, pal.BULB_GLOW)
            canvas.rect(lx, ly + 1, 5, 3, pal.BULB_CORE)
            canvas.px(lx + 1, ly + 1, pal.SPARKLE_WHITE)
            canvas.rect(lx + 1, ly + 4, 3, 2, pal.BULB_CORE)
            canvas.hline(lx + 1, ly + 6, 3, pal.JETPACK_METAL)
            # Light rays
            if int(st * 8) % 2 == 0:
                canvas.px(lx - 2, ly + 2, pal.BULB_GLOW)
                canvas.px(lx + 6, ly + 2, pal.BULB_GLOW)
                canvas.px(lx + 2, ly - 2, pal.BULB_GLOW)

    elif state == "juggle":
        # Juggling 3 colorful pixel balls in a lively figure-arc overhead!
        toss = int(st * 8.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="happy",
            look_x=-1 if toss == 0 else 1,
            left_arm_dy=-2 if toss == 0 else 1,
            right_arm_dy=1 if toss == 0 else -2,
            blush=True,
        )
        ball_cols = (pal.BODY_MAIN, pal.CODE_GREEN, pal.NOTE_BLUE)
        for i in range(3):
            ang = st * 5.2 + i * (2.0 * math.pi / 3.0)
            jx = int(cx + math.cos(ang) * 11.0)
            jy = int(by - 5 - abs(math.sin(ang)) * 13.0)
            canvas.rect(jx - 1, jy - 1, 3, 3, ball_cols[i])
            canvas.px(jx - 1, jy - 1, pal.SPARKLE_WHITE)

    elif state == "fishing":
        # Relaxed pixel fishing rod -> bobber tug -> golden fish catch!
        caught = (st / dur) >= 0.72
        _draw_ground_shadow(canvas, cx - 4, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx - 4,
            fy - (2 if caught and int(st * 10) % 2 == 0 else 0),
            eye_mode="excited" if False else ("happy" if caught else "cozy"),
            look_x=1,
            right_arm_dy=-2 if caught else -1,
            blush=caught,
        )
        # Rod extending up-right from right paw
        rod_x0, rod_y0 = bx + bw + 1, by + 4
        rod_x1, rod_y1 = rod_x0 + 13, by - 9
        canvas.line(rod_x0, rod_y0, rod_x1, rod_y1, pal.ROD_WOOD)
        if caught:
            # Golden pixel fish dangling proudly on the line!
            canvas.vline(rod_x1, rod_y1 + 1, 8, pal.LINE_WHITE)
            fx, fy_f = rod_x1 - 2, rod_y1 + 9
            canvas.rect(fx, fy_f, 5, 3, pal.FISH_GOLD)
            canvas.hline(fx + 1, fy_f, 3, pal.FISH_LIGHT)
            canvas.px(fx - 1, fy_f, pal.FISH_GOLD)
            canvas.px(fx - 1, fy_f + 2, pal.FISH_GOLD)
            canvas.px(fx + 3, fy_f + 1, pal.EYES)
            _draw_sparkle(canvas, fx + 2, fy_f - 4, int(st * 10) % 2)
        else:
            # Fishing line dropping down with red-and-white bobber!
            tug = 2 if (st / dur) > 0.55 and int(st * 12) % 2 == 0 else 0
            bob_y = fy - 3 + tug
            canvas.vline(rod_x1, rod_y1 + 1, max(2, bob_y - rod_y1), pal.LINE_WHITE)
            canvas.rect(rod_x1 - 1, bob_y, 3, 2, pal.ANGRY_RED)
            canvas.hline(rod_x1 - 1, bob_y + 2, 3, pal.SPARKLE_WHITE)

    elif state == "rocket":
        # Mini pixel jetpack blast-off across the screen with roaring flames!
        shake = -1 if int(st * 22) % 2 == 0 else 1
        bx, by, bw, bh = _draw_clawd_body(
            canvas,
            cx + shake,
            fy - 8,
            eye_mode="starry",
            leg_mode="tuck",
            arms_up=True,
            blush=True,
        )
        # Dual mini jetpack thrusters peeking behind Clawd's sides
        canvas.rect(bx - 3, by + 3, 3, 6, pal.JETPACK_METAL)
        canvas.vline(bx - 3, by + 3, 6, pal.JETPACK_DARK)
        canvas.rect(bx + bw, by + 3, 3, 6, pal.JETPACK_METAL)
        canvas.vline(bx + bw + 2, by + 3, 6, pal.JETPACK_DARK)
        # Roaring animated pixel flames + smoke puffs underneath!
        flen = 5 + (int(st * 24) % 4)
        for tx in (bx - 2, bx + bw + 1):
            canvas.rect(tx - 1, by + 9, 3, flen, pal.FLAME_OUTER)
            canvas.vline(tx, by + 9, max(2, flen - 1), pal.FLAME_MID)
            canvas.vline(tx, by + 9, max(1, flen - 3), pal.FLAME_CORE)
            # Exhaust smoke puff
            smoke_y = by + 10 + flen + int((st * 16) % 4)
            canvas.rect(tx - 1, smoke_y, 2, 2, pal.STEAM_2)

    elif state == "rain_umbrella":
        # Raincloud + falling rain + Clawd cozy under terracotta-cream umbrella
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="cozy",
            right_arm_dy=-1,
            blush=True,
        )
        _draw_umbrella_and_rain(canvas, cx, by, st)

    elif state == "hop_react":
        # Quick cheerful jump reaction on click
        prog = min(1.0, st / max(0.1, dur))
        arc = math.sin(prog * math.pi)
        jump_y = -int(round(arc * 10.0))
        _draw_ground_shadow(canvas, cx, fy, max(10, int(16 - arc * 5)))
        bx, by, _, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + jump_y,
            eye_mode="happy",
            leg_mode="tuck" if arc > 0.35 else "idle",
            arms_up=arc > 0.25,
            blush=True,
        )
        if arc > 0.45:
            _draw_sparkle(canvas, cx + 11, by - 2, int(st * 12) % 2)

    elif state == "wave_react":
        # Friendly pixel wave reaction on click
        wave = -2 if int(st * 10.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 16)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="happy",
            right_arm_dy=wave - 2,
            blush=True,
        )
        # Cute little wave accent lines
        if int(st * 10.0) % 2 == 0:
            canvas.px(bx + bw + 3, by + 1, pal.BODY_HIGHLIGHT)
            canvas.px(bx + bw + 4, by + 2, pal.BODY_HIGHLIGHT)

    else:
        _draw_ground_shadow(canvas, cx, fy, 16)
        _draw_clawd_body(canvas, cx, fy, eye_mode=eye_mode)

    # --- Floating Heart Overlay when petted / hovered gently ---
    if rs.pet_timer > 0.0 and state not in ("grabbed", "falling", "parachute"):
        prog = 1.0 - min(1.0, rs.pet_timer / 1.8)
        hy = int(fy - 18 - prog * 14)
        hx = int(cx + math.sin(prog * 6.0) * 3.0)
        _draw_heart(canvas, hx, hy, scale=1)
        if prog > 0.35:
            _draw_heart(canvas, cx - 8, hy + 5, scale=1)


def create_tray_icon() -> QIcon:
    """Generate a crisp pixel-art Clawd icon for the Windows system tray."""
    mini = PixelCanvas(24, 24)
    _draw_clawd_body(mini, 12, 20, eye_mode="normal")
    pixmap = QPixmap.fromImage(mini.scaled_image(2))  # Crisp 48x48 nearest-neighbor
    return QIcon(pixmap)
