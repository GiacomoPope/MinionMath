#!/usr/bin/env python3
"""Build MinionProMath-Regular.otf and MinionProMath-Bold.otf, OpenType
maths fonts, from your own copy of Minion Pro.

The font is built on your machine from the Minion Pro files you have
installed; this script contains no Minion data, and the font it writes
is for your own use: do not distribute it.

What goes in (Regular; the Bold font is one step heavier throughout):
  * letters, digits and Greek     Minion Pro Regular and Italic; Medium and
                                  Medium Italic at script sizes; \\mathbf
                                  from Semibold and Semibold Italic
  * + - = < > and punctuation     Minion Pro Regular
  * brackets, radicals, accents,  KpMath Light (its strokes match
    braces, relations, arrows,    Minion's)
    primes, most symbols
  * big operators, integrals,     New Computer Modern Math
    the star
  * everything else               STIX Two Math, incl. size variants,
                                  \\mathcal, \\mathfrak
  * \\mathbb                       New Computer Modern Math
All are scaled so their x-heights match Minion's (\\mathbb: its cap
height). The MATH table starts from STIX Two's and is adjusted: rule
thicknesses equal Minion's minus stroke, the maths axis passes through
Minion's minus, and Minion's italic letters get italic corrections,
accent positions and script kerns.

Usage:  tools/build-mathfont.py [--minion-dir DIR] [--out-dir DIR]
                               [--weight Regular|Bold] [--install]
(or simply:  make mathfont)
"""

import argparse
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.misc.psCharStrings import T2CharString
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.scaleUpem import ScalerVisitor
from fontTools.ttLib.tables import otTables as ot

FAMILY = "Minion Pro Math"
VERSION = "0.2"

# The two fonts: Regular for normal maths, Bold for \boldmath (bold
# headings, theorem heads). Faces of Minion Pro by role:
#   up / it    upright and italic letters, digits, Greek, operators
#   bf / bfit  \mathbf and \mathbfit
#   script     faces for script sizes (ssty), by face of up / it
#   kp         KpMath weight for brackets, radicals, accents, relations,
#              arrows, braces and most symbols
#   cm         New Computer Modern weight for big operators and the star
# (as in minionmath.sty: bold maths uses Semibold letters, \mathbf Bold)
WEIGHTS = {
    "Regular": dict(up="Regular", it="It", bf="Semibold", bfit="SemiboldIt",
                    script={"Regular": "Medium", "It": "MediumIt"},
                    kp="KpMath-Light.otf", cm="NewCMMath-Book.otf",
                    weight_class=400),
    "Bold": dict(up="Semibold", it="SemiboldIt", bf="Bold", bfit="BoldIt",
                 script={}, kp="KpMath-Semibold.otf", cm="NewCMMath-Regular.otf",
                 weight_class=700),
}


def psname(weight):
    return "MinionProMath-" + weight

# Italic spacing, as in minionmath.sty's  metrics = left/keep/right/italic
ITALIC_LEFT, ITALIC_KEEP, ITALIC_RIGHT, ITALIC_ITALIC = 20, 0.7, 0.4, 0.7

# Script kerning (MATH table "cut-ins"), font units. Each letter gets one
# kern per corner (a staircase without steps): how far its subscript /
# superscript moves in (negative) or out. The value is measured from the
# outline: the rightmost ink in the band of heights the script occupies
# (SUB_BAND, SUP_BAND), plus a gap, relative to where TeX puts the script
# (the advance width; plus the italic correction for superscripts).
# Why no steps: LuaTeX reads a staircase at two heights and keeps the
# larger kern in current versions but kept the smaller in older ones
# (TeX Live 2024), so only a single value behaves alike everywhere.
# KERN_STRENGTH scales the measured value; 0.73 reproduces the kerning of
# minionmath.sty's scriptkern option, which was tuned by eye.
GAP_SUB, GAP_SUP = 50, 0
SUB_BAND, SUP_BAND = (-250, 280), (330, 3000)
KERN_STRENGTH = 0.73

# Accents over italic letters that reach far below and above the x-height
# (by more than ACCENT_TALL) sit over the ink of their top ACCENT_BAND.
ACCENT_TALL, ACCENT_BAND = 100, 150

# Multiple primes: each prime this fraction of a prime's width right of
# the one before it
PRIME_STEP = 0.62

# The star from New Computer Modern (lighter than STIX's); "does not
# divide" and "not parallel" stay STIX's (KpMath's and New Computer
# Modern's slashes are too short to read)
FROM_NEWCM = {0x22C6}
KEEP_STIX = {0x2224, 0x2226}

