# minionmath

Minion Pro for text and mathematics in LaTeX:

```latex
\usepackage{minionmath}   % compile with LuaLaTeX
```

![Example](example.png)

## Prerequisites

- **Minion Pro**, installed as an ordinary system font. Without it, the
  package falls back to Cochineal but still compiles.
- **LuaLaTeX** from TeX Live 2022 or later.

## Install

```sh
make install
```

This links `minionmath.sty` into your personal TeX tree. Alternatively,
copy `minionmath.sty` next to your `.tex` file, which also works on Overleaf.

## Options

```latex
\usepackage[figures=oldstyle, bold=bold]{minionmath}
```

| Option | Values | Default |
|---|---|---|
| `figures` | `lining`, `oldstyle` (text only) | `lining` |
| `bold` | `semibold`, `bold` | `semibold` |
| `symbols` | OpenType maths font for operators, arrows, `\mathbb` | `STIX Two Math` |
| `brackets` | OpenType maths font for brackets and radicals | `KpMath-Light.otf` |
| `accents` | OpenType maths font for accents | `KpMath-Light.otf` |
| `fontdir` | folder with the Minion Pro files | none |
| `textoperators` | take `+ − = < >` from Minion | `true` |
| `smallin` | small `∊` for `\in` | `true` |
| `scriptweight` | Minion Medium in sub/superscripts | `true` |
| `metrics` | italic spacing, `0/0/0/0` for off | `20/700/400/700` |
| `scriptkern` | kern sub- and superscripts from the glyph outlines | `true` |
| `theorems` | load `amsthm` | `true` |
| `mathfont` | `local`: use your own built maths font (below) | `default` |
| `fallback` | use Cochineal if Minion is missing | `true` |

Fine-tune the script kerning of a letter, in thousandths of an em
(negative moves the script in):

```latex
\minionscriptkern{V}{-20}{0}   % V_1 tucks in a little further
```

## Examples

See [`examples/millennium.tex`](examples/millennium.tex) for an example,
and [`examples/specimen.tex`](examples/specimen.tex) for every feature.
Build the PDFs with `make specimen`.

## MinionProMath

If your Minion Pro licence permits it, `make mathfont-install` builds
MinionProMath, an OpenType maths font made from your own copy of Minion Pro,
and `\usepackage[mathfont=local]{minionmath}` uses it (without it, the
default set-up is used).

The default set-up, assembled by LuaLaTeX at run time:

![The default maths set-up](compare-default.png)

The built MinionProMath:

![MinionProMath](compare-local.png)
