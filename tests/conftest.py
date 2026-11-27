"""The protocol package is tested on its own, without Home Assistant: import it as a top-level package."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "nowmean"))
