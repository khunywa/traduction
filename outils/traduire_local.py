"""Traduit un chapitre de webtoon en français, entièrement en local.

    traduire_local.bat <série> <chapitre> [--relire]

1. Lecture (Qwen3-VL, carte graphique) : repère et lit chaque texte, écarte SFX et crédits,
   regarde la page entière pour savoir qui parle. Résultat gardé dans .lecture/<chapitre>.json
   (--relire pour refaire cette étape).
2. Contexte (Qwen3 30B via Ollama) : écrit contexte/<chapitre>.md en s'appuyant sur la bible et
   le contexte des 3 chapitres précédents.
3. Traduction page par page -> traductions/<chapitre>.txt
4. Mise à jour de la bible (nouveaux personnages, tu/vous, lexique).
"""
import json, re, shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contexte import numero, precedents          # noqa: E402
from local import llm                             # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
TYPES_TRADUITS = "bulle, pensee, cri, narration, systeme, texte"

REGLES = """Tu es un traducteur professionnel de webtoons vers le français.
Règles :
- Ne traduis pas mot à mot : écris ce que CE personnage dirait en français dans CETTE situation.
- Registre selon le personnage : roi, noble, chevalier = soutenu, vouvoiement, pas d'argot ;
  soldat = direct ; paysan, marchand = familier ; voyou = argot ; jeunes entre eux = parlé actuel.
- Tu ou vous : coréen 존댓말 (-요, -습니다) = vous, 반말 = tu ; japonais keigo = vous ; chinois 您 = vous ;
  anglais : selon le statut et la relation. Reste cohérent avec la bible.
- La bible est prioritaire : noms, termes, tutoiement, façon de parler.
- Le texte vient d'une lecture automatique : corrige les fautes de lecture évidentes d'après le sens.
- Garde la longueur proche de la VO (les bulles sont petites).
- Ponctuation française : espace avant ? ! : ; guillemets « », points de suspension …"""


def consignes():
    """Les consignes de style de consignes.md (ce qui suit la ligne ---), relues à chaque traduction."""
    f = RACINE / "consignes.md"
    if not f.exists():
        return ""
    texte = f.read_text(encoding="utf-8")
    return texte.split("\n---\n", 1)[-1].strip()


def glossaire_pertinent(serie: Path, pages) -> str:
    """Les lignes de glossaire.md (tableaux | VO | FR | note |) dont le terme VO apparaît dans le
    chapitre. Le glossaire complet est trop long pour être envoyé à chaque appel."""
    f = serie / "glossaire.md"
    if not f.exists():
        return ""
    vo = " ".join(z["texte"] for p in pages for z in p["zones"]).lower()
    vo += " " + " ".join(o.get("texte", "") for p in pages for o in p.get("oublies", [])).lower()
    gardees = []
    for ligne in f.read_text(encoding="utf-8").splitlines():
        cases = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if not ligne.startswith("|") or len(cases) < 2 or set(cases[0]) <= set("-: ") or cases[0] == "VO":
            continue
        for terme in cases[0].lower().split("/"):
            terme = re.sub(r"[!?.…]+$", "", terme).strip()
            if len(terme) >= 3 and re.search(r"(?<!\w)" + re.escape(terme) + r"(?!\w)", vo):
                gardees.append(ligne.strip())
                break
    if not gardees:
        return ""
    return ("\n\n## Glossaire de la team (termes présents dans ce chapitre)\n\n| VO | FR | Note |\n|---|---|---|\n"
            + "\n".join(gardees))


def journal(msg):
    print(msg, flush=True)


