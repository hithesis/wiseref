-- Copyright (C) 2026 Junhao Wu. LPPL 1.3c or later; see LICENSE.
-- l3build config for unpack/doc/install/ctan. Use `make check` for test suites.
module = "wiseref"

-- In a development checkout, stage only the CTAN payload so local build
-- outputs and tests never enter archives; in an unpacked CTAN release
-- (where test/ is absent), read directly from the package root.
local release_script = io.open("test/release.py", "r")
if release_script then
  release_script:close()
  local errorlevel = os.execute("python3 test/release.py --stage build/release-source")
  assert(errorlevel == 0, "Failed to stage release sources")
  sourcefiledir = "build/release-source"
  docfiledir = sourcefiledir
  textfiledir = sourcefiledir
end

sourcefiles = {"wiseref.dtx", "wiseref.ins", "build.lua"}
installfiles = {"wiseref.sty"}
unpackfiles = {"wiseref.ins"}
unpackexe = "xetex"
unpackopts = "-interaction=nonstopmode -halt-on-error"

typesetfiles = {"wiseref-en.tex", "wiseref-zh.tex"}
typesetsourcefiles = typesetfiles
typesetexe = "lualatex"
typesetopts = "-interaction=nonstopmode -halt-on-error -no-shell-escape"
typesetruns = 3
typesetwarnings = true
demofiles = {"wiseref-example-en.tex", "wiseref-example-zh.tex"}

-- Package only user-facing documentation and license files (not test/ or Makefile).
textfiles = {"README.md", "LICENSE"}
ctanreadme = "README.md"
excludefiles = {"*~", "config-*.lua"}
binaryfiles = {"*.pdf", "*.zip"}
packtdszip = false

local file = assert(io.open("wiseref.dtx", "r"))
local source = file:read("*a")
file:close()
local date, version = source:match("\\ProvidesExplPackage{wiseref}{([^}]+)}{([^}]+)}")
assert(date and version, "Missing wiseref package version")

uploadconfig = {
  pkg = "wiseref",
  author = "Junhao Wu",
  uploader = "Junhao Wu",
  email = "andrew.junhao.wu@gmail.com",
  summary = "Cross-references with configurable type names, affixes, and number formats",
  license = "lppl1.3c",
  version = "v" .. version .. " " .. date:gsub("/", "-"),
  ctanPath = "/macros/latex/contrib/wiseref",
  home = "https://github.com/hithesis/wiseref",
  repository = "https://github.com/hithesis/wiseref",
  bugtracker = "https://github.com/hithesis/wiseref/issues",
  description = [[
    wiseref formats cross-references to one or more labels using type metadata
    recorded alongside standard \label entries, with per-type affixes, number
    formats, twelve built-in language profiles, optional sorting and range
    compression, and selectable hyperlink scope. Supports pdfLaTeX, XeLaTeX,
    and LuaLaTeX.
  ]],
  announcement = [[
    Update v1.2026b adds \wref short flags (<s/u/l/p>) with locale-aware text
    casing, the key-value \wrefopts command for expandable conditional PDF
    bookmark wrappers, macro-expanded label lists with braced literal commas,
    BCP-47 fallback for custom-named babel locales, and built-in type and link
    support for fancyvrb, algorithm2e, and endnotes. Sorting and range
    compression now use counter-context domains to prevent false merges across
    resets, independent counters, external documents, or \includeonly builds,
    alongside fixes for amsmath deferred labels, mathtools showonlyrefs,
    unnumbered headings, and bookmark suffix handling, as well as lazy built-in
    profile loading and single-label caching optimizations. Existing .aux files
    from v1.2026a work for ordinary references; recompile source and external
    documents to restore numeric sorting and range compression.
  ]],
  update = true,
}
