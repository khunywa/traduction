"""App web locale de traduction. Lancer avec lancer_app.bat puis ouvrir http://127.0.0.1:7861

Copie de la structure de l'appli clean (FastAPI + une page HTML) : séries et chapitres à gauche,
pages au centre, bulles traduites à droite (modifiables), file d'attente qui traduit les chapitres
l'un après l'autre (outils/traduire_local.py) même onglet fermé, avec une notification Windows.
"""
import json, os, re, subprocess, sys, threading, time, uuid, webbrowser
from xml.sax.saxutils import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
import uvicorn

HERE = Path(__file__).resolve().parent
SERIES = HERE / "series"
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
PORT = 7861   # clean est sur 7860 : les deux applis peuvent tourner en même temps
app = FastAPI()


def tri_naturel(nom):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", nom)]


def num(chap):
    m = re.search(r"\d+(?:[.,]\d+)?", chap)
    return float(m.group().replace(",", ".")) if m else 1e9


def dossier_serie(serie):
    d = (SERIES / serie).resolve()
    if d.parent != SERIES.resolve() or serie.startswith(("_", ".")):
        raise HTTPException(400, "Nom de série invalide")
    return d


def nom_valide(t, quoi):
    t = (t or "").strip()
    if not t or re.search(r'[\\/:*?"<>|]', t) or t.startswith("."):
        raise HTTPException(400, f"{quoi} invalide")
    return t


# ---------- séries et chapitres ----------

def etat_chapitre(d: Path, chap: str):
    if (d / "traductions" / f"{chap}.txt").exists():
        return "traduit"
    if (d / ".lecture" / f"{chap}.json").exists():
        return "lu"
    return "à faire"


@app.get("/")
def index():
    return FileResponse(HERE / "static" / "index.html")


@app.get("/api/info")
def info():
    gpu = None
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_VideoController | Select-Object -First 1).Name"],
                             capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        gpu = out.stdout.strip() or None
    except Exception:
        pass
    return {"gpu": gpu}


@app.get("/api/series")
def series():
    res = []
    for d in sorted(SERIES.iterdir(), key=lambda p: p.name.lower()) if SERIES.exists() else []:
        if not d.is_dir() or d.name.startswith(("_", ".")):
            continue
        chs = sorted((c.name for c in (d / "chapitres").iterdir() if c.is_dir()), key=num) \
            if (d / "chapitres").exists() else []
        res.append({"nom": d.name, "chapitres": [{"nom": c, "etat": etat_chapitre(d, c)} for c in chs]})
    return {"series": res}


class SerieReq(BaseModel):
    nom: str


@app.post("/api/series")
def nouvelle_serie(r: SerieReq):
    nom = nom_valide(r.nom, "Nom de série")
    d = dossier_serie(nom)
    (d / "chapitres").mkdir(parents=True, exist_ok=True)
    return {"nom": nom}


@app.put("/api/upload")
async def upload(serie: str, chapitre: str, name: str, request: Request):
    """Reçoit une image glissée dans la page et la range dans series/<série>/chapitres/<chapitre>/."""
    chapitre = nom_valide(chapitre, "Numéro de chapitre")
    name = os.path.basename(name)
    if Path(name).suffix.lower() not in EXTENSIONS:
        raise HTTPException(400, "Seules les images PNG, JPEG et WebP sont acceptées")
    d = dossier_serie(serie) / "chapitres" / chapitre
    d.mkdir(parents=True, exist_ok=True)
    with open(d / name, "wb") as f:
        async for morceau in request.stream():
            f.write(morceau)
    return {"ok": True}


@app.get("/api/chapitre")
def chapitre(serie: str, chap: str):
    d = dossier_serie(serie)
    imgs = d / "chapitres" / chap
    if not imgs.is_dir():
        raise HTTPException(404, "Chapitre introuvable")
    pages = sorted((f.name for f in imgs.iterdir() if f.suffix.lower() in EXTENSIONS), key=tri_naturel)
    annotees = d / ".decoupe" / chap
    return {"pages": [{"nom": p, "annotee": (annotees / (Path(p).stem + ".jpg")).exists()} for p in pages],
            "blocs": lire_script(d / "traductions" / f"{chap}.txt"), "etat": etat_chapitre(d, chap)}


@app.get("/api/image")
def image(serie: str, chap: str, nom: str, annotee: int = 0):
    d = dossier_serie(serie)
    nom = os.path.basename(nom)
    p = (d / ".decoupe" / chap / (Path(nom).stem + ".jpg")) if annotee else (d / "chapitres" / chap / nom)
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "no-store"})


# ---------- le script de traduction (fichier texte) ----------
# Format : « --- page --- » puis des blocs « [n] entête » / « VO : » / « FR : » / « N.d.T. : ».

