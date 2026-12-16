# zTikz — Handoff

This file brings a new machine, a new Claude session or another coding agent up to speed on zTikz. It covers what the project is, how to run it, how the code is laid out, and a prioritized list of possible improvements.

Snapshot: 2026-09-29, branch `main`, last commit `d6fbc1a` ("updated readme.md"), version `1.0.0`.

---

## 1. What zTikz is

zTikz is a WYSIWYG TikZ editor written in Python with PyQt6 and inspired by TikzEdt. The user types TikZ code and a background `pdflatex` run compiles it. PyMuPDF rasterizes the PDF, and an editable overlay is drawn on top of the preview. Dragging shapes on that overlay rewrites the matching coordinates in the code. An ANTLR4 grammar parses the code and keeps character intervals, so the rewrites are round-trip edits and the code is not regenerated from scratch.

## 2. Ground rules for any agent working here

- **It must be cross-platform.** Windows, Linux and macOS are all required targets. Don't add OS-specific code unless it has fallbacks for the other two, and don't hard-code paths or separators. `zTikz/utils/latex.py` and `zTikz/utils/paths.py` show the expected style.
- **Never write inside the package folder.** User data goes in the per-user data folder (`paths.user_data_dir()`, which can be overridden with `ZTIKZ_DATA_DIR`). Compile output goes in a per-session temp folder (`ztikz-…`).
- **Match the surrounding code.** Keep the same naming (the codebase uses snake_case class names such as `main_window`, `drawing_canvas` and `tikz_parser`), the same comment density and the same idioms. Wrap user-visible strings in `tr()` from `zTikz/utils/translations.py`.
- **Keep the tests green.** Run the full suite before you commit.
- The generated ANTLR files in `zTikz/antlr/*.py` are **not** edited by hand. Edit the `.g4` grammars and regenerate (see §4).

## 3. Setup and running (any OS)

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

- The tests run headless using Qt's `offscreen` platform (see `tests/qt_support.py`). They use a temporary data folder and temporary settings, so they never touch the real preamble or settings.
- Last known result, on Windows 11 with Python 3.13.12, PyQt6 6.11.0 and PyMuPDF 1.27.2: **167 tests, OK (1 skipped), ~175 s**. Most of that time is real pdflatex runs.
- **The original Windows machine only:** use the conda base interpreter `C:\Users\Paulo\miniconda3\python.exe`, because a bare `python` resolves to a different install. On other machines, use whichever interpreter has the dependencies installed. A venv is recommended.
- Frozen build: `pyinstaller zTikz.spec` (it uses `zTikz_run.py` as the entry point and `hide_console_hook.py` as a runtime hook).

## 4. Code map

| Path | Role |
|---|---|
| `zTikz/main.py` | `main_window` (QMainWindow): builds all widgets, the Files/Snippets/Preamble tabs and the bottom zoom/grid controls. Functions from `functions.py` and `zoom.py` are **bound onto the class as attributes** (see the end of the class). |
| `zTikz/utils/functions.py` | File I/O (open, save, export) and tool switching. It also holds the **async compile pipeline**: QProcess, optional precompiled `.fmt` of the static preamble, supersede/cancel logic, job-scoped `build<N>.*` files published to `temp.*`. `update_tikz_code` syncs the canvas back to the code with minimal-diff edits that preserve undo. |
| `zTikz/parser/parser.py` | `tikz_parser`: runs ANTLR, keeps a hash cache, converts to canvas shapes (`CanvasShapeList`, a list subclass that carries intervals), `update_code` (the canvas→code rewrite) and the overlay model (`OverlayNode`, `OverlayScope`). |
| `zTikz/parser/tikz_visitor.py` | Walks the ANTLR tree and emits shape dicts: rectangles, circles, ellipses, arcs, paths, controls and nodes. |
| `zTikz/antlr/*.g4` | Grammar (split lexer and parser). Regenerate with `antlr4 -Dlanguage=Python3 -visitor TikzLexer.g4 TikzParser.g4` using ANTLR **4.13.2**, which must match the runtime pinned in `pyproject.toml`. |
| `zTikz/ui/canvas.py` | `drawing_canvas` (~1.8k lines): drawing tools, selection, dragging, snapping, grids and painting. |
| `zTikz/ui/menu.py` | Menu bar, find/replace, the Settings dialog (pdflatex path and PDF viewer path), About, and opening the PDF externally. |
| `zTikz/ui/editor.py`, `highlighter.py`, `zoom.py`, `controls.py` | Code editor with line numbers, syntax highlighting, zoom handling, toolbar. |
| `zTikz/utils/latex.py` | Finds pdflatex across all three operating systems and sets up the subprocess environment. |
| `zTikz/utils/paths.py` | Data, temp and resource locations. |
| `zTikz/utils/theme.py`, `translations.py` | Dark mode, icons and the `tr()` dictionary (English/Spanish). |
| `zTikz/resources/` | Default preamble (`preamble.default.tex`, which uses `%%TIKZ_CODE%%` / `%%PIXEL_WIDTH%%` / `%%PIXEL_HEIGHT%%` placeholders), snippets and their thumbnails, icons (each with a `_dark` variant). |
| `tests/` | unittest suite: parser, compile (sync and async), editor sync, window, data locations, packaging, cross-platform. |

