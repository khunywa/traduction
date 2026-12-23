"""Affiche tout le contexte à lire avant de traduire un chapitre.

Usage :
    python outils/contexte.py <série> <chapitre> [nb_chapitres=3]

Affiche, dans l'ordre :
  1. la bible de la série (personnages, tu/vous, lexique) ;
  2. le fichier de contexte des derniers chapitres déjà traduits (3 par défaut),
     du plus ancien au plus récent ;
  3. la fin du script du chapitre précédent (dernières répliques, pour enchaîner la scène).
"""

import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
FIN_SCRIPT = 40  # lignes


def numero(nom: str):
    """'12' -> 12.0, '12.5' -> 12.5, 'chapitre-12' -> 12.0 ; None si pas de numéro."""
    m = re.search(r"\d+(?:[.,]\d+)?", nom)
    return float(m.group().replace(",", ".")) if m else None


def precedents(dossier: Path, actuel: float, n: int):
    if not dossier.is_dir():
        return []
    fichiers = [(numero(f.stem), f) for f in dossier.iterdir() if f.is_file()]
    fichiers = sorted((k, f) for k, f in fichiers if k is not None and k < actuel)
    return [f for _, f in fichiers[-n:]]


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    serie = RACINE / "series" / sys.argv[1]
    if not serie.is_dir():
        sys.exit(f"Série introuvable : {serie}")
    actuel = numero(sys.argv[2])
    if actuel is None:
        sys.exit(f"Numéro de chapitre illisible : {sys.argv[2]}")
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 3

    bible = serie / "bible.md"
    print("=" * 70)
    if bible.exists():
        print(f"BIBLE ({bible.relative_to(RACINE)})\n")
        print(bible.read_text(encoding="utf-8").strip())
    else:
        print("BIBLE : aucune. Copie series/_modele/bible.md et remplis-la pendant ce chapitre.")

    contextes = precedents(serie / "contexte", actuel, n)
    print("\n" + "=" * 70)
    if contextes:
        print(f"CONTEXTE DES {len(contextes)} DERNIERS CHAPITRES TRADUITS")
        for f in contextes:
            print("\n" + "-" * 70 + f"\n{f.relative_to(RACINE)}\n")
            print(f.read_text(encoding="utf-8").strip())
    else:
        print("CONTEXTE : aucun chapitre précédent n'a de fichier de contexte.")

    scripts = precedents(serie / "traductions", actuel, 1)
    print("\n" + "=" * 70)
    if scripts:
        lignes = scripts[0].read_text(encoding="utf-8").strip().splitlines()
        print(f"FIN DU SCRIPT PRÉCÉDENT ({scripts[0].relative_to(RACINE)}, {FIN_SCRIPT} dernières lignes)\n")
        print("\n".join(lignes[-FIN_SCRIPT:]))
    else:
        print("SCRIPT PRÉCÉDENT : aucun.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
