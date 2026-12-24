"""Check the frozen payload and record hashes for the distributable installer."""
import argparse
import hashlib
import json
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def payload_check():
    """Verify dist/SwiftClick after PyInstaller, without the installer (CI on every push)."""
    verify_payload(ROOT / "dist" / "SwiftClick", (ROOT / "VERSION").read_text().strip())
    print("Payload verified")


def verify_payload(directory, version):
    resources = "_internal/swift_click/resources"
    required = ["SwiftClick.exe", "SwiftClickAccess.exe", f"{resources}/VERSION", f"{resources}/product.json",
                f"{resources}/locales/fr.json", f"{resources}/locales/qtbase_fr.qm", "_internal/python312.dll",
                f"{resources}/assets/app.ico", f"{resources}/panel.html",
                *(f"{resources}/assets/{image.name}"
                  for image in sorted((ROOT / "swift_click/resources/assets").glob("*.png"))),
                *(f"{resources}/assets/help/{image.name}"
                  for image in sorted((ROOT / "swift_click/resources/assets/help").glob("*.png"))),
                "_internal/PySide6/Qt6Core.dll",
                "_internal/PySide6/plugins/platforms/qwindows.dll",
                "_internal/VCRUNTIME140.dll", "_internal/MSVCP140.dll"]
    missing = [name for name in required if not (directory / name).is_file()]
    if missing:
        raise ValueError(f"Paquet incomplet : {', '.join(missing)}")
    if (directory / resources / "VERSION").read_text().strip() != version:
        raise ValueError("Le paquet ne correspond pas à VERSION")
    retired = {"swiftclickbridge.exe", "edge-youtube", "browser-release.json",
               "swift_click.app.swiftclick.bridge.json", "icuuc.dll"}
    if any(path.name.lower() in retired for path in directory.rglob("*")):
        raise ValueError("Composant retiré présent dans le paquet")
    with (directory / "SwiftClick.exe").open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise ValueError("Exécutable Windows invalide")
        stream.seek(0x3C)
        stream.seek(struct.unpack("<I", stream.read(4))[0])
        if stream.read(6) != b"PE\0\0\x64\x86":
            raise ValueError("L’exécutable doit être Windows x64")
    verify_manifest(directory / "SwiftClick.exe")


def verify_manifest(executable):
    import pefile
    pe = pefile.PE(str(executable), fast_load=True)
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        manifests = [entry for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries if entry.id == 24]
        for manifest in manifests:
            for resource in manifest.directory.entries:
                for language in resource.directory.entries:
                    data = language.data.struct
                    root = ET.fromstring(pe.get_data(data.OffsetToData, data.Size))
                    dpi = root.find(".//{http://schemas.microsoft.com/SMI/2016/WindowsSettings}dpiAwareness")
                    privilege = root.find(".//{urn:schemas-microsoft-com:asm.v3}requestedExecutionLevel")
                    if dpi is not None and dpi.text == "PerMonitorV2" and privilege is not None and privilege.get("level") == "asInvoker":
                        return
        raise ValueError("The executable must declare PerMonitorV2 DPI and run without elevation")
    finally:
        pe.close()


def record(signed=False):
    version = (ROOT / "VERSION").read_text().strip()
    directory = ROOT / "dist"
    verify_payload(directory / "SwiftClick", version)
    installer = directory / f"SwiftClick-{version}-Setup.exe"
    digest = sha256(installer)
    manifest = {"version": version, "platform": "windows-x64",
                "minimum_os": "Windows 10 22H2 (19045)", "signed": signed,
                "installer": installer.name, "size_bytes": installer.stat().st_size,
                "sha256": digest}
    (directory / f"SwiftClick-{version}-release.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    (directory / f"SwiftClick-{version}-SHA256SUMS.txt").write_text(
        f"{digest}  {installer.name}\n", encoding="utf8", newline="\n")
    print(f"Paquet vérifié : {installer.name} ({installer.stat().st_size:,} octets)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--signed", action="store_true")
    parser.add_argument("--payload-only", action="store_true", help="check dist/SwiftClick only")
    options = parser.parse_args()
    if options.payload_only:
        payload_check()
    else:
        record(options.signed)
