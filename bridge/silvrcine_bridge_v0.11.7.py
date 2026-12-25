"""
SilVRCine Bridge v0.11.4 (formerly Is3meo Bridge)
Marcelo Souza / Kumodot.art - 2026 // @Msouza3d
Support Marcelo Souza: https://ko-fi.com/msouza3d

Runs on the Windows PC. It opens the SilVRCine Stream Sender in a Chrome window driven by Playwright,
waits for the Quest with a fixed code, starts sharing the screen by itself when the Quest connects,
and turns the Quest's laser pointer / buttons into real mouse and keyboard input on Windows.

Setup: run install_bridge.bat once, then run_bridge.bat (or add_to_startup.bat to start with Windows).
"""
import asyncio
import ctypes
import glob
import json
import re
import os
import random
import subprocess
import sys
import threading
import time
import webbrowser
from ctypes import wintypes
from pathlib import Path

VERSION = '0.11.7'
CONFIG_VERSION = 5
HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / 'silvrcine_bridge_config.json'
OLD_CONFIG_PATH = HERE / 'is3meo_bridge_config.json'  # pre-0.11 name, copied over once
VM_RESTORE_PATH = HERE / 'voicemeeter_restore.json'  # mute states to put back if the Bridge was closed while linked
THUMBS_DIR = HERE / 'thumbs'            # cached library thumbnails
TUNING_DIR = HERE.parent / 'tuning'       # tuning values saved from the Quest (VR menu > Tuning > Save to PC)
PROFILES_DIR = HERE / 'profiles_user'   # button mappings made in the Button Mapping tab (shareable .json files)
DEFAULTS = {
    'code': None,                      # PC code (8 random letters/digits), created on first run
    'sender_url': 'https://kumodot.github.io/Is3meoVR/stream_sender/stream_sender_v0.9.10.html',
    'capture_source': 'Screen 1',       # title the browser auto-selects in the share picker (Edge: 'Screen 1')
    'audio_device': '',                 # recording device that carries the PC sound, e.g. 'VoiceMeeter Aux Output' ('' = share audio)
    'bitrate': 15000000,
    'stremio_path': '',                 # empty = auto detect, falls back to web.stremio.com
    'browser': 'msedge',                # msedge, chrome or chromium (Playwright's own). Separate profile, your daily browser is untouched
    # Apps the Quest can open. path '' = auto detect. profile = Quest control profile (profiles/<id>.json).
    'apps': [
        {'id': 'stremio', 'name': 'Stremio', 'path': '', 'profile': 'stremio', 'fullscreen_key': 'F11', 'type': 'app', 'args': ''},
        {'id': 'potplayer', 'name': 'PotPlayer', 'path': '', 'profile': 'potplayer', 'fullscreen_key': 'Enter', 'type': 'player', 'args': '"{file}"'},
        {'id': 'vlc', 'name': 'VLC', 'path': '', 'profile': 'vlc', 'fullscreen_key': '', 'type': 'player', 'args': '--fullscreen "{file}"'},
    ],
    # Media library shown in VR: categories with folders. Players (type 'player') open the picked file.
    'media': {'categories': [{'name': 'Movies', 'folders': []}, {'name': 'TV Shows', 'folders': []}, {'name': 'Misc', 'folders': []}],
              'default_player': 'potplayer'},
    # Posters / backdrops like Kodi: TMDB key (v3 key or v4 read token), optional fanart.tv key for richer backdrops
    'artwork': {'tmdb_key': '', 'fanart_key': '', 'language': 'en-US'},
    'auto_open_app': 'stremio',         # opened (or brought to front) when the Quest connects ('' = off)
    # PC speakers while the Quest is linked. 'off' = leave them alone (default).
    # 'voicemeeter' = mute these VoiceMeeter hardware outputs (0 = A1, 1 = A2, ...) and put them back on disconnect.
    'speaker_mute': {'mode': 'off', 'buses': []},
    'lan_only': True,                   # only accept a Quest on the same home network
    'config_version': CONFIG_VERSION,
}


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def load_config():
    cfg = dict(DEFAULTS)
    if not CONFIG_PATH.exists() and OLD_CONFIG_PATH.exists():
        # v0.11.0 rename: keep everything from the Is3meo Bridge config (the old file stays as a backup)
        CONFIG_PATH.write_text(OLD_CONFIG_PATH.read_text(encoding='utf-8'), encoding='utf-8')
        print('Config copied from', OLD_CONFIG_PATH.name)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding='utf-8')))
        except Exception as e:
            print('Config unreadable, using defaults:', e)
    if cfg.get('config_version', 1) < 2:
        # v0.1.0 configs: move to Edge and add the new keys, keep the code
        cfg['browser'] = 'msedge'
        cfg.pop('chrome_channel', None)
        cfg['config_version'] = CONFIG_VERSION
    if cfg.get('config_version', 1) < 3:
        # v0.2.0 configs: Edge names the monitor "Screen 1", newer sender page
        if cfg.get('capture_source') in (None, '', 'Entire screen'):
            cfg['capture_source'] = 'Screen 1'
        cfg['sender_url'] = DEFAULTS['sender_url']
        cfg['config_version'] = CONFIG_VERSION
    if cfg.get('config_version', 1) < 4:
        # v0.5.0 configs: apps was {id: path} + fullscreen_keys {id: key} -> list of app entries
        old_paths = cfg.get('apps') if isinstance(cfg.get('apps'), dict) else {}
        old_keys = cfg.pop('fullscreen_keys', {}) or {}
        apps = []
        for d in DEFAULTS['apps']:
            e = dict(d)
            e['path'] = old_paths.get(d['id'], '') or ''
            e['fullscreen_key'] = old_keys.get(d['id'], d['fullscreen_key'])
            apps.append(e)
        cfg['apps'] = apps
        cfg['sender_url'] = DEFAULTS['sender_url']
        cfg.pop('chrome_channel', None)
        cfg.pop('stremio_path', None)
        cfg['config_version'] = CONFIG_VERSION
    if cfg.get('config_version', 1) < 5:
        # v0.8.x: apps get a type (app / player) + open args, new media library block
        for e in cfg.get('apps') or []:
            d = next((x for x in DEFAULTS['apps'] if x['id'] == e.get('id')), None)
            e.setdefault('type', d['type'] if d else 'player')
            e.setdefault('args', d['args'] if d else '"{file}"')
        cfg['config_version'] = CONFIG_VERSION
    # Always follow the newest hosted sender page (the Bridge and the page ship together)
    if 'kumodot.github.io/Is3meoVR/stream_sender/' in (cfg.get('sender_url') or ''):
        cfg['sender_url'] = DEFAULTS['sender_url']
    for k, v in DEFAULTS.items():
        cfg.setdefault(k, v)
    code = str(cfg.get('code') or '')
    if not code.isalnum() or len(code) < 8:
        # Short codes can be guessed and the Bridge gives screen + mouse access: use 8 random characters
        cfg['code'] = ''.join(random.SystemRandom().choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(8))
        print(f"New PC code: {cfg['code']} (type it once on the Quest)")
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
    return cfg


