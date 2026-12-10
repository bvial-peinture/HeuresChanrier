# Pointage chantier — Plâtrerie Peinture

Application web de collecte des heures pour salariés et sous-traitants, pensée pour
un téléphone (ouverture dans le navigateur, aucune appli à installer) et pour être
auto-hébergée sur un NAS (Synology, QNAP, etc.) via Docker.

## Fonctionnalités

- **Comptes utilisateurs** : première connexion = création du compte (nom, email,
  mot de passe), puis connexion automatique grâce au cookie de session persistant
  (30 jours) et pré-remplissage de l'email mémorisé par le navigateur.
- **Saisie du pointage** : date, chantier, heure de début / fin, note.
  Le chantier proposé par défaut est **le plus proche géographiquement** (bouton
  « Me géolocaliser ») et reste **modifiable** dans la liste.
- **Chantiers** : gérés par l'administrateur (code, nom, adresse, coordonnées GPS),
  activables/désactivables.
- **Base de données sur le NAS** : SQLite dans `./data/platrerie.db`, un dossier
  directement sur le stockage du NAS (volume Docker monté).
- **Fin de mois** : fiche mensuelle filtrable par personne, **export CSV**
  (séparateur `;`, compatible Excel) et **fiche imprimable** à transmettre au
  comptable pour les fiches de paie.
- **Sous-traitants** : tableau du **nombre de jours par chantier** et heures totales.
- **Évolutif** : rubrique « Infos entreprise » publiable par l'administrateur
  (annonces, consignes de sécurité, nouveautés…).

## Compte administrateur par défaut

- Email : `admin@entreprise.fr`
- Mot de passe : `admin123`

**À changer dès la première connexion.** Pour créer un autre admin, modifier le rôle
directement dans la base ou via un script ; l'inscription publique ne crée que des
comptes « salarié » / « sous-traitant ».

## Installation sur le NAS (Docker)

1. Copier ce dossier sur le NAS (ex. `/volume1/docker/pointage`).
2. Dans le gestionnaire de conteneurs (Container Manager sur Synology) :
   créer un projet à partir du `docker-compose.yml`, ou en ligne de commande :
   ```bash
   docker compose up -d --build
   ```
3. Ouvrir `http://<IP-du-NAS>:8000` depuis les téléphones (même réseau local,
   ou via VPN/QuickConnect pour l'extérieur).
4. La base `data/platrerie.db` vit sur le NAS : sauvegardez ce dossier
   régulièrement (Hyper Backup, etc.).

## Installation sans Docker (Python 3.10+)

```bash
pip install -r requirements.txt
python app.py   # écoute sur http://0.0.0.0:5000
```

## Structure

```
app.py                  Application Flask (routes, API, exports)
templates/              Pages HTML (Jinja2)
static/                 CSS + JavaScript (géolocalisation, saisies)
data/                   Base SQLite + clé de session (persistante sur le NAS)
docker-compose.yml      Déploiement NAS
```

## Évolutions possibles

- Pauses déduites automatiquement, validation des heures par l'admin.
- Photos de chantier jointes aux saisies.
- Notifications push, paie directement reliée au CSV.
- Remplacer SQLite par PostgreSQL si le volume devient très important.
