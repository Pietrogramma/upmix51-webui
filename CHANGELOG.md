# Changelog

## 1.11.1
- Fixed: a job could stop with "internal error" (`No such file or directory: ...Upmix51_temp...`) if it started at the very moment another one was finishing. Original files were not touched.
- Docker: ready-made image on Docker Hub, `pietrogramma/upmix51` (64-bit Intel/AMD). No need to build it any more.
- User guide: simpler Docker instructions.

## 1.11.0
- New, **experimental**: **dubbed voices on the original audio**. For films with two 5.1 tracks of the same film, it creates a new track with the voices of the dub and the music and effects of the other track.
  - Aligns the two tracks by itself, even when the delay changes during the film or the two mixes differ. When in doubt it tries two methods, measures both and keeps the better one.
  - Finds the points where the other language would still be heard and uses the dubbed track in full there. A button lets you correct a point by hand.
  - Tells you in plain words what it did and gives advice, including when it is better to keep the original track.
  - 30-second preview with video, switching between the new track and the original in the same scene.
  - You choose which of the original audio tracks go into the new film. Output in Dolby Digital 5.1 or FLAC.
- New start page: choose what you want to do, then follow three numbered steps. Less used settings are under "More options".
- User guide updated in five languages.

## 1.10.0
One program for every system: Windows (installer and portable), Linux (.deb and portable) and Docker.
- New sections: **H.265 video**, **Chapters** and **Photos** (2x/4x enlargement with an AI model that runs locally, or reduction).
- Windows and Linux versions have their own window: no browser and no Docker needed.
- "Save as…" everywhere: choose the name and folder of each new file; existing files are replaced only if you confirm.
- Docker: files and folders are chosen in a simple window inside the page. New settings `HOSTS` and `WORK`.
- **Docker, changed:** folders in `ROOTS` are read-only for the program unless marked `:out`. The unlock switches, the file menu (rename, copy, move, delete), `THREADS` and `BACKUP_NAME` were removed. The image is larger (about 1 GB) because it contains the photo model and a full FFmpeg.
- Illustrated user guide in PDF, in Italian, English, French, Spanish and German (`docs/manual`).
- The previous version stays available with the tag `v1.4.3`.

## 1.4.3
- Fixed: the 5.1 track was about 47 ms late compared with the video, because FFmpeg's `surround` filter delays the audio by half of its analysis window. The delay is now compensated, both in conversions and in previews.
- Files converted with earlier versions keep the delay. It can be removed without re-encoding, e.g. in MKVToolNix by setting a delay of -47 ms on the "Dolby Digital 5.1 (upmix)" track.

## 1.4.2
- Copy and move operations now share the same queue as conversions: only one heavy operation runs at a time, in the order requested, to keep the server responsive. Instant moves on the same disk are still immediate.

## 1.4.1
- Copy and move from the ⋮ menu can now replace an existing file when "Allow replacing existing files" is on, after a confirmation dialog.
- Replaced files are always backed up, now inside the output folder (`<output>/upmix_originali/<folder>/...`) so that media servers never see duplicates in the library. This also applies to conversions.

## 1.4
- Library folders are now **locked by default** and can be unlocked one by one from the settings, with a warning dialog (protection managed by the program; `:ro` still available for system-level protection).
- New `:out` flag in `ROOTS` for the output folder.
- The ⋮ menu (rename, copy, move, delete) is available only in the output folder; library files can never be renamed or deleted from Upmix51. Unlocked folders can only receive files.

## 1.3.1
- Settings: clearer wording for the "replace existing files" switch (it never unlocks protected folders).
- Settings: list of folders with their real status (read-only / writable) and how to make a folder writable.

## 1.3
- File actions menu (⋮) in writable folders: rename, copy, move, delete.
- Copy and move run in the background with progress in the job list; nothing is ever overwritten.
- Read-only folders stay untouchable: no actions are shown there and the server refuses any change.

## 1.2
- Legal notices in the interface (cover art copyright, licence, trademarks).
- `UA_CONTACT` setting to identify the application to MusicBrainz.
- Top-down 5.1 room view with live per-speaker levels and a video frame on the TV.
- Warning dialog when enabling file overwriting.

## 1.1
- Settings panel: theme (auto/light/dark), language (EN, IT, FR, ES, DE), optional overwriting with confirmation and backup.
- Cover art search (iTunes, Deezer, MusicBrainz/Cover Art Archive, optional TMDB) and upload; embedded in MKV/MP4; existing covers preserved.
- Previous upmix tracks are no longer duplicated when a file is processed again.

## 1.0
- First version: per-channel sliders, presets, 30-second preview with level meters, job queue, read-only library support.