# ---------------------------------------------------------------------------
# Windows input injection (SendInput)
# ---------------------------------------------------------------------------
user32 = ctypes.WinDLL('user32', use_last_error=True)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor DPI aware
except Exception:
    pass

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE = 0x0001, 0x8000
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wintypes.DWORD), ('wParamL', wintypes.WORD), ('wParamH', wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('u', _INPUTUNION)]


def _send(*items):
    arr = (INPUT * len(items))(*items)
    user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))


def _mouse(flags, dx=0, dy=0, data=0):
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
    return i


# Virtual key codes for the keys the Quest can send (profiles use these names)
VK = {
    'Escape': 0x1B, 'Enter': 0x0D, 'Space': 0x20, 'Backspace': 0x08, 'Tab': 0x09, 'Delete': 0x2E, 'Insert': 0x2D,
    'ArrowLeft': 0x25, 'ArrowUp': 0x26, 'ArrowRight': 0x27, 'ArrowDown': 0x28,
    'PageUp': 0x21, 'PageDown': 0x22, 'End': 0x23, 'Home': 0x24,
    'Equal': 0xBB, 'Minus': 0xBD, 'Comma': 0xBC, 'Period': 0xBE, 'Slash': 0xBF, 'Semicolon': 0xBA,
    'BracketLeft': 0xDB, 'BracketRight': 0xDD, 'Quote': 0xDE, 'Backquote': 0xC0,
    'MediaPlayPause': 0xB3, 'MediaNextTrack': 0xB0, 'MediaPrevTrack': 0xB1, 'MediaStop': 0xB2,
    'VolumeUp': 0xAF, 'VolumeDown': 0xAE, 'VolumeMute': 0xAD,
    'Shift': 0x10, 'Control': 0x11, 'Alt': 0x12, 'Meta': 0x5B,
    'Backslash': 0xDC, 'NumpadAdd': 0x6B, 'NumpadSubtract': 0x6D, 'NumpadMultiply': 0x6A, 'NumpadDivide': 0x6F,
    'NumpadDecimal': 0x6E, 'PrintScreen': 0x2C, 'Pause': 0x13, 'ContextMenu': 0x5D,
}
VK.update({f'Key{chr(c)}': c for c in range(ord('A'), ord('Z') + 1)})
VK.update({f'Digit{d}': 0x30 + d for d in range(10)})
VK.update({f'F{n}': 0x6F + n for n in range(1, 13)})
VK.update({f'Numpad{d}': 0x60 + d for d in range(10)})
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E}


def _key(vk, up=False):
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
    return i


BUTTONS = {0: (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
           1: (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
           2: (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)}


def move_to(x, y):
    # Absolute coords 0..65535 over the primary monitor (the captured "Entire screen")
    x = min(max(float(x), 0.0), 1.0)
    y = min(max(float(y), 0.0), 1.0)
    _send(_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, int(x * 65535), int(y * 65535)))


def save_tuning(data):
    """Quest tuning values -> tuning/silvrcine_tuning_latest.json (+ a dated copy), so they can become code defaults."""
    TUNING_DIR.mkdir(exist_ok=True)
    txt = json.dumps(data, indent=2)
    (TUNING_DIR / 'silvrcine_tuning_latest.json').write_text(txt, encoding='utf-8')
    (TUNING_DIR / time.strftime('silvrcine_tuning_%Y%m%d_%H%M%S.json')).write_text(txt, encoding='utf-8')
    print('Tuning saved:', TUNING_DIR / 'silvrcine_tuning_latest.json')


def handle_input(msg, cfg):
    """Messages from the Quest: move / down / up / click / wheel / key / cmd."""
    try:
        t = msg.get('t')
        if t == 'tuning':
            save_tuning(msg.get('data') or {})
            return
        if t == 'move':
            move_to(msg['x'], msg['y'])
        elif t in ('down', 'up'):
            d, u = BUTTONS.get(int(msg.get('b', 0)), BUTTONS[0])
            _send(_mouse(d if t == 'down' else u))
        elif t == 'click':
            d, u = BUTTONS.get(int(msg.get('b', 0)), BUTTONS[0])
            _send(_mouse(d), _mouse(u))
        elif t == 'wheel':
            _send(_mouse(MOUSEEVENTF_WHEEL, data=int(msg.get('d', 120))))
        elif t == 'key':
            vk = VK.get(msg.get('k'))
            if vk:
                mods = [VK[m] for m in (msg.get('mods') or []) if m in VK]
                seq = [_key(m) for m in mods] + [_key(vk), _key(vk, up=True)] + [_key(m, up=True) for m in reversed(mods)]
                _send(*seq)
        elif t == 'park':
            move_to(0.9995, 0.5)  # cursor out of the way (right edge) so players hide their UI
        elif t == 'cmd' and msg.get('c') == 'presence':
            # Headset taken off (or VR left): PC speakers back on; put on again: mute them again
            sm = cfg.get('speaker_mute') or {}
            if msg.get('on') and STATE['linked'] and sm.get('mode') == 'voicemeeter':
                VM.mute(sm.get('buses') or [])
            elif not msg.get('on'):
                VM.restore()
        elif t == 'cmd' and msg.get('c') == 'pcControl':
            STATE['pc_control'] = bool(msg.get('on'))
            print('PC control', 'on' if STATE['pc_control'] else 'off')
        elif t == 'cmd' and msg.get('c') in ('openStremio', 'openApp'):
            open_app(cfg, msg.get('app') or 'stremio')
    except Exception as e:
        print('Input error:', e, msg)


# ---------------------------------------------------------------------------
# Stremio launcher
# ---------------------------------------------------------------------------
def find_stremio(cfg):
    if cfg.get('stremio_path') and Path(cfg['stremio_path']).exists():
        return cfg['stremio_path']
    roots = [os.environ.get('LOCALAPPDATA', ''), os.environ.get('ProgramFiles', ''), os.environ.get('ProgramFiles(x86)', '')]
    for root in roots:
        if not root:
            continue
        for pattern in ('Programs/LNV/Stremio*/stremio.exe', 'Programs/Stremio*/stremio.exe', 'Stremio*/stremio.exe'):
            # Exactly stremio.exe: the folder also has stremio-runtime.exe (the background server, no window)
            hits = [h for h in glob.glob(os.path.join(root, pattern)) if Path(h).name.lower() == 'stremio.exe']
            if hits:
                return hits[0]
    return None


KNOWN_APPS = {
    'potplayer': [r'C:\Program Files\DAUM\PotPlayer\PotPlayerMini64.exe', r'C:\Program Files (x86)\DAUM\PotPlayer\PotPlayerMini.exe'],
    'vlc': [r'C:\Program Files\VideoLAN\VLC\vlc.exe', r'C:\Program Files (x86)\VideoLAN\VLC\vlc.exe'],
    'grayjay': [os.path.expandvars(r'%LOCALAPPDATA%\Programs\Grayjay\Grayjay.exe')],
}


def app_entry(cfg, app):
    for e in cfg.get('apps') or []:
        if e.get('id') == app:
            return e
    return {'id': app, 'name': app, 'path': '', 'profile': app, 'fullscreen_key': ''}


def find_app(cfg, app):
    path = app_entry(cfg, app).get('path') or ''
    if path.lower().startswith('shell:'):
        return path  # Store / web apps: shell:AppsFolder\<AppID> (e.g. Netflix)
    if path and Path(path).exists():
        return path
    if app == 'stremio':
        return find_stremio(cfg)
    for cand in KNOWN_APPS.get(app, []):
        if Path(cand).exists():
            return cand
    return None


# ---------------------------------------------------------------------------
# Window helpers: find the player's window, bring it to front, make it fullscreen
# ---------------------------------------------------------------------------
class RECT(ctypes.Structure):
    _fields_ = [('left', wintypes.LONG), ('top', wintypes.LONG), ('right', wintypes.LONG), ('bottom', wintypes.LONG)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def pids_for(exe_name):
    try:
        out = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {exe_name}', '/FO', 'CSV', '/NH'],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return set()
    pids = set()
    for line in out.splitlines():
        parts = line.split('","')
        if len(parts) > 1 and parts[1].strip('"').isdigit():
            pids.add(int(parts[1].strip('"')))
    return pids


def main_window(pids):
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            r = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            found.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return max(found)[1] if found else None


SHARE_BAR_WORDS = ('is sharing your screen', 'is sharing a window', 'is sharing', 'compartilhando', 'comparte tu pantalla')


def hide_share_bar(seconds=20):
    """Hide the browser's '<site> is sharing your screen  [Stop sharing] [Hide]' bar (same as clicking Hide).
    Sharing keeps going; the sender page still shows the status."""
    end = time.time() + seconds
    hidden = set()
    while time.time() < end:
        found = []

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n and n < 200:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                t = buf.value.lower()
                if any(w in t for w in SHARE_BAR_WORDS):
                    found.append(hwnd)
            return True

        user32.EnumWindows(WNDENUMPROC(cb), 0)
        for h in found:
            user32.ShowWindow(h, 0)  # SW_HIDE
            if h not in hidden:
                hidden.add(h)
                print('Hid the "sharing your screen" bar')
        time.sleep(1)


def is_fullscreen(hwnd):
    # A maximized window is also screen-sized, but it keeps its title bar: fullscreen has no caption
    WS_CAPTION = 0x00C00000
    if user32.GetWindowLongW(hwnd, -16) & WS_CAPTION == WS_CAPTION:
        return False
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.right - r.left) >= user32.GetSystemMetrics(0) - 2 and (r.bottom - r.top) >= user32.GetSystemMetrics(1) - 2


def focus_window(hwnd):
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    _send(_key(VK['Alt']), _key(VK['Alt'], up=True))  # lets us take the foreground from the background
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)


