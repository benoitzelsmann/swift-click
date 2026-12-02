"""Generate Windows executable metadata from the single product version."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def version_tuple(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("VERSION doit contenir trois nombres, par exemple 0.15.0")
    parts = tuple(map(int, version.split(".")))
    if any(part > 65535 for part in parts):
        raise ValueError("Composant de version supérieur à 65535")
    return (*parts, 0)


def prepare():
    version = (ROOT / "VERSION").read_text().strip()
    numbers = version_tuple(version)
    # PyInstaller reads this as a VSVersionInfo expression, not application code.
    resource = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers!r}, prodvers={numbers!r},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'Swift Click'),
    StringStruct('FileVersion', {version!r}),
    StringStruct('ProductName', 'Swift Click'),
    StringStruct('ProductVersion', {version!r}),
    StringStruct('InternalName', 'SwiftClick'),
    StringStruct('OriginalFilename', 'SwiftClick.exe')
  ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build" / "windows-version.txt").write_text(resource, encoding="utf8")


if __name__ == "__main__":
    prepare()
