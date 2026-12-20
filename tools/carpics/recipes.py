# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Standout Vehicles' part words (engine/standoutdata.py RECIPES) as JSON for tools/carpics/render.mjs:
{"<model>:<preset>": ["<part word>", ...]}, hex, 8 digits. Run: python3 -I tools/carpics/recipes.py"""
import importlib.util
import json
import sys
from pathlib import Path

p = Path(__file__).resolve().parents[2] / 'engine' / 'standoutdata.py'
spec = importlib.util.spec_from_file_location('standoutdata', p)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
json.dump({f'{m:08x}:{pr:08x}': [f'{w:08x}' for w in r['parts']] for (m, pr), r in mod.RECIPES.items()}, sys.stdout)
