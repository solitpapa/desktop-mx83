"""Produce a candidate hash lock for the exact R4 dependency snapshot, using PyPI metadata."""
import concurrent.futures
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

def get_hashes(line):
    name, version = line.split("==", 1)
    url = "https://pypi.org/pypi/" + urllib.parse.quote(name, safe="") + "/" + urllib.parse.quote(version, safe="") + "/json"
    with urllib.request.urlopen(url, timeout=30) as response:
        if urllib.parse.urlsplit(response.geturl()).hostname != "pypi.org":
            raise ValueError("Unexpected registry redirect")
        data = json.load(response)
    if str(data["info"]["version"]) != version:
        raise ValueError(f"Unexpected version: {name}")
    hashes = sorted({entry["digests"]["sha256"] for entry in data["urls"] if not entry.get("yanked", False)})
    if not hashes or not all(re.fullmatch(r"[a-f0-9]{64}", digest) for digest in hashes):
        raise ValueError(f"No valid hashes: {name}=={version}")
    return line + " " + " ".join("--hash=sha256:" + digest for digest in hashes)

def main():
    pins = Path(sys.argv[1]).read_text().splitlines()
    pins = [line.strip() for line in pins if line.strip() and not line.startswith("#")]
    if not all(re.fullmatch(r"[a-zA-Z0-9_.-]+==[a-zA-Z0-9_.!+-]+", line) for line in pins):
        raise ValueError("Non-exact requirement")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        result = list(pool.map(get_hashes, pins))
    Path(sys.argv[2]).write_text("# Candidate lock: exact R4 versions, non-yanked PyPI distributions.\n" + "\n".join(result) + "\n")
    print(f"Generated hashes for {len(result)} pinned distributions; validation required before main use.")

if __name__ == "__main__":
    main()