BROWSER_EXES = {'msedge.exe', 'chrome.exe', 'firefox.exe', 'brave.exe'}  # never taskkill these (the Bridge runs in one)


def title_window(title, exe=''):
    """Visible top window whose title is exactly / starts with `title` (web apps like Netflix share msedge.exe).
    exe (optional): the window must also belong to this program, e.g. dotcefnative.exe."""
    t = (title or '').lower()
    want = (exe or '').lower()
    found = []

    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        if not user32.IsWindowVisible(hwnd) or n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if buf.value.lower() == t or buf.value.lower().startswith(t + ' '):
            if not want or Path(exe_of_window(hwnd)).name.lower() == want:
                found.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found[0] if found else None


def app_window(cfg, app, exe):
    e = app_entry(cfg, app)
    if e.get('match_title'):
        return title_window(e['match_title'], e.get('match_exe', ''))
    return main_window(pids_for(Path(exe).name)) if exe and not str(exe).lower().startswith('shell:') else None


def bring_to_front(cfg, app, exe, timeout=25):
    """Wait for the player's window, focus it, make it fullscreen, park the mouse."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        hwnd = app_window(cfg, app, exe)
        if hwnd:
            STATE.update(app=app, exe=exe, since=time.time())
            time.sleep(1.5)  # let it finish drawing
            focus_window(hwnd)
            key = app_entry(cfg, app).get('fullscreen_key') or ''
            time.sleep(0.4)
            if key and key in VK and not is_fullscreen(hwnd):
                _send(_key(VK[key]), _key(VK[key], up=True))
                print(f'{app}: focused and sent {key} for fullscreen')
            else:
                print(f'{app}: focused')
            move_to(0.9995, 0.5)
            return True
        time.sleep(0.5)
    print(f'{app}: no window found (is it minimized to the tray?)')
    return False


def is_running(exe_path):
    try:
        name = Path(exe_path).name
        out = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {name}', '/NH'], capture_output=True, text=True, timeout=5).stdout
        return name.lower() in out.lower()
    except Exception:
        return False


def close_other_apps(cfg, keep):
    """Only one media app at a time: politely close the other configured apps, force them after 2 s."""
    names = []
    WM_CLOSE = 0x0010
    for e in cfg.get('apps') or []:
        if e.get('id') == keep:
            continue
        if e.get('match_title'):
            # web / Store app (e.g. Netflix in Edge): close its window only, never the whole browser
            hwnd = title_window(e['match_title'], e.get('match_exe', ''))
            if hwnd:
                print('Closing', e.get('name'))
                user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            continue
        exe = find_app(cfg, e.get('id'))
        if exe and not str(exe).lower().startswith('shell:') and Path(exe).name.lower() not in BROWSER_EXES and pids_for(Path(exe).name):
            names.append(Path(exe).name)
    if not names:
        return
    keep_exe = find_app(cfg, keep)
    names = [n for n in names if not keep_exe or n.lower() != Path(keep_exe).name.lower()]
    for n in names:
        print('Closing', n)
        subprocess.run(['taskkill', '/IM', n, '/T'], capture_output=True)
    time.sleep(2)
    for n in names:
        if pids_for(n):
            subprocess.run(['taskkill', '/IM', n, '/T', '/F'], capture_output=True)


def open_app(cfg, app):
    close_other_apps(cfg, app)
    exe = find_app(cfg, app)
    if exe:
        if app_window(cfg, app, exe):
            print(f'{app} already open, bringing it to front')
        elif str(exe).lower().startswith('shell:'):
            print(f'Opening {app}:', exe)
            os.startfile(exe)  # Store / web app
        else:
            print(f'Opening {app}:', exe)
            subprocess.Popen([exe], cwd=str(Path(exe).parent))  # single-instance apps also restore from the tray
        threading.Thread(target=bring_to_front, args=(cfg, app, exe), daemon=True).start()
    elif app == 'stremio':
        print('Stremio app not found, opening web.stremio.com (set apps.stremio in the config to fix)')
        webbrowser.open('https://web.stremio.com')
    else:
        print(f'{app} not found. Set its exe in the Bridge Settings tab')


_last_auto_open = 0.0


def auto_open(cfg):
    global _last_auto_open
    app = cfg.get('auto_open_app') or ''
    if not app or app == 'library' or time.time() - _last_auto_open < 15:  # 'library' opens in VR, nothing to launch
        return
    _last_auto_open = time.time()
    open_app(cfg, app)  # opens it, or brings the running one to front + fullscreen


# ---------------------------------------------------------------------------
# Sender page driven by Playwright
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# VoiceMeeter (optional): mute the PC speakers while the Quest is linked
# The Quest keeps its sound: it comes from a virtual bus (e.g. B2 = "VoiceMeeter Aux Output"),
# which is separate from the hardware outputs A1..A5.
# ---------------------------------------------------------------------------
class VoiceMeeter:
    HW_OUTPUTS = {1: 1, 2: 3, 3: 5}  # VoiceMeeter type -> number of A outputs (Standard, Banana, Potato)

    def __init__(self):
        self.dll = None
        self.saved = {}   # bus index -> mute value before we touched it

    def _dll_path(self):
        try:
            import winreg
            key = r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\VB:Voicemeeter {17359A74-1236-5467}'
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                folder = Path(winreg.QueryValueEx(k, 'UninstallString')[0].strip('"')).parent
                if (folder / 'VoicemeeterRemote64.dll').exists():
                    return folder / 'VoicemeeterRemote64.dll'
        except Exception:
            pass
        p = Path(r'C:\Program Files (x86)\VB\Voicemeeter\VoicemeeterRemote64.dll')
        return p if p.exists() else None

    def connect(self):
        if self.dll:
            return True
        path = self._dll_path()
        if not path:
            return False
        try:
            dll = ctypes.WinDLL(str(path))
            dll.VBVMR_SetParameterFloat.argtypes = [ctypes.c_char_p, ctypes.c_float]
            dll.VBVMR_GetParameterFloat.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_float)]
            dll.VBVMR_GetParameterStringW.argtypes = [ctypes.c_char_p, ctypes.c_wchar_p]
            if dll.VBVMR_Login() < 0:
                return False
            self.dll = dll
            time.sleep(0.2)
            dll.VBVMR_IsParametersDirty()
            return True
        except Exception as e:
            print('VoiceMeeter API error:', e)
            return False

    def _type(self):
        t = ctypes.c_long(0)
        return t.value if self.dll.VBVMR_GetVoicemeeterType(ctypes.byref(t)) == 0 else 0

    def _get(self, name):
        self.dll.VBVMR_IsParametersDirty()
        f = ctypes.c_float(0)
        self.dll.VBVMR_GetParameterFloat(name.encode(), ctypes.byref(f))
        return f.value

    def _set(self, name, value):
        self.dll.VBVMR_SetParameterFloat(name.encode(), float(value))

    def info(self):
        if not self.connect():
            return {'available': False}
        n = self.HW_OUTPUTS.get(self._type(), 0)
        buses = []
        for i in range(n):
            buf = ctypes.create_unicode_buffer(512)
            self.dll.VBVMR_GetParameterStringW(f'Bus[{i}].device.name'.encode(), buf)
            buses.append({'index': i, 'name': f'A{i + 1}', 'device': buf.value, 'muted': self._get(f'Bus[{i}].Mute') >= 0.5})
        return {'available': True, 'type': {1: 'Voicemeeter', 2: 'Voicemeeter Banana', 3: 'Voicemeeter Potato'}.get(self._type(), '?'), 'buses': buses}

    def mute(self, buses):
        if not buses or not self.connect():
            return
        for b in buses:
            b = int(b)
            if b not in self.saved:
                self.saved[b] = self._get(f'Bus[{b}].Mute')
            self._set(f'Bus[{b}].Mute', 1)
        VM_RESTORE_PATH.write_text(json.dumps(self.saved), encoding='utf-8')
        print('VoiceMeeter: PC speakers muted (' + ', '.join(f'A{int(b) + 1}' for b in buses) + ')')

    def restore(self):
        if not self.saved or not self.connect():
            return
        for b, v in self.saved.items():
            self._set(f'Bus[{int(b)}].Mute', v)
        print('VoiceMeeter: PC speakers back to how they were')
        self.saved = {}
        try:
            VM_RESTORE_PATH.unlink()
        except FileNotFoundError:
            pass

    def restore_leftover(self):
        # The previous Bridge was closed while the Quest was linked: put its mute states back
        if VM_RESTORE_PATH.exists():
            if not self.connect() or not self._type():
                print('VoiceMeeter is not running: will put the PC speakers back once it is')
                return
            try:
                self.saved = {int(k): v for k, v in json.loads(VM_RESTORE_PATH.read_text(encoding='utf-8')).items()}
            except Exception:
                self.saved = {}
            self.restore()
            try:
                VM_RESTORE_PATH.unlink()
            except FileNotFoundError:
                pass


VM = VoiceMeeter()


STATE = {'linked': False, 'pc_control': False, 'app': None, 'exe': None, 'since': 0.0}


# ---------------------------------------------------------------------------
# Active app (v0.11.0): which configured media app is in front, so the Quest uses its controls
# ---------------------------------------------------------------------------
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
user32.GetForegroundWindow.restype = wintypes.HWND


def exe_of_window(hwnd):
    if not hwnd:
        return ''
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        return buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ''
    finally:
        kernel32.CloseHandle(h)


_APP_EXES = {'time': 0.0, 'map': {}}


def app_exe_map(cfg):
    # exe name -> app entry, refreshed every 30 s (finding Stremio scans folders)
    if time.time() - _APP_EXES['time'] > 30:
        m = {}
        for e in cfg.get('apps') or []:
            if e.get('match_title'):
                continue  # found by window title, not by exe
            exe = find_app(cfg, e.get('id'))
            if exe and not str(exe).lower().startswith('shell:') and Path(exe).name.lower() not in BROWSER_EXES:
                m[Path(exe).name.lower()] = e
        _APP_EXES.update(time=time.time(), map=m)
    return _APP_EXES['map']


def active_app(cfg):
    """The configured app whose window is in front, or None (desktop, browser, anything else)."""
    try:
        hwnd = user32.GetForegroundWindow()
        e = None
        n = user32.GetWindowTextLengthW(hwnd) if hwnd else 0
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value.lower()
            for a in cfg.get('apps') or []:
                t = (a.get('match_title') or '').lower()
                if t and (title == t or title.startswith(t + ' ')):
                    me = (a.get('match_exe') or '').lower()
                    if me and Path(exe_of_window(hwnd)).name.lower() != me:
                        continue
                    e = a
                    break
        if not e:
            exe = exe_of_window(hwnd)
            e = app_exe_map(cfg).get(Path(exe).name.lower()) if exe else None
        if not e:
            return None
        # fullscreen: the Quest hides its "Loading" cover once the player is really fullscreen
        return {'app': e.get('id'), 'profile': e.get('profile') or e.get('id'), 'name': e.get('name') or e.get('id'),
                'fullscreen': bool(is_fullscreen(hwnd))}
    except Exception as ex:
        print('Active app check:', ex)
        return None


def fullscreen_guard(cfg):
    """The PC desktop should never show by accident: if the media app in use drops out of fullscreen
    while the Quest is linked (and PC control is off), put it back."""
    while True:
        time.sleep(2)
        try:
            app, exe = STATE['app'], STATE['exe']
            if not (STATE['linked'] and app and exe) or STATE['pc_control'] or time.time() - STATE['since'] < 8:
                continue
            key = app_entry(cfg, app).get('fullscreen_key') or ''
            hwnd = app_window(cfg, app, exe)
            if key in VK and hwnd and user32.GetForegroundWindow() == hwnd and not is_fullscreen(hwnd):
                _send(_key(VK[key]), _key(VK[key], up=True))
                print(f'{app} left fullscreen: sent {key} to put it back')
                STATE['since'] = time.time() - 5  # wait a bit before checking again
        except Exception as e:
            print('Fullscreen guard:', e)


def quest_linked(cfg, linked):
    STATE['linked'] = linked
    if not linked:
        STATE['pc_control'] = False
    sm = cfg.get('speaker_mute') or {}
    if linked and sm.get('mode') == 'voicemeeter':
        VM.mute(sm.get('buses') or [])
    elif not linked:
        VM.restore()


# ---------------------------------------------------------------------------
# Media library: folders per category -> list for the Quest, thumbnails, play with a player
# ---------------------------------------------------------------------------
VIDEO_EXT = {'.mp4', '.mkv', '.avi', '.mov', '.m4v', '.webm', '.ts', '.m2ts', '.wmv', '.flv', '.mpg', '.mpeg'}
LIB = {'items': {}, 'cats': [], 'time': 0, 'shows': {}}


def nice_title(name):
    t = re.sub(r'[._]+', ' ', Path(name).stem)
    t = re.sub(r'\s*[\[(]?(1080p|2160p|720p|4k|x264|x265|h264|h265|hevc|bluray|web-?dl|webrip|hdr|10bit).*$', '', t, flags=re.I)
    return t.strip() or Path(name).stem


def parse_name(fn):
    """'Show.Name.S01E02.x264.mkv' -> tv episode; 'Movie.Name.2017.1080p.mkv' -> movie + year."""
    stem = re.sub(r'[._]+', ' ', Path(fn).stem)
    m = re.search(r'\b[Ss](\d{1,2})[ ._-]?[Ee](\d{1,3})\b|\b(\d{1,2})x(\d{2})\b', stem)
    if m:
        show = re.sub(r'[\s(\[-]+$', '', stem[:m.start()]).strip()
        yr = re.search(r'\b(19|20)\d{2}\b', show)
        if yr:
            show = show[:yr.start()].strip() or show
        return {'kind': 'tv', 'show': show or stem, 'season': int(m.group(1) or m.group(3)), 'episode': int(m.group(2) or m.group(4)),
                'epname': nice_title(stem[m.end():]) if stem[m.end():].strip() else ''}
    ys = [y for y in re.finditer(r'\b(19[3-9]\d|20[0-4]\d)\b', stem) if y.start() > 0]
    y = ys[-1] if ys else None  # last year: 'Blade Runner 2049 2017' -> 2017
    if y:
        return {'kind': 'movie', 'mtitle': stem[:y.start()].strip(' ([-'), 'year': int(y.group(1))}
    return {'kind': 'movie', 'mtitle': nice_title(fn), 'year': 0}


def is_3d_name(fn):
    """3D by file name. 'ou', 'tab' and 'hou' (Houdini) also mean other things: 'OU' / 'TAB' alone need capitals,
    'hou' only counts next to '3d' (or written 'H-OU')."""
    stem = Path(fn).stem
    return bool(re.search(r'\b(h-?sbs|sbs|3d|h-ou|h-?tab|h-?tb)\b', stem, re.I) or re.search(r'\b(OU|TAB)\b', stem))


def scan_library(cfg):
    import hashlib
    items, cats = {}, []
    for cat in (cfg.get('media') or {}).get('categories') or []:
        ids = []
        for folder in cat.get('folders') or []:
            if not folder or not Path(folder).is_dir():
                continue
            for root, _dirs, files in os.walk(folder):
                for fn in files:
                    if Path(fn).suffix.lower() not in VIDEO_EXT or len(ids) >= 3000:
                        continue
                    full = os.path.join(root, fn)
                    iid = hashlib.sha1(full.encode('utf-8', 'ignore')).hexdigest()[:12]
                    try:
                        mtime = os.path.getmtime(full)
                    except OSError:
                        mtime = 0
                    items[iid] = {'id': iid, 'title': nice_title(fn), 'path': full, 'cat': cat.get('name', ''), 'mtime': mtime,
                                  'sbs': is_3d_name(fn), **parse_name(fn)}
                    ids.append(iid)
        ids.sort(key=lambda i: items[i]['title'].lower())
        cats.append({'name': cat.get('name', ''), 'ids': ids})
    LIB.update(items=items, cats=cats, time=time.time())
    print(f'Library: {len(items)} videos in {len(cats)} categories')
    return LIB


def library_for_quest(cfg, rescan=False):
    if rescan or not LIB['time'] or time.time() - LIB['time'] > 300:
        scan_library(cfg)
    players = [{'id': e['id'], 'name': e['name']} for e in cfg.get('apps', []) if e.get('type') == 'player']
    cats = []
    for c in LIB['cats']:
        entries, shows = [], {}
        for i in c['ids']:
            it = LIB['items'][i]
            if it.get('kind') == 'tv':
                key = 'show:' + re.sub(r'[^a-z0-9]+', '', it['show'].lower())[:40]
                sh = shows.get(key)
                if not sh:
                    sh = shows[key] = {'id': key, 'title': it['show'], 'kind': 'tv', 'episodes': []}
                    entries.append(sh)
                    LIB['shows'][key] = it['show']
                sh['episodes'].append({'id': i, 'label': f"S{it['season']:02d}E{it['episode']:02d}" + (f" \u00b7 {it['epname']}" if it.get('epname') else ''),
                                       's': it['season'], 'e': it['episode'], 'sbs': it['sbs']})
            else:
                entries.append({'id': i, 'title': it['title'], 'year': it.get('year', 0), 'sbs': it['sbs'], 'kind': 'movie'})
        for sh in shows.values():
            sh['episodes'].sort(key=lambda e: (e['s'], e['e']))
        entries.sort(key=lambda e: e['title'].lower())
        cats.append({'name': c['name'], 'items': entries})
    return {'t': 'library', 'players': players, 'player': (cfg.get('media') or {}).get('default_player', ''), 'cats': cats,
            'artwork': bool(tmdb_key(cfg)),
            # Launcher: apps of type 'app' (e.g. Stremio) show as cards in an Apps tab
            'apps': [{'id': e['id'], 'name': e.get('name') or e['id'], 'poster': bool(e.get('poster'))}
                     for e in cfg.get('apps', []) if e.get('type', 'app') == 'app']}


def ffmpeg_exe():
    import shutil
    return shutil.which('ffmpeg')


# ---- TMDB / fanart.tv artwork (cached in bridge/thumbs) ----
META_PATH = THUMBS_DIR / 'meta.json'
# Built-in TMDB key of this project (read-only, like Kodi ships its own). Users can set their own in Settings.
DEFAULT_TMDB_KEY = 'c1abe072661577082d4fc9b213002ff5'


def tmdb_key(cfg):
    return ((cfg.get('artwork') or {}).get('tmdb_key') or '').strip() or DEFAULT_TMDB_KEY
_META = None


def _meta():
    global _META
    if _META is None:
        try:
            _META = json.loads(META_PATH.read_text(encoding='utf-8'))
        except Exception:
            _META = {}
    return _META


def _http(url, headers=None, timeout=10):
    import urllib.request
    req = urllib.request.Request(url, headers={'User-Agent': 'SilVRCineBridge/' + VERSION, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def tmdb_get(cfg, path, **params):
    from urllib.parse import urlencode
    key = tmdb_key(cfg)
    params['language'] = (cfg.get('artwork') or {}).get('language') or 'en-US'
    hdr = {}
    if len(key) > 40:
        hdr['Authorization'] = 'Bearer ' + key  # v4 read access token
    else:
        params['api_key'] = key
    return json.loads(_http(f'https://api.themoviedb.org/3{path}?{urlencode(params)}', hdr))


def art_meta(cfg, entry_id):
    """TMDB match for a movie item or a 'show:' entry: {title, year, overview, poster, backdrop, tmdb, kind}."""
    if entry_id.startswith('show:'):
        kind, title, year = 'tv', LIB['shows'].get(entry_id, ''), 0
    else:
        it = LIB['items'].get(entry_id)
        if not it:
            return None
        kind, title, year = 'movie', it.get('mtitle') or it['title'], it.get('year', 0)
    mkey = f'{kind}|{title.lower()}|{year}'
    cache = _meta()
    if mkey in cache:
        return cache[mkey]
    info = None
    try:
        q = {'query': title}
        if year:
            q['year' if kind == 'movie' else 'first_air_date_year'] = year
        res = (tmdb_get(cfg, f'/search/{kind}', **q) or {}).get('results') or []
        if not res and year:
            res = (tmdb_get(cfg, f'/search/{kind}', query=title) or {}).get('results') or []
        if res:
            r = res[0]
            date = r.get('release_date') or r.get('first_air_date') or ''
            info = {'kind': kind, 'tmdb': r['id'], 'title': r.get('title') or r.get('name') or title, 'year': int(date[:4]) if date[:4].isdigit() else 0,
                    'overview': (r.get('overview') or '')[:400], 'poster': r.get('poster_path') or '', 'backdrop': r.get('backdrop_path') or ''}
            fk = ((cfg.get('artwork') or {}).get('fanart_key') or '').strip()
            if fk:
                try:
                    if kind == 'movie':
                        fa = json.loads(_http(f"https://webservice.fanart.tv/v3/movies/{r['id']}?api_key={fk}"))
                        bg = fa.get('moviebackground') or []
                    else:
                        tvdb = (tmdb_get(cfg, f"/tv/{r['id']}/external_ids") or {}).get('tvdb_id')
                        fa = json.loads(_http(f'https://webservice.fanart.tv/v3/tv/{tvdb}?api_key={fk}')) if tvdb else {}
                        bg = fa.get('showbackground') or []
                    if bg:
                        info['fanart'] = bg[0]['url']
                except Exception:
                    pass
    except Exception as e:
        print('Artwork lookup failed:', title, e)
        return None  # not cached: try again next time (network / key problem)
    cache[mkey] = info
    THUMBS_DIR.mkdir(exist_ok=True)
    META_PATH.write_text(json.dumps(cache), encoding='utf-8')
    return info


def _cached_image(url, out):
    if not out.exists():
        try:
            out.write_bytes(_http(url, timeout=15))
        except Exception:
            return None
    return out


def poster_for(cfg, entry_id):
    info = art_meta(cfg, entry_id)
    if info and info.get('poster'):
        return _cached_image('https://image.tmdb.org/t/p/w342' + info['poster'], THUMBS_DIR / f"tmdb_{info['kind']}_{info['tmdb']}_p.jpg")
    return None


def art_for(cfg, entry_id):
    import base64
    info = art_meta(cfg, entry_id) if tmdb_key(cfg) else None
    if not info:
        return {'t': 'art', 'id': entry_id}
    img = None
    if info.get('fanart'):
        img = _cached_image(info['fanart'].replace('/fanart/', '/preview/'), THUMBS_DIR / f"fanart_{info['kind']}_{info['tmdb']}_b.jpg")
    if not img and info.get('backdrop'):
        img = _cached_image('https://image.tmdb.org/t/p/w780' + info['backdrop'], THUMBS_DIR / f"tmdb_{info['kind']}_{info['tmdb']}_b.jpg")
    return {'t': 'art', 'id': entry_id, 'title': info['title'], 'year': info['year'], 'overview': info['overview'],
            'backdrop': base64.b64encode(img.read_bytes()).decode() if img else None}


def thumb_for(iid, cfg=None):
    """JPEG (base64): TMDB poster, else a poster next to the file, else a frame grabbed with ffmpeg."""
    import base64
    if iid.startswith('app:'):
        # App card: the poster image picked in Settings (optional)
        pp = app_entry(cfg or {}, iid[4:]).get('poster') or ''
        if pp and Path(pp).exists() and Path(pp).stat().st_size < 3_000_000:
            ff = ffmpeg_exe()
            if ff:
                THUMBS_DIR.mkdir(exist_ok=True)
                out = THUMBS_DIR / f'app_{iid[4:]}_{int(Path(pp).stat().st_mtime)}.jpg'
                if not out.exists():
                    subprocess.run([ff, '-v', 'error', '-y', '-i', pp, '-vf', 'scale=342:-2', '-q:v', '4', str(out)], capture_output=True, timeout=20, creationflags=0x08000000)
                if out.exists():
                    return base64.b64encode(out.read_bytes()).decode()
            return base64.b64encode(Path(pp).read_bytes()).decode()
        return None
    if cfg and tmdb_key(cfg):
        THUMBS_DIR.mkdir(exist_ok=True)
        p = poster_for(cfg, iid)
        if p:
            return base64.b64encode(p.read_bytes()).decode()
    if iid.startswith('show:'):
        eps = [i for i, it in LIB['items'].items() if it.get('kind') == 'tv' and 'show:' + re.sub(r'[^a-z0-9]+', '', it['show'].lower())[:40] == iid]
        if not eps:
            return None
        iid = eps[0]
    it = LIB['items'].get(iid)
    if not it:
        return None
    out = THUMBS_DIR / f'{iid}.jpg'
    if not out.exists():
        THUMBS_DIR.mkdir(exist_ok=True)
        src = Path(it['path'])
        poster = next((p for p in [src.with_suffix('.jpg'), src.with_suffix('.png'), src.parent / 'poster.jpg', src.parent / 'folder.jpg', src.parent / 'cover.jpg']
                       if p.exists()), None)
        ff = ffmpeg_exe()
        if not ff:
            if poster and poster.suffix.lower() == '.jpg' and poster.stat().st_size < 400000:
                return base64.b64encode(poster.read_bytes()).decode()
            return None
        vf = 'scale=320:180:force_original_aspect_ratio=increase,crop=320:180'
        for ss in ([] if poster else ['300', '30', '1']) or [None]:
            cmd = [ff, '-v', 'error', '-y'] + (['-ss', ss] if ss else []) + ['-i', str(poster or src), '-frames:v', '1', '-vf', vf, '-q:v', '5', str(out)]
            try:
                subprocess.run(cmd, capture_output=True, timeout=20, creationflags=0x08000000)
            except Exception:
                pass
            if out.exists() and out.stat().st_size > 0:
                break
    return base64.b64encode(out.read_bytes()).decode() if out.exists() else None


def play_item(cfg, iid, app):
    it = LIB['items'].get(iid)
    if not it:
        return {'t': 'playing', 'ok': False, 'error': 'Not in the library (rescan?)'}
    app = app or (cfg.get('media') or {}).get('default_player') or ''
    entry = app_entry(cfg, app)
    exe = find_app(cfg, app)
    if not exe:
        return {'t': 'playing', 'ok': False, 'error': f'{app} not found: set its exe in Settings'}
    import shlex
    args = [a.replace('{file}', it['path']) for a in shlex.split(entry.get('args') or '"{file}"', posix=False)]
    args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in args]
    close_other_apps(cfg, app)
    print(f'Playing {it["title"]} with {entry.get("name", app)}')
    subprocess.Popen([exe] + args, cwd=str(Path(exe).parent))
    threading.Thread(target=bring_to_front, args=(cfg, app, exe), daemon=True).start()
    name = Path(it['path']).stem
    stereo = '' if not it['sbs'] else 'ou' if re.search(r'\b(h-?ou|ou|h-?tab|tab|h-?tb)\b', name.replace('_', ' '), re.I) else 'sbs'
    return {'t': 'playing', 'ok': True, 'app': app, 'profile': entry.get('profile') or app, 'title': it['title'], 'sbs': it['sbs'], 'stereo': stereo}


def library_cmd(cfg, m):
    """Library messages from the Quest; returns the replies to send back."""
    c = m.get('c')
    if c == 'library':
        return [library_for_quest(cfg, bool(m.get('rescan')))]
    if c == 'thumbs':
        return [{'t': 'thumb', 'id': i, 'data': thumb_for(i, cfg), 'poster': bool(tmdb_key(cfg))} for i in (m.get('ids') or [])[:24]]
    if c == 'art':
        return [art_for(cfg, m.get('id') or '')]
    if c == 'play':
        return [play_item(cfg, m.get('id'), m.get('app'))]
    return []


def sender_url(cfg):
    from urllib.parse import quote
    return (f"{cfg['sender_url']}?code={cfg['code']}&bitrate={cfg['bitrate']}&lan={1 if cfg.get('lan_only', True) else 0}"
            f"&audioDevice={quote(cfg.get('audio_device') or '')}&t={int(time.time())}")


async def run(cfg):
    from playwright.async_api import async_playwright

    from urllib.parse import urlparse
    url = sender_url(cfg)
    args = [
        f"--auto-select-desktop-capture-source={cfg['capture_source']}",
        '--disable-background-timer-throttling',
        '--disable-renderer-backgrounding',
        '--disable-backgrounding-occluded-windows',
        '--autoplay-policy=no-user-gesture-required',
    ]
    async with async_playwright() as pw:
        browser = None
        order = [cfg.get('browser') or 'msedge'] + [b for b in ('msedge', 'chrome', 'chromium') if b != cfg.get('browser')]
        for name in order:
            try:
                channel = None if name == 'chromium' else name
                browser = await pw.chromium.launch(channel=channel, headless=False, args=args)
                print('Using browser:', name)
                break
            except Exception as e:
                print(f'{name} not available:', str(e).splitlines()[0])
        if browser is None:
            print('No browser found. Install Edge or Chrome, or run: python -m playwright install chromium')
            return
        ctx = await browser.new_context(no_viewport=True)
        u = urlparse(cfg['sender_url'])
        await ctx.grant_permissions(['microphone'], origin=f'{u.scheme}://{u.netloc}')  # audio device list + capture
        page = await ctx.new_page()
        share_lock = asyncio.Lock()

        async def minimize():
            try:
                cdp = await ctx.new_cdp_session(page)
                w = await cdp.send('Browser.getWindowForTarget')
                await cdp.send('Browser.setWindowBounds', {'windowId': w['windowId'], 'bounds': {'windowState': 'minimized'}})
            except Exception as e:
                print('Could not minimize the sender window:', e)

        async def do_share():
            async with share_lock:
                try:
                    await page.bring_to_front()
                    if await page.is_disabled('#btnShare'):
                        return  # already sharing
                    await page.click('#btnShare', timeout=5000)  # a real click = user gesture for getDisplayMedia
                except Exception as e:
                    print('Auto share failed:', e)

        def on_request_share():
            # The Quest connected: open the player if needed, then share the screen
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, auto_open, cfg)
            loop.create_task(do_share())

        async def on_share_started(info):
            print(f"Sharing the screen (audio tracks: {info.get('audio', 0)})")
            threading.Thread(target=hide_share_bar, daemon=True).start()
            await minimize()

        # ---- Settings tab API (the sender page shows it when these exist) ----
        def get_config():
            out = json.loads(json.dumps(cfg))
            out['bridge_version'] = VERSION
            out['detected'] = {e['id']: (find_app(cfg, e['id']) or '') for e in cfg.get('apps', [])}
            return out

        def save_config(new):
            try:
                allowed = ['code', 'capture_source', 'audio_device', 'bitrate', 'browser', 'apps', 'auto_open_app', 'speaker_mute', 'media', 'artwork', 'lan_only']
                for k in allowed:
                    if k in new:
                        cfg[k] = new[k]
                code = str(cfg.get('code') or '')
                if not code.isalnum() or len(code) < 8:
                    return {'ok': False, 'error': 'The PC code must be at least 8 letters / digits'}
                cfg['bitrate'] = int(cfg.get('bitrate') or 15000000)
                CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
                _APP_EXES['time'] = 0.0  # app paths may have changed
                print('Settings saved.')
                return {'ok': True}
            except Exception as e:
                return {'ok': False, 'error': str(e)}

        def browse_exe(current=''):
            # Native Windows file picker, in its own thread (tkinter must own its thread)
            result = {}

            def pick():
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)
                    start = str(Path(current).parent) if current else os.environ.get('ProgramFiles', 'C:\\')
                    result['path'] = filedialog.askopenfilename(parent=root, title='Choose the player exe', initialdir=start,
                                                                filetypes=[('Programs', '*.exe'), ('All files', '*.*')]) or ''
                    root.destroy()
                except Exception as e:
                    result['error'] = str(e)

            t = threading.Thread(target=pick)
            t.start(); t.join()
            return result

        async def reload_page():
            await page.goto(sender_url(cfg))
            return True

        # ---- Button Mapping tab: user profiles live in bridge/profiles_user/<id>.json ----
        def list_profiles():
            out = []
            if PROFILES_DIR.exists():
                for f in sorted(PROFILES_DIR.glob('*.json')):
                    try:
                        out.append(json.loads(f.read_text(encoding='utf-8')))
                    except Exception as e:
                        print('Bad profile file', f.name, e)
            return out

        def save_profile(prof):
            try:
                pid = str(prof.get('id') or '')
                if not re.fullmatch(r'[a-z0-9_-]{1,40}', pid):
                    return {'ok': False, 'error': 'Profile id must be 1-40 chars: a-z 0-9 _ -'}
                PROFILES_DIR.mkdir(exist_ok=True)
                (PROFILES_DIR / f'{pid}.json').write_text(json.dumps(prof, indent=2), encoding='utf-8')
                print(f'Profile saved: {pid}')
                return {'ok': True}
            except Exception as e:
                return {'ok': False, 'error': str(e)}

        def delete_profile(pid):
            f = PROFILES_DIR / f'{pid}.json'
            if re.fullmatch(r'[a-z0-9_-]{1,40}', str(pid)) and f.exists():
                f.unlink()
                print(f'Profile reset to default: {pid}')
            return {'ok': True}

        await page.expose_function('is3meoListProfiles', list_profiles)
        await page.expose_function('is3meoSaveProfile', save_profile)
        await page.expose_function('is3meoDeleteProfile', delete_profile)
        def vm_test(buses):
            # Mute for 3 seconds so you can hear which output is which
            VM.mute(buses)
            threading.Timer(3.0, VM.restore).start()
            return True

        def browse_folder(current=''):
            result = {}

            def pick():
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)
                    result['path'] = filedialog.askdirectory(parent=root, title='Choose a media folder', initialdir=current or str(Path.home())) or ''
                    root.destroy()
                except Exception as e:
                    result['error'] = str(e)

            t = threading.Thread(target=pick)
            t.start(); t.join()
            return result

        async def lib_cmd(m):
            # scanning / ffmpeg can take a while: keep the page responsive
            return await asyncio.get_running_loop().run_in_executor(None, library_cmd, cfg, m)

        def lib_stats():
            scan_library(cfg)
            return {'cats': [{'name': c['name'], 'count': len(c['ids'])} for c in LIB['cats']], 'ffmpeg': bool(ffmpeg_exe())}

        await page.expose_function('is3meoBrowseFolder', browse_folder)
        await page.expose_function('is3meoLibraryCmd', lib_cmd)
        await page.expose_function('is3meoLibraryStats', lib_stats)
        await page.expose_function('is3meoVoicemeeterInfo', lambda: VM.info())
        await page.expose_function('is3meoVoicemeeterTest', vm_test)
        await page.expose_function('is3meoQuestLinked', lambda on: quest_linked(cfg, bool(on)))
        await page.expose_function('is3meoGetConfig', get_config)
        await page.expose_function('is3meoSaveConfig', save_config)
        def browse_image(current=''):
            result = {}

            def pick():
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)
                    result['path'] = filedialog.askopenfilename(parent=root, title='Choose a poster image', initialdir=str(Path(current).parent) if current else str(Path.home()),
                                                                filetypes=[('Images', '*.jpg *.jpeg *.png *.webp'), ('All files', '*.*')]) or ''
                    root.destroy()
                except Exception as e:
                    result['error'] = str(e)

            t = threading.Thread(target=pick)
            t.start(); t.join()
            return result

        await page.expose_function('is3meoBrowseImage', browse_image)
        await page.expose_function('is3meoActiveApp', lambda: active_app(cfg))
        await page.expose_function('is3meoBrowseExe', browse_exe)
        await page.expose_function('is3meoTestApp', lambda app: open_app(cfg, app))
        await page.expose_function('is3meoReload', reload_page)
        await page.expose_function('is3meoInput', lambda m: handle_input(m, cfg))
        await page.expose_function('is3meoRequestShare', on_request_share)
        await page.expose_function('is3meoShareStarted', on_share_started)
        await page.expose_function('is3meoLog', lambda m: print('[sender]', m))
        await page.goto(url)

        print()
        print('=' * 60)
        print(f'  SilVRCine Bridge v{VERSION}  -  PC code: {cfg["code"]}')
        print('  Type this code once on the Quest (SilVRCine > PC link). Keep it private.')
        print('  Keep this window open. Ctrl+C to quit.')
        print('=' * 60)
        print()
        try:
            while not page.is_closed():
                await asyncio.sleep(1)
        finally:
            VM.restore()
        await browser.close()


def kill_other_instances():
    """Close older Bridge windows (python + their run_bridge.bat console + their browser)."""
    keep = {os.getpid(), os.getppid()}
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { "
        "($_.Name -like 'python*' -and ($_.CommandLine -like '*is3meo_bridge_v*' -or $_.CommandLine -like '*silvrcine_bridge_v*')) -or "
        "($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*run_bridge.bat*') -or "
        "(($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') -and $_.CommandLine -like '*playwright*') "
        "} | Select-Object ProcessId | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, timeout=30).stdout.strip()
        procs = json.loads(out) if out else []
        if isinstance(procs, dict):
            procs = [procs]
        killed = 0
        for p in procs:
            pid = int(p.get('ProcessId', 0))
            if pid and pid not in keep:
                subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)
                killed += 1
        if killed:
            print(f'Closed {killed} old Bridge process(es).')
    except Exception as e:
        print('Could not check for old Bridge instances:', e)


def main():
    print(f'SilVRCine Bridge v{VERSION} - Marcelo Souza / Kumodot.art - 2026 // @Msouza3d')
    print('Support Marcelo Souza: https://ko-fi.com/msouza3d')
    if sys.platform != 'win32':
        print('The Bridge injects Windows input and only runs on Windows.')
        return
    kill_other_instances()
    cfg = load_config()
    VM.restore_leftover()
    threading.Thread(target=fullscreen_guard, args=(cfg,), daemon=True).start()
    try:
        asyncio.run(run(cfg))
    except KeyboardInterrupt:
        pass
    except ModuleNotFoundError:
        print('Playwright is missing. Run install_bridge.bat first.')
    finally:
        VM.restore()


if __name__ == '__main__':
    main()
