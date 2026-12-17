"""Read registered Windows apps and their icons in the current user's shell session."""
import ctypes as ct
import io
import re
import time
from contextlib import contextmanager
from ctypes import wintypes as wt
from functools import lru_cache
from pathlib import Path

import pythoncom
import pywintypes
import win32file
import win32gui
from comtypes import COMError, COMMETHOD, GUID, HRESULT, IUnknown
from PIL import Image
from win32com.propsys import propsys
from win32com.shell import shell, shellcon


@contextmanager
def apartment():
    # Waitress workers don't inherit the main thread's COM initialization.
    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def executable(target):
    """Only bare executables on local fixed drives, never UNC paths or scripts."""
    if not isinstance(target, str) or not target:
        return None
    path = Path(target)
    if (not path.is_absolute() or len(path.drive) != 2 or path.suffix.lower() != ".exe"
            or ":" in target[2:] or win32file.GetDriveType(path.anchor) != win32file.DRIVE_FIXED):
        return None
    try:
        resolved = path.resolve(strict=True)
        if (len(resolved.drive) == 2 and resolved.suffix.lower() == ".exe"
                and win32file.GetDriveType(resolved.anchor) == win32file.DRIVE_FIXED
                and resolved.is_file()):
            return resolved
    except (ValueError, OSError):
        pass
    return None


_PACKAGE = re.compile(r"[\w.-]+_[a-z0-9]{13}![\w.-]+", re.ASCII | re.IGNORECASE)
_SKIP = re.compile(r"\b(?:uninstall|uninstaller|installer|setup|updater|troubleshooter)\b", re.I)
_SKIP_EXE = re.compile(
    r"(?:unins.*|setup|install|update|msiexec|rundll32|regsvr32|wscript|cscript|"
    r"cmd|powershell_ise|mshta|shutdown|logoff|pythonw?|regedit|control|appvlp)\.exe", re.I
)


def _enumerate():
    root = shell.SHParseDisplayName("shell:AppsFolder", 0)[0]
    folder = shell.SHGetDesktopFolder().BindToObject(root, None, shell.IID_IShellFolder2)
    target = propsys.PSGetPropertyKeyFromName("System.Link.TargetParsingPath")
    arguments = propsys.PSGetPropertyKeyFromName("System.Link.Arguments")
    result = []
    for item in folder.EnumObjects(0, shellcon.SHCONTF_FOLDERS | shellcon.SHCONTF_NONFOLDERS):
        try:
            name = folder.GetDisplayNameOf(item, 0).strip()
            if not name or _SKIP.search(name) or any(ch in name for ch in "\\/"):
                continue
            key = folder.GetDisplayNameOf(item, shellcon.SHGDN_FORPARSING | shellcon.SHGDN_INFOLDER)
            if _PACKAGE.fullmatch(key):
                # Store the immutable shell identifier, never a thread-bound COM object.
                result.append((name, key, shell.PIDLAsString(root + item)))
                continue
            path = executable(folder.GetDetailsEx(item, target))
            if not path or _SKIP_EXE.fullmatch(path.name):
                continue
            # Ignore custom command lines. Browser Start entries often include a
            # launch-source flag, but the browser itself can be opened directly.
            try:
                args = folder.GetDetailsEx(item, arguments)
            except pywintypes.com_error:
                args = None
            if args and path.name.lower() not in {"chrome.exe", "msedge.exe", "brave.exe", "git-bash.exe"}:
                continue
            result.append((name, path, None))
        except (pywintypes.com_error, pywintypes.error, OSError, ValueError):
            continue  # One broken shortcut must not hide the rest of the list.
    return result


def installed():
    with apartment():
        return _enumerate()


def open_package(pidl):
    with apartment():
        shell.ShellExecuteEx(
            fMask=(shellcon.SEE_MASK_IDLIST | shellcon.SEE_MASK_FLAG_NO_UI
                   | shellcon.SEE_MASK_FLAG_DDEWAIT),
            lpIDList=shell.StringAsPIDL(pidl), nShow=1,
        )


class IShellItemImageFactory(IUnknown):
    _iid_ = GUID("{bcc18b79-ba16-442f-80c4-8a59c30c463b}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetImage",
                  (["in"], wt.SIZE, "size"), (["in"], wt.UINT, "flags"),
                  (["out"], ct.POINTER(wt.HBITMAP), "bitmap"))
    ]


_create_item = ct.OleDLL("shell32").SHCreateItemFromIDList
_create_item.argtypes = [ct.c_void_p, ct.POINTER(GUID), ct.POINTER(ct.POINTER(IShellItemImageFactory))]
_get_bits = ct.WinDLL("gdi32").GetDIBits
_get_bits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ct.c_void_p, ct.c_void_p, wt.UINT]


def _png(bitmap):
    # A negative DIB height requests top-to-bottom rows. Shell bitmaps use
    # premultiplied alpha, which Pillow converts to straight alpha for PNG.
    info = win32gui.GetObject(bitmap)
    w, h = info.bmWidth, info.bmHeight
    if not (0 < w <= 512 and 0 < h <= 512):
        return None
    header = (wt.DWORD * 10)(40, w, -h, 1 | (32 << 16))
    pixels = ct.create_string_buffer(w * h * 4)
    dc = win32gui.GetDC(0)
    try:
        if _get_bits(dc, bitmap, 0, h, pixels, header, 0) != h:
            return None
    finally:
        win32gui.ReleaseDC(0, dc)
    image = Image.frombytes("RGBa", (w, h), pixels.raw, "raw", "BGRa").convert("RGBA")
    if not image.getbbox():
        return None
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _extract(pidl):
    factory = ct.POINTER(IShellItemImageFactory)()
    _create_item(pidl, ct.byref(factory._iid_), ct.byref(factory))
    flags = 0x104  # SIIGBF_ICONONLY | SIIGBF_SCALEUP
    try:
        bitmap = factory.GetImage(wt.SIZE(96, 96), flags)
    except COMError as error:
        if error.hresult != -2147483638:  # E_PENDING on a cold shell icon cache
            raise
        time.sleep(0.1)
        bitmap = factory.GetImage(wt.SIZE(96, 96), flags)
    try:
        return _png(bitmap)
    finally:
        win32gui.DeleteObject(bitmap)


@lru_cache(maxsize=256)
def icon(source):
    try:
        with apartment():
            if isinstance(source, Path):
                source = shell.PIDLAsString(shell.SHParseDisplayName(str(source), 0)[0])
            return _extract(source)
    except (OSError, COMError, pywintypes.com_error, pywintypes.error, ValueError):
        return None
