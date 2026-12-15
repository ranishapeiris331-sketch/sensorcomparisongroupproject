"""Build the compact Ouster vs NSE comparison deck (step F).

Run from sensorComparison/ (paths are found from this file's location, so any working folder works):
    /home/arman/Projects/Data29OctVRU/.venv/bin/python presentation/build_deck.py

All numbers come from combined_results/comparison_matrix.csv, combined_results/scorecard.csv and the two
metrics.csv files (step C/D). Screenshots are read from the repo and cropped in memory.
"""
from io import BytesIO
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Paths: the output file and the two screenshot folders
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "presentation" / "Ouster_vs_NSE_LiDAR_comparison.pptx"
O_SHOTS = ROOT / "ouster_arman_leuke/ouster_team/figures_and_clips/screenshots"
N_SHOTS = ROOT / "nse_team/figures_and_clips/screenshots_overlay"

# ---------- palette and fonts ----------
NAVY = RGBColor(0x14, 0x21, 0x3D)
INK = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x5B, 0x65, 0x76)
PANEL = RGBColor(0xEE, 0xF2, 0xF6)
LINE = RGBColor(0xD5, 0xDC, 0xE4)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
OUSTER = RGBColor(0x1B, 0x8A, 0x7E)   # teal
NSE = RGBColor(0xD9, 0x73, 0x1A)      # amber
TIE = RGBColor(0x7B, 0x86, 0x99)      # grey
OUSTER_LIGHT = RGBColor(0xE0, 0xF2, 0xEF)
NSE_LIGHT = RGBColor(0xFB, 0xEB, 0xDC)
TIE_LIGHT = RGBColor(0xE9, 0xEC, 0xF1)
HEAD = "Cambria"
BODY = "Calibri"

# New 16:9 presentation; every slide uses the blank layout
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
# Slide counter for the footer
SLIDE_NO = [0]


# ---------- helpers ----------
# Fill the slide background with one colour
def bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


