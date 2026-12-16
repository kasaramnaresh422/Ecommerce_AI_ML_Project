from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / ".cloudflare-assets"

for directory in ("static", "templates"):
    target = ASSETS / directory
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / directory, target)
