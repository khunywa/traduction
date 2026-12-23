"""Convertit un script de traduction au format de la team, pour le lettreur.

Usage :
    python outils/export_team.py <série> <chapitre>

Lit  series/<série>/traductions/<chapitre>.txt  (le script détaillé : numéro, VO, FR)
et écrit  series/<série>/team/<chapitre>.txt  :

    tout en minuscules, une réplique par bloc, sans numéro ni VO ;
    préfixes : hb: hors-bulle · db: double bulle · dc: double cartouche · C: cartouche ·
               S: fenêtre système · N: pensée · ndt: note du traducteur ;
    « // » sépare les deux parties d'une double bulle ou d'un double cartouche.

Deux répliques qui se suivent sur la même page, du même locuteur et du même type, à moins de
ECART_DOUBLE px l'une de l'autre, sont regroupées en double bulle (ou double cartouche).
C'est une estimation : vérifie-les en relisant.
"""
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ECART_DOUBLE = 350   # px entre le haut de deux bulles pour les considérer comme une double bulle

PREFIXES = {"bulle": "", "cri": "", "chuchotement": "", "pensee": "N: ", "pensée": "N: ",
            "narration": "C: ", "texte": "hb: ", "systeme": "S: ", "système": "S: "}

ENTETE = re.compile(r"^\[(?P<n>[^\]]+)\]\s*(?P<qui>.*?)\s+–\s+(?P<type>[^\s(]+)\s*(?:\((?P<pos>[^)]*)\))?")


def lire_script(texte):
    """Renvoie la liste des répliques : {page, n, qui, type, y, fr, note}."""
    repliques, page, courante = [], "", None
    for ligne in texte.splitlines():
        ligne = ligne.rstrip()
        if ligne.startswith("--- ") and ligne.endswith(" ---"):
            page = ligne[4:-4]
            continue
        m = ENTETE.match(ligne)
        if m:
            y = re.match(r"(\d+)\s*px", m["pos"] or "")
            courante = {"page": page, "n": m["n"], "qui": m["qui"].strip().rstrip("?").strip().lower(),
                        "type": m["type"].lower(), "y": int(y[1]) if y else None, "fr": None, "note": ""}
            repliques.append(courante)
            continue
        if courante is None:
            continue
        if ligne.startswith("FR :"):
            courante["fr"] = ligne[4:].strip()
            courante["suite"] = True
        elif courante.get("suite") and ligne and not ligne.startswith(("N.d.T. :", "VO :")):
            courante["fr"] += "\n" + ligne.strip()   # réplique sur plusieurs lignes (fenêtre système)
        elif ligne.startswith("N.d.T. :"):
            courante["note"] = ligne[8:].strip()
        if not ligne or ligne.startswith("N.d.T. :"):
            courante["suite"] = False
        if " ignoré" in ligne and ligne.startswith("["):
            courante = None
    return [r for r in repliques if r["fr"] and not r["fr"].startswith("???")]


def double(a, b):
    return (a["page"] == b["page"] and a["qui"] == b["qui"] and a["type"] == b["type"]
            and a["type"] in ("bulle", "cri", "narration") and a["y"] is not None and b["y"] is not None
            and 0 <= b["y"] - a["y"] <= ECART_DOUBLE)


def convertir(repliques, prefixes=PREFIXES):
    blocs, i = [], 0
    while i < len(repliques):
        r = repliques[i]
        fr = r["fr"].lower()
        if r["type"] in ("systeme", "système"):
            # une fenêtre système = plusieurs lignes qui se suivent, un seul « S: »
            lignes = [fr]
            while i + 1 < len(repliques) and repliques[i + 1]["type"] in ("systeme", "système") \
                    and repliques[i + 1]["page"] == r["page"]:
                i += 1
                lignes.append(repliques[i]["fr"].lower())
            blocs.append("S: " + "\n".join(lignes))
        elif i + 1 < len(repliques) and double(r, repliques[i + 1]):
            suivante = repliques[i + 1]
            prefixe = "dc: " if r["type"] == "narration" else "db: "
            blocs.append(f"{prefixe}{fr}\n// {suivante['fr'].lower()}")
            if suivante["note"]:
                blocs.append(f"ndt: {suivante['note']}")
            i += 1
        else:
            blocs.append(prefixes.get(r["type"], "") + fr)
        if r["note"]:
            blocs.append(f"ndt: {r['note']}")
        i += 1
    return "\n\n".join(blocs) + "\n"


def exporter(serie: str, chap: str) -> Path:
    source = RACINE / "series" / serie / "traductions" / f"{chap}.txt"
    sortie = RACINE / "series" / serie / "team" / f"{chap}.txt"
    sortie.parent.mkdir(exist_ok=True)
    prefixes = dict(PREFIXES)
    bible = RACINE / "series" / serie / "bible.md"
    # Certaines séries (skill) écrivent les cartouches seules sans « C: » : ligne de la bible
    # « Export team : cartouches sans préfixe ».
    if bible.exists() and "cartouches sans préfixe" in bible.read_text(encoding="utf-8").lower():
        prefixes["narration"] = ""
    sortie.write_text(convertir(lire_script(source.read_text(encoding="utf-8")), prefixes), encoding="utf-8")
    return sortie


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    print(exporter(sys.argv[1], sys.argv[2]))
