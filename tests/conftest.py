"""Stub out the vastai SDK so tests can import vast_automation modules."""
import sys
import types
from unittest.mock import MagicMock

# The `vastai` PyPI package (v0.5) installs vast.py as a CLI, not a Python
# package. Stub it here so all test modules can import without a real SDK.
if "vastai" not in sys.modules:
    stub = types.ModuleType("vastai")
    stub.VastAI = MagicMock  # type: ignore[attr-defined]
    sys.modules["vastai"] = stub
