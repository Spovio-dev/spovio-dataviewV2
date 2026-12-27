# Règles de calcul des points de padel à partir des CSV de l'IA

Version 2.2 du 27/12/2026. La version 2.1 a été validée ; la 2.2 change une seule règle : un rebond dans son propre camp est une **Balle au filet** (section 5, état A).

**Référence :** règlement FIP en vigueur au 01/01/2026 (`FIP_Rules-of-Padel.pdf`). Les numéros entre crochets, comme [R7.1.e], renvoient à ses articles. J'ai relu chaque article cité dans le texte du PDF.

**Ce qui change depuis la version 1 :**
- vos 9 réponses ;
- vos 10 corrections ;
- la détection automatique du format à 40-40 ;
- un test et un contre-test pour chaque règle (section 10) ;
- la mesure de l'hypothèse des 99 % (section 11).

**Ce qui change dans la version 2.1 :** vos 8 corrections, notées **D1** à **D8** dans le texte et dans les tests (section 10), et vos réponses de la section 12.

---

## 0. Hypothèses de départ

1. **Données fiables.** Les événements de l'IA sont justes à 99 %. Cette hypothèse sera **mesurée** sur match24-12-4min avant d'être admise (section 11).
2. **Aucune devinette.** Le moteur applique les règles FIP à la suite d'événements.
3. **Point incohérent.** Une séquence qui ne respecte aucune règle donne un point **« incohérent »**. On le traite selon la section 7.1. Il n'est jamais affiché en production.
   - **Point « à vérifier ».** Le moteur trouve un vainqueur, mais une autre lecture reste possible. Le point compte avec ce vainqueur, et il est signalé en `?display=full` pour être revu sur la vidéo.
4. **Une seule règle par chiffre.** Chaque chiffre affiché vient d'une seule règle.
5. **Limite acceptée (Q8) : la balle qui touche un joueur.** L'IA ne voit pas quand la balle touche un joueur [R13.1.j, R13.1.k, R7.1.d, R8.5].
   - Dans ce cas, le résultat du point **peut être faux sans être signalé « incohérent »**. C'est le cas dès que la suite des événements reste possible.
   - Exemple : un smash touche le receveur, puis la balle rebondit chez lui. Le moteur compte un point gagnant, ce qui est le bon vainqueur. Mais il le classe comme « 2ème rebond » au lieu de « balle sur le joueur ».
6. **Même JSON que le moteur actuel.** Le moteur produit exactement le JSON de l'analyse actuelle, et l'interface ne change pas (section 9).

---

## 1. Ce que l'IA fournit

| Fichier | Ce qu'on en tire |
|---|---|
| `all_events.csv` | Les événements de balle : `floor_bounce`, `net_crossing`, `net_hit`, `wall_X0`, `wall_X10`, `wall_Y0`, `wall_Y20`. Chacun a sa frame et sa position X/Y/Z. |
| `serves_selected.csv` | Les services : frame, équipe (`near` / `far`), côté (`left` / `right`), serveur, phase (`warm-up` / `match`). |
| `hit_candidates_all.csv` (`kind = hit`) | Les frappes : frame, joueur, équipe, position de la balle. |
| `rallies_selected.csv` | Le début et la fin de chaque échange. |
| `players_frames.csv` | Les positions des joueurs : dans quelle moitié est chaque équipe, et la position du serveur. |
| `ball3d_xyz.csv` | La trajectoire 3D : elle dit quand la balle franchit le périmètre. |
| `floor_bounces.csv` | Les rebonds, avec la colonne `inside`. |
| `player_hand.csv` | Si chaque joueur est droitier ou gaucher. |

### Le côté du service dans les CSV est celui de l'image

La colonne `side` de l'IA donne le côté **de l'image**, pas la droite du serveur. Le moteur la traduit ainsi :

