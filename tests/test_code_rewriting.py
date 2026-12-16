"""Canvas edits must change only what the user moved, and nothing else in the code."""
import math
import random
import unittest

from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtTest import QTest

import qt_support
from qt_support import WindowTestCase, requires_pdflatex

from zTikz.parser.parser import tikz_parser


class Drawing:
    """A parsed piece of code whose shapes can be moved, in cm, like on the canvas."""

    def __init__(self, code, scaling=38):
        self.code = code
        self.parser = tikz_parser(scaling=scaling)
        self.shapes = self.parser.parse_to_canvas_shapes(code, incremental=False)
        self.px = scaling * self.parser.tikz_scale

    def move(self, index, dx, dy, points=None):
        shape = self.shapes[index]
        for i in range(len(shape) - 1) if points is None else points:
            shape[i] = QPointF(shape[i].x() + dx * self.px, shape[i].y() - dy * self.px)
        return self

    def result(self, **kwargs):
        return self.parser.update_code(self.code, self.shapes, **kwargs)


# One of each thing the canvas understands, written in the less common ways
EVERYTHING = r"""\begin{tikzpicture}
\draw[thick] (0,0) rectangle (2,1);
\draw (10mm, 3) circle (5pt);
\draw (1,1) ellipse (1in and .5);
\draw (0,-3) .. controls (1,-2) and (2,-2) .. (3,-3);
\draw (0,-5) .. controls +(1,1) and +(-1,1) .. ++(3,0);
\draw (0,2) -- ++(1,0) -- +(0,1) -- +(1,0) -- ++(60:2);
\draw (30:2) -- (4,4);
\draw (1,0) arc (0:270:1cm);
\draw (5,5) ++(30:2) arc (30:120:2);
\draw (3,3) rectangle ++(1,1) -- (6,6);
\node (a) at (-1,-1) {A (1,2)};
\draw (a) -- (5,-1);
\draw (a) circle (1);
\draw plot[smooth, tension=.7] coordinates {(0,0) (1, 1) (2,0)};
\draw[scale=2] (1,0) circle (1);
\draw (0,0) grid (2,2); % (7,7) stays
\end{tikzpicture}
"""


class UntouchedCodeTests(unittest.TestCase):
    def test_nothing_moved_changes_nothing(self):
        self.assertEqual(Drawing(EVERYTHING).result(), EVERYTHING)

    def test_only_the_line_of_the_moved_shape_changes(self):
        for index in range(len(Drawing(EVERYTHING).shapes)):
            drawing = Drawing(EVERYTHING).move(index, 1, -0.5)
            start, _ = drawing.shapes[index].cmd_interval
            own_line = EVERYTHING.count("\n", 0, start)
            before, after = EVERYTHING.split("\n"), drawing.result().split("\n")
            self.assertEqual(len(before), len(after))
            changed = [i for i in range(len(before)) if before[i] != after[i]]
            self.assertLessEqual(set(changed), {own_line}, drawing.shapes[index])


