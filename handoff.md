# zTikz: handoff

This file brings a new machine, a new Claude session or another coding agent up to speed on zTikz: what it is, how to run it, how the code is laid out, and what could be improved next.

Snapshot: 2026-12-16, branch `main`, version `1.0.1`. Releases with a Windows setup file are on GitHub.

---

## 1. What zTikz is

zTikz is a WYSIWYG TikZ editor written in Python with PyQt6 and inspired by TikzEdt. The user types TikZ code and a background `pdflatex` run compiles it. PyMuPDF rasterizes the PDF, and an editable overlay is drawn on top of the preview. Moving shapes on that overlay changes the matching numbers in the code, and only those. An ANTLR4 grammar parses the code and keeps the character position of every coordinate.

## 2. Ground rules for any agent working here

- **It must be cross-platform.** Windows, Linux and macOS are all required targets. OS-specific code goes behind a `sys.platform` check with fallbacks for the others. `zTikz/utils/latex.py` and `zTikz/utils/paths.py` show the expected style.
- **Never damage the user's code.** Canvas edits may only change what the user moved. Text goes into the editors through `_replace_editor_text`, not `setPlainText`, so that undo survives. `tests/test_code_rewriting.py` guards this.
- **Never write inside the package folder.** User data goes in `paths.user_data_dir()` (override: `ZTIKZ_DATA_DIR`), compile output in a per-session temp folder (`ztikz-…`).
- **Reach resources through `paths.resources_dir()`**, never through `'..'`. A path like `ui/../resources` fails in a packaged app on Linux and macOS.
- **Wrap user-visible text in `tr()`** and add the Spanish version to `zTikz/utils/translations.py`. A test fails if it is missing.
- **Match the surrounding code**: snake_case class names (`main_window`, `drawing_canvas`, `tikz_parser`), same comment density.
- **Run the full suite before committing.**
- The generated files in `zTikz/antlr/*.py` are not edited by hand. Edit the `.g4` grammars and regenerate (see section 4).

## 3. Setup and running

Requirements: Python 3.10+, and a TeX distribution whose `pdflatex` has `tikz`, `pgfplots`, `circuitikz` and `preview`.

```bash
pip install -e .
```

```bash
ztikz
```

```bash
python -m unittest discover -s tests -v
```

