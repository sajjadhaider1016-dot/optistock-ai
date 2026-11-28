import os
import sys
from pathlib import Path

os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("RATE_LIMITS_ENABLED", "false")  # test_security.py turns them on
os.environ.setdefault("DATABASE_URL", "sqlite:///" + (Path(__file__).parent / "_test.db").as_posix())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
