"""Build from the project venv using the Windows .NET Framework compiler."""
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from controllers.version import VERSION

root = Path(__file__).resolve().parent
base = Path(sys.base_prefix)
packages = Path(sys.prefix) / 'Lib/site-packages'
out = root / 'dist'
out.mkdir(exist_ok=True)
caddy = root / 'data/caddy-duckdns.exe'
assert caddy.is_file()
assert sys.version_info[:2] == (3, 13)
allowed = set(["blinker", "click", "colorama", "comtypes", "flask", "ifaddr", "itsdangerous", "jinja2", "markupsafe", "PIL", "psutil", "pycaw", "PySide6", "pythoncom.py", "pywin32.pth", "pywin32_system32", "qrcode", "screen_brightness_control", "screeninfo", "shiboken6", "waitress", "werkzeug", "win32", "win32com", "win32comext", "wmi.py", "zeroconf", "winrt", "typing_extensions.py"])


allowed.update(["aioice", "aiortc", "av", "av.libs", "cryptography", "dns", "google_crc32c",
                "OpenSSL", "pyee", "pylibsrtp", "cffi", "pycparser", "_cffi_backend.cp313-win_amd64.pyd"])


def include(path):
    if '__pycache__' in path.parts or path.suffix in ('.pyc', '.lib', '.pdb', '.pyi'):
        return False
    if path.parts[0] == 'PySide6':
        if len(path.parts) > 1 and path.parts[1] == 'plugins':
            return path.name in ('qwindows.dll', 'qoffscreen.dll', 'qico.dll', 'qjpeg.dll', 'qmodernwindowsstyle.dll')
        if len(path.parts) > 2:
            return False
        return (path.suffix == '.py' or path.name.startswith(('msvcp', 'vcruntime', 'pyside6.abi3'))
                or path.stem in {'QtCore','QtGui','QtWidgets','Qt6Core','Qt6Gui','Qt6Widgets','Qt6Network','Qt6Svg','Qt6DBus'})
    return True


with zipfile.ZipFile(out/'payload.zip','w',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
    for name in ('desktop.py','app.py','start_nexus.py','README.md','Verify-Update.ps1'):
        z.write(root/name,name)
    z.write(root/'config.example.py','config.py')
    z.write(caddy, 'data/caddy-duckdns.exe')
    for folder in ('controllers','static','templates'):
        for p in (root/folder).rglob('*'):
            if p.is_file() and p.suffix in {'.py','.svg','.css','.js','.txt','.json','.png','.html'} and not p.name.endswith('_backup.py'):
                z.write(p,p.relative_to(root))
    for p in base.iterdir():
        if p.suffix == '.dll' or p.name in ('python.exe','pythonw.exe','LICENSE.txt'):
            z.write(p,p.name)
    z.writestr('python313._pth', '.\nLib\nDLLs\nLib/site-packages\nimport site\n')
    for folder in ('Lib','DLLs'):
        for p in (base/folder).rglob('*'):
            rel = p.relative_to(base)
            if rel.parts[1] in {'site-packages','ensurepip','idlelib','test','tkinter','turtledemo','venv'}:
                continue
            if p.is_file() and include(rel):
                z.write(p,rel)
    for name in sorted(allowed):
        item = packages/name
        assert item.exists(), item
        for p in ([item] if item.is_file() else item.rglob('*')):
            if p.is_file() and include(p.relative_to(packages)):
                z.write(p,Path('Lib/site-packages')/p.relative_to(packages))
    # Flask's test client reads the installed Werkzeug version during runtime checks.
    for p in packages.glob("werkzeug-*.dist-info/METADATA"):
        z.write(p, Path("Lib/site-packages") / p.relative_to(packages))
    for p in packages.glob('*.dist-info/**/LICEN*'):
        if p.is_file():
            z.write(p,Path('licenses')/p.relative_to(packages))

metadata = out / "Version.cs"
metadata.write_text(f'[assembly: System.Reflection.AssemblyVersion("{VERSION}.0")]\n', encoding="utf-8")
compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
# Both binaries carry an exact list of packaged files for conservative cleanup.
with zipfile.ZipFile(out/'payload.zip', 'a', zipfile.ZIP_DEFLATED) as z:
    names = [name.replace('/', chr(92)) for name in z.namelist()]
    names.extend(['Uninstall-NEXUS.exe', '.nexus-retained'])
    (out/'files.txt').write_text(chr(10).join(names), encoding='utf-8')
    common = [str(compiler), '/nologo', '/target:winexe', '/platform:x64',
              '/r:System.IO.Compression.dll', '/r:System.IO.Compression.FileSystem.dll',
              '/resource:files.txt,files']
    sources = [str(metadata), str(root/'Setup.cs')]
    subprocess.run(common + ['/define:UNINSTALL', '/out:Uninstall-NEXUS.exe'] + sources, cwd=out, check=True)
    z.write(out/'Uninstall-NEXUS.exe', 'Uninstall-NEXUS.exe')
subprocess.run(common + ['/resource:payload.zip,payload', f'/out:NEXUS-Setup-{VERSION}.exe'] + sources,
               cwd=out, check=True)
