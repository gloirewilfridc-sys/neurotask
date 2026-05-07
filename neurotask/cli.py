"""Interface en ligne de commande pour NeuroTask."""

from __future__ import annotations

import datetime
import functools
import uuid
from typing import TYPE_CHECKING

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from neurotask import AIServiceUnavailableError, NeuroTaskError
from neurotask.ai import AIEngine
from neurotask.database import get_session, init_db
from neurotask.engine import TaskEngine
from neurotask.models import Priority, Project, Status, Task
from neurotask.tui import run_tui

if TYPE_CHECKING:
    from collections.abc import Sequence

console = Console()
app = typer.Typer(
    help="NeuroTask — CLI intelligent de gestion de tâches",
    no_args_is_help=True,
)

project_app = typer.Typer(help="Gestion des projets")
task_app = typer.Typer(help="Gestion des tâches")
ai_app = typer.Typer(help="Analyses IA via Ollama")

app.add_typer(project_app, name="project")
app.add_typer(task_app, name="task")
app.add_typer(ai_app, name="ai")


def _handle_errors(func):
    """Capture les exceptions NeuroTask et les affiche en rouge."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except typer.Exit:
            raise
        except NeuroTaskError as exc:
            console.print(f"[bold red]Erreur :[/] {exc}")
            raise typer.Exit(code=1) from exc
        except Exception as exc:
            console.print(f"[bold red]Erreur inattendue :[/] {exc}")
            raise typer.Exit(code=1) from exc

    return wrapper


def _parse_due(value: str | None) -> datetime.datetime | None:
    """Parse une chaîne ISO en datetime aware UTC."""
    if value is None:
        return None
    dt = datetime.datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def _priority_style(priority: Priority) -> str:
    """Retourne le style Rich associé à une priorité."""
    mapping = {
        Priority.LOW: "dim",
        Priority.MEDIUM: "blue",
        Priority.HIGH: "orange3",
        Priority.CRITICAL: "bold red",
    }
    return mapping.get(priority, "white")


def _status_style(status: Status) -> str:
    """Retourne le style Rich associé à un statut."""
    mapping = {
        Status.TODO: "grey50",
        Status.IN_PROGRESS: "yellow",
        Status.DONE: "green",
    }
    return mapping.get(status, "white")


# ---------------------------------------------------------------------------
# neurotask init
# ---------------------------------------------------------------------------

@app.command()
@_handle_errors
def init() -> None:
    """Initialise la base de données NeuroTask."""
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
        console=console,
    ) as progress:
        progress.add_task(description="Initialisation...", total=None)
        init_db()

    console.print(
        Panel(
            "[bold green]Base de données initialisée[/]",
            title="neurotask init",
            border_style="green",
        ),
    )


# ---------------------------------------------------------------------------
# neurotask project create NAME
# ---------------------------------------------------------------------------

@project_app.command("create")
@_handle_errors
def project_create(
    name: str = typer.Argument(..., help="Nom du projet"),
    description: str | None = typer.Option(
        None,
        "--description",
        "-d",
        help="Description du projet",
    ),
    color: str | None = typer.Option(
        None,
        "--color",
        "-c",
        help="Couleur hexadécimale (ex: #FF5733)",
    ),
) -> None:
    """Crée un nouveau projet."""
    with get_session() as session:
        project = Project(name=name, description=description, color=color)
        session.add(project)
        session.flush()
        session.refresh(project)

    console.print(
        Panel(
            f"[bold]Projet créé[/]\n"
            f"Name : {project.name}\n"
            f"ID   : [cyan]{project.id}[/]",
            title="project create",
            border_style="green",
        ),
    )


# ---------------------------------------------------------------------------
# neurotask task add TITLE
# ---------------------------------------------------------------------------

@task_app.command("add")
@_handle_errors
def task_add(
    title: str = typer.Argument(..., help="Titre de la tâche"),
    description: str | None = typer.Option(
        None,
        "--description",
        help="Description optionnelle",
    ),
    project: uuid.UUID | None = typer.Option(
        None,
        "--project",
        "-p",
        help="ID du projet parent",
    ),
    priority: Priority = typer.Option(
        Priority.MEDIUM,
        "--priority",
        help="Niveau de priorité",
    ),
    due: str | None = typer.Option(
        None,
        "--due",
        help="Date d'échéance (ISO, ex: 2026-05-10T14:00)",
    ),
    tags: list[str] | None = typer.Option(
        None,
        "--tag",
        help="Tag à associer (répétable)",
    ),
) -> None:
    """Ajoute une nouvelle tâche."""
    engine = TaskEngine()
    due_date = _parse_due(due)
    task = engine.create_task(
        title=title,
        description=description,
        project_id=project,
        priority=priority,
        due_date=due_date,
        tags=tags or None,
    )

    tags_str = ", ".join(t.name for t in task.tags) if task.tags else "—"
    console.print(
        Panel(
            f"[bold]Tâche créée[/]\n"
            f"Title : {task.title}\n"
            f"ID    : [cyan]{task.id}[/]\n"
            f"Priority : [{_priority_style(task.priority)}]"
            f"{task.priority.value}[/]\n"
            f"Tags  : {tags_str}",
            title="task add",
            border_style="green",
        ),
    )


# ---------------------------------------------------------------------------
# neurotask task list
# ---------------------------------------------------------------------------

@task_app.command("list")
@_handle_errors
def task_list(
    project: uuid.UUID | None = typer.Option(
        None,
        "--project",
        "-p",
        help="Filtrer par ID de projet",
    ),
    status: Status | None = typer.Option(
        None,
        "--status",
        "-s",
        help="Filtrer par statut",
    ),
    priority: Priority | None = typer.Option(
        None,
        "--priority",
        help="Filtrer par priorité",
    ),
) -> None:
    """Liste les tâches avec filtres optionnels."""
    engine = TaskEngine()
    tasks = engine.list_tasks(
        project_id=project,
        status=status,
        priority=priority,
    )

    if not tasks:
        console.print("[dim]Aucune tâche trouvée.[/]")
        return

    table = Table(
        title="Tâches",
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Title", min_width=20)
    table.add_column("Status", justify="center")
    table.add_column("Priority", justify="center")
    table.add_column("Project", style="dim")
    table.add_column("Due", style="dim")
    table.add_column("Tags")

    for task in tasks:
        proj_name = task.project.name if task.project else "—"
        due_str = (
            task.due_date.strftime("%Y-%m-%d")
            if task.due_date
            else "—"
        )
        tags_str = ", ".join(t.name for t in task.tags) if task.tags else "—"
        table.add_row(
            str(task.id)[:8] + "…",
            task.title,
            f"[{_status_style(task.status)}]{task.status.value}[/]",
            f"[{_priority_style(task.priority)}]{task.priority.value}[/]",
            proj_name,
            due_str,
            tags_str,
        )

    console.print(table)


# ---------------------------------------------------------------------------
# neurotask task done ID
# ---------------------------------------------------------------------------

@task_app.command("done")
@_handle_errors
def task_done(
    task_id: uuid.UUID = typer.Argument(..., help="ID de la tâche"),
) -> None:
    """Marque une tâche comme terminée."""
    engine = TaskEngine()
    task = engine.complete_task(task_id)
    console.print(
        f"[green]Tâche terminée[/] : [bold]{task.title}[/] "
        f"([cyan]{task.id}[/])",
    )


# ---------------------------------------------------------------------------
# neurotask task delete ID
# ---------------------------------------------------------------------------

@task_app.command("delete")
@_handle_errors
def task_delete(
    task_id: uuid.UUID = typer.Argument(..., help="ID de la tâche"),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Supprimer sans confirmation",
    ),
) -> None:
    """Supprime une tâche."""
    if not force:
        confirm = typer.confirm(
            f"Confirmer la suppression de la tâche {task_id} ?",
        )
        if not confirm:
            console.print("[yellow]Suppression annulée.[/]")
            raise typer.Exit()

    engine = TaskEngine()
    engine.delete_task(task_id)
    console.print(f"[green]Tâche supprimée[/] ([cyan]{task_id}[/])")


# ---------------------------------------------------------------------------
# neurotask analyze [PROJECT]
# ---------------------------------------------------------------------------

@app.command()
@_handle_errors
def analyze(
    project: uuid.UUID | None = typer.Option(
        None,
        "--project",
        "-p",
        help="Restreindre l'analyse à un projet",
    ),
) -> None:
    """Affiche l'ordre d'exécution optimal des tâches."""
    engine = TaskEngine()
    tasks = engine.get_optimal_order(project_id=project)

    if not tasks:
        console.print("[dim]Aucune tâche à analyser.[/]")
        return

    # Panel explicatif
    console.print(
        Panel(
            "[bold]Ordre optimal d'exécution[/]\n\n"
            "Les tâches sont ordonnées par tri topologique. "
            "En cas d'égalité, la priorité décroissante, "
            "la complexité croissante et la date d'échéance "
            "départagent l'ordre.",
            title="analyze",
            border_style="blue",
        ),
    )

    table = Table(
        title="Ordre optimal",
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("#", justify="right", style="dim")
    table.add_column("Tâche", min_width=25)
    table.add_column("Priority", justify="center")
    table.add_column("Complexity", justify="center")
    table.add_column("Prérequis", style="dim")

    for idx, task in enumerate(tasks, start=1):
        prereqs = (
            ", ".join(p.title for p in task.depends_on)
            if task.depends_on
            else "—"
        )
        table.add_row(
            str(idx),
            task.title,
            f"[{_priority_style(task.priority)}]"
            f"{task.priority.value}[/]",
            str(task.complexity),
            prereqs,
        )

    console.print(table)


# ---------------------------------------------------------------------------
# neurotask ai analyze
# ---------------------------------------------------------------------------

@ai_app.command("analyze")
@_handle_errors
def ai_analyze(
    project: uuid.UUID | None = typer.Option(
        None,
        "--project",
        "-p",
        help="Restreindre l'analyse à un projet",
    ),
) -> None:
    """Analyse les tâches avec IA et affiche insights + ordre recommandé."""
    engine = TaskEngine()
    tasks = engine.list_tasks(project_id=project)

    if not tasks:
        console.print("[dim]Aucune tâche à analyser.[/]")
        return

    ai = AIEngine()
    try:
        analysis = ai.analyze_tasks(tasks)
    except AIServiceUnavailableError as exc:
        console.print(f"[bold red]{exc}[/]")
        console.print(
            "[yellow]Vérifiez qu'Ollama est démarré et que le modèle "
            f"'{ai.model}' est disponible.[/]"
        )
        raise typer.Exit(code=1) from exc

    # Insights par tâche
    for insight in analysis.insights:
        task = next((t for t in tasks if t.id == insight.task_id), None)
        if task is None:
            continue
        deps = (
            ", ".join(str(d)[:8] + "…" for d in insight.implicit_dependencies)
            if insight.implicit_dependencies
            else "—"
        )
        console.print(
            Panel(
                f"[bold]{task.title}[/]\n"
                f"Complexité estimée : "
                f"[{_priority_style(Priority.CRITICAL) if insight.real_complexity >= 8 else _priority_style(Priority.HIGH) if insight.real_complexity >= 5 else _priority_style(Priority.LOW)}]"
                f"{insight.real_complexity}/10[/]\n"
                f"Justification : {insight.justification}\n"
                f"Dépendances implicites : {deps}\n"
                f"Ordre recommandé : {insight.recommended_order}",
                title=f"Insight  {str(task.id)[:8]}…",
                border_style="blue",
            ),
        )

    # Ordre global
    if analysis.overall_order:
        table = Table(
            title="Ordre recommandé par l'IA",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("#", justify="right", style="dim")
        table.add_column("Tâche", min_width=25)
        for rank, tid in enumerate(analysis.overall_order, start=1):
            task = next((t for t in tasks if t.id == tid), None)
            title = task.title if task else "?"
            table.add_row(str(rank), title)
        console.print(table)

    # Résumé
    if analysis.summary:
        console.print(
            Panel(
                analysis.summary,
                title="Résumé IA",
                border_style="green",
            ),
        )


# ---------------------------------------------------------------------------
# neurotask tui
# ---------------------------------------------------------------------------

@app.command()
@_handle_errors
def tui() -> None:
    """Lance l'interface utilisateur en terminal (Textual)."""
    run_tui()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    """Point d'entrée pour le script console."""
    app()
