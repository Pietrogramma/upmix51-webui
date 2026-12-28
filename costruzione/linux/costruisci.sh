#!/bin/bash
# Gira dentro l'ambiente del Dockerfile: /src è il progetto (sola lettura), /uscita dove mettere i pacchetti.
set -euo pipefail
V=$(sed -n 's/^VERSIONE = "\([0-9.]*\).*/\1/p' /src/app/comune.py); L=/tmp/lavoro; mkdir -p $L; cp -r /src/app $L/app; cd $L
rm -rf app/__pycache__
/venv/bin/python - <<'P'
from PIL import Image
im = Image.open("app/upmix51.ico"); im.size = max(im.info["sizes"]); im.load(); im.convert("RGBA").resize((256, 256), Image.Resampling.LANCZOS).save("app/upmix51.png")
P
/venv/bin/pyinstaller --noconfirm --clean --name Upmix51 --paths $L/app --add-data $L/app/static:static --add-data $L/app/upmix51.png:. --add-data $L/app/modelli:modelli \
  --hidden-import PIL.ImageCms --hidden-import webview.platforms.qt --hidden-import finestra_linux \
  --hidden-import PySide6.QtWebEngineWidgets --hidden-import PySide6.QtWebEngineCore --hidden-import PySide6.QtWebChannel --hidden-import PySide6.QtNetwork --hidden-import PySide6.QtPrintSupport --hidden-import qtpy.QtCore --hidden-import qtpy.QtGui --hidden-import qtpy.QtWidgets \
  --hidden-import qtpy.QtNetwork --hidden-import qtpy.QtWebChannel --hidden-import qtpy.QtWebEngineCore --hidden-import qtpy.QtWebEngineWidgets \
  --exclude-module webview.platforms.gtk --exclude-module gi --exclude-module tkinter --distpath dist --workpath build --specpath build app/finestra.py > pyinstaller.txt 2>&1 || { tail -30 pyinstaller.txt; exit 1; }
D=dist/Upmix51
# librerie che devono essere quelle del sistema: copie più vecchie impedirebbero di caricare i driver grafici (come l'elenco di AppImage)
for l in libstdc++ libgcc_s libdrm libgbm libxcb libX11 libX11-xcb libasound libfontconfig libfreetype libexpat libz libcom_err; do rm -f $D/_internal/$l.so.*; done
mkdir -p $D/ffmpeg $D/licenze; cp /ffmpeg/bin/ffmpeg /ffmpeg/bin/ffprobe $D/ffmpeg/
cp /src/costruzione/licenze/{Upmix51_MIT,Python_PSF,FFmpeg_GPLv3,Componenti_foto}.txt /src/costruzione/linux/licenze/* $D/licenze/
{ /ffmpeg/bin/ffmpeg -version; } > $D/licenze/FFmpeg_versione.txt
for f in $(find /venv/lib -path '*dist-info*' -type f \( -iname 'LICEN[CS]E*' -o -iname 'COPYING*' \) | grep -iE 'pyside|shiboken|qtpy|pywebview|bottle|proxy_tools|typing_ext' | sort); do echo "===== ${f#*/site-packages/}"; cat "$f"; echo; done > $D/licenze/Componenti_finestra.txt
chmod -R u=rwX,go=rX $D
[ -z "${SOLO_PROVA:-}" ] || { rm -rf /prova/*; cp -a $D /prova/; du -sh $D $D/ffmpeg $D/_internal/PySide6 $D/_internal/onnxruntime; exit 0; }
# portable
P=portable/Upmix51; mkdir -p portable; cp -a $D $P; cp /src/costruzione/linux/portable/* $P/; chmod 755 $P/Upmix51
tar -C portable --owner=0 --group=0 -cf - Upmix51 | xz -T4 -6 > "/uscita/Upmix51-Linux-Portable-$V.tar.xz.parte"; mv "/uscita/Upmix51-Linux-Portable-$V.tar.xz.parte" "/uscita/Upmix51-Linux-Portable-$V.tar.xz"
# da installare: Debian, Ubuntu, Mint e derivate
R=deb; mkdir -p $R/DEBIAN $R/opt $R/usr/bin $R/usr/share/applications $R/usr/share/icons/hicolor/256x256/apps; cp -a $D $R/opt/upmix51
ln -s /opt/upmix51/Upmix51 $R/usr/bin/upmix51; cp app/upmix51.png $R/usr/share/icons/hicolor/256x256/apps/upmix51.png
cp /src/costruzione/linux/upmix51.desktop $R/usr/share/applications/
cat > $R/DEBIAN/control <<C
Package: upmix51
Version: $V
Architecture: amd64
Maintainer: Pietrogramma <noreply@github.com>
Installed-Size: $(du -sk $R/opt | cut -f1)
Depends: libc6 (>= 2.35), libstdc++6, libgcc-s1, libdrm2, libgbm1, libxcb1, libasound2t64 | libasound2, libfreetype6, libexpat1, zlib1g, libgl1, libegl1, libfontconfig1, libx11-6, libx11-xcb1, libwayland-client0, libwayland-server0, libwayland-cursor0, libwayland-egl1, xdg-utils
Section: video
Priority: optional
Homepage: https://github.com/Pietrogramma/upmix51-webui
Description: Audio 5.1, video H.265, capitoli e foto
 Trasforma brani stereo in Dolby Digital 5.1, converte video in H.265,
 crea i capitoli e ingrandisce o riduce le foto.
C
chmod -R u=rwX,go=rX $R; dpkg-deb --root-owner-group -Zxz -z6 --build $R "/uscita/upmix51_${V}_amd64.deb" > /dev/null
ls -l /uscita | grep -i "linux\|\.deb"; du -sh $D
