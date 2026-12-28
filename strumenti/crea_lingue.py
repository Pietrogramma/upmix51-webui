"""Da lingue_video.txt (italiano | inglese | francese | spagnolo | tedesco) crea app/static/video_lingue.js."""
import json
from pathlib import Path
Q = Path(__file__).resolve().parent; d = {}
for n, r in enumerate((Q / "lingue_video.txt").read_text(encoding="utf-8").splitlines(), 1):
    c = [x.strip() for x in r.split(" | ")]
    assert len(c) == 5 and c[0] not in d, f"riga {n}: {r}"
    d[c[0]] = c[1:]
(Q.parent / "app/static/video_lingue.js").write_text("const DIZ=" + json.dumps(d, ensure_ascii=False, indent=0) + ";\n", encoding="utf-8", newline="\n")
