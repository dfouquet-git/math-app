# Rapport sur monKu, l'application d'exercices de maths

monKu est une application personnelle d'exercices de maths dans l'esprit des feuilles Kumon (niveaux E à J, 200 feuilles par niveau, recto « a » et verso « b »).
L'élève écrit au stylet sur la feuille ; l'application chronomètre, enregistre le tracé, aide à corriger, garde le journal et fait
refaire les erreurs le lendemain. Environ 3 200 lignes de Python, plus un composant JavaScript pour l'écriture.

## 1. Fonctionnement général

### Les deux rôles
| Rôle | Pages |
|---|---|
| Élève | Accueil (anneau des 200 feuilles, flammes de série), Étude, Journal, Calendrier, Tableau de bord |
| Admin | Administration, Validation, Corrigés, Contrôle OCR, Tableau de bord |

Au premier lancement, l'application demande de créer le compte admin. L'admin crée ensuite les élèves (niveau et feuille de départ,
mot de passe). Les mots de passe sont hachés (PBKDF2, 240 000 itérations).

### Le parcours d'une séance
1. **Accueil** : anneau de progression (feuilles complétées sur 200), nombre de jours consécutifs d'étude avec des flammes qui
   grandissent (1 flamme sous 7 jours, 3 de 7 à 29, 5 à partir de 30) et bouton pour commencer.
2. **Étude** : la feuille du jour s'affiche dans un composant canvas. L'élève écrit sa réponse dans l'encadré « réponse » de chaque
   exercice, le temps est chronométré (pause possible). En quittant, l'application propose d'enregistrer, et un garde-fou bloque le
   bouton « retour » de la tablette pour ne pas perdre le travail.
3. **Enregistrement** : les traits (x, y, temps, pression) sont stockés dans SQLite avec la position des encadrés de réponse.
   La tentative passe à l'état « en attente ».
4. **Validation (admin)** : l'admin ouvre la tentative, voit l'écriture de l'élève et les bonnes réponses dans la marge de droite,
   puis marque les erreurs (voir section 3).
5. **Note et reprise** : la note suit la grille Kumon (0 erreur = 100 %, 1 = ~80 %, 2 = ~70 %, 3 ou plus = moins de 70 %). Les numéros
   faux (×) ou justes mais pas assez réduits (△) sont à refaire à la séance suivante, et la boucle dure jusqu'à 100 %.
6. **Journal** : une ligne par jour avec la durée et les résultats par bandes de 10 feuilles ; chaque case ouvre la feuille terminée.

### Progression
`core/progression.py` : retour de 10 feuilles après 2 journées lentes consécutives (paramètres `SLOW_DAYS_BEFORE_BACK` et
`BACK_SHEETS`) ; le détail des règles d'avance se lit dans ce fichier.

### Génération des feuilles
`subjects/math/curriculum/curriculum.yaml` décrit les 20 blocs de chaque niveau. Les générateurs (`generators/`) fabriquent les
exercices de façon déterministe à partir du niveau et du numéro de feuille : la même feuille se régénère toujours à l'identique. Chaque
exercice porte sa réponse canonique et sa valeur exacte. `sheets/render.py` produit le HTML (fractions et nombres mixtes en vrai
balisage) et `sheets/pdf.py` le PDF.

### Architecture
```
app/          interface Streamlit (views/), composant canvas JavaScript (components/ink_canvas)
core/         base SQLite, comptes, progression, service (règles métier)
subjects/math curriculum, générateurs, feuilles, vérificateur de réponses
ocr/          reconnaissance d'écriture, correction guidée, entraînement, mesure
data/         app.db (base), glyphs.jsonl (chiffres de l'élève), cache/, screens/
tests/        76 tests pytest
```
Le cœur (`core/`) est séparé de la matière (`subjects/math`) pour pouvoir ajouter plus tard une application de français.

## 2. Comment lancer l'application

Prérequis : Python 3.11 et l'environnement virtuel `.venv` du projet (dépendances dans `requirements.txt` : streamlit, sympy, scikit-learn,
scipy, numpy, pillow, joblib, pyyaml, pytest).

```powershell
.venv\Scripts\python.exe -m streamlit run app/main.py --server.port 8512
```

Puis ouvrir `http://localhost:8512`. Dans l'application de bureau Claude, la configuration `.claude/launch.json` (nom `math-app`)
lance la même commande.

- **Redémarrer après un changement dans `core/` ou `ocr/`** : Streamlit garde ces modules en mémoire.
- **Variables d'environnement** : `MATH_APP_DB` (chemin de la base, défaut `data/app.db`) ; `MATH_AUTO_GRADE=1` (correction automatique ;
  désactivée par défaut, voir section 3).
