"""One systemd socket connection per page. Never inherit May secrets."""
import subprocess
import sys
from urllib.parse import urlsplit


def main():
    line = sys.stdin.buffer.readline(6100)
    if not line.endswith(b"\n"):
        return
    url = line.decode().strip()
    if urlsplit(url).scheme not in ("http", "https"):
        return
    cmd = ["/usr/local/bin/obscura", "fetch", url, "--dump", "html",
           "--timeout", "10", "--quiet"]
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env={"HOME": "/tmp", "LANG": "C.UTF-8"}) as child:
        raw = child.stdout.read(2097153)
        if len(raw) > 2097152:
            child.kill()
            return
        if child.wait() == 0:
            sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    main()
