"""Interface utilisateur en terminal avec Rich et Textual."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    Select,
    Static,
    TextArea,
)

from neurotask.database import get_session, init_db
from neurotask.engine import TaskEngine
from neurotask.models import Priority, Project, Status, Task

if TYPE_CHECKING:
    from collections.abc import Sequence

_STATUS_ICONS = {
    Status.TODO: "[grey50]○[/]",
    Status.IN_PROGRESS: "[yellow]◐[/]",
    Status.DONE: "[green]●[/]",
}

_PRIORITY_COLORS = {
    Priority.LOW: "green",
    Priority.MEDIUM: "yellow",
    Priority.HIGH: "orange3",
    Priority.CRITICAL: "red",
}


# ---------------------------------------------------------------------------
# Modals
# ---------------------------------------------------------------------------

class AddTaskModal(ModalScreen[dict | None]):
    """Modal pour ajouter une tâche."""

    DEFAULT_CSS = """
    AddTaskModal {
        align: center middle;
    }
    AddTaskModal > Vertical {
        width: 60;
        height: auto;
        border: thick $background 80%;
        background: $surface;
        padding: 1 2;
    }
    AddTaskModal Input, AddTaskModal Select {
        margin: 1 0;
    }
    AddTaskModal TextArea {
        height: 6;
        margin: 1 0;
    }
    AddTaskModal #buttons {
        height: auto;
        margin-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("[bold]Nouvelle tâche[/]", id="title")
            yield Input(placeholder="Titre", id="title_input")
            yield Select(
                [(p.value, p) for p in Priority],
                value=Priority.MEDIUM,
                id="priority_select",
            )
            yield TextArea(id="description")
            with Horizontal(id="buttons"):
                yield Button("Ajouter", variant="success", id="add")
                yield Button("Annuler", variant="error", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add":
            title = self.query_one("#title_input", Input).value.strip()
            if not title:
                self.query_one("#title", Label).update(
                    "[bold red]Titre requis[/]",
                )
                return
            priority = self.query_one("#priority_select", Select).value
            description = (
                self.query_one("#description", TextArea).text.strip() or None
            )
            self.dismiss({
                "title": title,
                "priority": priority,
                "description": description,
            })
        else:
            self.dismiss(None)


class ConfirmModal(ModalScreen[bool]):
    """Modal de confirmation."""

    DEFAULT_CSS = """
    ConfirmModal {
        align: center middle;
    }
    ConfirmModal > Vertical {
        width: 50;
        height: auto;
        border: thick $background 80%;
        background: $surface;
        padding: 1 2;
    }
    ConfirmModal #buttons {
        height: auto;
        margin-top: 1;
    }
    """

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__()

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(self.message)
            with Horizontal(id="buttons"):
                yield Button("Confirmer", variant="error", id="confirm")
                yield Button("Annuler", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")


class NewProjectModal(ModalScreen[str | None]):
    """Modal pour créer un projet."""

    DEFAULT_CSS = """
    NewProjectModal {
        align: center middle;
    }
    NewProjectModal > Vertical {
        width: 50;
        height: auto;
        border: thick $background 80%;
        background: $surface;
        padding: 1 2;
    }
    NewProjectModal #buttons {
        height: auto;
        margin-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("[bold]Nouveau projet[/]")
            yield Input(placeholder="Nom du projet", id="name_input")
            with Horizontal(id="buttons"):
                yield Button("Créer", variant="success", id="create")
                yield Button("Annuler", variant="error", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "create":
            name = self.query_one("#name_input", Input).value.strip()
            if name:
                self.dismiss(name)
            else:
                self.query_one("#name_input", Input).focus()
        else:
            self.dismiss(None)


# ---------------------------------------------------------------------------
# Main App
# ---------------------------------------------------------------------------

class TaskApp(App):
    """Application Textual principale pour NeuroTask."""

    CSS = """
    Screen {
        layout: grid;
        grid-size: 1;
    }
    #main {
        layout: horizontal;
        height: 1fr;
    }
    #sidebar {
        width: 25;
        border: solid $primary;
    }
    #tasks_panel {
        width: 1fr;
        border: solid $primary;
    }
    #status {
        height: 1;
        color: $text-muted;
    }
    DataTable {
        width: 100%;
        height: 100%;
    }
    ListView {
        width: 100%;
        height: 1fr;
    }
    """

    BINDINGS = [
        ("a", "add_task", "Add task"),
        ("d", "done_task", "Done"),
        ("x", "delete_task", "Delete"),
        ("n", "new_project", "New project"),
        ("A", "ai_analyze", "AI analyze"),
        ("q", "quit", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._current_project_id: uuid.UUID | None = None
        self._projects: list[tuple[uuid.UUID, str]] = []
        self._engine = TaskEngine()

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="main"):
            with Vertical(id="sidebar"):
                yield Label("[bold]Projets[/]")
                yield ListView(id="project_list")
            with Vertical(id="tasks_panel"):
                yield DataTable(id="task_table")
        yield Static("Chargement...", id="status")
        yield Footer()

    def on_mount(self) -> None:
        self._load_projects()

    def _load_projects(self) -> None:
        list_view = self.query_one("#project_list", ListView)
        list_view.clear()
        with get_session() as session:
            projects = session.query(Project).order_by(Project.name).all()
            self._projects = [(p.id, p.name) for p in projects]

        list_view.append(ListItem(Label("Tous les projets")))
        for _pid, name in self._projects:
            list_view.append(ListItem(Label(name)))

        if list_view.children:
            list_view.index = 0
            self._current_project_id = None
            self._load_tasks()

    def _load_tasks(self) -> None:
        table = self.query_one("#task_table", DataTable)
        table.clear(columns=True)
        table.add_column("Tâche", key="title")
        table.add_column("S", key="status")
        table.add_column("Prio", key="priority")
        table.add_column("Cx", key="complexity")

        tasks = self._engine.list_tasks(
            project_id=self._current_project_id,
        )

        for task in tasks:
            status_icon = _STATUS_ICONS.get(task.status, "○")
            color = _PRIORITY_COLORS.get(task.priority, "white")
            table.add_row(
                task.title,
                status_icon,
                f"[{color}]{task.priority.value}[/]",
                str(task.complexity),
                key=task.id,
            )

        proj_name = self._get_project_name() or "Tous"
        self.query_one("#status", Static).update(
            f"{len(tasks)} tâche(s) · Projet : {proj_name}",
        )

    def _get_project_name(self) -> str | None:
        if self._current_project_id is None:
            return None
        for pid, name in self._projects:
            if pid == self._current_project_id:
                return name
        return None

    def on_list_view_highlighted(self, event) -> None:
        """Projet sélectionné change → recharger les tâches."""
        idx = event.list_view.index
        if idx == 0:
            self._current_project_id = None
        elif idx is not None and idx - 1 < len(self._projects):
            self._current_project_id = self._projects[idx - 1][0]
        else:
            return
        self._load_tasks()

    def action_add_task(self) -> None:
        """Ouvre le modal d'ajout de tâche."""
        def callback(result: dict | None) -> None:
            if result is None:
                return
            self._engine.create_task(
                title=result["title"],
                description=result.get("description"),
                project_id=self._current_project_id,
                priority=result["priority"],
            )
            self._load_tasks()

        self.push_screen(AddTaskModal(), callback)

    def action_done_task(self) -> None:
        """Marque la tâche courante comme terminée."""
        table = self.query_one("#task_table", DataTable)
        if table.cursor_row is None or table.ordered_rows is None:
            return
        try:
            row = table.ordered_rows[table.cursor_row]
        except IndexError:
            return
        task_id = row.key.value
        if isinstance(task_id, uuid.UUID):
            self._engine.complete_task(task_id)
            self._load_tasks()

    def action_delete_task(self) -> None:
        """Supprime la tâche courante après confirmation."""
        table = self.query_one("#task_table", DataTable)
        if table.cursor_row is None or table.ordered_rows is None:
            return
        try:
            row = table.ordered_rows[table.cursor_row]
        except IndexError:
            return
        task_id = row.key.value
        if not isinstance(task_id, uuid.UUID):
            return

        def confirm_callback(confirmed: bool) -> None:
            if confirmed:
                self._engine.delete_task(task_id)
                self._load_tasks()

        self.push_screen(
            ConfirmModal("Supprimer cette tâche ?"),
            confirm_callback,
        )

    def action_new_project(self) -> None:
        """Ouvre le modal de création de projet."""
        def callback(result: str | None) -> None:
            if result:
                with get_session() as session:
                    p = Project(name=result)
                    session.add(p)
                    session.flush()
                    session.refresh(p)
                self._load_projects()

        self.push_screen(NewProjectModal(), callback)

    def action_ai_analyze(self) -> None:
        """Affiche un message statique (analyse IA nécessite Ollama)."""
        self.query_one("#status", Static).update(
            "[yellow]Analyse IA : lancez 'neurotask ai analyze' "
            "depuis le terminal.[/]",
        )


def run_tui() -> None:
    """Point d'entrée pour le TUI."""
    init_db()
    app = TaskApp()
    app.run()
