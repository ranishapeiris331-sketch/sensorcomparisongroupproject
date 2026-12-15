"""Build the team presentation (overview + five individual parts) as a PowerPoint file.

Same content and speaker notes as the online draft deck (https://claude.ai/artifact/8yHm2e7tDWouN16cJtq3DU),
rebuilt with python-pptx so it can be sent as a file. Fonts: Calibri only, so it looks the same on any computer
with Office.

Run (from anywhere):
    /home/arman/Projects/Data29OctVRU/.venv/bin/python docs/presentation/build_team_deck.py
Writes docs/presentation/K305_team_presentation.pptx.

Layout is written on a 1920 x 1080 px canvas (same numbers as the online deck) and converted:
1 px = 6350 EMU, font size in pt = px / 2.
"""
import math
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

# Paths: the output file and the test-gallery image used on one slide
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "presentation" / "K305_team_presentation.pptx"
GALLERY = ROOT / "nearMisses" / "outputs" / "synthetic_validation" / "scene_gallery.png"

# ---------- look ----------
NAVY = RGBColor(0x14, 0x21, 0x3D)
PAPER = RGBColor(0xF7, 0xF6, 0xF2)
CARD = RGBColor(0xFF, 0xFD, 0xF8)
SIDEBAR = RGBColor(0xED, 0xEA, 0xE2)
LINE = RGBColor(0xE2, 0xDE, 0xD3)
BODY = RGBColor(0x4A, 0x55, 0x68)
QUIET = RGBColor(0x5B, 0x64, 0x73)
ACCENT = RGBColor(0xA8, 0x4F, 0x15)
ORANGE = RGBColor(0xE0, 0x7A, 0x2E)
SOFT = RGBColor(0xC9, 0xD3, 0xE3)
ACCENT_DARK = RGBColor(0xF0, 0xA0, 0x60)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"

W, H, M = 1920, 1080, 128          # canvas and side margin (px)
INNER = W - 2 * M                  # 1664
CHAR = 0.52                        # average Calibri character width / font size (for line estimates)

# New presentation with the 1920 x 1080 canvas size; every slide uses the blank layout
prs = Presentation()
prs.slide_width = Emu(W * 6350)
prs.slide_height = Emu(H * 6350)
BLANK = prs.slide_layouts[6]
# Page counter for the footer
PAGE = [0]


# Convert canvas pixels to PowerPoint units (EMU)
def px(v):
    return Emu(int(round(v * 6350)))


def lines(t, size, width):
    """Estimated number of wrapped lines for text t at font size `size` px in a box `width` px wide."""
    # Count how many words fit on each line, then how many lines the text needs
    per_line = max(1, int(width / (CHAR * size)))
    n = 0
    for part in t.split("\n"):
        words, cur, k = part.split(), 0, 1
        for w_ in words:
            add = len(w_) + (1 if cur else 0)
            if cur + add > per_line:
                k, cur = k + 1, len(w_)
            else:
                cur += add
        n += k
    return n


# ---------- primitives ----------
# Fill the slide background with one colour
def bg(slide, color):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = color


