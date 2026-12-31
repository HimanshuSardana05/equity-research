"""The combination events live in pipeline/combos.py, because the site's Best setups uses them too."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from combos import *  # noqa: E402,F401,F403