def lire_fichier(p: Path):
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def tri_naturel(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


# ---------- étape 1 : lecture ----------

def etape_lecture(serie: Path, chap: str, relire: bool):
    cache = serie / ".lecture" / f"{chap}.json"
    if cache.exists() and not relire:
        journal("1. Lecture : déjà faite (--relire pour la refaire)")
        return json.loads(cache.read_text(encoding="utf-8"))
    from PIL import Image
    from local import lecture
    dossier = serie / "chapitres" / chap
    fichiers = sorted((f for f in dossier.iterdir() if f.suffix.lower() in EXTENSIONS), key=tri_naturel)
    if not fichiers:
        sys.exit(f"Aucune image dans {dossier}")
    journal(f"1. Lecture de {len(fichiers)} pages (chargement du modèle de vision…)")
    vision = lecture.Vision()
    sortie_img = serie / ".decoupe" / chap
    if sortie_img.exists():
        shutil.rmtree(sortie_img)
    sortie_img.mkdir(parents=True)
    pages, n = [], 1
    for f in fichiers:
        t = time.time()
        journal(f"  {f.name}")
        img = Image.open(f).convert("RGB")
        zones, scene, oublies = lecture.lire_page(vision, img, n, journal)
        n += len(zones)
        for z in zones:
            z["y"] = z["cadre"][1]
        pages.append({"fichier": f.name, "zones": zones, "scene": scene, "oublies": oublies})
        lecture.dessiner_cadres(img, zones).save(sortie_img / (f.stem + ".jpg"), quality=85)
        journal(f"    {time.time() - t:.0f} s")
    vision.liberer()
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    return pages


def transcription(pages, avec_scene=True):
    lignes = []
    for p in pages:
        lignes.append(f"--- {p['fichier']} ---")
        if avec_scene and p.get("scene"):
            lignes.append(f"(scène : {p['scene']})")
        for z in p["zones"]:
            qui = z.get("locuteur", "?")
            dest = f" → {z['destinataire']}" if z.get("destinataire") else ""
            ton = f", {z['ton']}" if z.get("ton") else ""
            lignes.append(f"[{z['n']}] {z['type']} – {qui}{dest}{ton} : {z['texte']}")
        for o in p.get("oublies", []):
            lignes.append(f"[{o.get('apres', '?')}+] {o.get('type', 'bulle')} – {o.get('locuteur', '?')} : "
                          f"{o.get('texte', '')}")
    return "\n".join(lignes)


# ---------- étape 2 : contexte ----------

def contexte_precedent(serie: Path, chap: str):
    morceaux = [f"### Chapitre {f.stem}\n{lire_fichier(f)}"
                for f in precedents(serie / "contexte", numero(chap), 3)]
    return "\n\n".join(morceaux) or "(aucun chapitre précédent)"


def etape_contexte(serie: Path, chap: str, pages, bible: str):
    journal("2. Contexte du chapitre")
    modele = lire_fichier(RACINE / "series" / "_modele" / "contexte.md")
    consigne = f"""BIBLE DE LA SÉRIE :
{bible or '(vide)'}

CONTEXTE DES CHAPITRES PRÉCÉDENTS :
{contexte_precedent(serie, chap)}

LECTURE DU CHAPITRE {chap} (numéro de bulle, type, locuteur supposé, texte d'origine) :
{transcription(pages)}

Écris le fichier de contexte du chapitre {chap} en français, en suivant exactement ce modèle :
{modele}

- Une section par scène (nouveau lieu, moment ou groupe de personnages), avec ses numéros de bulles.
- Corrige les locuteurs supposés quand l'enchaînement des répliques ou les chapitres précédents
  montrent qu'ils sont faux, et dis-le.
- Utilise les noms de la bible ; si la VO écrit un nom autrement, garde celui de la bible.
- « Fin du chapitre » : où on s'arrête exactement. « Fils en cours » : intrigues ouvertes.
- Écris pour quelqu'un qui n'a pas vu les images. Réponds uniquement avec le fichier."""
    texte = llm.demander(REGLES, consigne, temperature=0.2)
    texte = re.sub(r"^```\w*\n|\n```$", "", texte.strip())
    (serie / "contexte").mkdir(exist_ok=True)
    (serie / "contexte" / f"{chap}.md").write_text(texte + "\n", encoding="utf-8")
    return texte


# ---------- étape 3 : traduction ----------

SCHEMA_TRAD = {"type": "object", "properties": {"traductions": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "string"}, "locuteur": {"type": "string"},
                                     "fr": {"type": "string"}, "note": {"type": "string"}},
    "required": ["n", "locuteur", "fr"]}}}, "required": ["traductions"]}


