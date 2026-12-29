import sys
from pathlib import Path

# Make `backend_api` importable whether pytest runs from the repo root or backend_api/.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
