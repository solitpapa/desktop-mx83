# Desktop customization

This repository contains a small, auditable set of modifications and a build recipe for [Qobuz DL GUI](https://github.com/peykc/qobuz-dl-gui), at upstream commit `032c566ed61d2bb353a8d9bc7af24292f9dc0022` (1.4.1). Original authors' notices and GNU GPLv3 license are retained. The modified source is provided by this recipe and the corresponding-source build artifact. Use only for audio for which you have the appropriate rights. No login credentials or private runtime data belong here.

## Custom revision 18

- Reuse the search result card for My Collection. Show track artwork from allowlisted Qobuz HTTPS URLs, full credited artists, version, duration, year and catalog quality with detailed hover information when provided. No per-track metadata requests; artwork loads lazily. Unknown track specs remain unknown rather than copying album maxima. Resizable sidebar remembers its ratio locally. Collection actions remain explicit and isolated. Installable archive is separate from audit and corresponding source.

## Custom revision 17

- Successful audio downloads, including explicit history Redownload, move the existing history entry to the bottom using a new persisted sequence. Existing-file skips, lyrics-only updates and failed attempts do not change chronology. Hydration preserves database order rather than album track order. Retains the existing lyric status and confidence chips; improves artist extraction for sanitized titles and numbered multidisc filenames. No change to account access, network dependencies or download-file validation.

## Custom revision 16

- Display artist names beside track number and duration in Download History and Error History. Prefer an unambiguous artist prefix in the existing filename, otherwise use saved track artist metadata. Existing titles, tags, files, download logic and lyric search identity are unchanged. No new disk scans, network requests or dependencies. Long artist names are ellipsized with a full-name tooltip.

## Custom revision 15

- Read-only My Collection sidebar with explicit refresh, paginated playlists/favorites and playlist track browsing. No new credentials, no background service requests, no server-side collection writes. Explicit single-item download uses existing download pipeline and does not start other queued items; favorite artists are browse-only. Collection metadata stays in memory. Filter searches loaded items only; live account response compatibility remains to be verified. No changes to stream or content-access logic.

## Custom revision 14

- Successful integrity statuses are hidden from history, errors remain visible and are included in the error filter. Library verification and CSV export are in Settings. Compare declared sample duration validated by the reference decoder against available track metadata, with 3-second tolerance; absent sample count or expected duration is not treated as failure. Verify before final rename even when optional MD5 repair is enabled. Build gates include local ClamAV scans of the extracted app and archives plus per-file SHA-256 inventory. Scanner findings or errors block publication. This does not guarantee a Chrome Safe Browsing verdict or Apple notarization.

## Custom revision 13

- Save native window size locally and restore with display bounds. Keep a minimum history area and collapse integrity tools by default. Put per-track redownload next to reveal-in-folder. Distinguish stream verification without stored MD5; associate canonical paths with history aliases. Audio verification and download mechanisms unchanged.

## Custom revision 12

- Local independent FLAC file-check and download-attempt statuses, configured-folder recursive read-only verification and explicit CSV export. Single-track confirmed redownload uses the stored original ID and exact FLAC path, rejects substituted/ambiguous entries and forces validation before replacement. No changes to service access or existing metadata formatting. History without track IDs remains unsupported for direct redownload.

## Custom revision 11

- Default-on GUI Verify FLAC Integrity uses native Xiph FLAC 1.5.0 built from checksum-pinned source (included in corresponding source archive). Verifies frames and stored MD5 if present, reports missing MD5 separately, and rejects failed validation before publishing. Independent of Fix FLAC MD5. Does not check already-skipped files. No service access changes.

## Custom revision 10

- Completed URL cards remain fully visible (remove obsolete fade-out animation). Existing queue, metadata and downloader logic are unchanged. CSS regression checks run twice.

## Custom revision 9

- Retain URL cards after completion or errors. Clear Links requires confirmation and only clears URL input and saved URL list; disabled during active downloads. Native window and browser title display version and build.

## Custom revision 8

- Preserve the complete provider title and version in FLAC TITLE even when the legacy plain metadata title option is selected. Keep distinct artist comments, all other metadata, filenames and other container formats unchanged. Regression tests exercise actual FLAC write/read with the legacy title override.

## Custom revision 7

- FLAC ARTIST values use the same structured track credits as filenames, with individual Vorbis comments per performer. Preserve artist spelling in metadata and keep ALBUMARTIST independent. No automatic changes to existing files or other container formats.

## Custom revision 6

- Separate Redownload button beside Start Download; explicit confirmation, no persisted overwrite flag, disabled during active downloads.
- Regression checks for FLAC LYRICS tag persistence and the UI confirmation flow.

## Custom revision 5

- GUI normal Download checks the destination instead of a global download-ID database.
- Force Redownload is a one-shot setting requiring confirmation. Existing matching files are staged before replacement, not deleted at the beginning. No file migration.
- Explicit {playlist} folder component supported; legacy "." remains compatible. Real album metadata is retained when the format resolves to ".".
- Full-resolution artwork selection enables embedded artwork; when original size is unavailable, retry the regular artwork.
- Build dependency versions and registry hashes verified against the independently audited R4 lock snapshot before installation.

## Custom revision 4

- Isolate artwork for each individually processed track; never write a shared album cover into flat playlists. Album-mode sidecars remain unchanged. No existing files are removed or retagged.
- Remove remote Google font requests; use local system fonts.
- Index history sequence numbers to avoid repeated full-table MAX scans.

## Custom revision 3

- Track-level main/featured artist credits in filename placeholders; no album-artist inference, no additional metadata requests. Existing tags and audio are not modified by the naming patch.
- Atomic local config writes, POSIX file permission protection and filtering of credential fields from the GUI settings API.
- Loopback/same-origin checks and no-cache API responses. This is not a defense against local malware; credentials remain on disk.
- External issue submission and upstream update installation disabled; install new builds manually.
- macOS ARM64 GitHub-hosted CI, pinned action commits, two independent test invocations, dependency audit gate, native ZIP and round-trip integrity verification.

Existing files named with earlier rules may not match the new names. No migration or destructive rename is performed. Credit completeness depends on metadata delivered by the provider. The project makes no guarantee about service account restrictions.

## Build

See the workflow. No external pull-request workflows, releases, or secrets are required. The dependency versions resolved for each build are recorded; a validated lockfile should be adopted after the first successful build. Public repository and Actions artifacts are publicly readable; never upload personal configuration, logs or downloaded audio.
