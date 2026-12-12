"""Run only local callback tests with no inherited database or cloud credentials."""
import os
from pathlib import Path
import subprocess
import sys

service = Path(__file__).resolve().parents[3] / "releases/agentic"
env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "WINDIR", "LANG") if k in os.environ}
env.update(AWS_EC2_METADATA_DISABLED="true", AGENTIC_DATABASE_URL="sqlite:///:memory:",
           PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1")
raise SystemExit(subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                  "checkout/tests/test_callback_worker.py"], cwd=service, env=env))
