<div align="right">
  <b>English</b> | <a href="https://github.com/hithesis/wiseref/blob/main/README.zh-CN.md">简体中文</a>
</div>

# wiseref

[![CTAN](https://img.shields.io/ctan/v/wiseref)](https://ctan.org/pkg/wiseref)
[![CI](https://github.com/hithesis/wiseref/actions/workflows/ci.yml/badge.svg)](https://github.com/hithesis/wiseref/actions/workflows/ci.yml)
[![License: LPPL 1.3c+](https://img.shields.io/badge/license-LPPL%201.3c%2B-blue.svg)](https://www.latex-project.org/lppl/)

Version v1.2026b (2026-12-09)

`wiseref` attaches configurable type names to LaTeX cross-references and formats multi-label lists.
Mark targets with ordinary `\label` and cite them with `\wref` or `\wrefopts`, with no label-naming convention required.

Supports LaTeX 2023-06-01+ under LuaLaTeX, XeLaTeX, and pdfLaTeX, with twelve built-in language profiles (`en`, `zh`, `fr`, `de`, `es`, `pt`, `it`, `nl`, `ru`, `el`, `ja`, `ar`).
Read the full manuals online ([wiseref-en.pdf](https://hithesis.github.io/wiseref/wiseref-en.pdf), [wiseref-zh.pdf](https://hithesis.github.io/wiseref/wiseref-zh.pdf)), or start from the minimal examples ([wiseref-example-en.tex](wiseref-example-en.tex), [wiseref-example-zh.tex](wiseref-example-zh.tex)).

## Quick start

```latex
\usepackage{wiseref}
\usepackage{hyperref} % optional

See \wref{structure}, \wref<s>{structure}, or \wref<up>{structure}.
```

Compile at least twice so `.aux` metadata settles.

## Building

```sh
xetex wiseref.ins   # extract wiseref.sty (or luatex wiseref.ins)
make doc            # build wiseref-en.pdf and wiseref-zh.pdf
make check          # run regression suites
```

See [test/README.md](https://github.com/hithesis/wiseref/blob/main/test/README.md) for test suite usage.

## Changes

### v1.2026b (2026-12-09)

- Added `\wref` short flags (`<s/u/l/p>`) and `\wrefopts` for key-value calls and expandable conditional PDF bookmarks.
- Added macro-expanded label lists, BCP-47 locale fallback, and built-in support for `fancyvrb`, `algorithm2e`, and `endnotes`.
- Added counter-context domains for sorting and range compression, alongside `amsmath`, `mathtools`, heading, and bookmark fixes.
- Reduced load and citation overhead via lazy built-in profiles and caching.
- *Upgrade note:* `v1.2026a` `.aux` files work for ordinary references; recompile source documents to restore numeric sorting and range compression.

### v1.2026a (2026-10-10)

- Initial CTAN release.

## Maintenance and license

- **Maintainer:** Junhao Wu (<andrew.junhao.wu@gmail.com>)
- **CTAN:** <https://ctan.org/pkg/wiseref>
- **Repository:** <https://github.com/hithesis/wiseref>
- **License:** [LPPL 1.3c or later](LICENSE) (`maintained`)