- **Tablette** : pour y accéder depuis le réseau local, ajouter `--server.address 0.0.0.0` et ouvrir `http://<adresse du PC>:8512`.
  Je n'ai pas testé cette configuration ni l'hébergement à distance (Docker, HTTPS) : le plan initial les prévoyait pour plus tard.
- **Tests** : `.venv\Scripts\python.exe -m pytest -q` (environ 90 secondes).
- **Données à sauvegarder** : `data/app.db` et `data/glyphs.jsonl`. Le modèle `ocr/models/digits.joblib` et le dossier `data/cache/`
  ne sont pas dans git ; ils se reconstruisent (section 5).

## 3. Comment faire les corrections

### Par défaut : correction manuelle assistée
La correction automatique est volontairement éteinte tant que la lecture n'est pas assez fiable. Dans **Validation** :
1. Choisir l'étude à vérifier (la case « seulement les études en attente » est cochée par défaut).
2. Sur la feuille, les bonnes réponses sont dans la marge de droite, pour ne pas se mêler à l'écriture de l'élève.
3. Cliquer sur le numéro d'un exercice : une fois = faux (×), deux fois = juste mais pas assez réduit (△), trois fois = juste.
4. Valider : la note et les reprises sont créées.

### Aide de l'OCR pendant la validation
L'encadré de réponse prend une couleur selon la comparaison entre ce que l'OCR lit et la bonne réponse, et le texte lu s'affiche
(« lu : 3/4 ») :
- **vert** : l'écriture correspond très probablement à la bonne réponse ;
- **jaune** : incertain ou presque juste, à regarder ;
- **rouge** : l'écriture lue diffère de la bonne réponse.
Ces couleurs ne modifient jamais la note : c'est l'admin qui décide.

### Corriger une étude déjà notée
Rouvrir l'étude dans Validation, changer les marques et valider : la note et les reprises de l'élève sont recalculées. Si une
feuille sans erreur reçoit des erreurs, l'élève devra refaire ces numéros.

### Correction automatique (optionnelle)
Avec `MATH_AUTO_GRADE=1`, l'OCR pré-coche les × et △ et marque en orange pointillé les numéros incertains à vérifier. Je ne
recommande pas de l'activer avant d'avoir mesuré la lecture sur l'écriture réelle (section 5, objectif ≥ 95 %).

### Reprise de l'élève
Le lendemain, la page Étude affiche d'abord les numéros marqués × ou △ (« Correction de E9 : refais les numéros… »). Chaque reprise
est corrigée de la même façon jusqu'à ce qu'il n'y ait plus d'erreur.

## 4. La reconnaissance OCR en détail

### 4.1 Principe
L'application n'analyse pas une image : elle reçoit les **traits du stylet**, point par point. Cela rend la lecture beaucoup plus
fiable qu'un OCR sur photo, car on sait quel trait a été tracé et dans quel ordre. Le calcul est entièrement local (aucun service
externe, rien ne sort du PC).

Chaîne complète pour un exercice :
```
traits du stylet → tri par exercice → segmentation géométrique → classifieur de chiffres
→ texte lu (« 2 3/4 ») → comparaison à la bonne réponse → verdict (juste / faux / incertain)
```

### 4.2 Tri des traits par exercice (`ocr/grading.py`)
Le composant canvas enregistre la position de chaque encadré de réponse. Seule l'encre dont le **centre** tombe dans l'encadré (marge de
8 px) compte : la démarche écrite ailleurs est ignorée. Pour les anciennes feuilles sans encadrés, on retombe sur la zone entière de
l'exercice. La réponse est ce qui suit le **dernier « = »** écrit par l'élève.

### 4.3 Segmentation (`ocr/segment.py`)
C'est de la géométrie, sans apprentissage. On estime d'abord la hauteur typique d'un caractère H, puis on repère :
- **la barre de fraction horizontale** : trait plat, avec du contenu au-dessus et en dessous et sans trait qui la traverse ;
- **la barre oblique « / »** : trait presque droit, incliné, au moins 0,8 H de haut, avec des traits de chaque côté, et qui n'est pas
  la hampe d'un 7. Un trait presque vertical n'est une barre que s'il dépasse nettement ses voisins, pour qu'un « 1 » ne soit pas pris
  pour une barre. La rectitude se mesure par l'écart maximal du trait à sa corde : un petit crochet de fin de trait ne le disqualifie pas ;
