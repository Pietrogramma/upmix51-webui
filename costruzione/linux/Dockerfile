# Costruisce Upmix51 per Linux (x86-64). Serve solo a chi crea i pacchetti: vedi costruisci.sh
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive UV_PYTHON_INSTALL_DIR=/opt/python LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl xz-utils binutils file fakeroot \
    libgl1 libegl1 libglib2.0-0 libdbus-1-3 libfontconfig1 libfreetype6 libnss3 libnspr4 libasound2 libxkbcommon0 libxkbcommon-x11-0 \
    libx11-xcb1 libxcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 \
    libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libxcomposite1 libxdamage1 libxrandr2 libxtst6 libxkbfile1 libxshmfence1 \
    libdrm2 libgbm1 libwayland-client0 libwayland-cursor0 libwayland-egl1 libwayland-server0 libcups2 libpulse0 libgssapi-krb5-2 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN uv venv --python 3.14 /venv && uv pip install --python /venv/bin/python pyinstaller==6.22.3 pywebview==6.2.1 qtpy==2.4.3 \
    PySide6-Essentials==6.12.1 PySide6-Addons==6.12.1 onnxruntime==1.32.0 numpy==2.5.5 pillow==13.0.0
ADD --checksum=sha256:a6ed69a1035b983c6944a29adb93344f31040953baac9f841c179491737187dc \
    https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-12-27-12-42/ffmpeg-n9.1-63-g97bfcd7fe3-linux64-gpl-9.1.tar.xz /tmp/ffmpeg.tar.xz
RUN mkdir /ffmpeg && tar -xJf /tmp/ffmpeg.tar.xz -C /ffmpeg --strip-components=1 && rm /tmp/ffmpeg.tar.xz && /ffmpeg/bin/ffmpeg -version | head -1
RUN uv pip install --python /venv/bin/python PySide6_WebEngine==6.12.1.140 && apt-get update && apt-get install -y --no-install-recommends libva2 libva-drm2 libva-x11-2 && rm -rf /var/lib/apt/lists/*