# Blackboard bold: letters, digits, and the letterlike-symbols block
BLACKBOARD = (list(range(0x1D538, 0x1D56C)) + list(range(0x1D7D8, 0x1D7E2))
              + [0x2102, 0x210D, 0x2115, 0x2119, 0x211A, 0x211D, 0x2124]
              + list(range(0x213C, 0x2140)) + list(range(0x2145, 0x214A)))

# Big operators and integrals (taken from New Computer Modern)
BIG_OPERATORS = ({0x220F, 0x2210, 0x2211} | set(range(0x222B, 0x2234))
                 | set(range(0x22C0, 0x22C4)) | set(range(0x2A00, 0x2A1D)))

FONT_DIRS = [
    Path.home() / "Library/Fonts",
    Path("/Library/Fonts"),
    Path.home() / ".fonts",
    Path.home() / ".local/share/fonts",
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
]


# ------------------------------------------------------------------ input
def find_minion(face, extra):
    names = [f"MinionPro-{face}.otf", f"MinionPro-{face}.ttf"]
    for d in ([Path(extra)] if extra else []) + FONT_DIRS:
        if not d.is_dir():
            continue
        for n in names:
            if (d / n).is_file():
                return d / n
        for n in names:  # one level of subfolders (Linux font trees)
            hits = list(d.glob(f"*/{n}"))
            if hits:
                return hits[0]
    sys.exit(f"MinionPro-{face} not found; pass --minion-dir")


def kpsewhich(name):
    try:
        out = subprocess.run(["kpsewhich", name], capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        out = ""
    if not out:
        sys.exit(f"{name} not found (is TeX Live installed?)")
    return Path(out)


def x_height(font):
    os2 = font["OS/2"]
    xh = getattr(os2, "sxHeight", 0)
    if xh:
        return xh
    gs = font.getGlyphSet()
    bp = BoundsPen(gs)
    gs[font.getBestCmap()[ord("x")]].draw(bp)
    return bp.bounds[3]


def cap_height(font):
    """Height of the capital H."""
    b = ink(font.getGlyphSet(), font.getBestCmap()[ord("H")])
    return b[3]


def single_subst(font, tag):
    """The single substitutions of GSUB feature `tag`, as a dict."""
    out = {}
    if "GSUB" not in font:
        return out
    g = font["GSUB"].table
    if not g.FeatureList:
        return out
    for fr in g.FeatureList.FeatureRecord:
        if fr.FeatureTag != tag:
            continue
        for li in fr.Feature.LookupListIndex:
            lk = g.LookupList.Lookup[li]
            for st in lk.SubTable:
                if lk.LookupType == 7:
                    st = st.ExtSubTable
                if getattr(st, "mapping", None):
                    out.update(st.mapping)
    return out


# ---------------------------------------------------------------- outlines
class Glyphs:
    """The glyphs of the new font: name -> (charstring, advance)."""

    def __init__(self):
        self.order = [".notdef"]
        self.cs = {}
        self.adv = {}
        self.lsb = {}
        pen = T2CharStringPen(500, None)
        self.cs[".notdef"] = pen.getCharString()
        self.adv[".notdef"] = 500
        self.lsb[".notdef"] = 0

    def add(self, name, glyph, advance, scale=1.0, dx=0, repeat=1, step=0):
        """Draw `glyph` (any fontTools glyph) scaled by `scale` and moved
        right by `dx`, as glyph `name` with the given advance width;
        `repeat` copies, each `step` further right."""
        pen = T2CharStringPen(advance, None)
        bp = BoundsPen(None)
        for i in range(repeat):
            t = (scale, 0, 0, scale, dx + i * step, 0)
            glyph.draw(TransformPen(pen, t))
            glyph.draw(TransformPen(bp, t))
        if name not in self.cs:
            self.order.append(name)
        self.cs[name] = pen.getCharString()
        self.adv[name] = advance
        self.lsb[name] = math.floor(bp.bounds[0]) if bp.bounds else 0
        return bp.bounds


class FlatPen(BasePen):
    """Collects a glyph outline as straight line pieces."""

    def __init__(self):
        super().__init__(None)
        self.lines, self.cur, self.start = [], (0, 0), (0, 0)

    def _moveTo(self, p):
        self.cur = self.start = p

    def _lineTo(self, p):
        self.lines.append((self.cur, p))
        self.cur = p

    def _curveToOne(self, p1, p2, p3):
        (x0, y0), prev = self.cur, self.cur
        for i in range(1, 13):
            t = i / 12
            u = 1 - t
            q = (u**3 * x0 + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                 u**3 * y0 + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1])
            self.lines.append((prev, q))
            prev = q
        self.cur = p3

    def _closePath(self):
        if self.cur != self.start:
            self.lines.append((self.cur, self.start))
        self.cur = self.start