SCHEMA_RELU = {"type": "object", "properties": {"corrections": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "string"}, "fr": {"type": "string"}},
    "required": ["n", "fr"]}}}, "required": ["corrections"]}


def relire_page(regles_trad, bible, a_traduire, trad):
    """Seconde passe sur la page : le modèle relit ses répliques avec une liste de contrôle et
    ne renvoie que celles à corriger."""
    lignes = [f"[{z['n']}] {trad[z['n']].get('locuteur') or z['locuteur']} ({z['type']})\n  VO : {z['texte']}\n"
              f"  FR : {trad[z['n']].get('fr', '')}" for z in a_traduire if trad.get(z["n"], {}).get("fr")]
    if not lignes:
        return
    tuvous = re.search(r"## Qui tutoie.*?(?=\n## )", bible, re.S)
    consigne = f"""{tuvous.group() if tuvous else ''}

Voici des répliques traduites en français (VO, puis FR) :
{chr(10).join(lignes)}

Relis chaque FR comme un relecteur de scantrad et corrige seulement ce qui est faux :
- un mot ou un bout de phrase resté en anglais (sauf les noms et titres gardés en anglais par la
  bible) ; un bruit (« huh », « um », « ow », « whoa ») devient son équivalent français (« hein »,
  « euh », « aïe », « ouah ») ; un mot étiré se traduit étiré (« taaalk » → « discuuuter »).
- tu / vous contraire au tableau ci-dessus (ex. Aiden vouvoie Noel) ;
- une faute de français, une phrase bancale ou calquée sur l'anglais. Calques fréquents :
  « I'm good » (pour refuser) → « non merci, ça ira », jamais « je vais bien » ;
  « that was close » → « c'était moins une » ; « as X said » → « comme l'a dit X » ;
  « it makes my heart feel light » → « ça me fait chaud au cœur » ; « the lady X » → « dame X » ;
  « what brings you here » → « qu'est-ce qui t'amène » ; « I can't believe » → « j'arrive pas à croire » ;
- un contresens par rapport à la VO, un ajout ou un oubli.
Ne touche pas à une réplique correcte. Garde les minuscules, les « … » et la ponctuation forte.
Réponds avec les seules répliques corrigées (numéro et FR complet corrigé)."""
    rep = llm.demander(regles_trad, consigne, SCHEMA_RELU, max_tokens=400 + 120 * len(lignes))
    for c in rep.get("corrections", []):
        n = str(c.get("n", "")).strip("[] ")
        if n in trad and c.get("fr", "").strip():
            trad[n]["fr"] = c["fr"].strip()
    # contrôle automatique : un mot anglais encore là -> on le signale nommément au modèle
    for essai in range(2):
        restes = {z["n"]: mots_anglais(trad[z["n"]].get("fr", ""), bible)
                  for z in a_traduire if trad.get(z["n"], {}).get("fr")}
        restes = {n: m for n, m in restes.items() if m}
        if not restes:
            return
        vo = {z["n"]: z["texte"] for z in a_traduire}
        liste = "\n".join(f"[{n}] VO : {vo[n]}\n  FR : {trad[n]['fr']}\n  mots anglais à traduire : {', '.join(m)}"
                          for n, m in restes.items())
        rep = llm.demander(regles_trad, f"""Ces répliques françaises contiennent encore des mots anglais.
{liste}

Réécris chaque FR entièrement en français naturel, avec le même sens et le même ton : un bruit
devient son équivalent français (huh → hein, um → euh, ow → aïe, whoa → ouah, ugh → beurk/pff),
un mot étiré reste étiré (taaalk → discuuuter). Réponds avec le numéro et le FR corrigé.""",
                           SCHEMA_RELU, max_tokens=200 + 100 * len(restes),
                           temperature=0.3 if essai == 0 else 0.6)
        for c in rep.get("corrections", []):
            n = str(c.get("n", "")).strip("[] ")
            if n in trad and c.get("fr", "").strip():
                trad[n]["fr"] = c["fr"].strip()


