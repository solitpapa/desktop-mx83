"""Offline regression tests for custom filename and local privacy behavior."""
import configparser
import os
import tempfile
import unittest
from pathlib import Path
from flask import Flask
from qobuz_dl.track_artists import filename_track_artists as artists
from qobuz_dl.private_config import allowed_request, write_private_config, protect_existing_config, install_local_api_guard
from qobuz_dl.routes.config_routes import register_config_routes
from qobuz_dl.routes.update_routes import register_update_routes

class CustomArtistTests(unittest.TestCase):
    def test_primary_main_featured(self):
        track = {"performer":{"name":"A"}, "performers":"A, MainArtist - B, MainArtist - C, FeaturedArtist - D, Producer"}
        self.assertEqual(artists(track), "A, B, C")
    def test_primary_guest_only(self):
        self.assertEqual(artists({"performer":{"name":"A"}, "performers":"B, FeaturedArtist"}), "A, B")
    def test_role_order(self):
        self.assertEqual(artists({"performers":"A, Producer, MainArtist - B, FeaturedArtist"}), "A, B")
    def test_no_album_leak(self):
        self.assertEqual(artists({"performer":{"name":"A"},"album":{"artists":[{"name":"B"}]}}), "A")
    def test_slashes_and_duplicates(self):
        self.assertEqual(artists({"performer":{"name":"AC/DC"},"performers":"AC/DC, MainArtist - ac/dc, MainArtist - B\\C, FeaturedArtist"}), "ACDC, BC")
    def test_combined_primary(self):
        self.assertEqual(artists({"performer":{"name":"A & B"},"performers":"A, MainArtist - B, MainArtist - C, FeaturedArtist"}), "A, B, C")
    def test_duplicate_sources(self):
        self.assertEqual(artists({"performer":{"name":"A & B"},"artists":[{"name":"A","roles":["main-artist"]},{"name":"B","roles":["main-artist"]}],"performers":"A, MainArtist - B, MainArtist"}), "A, B")
    def test_structured(self):
        self.assertEqual(artists({"artists":[{"name":"A","roles":["main-artist"]},{"name":"B","roles":["featured-artist"]},{"name":"C","roles":["composer"]}]}), "A, B")
    def test_artist_comma(self):
        self.assertEqual(artists({"performers":"Tyler, The Creator, MainArtist - B, FeaturedArtist"}), "Tyler, The Creator, B")
    def test_missing_various(self):
        self.assertEqual(artists({"performer":{"name":"Various Artists"}}, "Various Artists"), "")
        self.assertEqual(artists({"performer":None}, "A"), "A")
    def test_real_filename_formatter(self):
        from qobuz_dl.downloader import Download
        attrs = Download._get_filename_attr("A", {"title":"Song","performer":{"name":"A"},"performers":"A, MainArtist - B, FeaturedArtist"}, "Song")
        self.assertEqual("{artist} - {tracktitle}".format(**attrs), "A, B - Song")
        self.assertEqual(attrs["track_artist"], "A, B")

class CustomSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "config.ini"
        cfg = configparser.ConfigParser()
        cfg["DEFAULT"] = {"user_auth_token":"synthetic-fixture","password":"synthetic-fixture","secrets":"synthetic-fixture","default_quality":"27"}
        write_private_config(self.path, cfg)
        app = Flask(__name__)
        install_local_api_guard(app)
        register_config_routes(app, config_file=str(self.path), on_config_updated=lambda cfg: None)
        register_update_routes(app, config_path=self.temp.name)
        self.client = app.test_client()
    def test_private_mode(self):
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            os.chmod(self.path, 0o644)
            protect_existing_config(self.path)
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
    def test_host_rebinding(self):
        self.assertEqual(self.client.get("/api/config", headers={"Host":"example.invalid"}).status_code,403)
    def test_cross_origin(self):
        self.assertEqual(self.client.get("/api/config", headers={"Origin":"http://example.invalid"}).status_code,403)
    def test_same_site_other_port(self):
        self.assertFalse(allowed_request("127.0.0.1","http://localhost:9000/",None,"same-site"))
    def test_nonloopback(self):
        self.assertFalse(allowed_request("192.0.2.1","http://localhost:9000/"))
    def test_no_secret_leak(self):
        res=self.client.get("/api/config")
        self.assertEqual(res.status_code,200)
        for key in ("user_auth_token","password","secrets"):
            self.assertNotIn(key,res.get_json()["config"])
        self.assertEqual(res.headers["Cache-Control"],"no-store")
    def test_no_secret_override(self):
        res=self.client.post("/api/config",json={"user_auth_token":"replacement-fixture","default_quality":"6"})
        self.assertEqual(res.status_code,200)
        cfg=configparser.ConfigParser()
        cfg.read(self.path)
        self.assertEqual(cfg["DEFAULT"]["user_auth_token"],"synthetic-fixture")
        self.assertEqual(cfg["DEFAULT"]["default_quality"],"6")
    def test_updater_disabled(self):
        self.assertFalse(self.client.get("/api/update/check?force=1").get_json()["update_available"])
        self.assertEqual(self.client.post("/api/update/install",json={}).status_code,403)


