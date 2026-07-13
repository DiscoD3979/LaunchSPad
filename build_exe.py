"""
Сборка LaunchPad в standalone .exe через PyInstaller с version.txt.

Использование:
    python build_exe.py

Результат: dist/LaunchPad_v1.0.0.exe
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
MAIN_SCRIPT = PROJECT_DIR / "main.py"
ICON_PATH = PROJECT_DIR / "icon.png"
VERSION_FILE = PROJECT_DIR / "version.txt"
DIST_DIR = PROJECT_DIR / "dist"
BUILD_DIR = PROJECT_DIR / "build"

os.system("pip install -r requirements.txt")

def discover_hidden_imports(script: Path) -> list[str]:
    import ast

    tree = ast.parse(script.read_text(encoding="utf-8"), filename=str(script))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)

    stdlib = getattr(sys, "stdlib_module_names", set())
    result = []
    for mod in sorted(modules):
        top = mod.split(".")[0]
        if top in stdlib or top == "__future__":
            continue
        result.append(mod)
    return result


def read_version() -> str:
    """Extract version from version.txt."""
    if not VERSION_FILE.exists():
        return "0.0.0"
    try:
        content = VERSION_FILE.read_text(encoding="utf-8")
        match = re.search(r"u'FileVersion',\s*u'([^']+)'", content)
        if match:
            return match.group(1)
        match2 = re.search(r"filevers=\((\d+),\s*(\d+),\s*(\d+),", content)
        if match2:
            return f"{match2.group(1)}.{match2.group(2)}.{match2.group(3)}"
    except Exception:
        pass
    return "0.0.0"

def build() -> None:
    version = read_version()
    out_name = f"LaunchPad_v{version}.exe" if version != "0.0.0" else "LaunchPad.exe"

    print("=" * 60)
    print(f"  LaunchPad Builder v{version}")
    print(f"  Source  : {MAIN_SCRIPT}")
    print(f"  Icon    : {ICON_PATH}")
    print(f"  Version : {VERSION_FILE} → {version}")
    print(f"  Output  : {DIST_DIR / out_name}")
    print("=" * 60)
    print()

    # Check icon
    if not ICON_PATH.exists():
        print("ERROR: icon.png not found. Generating...")
        from PIL import Image, ImageDraw
        img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, 255, 255], radius=51, fill=(50, 80, 200, 255))
        d.rounded_rectangle([32, 32, 223, 223], radius=42, outline=(255, 255, 255, 220), width=13)
        d.polygon([(85, 64), (85, 192), (170, 128)], fill=(255, 255, 255, 240))
        img.resize((64, 64), Image.LANCZOS).save(ICON_PATH, "PNG")
        print("OK: icon.png generated.")

    # Check PyInstaller
    try:
        import PyInstaller  # noqa: F401
        print("OK: PyInstaller found.")
    except ImportError:
        print("PyInstaller not installed. Installing...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    # Clean old builds
    for path in [BUILD_DIR, DIST_DIR]:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
            print(f"Cleaned: {path}")

    # Build command
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--noconsole",
        "--name", "LaunchPad",
        f"--icon={ICON_PATH}",
        f"--distpath={DIST_DIR}",
        f"--workpath={BUILD_DIR}",
        f"--specpath={PROJECT_DIR}",
    ]

    if VERSION_FILE.exists():
        cmd.append(f"--version-file={VERSION_FILE}")

    for mod in discover_hidden_imports(MAIN_SCRIPT):
        cmd.append(f"--hidden-import={mod}")
        print(f"Hidden import: {mod}")

    cmd.append(f"--add-data={ICON_PATH};.")
    cmd.append(str(MAIN_SCRIPT))

    print(f"Running: {' '.join(cmd)}")
    print()

    try:
        subprocess.check_call(cmd)
    except subprocess.CalledProcessError:
        print("\nERROR: Build failed!")
        sys.exit(1)

    # Rename to versioned name
    default_exe = DIST_DIR / "LaunchPad.exe"
    final_exe = DIST_DIR / out_name
    if default_exe.exists():
        default_exe.rename(final_exe)
        size_mb = final_exe.stat().st_size / (1024 * 1024)
        print(f"\n{'=' * 60}")
        print(f"  SUCCESS: {final_exe}")
        print(f"  Size: {size_mb:.1f} MB")
        print(f"{'=' * 60}")
    else:
        print("\nERROR: LaunchPad.exe not found after build!")
        sys.exit(1)

if __name__ == "__main__":
    build()