ANGLAIS = set("""the you your yours and then than what why who how this that these those with without
is are was were be been being do does did don't can't won't i'm it's isn't wasn't could would should
will just really very well yeah yes not hey huh um uh ow sorry please
thanks thank of to for from into about soon now here there where when combinations combination
drunk talk again only also still even before after because all some any my our we they them
their he she his her him it its let let's get got going come came see saw know think want need
like love hate kill friend friends always never right wait what's that's""".split())


def mots_anglais(fr: str, bible: str):
    """Mots anglais courants restés dans une réplique (sauf ceux que la bible garde en anglais)."""
    # mots que la bible garde en anglais : colonne FR de ses tableaux (lionheart, deathwish…)
    gardes = set()
    for ligne in bible.lower().splitlines():
        cases = ligne.strip().strip("|").split("|")
        if ligne.startswith("|") and len(cases) >= 2:
            gardes.update(re.findall(r"[^\W\d_]+", cases[1]))
    trouves = []
    for m in re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", fr.lower()):
        if not m.isascii():   # « forêt », « allé » : français
            continue
        formes = [m]
        if re.search(r"(.)\1\1", m):  # mot étiré : taaaalk -> talk
            formes += [re.sub(r"(.)\1+", r"\1", m), re.sub(r"(.)\1{2,}", r"\1\1", m)]
        for forme in formes:
            if forme in ANGLAIS and forme not in gardes:
                trouves.append(m)
                break
    return sorted(set(trouves))


