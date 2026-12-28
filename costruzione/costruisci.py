"""Crea dist/Upmix51 (programma) e, con «installer», anche uscita/Upmix51-Setup-*.exe.
Con «portable» crea uscita/Upmix51-Portable-*.zip. Uso: venv/Scripts/python costruisci.py [installer|portable]"""
import os, re, shutil, subprocess, sys, zipfile
from pathlib import Path
Q = Path(__file__).resolve().parent; APP = Q.parent / "app"; DIST = Q / "dist" / "Upmix51"
if "portable" in sys.argv:
    versione = re.search(r'VERSIONE = "([\d.]+)', (APP / "comune.py").read_text(encoding="utf-8"))[1]
    fine = Q / "uscita" / f"Upmix51-Portable-{versione}.zip"; parte = fine.with_suffix(".parte")
    with zipfile.ZipFile(parte, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for base, dove in ((DIST, ""), (Q / "licenze", "licenze/"), (Q / "portable", "")):
            for f in sorted(base.rglob("*")):
                if f.is_file():
                    z.write(f, f"Upmix51/{dove}{f.relative_to(base).as_posix()}")
    os.replace(parte, fine)
elif "installer" not in sys.argv:
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "Upmix51",
                    "--icon", APP / "upmix51.ico", "--paths", APP, "--add-data", f"{APP / 'static'};static", "--add-data", f"{APP / 'upmix51.ico'};.",
                    "--add-data", f"{APP / 'modelli'};modelli", "--hidden-import", "PIL.ImageCms",
                    "--distpath", Q / "dist", "--workpath", Q / "lavoro", "--specpath", Q / "lavoro", APP / "finestra.py"], check=True)
    (DIST / "ffmpeg").mkdir()
    for n in ("ffmpeg", "ffprobe"):
        shutil.copy2(os.path.realpath(shutil.which(n)), DIST / "ffmpeg" / f"{n}.exe")
else:
    iscc = Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe"
    subprocess.run([iscc, "/Q", Q / "upmix51.iss"], check=True)