class CustomArtworkTests(unittest.TestCase):
    def _run_tracks(self, *, embed, skip, missing=False):
        from unittest.mock import patch, MagicMock
        from qobuz_dl.downloader import Download
        from qobuz_dl.metadata import _embed_flac_img
        from pathlib import Path
        results = []
        temp_paths = []
        with tempfile.TemporaryDirectory() as tmp:
            # Existing sidecar belongs to an unrelated release: never reuse or delete.
            stale = Path(tmp) / "cover.jpg"
            stale.write_bytes(b"old")
            client = MagicMock()
            client.get_track_url.return_value = {"url":"https://example.invalid/audio", "sampling_rate":44.1, "bit_depth":16}
            def cover(url, directory, **kwargs):
                Path(directory, "cover.jpg").write_bytes(url.encode())
            def tag(directory, count, parse, meta, album, is_track, is_mp3, multi, *, cover_dir):
                self.assertEqual(Path(directory).resolve(), Path(tmp).resolve())
                audio = MagicMock()
                if cover_dir is not None:
                    temp_paths.append(cover_dir)
                    _embed_flac_img(cover_dir, audio)
                pictures = audio.add_picture.call_args_list
                results.append(pictures[0].args[0].data if pictures else None)
            with patch("qobuz_dl.downloader._get_extra", side_effect=cover) as get_art:
                for n in (1, 2):
                    client.get_track_meta.return_value = {
                        "id":n,"title":f"Track {n}","performer":{"name":"Artist"},
                        "album":{"id":n,"title":f"Album {n}","artist":{"name":"Artist"},
                                 "image":{} if missing and n == 2 else {"large":f"https://example.invalid/{n}.jpg"}}}
                    d = Download(client, str(n), tmp, 6, embed_art=embed, no_cover=skip, folder_format=".", source_queue_url="https://example.invalid/playlist/1")
                    with patch.object(d, "_download_and_tag", side_effect=tag):
                        d.download_track()
                self.assertEqual(get_art.call_count, (1 if missing else 2) if embed and not skip else 0)
            self.assertEqual(stale.read_bytes(), b"old")
            self.assertEqual(list(Path(tmp).iterdir()), [stale])
        self.assertTrue(all(not Path(x).exists() for x in temp_paths))
        return results

    def test_artwork_isolated_for_each_track(self):
        self.assertEqual(self._run_tracks(embed=True, skip=False), [b"https://example.invalid/1.jpg", b"https://example.invalid/2.jpg"])

    def test_missing_second_cover_does_not_inherit_first(self):
        self.assertEqual(self._run_tracks(embed=True, skip=False, missing=True), [b"https://example.invalid/1.jpg", None])

    def test_no_art_requests_when_embedding_disabled(self):
        self.assertEqual(self._run_tracks(embed=False, skip=False), [None, None])

    def test_skip_cover_overrides_embedding(self):
        self.assertEqual(self._run_tracks(embed=True, skip=True), [None, None])


class CustomR5Tests(unittest.TestCase):
    def test_gui_track_destinations(self):
        from unittest.mock import Mock
        from qobuz_dl.core import QobuzDL
        with tempfile.TemporaryDirectory() as root:
            client = QobuzDL.__new__(QobuzDL)
            client.client = Mock()
            client.directory = root
            client.download_from_id = Mock()
            url = "https://play.qobuz.com/track/123"
            client.handle_url(url + "#playlist=Sylwester%20MH")
            client.download_from_id.assert_called_once_with(
                "123", False, os.path.join(root, "Sylwester MH"), folder_format_override=".")
            client.handle_url(url + "#root")
            client.download_from_id.assert_called_with("123", False, root, folder_format_override=".")
            client.handle_url(url)
            client.download_from_id.assert_called_with("123", False)
            os.symlink(root, os.path.join(root, "link"))
            with self.assertRaises(ValueError):
                client.handle_url(url + "#playlist=link")

    def test_playlist_formats(self):
        from qobuz_dl.core import playlist_folder_plan
        self.assertEqual(playlist_folder_plan("/library", "Chillout", "."), ("/library/Chillout", None))
        self.assertEqual(playlist_folder_plan("/library", "Chillout", "{playlist}"), ("/library/Chillout", "."))
        self.assertEqual(playlist_folder_plan("/library", "Chillout", "Music/{playlist}/{album}"), ("/library/Music/Chillout", "{album}"))
        for bad in ("../{playlist}", "{artist}/{playlist}", "{playlist}/{playlist}", "{playlist}/.."):
            with self.assertRaises(ValueError):
                playlist_folder_plan("/library", "Chillout", bad)

    def test_cover_original_falls_back_to_large(self):
        from unittest.mock import patch
        from qobuz_dl.downloader import _get_extra
        with tempfile.TemporaryDirectory() as root:
            def download(url, path, *args, **kw):
                if "_org." in url:
                    Path(path).write_bytes(b"partial")
                    raise ConnectionError("not available")
                Path(path).write_bytes(b"correct")
            with patch("qobuz_dl.downloader.tqdm_download", side_effect=download) as mock:
                _get_extra("https://example.invalid/art_600.jpg", root, og_quality=True)
                self.assertEqual(mock.call_count, 2)
            self.assertEqual(Path(root, "cover.jpg").read_bytes(), b"correct")

    def test_gui_checks_disk_even_when_legacy_database_flag_false(self):
        from qobuz_dl.routes.download_routes import _download_overrides
        self.assertIs(_download_overrides({"no_db": False})["no_db"], True)

    def test_flac_picture_persists_on_disk(self):
        from mutagen.flac import FLAC
        from qobuz_dl.metadata import _embed_flac_img
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "test.flac")
            info = b"\x10\x00\x10\x00" + b"\x00"*6 + ((44100 << 44) | (1 << 41) | (15 << 36)).to_bytes(8,"big") + b"\x00"*16
            path.write_bytes(b"fLaC\x80\x00\x00\x22" + info)
            Path(root, "cover.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            audio = FLAC(path)
            _embed_flac_img(root, audio)
            audio.save()
            self.assertEqual(FLAC(path).pictures[0].data, b"\xff\xd8\xff\xd9")


class CustomR6LyricsTests(unittest.TestCase):
    def test_embedded_lyrics_round_trip(self):
        from mutagen.flac import FLAC
        from qobuz_dl.metadata import write_lyrics_metadata
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "test.flac")
            info = b"\x10\x00\x10\x00" + b"\x00"*6 + ((44100 << 44) | (1 << 41) | (15 << 36)).to_bytes(8,"big") + b"\x00"*16
            path.write_bytes(b"fLaC\x80\x00\x00\x22" + info)
            body = "[00:01.00] Synthetic test line\n[00:02.00] Second line"
            self.assertTrue(write_lyrics_metadata(str(path), body))
            self.assertEqual(FLAC(path)["LYRICS"], [body])
            self.assertEqual(list(Path(root).iterdir()), [path])


