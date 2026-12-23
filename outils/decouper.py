"""Prépare un chapitre de webtoon pour la traduction : repère les bulles et découpe en tranches.

1. Lit les pages dans l'ordre : PNG, JPEG ou WebP.
2. Repère le texte avec le détecteur de l'appli clean (comic-text-detector). Seuls les
   blocs sûrs (score >= 0.6) sont gardés : ce sont les bulles, cartouches et fenêtres.
   Les SFX dessinés ont un score plus bas et ne sont pas numérotés.
3. Met les pages bout à bout, les redécoupe en tranches d'environ 1560 px (en coupant
   de préférence entre les cases) et dessine sur chaque tranche un cadre numéroté
   autour de chaque bulle.

Usage :
    python outils/decouper.py <dossier_du_chapitre> <dossier_de_sortie>

Écrit dans le dossier de sortie : 001.jpg, 002.jpg, … et manifeste.txt (d'où vient chaque
tranche, et la page et la position de chaque bulle numérotée).

Le détecteur est cherché dans TRAD_DETECTEUR, puis dans ../clean/models/. Sans lui,
les tranches sont faites quand même, sans numéros.
"""

import os
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None  # les bandes de webtoon sont très hautes

EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
LARGEUR_MAX = 800        # largeur de travail (les webtoons font souvent 690-800 px)
HAUTEUR_MAX = 1560       # hauteur maximale d'une tranche (Claude voit 800 x 1560 sans réduire)
HAUTEUR_MIN = 800        # on ne coupe pas avant cette hauteur
CHEVAUCHEMENT = 250      # recouvrement quand on doit couper en pleine case
SEUIL_UNI = 4.0          # écart-type max d'une ligne considérée comme unie
BANDE_MIN = 12           # nb de lignes unies consécutives pour une vraie gouttière
SCORE_BULLE = 0.6        # même seuil que l'appli clean : en dessous, c'est un SFX
RACINE = Path(__file__).resolve().parent.parent
DETECTEUR = Path(os.environ.get("TRAD_DETECTEUR")
                 or RACINE.parent / "clean" / "models" / "comictextdetector.pt.onnx")


# ---------- lecture des pages ----------

