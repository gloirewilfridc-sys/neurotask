# NeuroTask

CLI intelligent de gestion de tâches avec analyse IA intégrée.

## Description

NeuroTask est un gestionnaire de tâches en ligne de commande qui combine une interface terminal riche (TUI) avec une analyse intelligente via IA locale (Ollama). Il permet d'organiser, prioriser et analyser ses tâches directement depuis le terminal.

## Stack technique

- **CLI** : Typer
- **ORM** : SQLAlchemy + SQLite
- **UI terminal** : Rich + Textual
- **IA** : Ollama (kimi-k2.6:cloud) via API locale
- **Tests** : pytest + pytest-cov
- **Linter** : Ruff
- **Formatter** : Black

## Installation

```bash
# Cloner le dépôt
git clone <repo-url>
cd neurotask

# Activer l'environnement virtuel
source .venv/bin/activate

# Installer en mode développement
pip install -e ".[dev]"
```

## Utilisation

```bash
# Lancer l'application
neurotask

# Afficher l'aide
neurotask --help
```

## Développement

### Commandes utiles

```bash
# Lancer les tests
pytest

# Lancer les tests avec couverture
pytest --cov=neurotask

# Vérifier le linting
ruff check .

# Formater le code
black .
```

### Conventions

- Typage strict avec type hints sur toutes les fonctions publiques
- Docstrings obligatoires sur les fonctions publiques
- Commits conventionnels : `feat:`, `fix:`, `chore:`, `refactor:`, `test:`
- Longueur de ligne max : 88 caractères (Black)
- `snake_case` pour variables et fonctions
- `PascalCase` pour les classes

## Architecture

```
neurotask/
├── cli.py       # Interface CLI (Typer)
├── engine.py    # Moteur métier
├── database.py  # Couche d'accès aux données
├── models.py    # Modèles SQLAlchemy
├── ai.py        # Intégration IA (Ollama)
└── tui.py       # Interface terminal (Rich/Textual)
```

Flux de données : `cli -> engine -> database`

## Licence

MIT
