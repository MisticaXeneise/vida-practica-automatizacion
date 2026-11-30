#!/usr/bin/env python3
"""Audita nombres de archivos de Drive para preparar la rotacion editorial."""
import json
from pathlib import Path
entries=json.loads(Path("drive-index.json").read_text(encoding="utf-8"))
for item in sorted(entries,key=lambda x:str(x.get("path","")).lower()):
    print(item.get("path",""))
