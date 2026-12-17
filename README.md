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
| `brackets` | OpenType maths font for brackets | `KpMath-Light.otf` |
| `accents` | OpenType maths font for accents | `KpMath-Light.otf` |
| `fontdir` | folder with the Minion Pro files | none |
| `textoperators` | take `+ − = < >` from Minion | `true` |
| `smallin` | small `∊` for `\in` | `true` |
| `scriptweight` | Minion Medium in sub/superscripts | `true` |
| `metrics` | italic spacing, `0/0/0/0` for off | `20/700/400/700` |
| `theorems` | load `amsthm` | `true` |
| `fallback` | use Cochineal if Minion is missing | `true` |

See [`millennium.tex`](millennium.tex) for an example.