def etape_traduction(serie: Path, chap: str, pages, bible: str, contexte: str):
    journal("3. Traduction")
    titre = serie.name
    sortie = [f"=== {titre} – Chapitre {chap} ===", ""]
    fichier = serie / "traductions" / f"{chap}.txt"
    fichier.parent.mkdir(exist_ok=True)
    regles_trad = REGLES + ("\n\nCONSIGNES DE STYLE (à suivre pour chaque réplique) :\n" + consignes()
                            if consignes() else "")
    precedent = ""
    scripts = precedents(serie / "traductions", numero(chap), 1)
    if scripts:
        precedent = "\n".join(lire_fichier(scripts[0]).splitlines()[-30:])
    for p in pages:
        oublies = [{"n": f"{o.get('apres', '?')}+", "type": o.get("type", "bulle"),
                    "locuteur": o.get("locuteur", "?"), "texte": o.get("texte", ""), "y": None}
                   for o in p.get("oublies", []) if o.get("texte")]
        a_traduire = [{"n": str(z["n"]), "type": z["type"], "locuteur": z.get("locuteur", "?"),
                       "texte": z["texte"], "y": z["y"]} for z in p["zones"]] + oublies
        a_traduire.sort(key=lambda z: float(re.sub(r"\D", "", z["n"]) or 0) + (0.5 if "+" in z["n"] else 0))
        if not a_traduire:
            continue
        journal(f"  {p['fichier']} : {len(a_traduire)} textes")
        liste = "\n".join(f"[{z['n']}] {z['type']} – {z['locuteur']} : {z['texte']}" for z in a_traduire)
        consigne = f"""BIBLE :
{bible or '(vide)'}

CONTEXTE DU CHAPITRE {chap} :
{contexte}

DERNIÈRES RÉPLIQUES DÉJÀ TRADUITES :
{precedent or '(début)'}

PAGE {p['fichier']} – textes à traduire (numéro, type, locuteur supposé, VO) :
{liste}

Traduis CHAQUE numéro, sans en sauter ni en fusionner. Pour « locuteur », donne le nom du
personnage tel qu'il est dans la bible ou le contexte (corrige le locuteur supposé si besoin).
Type « systeme » : au vouvoiement (« vous »), une ligne par message (► en début de ligne si la
VO en a), sans ajouter de titre comme « message système » s'il n'est pas dans la VO.
Un bruit ou un mot que tu ne comprends pas reste tel quel en minuscules, sans l'inventer.
« note » : seulement pour un jeu de mots ou un choix que le relecteur doit connaître, sinon vide."""
        rep = llm.demander(regles_trad, consigne, SCHEMA_TRAD, max_tokens=600 + 200 * len(a_traduire))
        trad = {str(t.get("n")).strip("[] "): t for t in rep.get("traductions", [])}
        # seconde chance pour les oubliés, par petits paquets : une longue page peut faire
        # échouer le modèle deux fois de suite (page entière en « ??? »)
        for taille in (6, 2):
            manquants = [z for z in a_traduire if z["n"] not in trad]
            for k in range(0, len(manquants), taille):
                paquet = manquants[k:k + taille]
                liste2 = "\n".join(f"[{z['n']}] {z['type']} – {z['locuteur']} : {z['texte']}" for z in paquet)
                rep2 = llm.demander(regles_trad, consigne.replace(liste, liste2), SCHEMA_TRAD,
                                    max_tokens=600 + 200 * len(paquet))
                trad.update({str(t.get("n")).strip("[] "): t for t in rep2.get("traductions", [])})
        for t in trad.values():  # le modèle écrit parfois « dame noel : … » dans la réplique
            qui = str(t.get("locuteur") or "").strip().lower()
            fr = str(t.get("fr") or "")
            if qui and fr.lower().startswith(qui + " :"):
                t["fr"] = fr[len(qui) + 2:].strip()
            elif re.match(r"^[\w' .-]{2,30} : ", fr) and fr.split(" : ", 1)[0].lower() in bible.lower():
                t["fr"] = fr.split(" : ", 1)[1].strip()
        for z in a_traduire:  # titre seul de fenêtre : le modèle invente un contenu
            if re.fullmatch(r"[\s\-■►\[\]]*SYSTEM MESSAGES?[\s\-■►\[\]]*", z["texte"], re.I) and z["n"] in trad:
                trad[z["n"]]["fr"] = "- message système"
        relire_page(regles_trad, bible, a_traduire, trad)
        sortie.append(f"--- {p['fichier']} ---")
        for z in a_traduire:
            t = trad.get(z["n"], {})
            pos = f" ({z['y']} px)" if z["y"] is not None else " (texte sans cadre, à situer)"
            sortie += [f"[{z['n']}] {t.get('locuteur') or z['locuteur']} – {z['type']}{pos}",
                       f"VO : {z['texte']}", f"FR : {t.get('fr', '??? (non traduit)')}"]
            if t.get("note"):
                sortie.append(f"N.d.T. : {t['note']}")
            sortie.append("")
        precedent = "\n".join(sortie[-30:])
        fichier.write_text("\n".join(sortie), encoding="utf-8")   # page par page
    return "\n".join(sortie)


# ---------- étape 4 : bible ----------

SCHEMA_BIBLE = {"type": "object", "properties": {
    "personnages": {"type": "array", "items": {"type": "object", "properties": {
        "nom": {"type": "string"}, "nom_vo": {"type": "string"}, "role": {"type": "string"},
        "apparence": {"type": "string"}, "facon_de_parler": {"type": "string"}},
        "required": ["nom", "role", "apparence", "facon_de_parler"]}},
    "tutoiement": {"type": "array", "items": {"type": "object", "properties": {
        "qui": {"type": "string"}, "a_qui": {"type": "string"}, "tu_vous": {"type": "string"},
        "appellation": {"type": "string"}}, "required": ["qui", "a_qui", "tu_vous"]}},
    "lexique": {"type": "array", "items": {"type": "object", "properties": {
        "vo": {"type": "string"}, "fr": {"type": "string"}, "note": {"type": "string"}},
        "required": ["vo", "fr"]}}},
    "required": ["personnages", "tutoiement", "lexique"]}


def ajouter_dans_section(texte, titre, lignes):
    """Ajoute des lignes à la fin de la section « ## titre » de la bible."""
    i = texte.find(f"## {titre}")
    if i < 0:
        return texte.rstrip() + f"\n\n## {titre}\n\n" + "\n".join(lignes) + "\n"
    j = texte.find("\n## ", i + 3)
    j = len(texte) if j < 0 else j
    return texte[:j].rstrip() + "\n" + "\n".join(lignes) + "\n" + texte[j:]