- The tests run headless (Qt's `offscreen` platform) with their own temporary data folder and settings (`tests/qt_support.py`).
- **The original Windows machine only:** activate conda base first (`C:\Users\<user>\miniconda3\Scripts\activate && conda activate base`). A bare `python` is a different install, and without activation PyInstaller silently leaves out conda's DLLs.
- **Windows setup file:** `installer/build.ps1` runs the tests, PyInstaller, a smoke test and Inno Setup 7. See the README for this and for publishing a release.

Last known results: Windows 11 with Python 3.13, all tests pass (about 6 minutes, mostly real pdflatex runs). Ubuntu 24.04 with Python 3.12, all pass, but the LaTeX tests are skipped because TeX was not installed there. **Never run on macOS.**

## 4. Code map

| Path | Role |
|---|---|
| `zTikz/__init__.py` | `__version__`, the only place the version is written. |
| `zTikz/main.py` | `main_window`: builds the widgets, saves and restores the layout, `retranslateUi`. Functions from `functions.py` and `zoom.py` are **bound onto the class as attributes** (near the end of the class). `main()` also opens a file given on the command line, installs the error hook and registers with Windows. |
| `zTikz/utils/functions.py` | File reading and safe writing (`write_text_file`), export, tool switching, and the **async compile pipeline**: QProcess, optional precompiled `.fmt` of the static preamble, supersede and cancel, per-job `build<N>.*` files published to `temp.*`. `update_tikz_code` brings canvas edits into the editor. |
| `zTikz/parser/parser.py` | `tikz_parser`: runs ANTLR, converts to canvas shapes (`CanvasShapeList`, a list that remembers its intervals and original points), `update_code` (moved, deleted and drawn shapes to code) and the overlay model. |
| `zTikz/parser/tikz_visitor.py` | Walks the ANTLR tree. Emits shape dicts and a `CoordToken` per coordinate: its values as written, polar or relative, and what it is relative to. |
| `zTikz/antlr/*.g4` | Grammar (split lexer and parser). Regenerate with `antlr4 -Dlanguage=Python3 -visitor TikzLexer.g4 TikzParser.g4` using ANTLR **4.13.2**, which must match the runtime pinned in `pyproject.toml`. |
| `zTikz/ui/canvas.py` | `drawing_canvas`: drawing tools, selection, dragging, snapping, grids and painting. |
| `zTikz/ui/menu.py` | Menu bar, find and replace, Settings, About, opening the PDF externally. |
| `zTikz/ui/editor.py`, `highlighter.py`, `zoom.py`, `controls.py` | Code editor with line numbers, syntax highlighting, zoom, toolbar. |
| `zTikz/utils/updates.py` | Asks the GitHub API for the latest release. Uses the OS's own TLS on Windows and macOS: mixing Qt's OpenSSL with Python's crashes the process. |
| `zTikz/utils/latex.py`, `paths.py` | Finding pdflatex; data, temp and resource locations. |
| `zTikz/utils/theme.py`, `translations.py` | Dark mode and icons; the `tr()` dictionary (English and Spanish). |
| `zTikz/resources/` | Default preamble (with `%%TIKZ_CODE%%`, `%%PIXEL_WIDTH%%` and `%%PIXEL_HEIGHT%%` placeholders), snippets and thumbnails, icons, welcome texts. |
| `zTikz.spec`, `installer/` | PyInstaller (one folder) and the Windows installer. `AppId` in `installer/zTikz.iss` must never change. |
| `tests/` | unittest suite. `test_code_rewriting.py` and `test_saving.py` protect the user's work; `test_async_compile.py` covers the compile pipeline. |

## 5. Open items

"Effort" is a rough guess: S is under an hour, M a few hours, L a day or more.

### Next

1. **CI on all three systems (M).** There is no `.github/workflows`. Run the tests on Ubuntu, Windows and macOS with `QT_QPA_PLATFORM=offscreen`, and install TeX Live on Ubuntu so the compile tests really run there. This would be the first macOS run ever.
2. **AppImage for Linux (M).** Planned, then postponed. A trial showed:
   - Build on Ubuntu 22.04. A build made on 24.04 needs glibc 2.38 and won't start on 22.04 or Debian 12.
   - Install these before building, or PyInstaller leaves them out with only a warning and X11 desktops fail: `libxcb-cursor`, `-icccm`, `-image`, `-keysyms`, `-render-util`, `-shape`, `-util`, `-xkb` and `libxkbcommon-x11`. Make the build stop if any is missing, as `build.ps1` does.
   - Still to fix in the app: PyInstaller changes `LD_LIBRARY_PATH`. Restore it from `LD_LIBRARY_PATH_ORIG` before starting pdflatex or a PDF viewer.
   - Done already: resource paths and `PyMuPDF<2` (version 2 pulls in onnxruntime and numpy).
3. **Test the Windows setup on a clean PC (S)**, without Python or TeX, and try the "all users" install. Neither has been done.
4. **Code signing (S once there is a certificate).** `build.ps1 -SignCommand` is prepared but untested with a real one.

### Small bugs and gaps

5. **Not remembered between sessions (S):** zoom, grid step and word wrap.
6. **Recent files (S):** there is no File > Recent menu.
7. **Broad `except Exception` with `print` (S–M)** in `main.py`, `zoom.py`, `functions.py` and `theme.py`. In the packaged app `print` output is lost. Use `logging` and narrower exceptions.
8. **`scope` options are ignored on the canvas (M):** shapes inside a shifted or scaled scope are shown in the wrong place. Also ignored: `xscale`, `yscale`, `shift` and `rotate` on a command or picture.
9. **macOS app bundle (M):** no `.icns` icon, and never built.

### Features

10. **More TikZ on the canvas (L, ongoing):** `\foreach`, `\coordinate`, anchors such as `(a.north)`, `to[...]`, `\pic`. Unsupported code is left untouched and the status bar says so. Add parser tests for each.
11. **Preview resolution (M):** every compile rasterizes at a fixed 600 DPI. Use the zoom level and the screen's pixel ratio instead.
12. **Nudging the selection with the arrow keys (S).**
13. **Other engines (M):** lualatex and xelatex. The `.fmt` precompile step is pdflatex-only.

### Code health

14. **`canvas.py` (about 1,800 lines, L):** the three mouse handlers mix the logic of every tool. Split into one class per tool. Add tests for drawing and dragging each shape first.
15. **`functions.py` (about 1,100 lines) and the functions bound onto `main_window` (M):** move the compile pipeline and the file operations into their own modules or mixins. Keep the method names the tests use.
16. **`main_window.__init__` (about 470 lines, M):** extract one builder per panel.
17. **Untyped shapes (L):** a canvas shape is a list whose last element is its type. A dataclass would remove a lot of index juggling in `canvas.py` and `parser.py`.
18. **Lint (S):** add `ruff` to `pyproject.toml`, excluding `zTikz/antlr/`.
19. **Leftovers (S):** `zTikz/.antlr/` (IDE-generated Java) and probably `zTikz/antlr/Tikz.g4`, which the split grammars seem to have replaced. The author email in `pyproject.toml` differs from the one used for commits.