ENTETE = re.compile(r"^\[(\d+\+*)\]\s*(.*)$")


def lire_script(p: Path):
    if not p.exists():
        return []
    blocs, page, cur = [], None, None
    for ligne in p.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("--- ") and ligne.endswith(" ---"):
            page = ligne[4:-4].strip()
            continue
        m = ENTETE.match(ligne)
        if m:
            entete = m.group(2)
            y = re.search(r"\((\d+) px\)", entete)
            cur = {"n": m.group(1), "page": page, "entete": entete, "y": int(y.group(1)) if y else None,
                   "vo": "", "fr": "", "note": "", "ignore": entete.startswith("ignoré") or entete.startswith("(suite")}
            blocs.append(cur)
        elif cur and ligne.startswith("VO :"):
            cur["vo"] = ligne[4:].strip()
        elif cur and ligne.startswith("FR :"):
            cur["fr"] = ligne[4:].strip()
        elif cur and ligne.startswith("N.d.T. :"):
            cur["note"] = ligne[8:].strip()
    return blocs


class FrReq(BaseModel):
    serie: str
    chap: str
    n: str
    fr: str


@app.post("/api/fr")
def modifier_fr(r: FrReq):
    """Remplace la ligne FR d'une bulle dans le script, sans toucher au reste du fichier."""
    p = dossier_serie(r.serie) / "traductions" / f"{r.chap}.txt"
    if not p.exists():
        raise HTTPException(404, "Script introuvable")
    lignes = p.read_text(encoding="utf-8").splitlines()
    dans = False
    for i, l in enumerate(lignes):
        m = ENTETE.match(l)
        if m:
            dans = m.group(1) == r.n
        elif dans and l.startswith("FR :"):
            lignes[i] = "FR : " + r.fr.replace("\n", " ").strip()
            p.write_text("\n".join(lignes) + "\n", encoding="utf-8")
            return {"ok": True}
    raise HTTPException(404, "Bulle introuvable")


@app.get("/api/script")
def telecharger_script(serie: str, chap: str):
    p = dossier_serie(serie) / "traductions" / f"{chap}.txt"
    if not p.exists():
        raise HTTPException(404, "Pas encore traduit")
    return FileResponse(p, filename=f"{serie}_{chap}.txt", media_type="text/plain; charset=utf-8")


# ---------- bible et contexte ----------

def fichier_texte(serie, quoi, chap=""):
    d = dossier_serie(serie)
    if quoi == "bible":
        return d / "bible.md"
    if quoi == "contexte":
        return d / "contexte" / f"{chap}.md"
    raise HTTPException(400)


@app.get("/api/texte")
def lire_texte(serie: str, quoi: str, chap: str = ""):
    p = fichier_texte(serie, quoi, chap)
    if not p.exists() and quoi == "bible":
        return {"texte": (SERIES / "_modele" / "bible.md").read_text(encoding="utf-8"), "nouveau": True}
    return {"texte": p.read_text(encoding="utf-8") if p.exists() else "", "nouveau": not p.exists()}


class TexteReq(BaseModel):
    serie: str
    quoi: str
    chap: str = ""
    texte: str


@app.post("/api/texte")
def ecrire_texte(r: TexteReq):
    p = fichier_texte(r.serie, r.quoi, r.chap)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(r.texte, encoding="utf-8")
    return {"ok": True}


# ---------- file d'attente ----------
# Les chapitres sont traduits l'un après l'autre par outils/traduire_local.py (un seul à la fois : la
# carte graphique ne peut pas tenir deux modèles). L'état est gardé dans attente/etat.json pour
# retrouver la file au prochain lancement.

ATTENTE = HERE / "attente" / "etat.json"
FILE_LOCK = threading.Lock()
FILE = []          # [{id, serie, chap, relire, etat, message, pct, debut, fin}]
PROC = {}          # id -> subprocess en cours
# avancement : la lecture fait l'essentiel du temps
POIDS = {"1": (0, 60), "2": (60, 65), "3": (65, 95), "4": (95, 100)}


def sauver_file():
    ATTENTE.parent.mkdir(exist_ok=True)
    with FILE_LOCK:
        ATTENTE.write_text(json.dumps(FILE, ensure_ascii=False, indent=1), encoding="utf-8")


