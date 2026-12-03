import re
 
import pcbnew
from pcbnew import VECTOR2I, FromMM
 
board = pcbnew.GetBoard()
 
# --- Boundary box (mm) ---
box_x = 80.0
box_y = 80.0
box_w = 320.0            # Used when adjust_boundary = False
box_h = 100.0            # Used when adjust_boundary = False
adjust_boundary = True   # True: resize box_w/box_h to fit the layout
boundary_padding = 0.0   # Extra margin (mm) around the diodes when adjust_boundary = True
draw_box = True
 
# --- Layout settings (mm) ---
cell_size = 5.5          # 6x6 mm diode
diodes_per_seg = 5       # Diodes along each segment
corner_gap = 0.0         # Clearance between a segment end and the perpendicular segment
digit_gap = 8.0          # Edge-to-edge space inside a pair (digits 1-2 and 3-4)
pair_gap = 30.0          # Edge-to-edge space between the pairs (digits 2-3), holds the colon
colon_dot_spacing = 6.0   # Center distance between the 2 diodes of each colon dot
slant_dx = 0.0           # Horizontal offset of digit top vs. bottom (0.0 = straight)
ignored_diodes = ["D1-D4"]
unlock_diodes = True     # True: move locked footprints too (they are re-locked afterwards)
 
 
def expand_ignored(entries):
    """Turn entries like "D7" or "D1-D4" (or "D1-4") into a set of references."""
    ignored = set()
    for entry in entries:
        item = entry.strip().upper()
        if not item:
            continue
        match = re.fullmatch(r"([A-Z]+)(\d+)(?:\s*-\s*([A-Z]*)(\d+))?", item)
        if not match:
            raise ValueError(f"Invalid ignored_diodes entry: {entry!r}")
        prefix, first, end_prefix, last = match.groups()
        if end_prefix and end_prefix != prefix:
            raise ValueError(f"Mixed prefixes in range: {entry!r}")
        low, high = sorted((int(first), int(last or first)))
        ignored.update(f"{prefix}{n}" for n in range(low, high + 1))
    return ignored
 
 
def validate_settings():
    if cell_size <= 0 or diodes_per_seg < 1:
        raise ValueError("cell_size must be > 0 and diodes_per_seg >= 1.")
    if corner_gap < 0 or digit_gap < 0:
        raise ValueError("corner_gap and digit_gap must not be negative.")
    if pair_gap < cell_size:
        raise ValueError("pair_gap must be at least cell_size to fit the colon.")
    if colon_dot_spacing < cell_size:
        raise ValueError("colon_dot_spacing must be at least cell_size.")
 
 
def find_old_boxes(x, y):
    """Rectangles left by earlier runs: same layer and same start corner."""
    start = VECTOR2I(FromMM(x), FromMM(y))
    return [
        item for item in list(board.GetDrawings())
        if isinstance(item, pcbnew.PCB_SHAPE)
        and item.GetShape() == pcbnew.SHAPE_T_RECT
        and item.GetLayer() == pcbnew.Dwgs_User
        and item.GetStart() == start
    ]
 
 
def draw_boundary_box(x, y, w, h):
    rect = pcbnew.PCB_SHAPE(board)
    rect.SetShape(pcbnew.SHAPE_T_RECT)
    rect.SetLayer(pcbnew.Dwgs_User)
    rect.SetStart(VECTOR2I(FromMM(x), FromMM(y)))
    rect.SetEnd(VECTOR2I(FromMM(x + w), FromMM(y + h)))
    rect.SetFilled(False)
    board.Add(rect)
    return rect
 
 
def line_points(x0, y0, x1, y1, count, angle_deg):
    pts = []
    for i in range(count):
        t = (i + 0.5) / count
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, angle_deg))
    return pts
 
 
def ask_confirm_cli(prompt="Is the result good? [Y/n]: "):
    try:
        reply = input(prompt).strip().lower()
    except EOFError:
        return True
    except KeyboardInterrupt:
        return False
    return not reply.startswith("n")
 
 
validate_settings()
ignored_set = expand_ignored(ignored_diodes)
 
# --- Geometry ---
seg_len = diodes_per_seg * cell_size
end_offset = cell_size * 0.5 + corner_gap      # Crossing centerline to segment end
column_pitch = seg_len + 2.0 * end_offset      # Distance between segment centerlines
digit_w = column_pitch + cell_size
digit_h = 2.0 * column_pitch + cell_size
 
total_w = 4.0 * digit_w + 2.0 * digit_gap + pair_gap + abs(slant_dx)
total_h = digit_h
 