| Équipe au service | `side` de l'IA | Côté du serveur |
|---|---|---|
| `far` (fond de l'image, face à la caméra) | `left` | **droite** |
| `far` | `right` | gauche |
| `near` (côté caméra, de dos) | `right` | **droite** |
| `near` | `left` | gauche |

**Comment c'est vérifié.** J'ai regardé le premier service de chaque série d'un même serveur, sur 4 matchs, soit 64 séries. Avec cette traduction, il est toujours à droite, sauf dans 3 cas :
- **2 cas :** la vidéo commence en plein jeu.
- **1 cas, sur LIONSadokAttia1 à 64:36 :** J2 sert à gauche juste après J4. C'est exactement l'ordre d'un tie-break [R Tie-break 3], mais ce n'est pas encore vérifié sur la vidéo.

Le moteur vérifie aussi ce côté avec la position du serveur (section 2).

---

## 2. Géométrie du terrain

### Repères

- **Terrain :** 10 × 20 m. X va de 0 à 10, Y de 0 à 20. Le filet est à Y = 10.
- **Lignes de service :** Y = 3,05 et Y = 16,95.
- **Ligne centrale :** X = 5.
- **Les lignes sont bonnes** [R7.1.c].
- **Tolérances :** elles seront fixées **après la mesure de l'erreur 3D** (section 11, correction 10). Jusque-là, aucun chiffre n'est retenu.

### Droite et gauche d'un joueur

Elles sont vérifiées sur vidéo :
- un joueur de la moitié basse (Y < 10) qui regarde le filet a sa droite côté **petits X** ;
- un joueur de la moitié haute a sa droite côté **grands X**.

### Diagonale du service

Le service part de la droite (ou de la gauche) du serveur. Il doit rebondir dans le carré **de l'autre côté de la ligne centrale, dans l'autre moitié** [R6.5].

Concrètement :
- un serveur à X < 5 vise le carré X > 5 ;
- un serveur à X > 5 vise le carré X < 5.

### Réglage par terrain : murs (Q3)

**Le fond, pour les deux variantes** [The Court, Ends] :
- vitre jusqu'à 3 m ;
- grillage de 3 à 4 m.

**Les côtés.** On mesure la distance d au mur du fond le plus proche.

| Côtés | Variante 1 (**par défaut**) | Variante 2 « Crystal » |
|---|---|---|
| d ≤ 2 m | vitre ≤ 3 m, grillage au-dessus (jusqu'à 4 m) | vitre ≤ 3 m, grillage au-dessus |
| 2 < d ≤ 4 m | vitre ≤ 2 m, grillage au-dessus | vitre ≤ 3 m, grillage au-dessus |
| d > 4 m (6 m au centre) | grillage seulement (jusqu'à 3 m) | grillage seulement |

### Réglage par terrain : jeu extérieur (Q6)

Le jeu extérieur est **autorisé ou non**. **Par défaut : non.**

### Dehors (Q5)

« Dehors » veut dire que la balle **franchit le périmètre** (X < 0, X > 10, Y < 0 ou Y > 20), et **seulement d'une de ces deux façons (D8)** :
- **au-dessus de l'enceinte**, c'est-à-dire plus haut que le mur ou le grillage à cet endroit. L'enceinte fait 4 m au fond ; sur les côtés, 4 m près du fond et 3 m au centre (variante 1) ;
- **par une porte**.

Et il ne faut **aucun contact avec un mur à ce moment-là**.

**Les autres cas ne sont pas « Dehors » :**
- **La hauteur seule ne donne jamais « Dehors ».** Une balle haute au-dessus du terrain reste en jeu.
- **La balle « franchit » le périmètre ailleurs** (à travers une vitre, sous la hauteur de l'enceinte, loin d'une porte) **ou en touchant un mur.** C'est une **erreur 3D**, pas un « Dehors ». On traite la balle comme un contact avec ce mur, et on note un avertissement.
- **Un rebond `inside` = faux près d'un mur, sans sortie par le haut ou par une porte juste avant.** Même prudence : c'est une erreur 3D. Le rebond est ramené au pied du mur, dans le terrain, et un avertissement est noté. La distance au mur qui compte comme « près » sera fixée avec les tolérances (section 11).

**Réglage par terrain : les portes.** Il faut leur position et leur hauteur. Elles varient d'un club à l'autre : je les mesurerai sur la vidéo de chaque terrain.

**Côté d'un événement :** celui de l'équipe qui occupe la moitié où il a lieu. On le lit sur la position des joueurs à cette frame, pas sur `near` / `far`.

---

## 3. Score

### 3.1 Règles de base

- **Points :** 0, 15, 30, 40, jeu.
- **Set :** 6 jeux avec 2 jeux d'écart ; à 6-6, tie-break.
- **Tie-break :** 7 points avec 2 points d'écart [R Tie-break 2].
- **Match :** deux sets gagnants.

### 3.2 Format à 40-40 : détection automatique par les services (Q1)

On compte les **points de chaque jeu terminé**, jusqu'au changement de serveur. Une faute de 1er service et un let **ne sont pas des points**.

| Points dans le jeu | Ce que ça dit du format |
|---|---|
| 7 | **point en or** |
| 11 | **Star Point** |
| 12, 14, 16… | **avantages** |
| 8 ou 10 | avantages **ou** Star Point (même score jusque-là) |
| 4, 5, 6 | pas d'information |
| 9, 13, 15…, ou moins de 4 | **anomalie à signaler** |

**Pourquoi ces nombres.**
- **Avantages :** un jeu se termine à 4-0, 4-1, 4-2, 5-3, 6-4, 7-5… Il compte donc 4, 5, 6, 8, 10, 12… points.
- **Point en or :** 4, 5, 6 ou 7 points (le 7e point est le point en or, à 3-3).
- **Star Point :** 4, 5, 6, 8, 10, ou 11 (le point décisif, à la 3e égalité) [R Option 2].

**Comment on choisit le format du match :**
1. **Un seul format pour tout le match (D5).** C'est le format **compatible avec le plus de jeux**. Exiger qu'il soit compatible avec tous les jeux échouerait dès qu'un seul jeu est mal compté.
   - Un jeu de 4 à 6 points est compatible avec les trois formats. Un jeu de 9, 13, 15… points n'est compatible avec aucun.
   - **Égalité qui touche le point en or :** si le point en or est à égalité avec un autre format, on garde le **défaut (point en or)** et on note un **avertissement**.
   - **Égalité entre avantages et Star Point (sans le point en or) :** c'est ma proposition, à valider. On garde les avantages et on note un avertissement qui demande le réglage manuel. Les deux formats donnent le même score jusqu'à la 3e égalité.
2. **Jeux exclus :** le tie-break, et les jeux coupés par la vidéo (le premier jeu si la vidéo commence en plein jeu, et le dernier jeu s'il n'est pas fini).
3. **Jeux en contradiction :** un jeu qui contredit le format retenu est **signalé**. Il a forcément un point en trop ou en moins.
4. **Ordre de priorité :**
   1. **Réglage manuel facultatif :** il passe avant tout.
   2. **Détection automatique.**
   3. **Défaut :** point en or, quand aucun jeu ne donne d'information.
5. **Avantages ou Star Point (seulement des jeux de 8 ou 10 points) :** on n'a pas besoin de trancher. Le score est le même tant qu'on n'atteint pas la 3e égalité.

### 3.3 3e set (Q2)

C'est un réglage par match, avec trois options :
- **3e set normal** (par défaut) ;
- **super tie-break à 10 points**, avec 2 points d'écart [R Score in a set c] ;
- **tie-break à 7 points pour le match** [R Score in a set b]. Vous avez choisi de garder cette option.

### 3.4 Repérer un tie-break par la rotation des serveurs (D6)

Le moteur ne repère pas le tie-break et le super tie-break seulement par le score. Il les repère aussi par **la rotation des serveurs** [R Tie-break 3] :
- **1 point** pour le premier serveur ;
- **puis 2 points par serveur**, en suivant l'ordre de service ;
- le côté change à chaque point.

**Comment on combine les deux :**
- Une suite de services de cette forme est un tie-break, **même si le score calculé n'est pas à 6-6**. Le score des jeux est alors marqué incertain, et un avertissement est noté.
- À l'inverse, un 6-6 calculé sans cette rotation donne un avertissement.
- C'est la rotation qui fait foi pour compter les points du tie-break.

### 3.5 Vainqueur d'un jeu et score saisi à la main (D7, correction 1)

**La fin d'un jeu ne dit pas qui l'a gagné.** Le changement de serveur montre que le jeu est fini, pas qui l'a gagné.
- Si le vainqueur d'un point reste inconnu (7.1), le vainqueur du jeu peut l'être aussi.
- **Un jeu au vainqueur inconnu rend le set incertain.**

On peut saisir **le score des sets à la main**, par exemple « 6-4 3-6 7-5 » :
- **Si un score est saisi, c'est lui qui s'affiche en production.**
- L'écart avec le score du moteur reste visible en `?display=full`.
- Le moteur ne modifie pas ses points pour retrouver le score saisi. Ses statistiques restent les siennes.

---

## 4. Le service

### 4.1 Qui sert et de quel côté

1. **Serveur.** Un seul serveur par jeu.
   - Les équipes alternent d'un jeu à l'autre.
   - Dans une équipe, les deux joueurs alternent.
   - L'ordre est fixe pour tout le set [R6.8].
2. **Côté, cas général.** Le 1er point de chaque jeu se sert à droite. Ensuite, le côté alterne à chaque point joué : **pair = droite, impair = gauche** [R6.5].
3. **Exception (correction 2) : le point décisif.**
   - Concerne le point en or (à 3-3) et le Star Point (à la 3e égalité).
   - **Les receveurs choisissent le côté** [R Option 2, Option 3].
   - La règle « pair = droite » **ne s'applique pas** à ce point. Un service du même côté que le point précédent y est donc normal : ce n'est **ni** un 2e service, **ni** une erreur.
4. **Tie-break** [R Tie-break 3] :
   - le 1er serveur sert 1 point, à droite ;
   - ensuite, chaque serveur sert 2 points, en commençant à gauche ;
   - le set suivant commence par l'équipe qui n'a pas commencé le tie-break [R Tie-break 5].
5. **Receveur.** Le joueur qui reçoit le 1er service d'un jeu le reçoit pendant tout le set. Les receveurs alternent ensuite à chaque point [R8.2, R8.3].

### 4.2 Même serveur, même côté (correction 7)

On regarde ce qui s'est passé sur le service **précédent**, dans cet ordre :

| # | Service précédent | Donc le service actuel est… |
|---|---|---|
| 1 | **1er service fautif** (règles 4.3) | **2e service** |
| 2 | **Filet puis bon carré**, sans grillage | **let** : même numéro de service [R9.1.a, R9.2.c] |
| 3 | Échange **interrompu sans événement décisif** | **point rejoué** (let de point, l'échange repart au 1er service) [R10.1, R9.2.b] |
| 4 | Point précédent **clairement terminé** (événement décisif trouvé) | **deux lectures possibles (D4)**, voir ci-dessous |
| — | Point décisif (point en or ou Star Point) | cas normal, voir 4.1-3 |

**Cas 4 : on ne compte pas le point d'office (D4).** Deux lectures sont possibles :
- **(a) le point compte** : les joueurs se sont trompés de côté [R6.7] ;
- **(b) le 1er service était fautif, mais mal lu** : le service actuel est un 2e service, et il n'y a pas eu de point.

Les deux lectures diffèrent d'**un point** dans le jeu. On les compare avec les **services suivants** :
- le moment où le serveur change doit tomber exactement sur une fin de jeu ;
- le format du match (3.2) ;
- en tie-break, la rotation (3.4).

Le moteur garde la lecture que ces services confirment. **Si rien ne tranche, le point est « à vérifier ».**

**Échange sans événement décisif, puis service du côté opposé (D3).** Le changement de côté montre qu'un point a été joué. Mais on ne sait pas qui l'a gagné : c'est un **point joué, au vainqueur inconnu**, traité selon 7.1.

**Après un 2e service :** une faute est une **double faute**, et le point va aux receveurs [R13.1.q].

### 4.3 Service bon ou faute

**Point de départ.** On lit les événements **après** la frame de frappe du service. Le rebond du serveur avant sa frappe est ignoré [R6.2].

**Le contrôle, dans l'ordre :**

1. **La balle passe le filet ?**
   - Pas de passage, puis un rebond chez le serveur → **faute : Balle au filet**.
2. **Premier contact après le passage :**
   - `floor_bounce` dans le bon carré → service bon, on passe à l'étape 3 ;
   - `floor_bounce` hors du bon carré → **faute : Dehors** [R7.1.c] ;
   - un mur avant le rebond → **faute : Directe vitre** ou **Grillage** (selon le mur) ;
   - une frappe du receveur avant le rebond → **point au serveur** [R8.1, R8.5].
3. **Entre le rebond dans le carré et le 2e rebond (correction 3) :**
   - **un contact avec le grillage**, même **après** la vitre → **faute : Grillage** [R7.1.e] ;
   - la vitre seule → le service reste bon ;
   - **sortie directe par la porte**, sans jeu extérieur autorisé → **faute de service** (correction 4) [R7.1.f]. Ce n'est **pas** un ACE ;
   - sortie directe par la porte, **avec** jeu extérieur autorisé → la balle est en jeu, et les receveurs peuvent la jouer dehors [R14.1.j] ;
   - frappe du receveur → l'échange commence (section 5).

### 4.4 Let

- **Ce que c'est :** `net_hit` + `net_crossing`, puis un rebond dans le bon carré, puis aucun grillage avant le 2e rebond [R9.1.a].
- **La suite :** on rejoue avec **le même numéro de service** [R9.2.c].
- **Ce n'est pas un let :** filet, puis bon carré, **puis grillage** → **faute** [R7.1.e].

### 4.5 ACE et service gagnant

**ACE.** Le service est bon et les receveurs **ne touchent pas** la balle. Le point se termine par une de ces issues :
- un **2e rebond** chez les receveurs, avec ou sans vitre entre les deux ;
- la balle **franchit le périmètre** après la vitre ou par-dessus un mur. Une sortie directe par la porte est l'exception : c'est la faute de 4.3 ;
- la balle repasse le filet vers le serveur et les receveurs ne la touchent pas (règle 5, état C).

**Service gagnant.** Les receveurs touchent la balle, mais leur retour est une faute (section 5).

---

## 5. L'échange

**Principe.**
- Une frappe de l'équipe T est jugée sur les événements qui la suivent.
- **Le point s'arrête au premier événement décisif (correction 5).** Tout ce qui suit est **ignoré jusqu'au service suivant** : balle ramassée, balle renvoyée, rebonds après la fin.
- **Sauf si l'échange continue clairement ensuite (D2).** C'est le cas si on voit **au moins 2 frappes alternées, chacune suivie d'un passage du filet**, après l'événement décisif. Le point est alors **incohérent** : l'événement décisif était probablement une erreur de détection. Une balle renvoyée à l'adversaire entre deux points ne donne qu'une frappe, donc elle ne compte pas.

### État A : la balle est encore chez T

| Événement | Résultat |
|---|---|
| Vitre chez T | Permis [R14.1.b]. On reste en A. |
| **Grillage chez T** | **Faute de T : Grillage** [R13.1.l] (Q4). |
| `net_hit` puis `net_crossing` | Permis [R14.1.e]. On passe en B. |
| `net_crossing` | On passe en B. |
| Rebond chez T | **Faute de T : Balle au filet** [R13.1.l], que l'IA ait vu le `net_hit` ou non : la balle n'a pas passé le filet (v2.2). Elle est dessinée sur le filet. |
| Frappe de l'adversaire **avant** le passage du filet | **Point incohérent (D1).** Le règlement en fait une faute de l'adversaire [R13.1.f]. Mais c'est presque toujours une erreur de détection : un passage du filet manqué, ou une frappe attribuée au mauvais joueur. |
| Nouvelle frappe de T | **Point incohérent (D1).** Le règlement en fait une faute de T [R13.1.i, R13.1.o]. Mais c'est presque toujours une erreur de détection. |
| Franchit le périmètre | **Faute de T : Dehors.** |

### État B : la balle a passé le filet, pas encore de rebond

| Événement | Résultat |
|---|---|
| Rebond dans le terrain adverse | Bon [R14.1.b]. On passe en C. |
| Rebond qui franchit le périmètre (`inside` = faux) | **Faute de T : Dehors.** |
| Vitre adverse | **Faute de T : Directe vitre** [R13.1.g, R13.1.h]. |
| Grillage adverse | **Faute de T : Grillage** [R13.1.g, R13.1.h]. |
| Frappe de l'adversaire (volée) | Permis [R14.1.a]. C'est interdit seulement au retour de service (4.3). |
| Franchit le périmètre | **Faute de T : Dehors.** |

### État C : un rebond bon chez l'adversaire

| Événement | Résultat |
|---|---|
| Vitre ou grillage adverse | Permis en échange [R12.3, R14.1.c]. On reste en C. Au service, le grillage est une faute (4.3). |
| Frappe de l'adversaire | Nouvelle frappe, on repart en A. |
| 2e rebond chez l'adversaire | **Point gagnant de T** [R13.1.c]. |
| **La balle repasse le filet vers T (correction 6)** | **On attend.** L'adversaire peut encore la frapper [R14.1.g]. S'il la frappe → nouvelle frappe, en A. S'il ne la touche pas → **point gagnant de T**, **même si la balle rebondit ensuite chez T**. |
| Franchit le périmètre, **sans jeu extérieur** | **Point gagnant de T** [R13.1.d, R14.1.d]. |
| Franchit le périmètre, **avec jeu extérieur**, par le **fond** | **Point gagnant de T** [R13.1.e]. |
| Franchit le périmètre, **avec jeu extérieur**, par le **côté ou la porte** | On attend : l'adversaire peut la jouer dehors [R14.1.j]. S'il la frappe et qu'elle revient → l'échange continue. **Sans frappe détectée ensuite → point gagnant de T, « à vérifier »** : l'IA ne voit pas la balle hors du terrain, une frappe faite dehors a pu lui échapper. |
| Fin de la vidéo, ou balle perdue sans événement décisif | Échange interrompu : point rejoué si le service suivant est du même côté (4.2, cas 3), sinon point au vainqueur inconnu (D3). |

### Statuts affichés

Ce sont les mêmes noms que dans l'interface :
- **Rebond au sol** ;
- **Point gagnant** ;
- **Balle au filet** ;
- **Directe vitre** ;
- **Grillage** : statut **séparé**, nouveau (Q7) ;
- **Dehors** ;
- **Retour direct**.

« Faute de service » ne s'affiche toujours pas sur la heatmap ni sur les trajectoires. Le 1er service manqué prend le type de faute qu'on a vu.

---

## 6. Vainqueur du point

| Fin | Point pour | Compté comme |
|---|---|---|
| Double faute | receveurs | double faute du serveur |
| ACE | serveurs | ACE |
| Volée du service par le receveur | serveurs | faute du receveur |
| Faute de T | adversaire de T | faute du frappeur de T |
| Point gagnant de T | T | winner du frappeur de T |
| Incohérent | voir 7.1 | — |

---

## 7. Cohérence, erreurs et avertissements

### 7.1 Point incohérent (correction 1)

1. **Le service suivant ne donne pas le vainqueur :** que ce soit un point gagné ou perdu, le côté change de la même façon.
2. **La fin du jeu peut trancher.** On teste les **deux vainqueurs possibles**. On garde celui qui termine le jeu **exactement** au changement de serveur observé.
   - Exemple : à 40-30, le serveur change juste après le point incohérent. Si les serveurs avaient gagné, le jeu serait fini : on garde ce vainqueur. Si les receveurs avaient gagné, il y aurait 40-40 et pas de changement de serveur.
3. **Si ça ne tranche pas :** le point est **« vainqueur inconnu »**. Le score du jeu est marqué **incertain**.
   - Le changement de serveur montre que le jeu est fini, pas qui l'a gagné (D7). Le vainqueur du jeu reste donc inconnu, et **le set est incertain**.
4. **Contrôle :** le score des sets saisi à la main (3.5). S'il existe, c'est lui qui s'affiche en production.

### 7.2 Erreurs des joueurs (correction 8)

**Les cas :** erreur de côté, de serveur, de receveur ou de changement de camp.
- **Les points restent valables** [R5.3, R6.7, R6.9, R8.4].
- Le moteur **se recale sur ce qu'il voit** : le serveur réel, le côté réel, la moitié réelle. Il note un **avertissement**, visible en `?display=full` seulement.
- **Exception :** une faute de 1er service juste avant la correction d'une erreur de serveur ne compte pas [R6.9]. Le moteur ne peut pas voir le moment où les joueurs s'en rendent compte. Il garde donc la faute et note l'avertissement.

### 7.3 Contrôles

Chaque échec donne un avertissement. Le point reste compté, sauf incohérence.

1. **Côté du service et score.** Il faut « pair = droite », sauf au point décisif (4.1-3) et en tie-break (4.1-4).
2. **Même serveur, même côté.** Ce doit être un des 4 cas de 4.2.
3. **Rotation.** Les équipes alternent à chaque jeu, et les joueurs dans chaque équipe [R6.8].
4. **Receveur.** C'est le même joueur pour le 1er point de chaque jeu, pendant tout le set [R8.2].
5. **Changement de camp.**
   - Les équipes changent de moitié après les jeux impairs [R5.1], et tous les 6 points en tie-break [R5.2].
   - La moitié vient de la position des joueurs.
6. **Alternance des frappes** : A, B, A, B [R12.1].
7. **Fin de jeu.** Le serveur change exactement quand le score dit que le jeu est fini (3.2).
8. **Format.** Un jeu qui contredit le format du match est signalé (3.2).
9. **Score des sets.** Il est comparé à la saisie manuelle, si elle existe (3.5).
11. **Tie-break.** La rotation des serveurs et le score doivent être d'accord (3.4).
10. **Position du serveur.** Il frappe derrière la ligne de service [R6.1], du côté annoncé. La traduction de `side` est vérifiée par la position du serveur.

---

## 8. Statistiques par joueur

### Service
- 1ers services réussis, en %.
- 2èmes services réussis, en %.
- Doubles fautes.
- ACE.
- Services gagnants.
- Points gagnés derrière le 1er service, et derrière le 2ème.
- Jeux de service gagnés.
- Lets : comptés, pas affichés comme fautes.

### Retour
- Points gagnés en retour.
- Fautes de retour.
- Breaks réussis et balles de break.

### Frappes
- Nombre de frappes.
- Winners, avec leur issue.
- Fautes par type : Balle au filet, Directe vitre, Grillage, Dehors.
- Volées. Le seuil du smash est à fixer après la mesure de l'erreur 3D.
- Jeu après la vitre.
- Zones d'impact adverse.

**Coup droit / revers (correction 9) :** **hors production tant qu'il n'est pas vérifié sur vidéo.** Il reste visible en `?display=full`.

### Échange et physique
- Durée des échanges.
- Frappes par échange.
- Distance parcourue et vitesse.
- Temps au filet et temps au fond. Le seuil est à fixer.

---

## 9. Le second moteur (Q9)

1. **Où :** `backend/spovio_rules/`, dans le dépôt actuel, sur une **nouvelle branche** créée depuis `fix/metrics`. Il n'y a pas de nouveau dossier ni de copie du frontend.
2. **Comment l'activer :** par une option, par exemple `compute.py --engine rules`, ou un paramètre de l'API. Le moteur actuel reste celui par défaut.
3. **Même JSON :** même schéma que `compute_all`, donc l'interface ne change pas.
   - Les nouveaux champs sont **facultatifs** : statut `grillage`, avertissements, format détecté, score incertain, « vainqueur inconnu ».
   - Le statut `grillage` a besoin d'un libellé dans `shotStatus.ts`.
4. **Les règles du moteur :**
   - chaque règle de ce document a son test et son contre-test (section 10) ;
   - les réglages (format, 3e set, variante de mur, jeu extérieur, score saisi) ont des valeurs par défaut et peuvent être donnés par match.
5. **Comparaison :** les deux moteurs tournent sur vos matchs, et la liste des points où ils ne sont pas d'accord est produite.

---

## 10. Tests et contre-tests

Chaque test est un petit match synthétique, une suite d'événements construite à la main. Le contre-test vérifie que la règle **ne se déclenche pas** quand elle ne doit pas.

| Règle | Test (la règle s'applique) | Contre-test (elle ne s'applique pas) |
|---|---|---|
| **C1** incohérent tranché par la fin du jeu | 40-30, point incohérent, puis le serveur change → point aux serveurs | 30-30, point incohérent, puis même serveur → « vainqueur inconnu », score incertain |
| **C1** score saisi | Saisie « 6-4 », moteur 6-3 → écart signalé | Saisie identique au moteur → aucun avertissement |
| **D1** frappe adverse avant le filet | Frappe de T, puis frappe de l'adversaire sans passage du filet → incohérent | Frappe de T, passage du filet, frappe de l'adversaire → l'échange continue |
| **D1** deux frappes de T | Frappe de J1, puis frappe de J2 sans passage du filet → incohérent | Frappe de J1, vitre chez A, passage du filet → l'échange continue |
| **D2** l'échange continue après un événement décisif | 2e rebond, puis 2 frappes alternées avec passage du filet → incohérent | 2e rebond, puis une seule frappe (balle renvoyée) → winner, le reste est ignoré |
| **D3** sans événement décisif, côté opposé | Échange sans événement décisif, puis service du côté opposé → point joué, vainqueur inconnu | Même échange, puis service du même côté → point rejoué |
| **D4** deux lectures, tranchées | Cas 4, puis le serveur change 1 point plus tôt que ne le prévoit la lecture (a) → lecture (b), 2e service | Cas 4, puis le serveur change au moment prévu par la lecture (a) → le point compte |
| **D4** rien ne tranche | Cas 4, puis la vidéo s'arrête avant la fin du jeu → « à vérifier » | Point précédent terminé, puis service du côté opposé → ni cas 4, ni « à vérifier » |
| **D5** format le plus compatible | 5 jeux de 7 points et 1 jeu de 8 → point en or, le jeu de 8 est signalé | 1 jeu de 7 et 1 jeu de 11 → égalité qui touche le point en or : défaut, avertissement |
| **D5** égalité sans le point en or | 1 jeu de 11 et 1 jeu de 12 → avantages, avertissement « réglage manuel » | 2 jeux de 12 et 1 jeu de 11 → avantages, sans avertissement d'égalité |
| **D6** tie-break par la rotation | Services 1 puis 2 par 2 avec un score calculé à 6-5 → tie-break, jeux incertains, avertissement | Rotation normale (même serveur pendant tout le jeu) → pas de tie-break |
| **D6** super tie-break | 1-1 en sets, rotation 1 puis 2 par 2 → super tie-break | 1-1 en sets, réglage « 3e set normal », rotation normale → 3e set normal |
| **D7** vainqueur du jeu inconnu | Point au vainqueur inconnu, jeu fini au changement de serveur, sans pouvoir trancher → set incertain | Même jeu tranché par 7.1-2 → set certain |
| **D7** score saisi en production | Saisie « 6-4 », moteur 6-3 → production affiche 6-4, `?display=full` montre l'écart | Pas de saisie → production affiche le score du moteur |
| **D8** dehors par le haut | Balle à Z = 4,5 m qui franchit Y = 20, sans contact mur → Dehors | Balle à Z = 1,5 m qui « franchit » Y = 20 (à travers la vitre) → mur du fond, erreur 3D, pas Dehors |
| **D8** dehors par la porte | Balle qui franchit X = 10 à l'endroit d'une porte, à 1 m de haut → Dehors | Même passage hors d'une porte → mur de côté, erreur 3D |
| **D8** rebond près d'un mur | Rebond `inside` = faux à 5 cm du mur, sans sortie juste avant → rebond au pied du mur, avertissement | Rebond `inside` = faux après une sortie par la porte → Dehors |
| **Jeu extérieur** | Autorisé, sortie par la porte, aucune frappe détectée → point à T, « à vérifier » | Autorisé, sortie par le fond → point à T, sans « à vérifier » |
| **C2** point décisif | Point en or à 3-3, service du même côté que le point d'avant → point normal, sans avertissement | Même situation à 30-30 → règle 4.2 (2e service, let…) |
| **C3** grillage au service | Bon carré, puis vitre, puis grillage → faute Grillage | Bon carré, puis vitre, puis 2e rebond → ACE |
| **C3** grillage en échange | Rebond adverse, puis grillage, puis frappe adverse → jeu continue | — (même suite au service = faute, test ci-dessus) |
| **C4** porte au service | Sortie directe par la porte, sans jeu extérieur → faute de service | Même sortie avec jeu extérieur autorisé → balle en jeu |
| **C5** arrêt au 1er événement décisif | 2e rebond, puis des rebonds et une frappe (balle ramassée) → winner, le reste est ignoré | Rebond, frappe adverse, rebond → l'échange continue |
| **C6** balle qui repasse le filet | Repasse vers T, pas de frappe, rebond chez T → point à T | Repasse vers T, l'adversaire la frappe → l'échange continue |
| **C7** 1er service fautif | Service au filet, puis même serveur, même côté → 2e service | Service bon, échange, puis même serveur, côté opposé → 1er service |
| **C7** let | Filet, puis bon carré, puis même côté → let, toujours 1er service | Filet, puis bon carré, puis grillage → faute |
| **C7** échange interrompu | Échange sans événement décisif, puis même côté → point rejoué | Échange terminé par un 2e rebond, puis même côté → C7 cas 4 |
| **C7** erreur de côté | Point terminé, puis même côté → le point compte, avertissement | Point terminé, puis côté opposé → aucun avertissement |
| **C8** erreur de serveur | Mauvais joueur au service → points valables, recalage, avertissement | Bonne rotation → aucun avertissement |
| **C8** pas de changement de camp | Équipes restées dans leur moitié après le jeu 3 → points valables, avertissement | Changement après le jeu 3 → aucun avertissement |
| **C9** coup droit / revers | Production : absent du JSON affiché | `?display=full` : présent |
| **C10** tolérance | Seuils chargés depuis le réglage mesuré | Sans mesure : aucun seuil arbitraire (test qui échoue s'il en trouve un) |
| **Q1** format | Un jeu de 7 points → point en or ; un jeu de 11 → Star Point ; un jeu de 12 → avantages | Que des jeux de 4 à 6 points → défaut point en or ; un jeu de 9 → anomalie |
| **Q1** priorité | Réglage manuel « avantages » et un jeu de 7 points → avantages, jeu signalé | Pas de réglage → détection |
| **Q1** exclusions | Tie-break de 9 points → pas d'anomalie | Jeu normal de 9 points → anomalie |
| **Q3** variante de mur | Impact côté, d = 3 m, Z = 2,5 m : variante 1 → grillage | Même impact en variante 2 → vitre |
| **Q4** grillage chez soi | Frappe, grillage chez T, puis passage du filet → faute de T | Frappe, vitre chez T, puis passage → jeu continue |
| **Q5** dehors | Rebond à Y = 20,3 → Dehors | Balle à Z = 6 m au-dessus du terrain, puis rebond dedans → pas Dehors |
| **v2.2** rebond chez soi | Frappe de T, pas de passage du filet, rebond chez T (sans `net_hit` vu) → Balle au filet | Frappe de T, passage du filet, sortie par-dessus le fond → Dehors |
| **Q6** jeu extérieur | Autorisé, sortie par le côté, frappe dehors → jeu continue | Non autorisé, même sortie → point au frappeur |
| **Côté de l'IA** | `far` + `left` → droite du serveur | `near` + `left` → gauche |

---

## 11. Mesure de l'hypothèse des 99 % (match24-12-4min)

**Les fichiers :**
- La fiche à remplir : `backend/ground_truth/match24-12-4min_evenements.csv`.
- Le script de mesure : `backend/ground_truth/events.py`.

**La fiche.** Elle liste chaque événement que l'IA a vu pendant les échanges du match, sans l'échauffement : services, frappes, rebonds, passages du filet, filet touché, murs. En la remplissant, vous indiquez pour chaque ligne :
- `ok` : l'événement est juste ;
- `faux` : l'événement n'a pas eu lieu ;
- `autre` + la bonne valeur : un détail est faux (le joueur, la zone, vitre ou grillage…).

Vous ajoutez aussi une ligne `manquant` pour chaque événement que l'IA n'a pas vu. Il faut regarder toute la vidéo, y compris entre les échanges, pour retrouver les services que l'IA a manqués.

Chaque échange se termine par une ligne **« Fin de l'échange »**. Vous y notez le **vainqueur réel** (A, B, `?`, ou `aucun` quand le service n'a pas donné de point) et le **score du jeu** après ce point. Le script compare ces vrais résultats à ceux du moteur actuel, puis à ceux du moteur de règles quand il existera.

**Le script donne, par type d'événement :**
- **précision :** la part des événements de l'IA qui ont vraiment eu lieu ;
- **rappel :** la part des événements réels que l'IA a vus ;
- **détails justes :** la part des événements trouvés dont le détail est juste.

Il donne aussi les **indices d'erreur 3D**, qui ne demandent pas de saisie :
- la hauteur des `net_hit` par rapport au filet (0,88 à 0,92 m) ;
- les passages du filet sous la bande ;
- la distance à la ligne des rebonds dont vous corrigez la zone.

**État au 27/12/2026.** La fiche est prête : 251 événements dans 15 échanges.
- Il y a 15 services, 65 frappes, 76 rebonds, 63 passages du filet, 2 filets touchés, 23 murs du fond et 7 murs de côté.
- Premier indice, avant toute saisie : 1 passage du filet sur 63 est 2 cm sous la bande, ce qui est impossible. Cela donne un premier ordre de grandeur de l'erreur en hauteur.

**Ensuite :**
- les tolérances (correction 10) seront fixées à partir de ces écarts ;
- l'hypothèse des 99 % sera gardée ou corrigée, type d'événement par type.

---

## 12. Réponses et dernier point à valider

**Vos réponses :**
1. **Tie-break à 7 pour le match :** l'option est gardée (3.3).
2. **Jeu extérieur :** la limite est acceptée. Une sortie par le côté ou la porte, sans frappe détectée ensuite, donne un point « à vérifier » (section 5, état C).

**Il reste à valider :**
- l'égalité entre avantages et Star Point (D5) : je propose de garder les avantages, avec un avertissement ;
- les portes de chaque terrain (D8) : leur position et leur hauteur sont à mesurer sur la vidéo.
