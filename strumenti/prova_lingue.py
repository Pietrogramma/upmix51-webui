"""Controlla che ogni testo della scheda Video abbia le 4 traduzioni, con gli stessi segnaposto. Con «elenco» stampa le chiavi."""
import ast, json, re, sys
from html.parser import HTMLParser
from pathlib import Path
A = Path(__file__).resolve().parent.parent / "app"
chiavi = {}
for f in ("aggiorna.py", "comune.py", "capitoli.py", "video.py", "hardware.py", "foto.py", "contenitore.py", "voci.py"):
    for n in ast.walk(ast.parse((A / f).read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("M", "Errore") and n.args:
            if isinstance(n.args[0], ast.Constant): chiavi[n.args[0].value] = f
            elif isinstance(n.args[0], (ast.JoinedStr,)): sys.exit(f"{f}:{n.lineno} testo non traducibile")
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "ErrorePC": chiavi[n.args[1].value] = f
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "UPMIX_NOMI":
            chiavi.update({v.value: f for v in n.value.values})
h = (A / "static/video.html").read_text(encoding="utf-8")
for m in re.finditer(r'\bT\("((?:[^"\\]|\\.)*)"', h): chiavi[json.loads(f'"{m[1]}"')] = "js"

for m in re.finditer(r"\bTV\('((?:[^'\\]|\\.)*)'", (A / "static/index.html").read_text(encoding="utf-8")): chiavi[m[1]] = "impostazioni"


for m in re.finditer(r'data-tv="([^"]*)"', (A / "static/index.html").read_text(encoding="utf-8")): chiavi[m[1]] = "foto"


class P(HTMLParser):
    salta = False
    def handle_starttag(s, t, a):
        s.salta = t in ("script", "style")
        for k, v in a:
            if k in ("placeholder", "aria-label"): chiavi[v] = "html"
    def handle_endtag(s, t): s.salta = False
    def handle_data(s, d):
        if d.strip() and not s.salta: chiavi[d.strip()] = "html"


P().feed(h)
uguali = {"1", "2", "3", "▶", "{dettaglio}", "Upmix51 - Video", "H.265 10 bit"}
chiavi = {k: v for k, v in chiavi.items() if k not in uguali}
if "elenco" in sys.argv: print("\n".join(chiavi)); sys.exit()
diz = json.loads((A / "static/video_lingue.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
seg = lambda s: sorted(re.findall(r"\{\w+\}", s)); errori = []
for k in chiavi:
    v = diz.get(k)
    if not v or len(v) != 4 or not all(v): errori.append(f"manca: {k}")
    elif any(seg(x) != seg(k) for x in v): errori.append(f"segnaposto diversi: {k}")
errori += [f"non usata: {k}" for k in diz if k not in chiavi]
print("\n".join(errori) or "tutto tradotto", "|", len(chiavi), "testi x 4 lingue"); sys.exit(bool(errori))