if adjust_boundary:
    box_w = total_w + 2.0 * boundary_padding
    box_h = total_h + 2.0 * boundary_padding
    print(f"Adjusted boundary box to {box_w:.1f} x {box_h:.1f} mm (padding={boundary_padding:.1f} mm).")
elif total_w > box_w or total_h > box_h:
    print(
        f"WARNING: Layout ({total_w:.1f} x {total_h:.1f} mm) is larger than "
        f"boundary box ({box_w:.1f} x {box_h:.1f} mm)."
    )
 
start_x = box_x + (box_w - total_w) * 0.5 + max(-slant_dx, 0.0)
start_y = box_y + (box_h - total_h) * 0.5
 
y_top = start_y + cell_size * 0.5
y_mid = y_top + column_pitch
y_bot = y_mid + column_pitch
 
 
def slant(y):
    """Horizontal shift at height y: slant_dx at the top row, 0 at the bottom row."""
    return slant_dx * (y_bot - y) / (y_bot - y_top)
 
 
def horizontal(left, y):
    x0 = left + end_offset + slant(y)
    return line_points(x0, y, x0 + seg_len, y, diodes_per_seg, 0.0)
 
 
def vertical(x, y_from):
    y0 = y_from + end_offset
    y1 = y0 + seg_len
    return line_points(x + slant(y0), y0, x + slant(y1), y1, diodes_per_seg, 90.0)
 
 
# Left edge of each digit (at the bottom row)
digit_x = [start_x]
for gap in (digit_gap, pair_gap, digit_gap):
    digit_x.append(digit_x[-1] + digit_w + gap)
 
targets = []
for ox in digit_x:
    left = ox + cell_size * 0.5          # Left column centerline
    right = left + column_pitch          # Right column centerline
 
    targets.extend(horizontal(left, y_top))   # A: top
    targets.extend(vertical(right, y_top))    # B: upper-right
    targets.extend(vertical(right, y_mid))    # C: lower-right
    targets.extend(horizontal(left, y_bot))   # D: bottom
    targets.extend(vertical(left, y_mid))     # E: lower-left
    targets.extend(vertical(left, y_top))     # F: upper-left
    targets.extend(horizontal(left, y_mid))   # G: middle
 
# Colon: two dots of 2 diodes each, centered in the gap between digit 2 and digit 3
colon_x = digit_x[1] + digit_w + pair_gap * 0.5
for fraction in (1.0 / 3.0, 2.0 / 3.0):
    dot_y = start_y + total_h * fraction
    for sign in (-0.5, 0.5):
        y = dot_y + sign * colon_dot_spacing
        targets.append((colon_x + slant(y), y, 90.0))
 
# --- Placement ---
old_boxes = []
box_shape = None
if draw_box:
    old_boxes = find_old_boxes(box_x, box_y)
    for old in old_boxes:
        board.Remove(old)
    box_shape = draw_boundary_box(box_x, box_y, box_w, box_h)
 
snapshots = []
placed = 0
skipped = 0
missing = []
locked = []
slot_index = 1
 
for px, py, ang in targets:
    while f"D{slot_index}" in ignored_set:
        skipped += 1
        slot_index += 1
 
    ref = f"D{slot_index}"
    slot_index += 1
 
    fp = board.FindFootprintByReference(ref)
    if fp is None:
        missing.append(ref)
        continue
 
    was_locked = fp.IsLocked()
    if was_locked and not unlock_diodes:
        locked.append(ref)
        continue
 
    pos = fp.GetPosition()
    snapshots.append((fp, VECTOR2I(pos.x, pos.y), fp.GetOrientationDegrees(), was_locked))
    fp.SetLocked(False)
    fp.SetPosition(VECTOR2I(FromMM(px), FromMM(py)))
    fp.SetOrientationDegrees(ang)
    fp.SetLocked(was_locked)
    placed += 1
 
pcbnew.Refresh()
print(f"Positioned {placed} of {len(targets)} diodes (ignored refs skipped: {skipped}).")
if missing:
    print(f"WARNING: missing footprints: {', '.join(missing)}")
if locked:
    print(f"WARNING: locked footprints not moved: {', '.join(locked)}")
 
if not ask_confirm_cli():
    for fp, old_pos, old_ang, was_locked in snapshots:
        fp.SetLocked(False)
        fp.SetPosition(old_pos)
        fp.SetOrientationDegrees(old_ang)
        fp.SetLocked(was_locked)
    if box_shape is not None:
        board.Remove(box_shape)
    for old in old_boxes:
        board.Add(old)
    pcbnew.Refresh()
    print("Reverted all changes.")
else:
    print("Kept new diode positions.")
 