## 5. Potential improvements (prioritized)

Each item names where the problem is, so it can be picked up on its own. "Effort" is a rough guess: S is under an hour, M is a few hours, L is a day or more.

### P1 — Correctness and robustness

1. **Unhandled save errors (S).** `save_file` and `save_as_file` in `zTikz/utils/functions.py:136-153` call `open(..., "w")` with no `try`. A read-only file, a missing folder or a locked file raises out of the slot and can lose the user's work. Catch `OSError` and report it in the output pane or a message box. Then `confirm_discard_changes` needs to return `False` in that case, which it already does as long as the document stays modified.
2. **Saves are not atomic (S).** Write to a temp file in the same folder, then call `os.replace`. That way a crash mid-write can't truncate the user's `.tex`.
3. **The output pane grows without limit (S).** `_finish_compile` rebuilds the pane with `setPlainText(self.output.toPlainText() + …)` on every compile (`functions.py:791`, `:893`). That cost is O(total log) per keystroke-compile, and it grows over the session. Use `appendPlainText` and `self.output.setMaximumBlockCount(N)`.
4. **Bezier intervals are missing (M).** `tikz_visitor.py:485` has a `TODO: bezier intervals`. Control points of `.. controls ..` paths don't get source intervals, so dragging them may not round-trip to the code.
5. **`restore_preamble` duplicates path logic (S).** `functions.py:107` builds the default-preamble path by hand. Use `app_paths.default_preamble_path()`. The same applies to `new_file` (`:191`) and `main.py:139,188,206,434`, which could all use `paths.resources_dir()`. That matters for frozen builds.
6. **Broad `except Exception` + `print` (S–M).** These are in `main.py:464,701`, `zoom.py:117,167`, `functions.py:244,862` and `theme.py:107`. Switch to the `logging` module (the parser already uses it) and narrow the exception types. In a windowed or frozen build, `print` output is lost.
7. **Parse errors spam the output pane (S).** `parse_tikz_and_update_canvas` appends every exception to the output on every keystroke (`main.py:705`). Report through the status bar instead, and rate-limit it the way `_report_pdflatex_missing` does.

### P2 — Architecture and maintainability

8. **Functions monkey-bound onto `main_window` (M).** `main.py:759-787` and `:896-901` bind functions from `functions.py` and `zoom.py` onto the class. It works, but it hides dependencies and confuses IDEs and type checkers. Move them into mixin classes (for example `CompileMixin`, `FileOpsMixin`, `ZoomMixin`) or into a small controller object. Keep the method names so the tests keep working.
9. **Untyped shape representation (L).** A canvas shape is a plain list of `QPoint`s whose last element is the type string (`shape[:-1]` shows up everywhere). `CanvasShapeList` bolts intervals onto it. A `@dataclass Shape(kind, points, intervals, cmd_interval, style)` would remove a lot of index juggling in `canvas.py` and `parser.py`. It is a large refactor, so do it only with the tests as a safety net.
10. **`canvas.py` is ~1.8k lines (M–L).** The mouse handlers (`mousePressEvent`, `mouseMoveEvent` and `mouseReleaseEvent`, roughly 550 lines together) mix the logic of every tool. Split it into one tool class per mode (a state pattern), with painting kept separate.
11. **`main_window.__init__` is ~470 lines (M).** Extract builders: `_build_files_tab()`, `_build_snippets_tab()`, `_build_preamble_tab()` and `_build_bottom_controls()`.
12. **Unused imports and legacy attributes (S).** `main.py` imports more than it uses, and `functions.py` re-imports `QFileDialog` and `shutil` inside functions. `tikz_parser.__init__` keeps "legacy" attributes (`cached_shapes`, `shape_lookup`, `global_styles`). Run `ruff` and remove dead code.
13. **Lint, format and type checking (S).** Add `ruff` (lint and format) plus optional `mypy`/`pyright` configuration in `pyproject.toml`, excluding `zTikz/antlr/`.

