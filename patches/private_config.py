"""Atomic local configuration persistence and same-origin loopback guard."""
import ipaddress
import os
import stat
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

SENSITIVE_CONFIG_KEYS = frozenset({"password", "user_auth_token", "secrets", "genius_token", "private_key", "app_secret", "access_token", "refresh_token"})

def write_private_config(path, cfg):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(prefix=".config-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            cfg.write(handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def protect_existing_config(path):
    if os.name != "posix":
        return
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Config must be a regular file")
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)

def _loopback(address):
    try:
        return ipaddress.ip_address(address).is_loopback
    except (ValueError, TypeError):
        return False

def allowed_request(remote, host_url, origin=None, fetch_site=None):
    if not _loopback(remote) or fetch_site in {"cross-site", "same-site"}:
        return False
    try:
        host = urlsplit(host_url)
        if host.scheme not in {"http", "https"} or host.username or host.password:
            return False
        if host.hostname != "localhost" and not _loopback(host.hostname):
            return False
        if origin is not None:
            other = urlsplit(origin)
            if (other.scheme, other.netloc) != (host.scheme, host.netloc):
                return False
            if other.path not in {"", "/"} or other.query or other.fragment:
                return False
    except (ValueError, TypeError):
        return False
    return True

def install_local_api_guard(app):
    from flask import request, jsonify

    @app.before_request
    def private_api_guard():
        if request.path.startswith("/api/") and not allowed_request(
            request.remote_addr, request.host_url,
            request.headers.get("Origin"), request.headers.get("Sec-Fetch-Site"),
        ):
            return jsonify(ok=False, error="Local same-origin access required"), 403

    @app.after_request
    def private_api_headers(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response
