"""A save either works completely or leaves everything as it was, and no error closes the app."""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from PyQt6.QtWidgets import QMessageBox

import qt_support
from qt_support import ROOT, WindowTestCase, message_box_answers, save_dialog_returns

from zTikz import main as app_main
from zTikz.utils.functions import read_text_file, write_text_file


class SaveTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.path = os.path.join(self.dir, "drawing ñ.tex")
        self.window.editor.setPlainText("my work á")
        self.window.timer.stop()
        self.window.editor.document().setModified(True)
        self.window.current_file_path = None
        patcher = mock.patch.object(QMessageBox, "critical")
        self.error_box = patcher.start()
        self.addCleanup(patcher.stop)

    def assert_nothing_lost(self):
        self.assertEqual(self.window.editor.toPlainText(), "my work á")
        self.assertTrue(self.window.editor.document().isModified())
        self.error_box.assert_called_once()

    def test_a_good_save(self):
        self.window.current_file_path = self.path
        self.assertTrue(self.window.save_file())
        self.assertEqual(read_text_file(self.path), "my work á")
        self.assertFalse(self.window.editor.document().isModified())
        self.error_box.assert_not_called()
        self.assertEqual(os.listdir(self.dir), [os.path.basename(self.path)])     # no temporary files left

    def test_missing_folder(self):
        self.window.current_file_path = os.path.join(self.dir, "gone", "a.tex")
        self.assertFalse(self.window.save_file())
        self.assert_nothing_lost()

    def test_read_only_file_is_left_alone(self):
        write_text_file(self.path, "old")
        os.chmod(self.path, stat.S_IREAD)
        self.addCleanup(os.chmod, self.path, stat.S_IREAD | stat.S_IWRITE)
        self.window.current_file_path = self.path
        self.assertFalse(self.window.save_file())
        self.assert_nothing_lost()
        self.assertEqual(read_text_file(self.path), "old")

    @unittest.skipUnless(sys.platform == "win32", "only Windows locks open files")
    def test_file_locked_by_another_program(self):
        write_text_file(self.path, "old")
        self.window.current_file_path = self.path
        with open(self.path, encoding="utf-8"):
            self.assertFalse(self.window.save_file())
        self.assert_nothing_lost()
        self.assertEqual(read_text_file(self.path), "old")
        self.assertEqual(os.listdir(self.dir), [os.path.basename(self.path)])

    def test_failed_save_as_keeps_the_current_file(self):
        self.window.current_file_path = self.path
        with save_dialog_returns(os.path.join(self.dir, "gone", "b.tex")):
            self.assertFalse(self.window.save_as_file())
        self.assertEqual(self.window.current_file_path, self.path)
        self.assert_nothing_lost()

    def test_closing_is_aborted_when_the_save_fails(self):
        self.window.current_file_path = os.path.join(self.dir, "gone", "a.tex")
        with message_box_answers(QMessageBox.StandardButton.Save):
            self.assertFalse(self.window.confirm_discard_changes())
        self.assert_nothing_lost()


class UnexpectedErrorTests(WindowTestCase):
    def raise_and_report(self, message):
        try:
            raise ValueError(message)
        except ValueError:
            with mock.patch.object(sys, "__excepthook__"):
                app_main.report_unexpected_error(*sys.exc_info())

    def test_is_shown_once_in_the_output_panel(self):
        self.window.output.clear()
        for _ in range(3):
            self.raise_and_report("zz boom")
        self.assertEqual(self.window.output.toPlainText().count("ValueError: zz boom"), 1)

    def test_the_program_survives_an_error_in_a_button(self):
        """In a real process: without the hook PyQt aborts here."""
        script = (
            "import sys; sys.path.insert(0, 'tests'); import qt_support\n"
            "from PyQt6.QtCore import QTimer\n"
            "from PyQt6.QtWidgets import QApplication, QPushButton\n"
            "from zTikz import main as m\n"
            "real = m.main_window.show\n"
            "def show(window):\n"
            "    real(window)\n"
            "    button = QPushButton(window); button.clicked.connect(lambda: 1 / 0)\n"
            "    QTimer.singleShot(0, button.click)\n"
            "    def end():\n"
            "        print('ALIVE', 'ZeroDivisionError' in window.output.toPlainText()); QApplication.quit()\n"
            "    QTimer.singleShot(300, end)\n"
            "m.main_window.show = show\n"
            "sys.argv = ['ztikz']\n"
            "m.main()\n")
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertIn("ALIVE True", result.stdout, result.stderr)
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
