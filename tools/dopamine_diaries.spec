# PyInstaller-Bauplan für die Desktop-App (Mac: tools/build_mac.sh, Windows: .github/workflows/windows.yml).
# Aufruf aus dem Projektordner: pyinstaller --noconfirm --distpath build/dist --workpath build/work tools/dopamine_diaries.spec
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
NAME = "Dopamine Diaries"
import re
VERSION = re.search(r'APP_VERSION = "([^"]+)"', (ROOT / "paths.py").read_text(encoding="utf-8")).group(1)
MAC = sys.platform == "darwin"
WIN = sys.platform == "win32"
# Mac: arm64 (Apple-Chip, ab macOS 11) oder x86_64 (Intel, ab macOS 10.15) – setzt tools/build_mac.sh
import os
ARCH = os.environ.get("DD_ARCH") or None

hidden = ["sqlcipher3", "keyring.backends", *collect_submodules("keyring.backends"),
          "health_import", "fit_import", "garmin_sync", "garminconnect"]
# garminconnect >= 0.3: curl_cffi (Browser-Nachbildung, mit eigener Bibliothek) und ua_generator (Datendateien)
extra_datas, extra_bins = [], []
for pkg in ("curl_cffi", "ua_generator", "garminconnect"):
    d, b, h = collect_all(pkg)
    extra_datas += d; extra_bins += b; hidden += h
if MAC:
    hidden += ["LocalAuthentication", "webview.platforms.cocoa"]
if WIN:
    hidden += ["webview.platforms.winforms", "webview.platforms.edgechromium", "clr",
               "winrt.windows.security.credentials.ui", "winrt.windows.foundation", "winrt.windows.foundation.collections"]

a = Analysis(
    [str(ROOT / "desktop.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "templates"), "templates"), (str(ROOT / "static"), "static"),
           (str(ROOT / "LICENSE"), "."), *extra_datas],
    binaries=extra_bins,
    hiddenimports=hidden,
    excludes=["tkinter", "demo_data"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icon = str(ROOT / "build" / "icon.icns") if MAC else str(ROOT / "build" / "icon.ico")
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=False, target_arch=ARCH if MAC else None,
          icon=icon if Path(icon).exists() else None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
if MAC:
    app = BUNDLE(coll, name=f"{NAME}.app", icon=icon, bundle_identifier="io.github.dopaminediaries",
                 version=VERSION,
                 info_plist={"CFBundleName": NAME, "CFBundleDisplayName": NAME,
                             "CFBundleShortVersionString": VERSION, "NSHighResolutionCapable": True,
                             "LSMinimumSystemVersion": "10.15" if ARCH == "x86_64" else "11.0", "NSHumanReadableCopyright": "© 2026 Theresa Dunand · GPL-3.0",
                             "NSFaceIDUsageDescription": "Bestätigen, bevor Passwort und Code angezeigt werden."})
