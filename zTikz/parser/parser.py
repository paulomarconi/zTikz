# =============================================================================
# parser.py — TikZ parser using ANTLR4
#
# This module replaces the old regex-based parser with an ANTLR4-powered one.
# The public API is identical to the old tikz_parser class, so main.py and
# canvas.py need no changes.
#
# Architecture:
#   tikz_parser.parse()
#       → feeds code to TikzLexer + TikzParser (ANTLR4 generated)
#       → walks the parse tree with TikzVisitor
#       → returns a list of shape-dicts  (same format as the old regex parser)
#
#   tikz_parser.parse_to_canvas_shapes()
#       → calls parse() and converts shape-dicts to the flat list format
#         expected by drawing_canvas  ([p1, p2, "rectangle"] etc.)
#
# Incremental parsing:
#   A simple MD5-hash cache avoids re-parsing if the TikZ code hasn't changed.
#   The old "incremental parse by command" logic is preserved as a fast path
#   for small edits.
#
# Error handling:
#   ANTLR4 parse errors are caught and silently ignored so the UI stays
#   responsive even when the user is mid-sentence in the editor.
# =============================================================================

import re
import math
import hashlib
import logging
from dataclasses import dataclass, field

from PyQt6.QtCore import QPoint, QPointF
from PyQt6.QtGui import QColor, QFont

# ---------- ANTLR4 runtime ----------
from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener

# ---------- Generated ANTLR4 classes (in same directory) ----------
from zTikz.antlr.TikzLexer import TikzLexer
from zTikz.antlr.TikzParser import TikzParser

# ---------- Our custom visitor ----------
from zTikz.parser.tikz_visitor import TikzVisitor, UNIT_CM

# A number with an optional length unit, as written in TikZ code
_NUMBER_WITH_UNIT = re.compile(r'(-?(?:\d+(?:\.\d*)?|\.\d+))(?:\s*(' + '|'.join(UNIT_CM) + r')\b)?')


def _format_number(value: float) -> str:
    """Up to 4 decimals, without trailing zeros."""
    text = f"{value:.4f}".rstrip('0').rstrip('.')
    return '0' if text == '-0' else text


def _replace_numbers(text: str, old_values, new_values) -> str:
    """Replace the numbers in text that changed and leave everything else as it was written.
    Values are in cm (or degrees); a number with a unit is written back in that unit."""
    values = iter(zip(old_values, new_values))

    def replace(match):
        old, new = next(values, (None, None))
        if old is None or abs(new - old) < 1e-6:
            return match.group(0)
        factor = UNIT_CM[match.group(2)] if match.group(2) else 1.0
        return _format_number(new / factor) + match.group(0)[len(match.group(1)):]

    return _NUMBER_WITH_UNIT.sub(replace, text)


def _nearest_angle(angle: float, reference: float) -> float:
    """The same direction as angle (degrees), in the turn closest to reference."""
    return angle + 360 * round((reference - angle) / 360)


class CanvasShapeList(list):
    """
    A custom list subclass that behaves exactly like a regular Python list
    (so canvas.py can iterate and modify it without issues), but secretly
    carries the AST character intervals for the coordinates.

    original holds the points as parsed, to tell what the user has moved since. Shapes drawn on
    the canvas are plain lists: only shapes that exist in the code have a cmd_interval.
    """
    def __init__(self, elements, intervals=None, cmd_interval=None):
        super().__init__(elements)
        self.intervals = intervals or []
        self.cmd_interval = cmd_interval
        self.original = tuple(self[:-1])
        self.pixels_per_cm = 1.0        # set by the parser; differs between commands with [scale=...]


@dataclass
class OverlayNode:
    interval: tuple[int, int]
    point: QPointF
    shape_index: int
    point_index: int
    scope_ids: list[int] = field(default_factory=list)


@dataclass
class OverlayScope:
    id: int
    start: int
    end: int
    parent_id: int | None = None
    child_scope_ids: list[int] = field(default_factory=list)
    node_intervals: list[tuple[int, int]] = field(default_factory=list)
    rect: tuple[int, int, int, int] | None = None