def charger_file():
    if ATTENTE.exists():
        try:
            FILE.extend(json.loads(ATTENTE.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
    for e in FILE:
        if e["etat"] == "en cours":
            e["etat"], e["message"] = "interrompue", "L'appli a été fermée pendant la traduction"
    sauver_file()


def python_trad():
    return sys.executable


def traiter(e):
    cmd = [python_trad(), "-u", str(HERE / "outils" / "traduire_local.py"), e["serie"], e["chap"]]
    if e.get("relire"):
        cmd.append("--relire")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", env=env, cwd=HERE,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    PROC[e["id"]] = p
    nb_pages = len([f for f in (SERIES / e["serie"] / "chapitres" / e["chap"]).iterdir()
                    if f.suffix.lower() in EXTENSIONS]) or 1
    etape, faites, derniere = "1", 0, []
    for ligne in p.stdout:
        ligne = ligne.rstrip()
        if not ligne or "Loading weights" in ligne or "warn" in ligne.lower():
            continue
        derniere = (derniere + [ligne])[-15:]
        m = re.match(r"^(\d)\. (.*)", ligne)
        if m:
            etape = m.group(1)
            e["message"] = m.group(2)
        elif etape == "1" and re.match(r"^  \S+\.(png|jpe?g|webp)$", ligne, re.I):
            faites += 1
            e["message"] = f"Lecture page {faites}/{nb_pages}"
        elif etape == "3" and ligne.startswith("  "):
            e["message"] = "Traduction : " + ligne.strip()
        a, b = POIDS.get(etape, (0, 100))
        frac = min(1, faites / nb_pages) if etape == "1" else 0.5
        e["pct"] = round(a + (b - a) * frac)
    p.wait()
    PROC.pop(e["id"], None)
    if e["etat"] == "annulée":
        return
    if p.returncode == 0:
        e["etat"], e["pct"], e["message"] = "terminée", 100, (derniere[-4] if len(derniere) >= 4 else "Terminé")
    else:
        e["etat"] = "erreur"
        e["message"] = next((l for l in reversed(derniere) if l.strip()), "Erreur inconnue")


def boucle():
    while True:
        e = next((x for x in FILE if x["etat"] == "en attente"), None)
        if not e:
            time.sleep(2)
            continue
        e.update(etat="en cours", message="Démarrage…", pct=0, debut=time.time())
        sauver_file()
        try:
            traiter(e)
        except Exception as ex:
            e["etat"], e["message"] = "erreur", str(ex)
        e["fin"] = time.time()
        sauver_file()
        if e["etat"] in ("terminée", "erreur"):
            notifier_windows("Traduction", f"{e['serie']} {e['chap']} : {e['etat']}")


class FileReq(BaseModel):
    serie: str
    chapitres: list[str]
    relire: bool = False


@app.get("/api/file")
def file_etat():
    return {"entrees": FILE}


@app.post("/api/file")
def file_ajouter(r: FileReq):
    dossier_serie(r.serie)
    with FILE_LOCK:
        for c in r.chapitres:
            if any(x["serie"] == r.serie and x["chap"] == c and x["etat"] in ("en attente", "en cours") for x in FILE):
                continue
            FILE.append({"id": uuid.uuid4().hex[:8], "serie": r.serie, "chap": c, "relire": r.relire,
                         "etat": "en attente", "message": "", "pct": 0, "debut": None, "fin": None})
    sauver_file()
    return {"ok": True}


@app.post("/api/file/{eid}/{action}")
def file_action(eid: str, action: str):
    e = next((x for x in FILE if x["id"] == eid), None)
    if not e:
        raise HTTPException(404, "Chapitre introuvable")
    if action == "annuler" and e["etat"] in ("en attente", "en cours"):
        e["etat"], e["message"] = "annulée", "Annulée"
        p = PROC.get(eid)
        if p:
            p.kill()
    elif action == "reprendre" and e["etat"] in ("annulée", "erreur", "interrompue"):
        e.update(etat="en attente", message="", pct=0)
    else:
        raise HTTPException(409, "Action impossible")
    sauver_file()
    return {"ok": True}


@app.delete("/api/file/{eid}")
def file_retirer(eid: str):
    e = next((x for x in FILE if x["id"] == eid), None)
    if not e:
        raise HTTPException(404, "Chapitre introuvable")
    if e["etat"] == "en cours":
        raise HTTPException(409, "Annule d'abord la traduction en cours")
    FILE.remove(e)
    sauver_file()
    return {"ok": True}


def notifier_windows(titre, texte):
    """Notification Windows (même méthode que l'appli clean). TRAD_NOTIF=0 pour la couper."""
    if os.name != "nt" or os.environ.get("TRAD_NOTIF") == "0":
        return
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        "$x.LoadXml(\"<toast><visual><binding template='ToastGeneric'><text>$env:CT_TITRE</text><text>$env:CT_TEXTE</text>"
        "</binding></visual></toast>\");"
        "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show("
        "[Windows.UI.Notifications.ToastNotification]::new($x))")
    env = dict(os.environ, CT_TITRE=escape(titre, {'"': "&quot;"}), CT_TEXTE=escape(texte, {'"': "&quot;"}))
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        pass


if __name__ == "__main__":
    charger_file()
    threading.Thread(target=boucle, daemon=True).start()
    if not os.environ.get("TRAD_NO_BROWSER"):
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