def rightmost(lines, lo, hi):
    """Rightmost ink between heights lo and hi, or None."""
    best = None
    for (x1, y1), (x2, y2) in lines:
        if y1 > y2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        if y2 < lo or y1 > hi:
            continue
        if y2 == y1:
            m = max(x1, x2)
        else:
            ya, yb = max(y1, lo), min(y2, hi)
            m = max(x1 + (x2 - x1) * (ya - y1) / (y2 - y1),
                    x1 + (x2 - x1) * (yb - y1) / (y2 - y1))
        best = m if best is None else max(best, m)
    return best


def extent(lines, lo, hi):
    """Leftmost and rightmost ink between heights lo and hi, or None."""
    xs = []
    for (x1, y1), (x2, y2) in lines:
        if y1 > y2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        if y2 < lo or y1 > hi:
            continue
        if y2 == y1:
            xs += [x1, x2]
            continue
        for y in (max(y1, lo), min(y2, hi)):
            xs.append(x1 + (x2 - x1) * (y - y1) / (y2 - y1))
    return (min(xs), max(xs)) if xs else None


def single_kern(v):
    """A MathKern with one value at every height."""
    mk = ot.MathKern()
    mk.HeightCount = 0
    mk.CorrectionHeight = []
    mk.KernValue = [value(v)]
    return mk


def ink(glyphset, name):
    bp = BoundsPen(glyphset)
    glyphset[name].draw(bp)
    return bp.bounds


# ------------------------------------------------------------- MATH table
def coverage(glyphs, order_index):
    c = ot.Coverage()
    c.glyphs = sorted(glyphs, key=order_index.__getitem__)
    return c


def value(v):
    r = ot.MathValueRecord()
    r.Value = int(round(v))
    r.DeviceTable = None
    return r


def rename_construction(con, prefix):
    for rec in con.MathGlyphVariantRecord or []:
        rec.VariantGlyph = prefix + rec.VariantGlyph
    if con.GlyphAssembly:
        for part in con.GlyphAssembly.PartRecords:
            part.glyph = prefix + part.glyph
    return con


def construction_glyphs(con):
    out = [r.VariantGlyph for r in con.MathGlyphVariantRecord or []]
    if con.GlyphAssembly:
        out += [p.glyph for p in con.GlyphAssembly.PartRecords]
    return out


def constructions(mathtable, horizontal):
    mv = mathtable.MathVariants
    cov = mv.HorizGlyphCoverage if horizontal else mv.VertGlyphCoverage
    cons = mv.HorizGlyphConstruction if horizontal else mv.VertGlyphConstruction
    if not cov:
        return {}
    return dict(zip(cov.glyphs, cons))


def coverage_values(cov, records, attr):
    if not cov:
        return {}
    return {g: r.Value for g, r in zip(cov.glyphs, records)}


