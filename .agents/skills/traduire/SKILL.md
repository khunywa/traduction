---
name: traduire
description: Traduit en français un chapitre de webtoon (raws coréennes, anglaises, japonaises ou chinoises) et produit un script de traduction bulle par bulle, sans les SFX, en adaptant la façon de parler de chaque personnage. Usage /traduire <série> <chapitre>.
argument-hint: <série> <chapitre>
allowed-tools: Bash(python outils/decouper.py *), Bash(python outils/contexte.py *), Bash(python outils/export_team.py *), Read, Write, Edit, Glob
---

# Traduire un chapitre de webtoon

Arguments : `$ARGUMENTS` = `<série> <chapitre>` (ex. `le-chevalier-dechu 12`).
S'il manque quelque chose, liste les dossiers de `series/` et demande.

Dossiers (depuis la racine du projet) :
- pages : `series/<série>/chapitres/<chapitre>/` (PNG, JPEG ou WebP)
- bible : `series/<série>/bible.md` (personnages, tu/vous, lexique : ce qui ne change pas)
- glossaire (s'il existe) : `series/<série>/glossaire.md` (glossaire de la team : lieux,
  techniques, personnages secondaires, souvent long)
- contexte : `series/<série>/contexte/<chapitre>.md` (ce qui se passe, scène par scène)
- tranches : `series/<série>/.decoupe/<chapitre>/`
- script final : `series/<série>/traductions/<chapitre>.txt`

## Le principe : tout le contexte passe par des fichiers

Un chapitre fait souvent 40 à 80 tranches. Ce que tu as vu au début peut sortir de ta
mémoire avant la fin, et tu ne vois rien des chapitres précédents. Donc :
- avant de traduire, tu lis le contexte des **3 derniers chapitres** ;
- pendant la lecture, tu écris **au fur et à mesure** le contexte du chapitre en cours ;
- tu traduis en t'appuyant sur ce fichier, pas sur ta mémoire des images.

Le fichier de contexte d'un chapitre est aussi ce que lira la traduction du chapitre
suivant : écris-le pour quelqu'un qui n'a pas vu les images.

## 1. Préparer

1. Lance `python outils/decouper.py "series/<série>/chapitres/<chapitre>" "series/<série>/.decoupe/<chapitre>"`.
2. Lance `python outils/contexte.py <série> <chapitre>` et lis toute la sortie : la bible,
   le contexte des 3 derniers chapitres traduits, la fin du script précédent. C'est là
   que tu apprends où en est l'histoire, qui est où, qui tutoie qui, et la dernière scène.
   Pas de bible : copie `series/_modele/bible.md` et remplis-la pendant ce chapitre.
   S'il y a un `glossaire.md`, cherches-y (Grep) les noms et techniques du chapitre : ses
   traductions sont celles de la team et passent avant tes choix ; la team change parfois
   un nom de la VO (ex. « Devourer » → « swallow »).
3. Lis `consignes.md` (à la racine du projet) : ce sont les consignes de style de
   l'utilisateur pour toutes les séries. Elles s'appliquent à chaque réplique ; seule la
   bible de la série passe avant (noms, termes, façons de parler).
4. Lis `manifeste.txt` : pour chaque tranche, les pages d'origine et les bulles visibles ;
   à la fin, la page et la hauteur de chaque bulle numérotée.

## 2. Première passe : lire et écrire le contexte

Crée `series/<série>/contexte/<chapitre>.md` à partir de `series/_modele/contexte.md`.

Lis les tranches dans l'ordre, **par paquets d'environ 10** (Read sur chaque `.jpg`, y
compris celles en demi-taille : sans texte, mais elles montrent l'action). Après chaque
paquet, **ajoute tout de suite** au fichier de contexte ce que tu viens de voir :
- une section par scène (nouveau lieu, nouveau moment ou nouveaux personnages), avec
  ses tranches et ses numéros de bulles ;
- qui est présent, qui parle à qui, ce qui se passe, l'ambiance, les émotions ;
- pour chaque réplique dont le locuteur n'est pas évident, qui la dit et pourquoi tu le
  penses (queue de la bulle, personnage à l'image, réponse à la bulle précédente) ;
- ce qu'une réplique veut dire grâce au contexte (ironie, allusion à un chapitre
  précédent, mensonge, double sens).

Une scène qui continue sur le paquet suivant : complète sa section, n'en crée pas une autre.
Une révélation plus loin change le sens d'une réplique déjà vue (un traître, une identité
cachée) : note-le dans la scène concernée.

