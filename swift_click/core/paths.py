"""Where Swift Click reads its bundled resources and writes per-user data.

Resources live in swift_click/resources, and PyInstaller keeps the same layout
inside the frozen runtime, so one path works from source and when installed.
User data stays outside the application folder.
"""
import os
import sys
from functools import cache
from pathlib import Path

from platformdirs import user_config_path, user_log_path

PACKAGE = Path(__file__).resolve().parents[1]
RESOURCES = PACKAGE / "resources"


def resource(*parts):
    """A file shipped with the app (icons, translations, product.json, panel.html)."""
    return RESOURCES.joinpath(*parts)


def version():
    """Installed builds carry VERSION in their resources; a source checkout reads the repository's."""
    for path in (RESOURCES / "VERSION", PACKAGE.parent / "VERSION"):
        if path.is_file():
            return path.read_text().strip()
    raise FileNotFoundError("VERSION")


def install_root():
    """The frozen runtime folder, or the repository root when running from source."""
    return Path(sys._MEIPASS) if getattr(sys, "frozen", False) else PACKAGE.parent


def config_dir():
    path = Path(os.environ["SWIFT_CLICK_DATA_DIR"]) if os.environ.get("SWIFT_CLICK_DATA_DIR") else user_config_path("SwiftClick", appauthor=False)
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir():
    path = config_dir() / "logs" if os.environ.get("SWIFT_CLICK_DATA_DIR") else user_log_path("SwiftClick", appauthor=False)
    path.mkdir(parents=True, exist_ok=True)
    return path


@cache
def store_package():
    """True when Windows runs this copy from its MSIX package (Microsoft Store install).

    Store copies are updated by the Store: they must not send people to the GitHub
    installer, which would add a second, separate installation.
    """
    if sys.platform != "win32":
        return False
    import ctypes
    length = ctypes.c_uint32(0)
    # ERROR_INSUFFICIENT_BUFFER (122) with a package identity,
    # APPMODEL_ERROR_NO_PACKAGE (15700) without one.
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != 15700