# -------------------------------------------------------------------- build
def build(args, weight):
    W = WEIGHTS[weight]
    UP, IT, BF, BFIT = W["up"], W["it"], W["bf"], W["bfit"]
    PSNAME = psname(weight)
    stix_path = kpsewhich("STIXTwoMath-Regular.otf")
    kp_path = kpsewhich(W["kp"])
    cm_path = kpsewhich(W["cm"])
    names = {UP, IT, BF, BFIT, *W["script"].values()}
    faces = {f: find_minion(f, args.minion_dir) for f in sorted(names)}
    print(f"{PSNAME}: Minion Pro", ", ".join(p.name for p in faces.values()))

    minion = {f: TTFont(p) for f, p in faces.items()}
    R = minion[UP]
    stix, kp, cm = TTFont(stix_path), TTFont(kp_path), TTFont(cm_path)

    mxh = x_height(R)
    s_stix = mxh / x_height(stix)
    s_kp = mxh / x_height(kp)
    s_cm = mxh / x_height(cm)
    radical = kp["MATH"].table.MathConstants.RadicalRuleThickness.Value * s_kp
    print(f"  x-height {mxh}; scales STIX {s_stix:.4f}, KpMath {s_kp:.4f}, NewCM {s_cm:.4f}")

    G = Glyphs()
    cmap = {}

    # 1. STIX Two Math, everything, scaled
    sgs = stix.getGlyphSet()
    for name in stix.getGlyphOrder():
        if name == ".notdef":
            continue
        G.add(name, sgs[name], int(round(stix["hmtx"][name][0] * s_stix)), s_stix)
    cmap.update(stix.getBestCmap())
    math_t = stix["MATH"].table
    ScalerVisitor(s_stix).visit(stix["MATH"])

    vert, horiz = constructions(math_t, False), constructions(math_t, True)
    gi = math_t.MathGlyphInfo
    accents = coverage_values(gi.MathTopAccentAttachment.TopAccentCoverage,
                              gi.MathTopAccentAttachment.TopAccentAttachment,
                              "TopAccentAttachment")
    italics = coverage_values(gi.MathItalicsCorrectionInfo.Coverage,
                              gi.MathItalicsCorrectionInfo.ItalicsCorrection,
                              "ItalicsCorrection")
    extended = set(gi.ExtendedShapeCoverage.glyphs) if gi.ExtendedShapeCoverage else set()
    script_alt = {}     # glyph -> its script-size alternates (ssty 1, 2)

    def take(font, scale, prefix, cps):
        """Copy the glyphs of `font` at codepoints `cps` (where it has them)
        under the name prefix + glyph name, with their size variants,
        assemblies, script-size alternates, italic corrections and accent
        positions, and map the codepoints to them."""
        ScalerVisitor(scale).visit(font["MATH"])
        fmath = font["MATH"].table
        fgi = fmath.MathGlyphInfo
        fcmap, fgs = font.getBestCmap(), font.getGlyphSet()
        fvert, fhoriz = constructions(fmath, False), constructions(fmath, True)
        facc = coverage_values(fgi.MathTopAccentAttachment.TopAccentCoverage,
                               fgi.MathTopAccentAttachment.TopAccentAttachment,
                               "TopAccentAttachment")
        fital = coverage_values(fgi.MathItalicsCorrectionInfo.Coverage,
                                fgi.MathItalicsCorrectionInfo.ItalicsCorrection,
                                "ItalicsCorrection")
        fext = set(fgi.ExtendedShapeCoverage.glyphs) if fgi.ExtendedShapeCoverage else set()
        fssty = alternates(font, "ssty")

        def copy(name):
            new = prefix + name
            if new not in G.cs:
                G.add(new, fgs[name], int(round(font["hmtx"][name][0] * scale)), scale)
                if name in facc:
                    accents[new] = facc[name]
                if name in fital:
                    italics[new] = fital[name]
                if name in fext:
                    extended.add(new)
            return new

        n = 0
        for cp in cps:
            name = fcmap.get(cp)
            if not name:
                continue
            cmap[cp] = copy(name)
            n += 1
            if name in fssty:
                alts = fssty[name]
                script_alt[prefix + name] = [copy(alts[0]), copy(alts[-1])]
            for table, target in ((fvert, vert), (fhoriz, horiz)):
                if name in table and prefix + name not in target:
                    for g in construction_glyphs(table[name]):
                        copy(g)
                    target[prefix + name] = rename_construction(table[name], prefix)
        return n

    # 2. KpMath (Light; Semibold for bold): brackets, radicals, accents,
    #    braces, relations, arrows and symbols: its strokes match Minion's.
    kp_cps = ([0x28, 0x29, 0x5B, 0x5D, 0x7B, 0x7D, 0x7C, 0x2F, 0x5C, 0x2016,
               0x27E8, 0x27E9, 0x27E6, 0x27E7, 0x27EE, 0x27EF, 0x23B0, 0x23B1]
              + list(range(0x2308, 0x230C)) + list(range(0x221A, 0x221D))
              # accents, over/under braces, brackets and parentheses
              + list(range(0x300, 0x30D)) + [0x311, 0x332]
              + list(range(0x20D0, 0x20DD)) + [0x20E1, 0x20E7, 0x20E9]
              + list(range(0x23B4, 0x23B6)) + list(range(0x23DC, 0x23E2))
              # arrows
              + list(range(0x2190, 0x2200)) + list(range(0x27F0, 0x2800))
              + list(range(0x2900, 0x2980))
              # relations, binary operators and symbols (not the big
              # operators, nor those Minion supplies: it overrides below)
              + [c for c in range(0x2200, 0x2300)
                 if c not in BIG_OPERATORS | FROM_NEWCM | KEEP_STIX]
              + list(range(0x2032, 0x2038)) + [0x2057, 0x2135, 0x2136,
                 0x2137, 0x2138, 0x210F, 0x2113, 0x2118, 0x2127, 0x2132,
                 0xB7, 0x2A7D, 0x2A7E, 0x2A85, 0x2A86, 0x2A87, 0x2A88,
                 0x2A89, 0x2A8A, 0x2AAF, 0x2AB0, 0x2AC5, 0x2AC6, 0x27C2,
                 0x29F5])
    nkp = take(kp, s_kp, "kp.", kp_cps)
    # KpMath has single primes only: set double, triple and quadruple
    # primes (and reversed ones) from them, at every script size
    kgs, kcmap, kssty = kp.getGlyphSet(), kp.getBestCmap(), alternates(kp, "ssty")
    for single, multiples in ((0x2032, {0x2033: 2, 0x2034: 3, 0x2057: 4}),
                              (0x2035, {0x2036: 2, 0x2037: 3})):
        base = kcmap.get(single)
        if not base:
            continue
        forms = [base] + kssty.get(base, [])
        for cp, n in multiples.items():
            names = []
            for g in forms:
                b = ink(kgs, g)
                step = (b[2] - b[0]) * PRIME_STEP * s_kp
                new = f"kp.{g}.x{n}"
                if new not in G.cs:
                    G.add(new, kgs[g], int(round(kp["hmtx"][g][0] * s_kp + (n - 1) * step)),
                          s_kp, repeat=n, step=step)
                names.append(new)
            cmap[cp] = names[0]
            if len(names) > 1:
                script_alt[names[0]] = [names[1], names[-1]]

    # 3. New Computer Modern: big operators, integrals (slanted, like Minion
    #    Math's), and its light star
    ncm = take(cm, s_cm, "cm.", sorted(BIG_OPERATORS | FROM_NEWCM))
    # 3b. New Computer Modern's blackboard bold, scaled to Minion's cap
    #     height rather than its x-height (it would otherwise stand taller
    #     than Minion's capitals and STIX's \mathcal)
    cm_bb = TTFont(cm_path)
    s_bb = cap_height(R) / cap_height(cm_bb)
    nbb = take(cm_bb, s_bb, "bb.", BLACKBOARD)
    print(f"  from KpMath {nkp} characters, from NewCM {ncm} + {nbb} blackboard bold"
          f" (scale {s_bb:.4f})")

    # 4. Minion Pro letters, digits, Greek, operators
    lnum = {f: single_subst(minion[f], "lnum") for f in minion}

    def minion_glyph(face, cp):
        fcmap = minion[face].getBestCmap()
        g = fcmap.get(cp)
        if g and 0x30 <= cp <= 0x39:
            g = lnum[face].get(g, g)
        return g

    def greek_block(start):
        caps = [c for c in range(0x391, 0x3AA)]
        caps[0x3A2 - 0x391] = 0x3F4          # capital theta symbol
        low = list(range(0x3B1, 0x3CA))
        tail = [0x2202, 0x3F5, 0x3D1, 0x3F0, 0x3D5, 0x3F1, 0x3D6]
        return dict(zip(range(start, start + 58), caps + [0x2207] + low + tail))

    targets = {}   # target codepoint -> (face, source codepoint)
    for c in range(26):
        targets[ord("A") + c] = (UP, ord("A") + c)
        targets[ord("a") + c] = (UP, ord("a") + c)
        targets[0x1D434 + c] = (IT, ord("A") + c)
        targets[0x1D44E + c] = (IT, ord("a") + c)
        targets[0x1D400 + c] = (BF, ord("A") + c)
        targets[0x1D41A + c] = (BF, ord("a") + c)
        targets[0x1D468 + c] = (BFIT, ord("A") + c)
        targets[0x1D482 + c] = (BFIT, ord("a") + c)
    del targets[0x1D455]                       # reserved: italic h is U+210E
    targets[0x210E] = (IT, ord("h"))
    for c in range(10):
        targets[0x30 + c] = (UP, 0x30 + c)
        targets[0x1D7CE + c] = (BF, 0x30 + c)
    for cp in list(range(0x391, 0x3AA)) + list(range(0x3B1, 0x3CA)) + [0x3D1, 0x3D5, 0x3D6, 0x3F0, 0x3F1, 0x3F5]:
        targets[cp] = (UP, cp)
    for start, face in ((0x1D6E2, IT), (0x1D6A8, BF), (0x1D71C, BFIT)):
        for t, src in greek_block(start).items():
            targets[t] = (face, src)
    targets[0x1D6A4] = (IT, 0x131)           # dotless i
    targets[0x1D6A5] = (IT, 0x237)           # dotless j
    for cp in (0x2B, 0x3C, 0x3D, 0x3E, 0xB1, 0xD7, 0xF7, 0x2212, 0x2260,
               0x2264, 0x2265, 0x221E, 0xAC, 0x2248,
               0x2C, 0x2E, 0x3A, 0x3B, 0x21, 0x3F):
        targets[cp] = (UP, cp)

    tan = {f: math.tan(math.radians(abs(minion[f]["post"].italicAngle))) for f in minion}
    kerninfo = {}       # glyph -> (top right, bottom right) MathKern
    done = {}
    letters = set(range(0x41, 0x5B)) | set(range(0x61, 0x7B)) | set(range(0x370, 0x400)) | {0x131, 0x237, 0x2202, 0x2207}

    def add_minion(face, gname, src):
        """Copy Minion glyph `gname` of `face` with maths metrics; returns
        its name in the new font."""
        key = (face, gname)
        if key in done:
            return done[key]
        fnt = minion[face]
        gs = fnt.getGlyphSet()
        adv = fnt["hmtx"][gname][0]
        b = ink(gs, gname)
        new = f"mn.{face}.{gname}"
        italic_face = tan[face] > 0
        shift = extra = 0
        ic = 0
        if italic_face and b:
            lsb, rov = b[0], b[2] - adv
            if lsb < ITALIC_LEFT:
                shift = int((ITALIC_LEFT - lsb) * ITALIC_KEEP)
            if rov > 0:
                extra = int(rov * ITALIC_RIGHT)
                if rov > extra:
                    ic = int((rov - extra) * ITALIC_ITALIC)
        width = adv + shift + extra
        G.add(new, gs[gname], width, 1.0, shift)
        fp = None
        if b:
            fp = FlatPen()
            gs[gname].draw(TransformPen(fp, (1, 0, 0, 1, shift, 0)))
            if italic_face:
                # over the middle of the letter, following the slant
                acc = width / 2 + tan[face] * (b[3] - mxh / 2) + shift / 2
                # letters tall at both ends (f, beta, zeta, xi) lean far
                # right at the top: centre the accent on the top's ink
                if b[1] < -ACCENT_TALL and b[3] > mxh + ACCENT_TALL:
                    top = extent(fp.lines, b[3] - ACCENT_BAND, b[3])
                    if top and (top[0] + top[1]) / 2 > acc:
                        acc = (top[0] + top[1]) / 2
                accents[new] = acc
            else:
                accents[new] = (b[0] + b[2]) / 2
        if ic:
            italics[new] = ic
        if fp and src in letters:               # script kerning
            rs = rightmost(fp.lines, *SUB_BAND)
            rp = rightmost(fp.lines, *SUP_BAND)
            tr = rp is not None and single_kern(KERN_STRENGTH * (rp + GAP_SUP - width - ic))
            br = rs is not None and single_kern(KERN_STRENGTH * (rs + GAP_SUB - width))
            kerninfo[new] = (tr or None, br or None)
        done[key] = new
        return new

    for target, (face, src) in sorted(targets.items()):
        gname = minion_glyph(face, src)
        if not gname:
            continue                            # Minion lacks it: keep STIX's
        cmap[target] = new = add_minion(face, gname, src)
        # Script sizes: Minion Medium, a touch heavier, imitating an optical
        # "caption" cut (as minionmath.sty's scriptweight option does)
        mface = W["script"].get(face)
        mname = mface and minion_glyph(mface, src)
        if mname:
            script_alt[new] = [add_minion(mface, mname, src)] * 2

    # 5. MATH constants
    mc = math_t.MathConstants
    rgs = R.getGlyphSet()
    mb = ink(rgs, R.getBestCmap()[0x2212])
    stroke = mb[3] - mb[1]
    axis = (mb[3] + mb[1]) / 2
    for f in ("FractionRuleThickness", "OverbarRuleThickness", "UnderbarRuleThickness"):
        setattr(mc, f, value(stroke))
    mc.RadicalRuleThickness = value(radical)
    mc.AxisHeight = value(axis)
    print(f"  rules {stroke}, radical rule {radical}, axis {axis}")

    # Unencoded glyphs (size variants, extensible pieces, script-size
    # forms) are named after the character they belong to (uni2192.kp3),
    # which is how PDF viewers recover the text when it is copied.
    owner = {}
    for cp, g in sorted(cmap.items()):
        owner.setdefault(g, cp)
    changed = True
    while changed:
        changed = False
        links = [(b, a) for b, alts in script_alt.items() for a in alts]
        links += [(b, g) for table in (vert, horiz) for b, con in table.items()
                  for g in construction_glyphs(con)]
        for base, g in links:
            if g not in owner and base in owner:
                owner[g] = owner[base]
                changed = True
    rename, count = {}, {}
    for g in G.order:
        if "." in g and g.split(".")[0] in ("kp", "cm", "bb", "mn") and g in owner \
                and g not in set(cmap.values()):
            cp = owner[g]
            stem = f"uni{cp:04X}" if cp <= 0xFFFF else f"u{cp:05X}"
            tag = g.split(".")[0]
            count[stem, tag] = count.get((stem, tag), 0) + 1
            rename[g] = f"{stem}.{tag}{count[stem, tag]}"
    if rename:
        r = lambda g: rename.get(g, g)
        G.order = [r(g) for g in G.order]
        for d in (G.cs, G.adv, G.lsb, accents, italics, kerninfo):
            for old in [k for k in d if k in rename]:
                d[rename[old]] = d.pop(old)
        extended = {r(g) for g in extended}
        script_alt = {r(b): [r(a) for a in alts] for b, alts in script_alt.items()}
        for table in (vert, horiz):
            for old in [k for k in table if k in rename]:
                table[rename[old]] = table.pop(old)
            for con in table.values():
                for rec in con.MathGlyphVariantRecord or []:
                    rec.VariantGlyph = r(rec.VariantGlyph)
                if con.GlyphAssembly:
                    for part in con.GlyphAssembly.PartRecords:
                        part.glyph = r(part.glyph)

    # ------------------------------------------------ assemble the font
    order = G.order
    index = {g: i for i, g in enumerate(order)}
    fb = FontBuilder(1000, isTTF=False)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    for g in order:  # charstrings drawn without a private dict
        G.cs[g].private = None
    fb.setupCFF(PSNAME, {"FullName": FAMILY, "FamilyName": FAMILY,
                         "Weight": weight, "version": VERSION}, G.cs, {})
    fb.setupHorizontalMetrics({g: (G.adv[g], G.lsb[g]) for g in order})
    hh = R["hhea"]
    fb.setupHorizontalHeader(ascent=hh.ascent, descent=hh.descent)
    fb.setupNameTable({
        "familyName": FAMILY, "styleName": weight,
        "uniqueFontIdentifier": f"{PSNAME};{VERSION};local",
        "fullName": f"{FAMILY} {weight}", "psName": PSNAME, "version": f"Version {VERSION}",
        "description": "Built locally from Minion Pro, STIX Two Math, KpMath "
                       "and New Computer Modern Math by minionmath's "
                       "build-mathfont.py. For personal use only; do not "
                       "distribute.",
    })
    ros = R["OS/2"]
    fb.setupOS2(sTypoAscender=ros.sTypoAscender, sTypoDescender=ros.sTypoDescender,
                sTypoLineGap=ros.sTypoLineGap, usWinAscent=ros.usWinAscent,
                usWinDescent=ros.usWinDescent, sxHeight=mxh,
                sCapHeight=getattr(ros, "sCapHeight", 650),
                usWeightClass=W["weight_class"],
                fsSelection=0x20 if weight == "Bold" else 0x40,
                fsType=ros.fsType)  # Minion's own embedding permissions
    if weight == "Bold":
        fb.font["head"].macStyle = 1
    fb.setupPost(keepGlyphNames=False)

    # MATH: STIX's, with the dictionaries above written back
    keep = set(order)
    gi.MathItalicsCorrectionInfo.Coverage = coverage([g for g in italics if g in keep], index)
    gi.MathItalicsCorrectionInfo.ItalicsCorrection = [
        value(italics[g]) for g in gi.MathItalicsCorrectionInfo.Coverage.glyphs]
    gi.MathItalicsCorrectionInfo.ItalicsCorrectionCount = len(gi.MathItalicsCorrectionInfo.ItalicsCorrection)
    ta = gi.MathTopAccentAttachment
    ta.TopAccentCoverage = coverage([g for g in accents if g in keep], index)
    ta.TopAccentAttachment = [value(accents[g]) for g in ta.TopAccentCoverage.glyphs]
    ta.TopAccentAttachmentCount = len(ta.TopAccentAttachment)
    gi.ExtendedShapeCoverage = coverage([g for g in extended if g in keep], index)
    ki = gi.MathKernInfo
    allkerns = {}
    if ki:
        for g, rec in zip(ki.MathKernCoverage.glyphs, ki.MathKernInfoRecords):
            allkerns[g] = rec
    for g, (tr, br) in kerninfo.items():
        rec = ot.MathKernInfoRecord()
        rec.TopRightMathKern, rec.BottomRightMathKern = tr, br
        rec.TopLeftMathKern = rec.BottomLeftMathKern = None
        allkerns[g] = rec
    if ki is None:
        ki = gi.MathKernInfo = ot.MathKernInfo()
    ki.MathKernCoverage = coverage([g for g in allkerns if g in keep], index)
    ki.MathKernInfoRecords = [allkerns[g] for g in ki.MathKernCoverage.glyphs]
    ki.MathKernCount = len(ki.MathKernInfoRecords)
    mv = math_t.MathVariants
    for horizontal, table in ((False, vert), (True, horiz)):
        cov = coverage(list(table), index)
        cons = [table[g] for g in cov.glyphs]
        if horizontal:
            mv.HorizGlyphCoverage, mv.HorizGlyphConstruction = cov, cons
            mv.HorizGlyphCount = len(cons)
        else:
            mv.VertGlyphCoverage, mv.VertGlyphConstruction = cov, cons
            mv.VertGlyphCount = len(cons)
    font = fb.font
    font["MATH"] = stix["MATH"]
    # STIX's GSUB (script-size and stylistic variants of its own glyphs) and
    # GDEF (glyph classes) refer to glyphs by name, all of which we kept.
    font["GSUB"] = stix["GSUB"]
    add_script_alternates(font["GSUB"].table, script_alt)
    font["GDEF"] = stix["GDEF"]
    font["GDEF"].table.MarkGlyphSetsDef = None
    return font