Chaque bloc de texte détecté est entouré d'un **cadre rouge numéroté**. Les numéros sont
ceux du script : le lettreur les retrouve grâce au manifeste. Une bulle de plusieurs
paragraphes peut avoir plusieurs numéros ; une fenêtre système, un numéro par ligne.

Pour savoir qui parle :
- la queue de la bulle pointe vers le locuteur ; une bulle sans queue près d'un
  personnage est souvent sa pensée ;
- utilise les apparences décrites dans la bible ;
- les réponses s'enchaînent : dans un échange à deux, les bulles alternent ;
- si tu hésites vraiment, écris `?` et ton meilleur choix, ex. `Kael ?`.

Une bulle qui déborde sur deux tranches porte le même numéro dans les deux : ne la
traduis qu'une fois.

À la fin de la lecture, remplis « Fin du chapitre » et « Fils en cours » dans le contexte.

## 3. Deuxième passe : traduire

Relis d'abord `contexte/<chapitre>.md` en entier. Puis traduis **image d'origine par
image d'origine**, en ajoutant chaque page au script dès qu'elle est finie (pas tout
à la fin). Pour chaque page, relis la section de contexte de ses scènes ; si tu ne
vois plus nettement les images de la page, relis ses tranches avant de traduire.

## 4. Ce qu'on traduit, ce qu'on saute

À traduire :
- bulles de dialogue, de pensée, de cri ;
- cartouches de narration ;
- texte utile à l'histoire : lettres, panneaux, écrans, fenêtres de système (style
  « [Quête accomplie] »), titres de chapitre ;
- les interjections **dans une bulle** (« Ah ! », « Hein ? », « Tch. ») : c'est du dialogue.

Le détecteur ne met pas de cadre sur les SFX. S'il oublie un vrai texte (titre très
stylisé, texte sur fond chargé), traduis-le quand même avec le numéro de la bulle
précédente suivi de `+` (ex. `[12+]`) et dis où il est.

À sauter, **sans les mentionner** sauf s'ils ont un cadre :
- tous les SFX : onomatopées dessinées dans l'image, hors bulle (쾅, 휙, 두근, ドン,
  ゴゴゴ, 砰, BOOM, SLASH, *thud*…) ;
- crédits, logos, filigranes, tags de sites de scan, numéros de page, messages de la
  plateforme (« à suivre », appels aux commentaires…).

Si l'un d'eux a un cadre, écris juste `[n] ignoré (crédit)` ou `[n] ignoré (SFX)` pour que
la numérotation reste complète.

## 5. Traduire avec la bonne voix

Suis `consignes.md` : naturel avant tout, fidèle au sens, sans rien ajouter ni enlever.
Ne traduis pas mot à mot : écris ce que ce personnage dirait en français dans
cette situation. La bible prime sur tout ; à défaut, ces repères :