class MovedShapeTests(unittest.TestCase):
    def check(self, code, expected, dx=1, dy=0, index=0, points=None):
        self.assertEqual(Drawing(code).move(index, dx, dy, points).result(), expected)

    def test_units_are_understood_and_kept(self):
        self.check(r"\draw (10mm,3) circle (5pt);", r"\draw (20mm,3) circle (5pt);")
        self.check(r"\draw (1cm, 1in) -- (2, 2);", r"\draw (2cm, 1in) -- (3, 2);")

    def test_radius_is_written_back_in_its_own_unit(self):
        self.check(r"\draw (0,0) circle (5mm);", r"\draw (0,0) circle (15mm);", points=[1])
        self.check(r"\draw (0,0) ellipse (1 and 5mm);", r"\draw (0,0) ellipse (2 and 5mm);", points=[1])

    def test_spacing_and_options_are_kept(self):
        self.check(r"\draw[red] ( 0 , 1 ) -- (2,1) ;",
                   r"\draw[red] ( 1 , 1 ) -- (3,1) ;")

    def test_relative_coordinates_stay_relative(self):
        self.check(r"\draw (0,2) -- ++(1,0) -- +(0,1);", r"\draw (1,2) -- ++(1,0) -- +(0,1);")
        self.check(r"\draw (1,1) rectangle ++(2,1);", r"\draw (2,1) rectangle ++(2,1);")

    def test_a_neighbour_written_relative_to_a_moved_point_stays_in_place(self):
        self.check(r"\draw (0,0) -- ++(3,0) -- ++(0,2);", r"\draw (1,0) -- ++(2,0) -- ++(0,2);", points=[0])

    def test_polar_coordinates_stay_polar(self):
        self.check(r"\draw (0:2) -- (5,5);", r"\draw (0:3) -- (5,5);", points=[0])

    def test_arc_keeps_its_direction_and_size(self):
        self.check(r"\draw (1,0) arc (0:270:1cm);", r"\draw (2,0) arc (0:270:1cm);")
        self.check(r"\draw (1,0) arc (0:-450:1);", r"\draw (2,0) arc (0:-450:1);")

    def test_arc_drawn_around_a_center_moves_the_center_only(self):
        self.check(r"\draw (0,0) ++(30:2) arc (30:120:2);", r"\draw (1,0) ++(30:2) arc (30:120:2);")

    def test_dragging_an_arc_end_changes_the_angle(self):
        drawing = Drawing(r"\draw (1,0) arc (0:90:1);")
        drawing.shapes[0][2] = QPointF(-drawing.px, 0)          # the end, now at 180 degrees
        self.assertEqual(drawing.result(), r"\draw (1,0) arc (0:180:1);")

    def test_path_from_a_named_node_edits_the_right_coordinate(self):
        self.check("\\node (a) at (0,0) {A};\n\\draw (a) -- (5,1);",
                   "\\node (a) at (0,0) {A};\n\\draw (a) -- (6,1);", index=1)

    def test_a_curve_moves_with_its_control_points(self):
        self.check(r"\draw (0,0) .. controls (1,1) and (2,1) .. (3,0);",
                   r"\draw (1,0) .. controls (2,1) and (3,1) .. (4,0);")
        self.check(r"\draw (0,0) .. controls +(1,1) and +(0,1) .. (3,0);",
                   r"\draw (1,0) .. controls +(1,1) and +(0,1) .. (4,0);")

    def test_scaled_pictures(self):
        self.check("\\begin{tikzpicture}[scale=2]\n\\draw (0,0) -- (1,1);\n\\end{tikzpicture}",
                   "\\begin{tikzpicture}[scale=2]\n\\draw (1,0) -- (2,1);\n\\end{tikzpicture}")


class ScaleTests(unittest.TestCase):
    def points(self, code):
        drawing = Drawing(code, scaling=10)
        return [(round(s[0].x() / 10, 4), round(s[1].x() / 10, 4)) for s in drawing.shapes]

    def test_a_command_scale_ends_with_the_command(self):
        self.assertEqual(self.points("\\draw[scale=2] (1,0) -- (2,0);\n\\draw (1,0) -- (2,0);"), [(2, 4), (1, 2)])

    def test_it_multiplies_the_picture_scale(self):
        self.assertEqual(self.points("\\begin{tikzpicture}[scale=3]\n\\draw[scale=2] (1,0) -- (2,0);\n"
                                     "\\draw (1,0) -- (2,0);\n\\end{tikzpicture}"), [(6, 12), (3, 6)])

    def test_each_picture_has_its_own_scale(self):
        self.assertEqual(self.points("\\begin{tikzpicture}[scale=3]\n\\draw (1,0) -- (2,0);\n\\end{tikzpicture}\n"
                                     "\\begin{tikzpicture}\n\\draw (1,0) -- (2,0);\n\\end{tikzpicture}"), [(3, 6), (1, 2)])

    def test_a_node_scale_does_not_move_anything(self):
        self.assertEqual(self.points("\\node[scale=2] at (1,0) {A};\n\\draw (1,0) -- (2,0) node[scale=3] {B};\n"
                                     "\\draw (1,0) -- (2,0);"), [(1, 1), (2, 2), (1, 2), (1, 2)])

    def test_scaled_commands_are_written_back_in_their_own_scale(self):
        drawing = Drawing("\\draw[scale=2] (1,0) circle (1);\n\\draw (0,0) -- (1,1);")
        drawing.move(0, 2, 0)                       # 2 cm on the canvas
        self.assertEqual(drawing.result(), "\\draw[scale=2] (2,0) circle (1);\n\\draw (0,0) -- (1,1);")
        drawing.move(0, 2, 0, [1])                  # make the radius 2 cm larger
        self.assertIn("circle (2);", drawing.result())

    def test_a_drawn_shape_is_not_affected_by_the_previous_command(self):
        drawing = Drawing("\\draw[scale=2] (1,0) -- (2,0);\n")
        drawing.shapes.append([QPointF(0, 0), QPointF(drawing.px, 0), "circle"])
        self.assertIn("\\draw (0,0) circle (1);", drawing.result())


