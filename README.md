# Traduction de webtoons

Traduit un chapitre en français (depuis le coréen, l'anglais, le japonais ou le chinois)
et produit un script bulle par bulle, sans les SFX, en gardant la voix de chaque personnage.

## Organisation

```
series/
  _modele/                    modèles de bible et de contexte
  <ma-serie>/
    bible.md                  personnages, tu/vous, lexique (créée au 1er chapitre)
    glossaire.md              (facultatif) le glossaire de la team : lieux, techniques…
    contexte/
      12.md                   ce qui se passe dans le chapitre 12, scène par scène
    chapitres/
      12/                     les images du chapitre 12 (png, jpeg, webp), dans l'ordre
    traductions/
      12.txt                  le script produit (VO, FR, position de chaque bulle)
    team/
      12.txt                  le même texte au format de la team, pour le lettreur
    .decoupe/12/              tranches numérotées (à regarder pour situer une bulle, supprimable)
```

Les images sont lues dans l'ordre naturel des noms (`1.png, 2.png, … 10.png`).

## Utilisation

1. Mets les images dans `series/<ma-serie>/chapitres/<n>/`.
2. Dans Claude Code, ouvert dans ce dossier : `/traduire <ma-serie> <n>`
3. Relis `series/<ma-serie>/traductions/<n>.txt`. Les passages incertains sont listés à la fin.

Langues : coréen, japonais (y compris le texte vertical), chinois et anglais.

Les bulles sont repérées avec le détecteur de texte de l'appli **clean**
(`../clean/models/comictextdetector.pt.onnx`), avec le même seuil : ce que clean efface
comme bulle est traduit, ce qu'il laisse comme SFX est ignoré. Chaque bulle reçoit un
numéro et, dans le script, son image et sa hauteur en px pour la retrouver.
Les tranches avec les cadres numérotés sont dans `.decoupe/<n>/`.

## Le contexte : chaque chapitre suit le précédent

Avant de traduire un chapitre, Claude lit le fichier `contexte/` des **3 chapitres
précédents** et la fin du script précédent (`python outils/contexte.py <série> <n>`
affiche tout ça). Il sait ainsi où en est l'histoire, qui est où et comment s'est
terminée la dernière scène.

Il traduit ensuite en deux temps :
1. Il lit tout le chapitre par paquets d'une dizaine de tranches et écrit
   `contexte/<n>.md` au fur et à mesure : une section par scène (qui est là, qui parle à
   qui, ce qui se passe, les sous-entendus), puis la fin du chapitre et les intrigues en
   cours. Comme tout est écrit dans le fichier, rien ne se perd sur un long chapitre, et
   une réplique de la fin peut s'appuyer sur ce qui s'est passé au début.
2. Il traduit page par page en relisant ce fichier.

Ce fichier sert au chapitre suivant, puis aux deux d'après. Si un résumé est faux,
corrige-le : la suite partira de ta version.

Sur une série déjà commencée, il n'y a pas de contexte pour les chapitres d'avant.
Tu peux en écrire un court pour le dernier chapitre déjà traduit (sur le modèle de
`series/_modele/contexte.md`), surtout la partie « Fin du chapitre ».

## Les consignes : le style de toutes les traductions

`consignes.md` décrit comment traduire (naturel, fidélité, format scantrad, relecture).
Il est relu à chaque traduction, par Claude comme par la traduction locale, pour toutes
les séries. Modifie-le quand tu veux changer le style général ; ce qui est propre à une
série va dans sa bible, qui passe avant.

## La bible : les personnages et le vocabulaire

`bible.md` garde la mémoire de la série d'un chapitre à l'autre : qui est chevalier, qui
est paysan, qui vouvoie qui, comment on traduit chaque nom ou technique. Claude la remplit
au fur et à mesure, mais **corrige-la toi-même** quand un choix ne te plaît pas
(ex. « Kael parle sec et ne dit jamais "Messire" ») : ça vaut pour tous les chapitres suivants.

Un glossaire long (des centaines de techniques) va plutôt dans `glossaire.md`, en tableaux
`| VO | FR | Note |` : l'outil local n'envoie au modèle que les lignes dont le terme VO
apparaît dans le chapitre, et `/traduire` y cherche les noms du chapitre.

Sur une série déjà commencée, remplis aussi la bible avant le premier `/traduire` avec ce que
tu sais déjà (noms, tutoiement, termes) pour que la suite colle à tes chapitres précédents.

## Prérequis

Python avec : `python -m pip install pillow numpy onnxruntime opencv-python-headless`
(déjà installés ici).

Le détecteur est cherché dans `../clean/models/`. S'il est ailleurs, indique son chemin dans la
variable `TRAD_DETECTEUR`. Sans détecteur, la traduction marche quand même, mais sans cadres
numérotés.
