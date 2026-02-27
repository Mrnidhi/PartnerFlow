import sys
from pathlib import Path

# Add repo root to PYTHONPATH so `services.shared.*` and
# `services.agent_runtime.*` resolve in tests run from any cwd.
_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
