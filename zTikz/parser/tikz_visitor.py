# =============================================================================
# tikz_visitor.py — ANTLR4 Visitor for the TikZ parse tree
#
# This module implements the shape-extraction visitor that walks the parse
# tree produced by TikzParser.py (generated from TikzParser.g4 + TikzLexer.g4).
#
# Architecture:#   - TikzVisitor extends TikzParserVisitor (auto-generated).
#   - visit* methods correspond to parser rule contexts.
#   - Each method extracts coordinates, styles, and shape types, then appends
#     a shape-dict to self.shapes.
#   - The final self.shapes list is consumed by tikz_parser.py (parser.py).
#
# Shape dict format (same as the old regex-based parser):
#   {
#       'type'  : str,           # 'rectangle', 'circle', 'ellipse', 'arc',
#                                #   'line', 'path', 'node',
#                                #   'polygon', 'grid', 'parabola'
#       'points': [QPointF, ...],
#       'style' : dict,          # output of parse_style()
#       # extra keys depending on type:
#       'rx', 'ry'               # ellipse radii (canvas pixels)
#       'start_angle', 'end_angle', 'radius'   # arc parameters
#       'text'                   # node label string
#   }
# =============================================================================

import math
import re
from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QPoint
from PyQt6.QtGui import QColor, QFont

# Generated ANTLR4 classes

from zTikz.antlr.TikzParser import TikzParser
from zTikz.antlr.TikzParserVisitor import TikzParserVisitor


# Length units in cm (TikZ's default unit). em and ex are those of the default 10pt font.
UNIT_CM = {
    'cm': 1.0, 'mm': 0.1, 'in': 2.54,
    'pt': 2.54 / 72.27, 'bp': 2.54 / 72, 'pc': 12 * 2.54 / 72.27,
    'em': 10.00002 * 2.54 / 72.27, 'ex': 4.30554 * 2.54 / 72.27,
}


@dataclass
class CoordToken:
    """What a coordinate written in the source means, so that it can be edited in its own terms.

    values are the two numbers as written: (x, y), or (angle, radius) if polar, lengths in cm.
    For a relative coordinate (+ or ++), base_interval locates the coordinate it is relative to
    (None if that isn't a numeric coordinate).
    """
    values: tuple[float, float]
    polar: bool
    relative: bool
    base_interval: tuple[int, int] | None
    pixels_per_cm: float


