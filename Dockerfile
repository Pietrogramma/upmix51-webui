# Upmix51 - versione Docker, si usa dal browser. Immagine pronta: pietrogramma/upmix51 su Docker Hub.
# Codice MIT (vedi LICENSE); l'immagine contiene anche FFmpeg, con licenza GPL v3: prima di ridistribuirla leggi THIRD_PARTY_NOTICES.md
FROM python:3.14-slim AS ffmpeg
ARG TARGETARCH
RUN set -eu; apt-get update; apt-get install -y --no-install-recommends curl ca-certificates xz-utils; \
    case "$TARGETARCH" in \
      amd64) A=linux64; S=a6ed69a1035b983c6944a29adb93344f31040953baac9f841c179491737187dc ;; \
      arm64) A=linuxarm64; S=35f4c1eaceb407453b95cf029f8131db87b2d4ff14a6f863636fe36cc4f35dfd ;; \
      *) echo "Architettura non supportata: $TARGETARCH"; exit 1 ;; esac; \
    curl -fsSL -o /tmp/f.tar.xz "https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-12-27-12-42/ffmpeg-n9.1-63-g97bfcd7fe3-$A-gpl-9.1.tar.xz"; \
    echo "$S  /tmp/f.tar.xz" | sha256sum -c -; mkdir /f; tar -xJf /tmp/f.tar.xz -C /f --strip-components=1; /f/bin/ffmpeg -version | head -1

FROM python:3.14-slim
ARG VERSIONE=1.11.1
LABEL org.opencontainers.image.title="Upmix51" \
      org.opencontainers.image.version="$VERSIONE" \
      org.opencontainers.image.url="https://github.com/Pietrogramma/upmix51-webui" \
      org.opencontainers.image.documentation="https://github.com/Pietrogramma/upmix51-webui#docker-en" \
      org.opencontainers.image.description="Stereo to Dolby Digital 5.1, H.265 video, chapters and photos, from the browser" \
      org.opencontainers.image.source="https://github.com/Pietrogramma/upmix51-webui" \
      org.opencontainers.image.licenses="MIT AND GPL-3.0-or-later AND CC-BY-4.0"
RUN pip install --no-cache-dir --root-user-action=ignore onnxruntime==1.32.0 numpy==2.5.5 pillow==13.0.0
COPY --from=ffmpeg /f/bin/ffmpeg /f/bin/ffprobe /usr/local/bin/
COPY --from=ffmpeg /f/LICENSE.txt /licenze/FFmpeg_GPLv3.txt
COPY LICENSE /licenze/Upmix51_MIT.txt
COPY THIRD_PARTY_NOTICES.md LEGAL.md /licenze/
COPY app/ /app/
ENV UPMIX51_DOCKER=1 UPMIX51_DATI=/config PORT=8765 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LANG=C.UTF-8 HOME=/tmp
EXPOSE 8765
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s CMD ["python", "-c", "import os,socket;socket.create_connection(('127.0.0.1',int(os.environ['PORT'])),3).close()"]
CMD ["python", "/app/upmix51.py"]
