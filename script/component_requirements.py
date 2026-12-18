"""Print the pinned requirements of the Home Assistant components the tests load."""

import json
from pathlib import Path

import homeassistant.components as components

ROOT = Path(components.__file__).parent
COMPONENTS = ["conversation", "camera", "image", "image_upload", "ffmpeg", "stream", "tts"]

for name in COMPONENTS:
    manifest = ROOT / name / "manifest.json"
    if manifest.exists():
        for req in json.loads(manifest.read_text()).get("requirements", []):
            print(req)
