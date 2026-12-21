"""Print pip arguments for the Home Assistant components the tests load.

Versions follow Home Assistant's own constraints file.
"""

import json
from pathlib import Path

import homeassistant.components as components

ROOT = Path(components.__file__).parent
COMPONENTS = ["conversation", "camera", "image", "image_upload", "ffmpeg", "stream", "tts"]

print("-c", ROOT.parent / "package_constraints.txt")
print("habluetooth")  # Installed unpinned by the test harness, too new for its fixtures.

for name in COMPONENTS:
    manifest = ROOT / name / "manifest.json"
    if manifest.exists():
        for req in json.loads(manifest.read_text()).get("requirements", []):
            print(req)
