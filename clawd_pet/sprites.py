"""High-definition 128x128 pixel-art renderer matching official Claude Clawd proportions.

Official Clawd geometry (exact 12x8 unit grid at 3 logical px/unit = 36x24 px):
- Main torso: 24x18 px in clean official Claude terracotta (#d87656)
- Side arms: 6x6 px wide chunky horizontal arms sticking out left & right
- Legs: 4 tall slender 3x6 px legs with exact [3, 6, 3] px gaps
- Eyes: crisp 3x3 px dark squares (#0c0b0a) inset 3 px from top and torso edges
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
    facing: int = 1
    is_blinking: bool = False
    look_dir: int = 0
    drag_sway: float = 0.0
    pet_timer: float = 0.0
    bug_offset_x: float = 0.0
    bug_offset_y: float = 0.0
    bug_squashed: bool = False
    climb_side: int = 1
    jump_arc: float = 0.0
    audio_peak: float = 0.0
    on_ground: bool = True
    paused: bool = False


def _draw_heart(canvas: PixelCanvas, cx: int, cy: int, scale: int = 1) -> None:
    """Draw a crisp HD 9x8 pixel heart centered at (cx, cy)."""
    rows = [
        ".RR...RR.",
        "RLLR.RRRR",
        "RLRRRRRRR",
        "RRRRRRRRR",
        ".RRRRRRR.",
        "..RRRRR..",
        "...RRR...",
        "....D....",
    ]
    cmap = {"R": pal.HEART_MAIN, "L": pal.HEART_LIGHT, "D": pal.HEART_DARK}
    w = len(rows[0]) * scale
    h = len(rows) * scale
    canvas.blit(cx - w // 2, cy - h // 2, rows, cmap, scale=scale)


def _draw_sparkle(canvas: PixelCanvas, cx: int, cy: int, phase: int = 0) -> None:
    """Draw a crisp HD 9x9 four-point pixel star sparkle."""
    if phase % 2 == 0:
        canvas.rect(cx - 1, cy - 1, 3, 3, pal.SPARKLE_WHITE)
        canvas.hline(cx - 4, cy, 9, pal.SPARKLE_GOLD)
        canvas.vline(cx, cy - 4, 9, pal.SPARKLE_GOLD)
        canvas.hline(cx - 2, cy, 5, pal.SPARKLE_WHITE)
        canvas.vline(cx, cy - 2, 5, pal.SPARKLE_WHITE)
    else:
        canvas.rect(cx - 1, cy - 1, 3, 3, pal.SPARKLE_GOLD)
        for d in (2, 3):
            canvas.px(cx - d, cy - d, pal.SPARKLE_WHITE)
            canvas.px(cx + d, cy - d, pal.SPARKLE_WHITE)
            canvas.px(cx - d, cy + d, pal.SPARKLE_WHITE)
            canvas.px(cx + d, cy + d, pal.SPARKLE_WHITE)


def _draw_ground_shadow(canvas: PixelCanvas, cx: int, y: int, width: int = 28) -> None:
    half = width // 2
    canvas.hline(cx - half + 2, y, width - 4, pal.GROUND_SHADOW)
    canvas.hline(cx - half, y + 1, width, pal.GROUND_SHADOW_SOFT)
    canvas.hline(cx - half + 4, y + 2, max(4, width - 8), pal.GROUND_SHADOW_SOFT)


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
    """Draw official Claude Clawd mascot at exact HD 36x24 proportions.

    Returns (body_left, body_top, body_width, body_height) for attaching HD props.
    """
    bw = 24 + squash_x * 2
    bh = max(12, 18 - squash_y * 2)
    leg_h = max(3, 6 - squash_y)
    arm_w = 6
    arm_h = 6

    bx = cx - bw // 2 + body_tilt_x
    by = foot_y - leg_h - bh

    # --- 4 Tall Slender Official Legs ([0, 6, 15, 21] on 24px torso) ---
    leg_offsets = [0, 6, bw - 9, bw - 3]
    for i, ox in enumerate(leg_offsets):
        lx = bx + ox
        ly = by + bh
        lh = leg_h
        dx = 0
        dy = 0

        if leg_mode == "walk":
            step = math.sin(leg_phase * 2.0 * math.pi + (0.0 if i % 2 == 0 else math.pi))
            if step > 0.25:
                dy = -2
                lh = max(3, leg_h - 1)
            elif step < -0.25:
                dx = 1 if i < 2 else -1
        elif leg_mode == "dangle_kick":
            kick = math.sin(leg_phase * 18.0 + i * 1.65)
            dx = int(round(kick * 2.4))
            dy = 2 if kick > 0.35 else (0 if kick > -0.35 else -2)
            lh = 6
        elif leg_mode == "parachute_dangle":
            sway = math.sin(leg_phase * 4.2 + i * 0.7)
            dx = int(round(sway * 1.8))
            dy = 0 if i in (0, 3) else 1
            lh = 6
        elif leg_mode == "tuck":
            dy = -2
            lh = 4
            dx = -1 if i < 2 else 1
        elif leg_mode == "dance":
            step = math.sin(leg_phase * 10.0 + i * 1.4)
            if step > 0.2:
                dy = -2
                lh = 4
            dx = int(round(math.cos(leg_phase * 5.0) * 1.8))

        canvas.rect(lx + dx, ly + dy, 3, lh, pal.LEGS)
        canvas.hline(lx + dx, ly + dy, 3, pal.BODY_SHADOW)

    # --- Clean Iconic Official Torso (#d87656) ---
    canvas.rect(bx, by, bw, bh, pal.BODY_MAIN)
    # Subtle refined 1px top highlight & 1px bottom underside shading (keeps official flat cleanliness!)
    canvas.hline(bx, by, bw, pal.BODY_HIGHLIGHT)
    canvas.hline(bx, by + bh - 1, bw, pal.BODY_SHADOW)

    # --- Iconic Wide Chunky Side Arms (6x6 px on left & right) ---
    if arms_up:
        # Raised cheerful / parachute / panic arms
        ly_a = by + 1 + left_arm_dy
        ry_a = by + 1 + right_arm_dy
    else:
        # Official mid-upper arm placement (6px down from top of torso, right below eyes)
        arm_base_y = by + max(4, bh // 3)
        ly_a = arm_base_y + left_arm_dy
        ry_a = arm_base_y + right_arm_dy

    canvas.rect(bx - arm_w, ly_a, arm_w, arm_h, pal.BODY_MAIN)
    canvas.hline(bx - arm_w, ly_a, arm_w, pal.BODY_HIGHLIGHT)
    canvas.hline(bx - arm_w, ly_a + arm_h - 1, arm_w, pal.BODY_SHADOW)

    canvas.rect(bx + bw, ry_a, arm_w, arm_h, pal.BODY_MAIN)
    canvas.hline(bx + bw, ry_a, arm_w, pal.BODY_HIGHLIGHT)
    canvas.hline(bx + bw, ry_a + arm_h - 1, arm_w, pal.BODY_SHADOW)

    # --- Crisp Official Square Dark Eyes (#0c0b0a, 3x3 inset 3px from edges) ---
    eye_y = by + (3 if bh >= 16 else 2)
    look_shift = look_x * 2
    left_ex = bx + 3 + look_shift
    right_ex = bx + bw - 6 + look_shift

    if eye_mode == "normal":
        canvas.rect(left_ex, eye_y, 3, 3, pal.EYES)
        canvas.rect(right_ex, eye_y, 3, 3, pal.EYES)
    elif eye_mode == "blink" or eye_mode == "sleep":
        canvas.hline(left_ex, eye_y + 1, 4, pal.EYES)
        canvas.hline(right_ex - 1, eye_y + 1, 4, pal.EYES)
    elif eye_mode == "happy":
        # Crisp HD ^ ^ eyes
        for ex in (left_ex, right_ex):
            canvas.px(ex - 1, eye_y + 3, pal.EYES)
            canvas.px(ex, eye_y + 2, pal.EYES)
            canvas.px(ex + 1, eye_y + 1, pal.EYES)
            canvas.px(ex + 2, eye_y + 2, pal.EYES)
            canvas.px(ex + 3, eye_y + 3, pal.EYES)
            canvas.px(ex, eye_y + 1, pal.EYES)
            canvas.px(ex + 2, eye_y + 1, pal.EYES)
    elif eye_mode == "surprised":
        # Wide startled 4x5 eyes with bright glint + small 'o' mouth
        for ex in (left_ex, right_ex):
            canvas.rect(ex, eye_y - 1, 4, 5, pal.EYES)
            canvas.px(ex + 1, eye_y, pal.SPARKLE_WHITE)
        mx = bx + bw // 2 - 2
        canvas.rect(mx, eye_y + 6, 4, 4, pal.MOUTH_DARK)
        canvas.rect(mx + 1, eye_y + 7, 2, 2, pal.OUTLINE_SOFT)
    elif eye_mode == "focused":
        # Concentrated slightly narrowed eyes
        canvas.rect(left_ex, eye_y + 1, 3, 2, pal.EYES)
        canvas.rect(right_ex, eye_y + 1, 3, 2, pal.EYES)
    elif eye_mode == "cozy":
        # Soft relaxed smiling arcs
        for ex in (left_ex, right_ex):
            canvas.hline(ex, eye_y + 1, 3, pal.EYES)
            canvas.px(ex - 1, eye_y + 2, pal.EYES)
            canvas.px(ex + 3, eye_y + 2, pal.EYES)
    elif eye_mode == "angry":
        # Furrowed V-brows + intense eyes + grumpy frown
        canvas.rect(left_ex, eye_y + 1, 3, 3, pal.EYES)
        canvas.rect(right_ex, eye_y + 1, 3, 3, pal.EYES)
        canvas.line(left_ex - 1, eye_y - 1, left_ex + 3, eye_y + 1, pal.EYES)
        canvas.line(right_ex + 3, eye_y - 1, right_ex - 1, eye_y + 1, pal.EYES)
        mx = bx + bw // 2 - 2
        canvas.hline(mx, eye_y + 7, 4, pal.MOUTH_DARK)
        canvas.px(mx - 1, eye_y + 8, pal.MOUTH_DARK)
        canvas.px(mx + 4, eye_y + 8, pal.MOUTH_DARK)
    elif eye_mode == "love":
        # Crisp 5x4 pixel heart eyes!
        heart_eye = [
            ".R.R.",
            "RRRRR",
            ".RRR.",
            "..D..",
        ]
        cmap = {"R": pal.HEART_MAIN, "D": pal.HEART_DARK}
        canvas.blit(left_ex - 1, eye_y, heart_eye, cmap)
        canvas.blit(right_ex - 1, eye_y, heart_eye, cmap)
    elif eye_mode == "confused":
        # One tall wide eye, one squinting eye + crooked mouth
        canvas.rect(left_ex, eye_y, 3, 4, pal.EYES)
        canvas.hline(right_ex, eye_y + 2, 4, pal.EYES)
        mx = bx + bw // 2 - 1
        canvas.hline(mx, eye_y + 7, 2, pal.MOUTH_DARK)
        canvas.hline(mx + 2, eye_y + 6, 2, pal.MOUTH_DARK)
    elif eye_mode == "starry":
        # Bright 5x5 golden star eyes + happy smile
        star = [
            "..Y..",
            ".YWY.",
            "YWWWY",
            ".YWY.",
            "..Y..",
        ]
        cmap = {"Y": pal.STAR_EYE, "W": pal.SPARKLE_WHITE}
        canvas.blit(left_ex - 1, eye_y - 1, star, cmap)
        canvas.blit(right_ex - 1, eye_y - 1, star, cmap)
        mx = bx + bw // 2 - 2
        canvas.rect(mx, eye_y + 6, 4, 3, pal.MOUTH_DARK)
        canvas.hline(mx + 1, eye_y + 8, 2, pal.MOUTH_TONGUE)
    elif eye_mode == "yawn":
        # Sleepy closed slits + big cozy yawning mouth
        canvas.hline(left_ex, eye_y + 1, 4, pal.EYES)
        canvas.hline(right_ex - 1, eye_y + 1, 4, pal.EYES)
        mx = bx + bw // 2 - 3
        canvas.rect(mx, eye_y + 4, 6, 6, pal.MOUTH_DARK)
        canvas.rect(mx + 1, eye_y + 8, 4, 2, pal.MOUTH_TONGUE)
    elif eye_mode == "laugh" or eye_mode == "mischief":
        # Expressive > < eyes
        canvas.line(left_ex - 1, eye_y, left_ex + 2, eye_y + 2, pal.EYES)
        canvas.line(left_ex + 2, eye_y + 2, left_ex - 1, eye_y + 4, pal.EYES)
        canvas.line(right_ex + 3, eye_y, right_ex, eye_y + 2, pal.EYES)
        canvas.line(right_ex, eye_y + 2, right_ex + 3, eye_y + 4, pal.EYES)
        if eye_mode == "laugh":
            mx = bx + bw // 2 - 2
            canvas.rect(mx, eye_y + 6, 4, 3, pal.MOUTH_DARK)
            canvas.hline(mx + 1, eye_y + 8, 2, pal.MOUTH_TONGUE)
        else:
            # Cheeky cat-grin :3
            mx = bx + bw // 2 - 3
            canvas.px(mx, eye_y + 6, pal.EYES)
            canvas.px(mx + 1, eye_y + 7, pal.EYES)
            canvas.px(mx + 2, eye_y + 6, pal.EYES)
            canvas.px(mx + 3, eye_y + 6, pal.EYES)
            canvas.px(mx + 4, eye_y + 7, pal.EYES)
            canvas.px(mx + 5, eye_y + 6, pal.EYES)
    elif eye_mode == "dizzy":
        # Spinning spiral 5x5 eyes + wavy mouth
        phase = int(leg_phase * 10.0) % 4
        offs = ((1, 1), (3, 1), (3, 3), (1, 3))[phase]
        for ex in (left_ex - 1, right_ex - 1):
            canvas.rect(ex, eye_y - 1, 5, 5, pal.EYES)
            canvas.rect(ex + 1, eye_y, 3, 3, pal.BODY_MAIN)
            canvas.px(ex + 2, eye_y + 1, pal.EYES)
            canvas.px(ex + offs[0], eye_y - 1 + offs[1], pal.SPARKLE_WHITE)
        mx = bx + bw // 2 - 3
        for k in range(6):
            canvas.px(mx + k, eye_y + 7 + (k % 2), pal.MOUTH_DARK)

    # Soft rosy pixel cheeks
    if blush:
        canvas.rect(bx + 1, eye_y + 5, 3, 2, pal.BLUSH)
        canvas.rect(bx + bw - 4, eye_y + 5, 3, 2, pal.BLUSH)

    return bx, by, bw, bh


def _draw_parachute(
    canvas: PixelCanvas,
    canopy_cx: int,
    canopy_top: int,
    left_hand: tuple[int, int],
    right_hand: tuple[int, int],
) -> None:
    """Draw a lush HD 56x22 terracotta-and-cream 5-panel scalloped pixel parachute."""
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
    cmap = {
        "T": pal.CHUTE_TERRA,
        "t": pal.CHUTE_TERRA_DARK,
        "C": pal.CHUTE_CREAM,
        "c": pal.CHUTE_CREAM_SHADE,
        "d": pal.CHUTE_RIM,
    }
    w = len(rows[0]) * 2
    x0 = canopy_cx - w // 2
    y0 = canopy_top

    # Crisp pixel rigging cords behind scalloped rim
    rim_y = y0 + 18
    canvas.line(x0 + 5, rim_y, left_hand[0], left_hand[1], pal.CHUTE_CORD)
    canvas.line(x0 + 20, rim_y, left_hand[0] + 2, left_hand[1], pal.CHUTE_CORD)
    canvas.line(x0 + 35, rim_y, right_hand[0] - 2, right_hand[1], pal.CHUTE_CORD)
    canvas.line(x0 + 50, rim_y, right_hand[0], right_hand[1], pal.CHUTE_CORD)

    canvas.blit(x0, y0, rows, cmap, scale=2)
    # Crisp sunlight sheen along canopy dome
    canvas.hline(x0 + 20, y0 + 1, 16, pal.CHUTE_TERRA_HI)
    canvas.hline(x0 + 22, y0 + 3, 12, pal.SPARKLE_WHITE)


def _draw_laptop(canvas: PixelCanvas, x: int, foot_y: int, t: float, celebrate: bool) -> None:
    """Draw a sleek HD pixel laptop with multi-color syntax-highlighted code."""
    base_y = foot_y - 5
    # Aluminum/space-gray laptop base
    canvas.rect(x, base_y, 32, 5, pal.LAPTOP_BODY)
    canvas.hline(x + 1, base_y, 30, pal.LAPTOP_LIGHT)
    canvas.hline(x, base_y + 4, 32, pal.LAPTOP_DARK)
    # Crisp keyboard keycap rows
    for kx in range(x + 3, x + 28, 3):
        canvas.rect(kx, base_y + 1, 2, 1, pal.LAPTOP_DARK)
        canvas.rect(kx + 1, base_y + 3, 2, 1, pal.LAPTOP_DARK)

    # Raised dark bezel & glowing display
    sx = x + 6
    sy = base_y - 21
    canvas.rect(sx, sy, 26, 21, pal.LAPTOP_DARK)
    canvas.hline(sx + 1, sy, 24, pal.LAPTOP_LIGHT)
    canvas.rect(sx + 1, sy + 1, 24, 19, pal.LAPTOP_BEZEL)
    canvas.rect(sx + 2, sy + 2, 22, 17, pal.LAPTOP_SCREEN)

    # Tiny top window chrome dots inside screen
    canvas.px(sx + 3, sy + 3, pal.BODY_MAIN)
    canvas.px(sx + 5, sy + 3, pal.SPARKLE_GOLD)
    canvas.px(sx + 7, sy + 3, pal.CODE_GREEN)

    if celebrate:
        # Commit success check mark + green status bar!
        canvas.text(sx + 9, sy + 6, "✓", pal.CODE_GREEN)
        canvas.rect(sx + 4, sy + 15, 18, 2, pal.CODE_MINT)
    else:
        step = int(t * 9.0)
        code_lines = [
            (0, 10, pal.CODE_PEACH),
            (2, 14, pal.CODE_GREEN),
            (2, 9, pal.CODE_BLUE),
            (4, 12, pal.CODE_PEACH_LIGHT),
            (2, 11, pal.CODE_MINT),
            (0, 13, pal.CODE_PEACH),
            (2, 12, pal.CODE_GREEN),
        ]
        for row_idx in range(5):
            indent, length, col = code_lines[(row_idx + step // 4) % len(code_lines)]
            ly = sy + 6 + row_idx * 3
            if row_idx == 4:
                typed = 2 + (step % max(3, length))
                w_line = min(typed, 18 - indent)
                canvas.rect(sx + 3 + indent, ly, w_line, 2, col)
                if (step % 2) == 0:
                    cur_x = min(sx + 3 + indent + w_line + 1, sx + 22)
                    canvas.rect(cur_x, ly, 2, 2, pal.SPARKLE_WHITE)
            else:
                canvas.rect(sx + 3 + indent, ly, min(length, 18 - indent), 2, col)


def _draw_coffee_mug(canvas: PixelCanvas, x: int, y: int, t: float) -> None:
    """Draw a detailed HD ceramic coffee mug with layered curling steam."""
    canvas.rect(x, y, 14, 13, pal.MUG_WHITE)
    canvas.vline(x + 13, y, 13, pal.MUG_SHADE)
    canvas.vline(x + 12, y + 1, 11, pal.MUG_SHADE)
    canvas.hline(x, y + 12, 14, pal.MUG_RIM)
    # Espresso & crema surface
    canvas.rect(x + 2, y, 10, 2, pal.MUG_COFFEE)
    canvas.hline(x + 3, y, 6, pal.MUG_CREMA)
    # Signature terracotta Claude stripe
    canvas.rect(x + 1, y + 6, 12, 3, pal.BODY_MAIN)
    canvas.hline(x + 1, y + 6, 12, pal.BODY_HIGHLIGHT)
    # Curved mug handle
    canvas.rect(x + 14, y + 2, 3, 2, pal.MUG_WHITE)
    canvas.rect(x + 16, y + 4, 2, 5, pal.MUG_SHADE)
    canvas.rect(x + 14, y + 9, 3, 2, pal.MUG_SHADE)

    # Multi-layered curling steam wisps
    phase = t * 4.0
    for i in range(3):
        base_x = x + 3 + i * 4
        for dy in range(2, 14, 2):
            wave = int(round(math.sin(phase - dy * 0.45 + i * 1.9) * 1.8))
            sy = y - dy - int((phase * 1.2 + i) % 3)
            col = pal.STEAM_1 if dy < 8 else pal.STEAM_2
            canvas.rect(base_x + wave, sy, 2, 2, col)


def _draw_terminal_bubble(canvas: PixelCanvas, cx: int, top_y: int, t: float) -> None:
    """Draw a sleek HD Claude Code terminal speech bubble with >_ and blinking cursor."""
    bw, bh = 42, 22
    x0 = cx - bw // 2
    y0 = top_y

    canvas.rect(x0 + 2, y0, bw - 4, bh, pal.TERM_BORDER)
    canvas.rect(x0, y0 + 2, bw, bh - 4, pal.TERM_BORDER)
    canvas.rect(x0 + 2, y0 + 2, bw - 4, bh - 4, pal.TERM_BG)

    # Speech pointer tail
    canvas.rect(cx - 3, y0 + bh, 6, 2, pal.TERM_BORDER)
    canvas.rect(cx - 2, y0 + bh, 4, 1, pal.TERM_BG)
    canvas.rect(cx - 1, y0 + bh + 2, 2, 2, pal.TERM_BORDER)

    # Window traffic-light dots
    canvas.rect(x0 + 4, y0 + 4, 2, 2, pal.BODY_MAIN)
    canvas.rect(x0 + 8, y0 + 4, 2, 2, pal.SPARKLE_GOLD)
    canvas.rect(x0 + 12, y0 + 4, 2, 2, pal.CODE_GREEN)

    # Prompt `>`
    canvas.text(x0 + 6, y0 + 10, ">", pal.TERM_PROMPT)

    # Animated typed command blocks + crisp blinking green cursor
    step = int(t * 3.5)
    bars = step % 5
    for i in range(bars):
        canvas.rect(x0 + 13 + i * 4, y0 + 13, 3, 2, pal.TERM_TEXT)
    if int(t * 3.0) % 2 == 0:
        cur_x = x0 + 13 + bars * 4
        canvas.rect(cur_x, y0 + 10, 4, 7, pal.TERM_CURSOR)


def _draw_sunglasses(canvas: PixelCanvas, bx: int, by: int, bw: int, drop_y: int, t: float) -> None:
    """Draw sleek HD Deal-With-It pixel sunglasses with dual-tone animated shine."""
    gy = by + 2 + drop_y
    canvas.rect(bx - 1, gy, bw + 2, 2, pal.GLASSES_FRAME)
    # Left & right lenses
    canvas.rect(bx + 1, gy, 9, 7, pal.GLASSES_LENS)
    canvas.rect(bx + bw - 10, gy, 9, 7, pal.GLASSES_LENS)
    # Frame highlights & bridge
    canvas.rect(bx + 10, gy + 1, bw - 20, 2, pal.GLASSES_FRAME)
    canvas.hline(bx + 2, gy + 7, 7, pal.GLASSES_FRAME)
    canvas.hline(bx + bw - 9, gy + 7, 7, pal.GLASSES_FRAME)

    # Animated sweeping diagonal specular gleam
    sweep = int((t * 22.0) % 28)
    for lx_start in (bx + 1, bx + bw - 10):
        for dy in range(7):
            gx = lx_start + sweep - dy - 4
            if lx_start <= gx < lx_start + 9:
                canvas.px(gx, gy + dy, pal.GLASSES_GLINT)
            if lx_start <= gx + 1 < lx_start + 9:
                canvas.px(gx + 1, gy + dy, pal.GLASSES_GLINT)
            if lx_start <= gx - 1 < lx_start + 9:
                canvas.px(gx - 1, gy + dy, pal.GLASSES_GLINT_SOFT)


def _draw_headphones(canvas: PixelCanvas, bx: int, by: int, bw: int, t: float) -> None:
    """Draw contoured HD headphones + floating colorful 5x7 musical notes ♪."""
    # Arching headband with metallic top highlight
    canvas.rect(bx + 3, by - 6, bw - 6, 3, pal.HP_BAND)
    canvas.hline(bx + 6, by - 6, bw - 12, pal.HP_BAND_HI)
    canvas.rect(bx + 1, by - 4, 3, 4, pal.HP_BAND)
    canvas.rect(bx + bw - 4, by - 4, 3, 4, pal.HP_BAND)
    canvas.rect(bx - 1, by - 1, 3, 5, pal.HP_BAND)
    canvas.rect(bx + bw - 2, by - 1, 3, 5, pal.HP_BAND)

    # Cushioned terracotta earcups
    canvas.rect(bx - 5, by + 2, 4, 9, pal.HP_CUP)
    canvas.vline(bx - 5, by + 3, 7, pal.HP_CUP_HI)
    canvas.rect(bx - 1, by + 2, 2, 9, pal.HP_PAD)

    canvas.rect(bx + bw + 1, by + 2, 4, 9, pal.HP_CUP)
    canvas.vline(bx + bw + 4, by + 3, 7, pal.HP_CUP_HI)
    canvas.rect(bx + bw - 1, by + 2, 2, 9, pal.HP_PAD)

    # Floating colorful musical notes
    note_colors = (pal.NOTE_YELLOW, pal.NOTE_PEACH, pal.NOTE_BLUE)
    for i in range(3):
        cycle = (t * 0.85 + i * 0.33) % 1.0
        ny = int(by - 12 - cycle * 30)
        nx = int(bx + 2 + i * 10 + math.sin(t * 4.2 + i * 2.1) * 5.0)
        canvas.text(nx, ny, "♪", note_colors[i])


def _draw_umbrella_and_rain(canvas: PixelCanvas, cx: int, by: int, t: float) -> None:
    """Draw a layered HD pixel raincloud, diagonal raindrops, and terracotta umbrella."""
    # Fluffy multi-tone pixel cloud
    cloud_x = cx - 22
    cloud_y = 10
    canvas.rect(cloud_x + 10, cloud_y, 24, 8, pal.CLOUD_MAIN)
    canvas.rect(cloud_x + 4, cloud_y + 4, 36, 9, pal.CLOUD_MAIN)
    canvas.rect(cloud_x, cloud_y + 8, 44, 6, pal.CLOUD_MAIN)
    canvas.hline(cloud_x + 12, cloud_y, 20, pal.CLOUD_LIGHT)
    canvas.hline(cloud_x + 6, cloud_y + 4, 14, pal.CLOUD_LIGHT)
    canvas.rect(cloud_x + 2, cloud_y + 12, 40, 2, pal.CLOUD_SHADE)

    # Umbrella held cleanly by Clawd's right arm (face stays 100% clear!)
    umb_cx = cx + 4
    umb_top = by - 24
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
    stick_x = cx + 16
    canvas.line(umb_cx, umb_top + 12, stick_x, umb_top + 20, pal.UMBRELLA_HANDLE)
    canvas.line(umb_cx + 1, umb_top + 12, stick_x + 1, umb_top + 20, pal.UMBRELLA_HANDLE)
    canvas.rect(stick_x, umb_top + 20, 2, 13, pal.UMBRELLA_HANDLE)
    canvas.rect(stick_x - 2, umb_top + 32, 3, 2, pal.UMBRELLA_HANDLE)
    canvas.blit(umb_cx - len(umb_rows[0]), umb_top, umb_rows, cmap, scale=2)

    # Crisp falling raindrops (blocked by umbrella!)
    for i in range(14):
        rx = cx - 36 + (i * 6)
        speed = 54.0 + (i % 3) * 14.0
        ry = int((cloud_y + 14) + ((t * speed + i * 13.7) % (FOOT_Y - cloud_y - 14)))
        if umb_cx - 18 <= rx <= umb_cx + 18 and ry >= umb_top + 6:
            continue
        canvas.rect(rx, ry, 2, 4, pal.RAIN_DROP)
        canvas.px(rx, ry, pal.RAIN_LIGHT)


def _draw_green_bug(canvas: PixelCanvas, x: int, foot_y: int, t: float, squashed: bool) -> None:
    """Draw a lively HD green pixel beetle."""
    if squashed:
        canvas.rect(x - 5, foot_y - 2, 10, 2, pal.BUG_BODY)
        canvas.hline(x - 3, foot_y - 3, 6, pal.BUG_LIGHT)
        _draw_sparkle(canvas, x, foot_y - 8, int(t * 10) % 2)
        return

    bob = (int(t * 14) % 2) * 2
    by = foot_y - 8
    canvas.rect(x - 5, by, 10, 6, pal.BUG_BODY)
    canvas.rect(x - 3, by, 6, 2, pal.BUG_LIGHT)
    canvas.rect(x - 5, by + 4, 10, 2, pal.BUG_DARK)
    # Cute dark eyes & wiggling antennae
    canvas.rect(x + 2, by + 2, 2, 2, pal.BUG_LEG)
    canvas.line(x + 4, by, x + 7, by - 3 - bob // 2, pal.BUG_LEG)
    # Scurrying legs
    canvas.rect(x - 4 + bob // 2, foot_y - 2, 2, 2, pal.BUG_LEG)
    canvas.rect(x, foot_y - 2, 2, 2, pal.BUG_LEG)
    canvas.rect(x + 3 - bob // 2, foot_y - 2, 2, 2, pal.BUG_LEG)


def _draw_error_or_fix_banner(
    canvas: PixelCanvas, cx: int, top_y: int, is_fixed: bool, t: float
) -> None:
    """Draw crisp HD red 'ERROR !' banner or green '✓' fix badge."""
    if not is_fixed:
        blink = int(t * 8.0) % 2 == 0
        border = pal.ERR_RED if blink else pal.ERR_LIGHT
        label = "ERROR !"
        tw = canvas.measure_text(label)
        bw = tw + 12
        bh = 15
        x0 = cx - bw // 2
        canvas.rect(x0, top_y, bw, bh, border)
        canvas.rect(x0 + 2, top_y + 2, bw - 4, bh - 4, pal.ERR_BG)
        canvas.text(x0 + 6, top_y + 4, label, pal.ERR_LIGHT if blink else pal.ERR_RED)
    else:
        bw, bh = 23, 19
        x0 = cx - bw // 2
        canvas.rect(x0 + 2, top_y, bw - 4, bh, pal.FIX_GREEN)
        canvas.rect(x0, top_y + 2, bw, bh - 4, pal.FIX_GREEN)
        canvas.rect(x0 + 2, top_y + 2, bw - 4, bh - 4, pal.FIX_BG)
        canvas.text(x0 + 8, top_y + 6, "✓", pal.FIX_LIGHT)
        _draw_sparkle(canvas, x0 - 6, top_y + 4, int(t * 8) % 2)
        _draw_sparkle(canvas, x0 + bw + 5, top_y + 8, (int(t * 8) + 1) % 2)


def render_clawd(canvas: PixelCanvas, rs: RenderState) -> None:
    """Render the complete current HD animation frame onto the 128x128 PixelCanvas."""
    canvas.clear()

    t = rs.total_time
    st = rs.state_time
    dur = max(0.1, rs.state_duration)
    state = rs.state
    cx = CENTER_X
    fy = FOOT_Y

    eye_mode = "blink" if rs.is_blinking else "normal"
    look_x = rs.look_dir
    y_offset = 0

    if state == "idle":
        if math.sin(t * 2.4) > 0.72:
            y_offset = 1
        _draw_ground_shadow(canvas, cx, fy, 28)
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
        bob = -2 if int(t * rate) % 2 == 0 else 0
        arm_swing = 2 if int(t * rate) % 2 == 0 else -2
        _draw_ground_shadow(canvas, cx, fy, 26 if bob else 28)
        _draw_clawd_body(
            canvas,
            cx,
            fy + bob,
            eye_mode="happy" if rs.pet_timer > 0 else eye_mode,
            look_x=rs.facing,
            left_arm_dy=arm_swing,
            right_arm_dy=-arm_swing,
            leg_mode="walk",
            leg_phase=t * (3.6 if fast else 2.8),
            blush=rs.pet_timer > 0,
        )
        if fast and int(t * 10.0) % 2 == 0:
            dust_x = cx - rs.facing * 20
            canvas.rect(dust_x, fy - 3, 3, 3, pal.STEAM_1)
            canvas.rect(dust_x - rs.facing * 5, fy - 5, 2, 2, pal.STEAM_2)

    elif state == "climb_edge":
        step = int(t * 10.0) % 2
        left_dy = -4 if step == 0 else 2
        right_dy = 2 if step == 0 else -4
        _draw_clawd_body(
            canvas,
            cx,
            fy - 4,
            eye_mode="focused",
            look_x=rs.climb_side,
            left_arm_dy=left_dy,
            right_arm_dy=right_dy,
            leg_mode="walk",
            leg_phase=t * 3.8,
            arms_up=True,
        )
        if step == 0:
            wx = cx + rs.climb_side * 22
            canvas.rect(wx, fy - 22, 2, 3, pal.BODY_HIGHLIGHT)
            canvas.rect(wx, fy - 12, 2, 2, pal.STEAM_2)

    elif state == "window_hop":
        arc = rs.jump_arc
        _draw_clawd_body(
            canvas,
            cx,
            fy - 4,
            eye_mode="happy" if arc < 0.7 else "surprised",
            look_x=rs.facing,
            leg_mode="tuck",
            arms_up=True,
            blush=True,
        )
        if arc > 0.35:
            _draw_sparkle(canvas, cx - rs.facing * 22, fy - 8, int(t * 12) % 2)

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
        _draw_ground_shadow(canvas, cx, fy, 28)
        _draw_clawd_body(canvas, cx, fy, eye_mode=eye_mode, look_x=look_x)

    elif state == "grabbed":
        sway_px = int(round(rs.drag_sway * 5.0))
        arm_flail = -2 if int(t * 14.0) % 2 == 0 else 2
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - 16,
            eye_mode="surprised",
            look_x=0,
            left_arm_dy=arm_flail,
            right_arm_dy=-arm_flail,
            leg_mode="dangle_kick",
            leg_phase=t,
            body_tilt_x=sway_px,
            arms_up=True,
        )
        if int(t * 12) % 2 == 0:
            canvas.rect(bx - 10, by + 2, 2, 2, pal.BODY_HIGHLIGHT)
            canvas.rect(bx + bw + 8, by + 6, 2, 2, pal.BODY_HIGHLIGHT)

    elif state == "falling":
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - 12,
            eye_mode="surprised",
            leg_mode="tuck",
            arms_up=True,
        )
        canvas.rect(bx + 4, by - 14, 2, 7, pal.STEAM_2)
        canvas.rect(bx + bw - 6, by - 18, 2, 9, pal.STEAM_2)

    elif state == "parachute":
        sway = math.sin(st * 4.1)
        body_dx = int(round(sway * 4.0))
        canopy_dx = int(round(math.sin(st * 4.1 - 0.45) * 6.0))

        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + body_dx,
            fy - 4,
            eye_mode="cozy" if st > 0.35 else "surprised",
            look_x=1 if sway > 0.3 else (-1 if sway < -0.3 else 0),
            leg_mode="parachute_dangle",
            leg_phase=st,
            arms_up=True,
        )
        left_hand = (bx - 4, by + 2)
        right_hand = (bx + bw + 3, by + 2)
        _draw_parachute(canvas, cx + canopy_dx, by - 44, left_hand, right_hand)

    elif state == "landing":
        frac = min(1.0, st / max(0.05, dur))
        squash_x = 3 if frac < 0.45 else (1 if frac < 0.78 else 0)
        squash_y = 2 if frac < 0.45 else (1 if frac < 0.78 else 0)
        _draw_ground_shadow(canvas, cx, fy, 34 if squash_x else 28)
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
        celebrate = (st / dur) >= 0.76
        clawd_x = cx - 18
        laptop_x = cx + 4
        _draw_ground_shadow(canvas, clawd_x, fy, 28)
        _draw_ground_shadow(canvas, laptop_x + 15, fy, 32)

        if celebrate:
            hop = -6 if int(st * 10) % 2 == 0 else 0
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
            _draw_sparkle(canvas, clawd_x + 4, by - 12, int(st * 8) % 2)
            _draw_sparkle(canvas, laptop_x + 20, fy - 36, (int(st * 8) + 1) % 2)
        else:
            tap = (int(st * 14.0) % 2) * 2
            _draw_clawd_body(
                canvas,
                clawd_x,
                fy,
                eye_mode="focused",
                look_x=1,
                left_arm_dy=tap,
                right_arm_dy=2 - tap,
            )
            _draw_laptop(canvas, laptop_x, fy, st, celebrate=False)
            if tap == 0:
                canvas.rect(laptop_x + 2, fy - 9, 2, 2, pal.CODE_PEACH_LIGHT)

    elif state == "sleep":
        breath = 1 if math.sin(st * 2.2) > 0.1 else 0
        _draw_ground_shadow(canvas, cx, fy, 32)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="sleep",
            squash_x=breath,
            squash_y=breath,
            blush=True,
        )
        for i, ch in enumerate(("z", "z", "Z")):
            prog = (st * 0.42 + i * 0.33) % 1.0
            zy = int(by - 10 - prog * 46)
            zx = int(bx + bw + 1 + prog * 16 + math.sin(prog * 5.0 + i) * 3.0)
            col = pal.ZZZ_BRIGHT if prog < 0.65 else pal.ZZZ_MAIN
            canvas.text(zx, zy, ch, col, shadow=pal.ZZZ_SHADOW)

    elif state == "coffee":
        sip = (int(st * 0.8) % 3 == 1) and (st % 1.25 < 0.45)
        _draw_ground_shadow(canvas, cx, fy, 34)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx - 7,
            fy,
            eye_mode="cozy" if sip else ("happy" if rs.pet_timer > 0 else eye_mode),
            look_x=1,
            right_arm_dy=-3 if sip else 0,
            blush=sip,
        )
        mug_x = bx + bw + 5
        mug_y = fy - 15 - (4 if sip else 0)
        _draw_coffee_mug(canvas, mug_x, mug_y, st)

    elif state == "terminal":
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(canvas, cx, fy, eye_mode=eye_mode, look_x=0)
        _draw_terminal_bubble(canvas, cx, by - 32, st)

    elif state == "error_fix":
        if st < 0.95:
            _draw_ground_shadow(canvas, cx, fy, 28)
            bx, by, bw, _ = _draw_clawd_body(canvas, cx, fy, eye_mode="surprised")
            _draw_error_or_fix_banner(canvas, cx, by - 26, is_fixed=False, t=st)
        elif st < 2.35:
            jitter = -2 if int(st * 24) % 2 == 0 else 2
            flail = -2 if int(st * 16) % 2 == 0 else 2
            _draw_ground_shadow(canvas, cx, fy, 28)
            bx, by, bw, _ = _draw_clawd_body(
                canvas,
                cx + jitter,
                fy,
                eye_mode="surprised",
                left_arm_dy=flail,
                right_arm_dy=-flail,
                arms_up=True,
            )
            drop_y = by + 2 + int((st * 18) % 8)
            canvas.rect(bx + bw + 5, drop_y, 3, 5, pal.SWEAT)
            canvas.px(bx + bw + 5, drop_y + 1, pal.SPARKLE_WHITE)
            _draw_error_or_fix_banner(canvas, cx, by - 26, is_fixed=False, t=st)
        else:
            hop = -4 if (st - 2.35) < 0.25 else 0
            _draw_ground_shadow(canvas, cx, fy, 28)
            bx, by, bw, _ = _draw_clawd_body(
                canvas, cx, fy + hop, eye_mode="happy", arms_up=True, blush=True
            )
            _draw_error_or_fix_banner(canvas, cx, by - 28, is_fixed=True, t=st)

    elif state == "bug_hunt":
        bug_x = int(cx + rs.bug_offset_x)
        bug_y = int(fy + rs.bug_offset_y)
        bug_x = max(12, min(CANVAS_W - 12, bug_x))
        bug_y = max(20, min(CANVAS_H - 4, bug_y))
        _draw_ground_shadow(canvas, cx, fy, 28)
        if rs.bug_squashed:
            hop = -4 if int(st * 10) % 2 == 0 else 0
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
            bob = -2 if int(st * 12) % 2 == 0 else 0
            _draw_clawd_body(
                canvas,
                cx,
                fy + bob,
                eye_mode="focused",
                look_x=rs.facing,
                left_arm_dy=-2,
                right_arm_dy=2,
                leg_mode="walk",
                leg_phase=st * 4.6,
            )
            _draw_green_bug(canvas, bug_x, bug_y, st, squashed=False)

    elif state == "sunglasses":
        drop = max(0, int((0.28 - st) * 60)) if st < 0.28 else 0
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas, cx, fy, eye_mode="normal", right_arm_dy=-2 if st > 0.35 else 0
        )
        _draw_sunglasses(canvas, bx, by, bw, -drop, st)
        if st > 0.45 and int(st * 4) % 2 == 0:
            _draw_sparkle(canvas, bx + bw + 8, by - 4, int(st * 8) % 2)

    elif state == "headphones":
        audio_boost = -2 if rs.audio_peak > 0.12 else 0
        beat = (-2 if math.sin(st * 7.5) > 0.25 else 0) + audio_boost
        tilt = 1 if math.sin(st * 3.75) > 0 else -1
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + beat,
            eye_mode="cozy",
            look_x=tilt,
            left_arm_dy=3 + beat,
            right_arm_dy=3 - beat,
            blush=True,
        )
        _draw_headphones(canvas, bx, by, bw, st)

    elif state == "dance":
        beat = int(st * 8.0)
        extra_hop = -4 if rs.audio_peak > 0.18 else 0
        hop = (-6 if beat % 2 == 0 else 0) + extra_hop
        sway = -4 if (beat // 2) % 2 == 0 else 4
        _draw_ground_shadow(canvas, cx + sway, fy, 24 if hop else 28)
        _draw_clawd_body(
            canvas,
            cx + sway,
            fy + hop,
            eye_mode="happy",
            left_arm_dy=-2 if beat % 2 == 0 else 2,
            right_arm_dy=2 if beat % 2 == 0 else -2,
            leg_mode="dance",
            leg_phase=st,
            arms_up=True,
            blush=True,
        )
        for i in range(16):
            col = pal.CONFETTI_COLORS[i % len(pal.CONFETTI_COLORS)]
            px_x = int(14 + ((i * 29 + int(math.sin(st * 4.0 + i) * 9)) % (CANVAS_W - 28)))
            px_y = int(8 + ((st * (44 + (i % 4) * 10) + i * 15) % (FOOT_Y - 14)))
            canvas.rect(px_x, px_y, 3, 2 if (i + beat) % 2 == 0 else 3, col)

    elif state == "love":
        bob = -2 if int(st * 5.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + bob,
            eye_mode="love",
            left_arm_dy=-2 if bob else 0,
            right_arm_dy=-2 if bob else 0,
            blush=True,
        )
        for i in range(3):
            prog = (st * 0.72 + i * 0.33) % 1.0
            hy = int(by - 8 - prog * 38)
            hx = int(cx + (i - 1) * 14 + math.sin(prog * 6.0 + i) * 4.5)
            _draw_heart(canvas, hx, hy, scale=1)

    elif state == "angry":
        stomp = -2 if int(st * 10.0) % 2 == 0 else 0
        shake = -2 if int(st * 18.0) % 2 == 0 else 2
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + (shake if int(st * 3) % 2 == 0 else 0),
            fy + stomp,
            eye_mode="angry",
            left_arm_dy=2,
            right_arm_dy=2,
            leg_mode="walk",
            leg_phase=st * 3.5,
        )
        # Crisp HD pulsing anime anger vein 💢
        vx, vy = bx + bw + 4, by - 10
        col = pal.ANGRY_RED if int(st * 6.0) % 2 == 0 else pal.ANGRY_DARK
        canvas.line(vx, vy, vx + 3, vy + 3, col)
        canvas.line(vx + 7, vy, vx + 4, vy + 3, col)
        canvas.line(vx, vy + 7, vx + 3, vy + 4, col)
        canvas.line(vx + 7, vy + 7, vx + 4, vy + 4, col)
        canvas.rect(vx + 1, vy + 1, 2, 2, col)
        canvas.rect(vx + 5, vy + 1, 2, 2, col)
        canvas.rect(vx + 1, vy + 5, 2, 2, col)
        canvas.rect(vx + 5, vy + 5, 2, 2, col)
        steam_y = int(by - 4 - (st * 26.0 % 16))
        canvas.rect(bx - 10, steam_y, 4, 4, pal.ANGRY_STEAM)
        canvas.rect(bx + bw + 6, steam_y + 4, 4, 4, pal.ANGRY_STEAM)

    elif state == "confused":
        look = -1 if int(st * 1.6) % 2 == 0 else 1
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas, cx, fy, eye_mode="confused", look_x=look, right_arm_dy=-3
        )
        qy = by - 20 + int(round(math.sin(st * 4.5) * 3.0))
        canvas.text(cx - 2, qy, "?", pal.QUESTION_GOLD, shadow=pal.QUESTION_SHADOW)

    elif state == "shy":
        fidget = 2 if int(st * 6.0) % 2 == 0 else -2
        _draw_ground_shadow(canvas, cx, fy, 28)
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
        canvas.rect(bx + 2, by + 9, 3, 2, pal.HEART_LIGHT)
        canvas.rect(bx + bw - 5, by + 9, 3, 2, pal.HEART_LIGHT)
        drop_y = by + 1 + int((st * 10.0) % 6)
        canvas.rect(bx + bw + 3, drop_y, 3, 5, pal.TEAR_BLUE)
        canvas.px(bx + bw + 3, drop_y + 1, pal.SPARKLE_WHITE)

    elif state == "excited":
        hop = -8 if int(st * 9.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 22 if hop else 28)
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
        _draw_sparkle(canvas, bx - 10, by - 8, phase)
        _draw_sparkle(canvas, bx + bw + 9, by - 12, 1 - phase)
        _draw_sparkle(canvas, cx, by - 20, phase)

    elif state == "yawn":
        stretch = 0.35 < st < dur - 0.4
        _draw_ground_shadow(canvas, cx, fy, 26 if stretch else 28)
        _draw_clawd_body(
            canvas,
            cx,
            fy - (2 if stretch else 0),
            eye_mode="yawn" if stretch else "blink",
            arms_up=stretch,
            blush=True,
        )

    elif state == "laugh":
        bounce = -4 if int(st * 12.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 26 if bounce else 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + bounce,
            eye_mode="laugh",
            left_arm_dy=-2 if bounce else 2,
            right_arm_dy=-2 if bounce else 2,
            blush=True,
        )
        arc = int((st * 16.0) % 8)
        canvas.rect(bx - 5 - arc // 2, by + 5 - arc // 2, 3, 2, pal.TEAR_BLUE)
        canvas.rect(bx + bw + 3 + arc // 2, by + 5 - arc // 2, 3, 2, pal.TEAR_BLUE)

    elif state == "mischief_type":
        tap = (int(st * 16.0) % 2) * 2
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="mischief",
            left_arm_dy=tap,
            right_arm_dy=2 - tap,
            blush=True,
        )
        _draw_terminal_bubble(canvas, cx, by - 32, st * 2.2)

    elif state == "mischief_click":
        poke = st < dur * 0.55
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (2 if poke else 0),
            eye_mode="mischief",
            right_arm_dy=4 if poke else -2,
            blush=True,
        )
        if poke:
            px_c, py_c = bx + bw + 10, fy - 6
            _draw_sparkle(canvas, px_c, py_c, int(st * 16) % 2)

    elif state == "mischief_close":
        slap = dur * 0.35 <= st <= dur * 0.80
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (4 if slap else 0),
            eye_mode="mischief",
            left_arm_dy=-2 if slap else 0,
            right_arm_dy=-4 if slap else 2,
            arms_up=slap,
            blush=True,
        )
        rx, ry = bx + bw + 4, by - 16
        canvas.rect(rx, ry, 15, 15, pal.ANGRY_RED if slap else pal.ANGRY_DARK)
        canvas.rect(rx + 2, ry + 2, 11, 11, pal.ERR_BG)
        canvas.text(rx + 5, ry + 4, "X", pal.SPARKLE_WHITE if slap else pal.ERR_LIGHT)
        if slap:
            _draw_sparkle(canvas, rx + 7, ry - 6, int(st * 12) % 2)

    elif state == "dizzy":
        wobble = int(round(math.sin(st * 7.0) * 4.0))
        _draw_ground_shadow(canvas, cx + wobble, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + wobble,
            fy,
            eye_mode="dizzy",
            leg_phase=st,
            left_arm_dy=2 if wobble > 0 else -2,
            right_arm_dy=-2 if wobble > 0 else 2,
            blush=True,
        )
        for i in range(3):
            ang = st * 4.6 + i * (2.0 * math.pi / 3.0)
            sx = int(cx + wobble + math.cos(ang) * 20.0)
            sy = int(by - 12 + math.sin(ang) * 5.0)
            canvas.rect(sx - 1, sy - 1, 3, 3, pal.STAR_EYE)
            canvas.px(sx - 2, sy, pal.SPARKLE_WHITE)
            canvas.px(sx + 2, sy, pal.SPARKLE_WHITE)
            canvas.px(sx, sy - 2, pal.SPARKLE_WHITE)
            canvas.px(sx, sy + 2, pal.SPARKLE_WHITE)

    elif state == "startled":
        prog = min(1.0, st / max(0.1, dur))
        hop = -int(round(math.sin(min(1.0, prog * 2.2) * math.pi) * 16.0)) if prog < 0.45 else 0
        _draw_ground_shadow(canvas, cx, fy, 20 if hop else 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy + hop,
            eye_mode="surprised",
            leg_mode="tuck" if hop < -4 else "idle",
            arms_up=True,
        )
        canvas.rect(cx - 2, by - 22, 4, 11, pal.ERR_RED)
        canvas.rect(cx - 2, by - 9, 4, 4, pal.ERR_RED)
        canvas.rect(cx - 2, by - 22, 2, 3, pal.SPARKLE_WHITE)

    elif state == "pizza":
        munch = int(st * 6.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 34)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx - 6,
            fy,
            eye_mode="happy" if munch == 0 else "cozy",
            look_x=1,
            right_arm_dy=-2 - munch * 2,
            blush=True,
        )
        px_p, py_p = bx + bw + 5, by + 2 - munch * 2
        pizza_rows = [
            "HHHHHHH",
            "CCCCCCC",
            ".YYYYY.",
            ".YPYYP.",
            "..YYY..",
            "..YPY..",
            "...Y...",
        ]
        cmap = {
            "H": pal.PIZZA_CRUST_HI,
            "C": pal.PIZZA_CRUST,
            "Y": pal.PIZZA_CHEESE,
            "P": pal.PIZZA_PEPPERONI,
        }
        canvas.blit(px_p, py_p, pizza_rows, cmap, scale=2)
        crumb_y = fy - 2 - int((st * 22) % 12)
        canvas.rect(px_p + 4, crumb_y, 2, 2, pal.PIZZA_CRUST)
        canvas.rect(px_p + 8, crumb_y + 4, 2, 2, pal.PIZZA_CHEESE)

    elif state == "gaming":
        mash = int(st * 14.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (2 if int(st * 7) % 3 == 0 else 0),
            eye_mode="focused",
            left_arm_dy=mash * 2,
            right_arm_dy=(1 - mash) * 2,
        )
        gx, gy = cx - 12, by + 11
        canvas.rect(gx, gy, 24, 10, pal.PAD_BODY)
        canvas.hline(gx + 2, gy, 20, pal.PAD_LIGHT)
        canvas.hline(gx + 2, gy + 9, 20, pal.PAD_DARK)
        # D-pad left
        canvas.rect(gx + 3, gy + 4, 6, 2, pal.PAD_LIGHT)
        canvas.rect(gx + 5, gy + 2, 2, 6, pal.PAD_LIGHT)
        canvas.rect(gx + 5, gy + 4, 2, 2, pal.SPARKLE_WHITE)
        # Start/Select center pills
        canvas.hline(gx + 10, gy + 6, 2, pal.PAD_LIGHT)
        canvas.hline(gx + 13, gy + 6, 2, pal.PAD_LIGHT)
        # Glowing ABXY buttons right
        canvas.rect(gx + 16, gy + 5, 2, 2, pal.SPARKLE_WHITE if mash == 0 else pal.PAD_BTN_A)
        canvas.rect(gx + 19, gy + 3, 2, 2, pal.SPARKLE_WHITE if mash == 1 else pal.PAD_BTN_B)
        canvas.rect(gx + 16, gy + 2, 2, 2, pal.PAD_BTN_X)
        canvas.rect(gx + 19, gy + 6, 2, 2, pal.PAD_BTN_Y)
        if st > dur * 0.50:
            _draw_heart(canvas, cx, by - 14 - int((st * 12) % 8), scale=1)

    elif state == "reading":
        eureka = (st / dur) >= 0.65
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy - (2 if eureka else 0),
            eye_mode="happy" if eureka else "focused",
            look_x=0 if eureka else (-1 if int(st * 1.5) % 2 == 0 else 1),
            left_arm_dy=-2 if eureka else 2,
            right_arm_dy=-2 if eureka else 2,
            blush=eureka,
        )
        bk_x, bk_y = cx - 12, by + 11
        canvas.rect(bk_x, bk_y, 24, 12, pal.BOOK_COVER)
        canvas.hline(bk_x, bk_y, 24, pal.BOOK_LIGHT)
        canvas.rect(bk_x + 2, bk_y + 2, 9, 8, pal.BOOK_PAGE)
        canvas.rect(bk_x + 13, bk_y + 2, 9, 8, pal.BOOK_PAGE)
        canvas.rect(bk_x + 11, bk_y, 2, 12, pal.BOOK_DARK)
        # Printed page lines & bookmark
        for row_i in range(3):
            canvas.hline(bk_x + 4, bk_y + 4 + row_i * 2, 5, pal.BOOK_PAGE_SHADE)
            canvas.hline(bk_x + 15, bk_y + 4 + row_i * 2, 5, pal.BODY_MAIN if row_i == 1 else pal.BOOK_PAGE_SHADE)
        if eureka:
            lx, ly = cx - 5, by - 24
            canvas.rect(lx + 2, ly, 6, 2, pal.BULB_GLOW)
            canvas.rect(lx, ly + 2, 10, 6, pal.BULB_CORE)
            canvas.rect(lx + 2, ly + 3, 2, 2, pal.SPARKLE_WHITE)
            canvas.rect(lx + 2, ly + 8, 6, 4, pal.BULB_CORE)
            canvas.rect(lx + 3, ly + 12, 4, 3, pal.JETPACK_METAL)
            if int(st * 8) % 2 == 0:
                canvas.hline(lx - 5, ly + 4, 3, pal.BULB_GLOW)
                canvas.hline(lx + 12, ly + 4, 3, pal.BULB_GLOW)
                canvas.vline(lx + 4, ly - 5, 3, pal.BULB_GLOW)

    elif state == "juggle":
        toss = int(st * 8.0) % 2
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx,
            fy,
            eye_mode="happy",
            look_x=-1 if toss == 0 else 1,
            left_arm_dy=-4 if toss == 0 else 2,
            right_arm_dy=2 if toss == 0 else -4,
            blush=True,
        )
        ball_cols = (pal.BODY_MAIN, pal.CODE_GREEN, pal.NOTE_BLUE)
        for i in range(3):
            ang = st * 5.2 + i * (2.0 * math.pi / 3.0)
            jx = int(cx + math.cos(ang) * 22.0)
            jy = int(by - 10 - abs(math.sin(ang)) * 26.0)
            canvas.rect(jx - 2, jy - 2, 5, 5, ball_cols[i])
            canvas.rect(jx - 1, jy - 1, 2, 2, pal.SPARKLE_WHITE)

    elif state == "fishing":
        caught = (st / dur) >= 0.72
        _draw_ground_shadow(canvas, cx - 10, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx - 10,
            fy - (4 if caught and int(st * 10) % 2 == 0 else 0),
            eye_mode="happy" if caught else "cozy",
            look_x=1,
            right_arm_dy=-4 if caught else -2,
            blush=caught,
        )
        rod_x0, rod_y0 = bx + bw + 4, by + 8
        rod_x1, rod_y1 = rod_x0 + 26, by - 18
        canvas.line(rod_x0, rod_y0, rod_x1, rod_y1, pal.ROD_WOOD)
        canvas.line(rod_x0, rod_y0 - 1, rod_x1, rod_y1 - 1, pal.ROD_LIGHT)
        if caught:
            canvas.vline(rod_x1, rod_y1 + 1, 16, pal.LINE_WHITE)
            fx, fy_f = rod_x1 - 5, rod_y1 + 17
            canvas.rect(fx, fy_f, 10, 6, pal.FISH_GOLD)
            canvas.rect(fx + 2, fy_f, 6, 2, pal.FISH_LIGHT)
            canvas.hline(fx + 1, fy_f + 5, 8, pal.FISH_DARK)
            # Tail fin & eye
            canvas.rect(fx - 3, fy_f, 3, 2, pal.FISH_GOLD)
            canvas.rect(fx - 3, fy_f + 4, 3, 2, pal.FISH_GOLD)
            canvas.rect(fx + 6, fy_f + 2, 2, 2, pal.EYES)
            _draw_sparkle(canvas, fx + 5, fy_f - 8, int(st * 10) % 2)
        else:
            tug = 4 if (st / dur) > 0.55 and int(st * 12) % 2 == 0 else 0
            bob_y = fy - 6 + tug
            canvas.vline(rod_x1, rod_y1 + 1, max(4, bob_y - rod_y1), pal.LINE_WHITE)
            canvas.rect(rod_x1 - 2, bob_y, 5, 3, pal.ANGRY_RED)
            canvas.rect(rod_x1 - 2, bob_y + 3, 5, 3, pal.SPARKLE_WHITE)

    elif state == "rocket":
        shake = -2 if int(st * 22) % 2 == 0 else 2
        bx, by, bw, _ = _draw_clawd_body(
            canvas,
            cx + shake,
            fy - 16,
            eye_mode="starry",
            leg_mode="tuck",
            left_arm_dy=-1,
            right_arm_dy=-1,
            arms_up=True,
            blush=True,
        )
        # Twin metallic HD jetpack thrusters tucked neatly below raised arms
        for tx in (bx - 5, bx + bw):
            canvas.rect(tx, by + 7, 5, 11, pal.JETPACK_METAL)
            canvas.vline(tx, by + 7, 11, pal.JETPACK_DARK)
            canvas.hline(tx + 1, by + 11, 3, pal.JETPACK_STRIPE)
            canvas.rect(tx + 1, by + 18, 3, 2, pal.JETPACK_DARK)
        flen = 10 + (int(st * 24) % 8)
        for fx_c in (bx - 3, bx + bw + 2):
            canvas.rect(fx_c - 1, by + 20, 4, flen, pal.FLAME_OUTER)
            canvas.rect(fx_c, by + 20, 2, max(4, flen - 3), pal.FLAME_MID)
            canvas.rect(fx_c, by + 20, 2, max(2, flen - 7), pal.FLAME_CORE)
            smoke_y = by + 22 + flen + int((st * 30) % 8)
            canvas.rect(fx_c - 2, smoke_y, 5, 4, pal.STEAM_2)

    elif state == "rain_umbrella":
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas, cx, fy, eye_mode="cozy", right_arm_dy=-2, blush=True
        )
        _draw_umbrella_and_rain(canvas, cx, by, st)

    elif state == "hop_react":
        prog = min(1.0, st / max(0.1, dur))
        arc = math.sin(prog * math.pi)
        jump_y = -int(round(arc * 20.0))
        _draw_ground_shadow(canvas, cx, fy, max(16, int(28 - arc * 10)))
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
            _draw_sparkle(canvas, cx + 22, by - 4, int(st * 12) % 2)

    elif state == "wave_react":
        wave = -4 if int(st * 10.0) % 2 == 0 else 0
        _draw_ground_shadow(canvas, cx, fy, 28)
        bx, by, bw, _ = _draw_clawd_body(
            canvas, cx, fy, eye_mode="happy", right_arm_dy=wave - 3, blush=True
        )
        if int(st * 10.0) % 2 == 0:
            canvas.rect(bx + bw + 8, by + 2, 2, 3, pal.BODY_HIGHLIGHT)
            canvas.rect(bx + bw + 11, by + 4, 2, 3, pal.BODY_HIGHLIGHT)

    else:
        _draw_ground_shadow(canvas, cx, fy, 28)
        _draw_clawd_body(canvas, cx, fy, eye_mode=eye_mode)

    # --- Floating HD Heart Overlay when petted / hovered ---
    if rs.pet_timer > 0.0 and state not in ("grabbed", "falling", "parachute", "rocket"):
        prog = 1.0 - min(1.0, rs.pet_timer / 1.8)
        hy = int(fy - 34 - prog * 28)
        hx = int(cx + math.sin(prog * 6.0) * 6.0)
        _draw_heart(canvas, hx, hy, scale=1)
        if prog > 0.35:
            _draw_heart(canvas, cx - 16, hy + 10, scale=1)


def create_tray_icon() -> QIcon:
    """Generate a crisp HD official Clawd icon for the Windows system tray."""
    mini = PixelCanvas(48, 48)
    _draw_clawd_body(mini, 24, 38, eye_mode="normal")
    pixmap = QPixmap.fromImage(mini.scaled_image(1))
    return QIcon(pixmap)