# ---------------------------------------------------------------------------
# Silent error listener — suppresses ANTLR console output while the user
# is still typing incomplete TikZ code.
# ---------------------------------------------------------------------------
class _SilentErrorListener(ErrorListener):
    """Swallows all ANTLR4 parse/lex errors; stores the last message."""

    def __init__(self):
        super().__init__()
        self.errors: list[str] = []
        self.details: list[tuple[int, int, str]] = []   # (line, column, message)

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        # Log at DEBUG level so developers can see them, but not the user
        logging.debug(f"ANTLR TikZ parse error at {line}:{column} — {msg}")
        self.errors.append(f"Line {line}:{column} {msg}")
        self.details.append((line, column, msg))


# ---------------------------------------------------------------------------
# Main parser class — drop-in replacement for the old regex-based parser
# ---------------------------------------------------------------------------
class tikz_parser:
    """
    ANTLR4-based TikZ parser.

    Public API (unchanged from old regex parser):
        parse(tikz_code, incremental=False)  → list of shape dicts
        parse_to_canvas_shapes(code, incremental=True) → canvas shape list
        invalidate_cache()
    """

    def __init__(self, scaling: float = 10.0, canvas_height: float = 800.0):
        """
        :param scaling:       Pixels per TikZ unit (1 cm = scaling px).
        :param canvas_height: Canvas height used for y-axis flip.
        """
        self.scaling = scaling
        self.canvas_height = canvas_height

        # ----- incremental parse cache -----
        # We hash the TikZ code; if the hash matches we return cached shapes.
        self._last_hash: str = ""
        self._cached_shapes: list = []

        # Legacy attributes kept so existing code that accesses them doesn't break
        self.tikz_scale = 1.0
        self.global_styles: dict = {}
        self.last_code: str = ""
        self.cached_shapes: list = []  # alias for _cached_shapes
        self.shape_lookup: dict = {}
        
        # Store parsed shapes for matching with newly drawn shapes
        self.last_parsed_shapes: list = []
        self.last_overlay_model: dict = {'nodes': [], 'scopes': []}

        # (line, column, message) for the constructs the last parse could not interpret.
        # Lines refer to the code as passed in (1-based). The grammar doesn't cover all of
        # valid TikZ, so these are "the overlay can't follow this", not LaTeX errors.
        self.last_errors: list[tuple[int, int, str]] = []
        self._pending_errors: list[tuple[int, int, str]] = []

        # How each coordinate of last_code is written, by character interval
        self._coord_tokens: dict = {}

        # Default style helpers (kept for backward compat with canvas.py)
        self.default_line_width = 1.0
        self.default_color = QColor(0, 0, 0)
        self.default_fill = QColor(255, 255, 255, 0)
        self.default_font = QFont("Arial", 12)

    # ------------------------------------------------------------------
    # Core parsing method
    # ------------------------------------------------------------------

    def parse(self, tikz_code: str, incremental: bool = False) -> list:
        """
        Parse TikZ code and return a list of shape dicts.

        :param tikz_code:   Full TikZ document or tikzpicture snippet.
        :param incremental: If True, return cached result when code is unchanged.
        :return:            List of shape dicts (see tikz_visitor.py for format).
        """
        # ---- Fast path: identical code ----
        code_hash = hashlib.md5(tikz_code.encode()).hexdigest()
        if incremental and code_hash == self._last_hash:
            return list(self._cached_shapes)

        # ---- Wrap bare content in tikzpicture if needed ----
        is_wrapped = r'\begin{tikzpicture}' not in tikz_code
        code_to_parse = self._ensure_tikzpicture(tikz_code)
        code_to_parse = self._sanitize_for_parser(code_to_parse)

        # ---- ANTLR4 lexer + parser ----
        try:
            offset = len(r'\begin{tikzpicture}') + 1 if is_wrapped else 0  # +1 for the newline
            shapes = self._antlr_parse(code_to_parse, offset)

            # The wrapper adds a line at the top and bottom; report lines of the code the
            # user wrote (errors cascading onto the wrapper are attributed to the last line).
            line_offset = 1 if is_wrapped else 0
            user_lines = tikz_code.count("\n") + 1
            self.last_errors = [(min(max(1, line - line_offset), user_lines), col, msg)
                                for line, col, msg in self._pending_errors]
        except Exception as exc:
            # Never keep the shapes of older code: their positions would point at the wrong text
            logging.warning(f"tikz_parser.parse() failed: {exc}")
            shapes = []
            self._coord_tokens = {}
            self.last_errors = [(1, 0, str(exc))]

        # ---- Update cache ----
        self._last_hash = code_hash
        self._cached_shapes = list(shapes)
        self.cached_shapes = self._cached_shapes  # keep legacy alias in sync
        self.last_code = tikz_code

        return list(shapes)

    def _ensure_tikzpicture(self, code: str) -> str:
        """
        If the code already contains \\begin{tikzpicture} leave it as-is.
        Otherwise wrap it so the parser always sees a complete environment.
        """
        if r'\begin{tikzpicture}' in code:
            return code
        return r'\begin{tikzpicture}' + '\n' + code + '\n' + r'\end{tikzpicture}'

    def _sanitize_for_parser(self, code: str) -> str:
        """
        Replace scope wrappers with whitespace of equal length so ANTLR can still
        parse the contained draw statements while character intervals remain valid.
        """
        scope_pattern = re.compile(r'\\begin\{scope\}(?:\[[^\]]*\])?|\\end\{scope\}')

        def repl(match):
            text = match.group(0)
            return ''.join('\n' if ch == '\n' else ' ' for ch in text)

        return scope_pattern.sub(repl, code)

    def _antlr_parse(self, code: str, offset: int = 0) -> list:
        """
        Run the ANTLR4 lexer + parser and extract shapes via the visitor.
        Returns a list of shape dicts.
        """
        # Build the ANTLR4 input stream from the TikZ source string
        input_stream = InputStream(code)

        # Lex
        lexer = TikzLexer(input_stream)
        lexer.removeErrorListeners()
        lex_err_listener = _SilentErrorListener()
        lexer.addErrorListener(lex_err_listener)

        token_stream = CommonTokenStream(lexer)

        # Parse
        parser = TikzParser(token_stream)
        parser.removeErrorListeners()
        err_listener = _SilentErrorListener()
        parser.addErrorListener(err_listener)

        # Build parse tree — entry rule is  document
        tree = parser.document()

        # Walk tree with visitor
        visitor = TikzVisitor(
            scaling=self.scaling,
            canvas_height=self.canvas_height,
            offset=offset
        )
        visitor.visit(tree)

        # Propagate tikz_scale so callers can read it
        self.tikz_scale = visitor.picture_scale
        self._coord_tokens = visitor.coord_tokens

        # Lexer and parser errors, in source order
        self._pending_errors = sorted(lex_err_listener.details + err_listener.details)

        return visitor.shapes

    # ------------------------------------------------------------------
    # Incremental parsing (lightweight: just hash comparison)
    # ------------------------------------------------------------------

    def _incremental_parse(self, tikz_code: str) -> list:
        """Thin wrapper kept for API compatibility."""
        return self.parse(tikz_code, incremental=True)

    def invalidate_cache(self):
        """Force a full re-parse on the next call by clearing the hash cache."""
        self._last_hash = ""
        self._cached_shapes = []
        self.cached_shapes = []
        self.last_code = ""
        self.shape_lookup = {}
        self.last_overlay_model = {'nodes': [], 'scopes': []}
        self.last_errors = []

    # ------------------------------------------------------------------
    # Canvas-shape conversion
    # ------------------------------------------------------------------

    def parse_to_canvas_shapes(self, tikz_code: str,
                                incremental: bool = True) -> list:
        """
        Parse TikZ code and convert the shape dicts into the flat list format
        expected by drawing_canvas  ([p1, p2, "rectangle"], etc.).

        This is the method called by main.py's parse_tikz_and_update_canvas().
        """
        try:
            parsed_shapes = self.parse(tikz_code, incremental=incremental)
            # Store the parsed shapes for later matching with newly drawn shapes
            self.last_parsed_shapes = self._shapes_to_canvas(parsed_shapes)
            self.last_overlay_model = self.build_overlay_model(tikz_code, self.last_parsed_shapes)
            return self.last_parsed_shapes
        except Exception as exc:
            logging.error(f"parse_to_canvas_shapes failed: {exc}")
            self.last_overlay_model = {'nodes': [], 'scopes': []}
            return []

    def build_overlay_model(self, tikz_code: str, canvas_shapes: list) -> dict:
        """Build an overlay model from parsed coordinate intervals and scope ranges."""
        nodes: list[OverlayNode] = []
        seen_intervals: set[tuple[int, int]] = set()

        for shape_index, shape in enumerate(canvas_shapes):
            intervals = getattr(shape, 'intervals', [])
            if not intervals:
                continue
            
            point_indexes = self._overlay_point_indexes(shape, intervals)
            for interval_index, point_index in enumerate(point_indexes):
                if interval_index >= len(intervals):
                    break
                interval = intervals[interval_index]
                if not interval or interval in seen_intervals:
                    continue
                if point_index >= len(shape) - 1:
                    continue

                point = shape[point_index]
                if point is None:
                    continue

                seen_intervals.add(interval)
                nodes.append(
                    OverlayNode(
                        interval=interval,
                        point=QPointF(point.x(), point.y()),
                        shape_index=shape_index,
                        point_index=point_index,
                    )
                )

        scopes = self._extract_scope_ranges(tikz_code)
        for node in nodes:
            node.scope_ids = [
                scope.id for scope in scopes
                if scope.start <= node.interval[0] and node.interval[1] <= scope.end
            ]

        scope_lookup = {scope.id: scope for scope in scopes}
        for scope in scopes:
            containing_parents = [
                parent for parent in scopes
                if parent.id != scope.id and parent.start <= scope.start and scope.end <= parent.end
            ]
            if containing_parents:
                parent = min(containing_parents, key=lambda item: item.end - item.start)
                scope.parent_id = parent.id
                parent.child_scope_ids.append(scope.id)

        for node in nodes:
            if not node.scope_ids:
                continue
            target_scope_id = max(
                node.scope_ids,
                key=lambda scope_id: scope_lookup[scope_id].start
            )
            scope_lookup[target_scope_id].node_intervals.append(node.interval)

        node_lookup = {node.interval: node for node in nodes}
        for scope in sorted(scopes, key=lambda item: item.end - item.start):
            points = self._scope_points(scope, scope_lookup, node_lookup)
            if not points:
                continue

            min_x = min(point.x() for point in points) - 12
            max_x = max(point.x() for point in points) + 12
            min_y = min(point.y() for point in points) - 12
            max_y = max(point.y() for point in points) + 12
            scope.rect = (min_x, min_y, max_x, max_y)

        return {'nodes': nodes, 'scopes': scopes}

    def _overlay_point_indexes(self, shape: list, intervals: list = None) -> list[int]:
        """Map interval order to point indexes in the canvas shape representation."""
        shape_type = shape[-1]
        if shape_type == "arc":
            if intervals and len(intervals) >= 3:
                # If we appended typed_center_pt, shape is [center, start, end, typed_center, "arc"]
                if len(shape) >= 5:
                    return [3, 1]
                return [0, 1]
            return [1]
        if shape_type == "node":
            return [0]
        return list(range(max(0, len(shape) - 1)))

    def _extract_scope_ranges(self, tikz_code: str) -> list[OverlayScope]:
        """Find nested \\begin{scope}...\\end{scope} blocks by source offsets."""
        token_pattern = re.compile(r'\\begin\{scope\}(?:\[[^\]]*\])?|\\end\{scope\}')
        stack: list[tuple[int, int]] = []
        scopes: list[OverlayScope] = []

        for match in token_pattern.finditer(tikz_code):
            token_text = match.group(0)
            if token_text.startswith(r'\begin{scope}'):
                stack.append((match.start(), match.end()))
            elif stack:
                start, content_start = stack.pop()
                scopes.append(
                    OverlayScope(
                        id=len(scopes),
                        start=content_start,
                        end=match.start() - 1,
                    )
                )

        scopes.sort(key=lambda scope: (scope.start, -(scope.end - scope.start)))
        for index, scope in enumerate(scopes):
            scope.id = index
        return scopes

    def _scope_points(
        self,
        scope: OverlayScope,
        scope_lookup: dict[int, OverlayScope],
        node_lookup: dict[tuple[int, int], OverlayNode]
    ) -> list[QPoint]:
        points: list[QPoint] = []
        for interval in scope.node_intervals:
            node = node_lookup.get(interval)
            if node is not None:
                points.append(node.point)
        for child_scope_id in scope.child_scope_ids:
            child_scope = scope_lookup[child_scope_id]
            if child_scope.rect:
                x1, y1, x2, y2 = child_scope.rect
                points.extend([QPoint(int(x1), int(y1)), QPoint(int(x2), int(y2))])
        return points

    def _shapes_to_canvas(self, shapes: list) -> list:
        """
        Convert list of shape dicts → flat canvas list.
        Convert all QPointF to QPoint to prevent TypeError in canvas.py during drag/edit.
        """
        canvas_shapes = []
        for shape in shapes:
            t = shape.get('type')
            pts = shape.get('points', [])
            intervals = shape.get('intervals', [])
            cmd_interval = shape.get('cmd_interval')
            
            # Use QPointF to keep exact floating point precision from AST
            from PyQt6.QtCore import QPointF
            int_pts = [QPointF(p.x(), p.y()) for p in pts]

            if t == 'rectangle' and len(int_pts) >= 2:
                canvas_shapes.append(CanvasShapeList([int_pts[0], int_pts[1], "rectangle"], intervals, cmd_interval=cmd_interval))

            elif t == 'circle' and len(int_pts) >= 2:
                canvas_shapes.append(CanvasShapeList([int_pts[0], int_pts[1], "circle"], intervals, cmd_interval=cmd_interval))

            elif t == 'ellipse' and len(int_pts) >= 1:
                rx = shape.get('rx', 0)
                ry = shape.get('ry', 0)
                # Compute the radius point from the original float point to keep precision, then convert
                radius_pt_f = QPointF(pts[0].x() + rx, pts[0].y() + ry)
                radius_pt = radius_pt_f
                canvas_shapes.append(CanvasShapeList([int_pts[0], radius_pt, "ellipse"], intervals, cmd_interval=cmd_interval))

            elif t == 'arc' and len(int_pts) >= 3:
                # Order for canvas: [center, start, end, typed_center, "arc"]
                entry = list(int_pts) + ["arc"]
                
                csl = CanvasShapeList(entry, intervals, cmd_interval=cmd_interval)
                csl.angles = (shape['start_angle'], shape['end_angle'])
                canvas_shapes.append(csl)

            elif t in ('path', 'line', 'parabola') and len(int_pts) >= 2:
                # Standardize to "path" for canvas logic
                entry = list(int_pts) + ["path"]
                canvas_shapes.append(CanvasShapeList(entry, intervals, cmd_interval=cmd_interval))

            elif t == 'smooth_curve' and len(int_pts) >= 2:
                entry = list(int_pts) + ["smooth_curve"]
                canvas_shapes.append(CanvasShapeList(entry, intervals, cmd_interval=cmd_interval))

            elif t == 'grid' and len(int_pts) >= 2:
                # Grids are currently drawn like rectangles
                canvas_shapes.append(CanvasShapeList([int_pts[0], int_pts[1], "rectangle"], intervals, cmd_interval=cmd_interval))

            elif t == 'arrow_path' and len(int_pts) >= 2:
                entry = list(int_pts) + ["arrow_path"]
                canvas_shapes.append(CanvasShapeList(entry, intervals, cmd_interval=cmd_interval))
                
            elif t == 'node' and len(int_pts) >= 1:
                # Nodes are represented by their center point
                # Canvas expected format: [center, center, "node"]
                entry = [int_pts[0], int_pts[0], "node"]
                canvas_shapes.append(CanvasShapeList(entry, intervals, cmd_interval=cmd_interval))

            else:
                continue
            canvas_shapes[-1].pixels_per_cm = shape.get('pixels_per_cm', self.scaling * self.tikz_scale)

        return canvas_shapes

    def update_code(self, old_code: str, canvas_shapes: list, scale_factor: float = 1.0, deleted_cmd_intervals: list = None) -> str:
        """
        Return old_code with what the user did on the canvas applied to it: shapes moved or
        resized, deleted, or drawn (appended before \\end{tikzpicture}).

        Only numbers that really changed are rewritten. Everything else, including units,
        relative and polar coordinates, options and spacing, stays exactly as it was written.
        """
        replacements = []       # (start, stop, text)
        # Positions are only valid in the code they were parsed from
        if old_code == self.last_code:
            replacements = self._edits_for_moved_shapes(old_code, canvas_shapes)

            deleted = deleted_cmd_intervals or []
            replacements = [r for r in replacements
                            if not any(start <= r[0] and r[1] <= stop for start, stop in deleted)]
            for start, stop in deleted:
                if stop + 1 < len(old_code) and old_code[stop + 1] == '\n':
                    stop += 1
                replacements.append((start, stop, ""))

        new_code = old_code
        for start, stop, text in sorted(replacements, reverse=True):
            new_code = new_code[:start] + text + new_code[stop + 1:]

        new_commands = [self._new_command(shape) for shape in canvas_shapes
                        if getattr(shape, 'cmd_interval', None) is None]
        new_commands = "".join(command for command in new_commands if command)
        if new_commands:
            idx = new_code.rfind(r"\end{tikzpicture}")
            if idx == -1:
                idx = len(new_code)
            before = new_code[:idx]
            if before and not before.rstrip(' \t').endswith('\n'):
                before += '\n'      # a line of its own: the previous one may end in a comment
            new_code = before + new_commands + new_code[idx:]
        return new_code

    def _edits_for_moved_shapes(self, code: str, canvas_shapes: list) -> list:
        """The (start, stop, text) replacements that bring the code in line with moved shapes."""
        edits = {}
        moved = {}      # coordinate interval -> how far it was moved, in pixels

        def edit_numbers(interval, old_values, new_values):
            start, stop = interval
            old_text = code[start:stop + 1]
            new_text = _replace_numbers(old_text, old_values, new_values)
            if new_text != old_text:
                edits[interval] = new_text

        for shape in canvas_shapes:
            if getattr(shape, 'cmd_interval', None) is None:
                continue
            kind, points, original = shape[-1], shape[:-1], shape.original
            deltas = [new - old for new, old in zip(points, original)]
            if all(abs(d.x()) < 1e-6 and abs(d.y()) < 1e-6 for d in deltas):
                continue
            intervals = shape.intervals
            scale = shape.pixels_per_cm

            # Which point each coordinate interval belongs to
            coordinates = list(zip(intervals, deltas))
            if kind in ("circle", "ellipse"):
                coordinates = coordinates[:1]
            elif kind == "arc":
                start_delta = deltas[1]
                coordinates = [(intervals[-2], start_delta)]
                if len(intervals) == 3:
                    # A typed center, where there is one, is separate from the geometric center
                    coordinates.append((intervals[0], deltas[3] if len(deltas) > 3 else deltas[0]))
            for interval, delta in coordinates:
                if interval and (abs(delta.x()) > 1e-6 or abs(delta.y()) > 1e-6):
                    moved.setdefault(interval, delta)

            # Sizes
            if kind == "circle" and intervals[1]:
                old_radius, new_radius = (
                    math.hypot(p[1].x() - p[0].x(), p[1].y() - p[0].y()) / scale for p in (original, points))
                edit_numbers(intervals[1], [old_radius], [new_radius])
            elif kind == "ellipse" and intervals[1]:
                old_radii, new_radii = (
                    [abs(p[1].x() - p[0].x()) / scale, abs(p[1].y() - p[0].y()) / scale] for p in (original, points))
                edit_numbers(intervals[1], old_radii, new_radii)
            elif kind == "arc":
                def polar(p, i):
                    dx, dy = p[i].x() - p[0].x(), p[0].y() - p[i].y()
                    return math.degrees(math.atan2(dy, dx)), math.hypot(dx, dy) / scale
                start_angle, radius = polar(points, 1)
                end_angle, _ = polar(points, 2)
                old_start, old_end = shape.angles
                edit_numbers(intervals[-1],
                             [old_start, old_end, polar(original, 1)[1]],
                             [_nearest_angle(start_angle, old_start), _nearest_angle(end_angle, old_end), radius])

        # Coordinates: the moved ones, and those written relative to a moved one, whose offset
        # has to change for them to stay where they are.
        still = QPointF(0, 0)
        for interval, token in self._coord_tokens.items():
            shift = moved.get(interval, still)
            if token.relative:
                shift = shift - moved.get(token.base_interval, still)
            dx, dy = shift.x() / token.pixels_per_cm, -shift.y() / token.pixels_per_cm
            if abs(dx) < 1e-6 and abs(dy) < 1e-6:
                continue
            a, b = token.values
            if token.polar:
                x = b * math.cos(math.radians(a)) + dx
                y = b * math.sin(math.radians(a)) + dy
                new_values = (_nearest_angle(math.degrees(math.atan2(y, x)), a), math.hypot(x, y))
            else:
                new_values = (a + dx, b + dy)
            edit_numbers(interval, token.values, new_values)

        return [(start, stop, text) for (start, stop), text in edits.items()]

    def _new_command(self, shape: list) -> str:
        """The TikZ command for a shape drawn on the canvas."""
        kind = shape[-1]
        scale = self.scaling * self.tikz_scale
        pts = [(p.x() / scale, -p.y() / scale) for p in shape[:-1]]
        at = [f"({_format_number(x)},{_format_number(y)})" for x, y in pts]

        if kind == "rectangle":
            return f"\\draw {at[0]} rectangle {at[1]};\n"
        if kind == "circle":
            return f"\\draw {at[0]} circle ({_format_number(math.dist(pts[0], pts[1]))});\n"
        if kind == "ellipse":
            rx, ry = abs(pts[1][0] - pts[0][0]), abs(pts[1][1] - pts[0][1])
            return f"\\draw {at[0]} ellipse ({_format_number(rx)} and {_format_number(ry)});\n"
        if kind == "path":
            return "\\draw " + " -- ".join(at) + ";\n"
        if kind == "smooth_curve":
            return "\\draw plot[smooth, tension=.7] coordinates {" + " ".join(at) + "};\n"
        if kind == "arc":
            center, start, end = pts[:3]
            radius = _format_number(math.dist(center, start))
            start_angle, end_angle = (
                _format_number(math.degrees(math.atan2(p[1] - center[1], p[0] - center[0]))) for p in (start, end))
            return f"\\draw {at[0]} ++({start_angle}:{radius}) arc ({start_angle}:{end_angle}:{radius});\n"
        return ""

    # ------------------------------------------------------------------
    # Legacy helper methods kept for any code that imported them directly
    # ------------------------------------------------------------------

    def parse_style(self, style_str: str) -> dict:
        """Delegate to a temporary visitor for style parsing."""
        v = TikzVisitor(self.scaling, self.canvas_height)
        return v.parse_style(style_str)

    def parse_color(self, color_str: str) -> QColor:
        v = TikzVisitor(self.scaling, self.canvas_height)
        return v._parse_color(color_str)

    def to_coordinates(self, x, y, as_float: bool = False):
        """Legacy coordinate conversion kept for canvas.py compatibility."""
        cx = float(x) * self.tikz_scale * self.scaling
        cy = -float(y) * self.tikz_scale * self.scaling
        if as_float:
            return QPointF(cx, cy)
        return QPoint(round(cx), round(cy))