# Add a text box at (x, y) with width w and height h (all in inches)
def text(slide, x, y, w, h, runs, size=14, color=INK, bold=False, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, margin=0.0, space_after=0, line_spacing=None):
    """runs: str, or list of paragraphs; each paragraph a str or a list of (text, {opts}) tuples."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    # Set the inner margins on all four sides
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Inches(margin))
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        if line_spacing:
            p.line_spacing = line_spacing
        parts = para if isinstance(para, list) else [(para, {})]
        for t, o in parts:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = o.get("color", color)
    return tb


# Add a bulleted list (each item is plain text or a list of styled pieces)
def bullets(slide, x, y, w, h, items, size=14, color=INK, space_after=6):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Inches(0))
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        # Hanging indent and a "•" bullet, set directly in the slide XML
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(int(Inches(0.22))))
        pPr.set("indent", str(-int(Inches(0.22))))
        bu = pPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}buChar", {"char": "•"})
        pPr.append(bu)
        parts = item if isinstance(item, list) else [(item, {})]
        for t, o in parts:
            r = p.add_run()
            r.text = t
            r.font.name = BODY
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", False)
            r.font.color.rgb = o.get("color", color)
    return tb


# Add a filled rectangle (rounded corners by default)
def box(slide, x, y, w, h, fill, line=None, radius=True, shadow=False):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        shp.adjustments[0] = 0.08
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1)
    if not shadow:
        shp.shadow.inherit = False
    return shp


# Slide title, with an optional subtitle below it
def title(slide, t, sub=None, w=9.6):
    text(slide, 0.6, 0.38, w, 0.8, t, size=28, bold=True, font=HEAD, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
    if sub:
        text(slide, 0.6, 1.16, 9.6, 0.4, sub, size=14, color=MUTED)


# Footer line with the slide number
def footer(slide, dark=False):
    SLIDE_NO[0] += 1
    c = RGBColor(0xA9, 0xB4, 0xC6) if dark else MUTED
    text(slide, 0.6, 7.0, 8, 0.3, "Ouster vs NSE  ·  intersection K305  ·  29 Oct 2026, 07:34–07:44 (10 min)",
         size=10, color=c)
    text(slide, 11.73, 7.0, 1.0, 0.3, str(SLIDE_NO[0]), size=10, color=c, align=PP_ALIGN.RIGHT)


# Coloured box in the top right that shows the winner of a criterion
def badge(slide, criterion, weight, winner, confidence):
    col = {"Ouster": OUSTER, "NSE": NSE, "Tie": TIE}[winner]
    b = box(slide, 10.43, 0.42, 2.3, 1.02, col)
    tf = b.text_frame
    tf.margin_left = tf.margin_right = Inches(0.1)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    label = "TIE" if winner == "Tie" else f"WINNER: {winner.upper()}"
    lines = [(label, 18, True), (f"{criterion}  ·  weight {weight} %", 11, False),
             (f"confidence: {confidence}", 11, False)]
    for i, (t, s, bld) in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = t
        r.font.name = BODY
        r.font.size = Pt(s)
        r.font.bold = bld
        r.font.color.rgb = WHITE


# Grey box with the key message of a slide
def takeaway(slide, y, t, h=0.62):
    b = box(slide, 0.6, y, 12.13, h, PANEL)
    text(slide, 0.85, y, 11.7, h, t, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)
    return b


# Add a table; rows[0] is the header row, fills can colour single cells
def table(slide, x, y, w, rows, col_w, size=12, header_fill=NAVY, row_h=0.36, first_col_bold=True,
          fills=None, aligns=None):
    nrows, ncols = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(w), Inches(row_h * nrows))
    tbl = gt.table
    # Turn off the built-in banded-row and header styles
    tblPr = tbl._tbl.tblPr
    tblPr.set("bandRow", "0")
    tblPr.set("firstRow", "0")
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = Inches(cw)
    # Fill and style every cell
    for i in range(nrows):
        tbl.rows[i].height = Inches(row_h)
        for j in range(ncols):
            cell = tbl.cell(i, j)
            val = rows[i][j]
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if fills and fills.get((i, j)) is not None:
                cell.fill.fore_color.rgb = fills[(i, j)]
            elif i == 0:
                cell.fill.fore_color.rgb = header_fill
            else:
                cell.fill.fore_color.rgb = WHITE if i % 2 else RGBColor(0xF6, 0xF8, 0xFA)
            tf = cell.text_frame
            tf.word_wrap = True
            parts = val if isinstance(val, list) else [(val, {})]
            p = tf.paragraphs[0]
            p.alignment = (aligns[j] if aligns else (PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER))
            for t, o in parts:
                r = p.add_run()
                r.text = t
                r.font.name = BODY
                r.font.size = Pt(o.get("size", size))
                r.font.bold = o.get("bold", i == 0 or (j == 0 and first_col_bold))
                r.font.color.rgb = o.get("color", WHITE if i == 0 else INK)
    return tbl


# Column (or bar) chart with one Ouster series and one NSE series
def bar_chart(slide, x, y, w, h, cats, ouster, nse, ttl, fmt='0.0', horizontal=False, maxv=None,
              legend=True):
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("Ouster", ouster)
    cd.add_series("NSE", nse)
    kind = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.font.name = BODY
    ch.font.size = Pt(12)
    ch.font.color.rgb = INK
    ch.has_title = True
    ch.chart_title.text_frame.text = ttl
    tp = ch.chart_title.text_frame.paragraphs[0]
    tp.runs[0].font.size = Pt(14)
    tp.runs[0].font.bold = True
    tp.runs[0].font.color.rgb = INK
    ch.has_legend = legend
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
    plot = ch.plots[0]
    plot.gap_width = 70
    plot.overlap = -10
    # Ouster bars teal, NSE bars amber
    for s, col in zip(plot.series, (OUSTER, NSE)):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = col
        s.invert_if_negative = False
    # Show the value on top of each bar
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = fmt
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(12)
    dl.font.bold = True
    dl.font.color.rgb = INK
    # Hide the value axis (the labels already show the numbers)
    va = ch.value_axis
    va.visible = False
    va.has_major_gridlines = False
    va.minimum_scale = 0
    if maxv:
        va.maximum_scale = maxv
    ca = ch.category_axis
    ca.tick_labels.font.size = Pt(12)
    ca.tick_labels.font.color.rgb = INK
    ca.format.line.color.rgb = LINE
    ca.has_major_gridlines = False
    if horizontal:
        ca.reverse_order = True
    return ch


# Open an image, crop/resize it in memory and return it as JPEG bytes
def img_bytes(path, crop=None, size=None):
    im = Image.open(path).convert("RGB")
    if crop:
        im = im.crop(crop)
    if size:
        im = im.resize(size, Image.LANCZOS)
    buf = BytesIO()
    im.save(buf, format="JPEG", quality=88)
    buf.seek(0)
    return buf


# Put an image on the slide (the image file itself is not changed)
def picture(slide, path, x, y, w=None, h=None, crop=None, name=None):
    pic = slide.shapes.add_picture(img_bytes(path, crop), Inches(x), Inches(y),
                                   Inches(w) if w else None, Inches(h) if h else None)
    if name:
        pic.name = name
    return pic


# Small coloured label with the sensor name
def sensor_tag(slide, x, y, sensor, w=1.0):
    col = OUSTER if sensor == "Ouster" else NSE
    b = box(slide, x, y, w, 0.3, col)
    tf = b.text_frame
    tf.margin_top = tf.margin_bottom = Inches(0)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = sensor
    r.font.name = BODY
    r.font.size = Pt(12)
    r.font.bold = True
    r.font.color.rgb = WHITE


# Bold coloured text for a table cell
def C(t, color=INK, bold=True):
    return [(t, {"color": color, "bold": bold})]


# =====================================================================================
# 1. Title
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, NAVY)
text(s, 0.8, 1.35, 11.5, 0.5, "LiDAR SENSOR COMPARISON  ·  INTERSECTION K305", size=14, bold=True,
     color=RGBColor(0x9F, 0xD8, 0xCF))
text(s, 0.8, 1.9, 11.5, 1.2, [[("Ouster", {"color": RGBColor(0x5C, 0xC8, 0xBA)}),
                               ("  vs  ", {"color": WHITE}),
                               ("NSE", {"color": RGBColor(0xF2, 0xA2, 0x5C)})]],
     size=54, bold=True, font=HEAD)
text(s, 0.8, 3.05, 11.5, 0.6, "How do two LiDAR perception systems compare on the same 10 minutes of traffic?",
     size=22, color=WHITE)
text(s, 0.8, 3.75, 11.5, 0.5,
     "Ouster BlueCity and NewSense Engineering (NSE)  ·  29 October 2026, 07:34–07:44 (morning rush)",
     size=16, color=RGBColor(0xC9, 0xD2, 0xE0))
b = box(s, 0.8, 4.7, 9.6, 0.95, RGBColor(0x22, 0x33, 0x57))
text(s, 1.05, 4.7, 9.2, 0.95, [[("Short answer: ", {"bold": True, "color": WHITE}),
                                ("no clear overall winner. Each system is better at different things.",
                                 {"color": WHITE})]], size=17, anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.8, 6.25, 11.5, 0.4,
     "DS3a group project  ·  Arman, Leuke (Ouster)  ·  Safeer, Hammad (NSE)  ·  Dang (comparison)  ·  November 2026",
     size=12, color=RGBColor(0xA9, 0xB4, 0xC6))
SLIDE_NO[0] += 1

# =====================================================================================
# 2. Result at a glance (scorecard)
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Result at a glance: no clear overall winner",
      "Six criteria, weights agreed before the results were known. Winner gets the full weight, a tie half each.")
# Colours for each verdict (strong colour, light colour)
WIN = {"Ouster": (OUSTER, OUSTER_LIGHT), "NSE": (NSE, NSE_LIGHT), "Tie": (TIE, TIE_LIGHT)}
score_rows = [
    ("Tracking", "30 %", "Tie", "NSE: longer tracks (median 5.2 vs 2.1 s); Ouster: fewer IDs per object (1.48 vs 1.65)", "medium"),
    ("Detection", "20 %", "Ouster", "NSE puts a 2nd box on the same road user: 27.0 % of NSE tracks vs 0.6 %", "high"),
    ("Data quality", "20 %", "NSE", "NSE: all 600 s, 10 Hz, 0 gaps. Ouster: 95 % of time, 685 gaps", "high"),
    ("Position", "15 %", "NSE", "NSE boxes jump far less (0.03 % vs 1.04 % of steps)", "high"),
    ("Classification", "10 %", "Tie", "Label mistakes seen on video for both systems", "low"),
    ("Robustness", "5 %", "Ouster", "Ouster sees about 2× as far (73 m vs 34 m)", "medium"),
]
rows = [["Criterion", "Weight", "Better", "Main evidence (Ouster vs NSE)", "Confidence"]]
fills = {}
# One table row per criterion; colour the "Better" cell
for i, (c, wgt, win, ev, conf) in enumerate(score_rows, start=1):
    col, light = WIN[win]
    rows.append([c, wgt, C(win if win != "Tie" else "Tie", col), ev, conf])
    fills[(i, 2)] = light
table(s, 0.6, 1.75, 8.5, rows, [1.45, 0.8, 0.95, 4.3, 1.0], size=12, row_h=0.56, fills=fills,
      aligns=[PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.CENTER, PP_ALIGN.LEFT, PP_ALIGN.CENTER])
# Total scores with the agreed weights and with equal weights
ch = bar_chart(s, 9.35, 1.65, 3.45, 3.0, ["Agreed weights", "Equal weights"], (45, 50), (55, 50),
               "Total score (out of 100)", fmt='0', maxv=70)
text(s, 9.45, 4.65, 3.3, 1.0, "Winner changes with the weights → by our pre-agreed rule: no clear winner.",
     size=12, color=MUTED)
takeaway(s, 5.95, [[("What this means: ", {"bold": True}),
                    ("NSE gives cleaner, smoother data in a smaller area. Ouster covers twice the distance and "
                     "gives one box per road user. The better choice depends on the use case.", {})]], h=0.8)
footer(s)

# =====================================================================================
# 3. How we compared
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "How we compared: same data, same rules, checked on video", w=12.1)
steps = [
    ("1", "Same 10 minutes", "Both systems' object lists for exactly 07:34:00–07:44:00. Missing data is reported, not hidden."),
    ("2", "Same rules and code", "One written rulebook and one Python pipeline for both. Only numbers with the same definition are compared."),
    ("3", "People check the video", "Two traffic cameras filmed the scene. Team members compared camera and boxes in 44 logged scenes."),
    ("4", "Score with fixed weights", "Weights set before the results were combined. Also scored with equal weights as a check."),
]
# Four step boxes in a row, joined by arrows
cw, gap, x0, y0 = 2.83, 0.27, 0.6, 1.55
for i, (n, hd, body) in enumerate(steps):
    x = x0 + i * (cw + gap)
    box(s, x, y0, cw, 2.45, PANEL)
    # Numbered circle
    circ = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.25), Inches(y0 + 0.25), Inches(0.55), Inches(0.55))
    circ.fill.solid()
    circ.fill.fore_color.rgb = NAVY
    circ.line.fill.background()
    tf = circ.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = n
    r.font.size = Pt(18)
    r.font.bold = True
    r.font.name = BODY
    r.font.color.rgb = WHITE
    text(s, x + 0.25, y0 + 0.92, cw - 0.45, 0.4, hd, size=16, bold=True, color=NAVY)
    text(s, x + 0.25, y0 + 1.35, cw - 0.45, 1.05, body, size=13, color=INK)
    if i < 3:
        arr = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + cw + 0.04), Inches(y0 + 0.4),
                                 Inches(0.19), Inches(0.26))
        arr.fill.solid()
        arr.fill.fore_color.rgb = TIE
        arr.line.fill.background()
# no ground truth callout
box(s, 0.6, 4.3, 6.3, 2.45, RGBColor(0xFD, 0xF3, 0xE7))
text(s, 0.85, 4.45, 5.9, 0.4, "Important: there is no ground truth", size=16, bold=True, color=RGBColor(0x9A, 0x4B, 0x0B))
bullets(s, 0.85, 4.95, 5.85, 1.8, [
    "Nobody counted every road user by hand.",
    "So we cannot say how many objects a system missed, or how many cm a position is off.",
    [("We measure consistency: ", {"bold": True}),
     ("is the data complete, does one object keep one ID, do boxes move smoothly?", {})],
], size=15, space_after=8)
# data in numbers
rows = [["The data in numbers", "Ouster", "NSE"],
        ["Time delivered of 600 s", "570.8 s", "600.0 s"],
        ["Frames (snapshots)", "5,023", "6,000"],
        ["Detections (box in a frame)", "275,163", "201,879"],
        ["Track IDs", "3,507", "1,782"]]
table(s, 7.2, 4.3, 5.53, rows, [2.75, 1.39, 1.39], size=13, row_h=0.49,
      fills={(0, 1): OUSTER, (0, 2): NSE})
footer(s)

# =====================================================================================
# 4. Metrics explained
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "What we measured, in simple terms", w=12.1, sub=
      "A LiDAR system outputs, 10 times per second, a list of boxes. Each box has a position, a class and a track ID.")
rows = [["Criterion (weight)", "Question it answers", "What we counted", "Simple example"],
        ["Data quality (20 %)", "Did we get all the data?", "Share of the 10 min covered; missing snapshots (gaps > 0.15 s)",
         "10 Hz = 6,000 snapshots in 10 min. Ouster sent 5,023 of 5,708 expected."],
        ["Detection (20 %)", "Is there exactly one box per road user?",
         "Duplicate boxes: two IDs < 0.3 m apart for ≥ 5 snapshots",
         "One cyclist gets a 'Cyclist' box and a 'Motorcycle' box on top of each other."],
        ["Tracking (30 %)", "Does one road user keep one ID?",
         "Very short tracks (< 1 s, < 3 s); ID switches; IDs per real object",
         "A pedestrian crossing gets ID 101, then 205, then 311 = 3 IDs for 1 person."],
        ["Position (15 %)", "Do boxes move smoothly?",
         "Jumps > 1 m off the object's own speed; jitter of stopped cars; sudden turns > 150°",
         "A car at 10 m/s should move 1 m per 0.1 s. A box that moves 2.5 m has jumped."],
        ["Classification (10 %)", "Is the label right and stable?", "Label errors seen on video",
         "An ambulance switching between 'Car' and 'Truck' 93 times."],
        ["Robustness (5 %)", "How far and how widely does it see?",
         "Range: 95 % of detections are closer than X m; area covered; occlusions",
         "Range 73 m = only 5 % of detections are farther than 73 m."]]
table(s, 0.6, 1.72, 12.13, rows, [2.1, 2.6, 3.65, 3.78], size=12, row_h=0.66,
      aligns=[PP_ALIGN.LEFT] * 4)
text(s, 0.6, 6.5, 12.1, 0.4, "Lower is better for gaps, duplicates, short tracks, ID switches, jumps and flips. "
     "Higher is better for coverage, track length and range.", size=12, color=MUTED)
footer(s)

# =====================================================================================
# 5. Data quality
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Data quality: NSE delivered every snapshot", "Did each system deliver the full 10 minutes at 10 snapshots per second?")
badge(s, "Data quality", 20, "NSE", "high")
bar_chart(s, 0.5, 1.7, 5.6, 3.9, ["Time covered", "Snapshots delivered"], (95.1, 88.0), (100.0, 100.0),
          "Share of what was expected (%)", fmt='0.0"%"', maxv=115)
rows = [["", "Ouster", "NSE"],
        ["Time covered (of 600 s)", "570.8 s (95.1 %)", "600.0 s (100 %)"],
        ["Snapshots delivered", "5,023 of 5,708 (88.0 %)", "6,000 of 6,000 (100 %)"],
        ["Actual frame rate", "8.8 Hz", "10.0 Hz"],
        ["Gaps > 0.15 s", "685 (68.5 s lost)", "0"],
        ["Repeated timestamps", "107", "0"]]
table(s, 6.5, 1.85, 6.23, rows, [2.13, 2.05, 2.05], size=13, row_h=0.55,
      fills={(0, 1): OUSTER, (0, 2): NSE})
text(s, 6.5, 5.3, 6.2, 0.6, "Ouster starts 29 s late (first snapshot 07:34:29). Its gaps come from the processing "
     "and export step, not the sensor: only 14 raw scans were lost.", size=12, color=MUTED)
takeaway(s, 6.05, [[("In short: ", {"bold": True}),
                    ("NSE's data is complete and regular. Ouster's has holes, so some movements are not recorded.", {})]])
footer(s)

# =====================================================================================
# 6. Detection
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Detection: NSE often puts two boxes on one road user",
      "Two different IDs closer than 0.3 m for at least 5 snapshots: two real road users cannot be that close.")
badge(s, "Detection", 20, "Ouster", "high")
bar_chart(s, 0.5, 1.6, 5.4, 2.45, ["Tracks with a duplicate", "Snapshots with a duplicate"], (0.6, 1.3),
          (27.0, 69.9), "Suspected duplicate boxes (%)", fmt='0.0"%"', maxv=85)
rows = [["", "Ouster", "NSE"],
        ["Duplicate pairs", "12", "328"],
        ["Tracks involved", "22 of 3,507 (0.6 %)", "481 of 1,782 (27.0 %)"],
        ["Fixed objects as pedestrians", "none", "2 (pole, sign)"]]
table(s, 0.6, 4.15, 5.3, rows, [1.9, 1.6, 1.8], size=12, row_h=0.4,
      fills={(0, 1): OUSTER, (0, 2): NSE})
# image pair N25
pw = 3.35
picture(s, O_SHOTS / "zoom_N25pair_073832_5.png", 6.05, 1.75, w=pw, crop=(200, 110, 720, 630), name="Ouster N25")
picture(s, N_SHOTS / "newsense_zoom_N25pair_073832_5.png", 9.38, 1.75, w=pw, crop=(200, 110, 720, 630), name="NSE N25")
sensor_tag(s, 6.15, 1.85, "Ouster")
sensor_tag(s, 9.48, 1.85, "NSE")
text(s, 6.05, 5.2, 6.7, 0.8, [[("Video example, 07:38:32 (N25): ", {"bold": True}),
                                 ("the camera shows two cyclists. Ouster: one Cyclist box each. NSE: three boxes, "
                                  "two stacked on one cyclist (Motorcycle + Cyclist).", {})]], size=12)
takeaway(s, 6.05, [[("In short: ", {"bold": True}),
                    ("NSE's double boxes were confirmed on video in 2 of 2 checkable cases. "
                     "Missed objects cannot be counted without ground truth.", {})]])
footer(s)

# =====================================================================================
# 7. Tracking
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Tracking: a tie with a trade-off", "Does one road user keep one ID from start to end?")
badge(s, "Tracking", 30, "Tie", "medium")
bar_chart(s, 0.5, 1.6, 5.9, 2.45, ["Shorter than 1 s", "Shorter than 3 s"], (36.5, 55.7), (7.7, 34.3),
          "Very short tracks (% of classified tracks)", fmt='0.0"%"', maxv=70)
rows = [["", "Ouster", "NSE"],
        ["Classified tracks", "3,013", "1,782"],
        ["Tracks shorter than 1 s", "1,101 (36.5 %)", "137 (7.7 %)"],
        ["Median track length", "2.1 s", "5.2 s"],
        ["Apparent ID switches", "1,130 (32.2 %)", "408 (22.9 %)"]]
table(s, 0.6, 4.1, 5.8, rows, [2.4, 1.7, 1.7], size=12, row_h=0.34,
      fills={(0, 1): OUSTER, (0, 2): NSE})
# IDs per object callout
box(s, 6.8, 1.75, 5.93, 1.95, PANEL)
text(s, 7.05, 1.85, 5.5, 0.4, "IDs per real road user (lower is better)", size=15, bold=True, color=NAVY)
text(s, 7.05, 2.25, 5.5, 0.35, "ID switches + duplicate boxes counted together", size=12, color=MUTED)
text(s, 7.05, 2.6, 2.5, 0.75, "1.48", size=40, bold=True, color=OUSTER, font=HEAD)
text(s, 7.05, 3.3, 2.5, 0.3, "Ouster", size=13, bold=True, color=OUSTER)
text(s, 9.9, 2.6, 2.5, 0.75, "1.65", size=40, bold=True, color=NSE, font=HEAD)
text(s, 9.9, 3.3, 2.5, 0.3, "NSE", size=13, bold=True, color=NSE)
text(s, 6.8, 3.9, 5.9, 0.35, "Why we call it a tie", size=15, bold=True, color=NAVY)
bullets(s, 6.8, 4.3, 5.9, 1.7, [
    [("NSE looks better ", {"bold": True}), ("on short tracks and ID switches.", {})],
    [("But NSE only shows a track after about 1 s ", {"bold": True}),
     ("(10 snapshots), so its < 1 s number is flattered.", {})],
    [("And NSE's duplicate boxes mean more IDs per road user ", {"bold": True}), ("(1.65 vs 1.48).", {})],
], size=13, space_after=4)
takeaway(s, 6.05, [[("In short: ", {"bold": True}),
                    ("NSE tracks last longer; Ouster gives each road user fewer IDs. Neither is clearly better.", {})]])
footer(s)

# =====================================================================================
# 8. Position
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Position: NSE boxes move more smoothly",
      "Do boxes move the way the object's own reported speed says? (consistency, not accuracy)")
badge(s, "Position", 15, "NSE", "high")
bar_chart(s, 0.5, 1.65, 5.6, 3.3, ["Position jumps > 1 m", "Heading flips > 150°"], (1.04, 0.51), (0.03, 7.66),
          "Share of movement steps (%)", fmt='0.00"%"', maxv=9.5)
rows = [["", "Ouster", "NSE"],
        ["Steps checked (0.1 s each)", "271,243", "200,097"],
        ["Jumps > 1 m", "2,824 (1.04 %)", "63 (0.03 %)"],
        ["Jumps > 3 m", "232", "0"],
        ["Wobble of a stopped car", "6.1 cm", "2.2 cm"],
        ["99 % of steps are off by less than", "1.44 m", "0.48 m"],
        ["Heading flips > 150°", "662 (0.51 %)", "4,246 (7.66 %)"]]
table(s, 6.5, 1.75, 6.23, rows, [2.83, 1.7, 1.7], size=13, row_h=0.45,
      fills={(0, 1): OUSTER, (0, 2): NSE, (6, 1): OUSTER_LIGHT})
text(s, 6.5, 5.0, 6.2, 0.95, [[("Example: ", {"bold": True}),
                               ("a car at 10 m/s should move 1 m in 0.1 s. If its box moves 2.5 m, that is a jump. "
                                "A heading flip is a box that suddenly turns around: NSE mostly on pedestrian and "
                                "cyclist boxes (about 180°).", {})]], size=12, color=MUTED)
takeaway(s, 6.05, [[("In short: ", {"bold": True}),
                    ("NSE is better on 7 position measures, Ouster on one: its boxes rarely flip direction.", {})]])
footer(s)

# =====================================================================================
# 9. Range
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Range: Ouster sees about twice as far", "How far from the sensor and how large an area does each system cover?")
badge(s, "Robustness", 5, "Ouster", "medium")
bev = (716, 0, 1676, 960)
ph = 3.6
picture(s, O_SHOTS / "ouster_074234_0.png", 0.6, 1.7, h=ph, crop=bev, name="Ouster bird's-eye view 07:42:34")
picture(s, N_SHOTS / "newsense_074234_0.png", 4.3, 1.7, h=ph, crop=bev, name="NSE bird's-eye view 07:42:34")
sensor_tag(s, 0.7, 1.8, "Ouster")
sensor_tag(s, 4.4, 1.8, "NSE")
text(s, 0.6, 5.38, 7.3, 0.6, "Same moment (07:42:34), bird's-eye view of all boxes. The ambulance (red box, lower left) "
     "is 38 m from NSE: NSE picks it up 4.5 s later (as a Van) and then tracks it for 78.6 s.",
     size=12, color=MUTED)
rows = [["", "Ouster", "NSE"],
        ["Range (95 % of boxes closer than)", "73.2 m", "34.1 m"],
        ["Area covered regularly", "4,868 m²", "2,464 m²"],
        ["Boxes per snapshot", "54.8", "33.6"]]
table(s, 8.2, 1.75, 4.53, rows, [2.33, 1.1, 1.1], size=13, row_h=0.6,
      fills={(0, 1): OUSTER, (0, 2): NSE})
bullets(s, 8.2, 4.35, 4.5, 1.6, [
    "Objects beyond NSE's range are not counted as NSE misses.",
    "Range also depends on where and how each sensor is mounted and set up.",
], size=12, color=INK, space_after=4)
takeaway(s, 6.05, [[("In short: ", {"bold": True}),
                    ("range counts only 5 % in our score, but it may matter most when choosing a system for a large "
                     "intersection.", {})]])
footer(s)

# =====================================================================================
# 10. Classification + video
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
title(s, "Classification: both systems make label mistakes",
      "Labels checked on the camera video. Example: three waiting cyclists, then a bus passes (07:43:17 → 07:43:22).")
badge(s, "Classification", 10, "Tie", "low")
sq = 2.6
crop = (240, 180, 880, 820)
imgs = [(O_SHOTS / "zoom_E16pair_074317_0.png", "Ouster"), (N_SHOTS / "newsense_zoom_E16pair_074317_0.png", "NSE"),
        (O_SHOTS / "zoom_E16pair_074322_0.png", "Ouster"), (N_SHOTS / "newsense_zoom_E16pair_074322_0.png", "NSE")]
xs = [0.6, 0.6 + sq + 0.05, 6.78, 6.78 + sq + 0.05]
for (p, sen), x in zip(imgs, xs):
    picture(s, p, x, 1.95, w=sq, crop=crop, name=f"{sen} bus scene")
    sensor_tag(s, x + 0.08, 2.03, sen, w=0.9)
    # dashed circle where the three cyclists wait (centre ~ (620, 472) px in the 960 px zoom image)
    cx, cy, r = x + (620 - 240) / 640 * sq, 1.95 + (472 - 180) / 640 * sq, 0.36
    ov = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - r), Inches(cy - r * 0.8), Inches(2 * r), Inches(1.6 * r))
    ov.fill.background()
    ov.line.color.rgb = WHITE
    ov.line.width = Pt(1.75)
    ov.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    ov.shadow.inherit = False
    ov.name = "cyclist group marker"
text(s, 0.6, 1.62, 5.6, 0.3, "Before the bus (07:43:17)", size=13, bold=True, color=NAVY)
text(s, 6.78, 1.62, 5.6, 0.3, "Bus passes (07:43:22)", size=13, bold=True, color=NAVY)
text(s, 0.6, 4.6, 5.95, 0.7, "Dashed circle: the group. Ouster labels 1 of 3 as Cyclist, NSE none (Pedestrian / "
     "Motorcycle). Our two reviewers disagreed on whether they were cyclists.", size=12)
text(s, 6.78, 4.6, 5.95, 0.7, "The bus blocks the LiDAR's view: both lose the group (Ouster 8.5 s, NSE 10.3 s). "
     "Hidden, not missed. Both come back with new IDs.", size=12)
# label errors row
box(s, 0.6, 5.33, 5.95, 0.56, OUSTER_LIGHT)
text(s, 0.8, 5.33, 5.6, 0.56, [[("Ouster: ", {"bold": True, "color": OUSTER}),
                               ("an ambulance switches between Car and Truck 93 times.", {})]], size=12,
     anchor=MSO_ANCHOR.MIDDLE)
box(s, 6.78, 5.33, 5.95, 0.56, NSE_LIGHT)
text(s, 6.98, 5.33, 5.6, 0.56, [[("NSE: ", {"bold": True, "color": NSE}),
                               ("cyclists labelled Motorcycle; a pole and a sign reported as pedestrians.", {})]],
     size=12, anchor=MSO_ANCHOR.MIDDLE)
takeaway(s, 6.05, [[("In short: ", {"bold": True}),
                    ("mistakes on both sides and no common way to count them, so a tie with low confidence.", {})]])
footer(s)

# =====================================================================================
# 11. Limits, next steps, questions for the vendors
# =====================================================================================
s = prs.slides.add_slide(BLANK)
bg(s, NAVY)
text(s, 0.6, 0.38, 12, 0.8, "Limits, next steps and open questions", size=28, bold=True, font=HEAD, color=WHITE,
     anchor=MSO_ANCHOR.MIDDLE)
cols = [
    ("Limits of this study", [
        "One 10-minute morning sample.",
        "No ground truth: no accuracy, no miss counts.",
        "The sensors stand at different places and cover different areas.",
        "Some video scenes could not be checked (sun glare, blur).",
        "Weights are a choice; we show two sets.",
    ]),
    ("Next steps", [
        "Compare only the area both sensors cover.",
        "Check coverage of crossings and waiting areas (pedestrians, cyclists).",
        "Weights tuned for pedestrian and cyclist safety.",
        "More and longer time windows.",
        "A small hand-labelled sample to measure accuracy.",
    ]),
    ("Questions for the vendors", [
        "NSE: why two boxes with different classes on one road user?",
        "NSE: is the 34 m range a setting or a limit?",
        "NSE: why do pedestrian boxes flip direction?",
        "Ouster: why 685 gaps and a 29 s late start in the export?",
        "Ouster: can the Car/Truck label flicker be reduced?",
    ]),
]
# Three dark columns with bullet lists
for i, (hd, items) in enumerate(cols):
    x = 0.6 + i * 4.18
    box(s, x, 1.45, 3.95, 4.6, RGBColor(0x22, 0x33, 0x57))
    text(s, x + 0.25, 1.65, 3.5, 0.45, hd, size=17, bold=True, color=RGBColor(0x9F, 0xD8, 0xCF))
    bullets(s, x + 0.25, 2.25, 3.5, 3.7, items, size=15, color=WHITE, space_after=10)
footer(s, dark=True)

# Save the file
prs.save(OUT)
print("saved", OUT)
