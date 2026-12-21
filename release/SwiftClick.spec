# Build on each target OS. Windows -> exe folder; macOS -> application bundle.
# Run from the repository root: python -m PyInstaller --noconfirm release/SwiftClick.spec
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
# Bundled files keep their place under swift_click/resources (see swift_click/core/paths.py).
DATAS = [
    ('VERSION', 'swift_click/resources'),
    ('swift_click/resources/product.json', 'swift_click/resources'),
    ('swift_click/resources/panel.html', 'swift_click/resources'),
    ('swift_click/resources/locales/*.json', 'swift_click/resources/locales'),
    # Every picture: controller drawings, riding app logos, app icon.
    ('swift_click/resources/assets/*.png', 'swift_click/resources/assets'),
    ('swift_click/resources/assets/app.ico', 'swift_click/resources/assets'),
    ('swift_click/resources/assets/help/*.png', 'swift_click/resources/assets/help'),
]

# Qt's own French words (OK, Annuler, Copier…), beside the app's texts.
from PySide6.QtCore import QLibraryInfo
DATAS.append((str(Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)) / 'qtbase_fr.qm'),
              'swift_click/resources/locales'))

if sys.platform=='win32':
    import comtypes.client
    comtypes.client.GetModule('UIAutomationCore.dll')

a = Analysis([str(ROOT / 'swift_click' / '__main__.py')], pathex=[str(ROOT)], binaries=[],
             datas=[(str(ROOT / source), target) for source, target in DATAS],
             hiddenimports=collect_submodules('zeroconf') + (['Quartz', 'AppKit', 'ApplicationServices'] if sys.platform == 'darwin' else []), hookspath=[],
             excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
                       # Qt Multimedia's hook would add these; the capture code uses none of them.
                       'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtMultimediaWidgets'], noarchive=False)
if sys.platform == 'win32':
    import PySide6
    qt_dir = Path(PySide6.__file__).parent
    # Python and Qt wheels may ship different VC runtime versions. The
    # bootloader loads the root copies first: use Qt's newer set consistently.
    runtime_names = {'VCRUNTIME140.dll', 'VCRUNTIME140_1.dll',
                     'MSVCP140.dll', 'MSVCP140_1.dll', 'MSVCP140_2.dll'}
    available = {name: qt_dir / name for name in runtime_names if (qt_dir / name).exists()}
    a.binaries = [entry for entry in a.binaries if entry[0].upper() not in {name.upper() for name in available}]
    a.binaries += [(name, str(path), 'BINARY') for name, path in available.items()]
    # Qt uses the Windows system ICU API. A different icuuc.dll on the build
    # machine's PATH (e.g. Poppler/Conda) has incompatible versioned exports.
    # Leave this OS library to Windows instead of redistributing that DLL.
    a.binaries = [entry for entry in a.binaries if Path(entry[0]).name.lower() != 'icuuc.dll']
    # PySide6-Addons (Qt Multimedia) also brings Qt's virtual keyboard input plugin,
    # which pulls in Qt Quick and QML (about 15 MB). Swift Click uses none of them.
    unused = ('qt6virtualkeyboard', 'qtvirtualkeyboardplugin', 'qt6quick', 'qt6qml', 'qt6opengl.dll')
    a.binaries = [entry for entry in a.binaries if not Path(entry[0]).name.lower().startswith(unused)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='SwiftClick',
          debug=False, strip=False, upx=False, console=False,
          version=str(ROOT / 'build/windows-version.txt') if sys.platform == 'win32' else None,
          manifest=str(ROOT / 'release/windows/windows.manifest') if sys.platform == 'win32' else None,
          target_arch='arm64' if sys.platform == 'darwin' else None,
          icon=str(ROOT / 'swift_click/resources/assets' / ('app.ico' if sys.platform == 'win32' else 'app-mark.png')))
if sys.platform=='win32':
    helper=Analysis([str(ROOT / 'swift_click/system/browser_worker.py')],pathex=[str(ROOT)],binaries=[],datas=[],hiddenimports=['comtypes.gen.UIAutomationClient'],hookspath=[],excludes=['PySide6'],noarchive=False)
    helper.binaries=[entry for entry in helper.binaries if entry[0].upper() not in {name.upper() for name in available} and Path(entry[0]).name.lower() not in {'icuuc.dll','uiautomationcore.dll','ole32.dll','oleaut32.dll'}]
    helper_pyz=PYZ(helper.pure)
    helper_exe=EXE(helper_pyz,helper.scripts,[],exclude_binaries=True,name='SwiftClickAccess',debug=False,strip=False,upx=False,console=True,
                   version=str(ROOT / 'build/windows-version.txt'),manifest=str(ROOT / 'release/windows/windows.manifest'),icon=str(ROOT / 'swift_click/resources/assets/app.ico'))
    coll=COLLECT(exe,helper_exe,a.binaries,helper.binaries,a.datas,helper.datas,strip=False,upx=False,name='SwiftClick')
else:
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='SwiftClick')
if sys.platform == 'darwin':
    app = BUNDLE(coll, name='Swift Click.app', bundle_identifier='app.swiftclick.desktop',
                 icon=str(ROOT / 'swift_click/resources/assets/app-mark.png'),
                 info_plist={
                     'LSMinimumSystemVersion': '13.0',
                     'LSApplicationCategoryType': 'public.app-category.healthcare-fitness',
                     'CFBundleShortVersionString': (ROOT / 'VERSION').read_text().strip(),
                     'CFBundleVersion': '1',
                     'NSBluetoothAlwaysUsageDescription': 'Swift Click reads your Zwift Click buttons to control MyWhoosh.',
                     'NSLocalNetworkUsageDescription': 'Swift Click announces a controller on your local network so MyWhoosh can find it.',
                     'NSAppleEventsUsageDescription': 'Swift Click selects the browser tab of your video or music site.',
                     'NSBonjourServices': ['_openbikecontrol._tcp'],
                     'NSHighResolutionCapable': True,
                 })