- **le « = »** : deux traits plats superposés ;
- **le signe moins** et **le point décimal** (petit trait bas) ;
- **les chiffres** : les traits qui se chevauchent horizontalement forment un groupe. Deux groupes voisins qui se touchent sont fusionnés
  quand la lecture fusionnée est sûre (un « 4 » ouvert = bras + hampe).

Ensuite on assemble : numérateur au-dessus de la barre, dénominateur au-dessous (ou autour de la barre oblique), un entier devant une
fraction forme un nombre mixte (« 2 1/9 », l'entier reste à part s'il est plus éloigné). Tout ce qui est ambigu fait baisser la
confiance.

### 4.4 Classifieur de chiffres (`ocr/glyphs.py`, `ocr/classifier.py`)
- **Entrée** : les traits d'un chiffre sont dessinés en image 28×28, cadrés dans une boîte de 20 px et centrés par centre de masse, comme
  les images MNIST.
- **Modèle** : réseau de neurones multicouche scikit-learn `MLPClassifier` de 2 couches cachées (256 et 128 neurones). Il retourne la
  **probabilité de chaque chiffre 0 à 9**, pas seulement le meilleur choix. Ces probabilités servent à la comparaison guidée.
- **Données d'entraînement** :
  1. MNIST (40 000 images, avec augmentation : décalage, rotation, épaisseur) ;
  2. chiffres manuscrits extraits de captures d'écran de feuilles Kumon et vérifiés à la main (poids ×6) ;
  3. chiffres isolés de **MathWriting** (Google, 2024, licence CC BY-NC-SA 4.0, usage personnel) : environ 300 chiffres réels et 26 barres
     obliques (poids ×20) ;
  4. **les chiffres de l'élève**, ajoutés après chaque validation (`data/glyphs.jsonl`, poids ×20).
- **Mesure** : 97,4 % sur MNIST et 97,4 % sur les chiffres réels des captures réservés à la mesure. Sur MathWriting, des scripteurs
  jamais vus, la précision passe de 79,9 % à 84,4 % grâce à l'ajout de ces données.
- Les tentatives dont l'identifiant est multiple de 5 ne servent **jamais** à l'entraînement : elles forment le jeu de mesure.

### 4.5 De la lecture au verdict
Le texte lu est comparé à la bonne réponse par `subjects/math/answer_checker.py` (fractions exactes, nombres mixtes, décimaux, avec
SymPy et `Fraction`) :
- identique à l'attendu : « juste » si la confiance est au moins 0,6, sinon « incertain » ;
- identique en valeur mais pas assez réduit : « non réduit » (△) ;
- différent : « faux » seulement si la confiance est au moins 0,85, sinon « incertain ».

