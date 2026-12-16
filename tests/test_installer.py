"""What the Windows installer relies on: one version number, opening a file given on the
command line, a sensible start folder, and names shared between the app and installer script."""
import io
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import qt_support
from qt_support import ROOT, WindowTestCase

import zTikz
from zTikz import main as app_main


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8-sig") as f:
        return f.read()


class VersionTests(unittest.TestCase):
    def test_the_version_is_written_in_one_place_only(self):
        self.assertRegex(zTikz.__version__, r"^\d+\.\d+\.\d+$")
        self.assertIn('version = {attr = "zTikz.__version__"}', read("pyproject.toml"))
        for parts in (("zTikz", "main.py"), ("zTikz", "ui", "menu.py"), ("zTikz.spec",),
                      ("installer", "zTikz.iss"), ("installer", "build.ps1")):
            self.assertNotIn(zTikz.__version__, read(*parts), parts)

    def test_command_line_prints_it(self):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["ztikz", "--version"]), redirect_stdout(out), \
                self.assertRaises(SystemExit):
            app_main.main()
        self.assertEqual(out.getvalue().strip(), f"zTikz version {zTikz.__version__}")


class InstallerScriptTests(unittest.TestCase):
    def test_names_shared_with_the_app_match(self):
        script, source = read("installer", "zTikz.iss"), read("zTikz", "main.py")
        for name in ("AppMutexName", "AppUserModelID"):
            value = re.search(rf'#define {name} "([^"]+)"', script).group(1)
            self.assertIn(f'"{value}"', source)

    def test_app_id_never_changes(self):
        # A different AppId would install a second copy instead of upgrading
        self.assertIn("AppId={{6E0B7C0D-6F0A-4B53-9C43-2D7F6A1E5B8C}", read("installer", "zTikz.iss"))


class SandboxTests(WindowTestCase):
    def test_tests_never_use_the_real_settings(self):
        self.assertIn("ztikz-test-sandbox-", self.window.settings.fileName())


class LoadFileTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(os.path.realpath(tmp.name), "a b á.tex")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\\draw (0,0) -- (1,1); % á")

    def test_loads_the_text_and_shows_its_folder(self):
        self.assertTrue(self.window.load_file(self.path))
        self.assertEqual(self.window.editor.toPlainText(), "\\draw (0,0) -- (1,1); % á")
        self.assertEqual(self.window.current_file_path, self.path)
        self.assertIn("a b á.tex", self.window.windowTitle())
        self.assertFalse(self.window.editor.document().isModified())
        self.assertEqual(self.window.path_combo.lineEdit().text(), os.path.dirname(self.path))

    def test_a_missing_file_is_reported_and_changes_nothing(self):
        self.window.load_file(self.path)
        self.assertFalse(self.window.load_file(self.path + ".nope"))
        self.assertEqual(self.window.current_file_path, self.path)
        self.assertIn("Could not open the file", self.window.output.toPlainText())

    def test_main_opens_the_file_given_on_the_command_line(self):
        app = qt_support.get_app()
        opened = []
        with mock.patch.object(app_main, "QApplication") as qapp, \
                mock.patch.object(app_main, "main_window") as window, \
                mock.patch.object(app_main, "register_with_windows"), \
                mock.patch.object(sys, "argv", ["ztikz", self.path]), self.assertRaises(SystemExit):
            qapp.return_value.arguments.return_value = ["ztikz", self.path]
            qapp.return_value.exec.return_value = 0
            window.return_value.load_file.side_effect = opened.append
            app_main.main()
        self.assertEqual(opened, [self.path])
        self.assertIsNotNone(app)


class StartFolderTests(WindowTestCase):
    def open_another(self):
        w = app_main.main_window()
        self.addCleanup(lambda: (w.editor.document().setModified(False), w.close()))
        return os.path.normcase(os.path.normpath(w.path_combo.lineEdit().text()))

    def setUp(self):
        super().setUp()
        self.addCleanup(self.window.settings.remove, "last_folder")

    def test_first_start_opens_the_home_folder(self):
        self.window.settings.remove("last_folder")
        self.assertEqual(self.open_another(), os.path.normcase(os.path.normpath(os.path.expanduser("~"))))

    def test_the_last_folder_is_remembered(self):
        folder = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(os.rmdir, folder)
        w = app_main.main_window()
        w._update_path_ui(folder)
        w.close()
        self.assertEqual(self.open_another(), os.path.normcase(folder))

    def test_a_folder_that_is_gone_falls_back_to_home(self):
        self.window.settings.setValue("last_folder", os.path.join(tempfile.gettempdir(), "gone-zz"))
        self.assertEqual(self.open_another(), os.path.normcase(os.path.normpath(os.path.expanduser("~"))))


if __name__ == "__main__":
    unittest.main()
