"""Track-level artist credits for filenames and tags (no network calls)."""
import re
import unicodedata

_ARTIST_ROLES = {"mainartist", "featuredartist", "artist"}
_EXCLUDED = {"various artists", "various artist", "various", "unknown artist"}
_ROLE_PATTERN = re.compile(r"[^a-z]")
_NONARTIST_ROLES = {"producer", "composer", "composerlyricist", "lyricist",
                    "writer", "associatedperformer", "remixer", "mixer",
                    "recordingengineer", "masteringengineer", "vocal", "vocals",
                    "executiveproducer", "coproducer", "mixingengineer"}

def _role(value):
    return _ROLE_PATTERN.sub("", str(value).casefold())

def _key(value):
    return unicodedata.normalize("NFC", value).casefold()

def _name(value):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    return "" if _key(value) in _EXCLUDED else value

def _roles(value):
    if isinstance(value, str):
        value = value.split(",")
    return {_role(x) for x in value} if isinstance(value, (list, tuple)) else set()

def _credit_rows(track):
    raw = track.get("artists")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                roles = _roles(item.get("roles") or item.get("role"))
                if roles & _ARTIST_ROLES:
                    yield _name(item.get("name")), roles
    credits = track.get("performers")
    if isinstance(credits, str):
        for row in credits.split(" - "):
            parts = row.split(", ")
            artist_at = next((i for i in range(1, len(parts))
                              if _role(parts[i]) in _ARTIST_ROLES), None)
            if artist_at is None:
                continue
            start = next((i for i in range(1, artist_at)
                          if _role(parts[i]) in _NONARTIST_ROLES), artist_at)
            yield _name(", ".join(parts[:start])), _roles(parts[start:])

def track_artist_names(track, fallback="") -> list[str]:
    """Main and featured artists only; never infer artists from the album."""
    if not isinstance(track, dict):
        track = {}
    primary = track.get("performer") or {}
    primary = _name(primary.get("name")) if isinstance(primary, dict) else ""
    primary = primary or _name(fallback)
    rows = [(n, r) for n, r in _credit_rows(track) if n]
    main = list(dict.fromkeys(n for n, r in rows if r & {"mainartist", "artist"}))
    featured = list(dict.fromkeys(n for n, r in rows if "featuredartist" in r))
    if main:
        names = main + featured
        if primary:
            combined_labels = set()
            for group in (main, names):
                if len(group) > 1:
                    combined_labels.update(_key(sep.join(group)) for sep in (", ", " & ", " and ", " / "))
                    combined_labels.add(_key(", ".join(group[:-1]) + " & " + group[-1]))
            if _key(primary) not in combined_labels:
                names = [primary] + names
    else:
        names = ([primary] if primary else []) + featured
    result, seen = [], set()
    for value in names:
        value = _name(value)
        if value and _key(value) not in seen:
            result.append(value)
            seen.add(_key(value))
    return result


def filename_track_artists(track, fallback=""):
    """Use the same artist credits, removing filesystem separators only here."""
    result, seen = [], set()
    for name in track_artist_names(track, fallback):
        value = _name(name.replace("/", "").replace("\\", ""))
        if value and _key(value) not in seen:
            result.append(value)
            seen.add(_key(value))
    return ", ".join(result)


def display_track_title(track):
    """Combine catalog title and version without changing the source record."""
    title = str(track.get("title") or track.get("name") or "").strip()
    version = track.get("version")
    if not title or not isinstance(version, str):
        return title
    version = version.strip()
    if version.startswith("(") and version.endswith(")"):
        version = version[1:-1].strip()
    if not version:
        return title

    def key(value):
        return " ".join(unicodedata.normalize("NFC", value).casefold().split())

    base, suffix = key(title), key(version)
    if base == suffix or base.endswith(("(" + suffix + ")", "[" + suffix + "]",
                                        " - " + suffix, " – " + suffix, " — " + suffix)):
        return title
    return f"{title} ({version})"