class RoundTripTests(unittest.TestCase):
    def test_the_new_code_means_what_the_canvas_shows(self):
        """Move random shapes and points, then read the new code back: same picture."""
        rng = random.Random(7)
        for attempt in range(300):
            drawing = Drawing(EVERYTHING)
            index = rng.randrange(len(drawing.shapes))
            shape = drawing.shapes[index]
            dx, dy = rng.randint(-40, 40) / 10, rng.randint(-40, 40) / 10
            whole = shape[-1] in ("arc", "node") or rng.random() < 0.5
            if whole:
                drawing.move(index, dx, dy)
            else:
                drawing.move(index, dx, dy, [rng.randrange(len(shape) - 1)])
            code = drawing.result()
            again = Drawing(code)

            self.assertEqual([s[-1] for s in again.shapes], [s[-1] for s in drawing.shapes], code)
            for i, (shown, read) in enumerate(zip(drawing.shapes, again.shapes)):
                if i != index and shown.cmd_interval == shape.cmd_interval:
                    continue            # part of the same \draw: may share a coordinate that moved
                if shape[-1] == "node" and "(a)" in EVERYTHING[slice(*shown.cmd_interval)] and i != index:
                    continue            # attached to the node that moved
                if shown[-1] in ("circle", "ellipse"):
                    size = (lambda s: [math.hypot(*self.diff(s))]) if shown[-1] == "circle" else \
                        (lambda s: [abs(d) for d in self.diff(s)])
                    for a, b in zip(size(shown), size(read)):
                        self.assertAlmostEqual(a, b, 1, (attempt, i, code))
                for p, q, interval in zip(shown, read, shown.intervals):
                    if shown[-1] == "arc" or interval is None or (shown[-1] in ("circle", "ellipse") and p is shown[1]):
                        continue        # no coordinate of its own; arcs are compared below
                    self.assertAlmostEqual(p.x(), q.x(), 1, (attempt, i, code))
                    self.assertAlmostEqual(p.y(), q.y(), 1, (attempt, i, code))
                if shown[-1] == "arc" and whole:
                    for p, q in zip(shown[:3], read[:3]):
                        self.assertAlmostEqual(p.x(), q.x(), 1, (attempt, i, code))
                        self.assertAlmostEqual(p.y(), q.y(), 1, (attempt, i, code))

    @staticmethod
    def diff(shape):
        return shape[1].x() - shape[0].x(), shape[1].y() - shape[0].y()


class DeleteAndDrawTests(unittest.TestCase):
    BARE = "\\draw (0,0) -- (1,1);\n\\draw (2,2) circle (1);\n\\draw (3,3) -- (4,4);"

    def test_delete_removes_exactly_that_command(self):
        for wrapped in (False, True):
            code = self.BARE if not wrapped else f"\\begin{{tikzpicture}}\n{self.BARE}\n\\end{{tikzpicture}}"
            drawing = Drawing(code)
            interval = drawing.shapes[1].cmd_interval
            self.assertEqual(code[interval[0]:interval[1] + 1], "\\draw (2,2) circle (1);")
            del drawing.shapes[1]
            self.assertEqual(drawing.result(deleted_cmd_intervals=[interval]),
                             code.replace("\\draw (2,2) circle (1);\n", ""))

    def test_a_drawn_shape_gets_a_line_of_its_own(self):
        drawing = Drawing("\\draw (0,0) -- (1,1); % a comment")
        drawing.shapes.append([QPointF(0, 0), QPointF(2 * drawing.px, 0), "circle"])
        self.assertEqual(drawing.result(), "\\draw (0,0) -- (1,1); % a comment\n\\draw (0,0) circle (2);\n")

    def test_a_shape_drawn_on_top_of_another_never_replaces_it(self):
        code = "\\begin{tikzpicture}\n\\draw (1,1) circle (1);\n\\end{tikzpicture}"
        drawing = Drawing(code)
        center = drawing.shapes[0][0]
        drawing.shapes.append([QPointF(center), center + QPointF(2 * drawing.px, 0), "circle"])
        self.assertEqual(drawing.result(), code.replace("\\end", "\\draw (1,1) circle (2);\n\\end"))

    def test_positions_from_other_code_are_never_used(self):
        drawing = Drawing(self.BARE).move(0, 1, 1)
        self.assertEqual(drawing.parser.update_code("something else entirely", drawing.shapes), "something else entirely")



