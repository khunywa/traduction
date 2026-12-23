"""Le modèle de texte local (Ollama) : écrit le contexte, traduit, met à jour la bible."""
import json, os, subprocess, time, urllib.request

MODELE_TEXTE = os.environ.get("TRAD_TEXTE", "qwen3:30b-a3b-instruct-2507-q4_K_M")
URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
CONTEXTE_MAX = 32768


def _post(chemin, donnees, timeout=900):
    req = urllib.request.Request(URL + chemin, data=json.dumps(donnees).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def demarrer():
    """Lance Ollama s'il ne tourne pas déjà."""
    try:
        _post("/api/version", {}, 5)
        return
    except Exception:
        pass
    try:
        urllib.request.urlopen(URL + "/api/version", timeout=5)
        return
    except Exception:
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(30):
        time.sleep(1)
        try:
            urllib.request.urlopen(URL + "/api/version", timeout=2)
            return
        except Exception:
            pass
    raise RuntimeError("Ollama ne démarre pas : vérifie qu'il est installé.")


def demander(systeme, consigne, schema=None, temperature=0.3, max_tokens=4096):
    """Une question au modèle. max_tokens borne la réponse : sans ça, le modèle part parfois
    en boucle et génère sans fin. Une réponse JSON coupée ou illisible est redemandée une fois,
    un peu plus librement ; si elle échoue encore, on renvoie {} (l'appelant gère les manques)."""
    for essai in range(2):
        donnees = {"model": MODELE_TEXTE, "stream": False, "keep_alive": "15m",
                   "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": consigne}],
                   "options": {"temperature": temperature if essai == 0 else max(temperature, 0.6),
                               "repeat_penalty": 1.0 if essai == 0 else 1.1,
                               "num_ctx": CONTEXTE_MAX, "num_predict": max_tokens}}
        if schema:
            donnees["format"] = schema
        rep = _post("/api/chat", donnees)["message"]["content"]
        if not schema:
            return rep.strip()
        try:
            return json.loads(rep)
        except json.JSONDecodeError:
            continue
    return {}


def liberer():
    """Décharge le modèle de la carte graphique."""
    try:
        _post("/api/generate", {"model": MODELE_TEXTE, "keep_alive": 0}, 30)
    except Exception:
        pass
