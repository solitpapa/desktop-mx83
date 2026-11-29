"""Offline profiling of actual playlist enumeration and history DB code; no real user data."""
import gc
import json
import platform
import sqlite3
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

from qobuz_dl import core, db, qopy

SIZES = (1000, 5000, 10000, 25000)

def measured(fn):
    gc.collect()
    tracemalloc.start()
    start, cpu = time.perf_counter(), time.process_time()
    result = fn()
    elapsed, cpu_used = time.perf_counter() - start, time.process_time() - cpu
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, {"wall_ms": round(elapsed * 1000, 3), "cpu_ms": round(cpu_used * 1000, 3), "python_peak_mib": round(peak / 1048576, 3)}

def playlist(n, root):
    client = qopy.Client.__new__(qopy.Client)
    offsets = []
    count = 0
    totals = []
    def fake_api(endpoint, **kwargs):
        assert endpoint == "playlist/get", endpoint
        offset = kwargs["offset"]
        offsets.append(offset)
        return {"name": "Synthetic", "tracks_count": n, "tracks": {"items": [
            {"id": i + 1, "title": f"Track {i+1}", "performer": {"name": f"Artist {i%100}"}, "album": {"id": i//12, "title": f"Album {i//12}"}}
            for i in range(offset, min(offset + 500, n))
        ]}}
    client.api_call = fake_api
    app = core.QobuzDL.__new__(core.QobuzDL)
    app.client, app.cancel_event, app.directory = client, None, root
    app.smart_discography, app.no_m3u_for_playlists = False, True
    def record(track_id, album, directory):
        nonlocal count
        count += 1
        assert track_id == count and not album
    app.download_from_id = record
    with patch.object(core, "ui_emitter", lambda e: totals.append(e["count"])):
        app.handle_url("https://play.qobuz.com/playlist/1")
    assert count == n and totals == [n] and offsets == list(range(0,n,500)), (count, totals, offsets)
    return {"tracks":count, "pages":len(offsets)}

def history(n, path):
    with sqlite3.connect(path, cached_statements=0) as con:
        db._ensure_gui_download_history_table(con)
        con.executemany("INSERT INTO gui_download_history(audio_path, title, updated_at, history_seq) VALUES(?,?,?,?)",
                        ((db.GUI_PENDING_TRACK_PREFIX + str(i), f"Track {i}", float(i), i) for i in range(1,n+1)))
        query = "SELECT COALESCE(MAX(history_seq), 0) + 1 FROM gui_download_history"
        indexed_plan = str(con.execute("EXPLAIN QUERY PLAN " + query).fetchall())
        def measure_max():
            for _ in range(500):
                assert con.execute(query).fetchone()[0] == n+1
        _, indexed = measured(measure_max)
        con.execute("DROP INDEX idx_gui_history_seq")
        baseline_plan = str(con.execute("EXPLAIN QUERY PLAN " + query).fetchall())
        _, baseline = measured(measure_max)
        db._ensure_gui_download_history_table(con)
    with patch.object(db, "get_qobuz_db_path", return_value=str(path)):
        def load():
            rows = db.list_gui_download_history()
            assert len(rows) == n
            assert rows[0]["slot_track_id"] == "1"
            assert rows[-1]["slot_track_id"] == str(n)
            return len(rows)
        count, history_load = measured(load)
    return {"count":count, "max_500_no_index":baseline, "max_500_indexed":indexed, "indexed_plan":indexed_plan, "baseline_plan":baseline_plan, "load_history":history_load}

def main():
    report = {"platform": platform.platform(), "architecture":platform.machine(),
              "scope":"Actual Python playlist pagination/dispatch and history SQLite/load; synthetic input, network/audio stubbed; not whole GUI or real downloads", "sizes":[]}
    with tempfile.TemporaryDirectory() as root:
        for n in SIZES:
            p, pm = measured(lambda: playlist(n,root))
            p2, pm2 = measured(lambda: playlist(n,root))
            h = history(n,Path(root)/f"history-{n}.sqlite")
            report["sizes"].append({"n":n,"playlist":p,"playlist_pass_1":pm,"playlist_pass_2":pm2,"history":h})
    print(json.dumps(report,indent=2))
if __name__ == "__main__":
    main()