class CustomR7ArtistTagTests(unittest.TestCase):
    def write_fixture(self, root, track, *, istrack=True, tag_options=None, preexisting=False):
        from mutagen.flac import FLAC, Picture
        from qobuz_dl.metadata import tag_flac
        path, target = Path(root, "input.flac"), Path(root, "output.flac")
        info = b"\x10\x00\x10\x00" + b"\x00"*6 + ((44100 << 44) | (1 << 41) | (15 << 36)).to_bytes(8,"big") + b"\x00"*16
        path.write_bytes(b"fLaC\x80\x00\x00\x22" + info)
        if preexisting:
            audio = FLAC(path)
            audio["ARTIST"] = ["Old Artist"]
            audio["LYRICS"] = ["Synthetic test lyrics"]
            pic = Picture()
            pic.type, pic.mime, pic.data = 3, "image/jpeg", b"\xff\xd8\xff\xd9"
            audio.add_picture(pic)
            audio.save()
        album = track.get("album", {})
        tag_flac(str(path), root, str(target), track, album, istrack=istrack, tag_options=tag_options)
        self.assertFalse(path.exists())
        return FLAC(target)

    def test_two_independent_vorbis_comments_and_album_artist(self):
        track = {"title":"Synthetic Track", "performer":{"name":"Artist A"}, "performers":"Artist A, MainArtist - Artist B, MainArtist", "album":{"title":"Synthetic Album","artist":{"name":"Artist A & Artist B"}}}
        with tempfile.TemporaryDirectory() as root:
            audio = self.write_fixture(root, track, preexisting=True)
            self.assertEqual(audio["ARTIST"], ["Artist A", "Artist B"])
            self.assertEqual([v for k,v in audio.tags if k.upper()=="ARTIST"], ["Artist A", "Artist B"])
            self.assertEqual(audio["ALBUMARTIST"], ["Artist A & Artist B"])
            self.assertEqual(audio["LYRICS"], ["Synthetic test lyrics"])
            self.assertEqual(audio.pictures[0].data, b"\xff\xd8\xff\xd9")

    def test_comma_in_name_and_slashes_not_split_or_removed(self):
        from qobuz_dl.track_artists import track_artist_names
        track = {"title":"Synthetic", "performer":{"name":"AC/DC"}, "performers":"AC/DC, MainArtist - ac/dc, MainArtist - Name, With Comma, FeaturedArtist - Producer, Producer"}
        self.assertEqual(track_artist_names(track), ["AC/DC","Name, With Comma"])
        self.assertEqual(artists(track), "ACDC, Name, With Comma")
        with tempfile.TemporaryDirectory() as root:
            audio = self.write_fixture(root, track, istrack=False)
            self.assertEqual(audio["ARTIST"], ["AC/DC","Name, With Comma"])

    def test_no_album_artist_fallback_or_various_artists(self):
        track = {"title":"Synthetic","performer":{"name":"Various Artists"},"album":{"artist":{"name":"Unrelated Album Artist"}}}
        with tempfile.TemporaryDirectory() as root:
            audio = self.write_fixture(root, track)
            self.assertEqual(audio["ARTIST"], ["Unknown Artist"])
            self.assertEqual(audio["ALBUMARTIST"], ["Unrelated Album Artist"])

    def test_disabled_track_artist_preserves_original(self):
        track = {"title":"Synthetic","performer":{"name":"Artist A"},"performers":"Artist B, FeaturedArtist"}
        with tempfile.TemporaryDirectory() as root:
            audio = self.write_fixture(root, track, tag_options={"no_track_artist_tag":True}, preexisting=True)
            self.assertEqual(audio["ARTIST"], ["Old Artist"])


