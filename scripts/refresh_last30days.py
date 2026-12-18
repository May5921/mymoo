"""Operator-scheduled refresh; no user data or model credentials forwarded."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def refresh(engine, output, domain):
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Only explicitly configured public domains, never account preferences.
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR")}
    with tempfile.TemporaryFile() as raw:
        subprocess.run([sys.executable, str(Path(engine).resolve()), "--discover", domain, "--discover-shallow", "--emit=json"], env=env, stdout=raw, timeout=240, check=True)
        raw.seek(0)
        body = raw.read(1024 * 1024 + 1)
    if len(body) > 1024 * 1024:
        raise ValueError("snapshot too large")
    data = json.loads(body)
    if not isinstance(data, dict) or data.get("kind") != "discovery" or data.get("schema_version") != "1.1" or not isinstance(data.get("results"), list) or data.get("outcome") not in ("ok", "nothing-solid"):
        raise ValueError("invalid discovery snapshot")
    # Preserve a valid previous snapshot when sources are degraded.
    if not data["results"] and output.exists():
        return False
    fd, temp = tempfile.mkstemp(prefix=".last30days-", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, output)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--domain", default="AI agents")
    args = parser.parse_args()
    print("updated" if refresh(args.engine, args.output, args.domain) else "retained previous snapshot")
