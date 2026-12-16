"""Asks GitHub for the latest zTikz release and tells the user if it is newer than this one.
Nothing is downloaded or installed: the user gets a link to the download page."""
import json
import re

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest, QSslSocket
from PyQt6.QtWidgets import QMessageBox

from zTikz import __version__
from zTikz.utils.translations import tr

LATEST_RELEASE_API = "https://api.github.com/repos/paulomarconi/zTikz/releases/latest"
DOWNLOAD_PAGE = "https://github.com/paulomarconi/zTikz/releases/latest"
TIMEOUT_MS = 10_000


def parse_version(text):
    """'v1.2.3' -> (1, 2, 3); None if it isn't a version number."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(text).strip())
    if not match:
        return None
    numbers = [int(n) for n in match.group(1).split(".")]
    while numbers and numbers[-1] == 0:         # 1.2 and 1.2.0 are the same version
        numbers.pop()
    return tuple(numbers)


def use_system_tls():
    """Use the secure connections built into Windows and macOS instead of OpenSSL. Qt would load
    whichever OpenSSL it finds on PATH, and next to the one Python uses that crashes the program."""
    for backend in ("schannel", "securetransport"):
        if backend in QSslSocket.availableBackends():
            QSslSocket.setActiveBackend(backend)
            return


def check_for_updates(window, at_startup=False):
    """Check in the background. At startup only a new version is worth interrupting the user;
    when asked from the menu, always say how it went."""
    if getattr(window, '_update_reply', None) is not None:
        return                                  # a check is already running
    if not hasattr(window, '_network'):
        use_system_tls()
        window._network = QNetworkAccessManager(window)
    request = QNetworkRequest(QUrl(LATEST_RELEASE_API))
    request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, f"zTikz/{__version__}")
    request.setRawHeader(b"Accept", b"application/vnd.github+json")
    request.setTransferTimeout(TIMEOUT_MS)
    reply = window._network.get(request)
    window._update_reply = reply

    def finished():
        window._update_reply = None
        reply.deleteLater()
        if getattr(window, '_closing', False):
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        ok = reply.error() == QNetworkReply.NetworkError.NoError
        _show_result(window, at_startup, status, bytes(reply.readAll()) if ok else b"", reply.errorString())

    reply.finished.connect(finished)


def _show_result(window, at_startup, status, body, error):
    title = tr("Check for Updates")
    latest = None
    if status == 200:
        try:
            latest = str(json.loads(body)["tag_name"]).lstrip("v")
        except (ValueError, KeyError, TypeError):
            pass

    if latest is not None and parse_version(latest) is not None:
        if parse_version(latest) > parse_version(__version__):
            _offer_update(window, at_startup, title, latest)
        elif not at_startup:
            QMessageBox.information(window, title, tr("You have the latest version ({version}).").format(version=__version__))
    elif at_startup:
        return
    elif status == 404:
        QMessageBox.information(
            window, title, tr("No version has been published yet. You have version {version}.").format(version=__version__))
    else:
        QMessageBox.warning(window, title, tr("Could not check for updates:") + f" {error}")


def _offer_update(window, at_startup, title, latest):
    if at_startup and window.settings.value('skipped_version', '') == latest:
        return
    box = QMessageBox(QMessageBox.Icon.Information, title,
                      tr("zTikz {latest} is available. You have version {version}.").format(
                          latest=latest, version=__version__), parent=window)
    download = box.addButton(tr("Open download page"), QMessageBox.ButtonRole.AcceptRole)
    skip = box.addButton(tr("Skip this version"), QMessageBox.ButtonRole.DestructiveRole) if at_startup else None
    box.addButton(tr("Later"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is download:
        QDesktopServices.openUrl(QUrl(DOWNLOAD_PAGE))
    elif skip is not None and box.clickedButton() is skip:
        window.settings.setValue('skipped_version', latest)
