"""Official Claude Clawd warm terracotta palette (#d87656) and HD pixel-art prop colors."""

from PySide6.QtGui import QColor


def _c(hex_str: str, alpha: int = 255) -> QColor:
    color = QColor(hex_str)
    color.setAlpha(alpha)
    return color


# --- Official Claude Code / Claude Desktop Clawd Palette ---
BODY_MAIN = _c("#d87656")       # Exact official Claude warm terracotta
BODY_HIGHLIGHT = _c("#e69173")  # Subtle refined top rim highlight
BODY_SHADOW = _c("#c26345")     # Crisp subtle bottom/underside shade
LEGS = _c("#cf6d4e")            # Official clean matching legs with slight depth
OUTLINE_SOFT = _c("#9c4c33")    # Refined deep terracotta accent
EYES = _c("#0c0b0a")            # Crisp pitch-dark square eyes
BLUSH = _c("#f28b96")           # Soft rosy cheek accent

# --- Ground Contact Shadow ---
GROUND_SHADOW = _c("#0c0b0a", 60)
GROUND_SHADOW_SOFT = _c("#0c0b0a", 30)

# --- Parachute (Terracotta & Warm Cream) ---
CHUTE_TERRA = _c("#d87656")
CHUTE_TERRA_HI = _c("#e8987b")
CHUTE_TERRA_DARK = _c("#b85a3d")
CHUTE_CREAM = _c("#fdf3e7")
CHUTE_CREAM_SHADE = _c("#e8d4be")
CHUTE_RIM = _c("#9c482f")
CHUTE_CORD = _c("#d7be9e")

# --- HD Pixel Laptop & Code ---
LAPTOP_BODY = _c("#3d3937")
LAPTOP_DARK = _c("#221f1e")
LAPTOP_LIGHT = _c("#635d5a")
LAPTOP_BEZEL = _c("#171514")
LAPTOP_SCREEN = _c("#111614")
CODE_GREEN = _c("#4ade80")
CODE_MINT = _c("#86efac")
CODE_PEACH = _c("#e69173")
CODE_PEACH_LIGHT = _c("#ffb896")
CODE_BLUE = _c("#7dd3fc")
SPARKLE_GOLD = _c("#fde047")
SPARKLE_WHITE = _c("#ffffff")

# --- Coffee Mug ---
MUG_WHITE = _c("#fff6eb")
MUG_SHADE = _c("#dec8b0")
MUG_RIM = _c("#c4ab91")
MUG_COFFEE = _c("#593018")
MUG_CREMA = _c("#854d2b")
STEAM_1 = _c("#ffffff", 205)
STEAM_2 = _c("#fff5e8", 120)

# --- Terminal Bubble >_ ---
TERM_BG = _c("#161413")
TERM_BORDER = _c("#d87656")
TERM_PROMPT = _c("#e69173")
TERM_CURSOR = _c("#4ade80")
TERM_TEXT = _c("#f5c2ad")

# --- Error / Panic / Fix ---
ERR_BG = _c("#291111")
ERR_RED = _c("#ef4444")
ERR_LIGHT = _c("#fca5a5")
SWEAT = _c("#7dd3fc")
FIX_BG = _c("#0e2618")
FIX_GREEN = _c("#22c55e")
FIX_LIGHT = _c("#86efac")

# --- Green Pixel Bug ---
BUG_BODY = _c("#22c55e")
BUG_LIGHT = _c("#86efac")
BUG_DARK = _c("#15803d")
BUG_LEG = _c("#0c0b0a")

# --- Cool Sunglasses ---
GLASSES_FRAME = _c("#161515")
GLASSES_LENS = _c("#090909")
GLASSES_GLINT = _c("#ffffff")
GLASSES_GLINT_SOFT = _c("#bae6fd")

# --- Headphones & Music / Confetti ---
HP_BAND = _c("#272423")
HP_BAND_HI = _c("#4a4543")
HP_CUP = _c("#d87656")
HP_CUP_HI = _c("#f0a68b")
HP_PAD = _c("#181615")
NOTE_YELLOW = _c("#fbbf24")
NOTE_PEACH = _c("#e69173")
NOTE_BLUE = _c("#60a5fa")

CONFETTI_COLORS = [
    _c("#d87656"),
    _c("#fde047"),
    _c("#4ade80"),
    _c("#60a5fa"),
    _c("#f472b6"),
    _c("#fff3e0"),
]

# --- Rain & Umbrella ---
CLOUD_MAIN = _c("#cbd5e1")
CLOUD_SHADE = _c("#94a3b8")
CLOUD_LIGHT = _c("#f8fafc")
RAIN_DROP = _c("#60a5fa")
RAIN_LIGHT = _c("#bae6fd")
UMBRELLA_HANDLE = _c("#633f24")

# --- Hearts & Sleep Zzz ---
HEART_MAIN = _c("#ff5c7a")
HEART_LIGHT = _c("#ffa8ba")
HEART_DARK = _c("#d63656")
ZZZ_MAIN = _c("#c7d2fe")
ZZZ_BRIGHT = _c("#eef2ff")
ZZZ_SHADOW = _c("#6366f1")

# --- Extra Emotions ---
ANGRY_RED = _c("#ef4444")
ANGRY_DARK = _c("#b91c1c")
ANGRY_STEAM = _c("#fecaca", 195)
QUESTION_GOLD = _c("#fbbf24")
QUESTION_SHADOW = _c("#92400e")
STAR_EYE = _c("#fde047")
MOUTH_DARK = _c("#592117")
MOUTH_TONGUE = _c("#ff7585")
TEAR_BLUE = _c("#7dd3fc")
POKE_FLASH = _c("#fde047")

# --- Activities (Pizza, Gamepad, Book/Bulb, Fishing, Rocket) ---
PIZZA_CRUST = _c("#d98236")
PIZZA_CRUST_HI = _c("#f0a85b")
PIZZA_CHEESE = _c("#fde047")
PIZZA_PEPPERONI = _c("#dc2626")
PAD_BODY = _c("#27272a")
PAD_LIGHT = _c("#52525b")
PAD_DARK = _c("#18181b")
PAD_BTN_A = _c("#4ade80")
PAD_BTN_B = _c("#f43f5e")
PAD_BTN_X = _c("#60a5fa")
PAD_BTN_Y = _c("#facc15")
BOOK_COVER = _c("#2563eb")
BOOK_LIGHT = _c("#60a5fa")
BOOK_DARK = _c("#1e3a8a")
BOOK_PAGE = _c("#fefce8")
BOOK_PAGE_SHADE = _c("#e5e2c8")
BULB_GLOW = _c("#fef08a")
BULB_CORE = _c("#facc15")
ROD_WOOD = _c("#92400e")
ROD_LIGHT = _c("#b45309")
LINE_WHITE = _c("#e2e8f0")
FISH_GOLD = _c("#fb923c")
FISH_LIGHT = _c("#fed7aa")
FISH_DARK = _c("#c2410c")
FLAME_CORE = _c("#fef9c3")
FLAME_MID = _c("#fb923c")
FLAME_OUTER = _c("#ef4444")
JETPACK_METAL = _c("#94a3b8")
JETPACK_DARK = _c("#475569")
JETPACK_STRIPE = _c("#d87656")