def tri_naturel(chemin: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", chemin.name)]


def lire_page(chemin: Path) -> Image.Image:
    return Image.open(chemin).convert("RGB")


# ---------- détection des bulles ----------

def _session():
    if not DETECTEUR.exists():
        print(f"Détecteur introuvable ({DETECTEUR}) : tranches sans numéros de bulles.")
        return None
    import onnxruntime as ort
    return ort.InferenceSession(str(DETECTEUR), providers=["CPUExecutionProvider"])


def detecter_bulles(session, page: np.ndarray):
    """Cadres (x0, y0, x1, y1) des blocs de texte sûrs, comme dans l'appli clean."""
    import cv2
    H, W = page.shape[:2]
    debuts = lambda n: sorted(set(list(range(0, max(1, n - 1024), 768)) + [max(0, n - 1024)]))
    cadres, scores = [], []
    for y in debuts(H):
        for x in debuts(W):
            t = page[y:y + 1024, x:x + 1024]
            h, w = t.shape[:2]
            entree = np.zeros((1024, 1024, 3), np.float32)
            entree[:h, :w] = t / 255.0
            blk, _ = session.run(["blk", "seg"], {"images": entree.transpose(2, 0, 1)[None]})
            for b in blk[0][blk[0][:, 4] > 0.2]:
                cadres.append([float(b[0] - b[2] / 2 + x), float(b[1] - b[3] / 2 + y), float(b[2]), float(b[3])])
                scores.append(float(b[4]))
    garde = []
    if cadres:
        for i in np.array(cv2.dnn.NMSBoxes(cadres, scores, 0.2, 0.4)).flatten():
            if scores[i] >= SCORE_BULLE:
                bx, by, bw, bh = cadres[i]
                garde.append((max(int(bx), 0), max(int(by), 0), min(int(bx + bw), W), min(int(by + bh), H)))
    return fusionner(garde)


def fusionner(cadres):
    """Un cadre en grande partie dans un autre (une ligne du même bloc) ne fait qu'un avec lui."""
    cadres = list(cadres)
    change = True
    while change:
        change = False
        for i in range(len(cadres)):
            for j in range(i + 1, len(cadres)):
                a, b = cadres[i], cadres[j]
                ix = min(a[2], b[2]) - max(a[0], b[0])
                iy = min(a[3], b[3]) - max(a[1], b[1])
                if ix <= 0 or iy <= 0:
                    continue
                petit = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
                if ix * iy >= 0.5 * petit:
                    cadres[i] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                    del cadres[j]
                    change = True
                    break
            if change:
                break
    return cadres


# ---------- assemblage et découpe ----------

def charger(dossier: Path):
    fichiers = sorted(
        (f for f in dossier.iterdir() if f.is_file() and f.suffix.lower() in EXTENSIONS),
        key=tri_naturel,
    )
    if not fichiers:
        sys.exit(f"Aucune image trouvée dans {dossier}")

    session = _session()
    pages, largeurs = [], []
    for f in fichiers:
        img = lire_page(f)
        bulles = detecter_bulles(session, np.asarray(img)) if session else []
        pages.append((f.name, img, bulles))
        largeurs.append(img.width)
        print(f"  {f.name} : {len(bulles)} bulles")

    largeur = min(LARGEUR_MAX, max(largeurs))
    morceaux, origines, bulles, y = [], [], [], 0
    for nom, img, cadres in pages:
        k = largeur / img.width
        if img.width != largeur:
            img = img.resize((largeur, round(img.height * k)), Image.LANCZOS)
        morceaux.append(np.asarray(img))
        origines.append((nom, y, y + img.height))
        for x0, y0, x1, y1 in cadres:
            bulles.append({"page": nom, "y_page": y0,
                           "cadre": (round(x0 * k), round(y0 * k) + y, round(x1 * k), round(y1 * k) + y)})
        y += img.height
    # ordre de lecture : de haut en bas, puis de gauche à droite à hauteur égale
    bulles.sort(key=lambda b: (b["cadre"][1] // 40, b["cadre"][0]))
    for i, b in enumerate(bulles, 1):
        b["n"] = i
    return np.vstack(morceaux), origines, bulles


def lignes_unies(bande: np.ndarray) -> np.ndarray:
    gris = bande.astype(np.float32).mean(axis=2)
    return gris.std(axis=1) < SEUIL_UNI


def dans_bulle(y, bulles, marge=10):
    return any(b["cadre"][1] - marge <= y <= b["cadre"][3] + marge for b in bulles)


def coupe_hors_bulle(debut, fin, bulles):
    """Pas de gouttière : on coupe au moins entre deux bulles (la plus basse possible)."""
    for y in range(fin - 1, debut - 1, -4):
        if not dans_bulle(y, bulles):
            return y
    return None


def trouver_coupe(unies, debut, fin, bulles):
    """Milieu de la dernière gouttière (bande unie) entre debut et fin, hors bulle."""
    y = fin - 1
    while y >= debut:
        if unies[y]:
            bas = y
            while y >= 0 and unies[y]:
                y -= 1
            haut = y + 1
            if bas - haut + 1 >= BANDE_MIN:
                milieu = (haut + bas) // 2
                if milieu >= debut and not dans_bulle(milieu, bulles):
                    return milieu
        y -= 1
    return None


def dessiner(tranche: Image.Image, haut: int, bas: int, bulles):
    """Cadre rouge et numéro autour de chaque bulle visible dans la tranche."""
    d = ImageDraw.Draw(tranche)
    police = ImageFont.load_default(size=22)
    for b in bulles:
        x0, y0, x1, y1 = b["cadre"]
        if y1 <= haut or y0 >= bas:
            continue
        x0, x1 = x0 - 5, x1 + 5
        y0, y1 = y0 - 5 - haut, y1 + 5 - haut
        d.rectangle((x0, y0, x1, y1), outline=(230, 0, 40), width=3)
        etiquette = str(b["n"])
        l, t, r, bt = d.textbbox((0, 0), etiquette, font=police)
        ex = max(x0 - (r - l) - 12, 0)  # à gauche du cadre, pour ne pas cacher le texte
        ey = min(max(y0, 0), tranche.height - (bt - t) - 8)
        d.rectangle((ex, ey, ex + (r - l) + 10, ey + (bt - t) + 8), fill=(230, 0, 40))
        d.text((ex + 5 - l, ey + 4 - t), etiquette, fill="white", font=police)


def decouper(dossier: Path, sortie: Path):
    bande, origines, bulles = charger(dossier)
    hauteur = bande.shape[0]
    unies = lignes_unies(bande)

    sortie.mkdir(parents=True, exist_ok=True)
    for ancien in sortie.glob("*.jpg"):
        ancien.unlink()

    tranches, debut = [], 0
    while debut < hauteur:
        if hauteur - debut <= HAUTEUR_MAX:
            tranches.append((debut, hauteur, False))
            break
        coupe = (trouver_coupe(unies, debut + HAUTEUR_MIN, debut + HAUTEUR_MAX, bulles)
                 or coupe_hors_bulle(debut + HAUTEUR_MIN, debut + HAUTEUR_MAX, bulles))
        if coupe is not None:
            tranches.append((debut, coupe, False))
            debut = coupe
        else:
            fin = debut + HAUTEUR_MAX
            tranches.append((debut, fin, True))
            debut = fin - CHEVAUCHEMENT

    lignes = ["TRANCHES", "tranche | fichiers d'origine | bulles visibles"]
    n = 0
    for haut, bas, coupee in tranches:
        if unies[haut:bas].all():
            continue  # fond uni, rien à lire
        n += 1
        nom = f"{n:03d}.jpg"
        tranche = Image.fromarray(bande[haut:bas].copy())
        dessiner(tranche, haut, bas, bulles)
        sources = [o[0] for o in origines if o[1] < bas and o[2] > haut]
        visibles = [str(b["n"]) for b in bulles if b["cadre"][1] < bas and b["cadre"][3] > haut]
        if bulles and not visibles:
            # rien à traduire : demi-taille, assez pour suivre l'action, 4 fois moins lourd
            tranche = tranche.resize((tranche.width // 2, tranche.height // 2), Image.LANCZOS)
        tranche.save(sortie / nom, quality=88)
        note = "  (coupée dans une bulle : les 250 derniers px se retrouvent en haut de la suivante)" if coupee else ""
        lignes.append(f"{nom} | {', '.join(sources)} | {', '.join(visibles) or ('- (demi-taille)' if bulles else '-')}{note}")

    if bulles:
        lignes += ["", "BULLES DÉTECTÉES (cadres rouges ; les SFX ne sont pas détectés)",
                   "n° | page | hauteur dans la page (px)"]
        lignes += [f"{b['n']} | {b['page']} | {b['y_page']}" for b in bulles]

    (sortie / "manifeste.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"{len(origines)} pages -> {n} tranches, {len(bulles)} bulles numérotées, dans {sortie}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    decouper(Path(sys.argv[1]), Path(sys.argv[2]))