def alternates(font, tag):
    """Glyph -> list of alternates, from the alternate (or single)
    substitutions of GSUB feature `tag`."""
    out = {}
    if "GSUB" not in font:
        return out
    g = font["GSUB"].table
    for fr in g.FeatureList.FeatureRecord:
        if fr.FeatureTag != tag:
            continue
        for li in fr.Feature.LookupListIndex:
            for st in g.LookupList.Lookup[li].SubTable:
                if hasattr(st, "ExtSubTable"):
                    st = st.ExtSubTable
                if hasattr(st, "alternates"):
                    for k, v in st.alternates.items():
                        out.setdefault(k, list(v))
                elif hasattr(st, "mapping"):
                    for k, v in st.mapping.items():
                        out.setdefault(k, [v])
    return out


def add_script_alternates(gsub, alternates):
    """Add glyph -> alternate to the ssty lookup (alternates for ssty=1 and
    ssty=2)."""
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag != "ssty":
            continue
        for li in fr.Feature.LookupListIndex:
            lookup = gsub.LookupList.Lookup[li]
            if lookup.LookupType != 3:
                continue
            st = lookup.SubTable[0]
            for g, alts in alternates.items():
                st.alternates[g] = list(alts)
            return
    raise SystemExit("the symbol font has no ssty alternate lookup")