@requires_pdflatex
class PreviewAlignmentTests(WindowTestCase):
    """The compiled drawing has to lie exactly under its canvas handles."""

    def red_box(self):
        """Bounding box of the red pixels of the preview, in cm from the center of the canvas."""
        image = self.window.original_preview_pixmap.toImage().scaledToWidth(1200)
        xs, ys = [], []
        for y in range(image.height()):
            for x in range(image.width()):
                color = image.pixelColor(x, y)
                if color.alpha() > 100 and color.red() > 150 and color.blue() < 100:
                    xs.append(x)
                    ys.append(y)
        cm = self.window.pdf_logical_width / 1200 / self.window.parser.scaling
        self.assertAlmostEqual(image.height() / 1200,
                               self.window.pdf_logical_height / self.window.pdf_logical_width, 2)
        return [(min(xs) - 600) * cm, (max(xs) - 600) * cm,
                (image.height() / 2 - max(ys)) * cm, (image.height() / 2 - min(ys)) * cm]

    def test_at_any_picture_scale(self):
        for scale in (0.3, 0.7, 1, 1.5):
            for own in (1, 2):
                out = self.compile_code(f"\\begin{{tikzpicture}}[scale={scale}]\n"
                                        f"\\draw[red,scale={own}] (-2,-1) rectangle (3,1.5);\n\\end{{tikzpicture}}\n")
                self.assertIn("Compilation successful", out)
                factor = scale * own
                expected = [-2 * factor, 3 * factor, -1 * factor, 1.5 * factor]
                for value, right in zip(self.red_box(), expected):
                    self.assertAlmostEqual(value, right, delta=0.05, msg=(scale, own))
                points = self.window.canvas.shapes[0]
                self.assertAlmostEqual(points[1].x() / self.window.parser.scaling, 3 * factor, 3)

    def test_compiling_keeps_the_canvas_as_it_is(self):
        self.compile_code("\\draw (0,0) rectangle (2,1);")
        shapes, scaling = self.window.canvas.shapes, self.window.parser.scaling
        self.window.canvas.selected_shape_indices = [0]
        self.window._last_compiled_hash = ""
        self.window.compile_and_wait()
        self.assertIs(self.window.canvas.shapes, shapes)
        self.assertEqual(self.window.parser.scaling, scaling)
        self.assertEqual(self.window.canvas.selected_shape_indices, [0])


class MouseTests(WindowTestCase):
    CODE = ("\\draw (0,0) rectangle (2,1);\n\\draw (10mm,3) circle (5pt);\n"
            "\\draw (0,-3) .. controls (1,-2) and (2,-2) .. (3,-3);\n\\draw (0,2) -- ++(1,0);\n")

    def setUp(self):
        super().setUp()
        w = self.window
        w.show()
        w.editor.setPlainText(self.CODE)
        w.timer.stop()
        w.use_edit_tool()
        self.addCleanup(w.timer.stop)

    def at(self, x, y):
        w, scale = self.window, self.window.parser.scaling
        return QPoint(round(w.logical_canvas_width / 2 + x * scale), round(w.logical_canvas_height / 2 - y * scale))

    def drag(self, start, end):
        canvas = self.window.canvas
        a, b = self.at(*start), self.at(*end)
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=a)
        for step in range(1, 11):
            QTest.mouseMove(canvas, a + (b - a) * step / 10)
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=b)
        self.window.timer.stop()

    def test_dragging_a_shape_changes_only_its_coordinates(self):
        self.window.canvas.set_cartesian_grid_step_value(0.5)
        for times in (1, 2):
            x = (times - 1) * 0.5
            self.drag((x + 0.5, 0.5), (x + 1, 0.5))
            lines = self.window.editor.toPlainText().split("\n")
            self.assertEqual(lines[1:], self.CODE.split("\n")[1:])
            self.assertEqual(lines[0], f"\\draw ({times * 0.5:g},0) rectangle ({2 + times * 0.5:g},1);")

    def test_the_delete_key_removes_the_selected_line_only(self):
        QTest.mouseClick(self.window.canvas, Qt.MouseButton.LeftButton, pos=self.at(0.5, 0.5))
        QTest.keyClick(self.window.canvas, Qt.Key.Key_Delete)
        self.assertEqual(self.window.editor.toPlainText(), self.CODE.split("\n", 1)[1])


if __name__ == "__main__":
    unittest.main()