class CustomR8FullTitleTests(unittest.TestCase):
    def write_title(self, track, *, disable=False):
        from mutagen.flac import FLAC
        from qobuz_dl.downloader import _track_metadata_display_title
        from qobuz_dl.metadata import tag_flac
        with tempfile.TemporaryDirectory() as root:
            path, target = Path(root, "input.flac"), Path(root, "output.flac")
            info = b"\x10\x00\x10\x00" + b"\x00"*6 + ((44100 << 44) | (1 << 41) | (15 << 36)).to_bytes(8,"big") + b"\x00"*16
            path.write_bytes(b"fLaC\x80\x00\x00\x22" + info)
            audio = FLAC(path)
            audio["TITLE"] = ["Existing title"]
            audio["LYRICS"] = ["Synthetic lyrics"]
            audio.save()
            track = dict(track, performer={"name":"Artist A"}, performers="Artist A, MainArtist - Artist B, FeaturedArtist", album={"title":"Release","artist":{"name":"Artist A & Artist B"}})
            tag_flac(str(path), root, str(target), track, track["album"],
                     tag_options={"no_track_title_tag":disable},
                     tag_display_title=_track_metadata_display_title(track))
            audio = FLAC(target)
            self.assertEqual(audio["ARTIST"], ["Artist A","Artist B"])
            self.assertEqual(audio["ALBUMARTIST"], ["Artist A & Artist B"])
            self.assertEqual(audio["LYRICS"], ["Synthetic lyrics"])
            return audio["TITLE"][0]

    def test_remixer_in_separate_version_field(self):
        self.assertEqual(self.write_title({"title":"Synthetic Song","version":"Guest Artist Remix"}), "Synthetic Song (Guest Artist Remix)")

    def test_other_versions_preserved(self):
        for version in ("Extended Mix","Radio Edit","Original Mix","2024 Remaster","Live"):
            with self.subTest(version=version):
                self.assertEqual(self.write_title({"title":"Synthetic Song","version":version}), f"Synthetic Song ({version})")

    def test_title_already_contains_version(self):
        for title in ("Synthetic Song (Guest Artist Remix)","Synthetic Song [Guest Artist Remix]","Synthetic Song - Guest Artist Remix"):
            with self.subTest(title=title):
                self.assertEqual(self.write_title({"title":title,"version":"Guest Artist Remix"}), title)

    def test_raw_title_preserved_and_no_extra_suffix(self):
        self.assertEqual(self.write_title({"title":"Synthetic Song (2024 Remaster)"}), "Synthetic Song (2024 Remaster)")
        self.assertEqual(self.write_title({"title":"Synthetic Song"}), "Synthetic Song")
        self.assertEqual(self.write_title({"title":"Mixed Emotions","version":"Mix"}), "Mixed Emotions (Mix)")

    def test_classical_work_prefix_preserved(self):
        self.assertEqual(self.write_title({"title":"Movement","work":"Suite","version":"Live"}), "Suite: Movement (Live)")

    def test_disabled_title_tag_preserves_existing(self):
        self.assertEqual(self.write_title({"title":"Synthetic Song","version":"Extended Mix"},disable=True), "Existing title")


class CustomR22VersionTests(unittest.TestCase):
    def test_title_matches_version_and_build(self):
        from qobuz_dl.version import __version__, APP_DISPLAY_TITLE
        from qobuz_dl import version
        root = Path(version.__file__).parent
        self.assertEqual(__version__, "1.4.1+custom.22")
        self.assertEqual(APP_DISPLAY_TITLE, "Qobuz-DL | v1.4.1 | Build R22")
        self.assertIn(f"<title>{APP_DISPLAY_TITLE}</title>", (root / "gui" / "index.html").read_text())
        self.assertIn("webview.create_window(\n            APP_DISPLAY_TITLE,", (root / "gui_app.py").read_text())


