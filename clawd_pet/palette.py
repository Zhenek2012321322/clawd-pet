"""Warm terracotta Claude Code pixel-art palette and prop colors."""

from PySide6.QtGui import QColor


def _c(hex_str: str, alpha: int = 255) -> QColor:
    color = QColor(hex_str)
    color.setAlpha(alpha)
    return color


# --- Iconic Claude Code Clawd Palette ---
BODY_MAIN = _c("#ff926a")       # Signature warm terracotta
BODY_HIGHLIGHT = _c("#ffb896")  # Top/warm highlight
BODY_SHADOW = _c("#eb724a")     # Bottom/side terracotta shading
LEGS = _c("#d6603a")            # Feet & lower limb accent
OUTLINE_SOFT = _c("#b84b29")    # Subtle deep terracotta detail (sparingly)
EYES = _c("#0c0b0a")            # Crisp dark pixel eyes
BLUSH = _c("#ff6f7d")           # Cute rosy cheek accent

# --- Ground Contact Shadow ---
GROUND_SHADOW = _c("#0c0b0a", 65)

# --- Parachute (Terracotta & Cream) ---
CHUTE_TERRA = _c("#ff926a")
CHUTE_TERRA_DARK = _c("#eb724a")
CHUTE_CREAM = _c("#fff3e0")
CHUTE_CREAM_SHADE = _c("#ead5bc")
CHUTE_RIM = _c("#c45532")
CHUTE_CORD = _c("#d8b99c")

# --- Pixel Laptop & Code ---
LAPTOP_BODY = _c("#3a3533")
LAPTOP_DARK = _c("#23201f")
LAPTOP_LIGHT = _c("#57504d")
LAPTOP_SCREEN = _c("#141917")
CODE_GREEN = _c("#4ade80")
CODE_MINT = _c("#86efac")
CODE_PEACH = _c("#ff926a")
CODE_PEACH_LIGHT = _c("#ffb896")
SPARKLE_GOLD = _c("#ffe066")
SPARKLE_WHITE = _c("#ffffff")

# --- Coffee Mug ---
MUG_WHITE = _c("#fff5e8")
MUG_SHADE = _c("#dcc6ae")
MUG_COFFEE = _c("#5a321a")
STEAM_1 = _c("#ffffff", 210)
STEAM_2 = _c("#fff5e8", 135)

# --- Terminal Bubble >_ ---
TERM_BG = _c("#181615")
TERM_BORDER = _c("#ff926a")
TERM_PROMPT = _c("#ff926a")
TERM_CURSOR = _c("#4ade80")
TERM_TEXT = _c("#ffb896")

# --- Error / Panic / Fix ---
ERR_BG = _c("#2b1212")
ERR_RED = _c("#ef4444")
ERR_LIGHT = _c("#fca5a5")
SWEAT = _c("#7dd3fc")
FIX_BG = _c("#0f291a")
FIX_GREEN = _c("#22c55e")
FIX_LIGHT = _c("#86efac")

# --- Green Pixel Bug ---
BUG_BODY = _c("#22c55e")
BUG_LIGHT = _c("#86efac")
BUG_DARK = _c("#15803d")
BUG_LEG = _c("#0c0b0a")

# --- Cool Sunglasses ---
GLASSES_FRAME = _c("#141313")
GLASSES_LENS = _c("#0c0b0a")
GLASSES_GLINT = _c("#ffffff")
GLASSES_GLINT_SOFT = _c("#bae6fd")

# --- Headphones & Music / Confetti ---
HP_BAND = _c("#2a2726")
HP_CUP = _c("#ff926a")
HP_CUP_HI = _c("#ffb896")
HP_PAD = _c("#1a1817")
NOTE_YELLOW = _c("#fbbf24")
NOTE_PEACH = _c("#ff926a")
NOTE_BLUE = _c("#60a5fa")

CONFETTI_COLORS = [
    _c("#ff926a"),
    _c("#fde047"),
    _c("#4ade80"),
    _c("#60a5fa"),
    _c("#f472b6"),
    _c("#fff3e0"),
]

# --- Rain & Umbrella ---
CLOUD_MAIN = _c("#cbd5e1")
CLOUD_SHADE = _c("#94a3b8")
CLOUD_LIGHT = _c("#f1f5f9")
RAIN_DROP = _c("#60a5fa")
RAIN_LIGHT = _c("#93c5fd")
UMBRELLA_HANDLE = _c("#5c3a21")

# --- Hearts & Sleep Zzz ---
HEART_MAIN = _c("#ff5c7a")
HEART_LIGHT = _c("#ffa3b5")
HEART_DARK = _c("#d63656")
ZZZ_MAIN = _c("#c7d2fe")
ZZZ_BRIGHT = _c("#eef2ff")
ZZZ_SHADOW = _c("#818cf8")

# --- Extra Emotions (Angry, Confused, Excited, Shy, Laugh) ---
ANGRY_RED = _c("#ef4444")
ANGRY_DARK = _c("#b91c1c")
ANGRY_STEAM = _c("#fecaca", 200)
QUESTION_GOLD = _c("#fbbf24")
QUESTION_SHADOW = _c("#92400e")
STAR_EYE = _c("#ffe066")
MOUTH_DARK = _c("#5c2018")
MOUTH_TONGUE = _c("#ff6f7d")
TEAR_BLUE = _c("#7dd3fc")
POKE_FLASH = _c("#fde047")

# --- New Activities (Pizza, Gamepad, Book/Bulb, Fishing, Rocket, Juggle) ---
PIZZA_CRUST = _c("#d98236")
PIZZA_CHEESE = _c("#fde047")
PIZZA_PEPPERONI = _c("#dc2626")
PAD_BODY = _c("#27272a")
PAD_LIGHT = _c("#52525b")
PAD_BTN_A = _c("#4ade80")
PAD_BTN_B = _c("#f43f5e")
BOOK_COVER = _c("#3b82f6")
BOOK_DARK = _c("#1d4ed8")
BOOK_PAGE = _c("#fefce8")
BULB_GLOW = _c("#fef08a")
BULB_CORE = _c("#facc15")
ROD_WOOD = _c("#92400e")
LINE_WHITE = _c("#e2e8f0")
FISH_GOLD = _c("#fb923c")
FISH_LIGHT = _c("#fed7aa")
FLAME_CORE = _c("#fef08a")
FLAME_MID = _c("#fb923c")
FLAME_OUTER = _c("#ef4444")
JETPACK_METAL = _c("#64748b")
JETPACK_DARK = _c("#334155")
