"""Generate Arc Reactor .ico and create a one-click JARVIS Desktop shortcut."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

from core.config import PROJECT_ROOT
from gui.tray import create_reactor_icon

ICON_PATH = PROJECT_ROOT / "gui" / "static" / "jarvis.ico"


def generate_icon(out_path: Path | None = None) -> Path:
    """Create a multi-size glowing cyan Arc Reactor .ico file."""
    target = out_path or ICON_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    img = create_reactor_icon(size=256)
    img.save(
        str(target),
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)],
    )
    return target


def get_desktop_dir() -> Path:
    """Return active Windows Desktop directory (supports OneDrive Desktop)."""
    onedrive_desktop = Path.home() / "OneDrive" / "Desktop"
    if onedrive_desktop.exists():
        return onedrive_desktop
    return Path.home() / "Desktop"


def create_desktop_shortcut() -> tuple[bool, str]:
    """Create JARVIS.lnk on the Desktop launching JARVIS in standalone desktop app mode."""
    icon = generate_icon()
    if sys.platform != "win32":
        return False, f"Icon saved to {icon}. Desktop .lnk creation is Windows-only."

    py_exe = Path(sys.executable)
    pyw = py_exe.with_name("pythonw.exe")
    target_exe = str(pyw if pyw.exists() else py_exe)
    main_py = str(PROJECT_ROOT / "main.py")
    desktop = get_desktop_dir()
    lnk_path = desktop / "JARVIS.lnk"

    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{str(lnk_path).replace(chr(39), chr(39)*2)}'); "
        f"$s.TargetPath = '{target_exe.replace(chr(39), chr(39)*2)}'; "
        f"$s.Arguments = '\"{main_py}\" --gui --app-window --mode always'; "
        f"$s.WorkingDirectory = '{str(PROJECT_ROOT).replace(chr(39), chr(39)*2)}'; "
        f"$s.IconLocation = '{str(icon).replace(chr(39), chr(39)*2)},0'; "
        "$s.Description = 'JARVIS Tamil-First AI Voice Assistant'; "
        "$s.Save(); "
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode == 0 and lnk_path.exists():
        return True, f"Desktop shortcut created: {lnk_path}"
    return False, (proc.stderr or proc.stdout or "Failed to create shortcut.").strip()


if __name__ == "__main__":
    ok, msg = create_desktop_shortcut()
    print(msg)
    raise SystemExit(0 if ok else 1)