def etape_bible(serie: Path, chap: str, bible: str, contexte: str, script: str):
    journal("4. Mise à jour de la bible")
    consigne = f"""BIBLE ACTUELLE :
{bible or '(vide)'}

CONTEXTE DU CHAPITRE {chap} :
{contexte}

SCRIPT TRADUIT DU CHAPITRE {chap} :
{script}

Liste UNIQUEMENT ce qui n'est pas déjà dans la bible : nouveaux personnages récurrents, nouvelles
relations tu/vous, nouveaux termes à traduire toujours de la même façon (noms, lieux, techniques,
titres), avec la traduction utilisée dans le script. Listes vides s'il n'y a rien de nouveau."""
    rep = llm.demander(REGLES, consigne, SCHEMA_BIBLE, temperature=0.1)
    fichier = serie / "bible.md"
    texte = bible or lire_fichier(RACINE / "series" / "_modele" / "bible.md")
    ajouts = 0
    deja = texte.lower()
    for p in rep.get("personnages", []):
        if p["nom"].lower() in deja:
            continue
        vo = f" (VO : {p['nom_vo']})" if p.get("nom_vo") else ""
        texte = ajouter_dans_section(texte, "Personnages", [
            "", f"### {p['nom']}{vo}  <!-- ajouté automatiquement, ch. {chap} -->",
            f"- Rôle / statut : {p['role']}", f"- Apparence : {p['apparence']}",
            f"- Façon de parler : {p['facon_de_parler']}"])
        ajouts += 1
    lignes = [f"| {t['qui']} | {t['a_qui']} | {t['tu_vous']} | {t.get('appellation', '')} |"
              for t in rep.get("tutoiement", []) if f"| {t['qui']} | {t['a_qui']} |".lower() not in deja]
    if lignes:
        texte = ajouter_dans_section(texte, "Qui tutoie / vouvoie qui", lignes)
        ajouts += len(lignes)
    lignes = [f"| {l['vo']} | {l['fr']} | {l.get('note', '')} (ch. {chap}) |"
              for l in rep.get("lexique", []) if f"| {l['vo'].lower()} |" not in deja]
    if lignes:
        texte = ajouter_dans_section(texte, "Lexique (termes à garder identiques)", lignes)
        ajouts += len(lignes)
    fichier.write_text(texte, encoding="utf-8")
    journal(f"   {ajouts} ajouts")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        sys.exit(__doc__)
    serie, chap = RACINE / "series" / args[0], args[1]
    if not (serie / "chapitres" / chap).is_dir():
        sys.exit(f"Dossier introuvable : {serie / 'chapitres' / chap}")
    debut = time.time()
    pages = etape_lecture(serie, chap, "--relire" in sys.argv)
    llm.demarrer()
    try:
        bible = lire_fichier(serie / "bible.md")
        gloss = glossaire_pertinent(serie, pages)
        if gloss:
            journal(f"   glossaire : {gloss.count(chr(10)) - 4} termes du chapitre")
        contexte = etape_contexte(serie, chap, pages, bible + gloss)
        script = etape_traduction(serie, chap, pages, bible + gloss, contexte)
        etape_bible(serie, chap, bible, contexte, script)
    finally:
        llm.liberer()
    import export_team
    export_team.exporter(args[0], chap)
    n = sum(len(p["zones"]) for p in pages)
    journal(f"\nTerminé en {(time.time() - debut) / 60:.0f} min : {n} textes.")
    journal(f"  script   : series/{args[0]}/traductions/{chap}.txt")
    journal(f"  team     : series/{args[0]}/team/{chap}.txt (format du lettreur)")
    journal(f"  contexte : series/{args[0]}/contexte/{chap}.md")
    journal(f"  images   : series/{args[0]}/.decoupe/{chap}/ (cadres numérotés)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