### 4.6 Lecture guidée par la bonne réponse (`ocr/grading.py`)
Connaître la réponse attendue améliore la lecture. Deux mécanismes complémentaires :
1. **Vraisemblance de la bonne réponse** (`expected_fit`) : on cherche le meilleur découpage des traits en autant de chiffres que la
   réponse attendue (fusion de deux traits voisins, ou écartement d'un « 1 » parasite : barre oblique lue comme un chiffre) par
   programmation dynamique, puis on regarde si chaque chiffre attendu est plausible.
   - **vert** si chaque chiffre attendu a une probabilité d'au moins 30 % et d'au moins 60 % de celle du meilleur choix, et si la mise en
     forme (barre de fraction, moins, virgule) correspond ;
   - **jaune** s'il est seulement plausible (au moins 8 %) ou si la mise en forme diffère ;
   - sinon la lecture libre décide.
2. **Lecture proche** (`similar_to_expected`) : une lecture fausse qui ne diffère que de 1 ou 2 chiffres plausibles, ou qui a un « 1 » en
   trop, reste « incertaine » au lieu de « fausse ».

Une réponse fausse mais voisine (17 au lieu de 18) ne doit pas passer au vert : les seuils sont volontairement stricts. Ils ne sont pas
encore calibrés sur l'écriture de l'élève. Sur des feuilles synthétiques, aucune des réponses volontairement fausses n'est passée au vert.

### 4.7 Apprentissage continu
Quand une feuille est validée, les exercices jugés justes que l'OCR a lus exactement comme la bonne réponse sont enregistrés comme
**lectures confirmées**, et leurs chiffres rejoignent `data/glyphs.jsonl` pour le prochain entraînement. Les autres (faux, ou justes
mal lus) restent à contrôler dans **Contrôle OCR**.

### 4.8 Outils utilisés
| Outil | Rôle |
|---|---|
| Streamlit 1.67 | interface web, pages, composant canvas personnalisé |
| JavaScript (Pointer Events) | capture du stylet, rejet de paume, garde du bouton retour |
| scikit-learn (MLPClassifier) | classifieur de chiffres |
| NumPy, SciPy, Pillow | tracé des chiffres en 28×28, extraction depuis les captures |
| joblib | sauvegarde du modèle (`ocr/models/digits.joblib`) |
| SymPy et `fractions` | comparaison exacte des réponses |
| SQLite | utilisateurs, tentatives, traits, notes |
| MNIST et MathWriting | données d'entraînement de base |
| pytest et AppTest (Streamlit) | tests de la chaîne et des pages |

## 5. Comment améliorer l'OCR

### Le geste le plus utile : valider les lectures (Contrôle OCR)
Page admin **Contrôle OCR**, onglet « Feuilles réelles » :
1. Choisir une tentative. Chaque ligne montre l'écriture, ce que l'OCR a lu et une case « Lecture réelle ».
2. Regarder l'écriture : la colonne « Lecture réelle » doit contenir ce qui est écrit. La corriger si elle diffère, puis cocher ✓.
   Corriger le texte suffit pour l'enregistrer. Rien ne change dans la note ni dans les corrections de l'élève.
3. Cliquer sur **Enregistrer les lectures** : les chiffres sont appris au prochain entraînement.
4. Pour gagner du temps : le bouton « Confirmer les lectures justes » valide d'un coup celles que l'OCR a lues comme la bonne réponse sur
   les exercices justes, et la case « Cacher les lectures déjà validées » ne laisse voir que celles à contrôler. Concentrez-vous sur les
   exercices faux et sur les justes mal lus : ce sont eux qui apprennent le plus au modèle.

### Ré-entraîner le modèle
```powershell
.venv\Scripts\python.exe -m ocr.train
```
Il combine MNIST, les captures, MathWriting et les chiffres validés. Le script télécharge MNIST une fois dans `data/cache/mnist.npz`.
À relancer après quelques semaines d'utilisation, puis **redémarrer le serveur**. L'ancien modèle n'est pas conservé automatiquement :
copiez `ocr/models/digits.joblib` avant si vous voulez pouvoir revenir en arrière.

### Mesurer
```powershell
.venv\Scripts\python.exe -m ocr.evaluate            # jeu de mesure (tentatives validées, id multiple de 5)
.venv\Scripts\python.exe -m ocr.evaluate --show 20  # liste des 20 premiers désaccords
```
Indicateurs : lecture exacte (objectif ≥ 95 %), fausses acceptations (objectif 0), fausses erreurs, part d'automatisation. La page
**Contrôle OCR → Mesure globale** les affiche aussi, et l'onglet « Auto-test synthétique » vérifie la chaîne avec une police de traits.
Tant que la lecture exacte n'atteint pas 95 % sur votre écriture, gardez la correction manuelle.

### Autres leviers
- **MathWriting complet** : `python -m ocr.mathwriting extract <dossier mathwriting-2024>` (le dossier `symbols/` suffit). L'option
  `--expressions` lit aussi les expressions mais est très lente pour très peu d'exemples.
- **Captures d'écran** : `python -m ocr.screens extract`, puis relecture sur planches (`ocr/review_sheets.py`, étiquettes dans
  `ocr/screen_labels.py`).
- **Plus de modèle ne règle pas tout** : les erreurs restantes viennent surtout de la segmentation (chiffres collés, trait coupé) et de
  l'écriture propre à l'élève. Les validations régulières sont plus efficaces qu'un modèle plus gros.
- **Pistes si 95 % n'est pas atteint** : un réseau convolutif à la place du MLP, ou une lecture de la séquence entière (HME) entraînée
  sur MathWriting. C'est plus lourd, à envisager seulement si les validations ne suffisent pas.

## 6. Limites connues
- La précision de lecture dépend de l'écriture de l'élève ; elle n'est pas encore mesurée sur un volume suffisant de feuilles validées.
- Seuls les chiffres, les fractions (barre horizontale ou oblique), les nombres mixtes, le signe moins et les décimaux sont lus. Les
  expressions algébriques des niveaux avancés (G à J) ne sont pas reconnues : la validation y reste entièrement manuelle.
- Dans le Journal, un clic sur une feuille recharge la page.
- Le comportement du garde-fou « retour » de la tablette, les couleurs des encadrés et l'affichage des flammes n'ont été vérifiés que
  par tests automatiques et sur PC, pas sur la tablette elle-même.
