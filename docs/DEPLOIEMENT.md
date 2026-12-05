# Déployer monKu sur Streamlit Community Cloud (avec Neon PostgreSQL)

L'application tourne sur Streamlit Community Cloud, les données vivent dans une base PostgreSQL Neon (le disque de
Cloud est effacé à chaque redémarrage, donc SQLite n'y est pas utilisable).

Fonctionnement du choix de base (`core/db.py`) :

| Situation | Base utilisée |
|---|---|
| variable `MATH_APP_DB` définie (tests, essais) | SQLite à ce chemin |
| `DATABASE_URL` = `postgresql://…` (variable d'environnement ou secret Streamlit) | PostgreSQL (Neon) |
| rien | SQLite locale `data/app.db` (usage sur ton PC) |

Les glyphes appris (écriture de l'élève) sont aussi copiés dans la table `blobs` de la base, pour survivre aux
redémarrages de Cloud.

---

## 0. Paramètres de ton poste (une fois)

Les chemins propres à ton ordinateur ne sont jamais écrits dans le dépôt : ils vont dans `monku.local.env`, à la racine
du projet, un fichier **ignoré par git** (modèle : `monku.local.env.example`).

1. Ouvre PowerShell **dans le dossier du projet** (Explorateur → dossier `math-app` → clic droit → *Ouvrir dans le
   terminal*).
2. Lance :

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\env.ps1 -Install
   ```

   (`-ExecutionPolicy Bypass` autorise ce seul lancement : Windows bloque par défaut les scripts `.ps1`, et ce réglage
   n'est pas modifié.) Le script crée `monku.local.env` s'il n'existe pas, y met le dossier du projet (`MONKU_DIR`), et enregistre
   `MONKU_DIR` pour ton compte Windows.
3. Ouvre `monku.local.env` et complète au besoin `MONKU_BACKUP_DIR` (dossier des sauvegardes) et `MONKU_PORT`.
4. **Ferme et rouvre PowerShell.** Toutes les commandes de ce guide commencent ensuite par
   `Set-Location $env:MONKU_DIR` et marchent depuis n'importe quelle fenêtre PowerShell.

L'application et les scripts Python lisent aussi `monku.local.env` (sauvegardes, port du lanceur). Une variable
définie dans la session PowerShell l'emporte sur le fichier.

Lancement au quotidien : `scripts\lancer.cmd` (vérifications rapides, choix d'un port libre, ouverture du navigateur).
Pour un raccourci sur le Bureau, crée un raccourci vers ce fichier, avec l'icône `assets\favicon.ico`.

## A. Créer la base Neon (≈ 10 min)

1. Va sur <https://neon.tech> → **Sign up** (email, Google ou GitHub). Vérifie ton email si demandé.
2. **Active la double authentification** (Account settings → Security) : cette base contiendra l'écriture de l'élève.
3. **New Project** : nom `monku-prod`, région la plus proche (par exemple `AWS US East (N. Virginia)`), version de
   Postgres par défaut.
4. Une fois le projet créé, ouvre **Connect** (ou *Connection Details*) :
   - Branch `main`, Database `neondb`, Role par défaut.
   - **Coche « Connection pooling »** (l'adresse contient alors `-pooler`).
   - Copie la chaîne **psql / URI** complète : `postgresql://…@ep-xxxx-pooler.….neon.tech/neondb?sslmode=require`.
5. Garde cette chaîne secrète (c'est ton mot de passe de base). Ne la mets jamais dans un fichier du dépôt.

## B. Essayer la base Neon depuis ton PC et y migrer tes données

Fais une sauvegarde de sécurité d'abord (voir section E).

Dans PowerShell :

```powershell
Set-Location $env:MONKU_DIR
.\.venv\Scripts\pip.exe install -r requirements.txt
$env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
Remove-Item Env:MATH_APP_DB -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m core.backup migrate data\app.db
```

La commande crée les tables dans Neon, copie tous les comptes, feuilles, écritures et glyphes appris, puis affiche un
tableau **source / cible** par table. Chaque ligne doit être identique, sinon la commande s'arrête avec une erreur et
tu ne passes pas à l'étape suivante. Ta base locale `data\app.db` n'est pas modifiée.

Si tu relances la migration, ajoute `--force` : cela vide d'abord la base Neon.

Essai local sur Neon (dans la même fenêtre, qui a encore `DATABASE_URL`) :

```powershell
.\.venv\Scripts\streamlit.exe run app\main.py
```

Connecte-toi avec tes comptes habituels et vérifie le journal, la progression et le Contrôle OCR. Quand tu as fini
l'essai, ferme la fenêtre PowerShell (ou `Remove-Item Env:DATABASE_URL`) pour retourner à la base locale.

## C. Préparer le dépôt GitHub

1. Le dépôt est **public** (Streamlit Community Cloud n'accepte qu'une app privée par espace de travail). Il ne doit
   contenir aucune donnée d'élève ni aucun chemin de ton poste : `data/`, `monku.local.env`, `.streamlit/secrets.toml`,
   `sauvegarde.ps1` et `.claude/launch.json` sont ignorés par git.
2. Les modèles `ocr/models/*.joblib` doivent être dans le dépôt pour que Cloud les trouve. Vérifie qu'ils sont bien
   commités et poussés (`git ls-files ocr/models`).
3. `data/` reste hors du dépôt (base, glyphes, caches). Ne l'ajoute pas.

## D. Déployer sur Streamlit Community Cloud

1. Va sur <https://share.streamlit.io> et connecte-toi. Autorise l'accès à tes dépôts GitHub si on te le demande
   (GitHub → *Authorize Streamlit*).
2. **Create app** → *Deploy a public app from GitHub* :
   - Repository : `<ton-compte-github>/math-app`
   - Branch : `main`
   - Main file path : `app/main.py`
   - App URL : choisis un nom difficile à deviner.
3. **Advanced settings** :
   - Python version : **3.11** ou 3.12.
   - **Secrets** : colle

     ```toml
     DATABASE_URL = "postgresql://...ta chaîne Neon..."
     ```
4. **Deploy**. Le premier démarrage installe les dépendances (quelques minutes, scikit-learn et scipy sont lourds).
5. Teste : connexion admin, connexion élève, une feuille de maths, une feuille de français, une validation, le bouton
   « Préparer une sauvegarde » de la page Administration.
6. Accès à l'app : dans le menu de l'app (⋮ → *Settings* → *Sharing*), choisis *Only specific people* si tu veux limiter
   l'accès aux adresses courriel autorisées. monKu a de toute façon ses propres comptes (administrateur et élève), et
   bloque un compte 15 minutes après 5 mots de passe erronés.
7. Change les mots de passe admin et élève après la mise en ligne (page Administration).

Mises à jour : un `git push` sur `main` redéploie automatiquement ; la base Neon n'est jamais touchée par un déploiement
(les migrations de colonnes se font au démarrage). Fais une sauvegarde avant les changements importants.

Limites de Cloud à connaître : l'app se met en veille après quelques jours sans visite (elle se réveille en ~1 min ;
les données sont intactes dans Neon) ; la RAM est limitée (~2,7 Go), ce qui suffit pour l'OCR ; la voix de la dictée
est celle du navigateur de l'appareil.

## E. Sauvegardes

Trois niveaux :

1. **Neon** garde un historique de restauration (7 jours en offre gratuite) : Console Neon → *Branches* / *Restore*.
2. **Sauvegarde manuelle depuis l'app** : page Administration → *Sauvegarde de la base* → *Préparer une sauvegarde* →
   *Télécharger*. Fichier `monku_….json.gz`.
3. **Sauvegarde depuis ton PC** vers `MONKU_BACKUP_DIR` (de `monku.local.env` ; à défaut `OneDrive\Backup - Database`
   s'il existe, sinon `backups\` dans le projet) :

   ```powershell
   Set-Location $env:MONKU_DIR
   $env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
   .\.venv\Scripts\python.exe -m core.backup
   ```

   Elle écrit un `.json.gz` portable (et un `.dump` PostgreSQL si `pg_dump` est installé), garde les 60 dernières.
   Avec SQLite (pas de `DATABASE_URL`), elle copie `app.db`.

   **Planification automatique (Windows)** : crée un fichier `sauvegarde.ps1` à la racine du projet (ignoré par git :
   il contient ton mot de passe de base) :

   ```powershell
   $env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
   Set-Location $PSScriptRoot
   .\.venv\Scripts\python.exe -m core.backup
   ```

   puis, dans PowerShell (le chemin est complété par `MONKU_DIR` au moment de la création de la tâche) :

   ```powershell
   schtasks /Create /TN "monKu sauvegarde" /SC DAILY /ST 20:00 /TR "powershell -ExecutionPolicy Bypass -File `"$env:MONKU_DIR\sauvegarde.ps1`""
   ```

**Restaurer** (base vide, par exemple un nouveau projet Neon) :

```powershell
Set-Location $env:MONKU_DIR
$env:DATABASE_URL = "postgresql://...nouvelle base..."
.\.venv\Scripts\python.exe -m core.backup restore <chemin de la sauvegarde>\monku_20261203_200000.json.gz
```

`restore` refuse d'écraser une base qui contient déjà des comptes ; `--force` la vide d'abord. Il accepte aussi un
fichier SQLite `.db`. **Teste une restauration au moins une fois** sur un projet Neon de test.

## F. Ré-entraîner l'OCR avec les validations faites sur Cloud

Les lectures validées en ligne sont dans Neon. Avant un entraînement, récupère-les sur ton PC :

```powershell
Set-Location $env:MONKU_DIR
$env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
.\.venv\Scripts\python.exe -m core.blobs pull          # écrit data\glyphs.jsonl et data\letters.jsonl
Remove-Item Env:DATABASE_URL
.\.venv\Scripts\python.exe -m ocr.train
.\.venv\Scripts\python.exe -m ocr.letters train
git add ocr/models; git commit -m "OCR : modèles ré-entraînés"; git push        # Cloud redéploie avec les nouveaux modèles
```

## G. Tests sur PostgreSQL (facultatif)

`pip install pgserver` démarre un PostgreSQL jetable ; `TEST_DATABASE_URL` fait passer les tests de service et de vues
sur cette base au lieu de SQLite.
