import pcbnew
from pcbnew import VECTOR2I, FromMM

board = pcbnew.GetBoard()

# --- Adjust these dimensions (mm) to test different sizes ---
start_x = 100.0
start_y = 100.0
digit_w = 18.0       # Width of one "8" digit
digit_h = 34.0       # Height of one "8" digit
digit_pitch = 26.0   # Horizontal distance between digit left edges
colon_gap = 8.0      # Extra gap after digit 2 for a colon
diodes_per_seg = 5   # Diodes along each segment
slant_dx = 3.0       # Horizontal lean from bottom to top (0.0 for upright)

# Define 7 segments per digit: (x0, y0, x1, y1, angle_deg)
# y increases downward in KiCad PCB coordinates
def get_digit_segments(ox, oy, w, h, slant):
    top_x = ox + slant
    bot_x = ox
    mid_y = oy + h / 2.0
    bot_y = oy + h
    mid_slant = slant * 0.5
    return [
        (top_x, oy, top_x + w, oy, 0.0),                       # A: top
        (top_x + w, oy, ox + mid_slant + w, mid_y, 90.0),       # B: upper-right
        (ox + mid_slant + w, mid_y, bot_x + w, bot_y, 90.0),    # C: lower-right
        (bot_x, bot_y, bot_x + w, bot_y, 0.0),                  # D: bottom
        (ox + mid_slant, mid_y, bot_x, bot_y, 90.0),            # E: lower-left
        (top_x, oy, ox + mid_slant, mid_y, 90.0),               # F: upper-left
        (ox + mid_slant, mid_y, ox + mid_slant + w, mid_y, 0.0) # G: middle
    ]

# Build ordered target points for 4 digits x 7 segments x diodes_per_seg
targets = []
for d in range(4):
    ox = start_x + d * digit_pitch + (colon_gap if d >= 2 else 0.0)
    for x0, y0, x1, y1, ang in get_digit_segments(ox, start_y, digit_w, digit_h, slant_dx):
        for i in range(diodes_per_seg):
            # Inset slightly from corners so end diodes don't collide
            t = (i + 0.5) / diodes_per_seg
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            targets.append((px, py, ang))

# Move existing diodes D1..D140 (or up to available count)
placed = 0
for idx, (px, py, ang) in enumerate(targets, start=1):
    fp = board.FindFootprintByReference(f"D{idx}")
    if fp is None:
        continue
    fp.SetPosition(VECTOR2I(FromMM(px), FromMM(py)))
    fp.SetOrientationDegrees(ang)
    placed += 1

pcbnew.Refresh()
print(f"Positioned {placed} diodes (target slots: {len(targets)}).")