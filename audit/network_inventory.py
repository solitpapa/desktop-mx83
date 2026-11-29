"""Static inventory, including dynamic network sinks; no service credentials or requests."""
import json
import re
import sys
from pathlib import Path
root = Path(sys.argv[1])
patterns = re.compile(r'https?://|requests\.(?:get|post|request|Session)\b|(?:\b(?:session|_session)\.(?:get|post|request))|urlopen\(|\bfetch\(|\b(?:EventSource|WebSocket|XMLHttpRequest)\(|(?:window\.open|webbrowser\.open)\(|\bimg\.src\s*=|verify\s*=\s*False')
out = []
for p in sorted(root.rglob("*")):
    if p.suffix not in {".py",".js",".html",".css"} or not p.is_file():
        continue
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
        if patterns.search(line):
            out.append({"path":str(p.relative_to(root)),"line":i,"text":line.strip()[:300]})
print(json.dumps({"scope":"Static source inventory; dynamic destinations, redirects and imported dependencies require runtime observation", "matches":out},indent=2))
