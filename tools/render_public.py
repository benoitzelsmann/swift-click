"""Render shareable UI examples (English by default) without using personal settings or input."""
import argparse
import copy
import ctypes
import json
import os
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def executable_icon(path):
    """Read the app icon even when Qt's offscreen platform has no shell icon provider."""
    from PySide6.QtGui import QIcon, QImage, QPixmap

    extract = ctypes.WinDLL("shell32").ExtractIconExW
    extract.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.HICON),
                        ctypes.POINTER(wintypes.HICON), wintypes.UINT]
    extract.restype = wintypes.UINT
    destroy = ctypes.WinDLL("user32").DestroyIcon
    destroy.argtypes = [wintypes.HICON]
    destroy.restype = wintypes.BOOL
    handle = wintypes.HICON()
    extract(str(path), 0, ctypes.byref(handle), None, 1)
    if not handle.value:
        raise RuntimeError(f"Could not read the executable icon from {path.name}")
    try:
        image = QImage.fromHICON(handle.value)
        if image.isNull():
            raise RuntimeError(f"Could not render the executable icon from {path.name}")
        return QIcon(QPixmap.fromImage(image))
    finally:
        destroy(handle)


parser=argparse.ArgumentParser()
parser.add_argument('--controller-config',type=Path)
parser.add_argument('--real-config',type=Path,help='Use these routines, applications and positions (previews removed)')
parser.add_argument('--output',type=Path,default=ROOT/'docs/images')
parser.add_argument('--language',choices=('en','fr'),default='en',help='Interface language, and of the example names')
args=parser.parse_args()
# Example content a French rider would have typed (the Microsoft Store listing in French).
NAMES={'Skip ad':'Passer la pub','Skip ad and return':'Passer la pub et revenir',
       'Open YouTube and seek forward':'Ouvrir YouTube et avancer',
       'Training playlist - YouTube':'Playlist entraînement - YouTube',
       'Now playing - Deezer':'En écoute - Deezer'} if args.language=='fr' else {}
