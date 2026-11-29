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