class CustomR11IntegrityTests(unittest.TestCase):
    def make_flac(self, root):
        import wave, struct, subprocess
        from qobuz_dl.utils import flac_verifier_binary
        binary = flac_verifier_binary()
        self.assertIsNotNone(binary)
        wav = Path(root, "fixture.wav")
        path = Path(root, "fixture.flac")
        with wave.open(str(wav), "wb") as w:
            w.setparams((2, 2, 44100, 0, "NONE", "not compressed"))
            w.writeframes(b"".join(struct.pack("<hh", i % 2000, -(i % 2000)) for i in range(44100)))
        subprocess.run([binary, "-s", "-o", str(path), str(wav)], check=True)
        return path

    def test_valid_is_read_only(self):
        from qobuz_dl.utils import verify_flac_integrity
        with tempfile.TemporaryDirectory() as root:
            p = self.make_flac(root)
            before = p.read_bytes()
            stamp = p.stat().st_mtime_ns
            self.assertEqual(verify_flac_integrity(p), "md5-and-stream")
            self.assertEqual(p.read_bytes(), before)
            self.assertEqual(p.stat().st_mtime_ns, stamp)

    def test_missing_md5_distinguished(self):
        from qobuz_dl.utils import verify_flac_integrity
        with tempfile.TemporaryDirectory() as root:
            p = self.make_flac(root)
            raw = bytearray(p.read_bytes())
            raw[26:42] = b"\x00" * 16
            p.write_bytes(raw)
            self.assertEqual(verify_flac_integrity(p), "stream-only")

    def test_corrupt_md5_and_truncation(self):
        from qobuz_dl.utils import verify_flac_integrity
        with tempfile.TemporaryDirectory() as root:
            p = self.make_flac(root)
            raw = p.read_bytes()
            broken = bytearray(raw)
            broken[26] ^= 1
            p.write_bytes(broken)
            with self.assertRaises(ValueError):
                verify_flac_integrity(p)
            p.write_bytes(raw[:-100])
            with self.assertRaises(ValueError):
                verify_flac_integrity(p)

    def test_invalid_replacement_does_not_overwrite(self):
        from qobuz_dl.metadata import tag_flac
        with tempfile.TemporaryDirectory() as root:
            p = self.make_flac(root)
            target = Path(root, "original.flac")
            target.write_bytes(p.read_bytes())
            original = target.read_bytes()
            broken = bytearray(original)
            broken[26] ^= 1
            p.write_bytes(broken)
            track = {"title":"Synthetic", "performer":{"name":"Artist"}, "album":{"title":"Album","artist":{"name":"Artist"}}}
            with self.assertRaises(ValueError):
                tag_flac(str(p), root, str(target), track, track["album"],
                         tag_options={"verify_flac_integrity":True,"fix_md5s":True})
            self.assertEqual(target.read_bytes(), original)

    def test_missing_verifier_is_failure(self):
        from unittest.mock import patch
        from qobuz_dl.utils import verify_flac_integrity
        with patch("qobuz_dl.utils.flac_verifier_binary", return_value=None):
            with self.assertRaises(OSError):
                verify_flac_integrity("unused.flac")

    def test_gui_default_and_override(self):
        from qobuz_dl.routes.download_routes import _download_overrides
        self.assertIs(_download_overrides({})["verify_flac_integrity"], True)
        self.assertIs(_download_overrides({"verify_flac_integrity":False})["verify_flac_integrity"], False)


class CustomR12HistoryIntegrityTests(unittest.TestCase):
    def test_failed_attempt_does_not_change_previous_file_status(self):
        from unittest.mock import patch
        from qobuz_dl import db
        with tempfile.TemporaryDirectory() as root:
            p = Path(root, "track.flac")
            with patch.object(db, "get_qobuz_db_path", return_value=str(Path(root, "local.sqlite"))):
                db.record_flac_integrity(p, "md5-and-stream", track_id="123", title="Track", attempt=True)
                db.record_flac_integrity(p, "md5-mismatch", attempt=True, previous_kept=True, detail="Invalid replacement")
                row = db.list_flac_integrity()[0]
                self.assertEqual(row["file_status"], "md5-and-stream")
                self.assertEqual(row["attempt_status"], "md5-mismatch")
                self.assertEqual(row["previous_kept"], 1)
                db.record_flac_integrity(p, "stream-only")
                row = db.list_flac_integrity()[0]
                self.assertEqual(row["file_status"], "stream-only")
                self.assertEqual(row["attempt_status"], "md5-mismatch")
                db.record_flac_integrity(p, "md5-and-stream", attempt=True)
                self.assertEqual(db.get_flac_integrity_attempt(p), "md5-and-stream")

    def test_history_target_must_be_existing_original_flac_and_allowed(self):
        from qobuz_dl.db import select_history_redownload
        with tempfile.TemporaryDirectory() as root:
            p = Path(root, "a.flac").resolve()
            p.write_bytes(b"fixture")
            row = {"audio_path":str(p),"slot_track_id":"123","download_status":"downloaded"}
            self.assertEqual(select_history_redownload(str(p), [row], lambda p: True), (str(p), "123"))
            for rows in ([], [row,row], [dict(row,slot_track_id="x")],
                         [dict(row,attach_search_eligible=True)], [dict(row,substitute_lyric_title="Other")]):
                with self.assertRaises(ValueError):
                    select_history_redownload(str(p), rows, lambda p: True)
            with self.assertRaises(ValueError):
                select_history_redownload(str(p), [row], lambda p: False)
            link = Path(root, "link.flac")
            link.symlink_to(p)
            with self.assertRaises(ValueError):
                select_history_redownload(str(link), [row], lambda p: True)

    def test_exact_redownload_preserves_path_and_original_on_bad_md5(self):
        from unittest.mock import patch, MagicMock
        from qobuz_dl import db
        from qobuz_dl.downloader import Download
        fixture = CustomR11IntegrityTests()
        with tempfile.TemporaryDirectory() as root:
            path = fixture.make_flac(root)
            valid = path.read_bytes()
            target = Path(root, "Original name from playlist.flac").resolve()
            target.write_bytes(valid)
            original = target.read_bytes()
            broken = bytearray(valid)
            broken[26] ^= 1
            supplied = [bytes(broken), valid]
            def fake_download(_getter, filename, _desc, **kwargs):
                Path(filename).write_bytes(supplied.pop(0))
            track = {"id":123, "title":"New name", "track_number":1, "performer":{"name":"Artist"},
                     "duration":1,"album":{"id":999,"title":"Album","artist":{"name":"Artist"}}}
            d = Download(MagicMock(), "123", root, 6, track_format="{artist} - {tracktitle}",
                         redownload=True, exact_redownload_path=str(target),
                         tag_options={"verify_flac_integrity":True})
            with patch.object(db, "get_qobuz_db_path", return_value=str(Path(root, "local.sqlite"))), \
                 patch("qobuz_dl.downloader._download_track_with_fallback", side_effect=fake_download), \
                 patch("qobuz_dl.downloader._emit_track_marker") as marker:
                d._download_and_tag(root, 1, {"url":"https://example.invalid/audio"}, track, track, True, False)
                self.assertEqual(target.read_bytes(), original)
                self.assertEqual(db.get_flac_integrity_attempt(target), "md5-mismatch")
                d._download_and_tag(root, 1, {"url":"https://example.invalid/audio"}, track, track, True, False)
                self.assertEqual(db.get_flac_integrity_attempt(target), "md5-and-stream")
                self.assertFalse(Path(root, "Artist - New name.flac").exists())
                self.assertEqual(marker.call_args.kwargs["local_path"], str(target))

    def test_md5_specific_error(self):
        from qobuz_dl.utils import verify_flac_integrity, FLACMD5Mismatch
        with tempfile.TemporaryDirectory() as root:
            p = CustomR11IntegrityTests().make_flac(root)
            broken = bytearray(p.read_bytes())
            broken[26] ^= 1
            p.write_bytes(broken)
            with self.assertRaises(FLACMD5Mismatch):
                verify_flac_integrity(p)