def localized(text): return NAMES.get(text,text)
os.environ['QT_QPA_PLATFORM']='offscreen'
with tempfile.TemporaryDirectory() as data:
    os.environ['SWIFT_CLICK_DATA_DIR']=data
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QColor, QFontDatabase, QIcon, QPainter, QPen
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from swift_click.app import MainWindow
    from swift_click.ui.desktop import (
        PAGE_BUTTONS,
        PAGE_CONTROLLER,
        PAGE_HELP,
        PAGE_MOUSE,
        PAGE_RIDING_APP,
        PAGE_ROUTINES,
        PAGE_SETTINGS,
        PAGE_WINDOWS,
        STYLE,
        show_page,
    )
    from swift_click.core.settings import validate
    from swift_click.ui.icons import _CACHE
    from swift_click.system.window_actions import Window
    # A neutral default capture folder: the renderer never shows the real Videos folder.
    patch('swift_click.system.screen_capture.default_folder',
          return_value=Path('C:/Users/Rider/Videos/Swift Click')).start()
    # An example network adapter: never the name and address of the machine that renders.
    from types import SimpleNamespace
    patch('swift_click.app.ifaddr.get_adapters',return_value=[SimpleNamespace(
        nice_name='Wi-Fi',ips=[SimpleNamespace(ip='192.168.1.20')])]).start()
    patch('swift_click.app.local_ip',return_value='192.168.1.20').start()
    qt=QApplication([])
    qt.setStyle('Fusion')
    qt.setStyleSheet(STYLE)
    for name in ('segoeui.ttf','segoeuib.ttf'):
        QFontDatabase.addApplicationFont(str(Path('C:/Windows/Fonts')/name))
    w=MainWindow(auto_start=False)
    w.timer.stop()
    # The first-run question about update checks is not part of the documentation pictures.
    w.preferences.setValue('updates/automatic',False)
    # MyWhoosh as last seen: it announces gears and Steer Left / Right only (0x18, 0x19).
    w.preferences.setValue('apps/mywhoosh/buttons','1,2,24,25')
    # Incyclist as last seen: gears, difficulty, next and previous interval (0x30, 0x31, 0x32, 0x36).
    w.preferences.setValue('apps/incyclist/buttons','1,2,48,49,50,54')
    w.update_consent.hide()
    w.change_language(args.language)
    cfg=w.controller.config
    point_id='c056ae84-8c21-4ec4-9d43-7b08bb185572'
    routine_id='f603c5cf-c63c-48c1-813e-5f77a950f54b'
    seek_id='453ff64c-678e-4763-94d0-afda3311adcc'
    browser=Window(2,'C:/Demo/msedge.exe',localized('Training playlist - YouTube'))
    cfg['windows']={'mywhoosh':{'name':'MyWhoosh','path':'C:/Demo/MyWhoosh.exe','title':'MyWhoosh'},
                    'video':dict(browser.identity(),name='YouTube',tab_match='YouTube')}
    cfg['window_roles']={'mywhoosh':'mywhoosh','video':'video'}
    cfg['positions'][point_id]={'name':localized('Skip ad'),'x':1680,'y':850,
        'screen':{'device':'DISPLAY2','identity':'demo-display','width':1920,'height':1080,'dpi_x':96,'dpi_y':96},
        'window':browser.identity(),'window_id':'video'}
    sample = QWidget()
    sample.setStyleSheet("background:#26384a")
    sample.resize(192,108)
    skip = QLabel("Skip ad  ›", sample)
    skip.setAlignment(Qt.AlignmentFlag.AlignCenter)
    skip.setStyleSheet("background:#172430;color:white;border:1px solid #6e7a86;border-radius:5px;font-weight:600")
    skip.setGeometry(105,65,78,30)
    sample_image = sample.grab()
    painter = QPainter(sample_image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#a7f3c7"),2))
    painter.drawEllipse(168,74,12,12)
    painter.end()
    preview = QByteArray()
    buffer = QBuffer(preview)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not sample_image.save(buffer, "JPEG"):
        raise RuntimeError("Could not render the example mouse preview")
    cfg['positions'][point_id]['preview'] = bytes(preview.toBase64()).decode("ascii")
    cfg['routines'][routine_id]={'name':localized('Skip ad and return'),'steps':[
        {'action':'activate','window_id':'video'},
        {'action':'click','window_id':'video','position_id':point_id}], 'return':True}
    cfg['routines'][seek_id]={'name':localized('Open YouTube and seek forward'),'steps':[
        {'action':'open','window_id':'video'},
        {'action':'seek_forward','window_id':'video'}],'return':False}
    maps={'y':{'short':'shift_up','long':'seek_forward','double':'junction_straight'},
          'b':{'short':'shift_down','long':'seek_back','double':'intensity_up'},
          'z':{'short':'volume_down','long':'media_previous','hold':'volume_down','double':'junction_left'},
          'a':{'short':'volume_up','long':'media_next','hold':'volume_up','double':'junction_right'},
          'plus':{'short':'media_play_pause','double':'volume_mute','long':{'action':'routine','routine_id':routine_id}}}
    for key,mapping in maps.items():
        cfg['buttons'][key].update(mapping)
        cfg['enabled'][key].update({kind:True for kind in mapping})
    if args.real_config:
        # The rider's own routines and destinations; captured screen previews never leave the PC.
        real=validate(json.loads(args.real_config.read_text(encoding='utf8')))
        for key in ('windows','window_roles','positions','routines'):
            cfg[key]=copy.deepcopy(real[key])
        for point in cfg['positions'].values():
            point.pop('preview',None)
        routine_id=next((ident for ident,r in cfg['routines'].items() if len(r['steps'])>1),next(iter(cfg['routines'])))
        point_id=next(iter(cfg['positions']),point_id)
        cfg['buttons']['plus']['long']={'action':'routine','routine_id':routine_id}
    w.controller.config=validate(cfg)
    w.controller.router.config=w.controller.config
    _CACHE[('app','C:/Demo/MyWhoosh.exe')]=QIcon(str(ROOT/'swift_click/resources/assets/mywhoosh.png'))
    installed_edge = Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)')) / 'Microsoft/Edge/Application/msedge.exe'
    _CACHE[('app',browser.path)]=executable_icon(installed_edge)
    for target in w.controller.config['windows'].values():
        name=Path(target['path']).name.casefold()
        if 'mywhoosh' in name:
            _CACHE[('app',target['path'])]=QIcon(str(ROOT/'swift_click/resources/assets/mywhoosh.png'))
        elif name=='msedge.exe':
            _CACHE[('app',target['path'])]=executable_icon(installed_edge)
    # Click, Di2 and MyWhoosh connected: the side rail shows all three in every picture.
    from demo_session import connect_app, connect_controllers
    connect_controllers(w)
    connect_app(w)
    w.load_bindings()
    w.mouse_page.reload(point_id)
    output=args.output
    output.mkdir(parents=True,exist_ok=True)
    w.show()
    # Pages are captured wide enough for their French header buttons and action pickers: below
    # about 1020 px the window clips them.
    def capture(name):
        size = (1060,800) if name == 'controller-buttons.png' else (1240,820) if name in ('mywhoosh-actions.png', 'incyclist-actions.png', 'media-actions.png', 'capture-actions.png') else (1100,720) if name in ('routines.png', 'routine-editor.png', 'windows.png', 'mouse-positions.png') else (900,760) if name == 'connections.png' else (1000,700) if name == 'riding-app.png' else (900,740) if name in ('languages.png', 'dark-appearance.png') else (900,820) if name == 'contact.png' else (900,640)
        w.resize(*size)
        w.refresh()
        # An action picker takes its height a moment after its group opens.
        QTest.qWait(100)
        if not w.grab().save(str(output/name)):
            raise RuntimeError('Could not save '+name)
    def capture_card(name):
        w.resize(1000,640)
        w.refresh()
        qt.processEvents()
        scroll=w.pages.currentWidget()
        card=w.capture_settings
        # Just the card, with the same margin above and below it.
        w.resize(1000,640-scroll.viewport().height()+card.height()+48)
        w.refresh()
        qt.processEvents()
        top=card.mapTo(scroll.widget(),card.rect().topLeft()).y()
        scroll.verticalScrollBar().setValue(max(0,top-24))
        qt.processEvents()
        if not w.grab().save(str(output/name)):
            raise RuntimeError('Could not save '+name)
        scroll.verticalScrollBar().setValue(0)
    windows=[Window(1,'C:/Demo/MyWhoosh.exe','MyWhoosh'),browser]
    with patch.object(w.controller.windows.native,'list',return_value=windows),patch('swift_click.system.mouse_controls.is_valid',return_value=True):
        for page,name in ((PAGE_BUTTONS,'controller-buttons.png'),(PAGE_WINDOWS,'windows.png'),(PAGE_MOUSE,'mouse-positions.png'),(PAGE_SETTINGS,'languages.png')):
            example=w.controller.config
            if page==PAGE_BUTTONS and args.controller_config:
                prepared=validate(json.loads(args.controller_config.read_text(encoding='utf8')))
                actual=copy.deepcopy(example)
                for key in ('buttons','enabled','positions','routines'):
                    actual[key]=copy.deepcopy(prepared[key])
                w.controller.config=validate(actual)
                w.load_bindings()
            show_page(w,page)
            if page==PAGE_MOUSE: w.mouse_page.reload(point_id)
            if page==PAGE_WINDOWS: w.windows_page.reload(next(iter(w.controller.config['windows'])) if args.real_config else 'video')
            capture(name)
            if page==PAGE_BUTTONS and args.controller_config:
                w.controller.config=example
                w.load_bindings()
        show_page(w,PAGE_ROUTINES)
        w.routines_page.reload(routine_id)
        capture('routines.png')
        w.routines_page.reload(routine_id)
        w.routines_page.edit()
        w.routines_page.flow.setCurrentRow(1)
        w.routines_page.choose_action()
        capture('routine-editor.png')
        show_page(w,PAGE_BUTTONS)
        for key in ('a','z'):
            w.controller.config['buttons'][key]['hold']='none'
        w.bindings['plus','double'].click()
        w.editor.show_group('Media')
        capture('media-actions.png')
        w.editor.end_edit()
        # The Click alone on the junctions here, so that every badge names its button.
        hoods={key:w.controller.config['buttons'][key]['short'] for key in ('di2_left_hood','di2_right_hood')}
        for key in hoods: w.controller.config['buttons'][key]['short']='none'
        w.bindings['b','double'].click()
        w.editor.show_group('Riding app')
        w.editor.show_theme('Directions')
        capture('mywhoosh-actions.png')
        w.editor.end_edit()
        for key,action in hoods.items(): w.controller.config['buttons'][key]['short']=action
        # Screenshot, recording and the last 30 seconds; opening the group assigns nothing.
        w.bindings['y','double'].click()
        w.editor.show_group('Capture')
        capture('capture-actions.png')
        w.editor.end_edit()
        # The same picker with Incyclist chosen: its own configuration and the buttons it takes.
        from swift_click.ui.app_link import choose_app
        choose_app(w,'incyclist')
        connect_app(w,'incyclist','Incyclist',(1,2,48,49,50,54))
        w.bindings['b','double'].click()
        w.editor.show_group('Riding app')
        capture('incyclist-actions.png')
        w.editor.end_edit()
        choose_app(w,'mywhoosh')
        connect_app(w)
        # Settings, scrolled to the Screenshots and recordings card.
        show_page(w,PAGE_SETTINGS)
        w.capture_settings.load()
        capture_card('capture-settings.png')
        # The Controller page: which controller, the Click card and its Advanced model choice.
        show_page(w,PAGE_CONTROLLER)
        capture('connections.png')
        # The Riding app page: MyWhoosh, TPV or Incyclist, and how to link the chosen one.
        show_page(w,PAGE_RIDING_APP)
        capture('riding-app.png')
        # Help: guides, feedback, community and the Ko-fi card.
        show_page(w,PAGE_HELP)
        capture('contact.png')
        w.change_appearance('dark')
        show_page(w,PAGE_SETTINGS)
        capture('dark-appearance.png')
    if w.tray: w.tray.hide()
    w.hide()
    print('Rendered 17 screenshots with isolated example data.')