class TikzVisitor(TikzParserVisitor):
    """
    Walks the ANTLR4 parse tree produced by TikzParser and collects all
    drawable shapes into self.shapes.

    Usage:
        visitor = TikzVisitor(scaling=10, canvas_height=800)
        visitor.visit(parse_tree)
        shapes = visitor.shapes   # list of shape dicts
    """

    # ------------------------------------------------------------------
    # Construction & configuration
    # ------------------------------------------------------------------

    def __init__(self, scaling: float = 10.0, canvas_height: float = 800.0, offset: int = 0):
        """
        :param scaling:       Pixels per TikZ unit (default 10 → 1cm = 10px).
        :param canvas_height: Canvas height in pixels (used for y-flip).
        :param offset:        Characters added in front of the user's code before parsing; all
                              reported intervals are positions in the user's code.
        """
        super().__init__()

        self.scaling = scaling
        self.canvas_height = canvas_height
        self.offset = offset
        self.picture_scale = 1.0 # [scale=…] of the (last) tikzpicture
        self.tikz_scale = 1.0    # scale in effect: the picture's times that of the current command
        self.global_styles: dict = {}

        # Accumulated list of shape dicts — filled during tree walk
        self.shapes: list = []
        self.named_nodes: dict[str, QPointF] = {}
        # Every numeric coordinate of the source, by its (start, stop) character interval
        self.coord_tokens: dict[tuple[int, int], CoordToken] = {}

        # Default style values (same as old regex parser for consistency)
        self.default_line_width = 1.0
        self.default_color = QColor(0, 0, 0)          # black
        self.default_fill = QColor(255, 255, 255, 0)  # transparent
        self.default_font = QFont("Arial", 12)

        # Running "current path": accumulates coordinates connected by --
        # This is reset each time a path_cmd starts.
        self._current_path_points: list = []
        self._current_style: dict = {}

    # ------------------------------------------------------------------
    # Coordinate conversion  (TikZ → canvas pixels)
    # Convert mathematical coordinate to canvas pixels
    # ------------------------------------------------------------------

    def _to_canvas(self, x: float, y: float) -> QPointF:
        """
        Convert a TikZ coordinate (x, y) to a canvas QPointF.
        TikZ y-axis points up; canvas y-axis points down → negate y.
        """
        cx = float(x) * self.tikz_scale * self.scaling
        cy = -float(y) * self.tikz_scale * self.scaling
        return QPointF(cx, cy)

    def _to_canvas_pt(self, x: float, y: float) -> QPoint:
        """Integer version of _to_canvas (for shapes that need QPoint)."""
        p = self._to_canvas(x, y)
        return QPoint(int(p.x()), int(p.y()))


    # ------------------------------------------------------------------
    # Number-with-unit extraction
    # ------------------------------------------------------------------

    def _get_number(self, ctx) -> float:
        """
        Extract a number from a numberunit context, lengths converted to cm.
        A plain number is returned as it is (TikZ's default unit is cm).
        """
        if ctx is None:
            return 0.0
        try:
            value = float(ctx.NUMBER().getText())
        except (AttributeError, ValueError):
            return 0.0
        unit = ctx.unit().getText() if ctx.unit() else 'cm'
        return value * UNIT_CM.get(unit, 1.0)

    def _interval(self, ctx) -> tuple[int, int]:
        """The (start, stop) character indices of a context in the user's code."""
        return (ctx.start.start - self.offset, ctx.stop.stop - self.offset)

    # ------------------------------------------------------------------
    # Parse inline style options
    # ------------------------------------------------------------------

    def _parse_options_ctx(self, ctx) -> dict:
        """
        Parse a tikz_options context into a style dict.
        Delegates to self.parse_style() after reconstructing the string.
        """
        if ctx is None:
            return self._default_style()
        raw = self._options_to_string(ctx)
        return self.parse_style(raw)

    def _options_to_string(self, ctx) -> str:
        """
        Reconstruct the raw option string from an option context tree.
        e.g. [draw=red, line width=2pt]  →  "draw=red, line width=2pt"
        """
        if ctx is None:
            return ""
        parts = []
        if ctx.option_list():
            for item in ctx.option_list().option_item():
                key_text = self._atom_text(item.option_atom(0)) if item.option_atom() else ""
                if len(item.option_atom()) > 1:
                    val_text = self._atom_text(item.option_atom(1))
                    parts.append(f"{key_text}={val_text}")
                else:
                    parts.append(key_text)
        return ", ".join(parts)

    def _atom_text(self, ctx) -> str:
        """Return raw text of an option_atom."""
        if ctx is None:
            return ""
        return ctx.getText()

    def _default_style(self) -> dict:
        return {
            'line_width': self.default_line_width,
            'line_color': self.default_color,
            'fill_color': self.default_fill,
            'font': self.default_font,
            'dashed': False,
            'dotted': False,
            'arrow': False,
            'align': 'left',
            'midway': False,
        }

    def parse_style(self, style_str: str) -> dict:
        """
        Parse TikZ style options string into a style dict.
        Kept identical to the old regex-based parser for compatibility.
        """
        style = self._default_style()
        if not style_str:
            return style

        style_str = style_str.strip().strip('[]')

        # Split on commas, respecting nested braces/brackets
        options = []
        for opt in style_str.split(','):
            opt = opt.strip()
            if not opt:
                continue
            if '=' in opt:
                key, value = opt.split('=', 1)
                options.append((key.strip(), value.strip()))
            else:
                options.append((opt.strip(), 'true'))

        for key, value in options:
            if key == 'midway':
                style['midway'] = True
            elif key == 'align':
                style['align'] = value
            elif key == 'line width':
                style['line_width'] = float(value.replace('pt', '').replace('cm', ''))
            elif key == 'draw':
                style['line_color'] = self._parse_color(value)
            elif key == 'fill':
                style['fill_color'] = self._parse_color(value)
            elif key == 'dashed':
                style['dashed'] = True
            elif key == 'dotted':
                style['dotted'] = True
            elif key == 'font':
                style['font'] = self._parse_font(value)
            elif key in ('->', 'latex', '-latex'):
                style['arrow'] = True
            elif key == 'scale':
                try:
                    style['scale'] = float(value)
                except ValueError:
                    pass        # a macro or an expression
        return style

    def _parse_color(self, color_str: str) -> QColor:
        """Map TikZ color names / rgb(...) to QColor."""
        color_map = {
            'red':     QColor(255, 0, 0),
            'green':   QColor(0, 200, 0),
            'blue':    QColor(0, 0, 255),
            'yellow':  QColor(255, 255, 0),
            'cyan':    QColor(0, 255, 255),
            'magenta': QColor(255, 0, 255),
            'black':   QColor(0, 0, 0),
            'white':   QColor(255, 255, 255),
            'gray':    QColor(128, 128, 128),
            'orange':  QColor(255, 165, 0),
            'violet':  QColor(238, 130, 238),
            'brown':   QColor(165, 42, 42),
            'teal':    QColor(0, 128, 128),
            'olive':   QColor(128, 128, 0),
        }
        cs = color_str.strip().lower()
        if cs in color_map:
            return color_map[cs]
        rgb = re.match(r'rgb\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\)', cs)
        if rgb:
            r, g, b = [int(float(v) * 255) for v in rgb.groups()]
            return QColor(r, g, b)
        op = re.match(r'([a-z]+)!(\d+)', cs)
        if op and op.group(1) in color_map:
            c = QColor(color_map[op.group(1)])
            c.setAlpha(int(op.group(2)) * 255 // 100)
            return c
        return QColor(0, 0, 0)

    def _parse_font(self, font_str: str) -> QFont:
        """Map TikZ font size commands to QFont."""
        font = QFont(self.default_font)
        size_map = {
            '\\tiny': 8, '\\scriptsize': 9, '\\footnotesize': 10,
            '\\small': 11, '\\normalsize': 12, '\\large': 14,
            '\\Large': 17, '\\LARGE': 20, '\\huge': 24, '\\Huge': 28
        }
        for cmd, sz in size_map.items():
            if cmd in font_str:
                font.setPointSize(sz)
                break
        if 'bold' in font_str.lower():
            font.setBold(True)
        if 'italic' in font_str.lower():
            font.setItalic(True)
        return font

    # ------------------------------------------------------------------
    # Node text extraction
    # ------------------------------------------------------------------

    def _brace_text_content(self, ctx) -> str:
        """
        Recursively collect raw text from a brace_text context.
        e.g. {Hello $x^2$} → "Hello $x^2$"
        """
        if ctx is None:
            return ""
        parts = []
        for item in ctx.brace_item():
            if item.BRACE_CONTENT():
                parts.append(item.BRACE_CONTENT().getText())
            elif item.BRACE_LBRACE():
                # Nested braces — recurse (only one child brace_text here)
                inner = item  # brace_item contains BRACE_LBRACE brace_item* BRACE_RBRACE
                inner_parts = []
                for sub in inner.brace_item():
                    inner_parts.append(self._collect_brace_item(sub))
                parts.append("{" + "".join(inner_parts) + "}")
        return "".join(parts)

    def _collect_brace_item(self, ctx) -> str:
        if ctx.BRACE_CONTENT():
            return ctx.BRACE_CONTENT().getText()
        inner_parts = []
        for sub in ctx.brace_item():
            inner_parts.append(self._collect_brace_item(sub))
        return "{" + "".join(inner_parts) + "}"

    # ------------------------------------------------------------------
    # Coordinate context helpers
    # ------------------------------------------------------------------

    def _get_coord(self, ctx, base: QPointF | None = None,
                   base_interval: tuple[int, int] | None = None) -> QPointF | None:
        """
        Extract a QPointF from a coordinate context and remember how it was written.
        base is the point that + and ++ coordinates are relative to.
        Returns None if the coordinate is an unknown node name.
        """
        if ctx is None:
            return None
        cv = ctx.coord_value()
        if cv is None:
            return None

        nums = cv.numberunit()
        if nums and len(nums) == 2:
            a, b = self._get_number(nums[0]), self._get_number(nums[1])
            polar = cv.COLON() is not None
            if polar:
                x, y = b * math.cos(math.radians(a)), b * math.sin(math.radians(a))
            else:
                x, y = a, b
            relative = bool(ctx.PLUS())
            self.coord_tokens[self._interval(ctx)] = CoordToken(
                (a, b), polar, relative, base_interval if relative else None,
                self.tikz_scale * self.scaling)
            point = self._to_canvas(x, y)
            return point + base if relative and base is not None else point

        if cv.ID():
            return self.named_nodes.get(cv.ID().getText())
        return None

    def _get_coord_interval(self, ctx) -> tuple[int, int] | None:
        """Get the (start, stop) character indices of an editable numeric coordinate."""
        if ctx is None:
            return None
        cv = ctx.coord_value()
        if cv is None or not cv.numberunit() or len(cv.numberunit()) != 2:
            return None
        return self._interval(ctx)

    def visitStandalone_node(self, ctx: TikzParser.Standalone_nodeContext):
        """
        Handle a standalone node command:  \node [opts] at (x,y) {text} ;
        """
        style = self._parse_options_ctx(
            ctx.tikz_options() if ctx.tikz_options() else None
        )

        # Position from  at (x,y)
        pt = None
        if ctx.coordinate():
            pt = self._get_coord(ctx.coordinate())

        text = ""
        if ctx.brace_text():
            text = self._brace_text_content(ctx.brace_text())

        if pt is not None:
            if ctx.node_name():
                self.named_nodes[ctx.node_name().ID().getText()] = pt
            self.shapes.append({
                'type':   'node',
                'points': [pt],
                'intervals': [self._get_coord_interval(ctx.coordinate())] if ctx.coordinate() else [],
                'text':   text,
                'style':  style,
                'cmd_interval': self._interval(ctx)
            })

    # ------------------------------------------------------------------
    # Document / picture level
    # ------------------------------------------------------------------

    def visitDocument(self, ctx: TikzParser.DocumentContext):
        """Entry point — visit all tikzpicture children."""
        return self.visitChildren(ctx)

    def visitTikzpicture(self, ctx: TikzParser.TikzpictureContext):
        """
        Visit the tikzpicture environment.
        Parse global options (scale, etc.) then visit the body.
        """
        # Parse global tikzpicture options (e.g. [scale=2])
        options = self._parse_options_ctx(ctx.tikz_options()) if ctx.tikz_options() else {}
        self.picture_scale = self.tikz_scale = options.get('scale') or 1.0

        # Visit the body
        if ctx.tikzbody():
            self.visitTikzbody(ctx.tikzbody())
        

    def visitTikzbody(self, ctx: TikzParser.TikzbodyContext):
        """Visit each statement in the body."""
        return self.visitChildren(ctx)

    def visitTikz_stmt(self, ctx: TikzParser.Tikz_stmtContext):
        return self.visitChildren(ctx)

    # ------------------------------------------------------------------
    # PATH COMMAND  (\draw, \fill, \path, \node, …)
    # ------------------------------------------------------------------

    def visitPath_cmd(self, ctx: TikzParser.Path_cmdContext):
        """
        Process a full path command, with its own [scale=…] in effect only inside it.
        (On a \\node, scale enlarges the node and not its position.)
        """
        options = next((child for child in ctx.children or []
                        if isinstance(child, TikzParser.Tikz_optionsContext)), None)
        style = self._parse_options_ctx(options)
        if not ctx.path_start().NODE_CMD():
            self.tikz_scale = self.picture_scale * (style.get('scale') or 1.0)
        try:
            self._visit_path(ctx, style)
        finally:
            self.tikz_scale = self.picture_scale

    def _visit_path(self, ctx: TikzParser.Path_cmdContext, style: dict):
        """
        Emit the shapes of a path command.

        Strategy:
          1. Walk path_elements, collecting:
               - coordinates  → path points
               - shape_spec   → emit shape immediately
               - arc_spec     → emit arc
               - control_spec → control points, added to the path points
               - node_inline  → emit node
               - edge_op      → just a connector, no shape emitted
        """
        num_shapes_before = len(self.shapes)
        # ---- 1. Walk path elements ----
        # We accumulate points for polylines; when we see a shape_spec we
        # emit the accumulated points (if any) plus the new shape.
        path_points: list[QPointF] = []
        path_intervals: list[tuple[int, int] | None] = []   # parallel to path_points
        last_coord: QPointF | None = None
        last_interval: tuple[int, int] | None = None
        # What + and ++ are relative to: the last coordinate not written with a single +
        base: QPointF | None = None
        base_interval: tuple[int, int] | None = None
        is_plot = False

        elements = ctx.path_element() or []
        i = 0
        while i < len(elements):
            elem = elements[i]

            # ---- coordinate ----
            if elem.coordinate():
                pt = self._get_coord(elem.coordinate(), base, base_interval)
                if pt is not None:
                    path_points.append(pt)
                    interval = self._get_coord_interval(elem.coordinate())
                    path_intervals.append(interval)
                    last_coord = pt
                    last_interval = interval
                    if len(elem.coordinate().PLUS()) != 1:
                        base, base_interval = pt, interval

            # ---- shape_spec  (rectangle / circle / ellipse / grid / parabola) ----
            elif elem.shape_spec():
                ss = elem.shape_spec()
                self._emit_shape_spec(ss, last_coord, last_interval, style, base, base_interval)
                corner = ss.coordinate()
                if corner and last_coord is not None:
                    # The path continues from the opposite corner
                    pt = self._get_coord(corner, base, base_interval)
                    if pt is not None:
                        last_coord, last_interval = pt, self._get_coord_interval(corner)
                        if len(corner.PLUS()) != 1:
                            base, base_interval = last_coord, last_interval

            # ---- arc ----
            elif elem.arc_spec():
                is_relative = False
                prev_elem = elements[i-1] if i > 0 else None
                if prev_elem and prev_elem.coordinate() and prev_elem.coordinate().PLUS():
                    is_relative = True
                
                center_interval = None
                typed_center_pt = None
                if is_relative and i >= 2 and elements[i-2].coordinate():
                    # `(c) ++(angle:radius) arc ...` is the usual way to draw an arc around c
                    center_interval = self._get_coord_interval(elements[i-2].coordinate())
                elif not is_relative and i >= 2 and elements[i-2].coordinate():
                    # If absolute arc is immediately preceded by two coordinates (e.g. `(c) (s) arc`),
                    # map the first coordinate as the intended center to allow auto-correction.
                    center_interval = self._get_coord_interval(elements[i-2].coordinate())
                    if len(path_points) >= 2:
                        typed_center_pt = path_points[-2]
                    
                end = self._emit_arc(elem.arc_spec(), last_coord, last_interval, center_interval, typed_center_pt, style)
                if end is not None:
                    last_coord, last_interval = end, None
                    base, base_interval = end, None

            # ---- bezier controls ----
            elif elem.control_spec():
                if path_points:
                    end_ctx = elements[i+1].coordinate() if i + 1 < len(elements) else None
                    self._add_control_points(elem.control_spec(), end_ctx, base, base_interval,
                                             path_points, path_intervals)

            # ---- inline node (node [opts] {text}) ----
            elif elem.node_inline():
                self._emit_node_inline(elem.node_inline(), last_coord, style, base, base_interval)

            # ---- brace_text directly on path (label without 'node' keyword) ----
            elif elem.brace_text():
                text = self._brace_text_content(elem.brace_text())
                if is_plot:
                    import re
                    pts = []
                    intervals = []
                    # elem.brace_text().start.start gives the index of '{'
                    base_offset = elem.brace_text().start.start + 1 - self.offset
                    matches = re.finditer(r'\(([^,]+),([^)]+)\)', text)
                    for m in matches:
                        try:
                            x = float(m.group(1).strip())
                            y = float(m.group(2).strip())
                            px = x * self.tikz_scale * self.scaling
                            py = -y * self.tikz_scale * self.scaling
                            pts.append(QPointF(px, py))
                            interval = (base_offset + m.start(), base_offset + m.end() - 1)
                            intervals.append(interval)
                            self.coord_tokens[interval] = CoordToken(
                                (x, y), False, False, None, self.tikz_scale * self.scaling)
                        except ValueError:
                            pass
                    if pts:
                        self.shapes.append({
                            'type': 'smooth_curve',
                            'points': pts,
                            'intervals': intervals,
                            'style': style,
                        })
                    is_plot = False
                elif last_coord is not None and text:
                    self.shapes.append({
                        'type':   'node',
                        'points': [last_coord],
                        'text':   text,
                        'style':  style,
                    })

            # ---- AT coordinate (node placement override) ----
            elif elem.AT() if hasattr(elem, 'AT') else False:
                if elem.coordinate():
                    pt = self._get_coord(elem.coordinate())
                    if pt is not None:
                        last_coord = pt

            # ---- PLOT / edge_op / CYCLE — no shape emitted ----
            elif hasattr(elem, 'PLOT') and elem.PLOT():
                is_plot = True
            elif elem.edge_op():
                pass  # just a connector

            i += 1

        # ---- 2. If we accumulated 2+ points connected by --, emit a path ----
        if len(path_points) >= 2:
            self.shapes.append({
                'type':      'path',
                'points':    list(path_points),
                'intervals': list(path_intervals),
                'style':     style,
            })
        elif len(path_points) == 1:
            # Single point with no shape → emit a small node dot
            pass

        for i in range(num_shapes_before, len(self.shapes)):
            self.shapes[i]['cmd_interval'] = self._interval(ctx)
            self.shapes[i]['pixels_per_cm'] = self.tikz_scale * self.scaling

    # ------------------------------------------------------------------
    # Shape spec emission helpers
    # ------------------------------------------------------------------

    def _emit_shape_spec(self, ctx: TikzParser.Shape_specContext,
                         origin: QPointF | None, origin_interval: tuple[int, int] | None, style: dict,
                         base: QPointF | None, base_interval: tuple[int, int] | None):
        """
        Convert a shape_spec context into one or more shape dicts.
        """
        if ctx is None or origin is None:
            return

        # ---- RECTANGLE  (p1) rectangle (p2) ----
        if ctx.RECTANGLE():
            p2 = self._get_coord(ctx.coordinate(), base, base_interval)
            p2_int = self._get_coord_interval(ctx.coordinate())
            if p2 is not None:
                self.shapes.append({
                    'type':      'rectangle',
                    'points':    [origin, p2],
                    'intervals': [origin_interval, p2_int],
                    'style':     style,
                })

        # ---- CIRCLE  circle (r) ----
        elif ctx.CIRCLE():
            radius = 0.0
            r_int = None
            if ctx.circle_size():
                radius = self._get_number(ctx.circle_size().numberunit()) * self.tikz_scale * self.scaling
                r_int = self._interval(ctx.circle_size())
            radius_pt = QPointF(origin.x() + radius, origin.y())
            self.shapes.append({
                'type':      'circle',
                'points':    [origin, radius_pt],
                'intervals': [origin_interval, r_int],
                'style':     style,
            })

        # ---- ELLIPSE  ellipse (rx and ry) ----
        elif ctx.ELLIPSE():
            rx, ry = 0.0, 0.0
            e_int = None
            if ctx.ellipse_size():
                nums = ctx.ellipse_size().numberunit()
                if len(nums) >= 1:
                    rx = self._get_number(nums[0]) * self.tikz_scale * self.scaling
                if len(nums) >= 2:
                    ry = self._get_number(nums[1]) * self.tikz_scale * self.scaling
                e_int = self._interval(ctx.ellipse_size())
            self.shapes.append({
                'type':      'ellipse',
                'points':    [origin],
                'intervals': [origin_interval, e_int],
                'rx':        rx,
                'ry':        ry,
                'style':     style,
            })

        # ---- GRID  grid (corner) ----
        elif ctx.GRID():
            p2 = self._get_coord(ctx.coordinate(), base, base_interval)
            p2_int = self._get_coord_interval(ctx.coordinate())
            if p2 is not None:
                self.shapes.append({
                    'type':      'grid',
                    'points':    [origin, p2],
                    'intervals': [origin_interval, p2_int],
                    'style':     style,
                })

        # ---- PARABOLA  parabola (endpoint) ----
        elif ctx.PARABOLA():
            p2 = self._get_coord(ctx.coordinate(), base, base_interval)
            p2_int = self._get_coord_interval(ctx.coordinate())
            if p2 is not None:
                self.shapes.append({
                    'type':      'parabola',
                    'points':    [origin, p2],
                    'intervals': [origin_interval, p2_int],
                    'style':     style,
                })

    # ------------------------------------------------------------------
    # Arc emission
    # ------------------------------------------------------------------

    def _emit_arc(self, ctx: TikzParser.Arc_specContext,
                  start_pt: QPointF | None, start_interval: tuple[int, int] | None, 
                  center_interval: tuple[int, int] | None,
                  typed_center_pt: QPointF | None, style: dict):
        """
        Emit an arc shape and return its end point (None if the arc can't be interpreted).
        TikZ arc syntax: arc(start_angle : end_angle : radius)
        The given coordinate is the START point on the arc, NOT the centre.
        """
        if ctx is None or start_pt is None:
            return None
        params = ctx.arc_params()
        if params is None:
            return None

        nums = params.numberunit()
        if len(nums) < 3:
            return None

        start_angle = self._get_number(nums[0])
        end_angle   = self._get_number(nums[1])
        radius_tikz = self._get_number(nums[2])
        radius_px   = radius_tikz * self.tikz_scale * self.scaling

        # Convert start point back to TikZ units so we can compute the centre
        sx = start_pt.x() / (self.tikz_scale * self.scaling)
        sy = -start_pt.y() / (self.tikz_scale * self.scaling)   # un-flip y

        # Centre = start point − r*(cos, sin) of start angle
        rad_start = math.radians(start_angle)
        cx_tikz = sx - radius_tikz * math.cos(rad_start)
        cy_tikz = sy - radius_tikz * math.sin(rad_start)
        center = self._to_canvas(cx_tikz, cy_tikz)

        # End point
        rad_end = math.radians(end_angle)
        ex_tikz = cx_tikz + radius_tikz * math.cos(rad_end)
        ey_tikz = cy_tikz + radius_tikz * math.sin(rad_end)
        end_pt  = self._to_canvas(ex_tikz, ey_tikz)

        # [center, start, arc parameters]; the last is the text between the parentheses
        intervals = [center_interval] if center_interval else []
        intervals.append(start_interval)
        intervals.append(self._interval(params))

        pts = [center, start_pt, end_pt]
        if typed_center_pt:
            pts.append(typed_center_pt)

        self.shapes.append({
            'type':        'arc',
            'points':      pts,
            'intervals':   intervals,
            'start_angle': start_angle,
            'end_angle':   end_angle,
            'radius':      radius_px,
            'style':       style,
        })
        return end_pt

    # ------------------------------------------------------------------
    # Bezier control points
    # ------------------------------------------------------------------

    def _add_control_points(self, ctx: TikzParser.Control_specContext, end_ctx,
                            base: QPointF, base_interval: tuple[int, int] | None,
                            path_points: list, path_intervals: list):
        """
        Add the points of .. controls (c1) and (c2) .. to the path, so that the canvas shows
        them as handles and moves them together with the curve. A relative c1 is relative to
        the start of the curve and a relative c2 to its end (the next coordinate of the path).
        """
        end = self._get_coord(end_ctx, base, base_interval)
        references = [(base, base_interval), (end, self._get_coord_interval(end_ctx))]
        for coord, (reference, interval) in zip(ctx.coordinate(), references):
            if reference is None and coord.PLUS():
                continue        # relative to something we can't locate
            pt = self._get_coord(coord, reference, interval)
            if pt is not None:
                path_points.append(pt)
                path_intervals.append(self._get_coord_interval(coord))

    # ------------------------------------------------------------------
    # Inline node emission
    # ------------------------------------------------------------------

    def _emit_node_inline(self, ctx: TikzParser.Node_inlineContext,
                          position: QPointF | None, style: dict,
                          base: QPointF | None = None,
                          base_interval: tuple[int, int] | None = None):
        """
        Emit an inline node  node [opts] {label}.
        """
        if ctx is None:
            return
        # Position: from  at (x,y)  if present, else the accumulated path point
        pt = position
        if ctx.AT() and ctx.coordinate():
            pt = self._get_coord(ctx.coordinate(), base, base_interval)

        if pt is None:
            return

        if ctx.node_name():
            self.named_nodes[ctx.node_name().ID().getText()] = pt

        # Merge node-specific options
        node_style = dict(style)
        if ctx.tikz_options():
            node_style.update(self._parse_options_ctx(ctx.tikz_options()))

        # Extract text content
        text = ""
        if ctx.brace_text():
            text = self._brace_text_content(ctx.brace_text())

        self.shapes.append({
            'type':   'node',
            'points': [pt],
            'intervals': [self._get_coord_interval(ctx.coordinate())] if ctx.coordinate() else [],
            'text':   text,
            'style':  node_style,
        })

    # ------------------------------------------------------------------
    # Standalone node command  (\node [opts] at (x,y) {label};)
    # Already handled by path_cmd when path_start is NODE_CMD.
    # But if the visitor encounters a node_inline at stmt level, handle it.
    # ------------------------------------------------------------------

    def visitNode_inline(self, ctx: TikzParser.Node_inlineContext):
        # Only called directly if the node appears outside a path_cmd.
        # In that case we have no position context.
        self._emit_node_inline(ctx, None, self._default_style())

    # ------------------------------------------------------------------
    # Default visitor: visit children for all other rules
    # ------------------------------------------------------------------

    def visitChildren(self, node):
        result = None
        if hasattr(node, 'children') and node.children:
            for child in node.children:
                if hasattr(child, 'accept'):
                    result = child.accept(self)
        return result
