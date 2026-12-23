"""Lecture des pages par IA locale (Qwen3-VL) : repérage des zones de texte, lecture de près,
puis analyse de la page entière (qui parle, à qui, ce qui se passe).

Le modèle se télécharge tout seul au premier lancement (≈ 9 Go, cache Hugging Face, comme SDXL
pour l'appli clean) et tourne sur la carte graphique.
"""
import os
os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")   # attention rapide sur Radeon
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
import json, re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

MODELE_VISION = os.environ.get("TRAD_VISION", "Qwen/Qwen3-VL-4B-Instruct")
RACINE = Path(__file__).resolve().parents[2]
DETECTEUR = Path(os.environ.get("TRAD_DETECTEUR")
                 or RACINE.parent / "clean" / "models" / "comictextdetector.pt.onnx")
SEUIL = 0.2          # bas exprès : l'IA trie ensuite les SFX. 0.6 (clean) ratait des bulles
TUILE = 1400         # hauteur des morceaux envoyés ensemble pour la vue de la page entière
ZONES_PAR_APPEL = 6  # zones lues de près dans un même appel


# ---------- repérage des zones (comic-text-detector de l'appli clean) ----------

_det = None


def zones_candidates(page: np.ndarray):
    """Cadres (x0, y0, x1, y1) des blocs de texte probables, fusionnés quand ils se touchent."""
    global _det
    import cv2, onnxruntime as ort
    if _det is None:
        _det = ort.InferenceSession(str(DETECTEUR), providers=["CPUExecutionProvider"])
    H, W = page.shape[:2]
    debuts = lambda n: sorted(set(list(range(0, max(1, n - 1024), 768)) + [max(0, n - 1024)]))
    cadres, scores = [], []
    for y in debuts(H):
        for x in debuts(W):
            t = page[y:y + 1024, x:x + 1024]
            e = np.zeros((1024, 1024, 3), np.float32)
            e[:t.shape[0], :t.shape[1]] = t / 255.0
            blk, _ = _det.run(["blk", "seg"], {"images": e.transpose(2, 0, 1)[None]})
            for b in blk[0][blk[0][:, 4] > SEUIL]:
                cadres.append([float(b[0] - b[2] / 2 + x), float(b[1] - b[3] / 2 + y), float(b[2]), float(b[3])])
                scores.append(float(b[4]))
    if not cadres:
        return []
    garde = [cadres[i] for i in np.array(cv2.dnn.NMSBoxes(cadres, scores, SEUIL, 0.3)).flatten()]
    zones = []
    for x, y, w, h in sorted(garde, key=lambda c: c[1]):
        x0, y0, x1, y1 = max(int(x), 0), max(int(y), 0), min(int(x + w), W), min(int(y + h), H)
        for z in zones:  # même bloc (lignes d'une bulle) -> un seul cadre
            if min(z[2], x1) > max(z[0], x0) - 15 and min(z[3], y1) > max(z[1], y0) - 15:
                z[:] = [min(z[0], x0), min(z[1], y0), max(z[2], x1), max(z[3], y1)]
                break
        else:
            zones.append([x0, y0, x1, y1])
    zones.sort(key=lambda z: (z[1] // 40, z[0]))  # ordre de lecture
    return zones


# ---------- modèle de vision ----------

class Vision:
    def __init__(self):
        import torch
        from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
        self.torch = torch
        self.proc = AutoProcessor.from_pretrained(MODELE_VISION)
        self.model = Qwen3VLForConditionalGeneration.from_pretrained(
            MODELE_VISION, dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa")
        # Radeon : la conv3d du découpage en patchs plante sous ROCm. Noyau = pas, donc c'est
        # exactement une multiplication de matrices.
        pe = self.model.model.visual.patch_embed
        W = pe.proj.weight.flatten(1).t().contiguous()
        B = pe.proj.bias
        pe.forward = lambda h: ((h.to(W.dtype).view(-1, W.shape[0]) @ W) + B).view(-1, pe.embed_dim)

    def demander(self, images, consigne, max_tokens=800):
        contenu = [{"type": "image", "image": im} for im in images] + [{"type": "text", "text": consigne}]
        e = self.proc.apply_chat_template([{"role": "user", "content": contenu}], tokenize=True,
                                          add_generation_prompt=True, return_dict=True,
                                          return_tensors="pt").to("cuda")
        with self.torch.no_grad():
            o = self.model.generate(**e, max_new_tokens=max_tokens, do_sample=False)
        return self.proc.batch_decode(o[:, e["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip()

    def liberer(self):
        del self.model
        self.torch.cuda.empty_cache()


def extraire_json(texte, defaut):
    m = re.search(r"[\[{].*[\]}]", texte, re.S)
    if not m:
        return defaut
    try:
        return json.loads(m.group())
    except json.JSONDecodeError:
        return defaut


LIRE = """Voici {n} zones découpées dans une page de webtoon, dans l'ordre (zone 1 = première image).
Pour chacune, lis le texte EXACT (langue d'origine, lignes jointes par un espace) et classe-la :
- bulle : dialogue dans une bulle (même un simple « ?! » ou « …… »)
- pensee : bulle de pensée
- cri : bulle criée
- narration : cartouche de narration
- systeme : fenêtre de jeu, quête, notification
- texte : panneau, lettre, écran, texte du décor utile à l'histoire
- sfx : onomatopée DESSINÉE hors bulle (bruit, effet)
- credit : logo, titre de la série, numéro de chapitre, nom de site, filigrane, crédits
- vide : pas de texte lisible
Réponds uniquement en JSON : [{{"zone": 1, "type": "...", "texte": "..."}}, ...]"""

ANALYSE = """Ces images sont les morceaux consécutifs d'UNE page de webtoon, à lire de haut en bas.
Les textes sont entourés de cadres rouges numérotés. Voici ce qu'ils contiennent :
{liste}

Pour chaque numéro, dis qui parle (décris le personnage : apparence, rôle, nom s'il est donné),
à qui, et le ton. Puis décris la page : lieu, personnages présents, ce qui se passe.
S'il reste un texte important SANS cadre (bulle oubliée), ajoute-le dans "oublies".
Réponds uniquement en JSON :
{{"bulles": [{{"n": 1, "locuteur": "...", "destinataire": "...", "ton": "..."}}],
  "scene": "...", "oublies": [{{"apres": 3, "type": "bulle", "locuteur": "...", "texte": "..."}}]}}"""


def dessiner_cadres(img: Image.Image, zones):
    im = img.copy()
    d = ImageDraw.Draw(im)
    police = ImageFont.load_default(size=26)
    for z in zones:
        x0, y0, x1, y1 = z["cadre"]
        d.rectangle((x0 - 5, y0 - 5, x1 + 5, y1 + 5), outline=(230, 0, 40), width=4)
        tx = max(x0 - 46, 0)
        d.rectangle((tx, y0 - 5, tx + 40, y0 + 27), fill=(230, 0, 40))
        d.text((tx + 4, y0 - 4), str(z["n"]), fill="white", font=police)
    return im


TYPES_EN = {"text": "narration", "bubble": "bulle", "speech": "bulle", "dialogue": "bulle",
            "thought": "pensee", "pensée": "pensee", "shout": "cri", "scream": "cri",
            "system": "systeme", "système": "systeme", "caption": "narration", "narrative": "narration",
            "empty": "vide", "none": "vide", "sound": "sfx", "onomatopoeia": "sfx"}


def lire_page(vision: Vision, img: Image.Image, premier_numero: int, journal=print):
    """Renvoie la liste des zones de texte de la page (avec numéro, type, texte, locuteur...)
    et la description de la scène."""
    a = np.asarray(img)
    cadres = zones_candidates(a)
    W, H = img.size
    zones = []
    for i in range(0, len(cadres), ZONES_PAR_APPEL):
        lot = cadres[i:i + ZONES_PAR_APPEL]
        crops = [img.crop((max(x0 - 25, 0), max(y0 - 25, 0), min(x1 + 25, W), min(y1 + 25, H)))
                 for x0, y0, x1, y1 in lot]
        rep = extraire_json(vision.demander(crops, LIRE.format(n=len(lot)), 120 * len(lot)), [])
        par_zone = {r.get("zone"): r for r in rep if isinstance(r, dict)}
        for k, c in enumerate(lot, 1):
            r = par_zone.get(k, {})
            # le modèle répond parfois avec des clés et des types en anglais ("text", "bubble"…)
            texte = r.get("texte") or r.get("text") or ""
            typ = TYPES_EN.get(str(r.get("type", "vide")).lower(), str(r.get("type", "vide")).lower())
            zones.append({"cadre": c, "type": typ, "texte": texte.strip()})
    # on ne garde que le vrai texte à traduire ; les SFX et crédits disparaissent ici
    zones = [z for z in zones if z["type"] not in ("sfx", "credit", "vide") and z["texte"]]
    for k, z in enumerate(zones):
        z["n"] = premier_numero + k
    journal(f"    {len(cadres)} zones repérées, {len(zones)} textes à traduire")

    analyse = {"bulles": [], "scene": "", "oublies": []}
    if zones:
        annotee = dessiner_cadres(img, zones)
        tuiles = [annotee.crop((0, y, W, min(y + TUILE, H))) for y in range(0, H, TUILE)]
        liste = "\n".join(f"[{z['n']}] ({z['type']}) {z['texte']}" for z in zones)
        analyse = extraire_json(vision.demander(tuiles, ANALYSE.format(liste=liste), 1500), analyse)
    infos = {b.get("n"): b for b in analyse.get("bulles", []) if isinstance(b, dict)}
    for z in zones:
        b = infos.get(z["n"], {})
        z["locuteur"] = b.get("locuteur", "?")
        z["destinataire"] = b.get("destinataire", "")
        z["ton"] = b.get("ton", "")
    return zones, analyse.get("scene", ""), [o for o in analyse.get("oublies", []) if isinstance(o, dict)]
