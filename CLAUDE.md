# NeuroTask — Contexte projet pour Claude Code

## Description
CLI intelligent de gestion de tâches avec analyse IA intégrée.
Développé en Python 3.12, WSL Ubuntu 26.04.

## Stack technique
- **CLI** : Typer
- **ORM** : SQLAlchemy + SQLite
- **UI terminal** : Rich + Textual
- **IA** : Ollama (kimi-k2.6:cloud) via API locale
- **Tests** : pytest + pytest-cov
- **Linter** : Ruff
- **Formatter** : Black

## Structure du projet
neurotask/
├── neurotask/
│   ├── __init__.py
│   ├── cli.py
│   ├── database.py
│   ├── models.py
│   ├── engine.py
│   ├── ai.py
│   └── tui.py
├── tests/
│   ├── __init__.py
│   ├── test_models.py
│   └── test_engine.py
├── pyproject.toml
├── CLAUDE.md
└── README.md

## Conventions de code
- Typage strict : toujours utiliser les type hints
- Docstrings sur toutes les fonctions publiques
- Commits conventionnels : feat:, fix:, chore:, refactor:, test:
- Longueur de ligne max : 88 caractères (Black)
- snake_case pour variables et fonctions
- PascalCase pour les classes

## Environnement
- Python 3.12.9 via pyenv
- Venv : source .venv/bin/activate
- Ne jamais installer de packages globalement

## Commandes utiles
- source .venv/bin/activate
- pip install -e ".[dev]"
- pytest
- pytest --cov=neurotask
- ruff check .
- black .

## Règles pour Claude Code
1. Toujours vérifier que le venv est activé avant d'installer
2. Ne jamais modifier les fichiers dans .venv/
3. Chaque fonctionnalité doit avoir ses tests
4. Respecter l'architecture : cli -> engine -> database
5. Les erreurs gérées avec des exceptions custom