class CustomR13WindowTests(unittest.TestCase):
    def test_persistence_clamping_and_corrupt_preferences(self):
        from qobuz_dl.gui_preferences import read_window_size, write_window_size
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(read_window_size(root), (1200, 820))
            write_window_size(root, 1450, 910)
            self.assertEqual(read_window_size(root), (1450, 910))
            self.assertEqual(read_window_size(root, (1280, 800)), (1248, 730))
            write_window_size(root, 20, 20)
            self.assertEqual(read_window_size(root), (1450, 910))
            Path(root, "window_size.json").write_text("{invalid")
            self.assertEqual(read_window_size(root), (1200, 820))


class CustomR14DurationTests(unittest.TestCase):
    def test_duration_mismatch_without_md5_and_rounding(self):
        from qobuz_dl.utils import verify_flac_integrity, FLACIntegrityError
        with tempfile.TemporaryDirectory() as root:
            p = CustomR11IntegrityTests().make_flac(root)
            raw = bytearray(p.read_bytes())
            raw[26:42] = b"\x00" * 16
            p.write_bytes(raw)
            original = p.read_bytes()
            for duration in (None, 0, "unknown", 1, 2):
                self.assertEqual(verify_flac_integrity(p, duration), "stream-only")
            with self.assertRaisesRegex(FLACIntegrityError, "duration"):
                verify_flac_integrity(p, 10)
            self.assertEqual(p.read_bytes(), original)

    def test_duration_failure_keeps_original(self):
        from qobuz_dl.metadata import tag_flac
        from qobuz_dl.utils import FLACIntegrityError
        with tempfile.TemporaryDirectory() as root:
            p = CustomR11IntegrityTests().make_flac(root)
            target = Path(root, "original.flac")
            target.write_bytes(p.read_bytes())
            original = target.read_bytes()
            track = {"title":"Synthetic", "duration":15, "performer":{"name":"Artist"}, "album":{"title":"Album","artist":{"name":"Artist"}}}
            with self.assertRaisesRegex(FLACIntegrityError, "duration"):
                tag_flac(str(p), root, str(target), track, track["album"],
                         tag_options={"verify_flac_integrity":True})
            self.assertEqual(target.read_bytes(), original)


    def test_optional_md5_repair_stages_flac_not_transfer_tmp(self):
        from mutagen.flac import FLAC
        from qobuz_dl.metadata import tag_flac
        with tempfile.TemporaryDirectory() as root:
            p = CustomR11IntegrityTests().make_flac(root)
            raw = bytearray(p.read_bytes())
            raw[26:42] = b"\x00" * 16
            p.write_bytes(raw)
            transfer = Path(root, ".01.tmp")
            p.rename(transfer)
            target = Path(root, "original.flac")
            track = {"title":"Synthetic", "duration":1, "performer":{"name":"Artist"}, "album":{"title":"Album","artist":{"name":"Artist"}}}
            self.assertEqual(tag_flac(str(transfer), root, str(target), track, track["album"],
                tag_options={"verify_flac_integrity":True,"fix_md5s":True}), "stream-only")
            self.assertTrue(FLAC(target).info.md5_signature)
            self.assertFalse(transfer.exists())
            self.assertFalse(list(Path(root).glob(".md5-*")))
            self.assertFalse(Path(root, ".01.flac").exists())


