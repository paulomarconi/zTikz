"""What zTikz remembers between sessions, its Spanish texts and the update check."""
import ast
import glob
import http.server
import json
import os
import string
import sys
import threading
import unittest
from unittest import mock

from PyQt6.QtGui import QDesktopServices
from PyQt6.QtNetwork import QSslSocket
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox

import qt_support
from qt_support import ROOT, WindowTestCase

from zTikz import __version__
from zTikz import main as app_main
from zTikz.utils import translations, updates
from zTikz.utils.updates import check_for_updates, parse_version

SPANISH = translations.TRANSLATIONS["Español"]


def app_sources():
    for path in glob.glob(os.path.join(ROOT, "zTikz", "**", "*.py"), recursive=True):
        if os.sep + "antlr" + os.sep not in path:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, ROOT), f.read()


class RestartCase(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.window.settings.clear()
        self.addCleanup(self.window.settings.clear)
        self.addCleanup(translations.set_language, "English")

    def open_window(self):
        window = app_main.main_window()
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        window.editor.document().setModified(False)
        window.close()


class LayoutTests(RestartCase):
    def test_size_and_panels_come_back(self):
        first = self.open_window()
        first.show()
        first.wait_for_compile()    # the "Compiling..." bar takes space from the panels
        first.resize(790, 620)      # fits the 800x800 screen of the headless tests
        first.left_tabs.setCurrentIndex(1)
        first.toggle_left_panel(1)
        first.main_splitter.setSizes([210, 400, 180])
        first.editor_output_splitter.setSizes([250, 350])
        QTest.qWait(50)
        size = first.size()
        panels, editor = first.main_splitter.sizes(), first.editor_output_splitter.sizes()
        self.close_window(first)

        second = self.open_window()
        second.show()
        second.wait_for_compile()
        QTest.qWait(50)
        self.assertEqual(second.size(), size)
        self.assertEqual(second.left_tabs.currentIndex(), 1)
        for before, after in zip(panels + editor, second.main_splitter.sizes() + second.editor_output_splitter.sizes()):
            self.assertAlmostEqual(before, after, delta=3)

    def test_a_closed_left_panel_stays_closed(self):
        first = self.open_window()
        first.show()
        self.close_window(first)
        second = self.open_window()
        second.show()
        self.assertLess(second.left_tabs.width(), 100)

    def test_damaged_settings_are_ignored(self):
        for key, value in (("window_geometry", "x"), ("main_panels", "1 two 3"), ("editor_panels", "0 0"), ("left_panel_tab", "99")):
            self.window.settings.setValue(key, value)
        self.open_window().show()


class AutoCompileTests(RestartCase):
    def test_button_and_menu_item_stay_in_step(self):
        window = self.open_window()
        for control in (window.auto_compile_button, window.auto_compile_action) * 2:
            control.toggle()
            self.assertEqual(window.auto_compile_button.isChecked(), window.auto_compile_enabled)
            self.assertEqual(window.auto_compile_action.isChecked(), window.auto_compile_enabled)
        self.assertTrue(window.auto_compile_enabled)

    def test_the_choice_survives_a_rebuilt_menu_and_a_restart(self):
        from zTikz.ui.menu import create_menu
        window = self.open_window()
        window.auto_compile_button.toggle()
        window.setMenuBar(create_menu(window))          # what a change of language does
        self.assertFalse(window.auto_compile_action.isChecked())
        window.auto_compile_action.toggle()
        self.assertTrue(window.auto_compile_button.isChecked())
        window.auto_compile_action.toggle()

        again = self.open_window()
        self.assertFalse(again.auto_compile_enabled)
        self.assertFalse(again.auto_compile_button.isChecked())
        self.assertFalse(again.auto_compile_action.isChecked())


class LanguageTests(RestartCase):
    def test_language_is_remembered(self):
        self.window.settings.setValue("language", "Español")
        window = self.open_window()
        self.assertEqual(window.save_preamble_button.text(), "Guardar preámbulo")
        self.assertEqual(window.zoom_label.text(), "Zoom")
        self.assertIn("Bienvenido", window.output.toPlainText())
        self.assertEqual(window.snippets_tree.topLevelItem(1).text(0), "Colores")

    def test_changing_the_language_updates_the_open_window(self):
        window = self.open_window()
        translations.set_language("Español")
        window.retranslateUi()
        self.assertEqual(window.cartesian_grid_label.text(), "Cuadrícula cartesiana")
        self.assertIn("Nuevo archivo TikZ", window.windowTitle())
        box = QMessageBox(QMessageBox.Icon.Question, "", "", QMessageBox.StandardButton.Save)
        self.assertIn("Guardar", box.button(QMessageBox.StandardButton.Save).text())

    def test_every_text_has_a_spanish_version(self):
        texts = set()
        for _name, source in app_sources():
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and isinstance(node.args[0], ast.Constant):
                    texts.add(node.args[0].value)
        with open(os.path.join(ROOT, "zTikz", "resources", "snippets.json"), encoding="utf-8") as f:
            texts.update(json.load(f))
        self.assertEqual(sorted(texts - set(SPANISH)), [])

    def test_translations_keep_their_placeholders(self):
        def fields(text):
            return sorted(name for _, name, _, _ in string.Formatter().parse(text) if name)
        for english, spanish in SPANISH.items():
            self.assertEqual(fields(english), fields(spanish), english)


class OutputPanelTests(WindowTestCase):
    def test_it_stays_bounded(self):
        for i in range(3000):
            self.window.output.appendPlainText(f"line {i}")
        self.assertLessEqual(self.window.output.blockCount(), 2000)
        self.assertTrue(self.window.output.toPlainText().endswith("line 2999"))


class ResourcePathTests(unittest.TestCase):
    def test_resources_are_not_reached_through_a_sibling_folder(self):
        # "ui/../resources" fails on Linux and macOS in a packaged app, where ui/ doesn't exist
        for name, source in app_sources():
            self.assertNotRegex(source, r"'\.\.', 'resources'", name)


class FakeGitHub(http.server.BaseHTTPRequestHandler):
    status, body, requests = 200, b"", []

    def do_GET(self):
        FakeGitHub.requests.append(self.headers.get("User-Agent"))
        self.send_response(FakeGitHub.status)
        self.end_headers()
        self.wfile.write(FakeGitHub.body)

    def log_message(self, *args):
        pass


class UpdateCheckTests(RestartCase):
    def setUp(self):
        super().setUp()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}/latest"
        FakeGitHub.requests.clear()
        self.boxes = []
        for kind in ("information", "warning"):
            patcher = mock.patch.object(QMessageBox, kind, lambda w, title, text, k=kind: self.boxes.append((k, text)))
            patcher.start()
            self.addCleanup(patcher.stop)

    def check(self, status=200, tag=None, body=None, at_startup=False, press=None, url=None):
        FakeGitHub.status = status
        FakeGitHub.body = body if body is not None else json.dumps({"tag_name": tag}).encode()
        self.boxes.clear()

        def fake_exec(box):
            self.boxes.append(("offer", box.text()))
            self.buttons = [b.text() for b in box.buttons()]
            if press:
                next(b for b in box.buttons() if b.text() == press).click()
            return 0

        with mock.patch.object(updates, "LATEST_RELEASE_API", url or self.url), \
                mock.patch.object(QMessageBox, "exec", fake_exec), \
                mock.patch.object(QDesktopServices, "openUrl") as open_url:
            check_for_updates(self.window, at_startup)
            for _ in range(500):
                if self.window._update_reply is None:
                    break
                QTest.qWait(20)
            self.assertIsNone(self.window._update_reply)
        self.opened = [call[0][0].toString() for call in open_url.call_args_list]
        return self.boxes

    def test_new_version_is_offered_with_a_link(self):
        for at_startup in (False, True):
            [(kind, text)] = self.check(tag="v99.1.0", at_startup=at_startup, press="Open download page")
            self.assertEqual(kind, "offer")
            self.assertIn("99.1.0", text)
            self.assertIn(__version__, text)
            self.assertEqual(self.opened, [updates.DOWNLOAD_PAGE])

    def test_later_opens_nothing(self):
        self.check(tag="v99.1.0", press="Later")
        self.assertEqual(self.opened, [])

    def test_no_news_is_only_mentioned_when_asked(self):
        for answer, expected in (({"tag": "v" + __version__}, "latest version"), ({"tag": "v0.1"}, "latest version"),
                                 ({"status": 404, "body": b"{}"}, "published yet"), ({"status": 500}, "Could not check"),
                                 ({"body": b"not json"}, "Could not check"), ({"body": b"[]"}, "Could not check"),
                                 ({"url": "http://127.0.0.1:9/"}, "Could not check")):
            [(_, text)] = self.check(**answer)
            self.assertIn(expected, text)
            self.assertEqual(self.check(**answer, at_startup=True), [], answer)

    def test_a_skipped_version_is_not_offered_again_at_startup(self):
        self.check(tag="v99.1.0", at_startup=True, press="Skip this version")
        self.assertEqual(self.check(tag="v99.1.0", at_startup=True), [])
        self.assertEqual(len(self.check(tag="v99.1.0")), 1)                     # asked for: always answer
        self.assertEqual(len(self.check(tag="v99.2.0", at_startup=True)), 1)    # a newer one

    @unittest.skipUnless(sys.platform in ("win32", "darwin"), "Linux uses the system's OpenSSL")
    def test_openssl_is_never_mixed_with_pythons(self):
        # Two OpenSSL versions in one process crash it on the first https request
        self.check(tag="v1.0.0")
        self.assertIn(QSslSocket.activeBackend(), ("schannel", "securetransport"))

    def test_the_request_only_identifies_the_program(self):
        self.check(tag="v1.0.0")
        self.assertEqual(FakeGitHub.requests, [f"zTikz/{__version__}"])

    def test_version_comparison(self):
        self.assertGreater(parse_version("v1.10.0"), parse_version("1.9.9"))
        self.assertEqual(parse_version("1.2"), parse_version("v1.2.0"))
        self.assertIsNone(parse_version("nightly"))

    def test_startup_option_decides_whether_main_checks(self):
        for enabled in (True, False):
            with mock.patch.object(app_main, "QApplication") as qapp, mock.patch.object(app_main, "main_window") as window, \
                    mock.patch.object(app_main, "register_with_windows"), mock.patch.object(app_main, "check_for_updates") as check, \
                    mock.patch.object(app_main.sys, "argv", ["ztikz"]), mock.patch.object(app_main.sys, "excepthook"), \
                    self.assertRaises(SystemExit):
                qapp.return_value.arguments.return_value = ["ztikz"]
                qapp.return_value.exec.return_value = 0
                window.return_value._check_updates_on_startup = enabled
                app_main.main()
            self.assertEqual(check.call_count, int(enabled))

    def test_startup_option_is_remembered_and_off_by_default(self):
        self.assertFalse(self.open_window()._check_updates_on_startup)
        self.window.settings.setValue("check_updates_on_startup", True)
        self.assertTrue(self.open_window()._check_updates_on_startup)


if __name__ == "__main__":
    unittest.main()