- Pas d'hébergement à distance configuré ; les mots de passe sont protégés mais le trafic n'est pas chiffré hors HTTPS.

## 7. Module de français (phases 0 et 1)
- **Matières** : maths et français dans la même application. L'admin assigne les matières à chaque élève, avec niveau et
  feuille par matière (Administration). L'élève choisit sa matière sur l'accueil. La série de jours est commune.
  Les maths restent dans `users` ; les autres matières sont dans la table `progress` (colonne `attempts.subject`).
  Le registre `subjects/__init__.py` décrit chaque matière (niveaux, feuilles par niveau, construction et rendu).
- **Progression** : 7 niveaux (P5, P6, S1 à S5), 10 blocs de 10 feuilles = 100 feuilles par niveau
  (`subjects/french/curriculum/curriculum.yaml`). La position dans le bloc fixe l'approche : 1, 2, 4, 7 conjugaison ;
  3, 6 grammaire ; 5 homophones ; 8 dictée à trous ; 9 révision ; 10 dictée.
- **Livré** : le moteur de conjugaison (7 temps, 6 personnes, accords avec être) et toutes les approches :
  conjugaison, grammaire (accords du groupe nominal, du verbe, de l'attribut, du participe passé, mode et concordance,
  nombres en lettres, noms composés), homophones (24 groupes, 340 phrases), infinitif ou participe passé (é / er / ez),
  dictées à trous et dictées de 4 ou 5 phrases (70 textes originaux, un par bloc).
- **OCR des lettres (écriture script, phase 2)** : voir la section 8.
- **Dictées** : le texte n'est jamais affiché ; la voix du navigateur le lit (voix fr-CA si disponible) avec les boutons
  🔊 Texte, ◀ ▶ ▶▶ (phrase par phrase) et 🐢 Lent, dans la barre d'outils. Un encadré par phrase ; la correction se fait
  au crayon rouge de l'admin (pas de lecture OCR des phrases entières).
- **Fichiers audio préparés** (Clipchamp ou autre) : pas encore branchés ; seule la voix du navigateur est utilisée.
- **Crayon rouge** : en validation, l'admin souligne ou encercle les erreurs au stylet (outil « Crayon rouge » de la
  barre d'outils) ; un trait sur un exercice le marque ×. Les traits sont enregistrés (`attempts.marks_ink`) et visibles
  par l'élève en reprise et au journal.

## 8. OCR des lettres (français, écriture script)
Même principe que pour les chiffres, adapté aux mots : on **vérifie** la réponse manuscrite par rapport à la bonne réponse
connue plutôt que de la deviner.
1. **Segmentation** (`ocr/segment_text.py`) : les traits qui se chevauchent à l'horizontale forment une lettre. Dans une lettre,
   les petits traits au-dessus ou au-dessous sont des marques, classées par leur forme : point, accent aigu, grave,
   circonflexe, tréma (deux points), cédille. Un petit trait en haut, hors d'une lettre, est une apostrophe ; un grand écart
   est une espace.
2. **Classifieur de lettres** (`ocr/letters.py`) : 52 classes (a-z, A-Z), réseau MLP sur images 28×28. Données : lettres de
   MathWriting (~30 par lettre, écritures variées), lettres dessinées avec des polices du système et déformées, et les
   lettres de l'élève apprises après validation (`data/letters.jsonl`, poids ×20). Mesure sur des écritures jamais vues :
   environ 65 % de lettres exactes et 80 % sans tenir compte de la casse. C'est insuffisant pour lire seul : la précision
   viendra surtout de l'écriture de l'élève.
3. **Vérification guidée** (`ocr/grading_text.py`) : programmation dynamique qui aligne les groupes de traits sur les lettres
   attendues (fusion de deux traits, trait parasite écarté), puis compare la vraisemblance de la bonne réponse à celle de
   **variantes fautives** (accent oublié ou en trop, -ons / -ont, é / er / ez, s final, consonne doublée…). Vert si la bonne
   réponse l'emporte nettement, rouge si une variante fautive l'emporte, jaune sinon.
   Le rouge n'est affiché que si la mesure (`python -m ocr.evaluate_text`) a montré une fiabilité suffisante.
4. **Validation** : la page Validation colore l'encadré et affiche la lecture guidée, comme pour les maths. **Contrôle OCR**
   accepte maintenant les feuilles de français : corriger le texte lu et cocher ✓ apprend les lettres.
   Ré-entraîner : `python -m ocr.letters train`, puis redémarrer le serveur.
5. Correction automatique : non, tant que la mesure sur l'écriture réelle n'est pas faite.