| Personnage | Registre |
|---|---|
| Roi, noble, chevalier | soutenu, phrases construites, vouvoiement, « Messire », « Votre Altesse », pas d'élision ni d'argot |
| Mage, érudit, prêtre | soutenu, vocabulaire précis, parfois solennel |
| Soldat, mercenaire | direct, sec, jurons d'époque (« Bon sang », « Par les dieux ») plutôt que modernes |
| Paysan, villageois, marchand | familier, élisions (« J'sais pas », « Ben »), tournures simples, peut vouvoyer un noble maladroitement |
| Voyou, bandit | argot, menace, tutoiement agressif |
| Enfant | phrases courtes, vocabulaire simple |
| Univers moderne / lycée | langage parlé actuel, sans argot daté |

Une même personne change de ton selon à qui elle parle et selon l'émotion :
un chevalier reste soutenu face au roi mais peut être plus sec en plein combat.

**Tu ou vous** — déduis-le de la VO puis garde-le cohérent (et inscris-le dans la bible) :
- coréen : 존댓말 (-요, -습니다) → vous ; 반말 → tu. 님 / 씨 indiquent du respect ;
- japonais : keigo / です・ます → vous ; forme neutre → tu. -sama, -dono → respect ;
- chinois : 您 → vous ; 你 → tu, selon le contexte et les titres ;
- anglais : aucune marque, décide d'après le statut et la relation.

Honorifiques : remplace-les par un équivalent français (« Messire Kael », « Maître »,
« Grand frère » …) sauf si la bible dit de les garder.

Lexique : utilise toujours la traduction de la bible pour les noms, lieux, techniques,
titres. Un nouveau terme récurrent → choisis une traduction et ajoute-la au lexique.

Longueur : les bulles sont petites. Reste proche de la longueur de la VO, coupe le
superflu plutôt que d'allonger.

Ponctuation française : espace insécable avant ? ! : ; , guillemets « », points de
suspension « … ».

## 6. Écrire le script

Écris `series/<série>/traductions/<chapitre>.txt` sous cette forme :

```
=== <Série> – Chapitre <n> ===

--- 01.png ---
[1] Kael – bulle (1750 px)
VO : 폐하, 제가 가겠습니다.
FR : Votre Majesté, laissez-moi y aller.

[2] Narration (1910 px)
VO : 그날 밤, 왕국은 불탔다.
FR : Cette nuit-là, le royaume brûla.

[3] Paysan – cri (4695 px)
VO : 도망쳐!!
FR : Fuyez !!

--- 02.png ---
[4] Lyra – pensée (70 px)
...
```

- Un en-tête par image d'origine ; pour chaque bulle, sa hauteur dans la page (colonne
  « hauteur » du manifeste), pour que le lettreur la retrouve.
- Les bulles dans l'ordre de lecture. Les numéros suivent les cadres rouges ; si l'ordre
  de lecture diffère (deux bulles côte à côte), garde les numéros et suis l'ordre de lecture.
- Sans cadres (détecteur absent) : numérote toi-même, en continu sur le chapitre, et
  donne la tranche à la place de la hauteur.
- Types : bulle, pensée, cri, chuchotement, narration, texte (panneaux, lettres,
  écrans), système.
- `N.d.T. :` sur une ligne à part pour un jeu de mots, une référence culturelle ou
  un choix de traduction que le relecteur doit connaître. Avec parcimonie.

## 7. Relire le script

Relis tout `traductions/<chapitre>.txt` avec le contrôle qualité de `consignes.md` :
orthographe, accords et conjugaison, fluidité, cohérence entre les répliques, tournures
calquées sur la VO, sens respecté. Corrige directement dans le fichier.

Puis lance `python outils/export_team.py <série> <chapitre>` : il écrit
`series/<série>/team/<chapitre>.txt`, le même texte au format de la team pour le lettreur
(minuscules, préfixes hb: db: dc: C: S: N:, « // » entre les deux parties d'une double bulle).

## 8. Mettre à jour la bible et vérifier le contexte

Dans `bible.md` (ce qui reste vrai d'un chapitre à l'autre) :
- nouveaux personnages (nom, rôle, apparence, façon de parler) ;
- nouvelles paires tu/vous et appellations, ou celles qui changent (et pourquoi) ;
- nouveaux termes du lexique.

Relis `contexte/<chapitre>.md` : le résumé en tête est rempli, « Fin du chapitre » dit
exactement où on s'arrête (lieu, personnages, dernière réplique, cliffhanger), et rien
n'y contredit tes choix de traduction.

## 9. Terminer

Dis en quelques lignes : nombre de bulles, nouveaux personnages ou termes ajoutés à la
bible, et les attributions ou passages incertains à vérifier (avec leur numéro).
Si aucun des chapitres précédents n'avait de contexte, signale-le : la traduction
du début du chapitre peut manquer d'informations.
