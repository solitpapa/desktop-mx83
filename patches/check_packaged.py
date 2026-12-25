"""Launch the actual unpacked ARM64 app, then test its served collection UI."""
import os
import plistlib
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen
from PyInstaller.archive.readers import CArchiveReader

app = Path(sys.argv[1]).resolve()
info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
assert info["CFBundleIdentifier"] == "com.github.peykc.qobuz-dl-gui.custom.r22"
assert info["CFBundleVersion"] == "1.4.122"
exe = app / "Contents/MacOS" / info["CFBundleExecutable"]
archive = CArchiveReader(str(exe))
pyz = archive.open_embedded_archive(next(k for k in archive.toc if k.endswith(".pyz")))
version = pyz.extract("qobuz_dl.version")
namespace = {}
exec(version, namespace)
assert namespace["APP_DISPLAY_TITLE"] == "Qobuz-DL | v1.4.1 | Build R22"
print("Packaged version:", namespace["APP_DISPLAY_TITLE"], flush=True)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
base = f"http://127.0.0.1:{port}"
with tempfile.TemporaryDirectory() as work:
    root = Path(work) / "upstream/qobuz_dl/gui"
    root.mkdir(parents=True)
    env = dict(os.environ, QOBUZ_DL_GUI_PORT=str(port))
    proc = subprocess.Popen([str(exe)], env=env, start_new_session=True)
    try:
        for attempt in range(120):
            try:
                with urlopen(base + "/", timeout=2) as response:
                    html = response.read().decode()
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("The unpacked executable did not serve its UI")
        for marker in ["Build R22", "My Collection · R22", "playlist-all", "playlist-sort", "playlist-direction"]:
            assert marker in html, marker
        (root / "index.html").write_text(html)
        for name in ["app.js", "style.css", "js/features/search/searchController.js",
                     "js/features/queue/queueInternals.js", "js/features/download/downloadStartPause.js"]:
            url = "/gui/" + name + "?v=custom22"
            assert url in html, url
            with urlopen(base + url, timeout=5) as response:
                data = response.read()
            assert data == (Path("upstream/qobuz_dl/gui") / name).read_bytes(), name
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        test = Path("patches/test_collection_ui.cjs").resolve()
        subprocess.run(["node", str(test)], cwd=work, check=True)
        print("Unpacked app served R22 assets; 262 to 263 collection scenario passed")
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=15)
