# Third-party notices

Upmix51's own source code is released under the [MIT licence](LICENSE). The ready-made packages, and the Docker image you build, also contain software by others. Each package has the full licence texts in its `licenze` folder (`/licenze` in the Docker image, plus the notices inside `/usr/local/lib/python3.14/site-packages`).

| Component | Used in | Licence | Source |
|---|---|---|---|
| FFmpeg / FFprobe 9.0.2, "full" build by gyan.dev | Windows | GPL v3 | [FFmpeg 946fcce07b](https://github.com/FFmpeg/FFmpeg/commit/946fcce07b), [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) |
| FFmpeg / FFprobe 9.1, "gpl" build by BtbN (autobuild-2026-12-27-12-42) | Linux, Docker | GPL v3 | [FFmpeg 97bfcd7fe3](https://github.com/FFmpeg/FFmpeg/commit/97bfcd7fe3), [build scripts](https://github.com/BtbN/FFmpeg-Builds/tree/autobuild-2026-12-27-12-42) |
| Python 3.14 | all | PSF | [python.org](https://www.python.org/downloads/source/) |
| Qt 6.12, Qt WebEngine (Chromium), PySide6 | Linux | LGPL v3 and others | [download.qt.io](https://download.qt.io/official_releases/) |
| pywebview, bottle, proxy_tools, typing_extensions (and pythonnet, clr_loader, cffi, pycparser on Windows; qtpy on Linux) | Windows, Linux | BSD, MIT, PSF | [PyPI](https://pypi.org) |
| Microsoft Edge WebView2 SDK | Windows | Microsoft, redistributable | [NuGet](https://www.nuget.org/packages/Microsoft.Web.WebView2) |
| 4xRealWebPhoto_v4_dat2 model by Philip Hofmann, not modified (`app/modelli`) | all | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [Phhofm/models](https://github.com/Phhofm/models/releases/tag/4xRealWebPhoto_v4_dat2) |
| ONNX Runtime, NumPy, Pillow | all | MIT, BSD, MIT-CMU | [PyPI](https://pypi.org) |
| Debian base system | Docker | various free licences | `/usr/share/doc/*/copyright` in the image |

## FFmpeg source code

FFmpeg is a separate program that Upmix51 starts; it is not modified. The source code of the two FFmpeg versions, and the build scripts of the Linux one, are attached to each release next to the packages (`source-ffmpeg-...`). The scripts list the exact sources of the libraries included in it, such as x264 and x265. The libraries of the Windows build are listed, with its configuration, in `licenze/FFmpeg_leggimi.txt`.

## If you redistribute a built Docker image

This project publishes the recipe (`Dockerfile`), not a built image. If you publish an image, it contains GPL software: include the licences and this notice, offer the corresponding source code, and add no further restrictions.

## Online services

Cover, poster and track-list searches contact third-party services (iTunes Search API, Deezer API, MusicBrainz / Cover Art Archive and, optionally, TMDB), only when you ask. The Windows version also reads the list of releases of this project on GitHub to look for updates; this can be turned off. See [LEGAL.md](LEGAL.md).