def install_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library/Fonts"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts"
    return Path.home() / ".local/share/fonts"


def clear_luaotfload_cache(stem):
    """luaotfload keeps a processed copy of each font, keyed by file name,
    and may not notice that the font was rebuilt: remove ours."""
    try:
        dirs = subprocess.run(["kpsewhich", "-var-value", "TEXMFCACHE"],
                              capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        return
    for d in filter(None, dirs.replace(";", ":").split(":")):
        for f in Path(d).glob(f"luatex-cache/generic/fonts/*/{stem.lower()}*.lu[ac]"):
            try:
                f.unlink()
                print(f"removed stale cache {f}")
            except OSError as e:
                print(f"could not remove {f}: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--minion-dir", help="folder with MinionPro-*.otf/ttf")
    ap.add_argument("--out-dir", default="build", help="output folder")
    ap.add_argument("--weight", choices=sorted(WEIGHTS), action="append",
                    help="build only this weight (default: all)")
    ap.add_argument("--install", action="store_true",
                    help="copy the fonts into your personal fonts folder")
    args = ap.parse_args()
    for weight in args.weight or WEIGHTS:
        font = build(args, weight)
        name = psname(weight) + ".otf"
        out = Path(args.out_dir) / name
        out.parent.mkdir(parents=True, exist_ok=True)
        font.save(out)
        print(f"  wrote {out} ({out.stat().st_size // 1024} KiB, {len(font.getGlyphOrder())} glyphs)")
        if args.install:
            d = install_dir()
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out, d / name)
            print(f"  installed {d / name}")
            clear_luaotfload_cache(psname(weight))


if __name__ == "__main__":
    main()