# Add a filled rectangle (rounded corners unless radius = 0)
def rect(slide, x, y, w, h, fill, line=None, radius=16):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                 px(x), px(y), px(w), px(h))
    if radius:
        shp.adjustments[0] = min(0.5, radius / min(w, h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1.5)
    shp.shadow.inherit = False
    return shp


# Add a text box; sizes are in canvas pixels
def textbox(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, align=PP_ALIGN.LEFT):
    """paras: list of dicts {t, size(px), color, bold, gap(px before), spacing} or (text, {opts}) run lists."""
    tb = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, p_ in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = p_.get("align", align)
        p.line_spacing = p_.get("spacing", 1.0)
        if i and p_.get("gap"):
            p.space_before = Pt(p_["gap"] / 2)
        runs = p_["runs"] if "runs" in p_ else [(p_["t"], {})]
        for t, o in runs:
            r = p.add_run()
            r.text = t
            r.font.name = FONT
            r.font.size = Pt(o.get("size", p_.get("size", 24)) / 2)
            r.font.bold = o.get("bold", p_.get("bold", False))
            r.font.color.rgb = o.get("color", p_.get("color", BODY))
    return tb


# Estimated height of one paragraph (px), used to size boxes before drawing
def para_height(p_, width):
    size = p_.get("size", 24)
    text = p_["t"] if "t" in p_ else "".join(t for t, _ in p_["runs"])
    return lines(text, size, width) * size * 1.2 * p_.get("spacing", 1.0) + p_.get("gap", 0)


# Speaker notes of the slide
def notes(slide, t):
    slide.notes_slide.notes_text_frame.text = t


# Footer label on the left and the page number on the right
def footer(slide, label, dark=False):
    PAGE[0] += 1
    c = SOFT if dark else QUIET
    textbox(slide, M, H - 64 - 30, 1400, 30, [dict(t=label, size=24, color=c)])
    textbox(slide, W - M - 200, H - 64 - 30, 200, 30, [dict(t=str(PAGE[0]), size=24, color=c)], align=PP_ALIGN.RIGHT)


# Start a new blank slide with a background colour
def new_slide(color=PAPER):
    s = prs.slides.add_slide(BLANK)
    bg(s, color)
    return s


def head(slide, eyebrow, title, lead=None, dark=False):
    """Eyebrow + title (+ lead) at the top margin. Returns the y where content can start."""
    y = M
    textbox(slide, M, y, INNER, 30, [dict(t=eyebrow, size=24, bold=True, color=ACCENT_DARK if dark else ACCENT)])
    y += 46
    th = lines(title, 72, INNER) * 72 * 1.1
    textbox(slide, M, y, INNER, th, [dict(t=title, size=72, bold=True, color=PAPER if dark else NAVY, spacing=0.92)])
    y += th
    if lead:
        y += 16
        lh = lines(lead, 32, 1500) * 32 * 1.3
        textbox(slide, M, y, 1500, lh, [dict(t=lead, size=32, color=SOFT if dark else BODY, spacing=1.08)])
        y += lh
    return y + 48


# ---------- cards and steps ----------
# Turn one card (a dict with optional num, n, tag, h, p) into a list of paragraphs
def card_paras(c):
    ps = []
    if c.get("num"):
        ps.append(dict(t=c["num"], size=72, bold=True, color=ACCENT))
    if c.get("n"):
        ps.append(dict(t=c["n"], size=44, bold=True, color=ACCENT))
    if c.get("tag"):
        ps.append(dict(t=c["tag"], size=24, bold=True, color=ACCENT, gap=16 if ps else 0))
    if c.get("h"):
        ps.append(dict(t=c["h"], size=32, bold=True, color=NAVY, gap=16 if ps else 0))
    for b in c.get("p", []):
        if isinstance(b, tuple):  # bold line
            ps.append(dict(t=b[0], size=24, bold=True, color=BODY, gap=16, spacing=1.1))
        else:
            ps.append(dict(t=b, size=24, color=BODY, gap=16 if ps else 0, spacing=1.1))
    return ps


# Height a card needs for its text
def card_height(c, w, pad):
    return 2 * pad + sum(para_height(p, w - 2 * pad) for p in card_paras(c)) + 8


def cards(slide, y, items, cols, gap=32, pad=40, x0=M, width=INNER, fill=CARD):
    """Grid of cards; returns the y below the grid."""
    # Card width; every row of cards gets the height of its tallest card
    w = (width - gap * (cols - 1)) / cols
    for r in range(math.ceil(len(items) / cols)):
        row = items[r * cols:(r + 1) * cols]
        h = max(card_height(c, w, pad) for c in row)
        for i, c in enumerate(row):
            x = x0 + i * (w + gap)
            rect(slide, x, y, w, h, c.get("fill", fill), ORANGE if c.get("hot") else LINE)
            textbox(slide, x + pad, y + pad, w - 2 * pad, h - 2 * pad, card_paras(c))
        y += h + gap
    return y - gap


# Simple table: navy header row, then alternating light rows
def table(slide, x, y, w, rows, col_w, size=28, aligns=None):
    n, k = len(rows), len(rows[0])
    row_h = size * 2.1
    gt = slide.shapes.add_table(n, k, px(x), px(y), px(w), px(row_h * n))
    tbl = gt.table
    tblPr = tbl._tbl.tblPr
    tblPr.set("bandRow", "0")
    tblPr.set("firstRow", "0")
    for j, cw in enumerate(col_w):
        tbl.columns[j].width = px(w * cw)
    for i in range(n):
        tbl.rows[i].height = px(row_h)
        for j in range(k):
            cell = tbl.cell(i, j)
            cell.margin_left = cell.margin_right = px(16)
            cell.margin_top = cell.margin_bottom = px(6)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if i == 0 else (CARD if i % 2 else PAPER)
            p = cell.text_frame.paragraphs[0]
            p.alignment = aligns[j] if aligns else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = rows[i][j]
            r.font.name = FONT
            r.font.size = Pt(size / 2)
            r.font.bold = i == 0
            r.font.color.rgb = PAPER if i == 0 else NAVY
    return y + row_h * n


# One line (or more) of small grey text; returns the y below it
def note_line(slide, y, t, size=24, color=QUIET, width=INNER):
    h = lines(t, size, width) * size * 1.3
    textbox(slide, M, y, width, h, [dict(t=t, size=size, color=color, spacing=1.08)])
    return y + h


# A standard slide: heading, then cards and/or steps, then an optional note line
def content_slide(eyebrow, title, foot, note, lead=None, items=None, cols=2, after=None, step_items=None):
    s = new_slide()
    y = head(s, eyebrow, title, lead)
    if items:
        y = cards(s, y, items, cols)
    if step_items:
        y = cards(s, y, step_items, cols, gap=24, pad=32)
    if after:
        y = note_line(s, y + 48, after)
    footer(s, foot)
    notes(s, note)
    return s


# Section slide that opens each team member's 15-minute part
def divider(n, name, focus, note):
    s = new_slide(NAVY)
    rect(s, M, 520, 120, 8, ORANGE, radius=4)
    textbox(s, M, 556, INNER, 30, [dict(t=f"CONTRIBUTION {n} OF 5", size=24, bold=True, color=ACCENT_DARK)])
    textbox(s, M, 600, INNER, 140, [dict(t=name, size=120, bold=True, color=PAPER)])
    textbox(s, M, 760, INNER, 60, [dict(t=focus, size=44, color=SOFT)])
    # Small "15 minutes" pill
    pill = rect(s, M, 856, 220, 52, ACCENT_DARK, radius=26)
    tf = pill.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = "15 minutes"
    r.font.name = FONT
    r.font.size = Pt(12)
    r.font.bold = True
    r.font.color.rgb = NAVY
    PAGE[0] += 1
    notes(s, note)


# ================================================================== slides
# 1 cover
s = new_slide(NAVY)
rect(s, M, 400, 120, 8, ORANGE, radius=4)
textbox(s, M, 436, INNER, 30, [dict(t="DS3A GROUP PROJECT · INTERSECTION K305", size=24, bold=True, color=ACCENT_DARK)])
textbox(s, M, 480, INNER, 270, [dict(t="Finding near misses with LiDAR", size=120, bold=True, color=PAPER, spacing=0.9)])
textbox(s, M, 760, INNER, 60, [dict(t="Sensor comparison, near-miss analysis and a review dashboard", size=44, color=SOFT)])
textbox(s, M, 850, INNER, 44, [dict(t="Arman · Hammad · Safeer · Leuke · Dang · [Presentation date]", size=32, color=PAPER)])
PAGE[0] += 1
notes(s, "Overview, presented by Arman (about 20 minutes in total for slides 1–13). Welcome everyone, introduce the "
         "team and say the plan: a 20-minute overview of the whole project, then each of us presents their own part "
         "for 15 minutes.")

# 2 agenda
s = new_slide()
y = head(s, "TODAY", "Six parts, about 95 minutes")
R, L = PP_ALIGN.RIGHT, PP_ALIGN.LEFT
table(s, M, y, INNER, [
    ["#", "Presenter", "Topic", "Time"],
    ["1", "Arman", "Overview: what we did and what we found", "20 min"],
    ["2", "Arman", "Analysis: the code and the logic behind it", "15 min"],
    ["3", "Hammad", "Analysis: testing and validation", "15 min"],
    ["4", "Safeer", "Dashboard: building the review tool", "15 min"],
    ["5", "Leuke", "Tests, the link to the dashboard, documents", "15 min"],
    ["6", "Dang", "Dashboard: design and comparison views", "15 min"],
], [0.08, 0.2, 0.56, 0.16], aligns=[L, L, L, R])
footer(s, "Overview · Arman")
notes(s, "About 1 minute. Walk through the order. Questions are welcome at the end of each part.")

# 3 the project
content_slide("THE PROJECT", "Two questions about one intersection", "Overview · Arman",
              "About 2 minutes. The project has two parts. Part 1, the sensor comparison, was finished in November "
              "2026. Part 2, the near-miss analysis, started on 1 December 2026 and is still going. Part 1 taught us "
              "how good (and how messy) the data is, which matters a lot for Part 2.",
              items=[
                  dict(tag="PART 1 · FINISHED", h="Which sensor gives us better data?",
                       p=["Two LiDAR systems watch the same crossing: Ouster BlueCity and NewSense Engineering (NSE). "
                          "We compared them on exactly the same 10 minutes."]),
                  dict(tag="PART 2 · IN PROGRESS", h="Can we find near misses automatically?", hot=True,
                       p=["We use the sensor data to find dangerous moments between pedestrians or cyclists and "
                          "vehicles, and check each one on video."]),
              ])

# 4 the data
content_slide("THE DATA", "What the sensors give us", "Overview · Arman",
              "About 2 minutes. Explain an object list in simple words: it is not a video, it is a table of boxes. "
              "Each box has a position, size, direction, speed and a label. The track ID lets us follow the same "
              "person or car from frame to frame. Ouster’s data is missing the first 29 seconds of the window; NSE "
              "covers all 600 seconds.",
              lead="A LiDAR sensor measures distance with laser light. Its software turns the measurements into a list "
                   "of road users, 10 times per second.",
              items=[
                  dict(num="10 min", p=["29 Oct 2026, 07:34–07:44, the same window for both sensors"]),
                  dict(num="10×", p=["per second, a new snapshot (frame) of every road user"]),
                  dict(num="2", p=["sensors: Ouster BlueCity and NewSense Engineering (NSE)"]),
                  dict(num="29×20 m", p=["the marked zone we search for near misses"]),
              ], cols=4,
              after="For each road user and frame: position, size, direction, speed, class (pedestrian, cyclist, "
                    "car…) and a track ID that follows it over time.")

# 5 how we compared
content_slide("PART 1 · SENSOR COMPARISON", "How we compared the two sensors", "Overview · Arman",
              "About 2 minutes. The key idea is fairness: the same code and the same definitions for both sensors. "
              "Then people checked the numbers on video, because without ground truth we cannot measure accuracy "
              "directly. Finally we scored with weights that were fixed before the results were combined.",
              step_items=[
                  dict(n="1", h="Same code, same rules", p=["Both sensors went through one analysis pipeline with "
                                                            "shared definitions, so every number means the same "
                                                            "thing for both."]),
                  dict(n="2", h="Check by eye", p=["Overlay videos put the camera view next to the LiDAR boxes. We "
                                                   "reviewed 44 scenes (16 Ouster, 28 NSE) and wrote down what we "
                                                   "saw."]),
                  dict(n="3", h="Score fairly", p=["A comparison table of 56 measures, then a scorecard with 6 "
                                                   "weighted criteria, scored twice: with fixed weights and with "
                                                   "equal weights."]),
              ], cols=3,
              after="We measured consistency (gaps, duplicate boxes, ID switches), not accuracy: there is no “ground "
                    "truth” to compare against.")

# 6 comparison result
s = new_slide()
y = head(s, "PART 1 · RESULT", "No clear winner")
tw = 960
yb = table(s, M, y, tw, [
    ["Criterion", "Weight", "Better"],
    ["Tracking", "30", "Tie"],
    ["Detection", "20", "Ouster"],
    ["Data quality", "20", "NSE"],
    ["Position", "15", "NSE"],
    ["Classification", "10", "Tie"],
    ["Robustness", "5", "Ouster"],
], [0.5, 0.2, 0.3], aligns=[L, R, L])
xr = M + tw + 64
textbox(s, xr, y, 640, 150, [dict(t="55 : 45", size=120, bold=True, color=ACCENT)])
textbox(s, xr, y + 150, 640, 40, [dict(t="NSE : Ouster with fixed weights", size=24, color=QUIET)])
textbox(s, xr, y + 214, 640, 150, [dict(t="50 : 50", size=120, bold=True, color=ACCENT)])
textbox(s, xr, y + 364, 640, 40, [dict(t="with equal weights", size=24, color=QUIET)])
note_line(s, yb + 48, "NSE: cleaner data and steadier positions. Ouster: fewer duplicate IDs and twice the range.",
          size=32, color=BODY)
footer(s, "Overview · Arman")
notes(s, "About 2 minutes. The winner changes with the weights, so the honest answer is “no clear overall winner in "
         "this sample”. Tracking is a tie because NSE has fewer short tracks but gives one object several IDs more "
         "often. If asked: under the first draft, where Tracking went to NSE, NSE would have won both weightings.")

# 7 what is a near miss
content_slide("PART 2 · NEAR MISSES", "What is a near miss?", "Overview · Arman",
              "About 2 minutes. Use an everyday example: a car approaching a pedestrian at a crossing. TTC asks how "
              "long until they would collide if nothing changes. PET asks how close in time they used the same piece "
              "of road. Both under 1.5 seconds count as a near miss. A PET between 1.5 and 5 seconds is logged as an "
              "“interaction”: close, but not dangerous.",
              lead="A dangerous moment between a pedestrian or cyclist and a vehicle that ends without a crash. We "
                   "measure it with two standard numbers.",
              items=[
                  dict(tag="TTC · TIME-TO-COLLISION", h="“If nobody changes course, how soon do they hit?”",
                       p=["Both keep their speed and direction; we count the seconds until their boxes would touch.",
                          ("Near miss: 1.5 s or less",)]),
                  dict(tag="PET · POST-ENCROACHMENT TIME", h="“How close in time did they pass the same spot?”",
                       p=["Where their paths cross, we count the seconds between the first and the second one "
                          "passing.", ("Near miss: 1.5 s or less",)]),
              ],
              after="Under 1 s = serious. These limits are the standard defaults of the FHWA SSAM tool used in "
                    "traffic-safety research.")

# 8 proof
s = new_slide()
y = head(s, "PART 2 · PROOF ON CLEAN DATA", "With clean data, the method finds every near miss")
textbox(s, M, y, 560, 150, [dict(t="24 / 24", size=120, bold=True, color=ACCENT)])
textbox(s, M + 560, y + 70, INNER - 560, 60,
        [dict(t="checks passed: 12 test scenes, each in both sensors’ formats", size=32, color=BODY)])
y += 150 + 48
cards(s, y, [
    dict(h="6 scenes it must find", p=["Example: a car brakes and stops 1 m before a pedestrian. Physics says TTC "
                                       "0.50 s; the code finds 0.50 s."]),
    dict(h="6 scenes it must ignore", p=["A safe pass, the same scene just outside the zone, two pedestrians, a "
                                         "crossing 7 s apart: nothing found."]),
    dict(h="Real-world quirks included", p=["Dropped frames, tracks that start as “Unknown”, NSE’s own coordinates. "
                                            "Still every answer is right."]),
], 3)
footer(s, "Overview · Arman")
notes(s, "About 2 minutes. This is the most important proof of the project. We built test scenes where we know the "
         "right answer from simple physics, wrote them in the sensors’ real file format and ran them through the "
         "unchanged code. All 24 checks pass, within 0.1 s. Hammad will show the details in his part.")

# 9 real data
s = new_slide()
y = head(s, "PART 2 · REAL DATA", "Real data: more near misses than reality")
tw = 800
yb = table(s, M, y, tw, [
    ["07:34–07:44", "Ouster", "NSE"],
    ["Near misses found", "12", "11"],
    ["Serious (under 1 s)", "2", "8"],
    ["Interactions", "28", "26"],
    ["Show error signs", "5 of 12", "6 of 11"],
], [0.52, 0.24, 0.24], aligns=[L, R, R])
xr = M + tw + 64
textbox(s, xr, y, INNER - tw - 64, 330, [
    dict(t="Why the counts are too high", size=32, bold=True, color=NAVY),
    dict(runs=[("Duplicate boxes: ", dict(bold=True)), ("one person seen twice", {})], size=28, gap=24),
    dict(runs=[("Ghost tracks: ", dict(bold=True)), ("“objects” that exist for under 1 s", {})], size=28, gap=12),
    dict(runs=[("Overlapping boxes ", dict(bold=True)), ("from the very first frame", {})], size=28, gap=12),
    dict(runs=[("Standing vehicles ", dict(bold=True)), ("treated as a threat", {})], size=28, gap=12),
])
note_line(s, max(yb, y + 330) + 48, "The data is not clean, so we count more near misses than really happened.",
          size=32, color=BODY)
footer(s, "Overview · Arman")
notes(s, "About 2 minutes. On the real data both sensors find about a dozen near misses. But about half of them show "
         "signs of sensor errors, for example a duplicate box of the same person, or a ghost object that exists for "
         "less than a second. These create near misses that never happened, so the counts are higher than reality. "
         "The exact number of real near misses will come from the video review. Do not read the two columns as "
         "“which sensor sees more”: the sensors label cyclists differently and Ouster misses the first 29 seconds.")

# 10 statement
s = new_slide(ORANGE)
textbox(s, M, 300, INNER, 300, [dict(t="The method works. The data is what limits it.", size=120, bold=True,
                                     color=NAVY, spacing=0.9)])
textbox(s, M, 650, INNER, 130, [dict(t="Clean data: every near miss found. Real data: extra near misses from sensor "
                                       "errors, which we are filtering out step by step.", size=44, color=NAVY)])
PAGE[0] += 1
notes(s, "About 1 minute. Pause on this slide. This is the one sentence to remember from the overview: the analysis "
         "itself is proven; the accuracy of the real-world result depends on how clean the data is.")

# 11 dashboard
content_slide("PART 2 · REVIEW DASHBOARD", "Every event is checked by a person on video", "Overview · Arman",
              "About 2 minutes. The dashboard closes the loop between the analysis and reality. Safeer and Dang will "
              "show how it was built and designed, and Leuke how the analysis results flow into it.",
              lead="The code finds candidates. A small web dashboard lets a reviewer confirm or reject each one in "
                   "about a minute.",
              step_items=[
                  dict(n="1", h="Pick an event", p=["Filter by sensor, severity, road-user type or review status."]),
                  dict(n="2", h="Watch the moment", p=["The overlay video jumps straight to the worst moment of the "
                                                       "event."]),
                  dict(n="3", h="Decide", p=["Genuine, not genuine, not visible, or not enough evidence."]),
                  dict(n="4", h="Save and share", p=["Decisions are stored with the reviewer’s name and notes, and "
                                                     "export as a table."]),
              ], cols=4)

# 12 done / now / next
content_slide("WHERE WE ARE", "Done, now and next", "Overview · Arman",
              "About 2 minutes. The filters are tested against the human video decisions, so we only keep a filter if "
              "it removes errors without removing real near misses.",
              items=[
                  dict(tag="DONE", h="Proven method", p=["Sensor comparison finished and presented. Near-miss "
                                                         "detection built and passed all 24 checks. Review dashboard "
                                                         "working."]),
                  dict(tag="NOW", h="Video review", hot=True, p=["Every near miss from both sensors is being checked "
                                                                 "on video in the dashboard."]),
                  dict(tag="NEXT", h="Cleaner data", p=["Add filters one at a time: overlapping boxes, very short "
                                                        "tracks, standing vehicles, known duplicates. Check each "
                                                        "against the video decisions."]),
              ], cols=3,
              after="Goal: near-miss counts that match what really happened at the crossing.")

# 13 team
content_slide("THE TEAM", "Five people, every phase together", "Overview · Arman",
              "About 1 minute. Hand over to the individual parts, in this order: Arman, Hammad, Safeer, Leuke, Dang. "
              "15 minutes each.",
              lead="Everyone took part in each phase. Each of us led one part, and presents it next.",
              items=[
                  dict(h="Arman", p=["Analysis: code and logic"]),
                  dict(h="Hammad", p=["Analysis: testing and validation"]),
                  dict(h="Safeer", p=["Dashboard: building and review workflow"]),
                  dict(h="Leuke", p=["Tests, link to the dashboard, documents"]),
                  dict(h="Dang", p=["Dashboard: design and comparison views"]),
              ], cols=5)

# ---------- Arman ----------
divider(1, "Arman", "Analysis: the code and the logic behind it",
        "Arman, about 15 minutes for slides 14–16. Plan: 1 min intro, 6 min on what was built (next slide), 7 min on "
        "how the near-miss code works, 1 min hand-over to Hammad.")
content_slide("ARMAN · WHAT I BUILT", "From raw sensor files to answers", "Arman · Analysis: code and logic",
              "About 6 minutes. Walk through the four building blocks. Key design rule: everything sensor-specific "
              "lives in a settings file, so the same code runs on both sensors and on any new sensor with the same "
              "file format. Mention that the logic was worked out with the team, and that Hammad’s tests check each "
              "piece.",
              items=[
                  dict(h="Shared data loader", p=["Reads both sensors’ files into one simple table: one row per road "
                                                  "user per frame. Removes repeated frames and cuts the exact "
                                                  "10-minute window."]),
                  dict(h="Metric pipeline", p=["Data quality, detection, classification, tracking, position and "
                                               "robustness, computed the same way for both sensors."]),
                  dict(h="Comparison and scoring", p=["Joins both sensors’ results into a 56-row comparison table and "
                                                      "the weighted scorecard behind “no clear winner”."]),
                  dict(h="Near-miss detector", p=["Computes TTC and PET for every pedestrian or cyclist and vehicle "
                                                  "pair in the zone, and turns the hits into a list of events."]),
              ],
              after="Also: fixing the camera clocks (−54 s and −79 s behind the LiDAR), the video review and the "
                    "documentation, together with the team.")
s = new_slide()
y = head(s, "ARMAN · THE LOGIC", "How the near-miss code works")
y = cards(s, y, [
    dict(n="1", h="Load", p=["Read every frame in the time window."]),
    dict(n="2", h="Prepare", p=["Give each track one class; keep road users near the zone."]),
    dict(n="3", h="TTC", p=["Move both boxes forward in 0.05 s steps: when would they touch?"]),
    dict(n="4", h="PET", p=["Where two paths cross: how far apart in time did they pass?"]),
    dict(n="5", h="Combine", p=["Keep only events inside the zone; merge repeats into one event."]),
], 5, gap=24, pad=32)
cards(s, y + 48, [
    dict(h="One settings file per sensor", p=["Files, time window, coordinates and class names. A new sensor needs a "
                                              "new settings file, not new code."]),
    dict(h="Built for filters", p=["Every event already carries track length, speeds and box overlap, so filters can "
                                   "be switched on one at a time."]),
], 2)
footer(s, "Arman · Analysis: code and logic")
notes(s, "About 7 minutes. Go step by step through the five boxes. For TTC, use the picture of two boxes sliding "
         "forward in small time steps until they overlap. For PET, two lines crossing on a map and two times at the "
         "crossing point. End with the hand-over: “Now Hammad will show how we know this actually works.”")

# ---------- Hammad ----------
divider(2, "Hammad", "Analysis: testing and validation",
        "Hammad, about 15 minutes for slides 17–19. Plan: 1 min intro, 6 min on how the results were checked, 7 min "
        "on the synthetic test, 1 min hand-over to Safeer.")
content_slide("HAMMAD · WHAT I DID", "How we know the numbers are right", "Hammad · Testing and validation",
              "About 6 minutes. Explain why validation matters: the sensors give numbers, but the numbers can be "
              "wrong. Give one concrete example from the video review, for example the bus scene at 07:43. Then lead "
              "into the synthetic test on the next slide.",
              items=[
                  dict(h="Video review, scene by scene", p=["Compared the LiDAR boxes with the camera views to confirm "
                                                            "what the numbers showed: misses, broken tracks, "
                                                            "duplicates."]),
                  dict(h="NSE results checked on video", p=["Found and confirmed NSE-specific problems, such as "
                                                            "duplicate boxes and static objects detected as "
                                                            "pedestrians."]),
                  dict(h="Synthetic tests, with Leuke", p=["12 made-up scenes with known answers that prove the "
                                                           "near-miss detector finds what it should, and nothing "
                                                           "else."]),
                  dict(h="Dashboard testing", p=["Tested the review dashboard with real events, and helped plan the "
                                                 "metrics at the start of the project."]),
              ],
              after="Without ground truth, a person checking on video is the only way to confirm what the sensor "
                    "really saw.")
s = new_slide()
y = head(s, "HAMMAD · THE PROOF", "The synthetic test: 24 of 24 passed")
img_w, img_h = 784, 640
rect(s, M, y, img_w, img_h, WHITE, radius=16)
pic = s.shapes.add_picture(str(GALLERY), px(M + 8), px(y + 8), height=px(img_h - 16))
if pic.width > px(img_w - 16):  # keep the picture inside its frame
    ratio = px(img_w - 16) / pic.width
    pic.width, pic.height = px(img_w - 16), int(pic.height * ratio)
# Centre the picture in its frame
pic.left = px(M) + (px(img_w) - pic.width) // 2
xr = M + img_w + 64
textbox(s, xr, y, INNER - img_w - 64, img_h, [
    dict(runs=[("How it works: ", dict(bold=True)), ("each scene has an answer we know from simple physics. We write "
                                                     "it in the sensors’ real file format and run it through the "
                                                     "unchanged code.", {})], size=28, spacing=1.1),
    dict(runs=[("Two styles: ", dict(bold=True)), ("Ouster-style with dropped frames and “Unknown” labels; NSE-style "
                                                   "with its own coordinates.", {})], size=28, spacing=1.1, gap=24),
    dict(runs=[("Result: ", dict(bold=True)), ("every answer within 0.1 s; all 6 “must ignore” scenes stay silent.",
                                               {})], size=28, spacing=1.1, gap=24),
    dict(runs=[("Counter-check: ", dict(bold=True)), ("with stricter limits the test fails exactly where it should, "
                                                      "so it does not always pass.", {})], size=28, spacing=1.1,
         gap=24),
])
footer(s, "Hammad · Testing and validation")
notes(s, "About 7 minutes. Pick two panels to explain: S01 (car brakes 1 m before a pedestrian, TTC 0.50 s) and S08 "
         "(the same scene 3 m outside the zone, correctly ignored). Each panel shows the expected and detected answer "
         "in the green box. The test can be re-run at any time in about 5 seconds. Hand over to Safeer.")

# ---------- Safeer ----------
divider(3, "Safeer", "Dashboard: building the review tool",
        "Safeer, about 15 minutes for slides 20–22. Plan: 1 min intro, 6 min on what was built, 6 min on the review "
        "workflow (a live demo works well here), 2 min for questions and hand-over to Leuke.")
content_slide("SAFEER · WHAT I BUILT", "A review tool anyone can use", "Safeer · Building the dashboard",
              "About 6 minutes. Show what each part does and why: the goal was to make checking one event take about "
              "a minute. Also mention that Safeer worked on the NSE data and its documentation, and took part in "
              "planning, analysis and video review.",
              items=[
                  dict(h="One event list", p=["All events from both sensors in one table, with severity, road-user "
                                              "pair, TTC, PET and review status."]),
                  dict(h="Video at the right moment", p=["The overlay video starts at the worst moment of the chosen "
                                                         "event, so no searching through 10 minutes of footage."]),
                  dict(h="Review form", p=["Decision, reviewer name and notes. The form will not save without a "
                                           "decision and a name."]),
                  dict(h="Saved and exportable", p=["Decisions are kept in a small database; saving again corrects a "
                                                    "decision. One click exports all reviews as a table."]),
              ],
              after="Built with Streamlit, a Python tool for simple web apps. It reads the analysis results without "
                    "ever changing them.")
s = new_slide()
y = head(s, "SAFEER · THE WORKFLOW", "Reviewing one event in five steps")
y = cards(s, y, [
    dict(n="1", h="Filter", p=["For example, only events not yet reviewed."]),
    dict(n="2", h="Pick", p=["Choose an event from the list."]),
    dict(n="3", h="Watch", p=["The video starts at the event moment."]),
    dict(n="4", h="Decide", p=["Pick one of four decisions, add notes."]),
    dict(n="5", h="Save", p=["A green message confirms it."]),
], 5, gap=24, pad=32)
table(s, M, y + 48, INNER, [
    ["Decision", "Use it when"],
    ["Genuine near miss", "The video shows a real close call"],
    ["Not a genuine near miss", "No danger, or a road user that does not exist"],
    ["Not visible from camera", "The spot is hidden or out of view"],
    ["Insufficient evidence", "Visible, but you cannot decide"],
], [0.34, 0.66])
footer(s, "Safeer · Building the dashboard")
notes(s, "About 6 minutes. Ideally do this as a live demo: start the dashboard, filter to “Not reviewed”, pick one "
         "event, play the video and save a decision. Then hand over to Leuke.")

# ---------- Leuke ----------
divider(4, "Leuke", "Tests, the link between analysis and dashboard, and documents",
        "Leuke, about 15 minutes for slides 23–25. Plan: 1 min intro, 6 min on the work areas, 6 min on how analysis "
        "results reach the dashboard, 2 min for questions and hand-over to Dang.")
content_slide("LEUKE · WHAT I DID", "Connecting the pieces", "Leuke · Tests, link to the dashboard, documents",
              "About 6 minutes. Present the four areas. The common thread: making the work usable by others, whether "
              "that is the dashboard team, a new team member or the examiner.",
              items=[
                  dict(h="Tests", p=["Built and checked the synthetic test scenes with Hammad, so the near-miss "
                                     "detector is proven on data with known answers."]),
                  dict(h="Bridge to the dashboard", p=["Made sure the analysis outputs (event tables and video "
                                                       "timings) contain exactly what the dashboard needs."]),
                  dict(h="Documents", p=["Led the written material: the code guide, the dashboard user guide and the "
                                         "near-miss analysis report."]),
                  dict(h="Presentation", p=["Led the slides and summaries for the sensor comparison, and took part "
                                            "in the analysis and the video review."]),
              ],
              after="Good documents mean anyone can run the code, use the dashboard and understand the results without "
                    "us in the room.")
s = new_slide()
y = head(s, "LEUKE · THE BRIDGE", "From analysis results to the dashboard")
y = cards(s, y, [
    dict(n="1", h="The analysis writes a table", p=["One file per sensor, one row per event: events.csv. It is never "
                                                    "changed by the dashboard."]),
    dict(n="2", h="A shared language", p=["Event ID and sensor, severity, road-user pair, TTC and PET, and the worst "
                                          "moment in seconds from 07:34:00."]),
    dict(n="3", h="The dashboard reads it", p=["The columns become the table and filters; the worst-moment seconds "
                                               "tell the video where to start."]),
], 3, gap=24, pad=32)
cards(s, y + 48, [
    dict(h="Camera times included", p=["Each event also has the clock time of both cameras (−54 s and −79 s behind "
                                       "the LiDAR), to find it in the original footage."]),
    dict(h="Ready for filters", p=["Track length, speeds and box overlap are in the table too, so new filters show up "
                                   "in the dashboard without changes."]),
], 2)
footer(s, "Leuke · Tests, link to the dashboard, documents")
notes(s, "About 6 minutes. Explain that the analysis and the dashboard never talk directly: they share one table with "
         "agreed columns. That is why the analysis can be re-run and the dashboard simply shows the new results after "
         "a restart. Hand over to Dang.")

# ---------- Dang ----------
divider(5, "Dang", "Dashboard: design and comparison views",
        "Dang, about 15 minutes for slides 26–28. Plan: 1 min intro, 6 min on the design work, 6 min walking through "
        "the screen layout, 2 min for questions before the closing slide.")
content_slide("DANG · WHAT I DID", "Designing what the reviewer sees", "Dang · Dashboard design",
              "About 6 minutes. Explain the design choices: the most important numbers at the top, filters always "
              "visible on the left, and one event at a time in the verification part so the reviewer is not "
              "overwhelmed.",
              items=[
                  dict(h="Page layout", p=["Four parts from top to bottom: overview, event explorer, event "
                                           "verification and review records."]),
                  dict(h="Filters", p=["Sensor, event type, severity, road-user class and review status, so a "
                                       "reviewer can focus on one group at a time."]),
                  dict(h="Comparison view", p=["Events, near misses and interactions per sensor side by side, plus "
                                               "review progress."]),
                  dict(h="Comparison criteria", p=["Helped define what is compared between the sensors, and took part "
                                                   "in the analysis, the video review and the presentation."]),
              ],
              after="Design goal: a first-time user can review an event without reading a manual.")
s = new_slide()
y = head(s, "DANG · THE SCREEN", "The dashboard at a glance")
side_w = 440
panels = [
    dict(h="1 · Overview", p=["Total events, near misses, interactions and review progress, per sensor"]),
    dict(h="2 · Event explorer", p=["Table of all events that match the filters"]),
    dict(h="3 · Event verification", hot=True, p=["One event: its numbers, the video at the right moment and the "
                                                  "review form"]),
    dict(h="4 · Review records", p=["Every saved decision, with export to a table"]),
]
right_x, right_w = M + side_w + 24, INNER - side_w - 24
yy = y
# Panels of the dashboard on the right, the sidebar filters on the left
for pnl in panels:
    yy = cards(s, yy, [pnl], 1, pad=24, x0=right_x, width=right_w) + 16
cards(s, y, [dict(h="Sidebar: filters", p=["Sensor", "Event type", "Severity", "Road-user class", "Review status"],
                  fill=SIDEBAR)], 1, x0=M, width=side_w)
footer(s, "Dang · Dashboard design")
notes(s, "About 6 minutes. Walk through the screen from top to bottom. Part 3, event verification, is where the "
         "reviewer spends most of the time, which is why it holds the video and the form together. Close with a short "
         "summary and open the floor for questions.")

# 29 thanks
s = new_slide(NAVY)
rect(s, M, 540, 120, 8, ORANGE, radius=4)
textbox(s, M, 580, INNER, 150, [dict(t="Thank you. Questions?", size=120, bold=True, color=PAPER)])
textbox(s, M, 750, INNER, 60, [dict(t="The method is proven on clean data. Cleaner real data is our next step.",
                                    size=44, color=SOFT)])
textbox(s, M, 850, INNER, 44, [dict(t="Arman · Hammad · Safeer · Leuke · Dang", size=32, color=PAPER)])
PAGE[0] += 1
notes(s, "Whole team on stage for questions. Useful facts to have ready: 24 of 24 synthetic checks passed; Ouster 12 "
         "and NSE 11 near misses on the real data, about half with signs of sensor errors; sensor comparison: no "
         "clear winner (55:45 fixed weights, 50:50 equal).")

# Save the file
prs.save(OUT)
print(f"wrote {OUT.relative_to(ROOT)} ({len(prs.slides)} slides)")
