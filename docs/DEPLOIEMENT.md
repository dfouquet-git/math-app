# Déployer monKu sur Streamlit Community Cloud (avec Neon PostgreSQL)

Même montage que le projet *expenses* : l'application tourne sur Streamlit Community Cloud, les données vivent dans une
base PostgreSQL Neon (le disque de Cloud est effacé à chaque redémarrage, donc SQLite n'y est pas utilisable).

Fonctionnement du choix de base (`core/db.py`) :

| Situation | Base utilisée |
|---|---|
| variable `MATH_APP_DB` définie (tests, essais) | SQLite à ce chemin |
| `DATABASE_URL` = `postgresql://…` (variable d'environnement ou secret Streamlit) | PostgreSQL (Neon) |
| rien | SQLite locale `data/app.db` (usage actuel sur ton PC) |

Les glyphes appris (écriture de l'élève) sont aussi copiés dans la table `blobs` de la base, pour survivre aux
redémarrages de Cloud.

---

## A. Créer la base Neon (≈ 10 min)

1. Va sur <https://neon.tech> → **Sign up** (email, Google ou GitHub). Vérifie ton email si demandé.
2. **Active la double authentification** (Account settings → Security) : cette base contiendra l'écriture de l'élève.
3. **New Project** : nom `monku-prod`, région la plus proche (Montréal n'existe pas : prends `AWS US East (N. Virginia)`), version de Postgres par défaut.
4. Une fois le projet créé, ouvre **Connect** (ou *Connection Details*) :
   - Branch `main`, Database `neondb`, Role par défaut.
   - **Coche « Connection pooling »** (l'adresse contient alors `-pooler`).
   - Copie la chaîne **psql / URI** complète : `postgresql://…@ep-xxxx-pooler.….neon.tech/neondb?sslmode=require`.
5. Garde cette chaîne secrète (c'est ton mot de passe de base). Ne la mets jamais dans un fichier du dépôt.

## B. Essayer la base Neon depuis ton PC et y migrer tes données

Fais une sauvegarde de sécurité d'abord : `python -m core.backup` (voir section E).

Dans PowerShell (les chemins sont complets : ça marche depuis n'importe quel dossier) :

```powershell
& $env:MONKU_DIR\.venv\Scripts\pip.exe install -r requirements.txt
$env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
Remove-Item Env:MATH_APP_DB -ErrorAction SilentlyContinue
& $env:MONKU_DIR\.venv\Scripts\python.exe -m core.backup migrate data\app.db
```

La commande crée les tables dans Neon, copie tous les comptes, feuilles, écritures et glyphes appris, puis affiche un
tableau **source / cible** par table. Chaque ligne doit être identique, sinon la commande s'arrête avec une erreur et
tu ne passes pas à l'étape suivante. Ta base locale `data\app.db` n'est pas modifiée.

Si tu relances la migration, ajoute `--force` : cela vide d'abord la base Neon.

Essai local sur Neon :

```powershell
& $env:MONKU_DIR\.venv\Scripts\streamlit.exe run app\main.py
```

Connecte-toi avec tes comptes habituels et vérifie le journal, la progression et le Contrôle OCR. Quand tu as fini
l'essai, ferme la fenêtre PowerShell (ou `Remove-Item Env:DATABASE_URL`) pour retourner à la base locale.

## C. Préparer le dépôt GitHub

1. Passe le dépôt en **privé** : GitHub → dépôt `math-app` → Settings → General → *Danger Zone* → **Change visibility → Make private**.
   (Il contient les modèles OCR entraînés sur l'écriture de l'élève.)
2. Les modèles `ocr/models/*.joblib` (7,6 Mo) ne sont plus ignorés par git : ils doivent être dans le dépôt pour que
   Cloud les trouve. Vérifie qu'ils sont bien commités et poussés (`git ls-files ocr/models`).
3. `data/` reste hors du dépôt (base, glyphes, caches). Ne l'ajoute pas.

## D. Déployer sur Streamlit Community Cloud

1. Va sur <https://share.streamlit.io> et connecte-toi (ton compte existant). Autorise l'accès à tes dépôts **privés**
   si on te le demande (GitHub → *Authorize Streamlit*).
2. **Create app** → *Deploy a public app from GitHub* (le dépôt reste privé, l'accès à l'app se règle ensuite) :
   - Repository : `dfouquet-git/math-app`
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
   l'accès aux adresses courriel autorisées. monKu a de toute façon ses propres comptes (administrateur et élève).
7. Change les mots de passe admin et élève après la mise en ligne (page Administration).

Mises à jour : un `git push` sur `main` redéploie automatiquement ; la base Neon n'est jamais touchée par un déploiement
(les migrations de colonnes se font au démarrage). Fais une sauvegarde avant les changements importants.

Limites de Cloud à connaître : l'app se met en veille après quelques jours sans visite (elle se réveille en ~1 min ;
les données sont intactes dans Neon) ; la RAM est limitée (~2,7 Go), ce qui suffit pour l'OCR ; la voix de la dictée
est celle du navigateur de l'appareil.

## E. Sauvegardes

Trois niveaux, comme pour *expenses* :

1. **Neon** garde un historique de restauration (7 jours en offre gratuite) : Console Neon → *Branches* / *Restore*.
2. **Sauvegarde manuelle depuis l'app** : page Administration → *Sauvegarde de la base* → *Préparer une sauvegarde* →
   *Télécharger*. Fichier `monku_….json.gz`.
3. **Sauvegarde depuis ton PC vers OneDrive** (`OneDrive\Backup - Database`, ou `MONKU_BACKUP_DIR`) :

   ```powershell
   $env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
   & $env:MONKU_DIR\.venv\Scripts\python.exe -m core.backup
   ```

   Elle écrit un `.json.gz` portable (et un `.dump` PostgreSQL si `pg_dump` est installé), garde les 60 dernières.
   Avec SQLite (pas de `DATABASE_URL`), elle copie `app.db`.

   **Planification automatique (Windows)** : crée un fichier `$env:MONKU_DIR\sauvegarde.ps1`
   (non versionné) contenant :

   ```powershell
   $env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
   Set-Location $env:MONKU_DIR
   & $env:MONKU_DIR\.venv\Scripts\python.exe -m core.backup
   ```

   puis, dans PowerShell :

   ```powershell
   schtasks /Create /TN "monKu sauvegarde" /SC DAILY /ST 20:00 /TR "powershell -ExecutionPolicy Bypass -File $env:MONKU_DIR\sauvegarde.ps1"
   ```

   (Ajoute `sauvegarde.ps1` à `.gitignore` : il contient ton mot de passe de base.)

**Restaurer** (base vide, par exemple un nouveau projet Neon) :

```powershell
$env:DATABASE_URL = "postgresql://...nouvelle base..."
& $env:MONKU_DIR\.venv\Scripts\python.exe -m core.backup restore C:\chemin\monku_20261203_200000.json.gz
```

`restore` refuse d'écraser une base qui contient déjà des comptes ; `--force` la vide d'abord. Il accepte aussi un
fichier SQLite `.db`. **Teste une restauration au moins une fois** sur un projet Neon de test.

## F. Ré-entraîner l'OCR avec les validations faites sur Cloud

Les lectures validées en ligne sont dans Neon. Avant un entraînement, récupère-les sur ton PC :

```powershell
$env:DATABASE_URL = "postgresql://...ta chaîne Neon..."
& $env:MONKU_DIR\.venv\Scripts\python.exe -m core.blobs pull          # écrit data\glyphs.jsonl et data\letters.jsonl
Remove-Item Env:DATABASE_URL
& $env:MONKU_DIR\.venv\Scripts\python.exe -m ocr.train
& $env:MONKU_DIR\.venv\Scripts\python.exe -m ocr.letters train
git add ocr/models; git commit -m "OCR : modèles ré-entraînés"; git push        # Cloud redéploie avec les nouveaux modèles
```

## G. Tests sur PostgreSQL (facultatif)

`pip install pgserver` démarre un PostgreSQL jetable ; `TEST_DATABASE_URL` fait passer les tests de service et de vues
sur cette base au lieu de SQLite.
