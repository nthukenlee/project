"""NTHU hand-painted 2D campus adventure."""

__version__ = "2.0.0"

import sys
from pathlib import Path
vendor=Path(__file__).resolve().parents[1]/"vendor"
if vendor.is_dir(): sys.path.insert(0,str(vendor))
