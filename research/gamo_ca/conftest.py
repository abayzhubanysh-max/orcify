"""Графтық жоспарлағыш тесттері үшін импорт жолдары."""

import sys
from pathlib import Path

for name in ("packages", "scripts"):
    sys.path.insert(0, str(Path(__file__).resolve().parent / name))