class CustomR15CollectionTests(unittest.TestCase):
    def test_membership_dates(self):
        from qobuz_dl.routes.search_routes import _collection_page
        raw = {"tracks":{"items":[
            {"id":1, "playlist_track":{"created_at":1700000000, "id":9}},
            {"id":2, "playlist_track_added_at":"2026-01-01T10:00:00Z"},
            {"id":3, "created_at":1700000000, "release_date_original":"2026-01-02"},
            {"id":4, "playlist_track_created_at":0, "added_at":1700000000000},
        ]}}
        rows = _collection_page(raw, "tracks", 0, 50)["items"]
        self.assertEqual(rows[0]["added_at"], "1700000000")
        self.assertEqual(rows[0]["entry_id"], "9")
        self.assertEqual(rows[1]["added_at"], "2026-01-01T10:00:00Z")
        self.assertNotIn("added_at", rows[2])
        self.assertEqual(rows[3]["added_at"], "1700000000000")

    def test_collection_metadata_only_and_paging(self):
        from qobuz_dl.routes.search_routes import _collection_page
        raw={"playlists":{"total":3,"items":[{"id":123,"name":"Mix","tracks_count":5000,"user_auth_token":"SECRET"},{"id":"https://evil.invalid","name":"Unsafe"}]}}
        page=_collection_page(raw,"playlists",0,2)
        self.assertEqual(page["items"],[{"id":"123","type":"playlist","title":"Mix","artist":"","tracks_count":5000}])
        self.assertEqual(page["next_offset"],2)
        self.assertTrue(page["has_more"])
        self.assertNotIn("SECRET",str(page))
        self.assertFalse(_collection_page({"tracks":{"items":[]}},"tracks",50,50)["has_more"])

    def test_collection_route_read_only_and_validation(self):
        from unittest.mock import MagicMock
        from qobuz_dl.routes.search_routes import register_search_routes
        q=MagicMock()
        q.client.get_user_playlists.return_value={"playlists":{"total":1,"items":[{"id":1,"name":"Test"}]}}
        q.client.api_call.return_value={"tracks":{"total":1,"items":[{"id":2,"title":"Track"}]}}
        q.client.get_favorite_tracks.return_value={"tracks":{"items":[{"id":3,"title":"Favorite"}]}}
        app=Flask(__name__)
        register_search_routes(app,get_qobuz=lambda:q)
        c=app.test_client()
        self.assertEqual(c.get("/api/my-collection").json["items"][0]["id"],"1")
        q.client.get_user_playlists.assert_called_once_with(50,0)
        self.assertEqual(c.get("/api/my-collection?kind=tracks&playlist_id=1&offset=50").json["items"][0]["id"],"2")
        q.client.api_call.assert_called_once_with("playlist/get",id="1",offset=50,limit=50)
        self.assertEqual(c.get("/api/my-collection?kind=tracks").json["items"][0]["id"],"3")
        self.assertEqual(c.get("/api/my-collection?kind=invalid").status_code,400)
        self.assertEqual(c.get("/api/my-collection?kind=tracks&playlist_id=bad").status_code,400)
        self.assertEqual(c.post("/api/my-collection",json={}).status_code,405)
        q.client.get_user_playlists.side_effect=RuntimeError("SECRET")
        res=c.get("/api/my-collection")
        self.assertEqual(res.status_code,502)
        self.assertNotIn("SECRET",res.get_data(as_text=True))

    def test_collection_all_categories(self):
        from unittest.mock import MagicMock
        from qobuz_dl.routes.search_routes import register_search_routes
        q=MagicMock()
        q.client.get_favorite_albums.return_value={"albums":{"items":[{"id":"abc123","title":"Album"}]}}
        q.client.get_favorite_artists.return_value={"artists":{"items":[{"id":7,"name":"Artist"}]}}
        app=Flask(__name__)
        register_search_routes(app,get_qobuz=lambda:q)
        c=app.test_client()
        self.assertEqual(c.get("/api/my-collection?kind=albums").json["items"][0]["id"],"abc123")
        self.assertEqual(c.get("/api/my-collection?kind=artists").json["items"][0]["type"],"artist")
        q.client.get_favorite_albums.assert_called_once_with(0,50)
        q.client.get_favorite_artists.assert_called_once_with(0,50)


