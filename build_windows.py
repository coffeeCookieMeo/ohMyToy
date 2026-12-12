"""Build with Python 3.13, PyInstaller 6 and Pillow on Windows x64."""
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "dist"
work = out / "build"
work.mkdir(parents=True, exist_ok=True)
icon = work / "PBZ.ico"
image = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((0, 0, 255, 255), radius=60, fill="#64e0bf")
draw.line([(28, 134), (77, 134), (103, 68), (140, 191), (170, 120), (225, 120)],
          fill="#11151e", width=18, joint="curve")
image.save(icon)
subprocess.run([
    sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "--onefile", "--windowed",
    "--noupx", "--name", "PBZ-Link", "--icon", str(icon), "--specpath", str(work),
    "--collect-submodules", "websockets", "--collect-submodules", "bleak.backends.winrt",
    "--collect-all", "winrt", "--hidden-import", "manaka_devices.dglab_v4_hub",
    "--add-data", str(root / "manaka_devices/LICENSE.md") + ";manaka_devices",
    "--workpath", str(work), "--distpath", str(out), "--exclude-module", "PIL",
    "--add-data", str(root / "examples/pbz-hit.jsonl") + ";examples",
    "--add-data", str(icon) + ";.", str(root / "pbz_desktop.py"),
], cwd=root, check=True)