### P3 — Features and UX

14. **Open a file from the command line (S).** `main()` only handles `--version`. Accept `ztikz path/to/file.tex`. That also enables "Open with…" and file associations on all three operating systems.
15. **Recent files and restoring the last folder (S).** The Files tab starts in the **package directory** (`main.py:379`), which means nothing to users. Start in the last-used folder stored in `QSettings`, falling back to the home folder, and add a File → Recent menu.
16. **Remember the window layout (S).** Save and restore the geometry, splitter sizes, zoom, grid step and auto-compile state through `QSettings`.
17. **Untranslated strings (S).** Examples: "Save Preamble", "Restore Preamble", "Cartesian grid", "Polar grid angle", "Zoom", "Preview will appear here", and the file dialog titles and filters ("Open File", "Save File As", "Save Image"). Wrap them in `tr()` and add them to `retranslateUi`.
18. **Dark mode gaps (S).** `OverlayContainer.paintEvent` always fills white (`main.py:115`), and the snippet tree forces `color: black` on a light background (`main.py:430`). That is arguably correct for a "paper" preview, but make it a deliberate setting.
19. **Adaptive raster resolution (M).** Every compile rasterizes at a fixed 600 DPI (`functions.py:808`). For large drawings that is slow and uses a lot of memory, which is why `QImageReader.setAllocationLimit(0)` was needed. Rasterize at a DPI based on the current zoom and screen devicePixelRatio, and re-rasterize only when zoom crosses a threshold.
20. **Canvas undo/redo (M).** Undo currently goes through the text editor's undo stack only, which works because canvas edits are merged edit blocks. Make sure Ctrl+Z also works while the canvas has focus. Keyboard nudging of the selection with the arrow keys would be a cheap addition.
21. **Grammar coverage (L, ongoing).** The status bar already tells the user when a line can't be interpreted. Candidates to add: `\foreach`, `\coordinate`, named nodes/anchors (`(a.north)`), relative coordinates in more contexts, `to[...]`, `plot` expressions and `\pic`. Add parser tests for each.
22. **Other engines (M).** Only pdflatex is supported. Optional `lualatex`/`xelatex` support (a Settings dropdown) would help fontspec users. The `.fmt` precompile path is pdflatex-specific, so keep it gated.

### P4 — Packaging, CI and release

23. **CI on all three operating systems (M).** There is no `.github/workflows`. Add a GitHub Actions matrix (ubuntu, windows and macos × Python 3.10 and 3.13) that runs the tests with `QT_QPA_PLATFORM=offscreen`. Install TeX Live on Linux (`texlive-latex-extra texlive-pictures`) so the compile tests actually run in at least one job, and let the others skip.
24. **Loose dependency bounds (S).** `PyQt6` and `PyMuPDF` are unpinned in `pyproject.toml`, and `requirements.txt` duplicates the list. Add lower bounds (and perhaps upper major bounds), plus a `[project.optional-dependencies] dev = [...]` extra containing pyinstaller, ruff and similar tools. Consider generating `requirements.txt` from `pyproject.toml` or dropping it.
25. **Duplicated version (S).** The `main()` fallback hard-codes `"1.0.0"` (`main.py:911`). Use a single source, such as `zTikz/__init__.py:__version__` read by setuptools dynamic metadata.
26. **The `.antlr/` folder is committed (S).** `zTikz/.antlr/` holds IDE-generated Java artifacts (`TikzLexer.java` and others). Remove it and add `.antlr/` to `.gitignore`.
27. **PyInstaller spec (S–M).** There is no app icon for Windows (`.ico`) or macOS (`.icns`), `upx=True` often triggers antivirus false positives, and there is no Linux desktop entry. `hide_console_hook.py` monkey-patches `subprocess.Popen` globally. Compiles now use `QProcess`, so check whether the hook is still needed (the external PDF viewer launch in `menu.py` may still rely on it).
28. **Author email mismatch (S).** `pyproject.toml` lists a different email than the git author. Confirm which one is intended.

## 6. Suggested first session on a new machine

1. Clone the repo, create a venv, run `pip install -e .`, and install a TeX distribution.
2. Run the tests and confirm you get about 167 OK. If pdflatex is missing, the compile tests skip or fail.
3. Pick the P1 items first. They are small, isolated and covered by the existing test structure (`tests/test_files_and_packaging.py`, `tests/test_async_compile.py`).
4. Before starting P2 refactors (8–11), add characterization tests for the canvas drag, draw and delete flows (`tests/test_editor_sync.py` is the model to follow).