class CustomR17HistoryOrderTests(unittest.TestCase):
    def test_completed_redownload_moves_existing_row_but_skip_lyrics_and_failure_do_not(self):
        from unittest.mock import patch
        from qobuz_dl import db
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root / (name + ".flac") for name in ("A", "B", "C")]
            for p in paths:
                p.write_bytes(b"fixture")
            with patch.object(db, "get_qobuz_db_path", return_value=str(root / "history.sqlite")):
                for p in paths:
                    db.upsert_gui_download_history(str(p), title=p.stem, download_status="downloaded",
                                                   lyric_type="synced", lyric_confidence="79")
                def order():
                    return [Path(r["audio_path"]).stem for r in db.list_gui_download_history()]
                self.assertEqual(order(), ["A", "B", "C"])
                db.upsert_gui_download_history(str(paths[0]), title="A", download_status="downloaded",
                                               download_detail="already-exists", move_to_end=True)
                self.assertEqual(order(), ["A", "B", "C"])
                db.upsert_gui_download_history(str(paths[0]), title="A", download_status="downloaded",
                                               download_detail="A.flac", move_to_end=True)
                self.assertEqual(order(), ["B", "C", "A"])
                row = db.list_gui_download_history()[-1]
                self.assertEqual(row["lyric_confidence"], "79")
                self.assertEqual(row["lyric_type"], "synced")
                db.update_gui_download_history_lyrics(str(paths[1]), lyric_type="none",
                                                      lyric_confidence="0")
                self.assertEqual(order(), ["B", "C", "A"])
                db.upsert_gui_download_history(str(paths[1]), title="B", download_status="failed",
                                               move_to_end=True)
                self.assertEqual(order(), ["B", "C", "A"])
                self.assertEqual(len(db.list_gui_download_history()), 3)

class CustomR18CollectionMetadataTests(unittest.TestCase):
    def test_quality_year_duration_and_safe_art(self):
        from qobuz_dl.routes.search_routes import _collection_page
        raw={"tracks":{"items":[{"id":1,"title":"Song","version":"Extended Mix","duration":196,
            "performer":{"name":"A"},"performers":"A, MainArtist - B, FeaturedArtist",
            "maximum_bit_depth":24,"maximum_sampling_rate":96,"hires_streamable":True,
            "album":{"release_date_original":"2023-02-01","image":{"large":"https://static.qobuz.com/test.jpg"}}},
            {"id":2,"title":"Unknown","album":{"maximum_bit_depth":24,"maximum_sampling_rate":192,
            "image":{"large":"https://evil.invalid/token"}}}]}}
        a,b=_collection_page(raw,"tracks",0,50)["items"]
        self.assertEqual((a["artist"],a["title"],a["duration_sec"],a["release_year"]),("A, B","Song (Extended Mix)",196,"2023"))
        self.assertEqual((a["quality"],a["maximum_bit_depth"],a["maximum_sampling_rate"]),("HI-RES",24,96000))
        self.assertEqual(a["cover"],"https://static.qobuz.com/test.jpg")
        self.assertIsNone(b["quality"])
        self.assertIsNone(b["maximum_bit_depth"])
        self.assertNotIn("cover",b)
    def test_catalog_quality(self):
        from qobuz_dl.utils import catalog_quality_fields
        self.assertEqual(catalog_quality_fields({"maximum_bit_depth":16,"maximum_sampling_rate":44.1})["quality"],"LOSSLESS")
        self.assertEqual(catalog_quality_fields({"mime_type":"audio/mpeg"})["quality"],"MP3")
        self.assertIsNone(catalog_quality_fields({})["quality"])


class CustomR22TitleTests(unittest.TestCase):
    def test_title_variants(self):
        from qobuz_dl.track_artists import display_track_title
        for title, version, expected in [
            ("Feeling (Hold On You)", "heylucas Remix", "Feeling (Hold On You) (heylucas Remix)"),
            ("Home", "(Ross Quinn Remix)", "Home (Ross Quinn Remix)"),
            ("Home (Ross Quinn Remix)", "ross quinn remix", "Home (Ross Quinn Remix)"),
            ("Home", None, "Home"), ("Live Forever", "Live", "Live Forever (Live)"),
            ("Home", "  ", "Home"), ("Home", 42, "Home"),
        ]:
            self.assertEqual(display_track_title(dict(title=title, version=version)), expected)

    def test_search_album_collection(self):
        from unittest.mock import Mock
        from qobuz_dl.core import QobuzDL
        from qobuz_dl.routes.search_routes import register_search_routes, _collection_page
        original = "As Soon As I Get Home"
        full = original + " (Ross Quinn Remix)"
        query = full + " Rules"
        song = dict(id=123, title=original, version="Ross Quinn Remix",
                    performer={"name":"Rules"}, duration=301, track_number=2)
        plain = dict(song, id=124, version=None, duration=239, track_number=4)
        raw = {"tracks":{"items":[song, plain]}}
        q = QobuzDL.__new__(QobuzDL)
        q.client = Mock()
        q.client.search_tracks.return_value = raw
        q.client.get_album_meta.return_value = raw
        app = Flask(__name__)
        register_search_routes(app, get_qobuz=lambda: q)
        album = app.test_client().get("/api/album_tracks?id=abc").get_json()
        for rows in (q.search_by_type(query, "track"), album["results"]):
            self.assertEqual([r["display_title"] for r in rows], [full, original])
            self.assertEqual(rows[0]["display_subtitle"], "Rules")
            self.assertEqual(rows[0]["duration_sec"], 301)
            self.assertTrue(rows[0]["url"].endswith("/track/123"))
        q.client.search_tracks.assert_called_once_with(query, 10, 0)
        self.assertEqual(_collection_page(raw, "tracks", 0, 50)["items"][0]["title"], full)
        self.assertEqual(song["title"], original)
