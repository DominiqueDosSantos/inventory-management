"""
Tests for the Tasks API endpoints (GET/POST/PATCH/DELETE /api/tasks).

The tasks list is in-memory and persists across tests within a session, so
every test is self-contained: it creates what it needs and asserts by the
returned id rather than relying on the list length or global state.
"""
import pytest


def _task_payload(title="Review Q4 inventory levels", priority="high", due="2026-12-15"):
    """A valid create-task request body."""
    return {"title": title, "priority": priority, "dueDate": due}


class TestTasksEndpoints:
    """Test suite for the tasks CRUD endpoints."""

    def test_get_all_tasks_returns_list(self, client):
        """GET /api/tasks returns 200 and a list."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_create_task_returns_created_task(self, client):
        """POST /api/tasks returns 200 with the created task and echoed fields."""
        payload = _task_payload()
        response = client.post("/api/tasks", json=payload)
        assert response.status_code == 200

        task = response.json()
        # Server-generated id, defaulted status
        assert "id" in task and task["id"]
        assert task["status"] == "pending"
        # Echoed request fields
        assert task["title"] == payload["title"]
        assert task["priority"] == payload["priority"]
        assert task["dueDate"] == payload["dueDate"]

    def test_created_task_has_all_fields(self, client):
        """A created task exposes the full task structure."""
        task = client.post("/api/tasks", json=_task_payload()).json()
        for field in ("id", "title", "priority", "dueDate", "status"):
            assert field in task

    def test_create_task_id_has_task_prefix(self, client):
        """Task ids are strings prefixed with 'task-' so they never collide with
        the integer-id mock tasks the frontend merges in from useAuth.js."""
        task = client.post("/api/tasks", json=_task_payload()).json()
        assert isinstance(task["id"], str)
        assert task["id"].startswith("task-")

    def test_create_task_defaults_priority_to_medium(self, client):
        """Omitting priority falls back to the 'medium' default."""
        payload = {"title": "No priority given", "dueDate": "2026-12-20"}
        task = client.post("/api/tasks", json=payload).json()
        assert task["priority"] == "medium"

    def test_create_task_ids_are_unique(self, client):
        """Two consecutive creates get distinct ids."""
        first = client.post("/api/tasks", json=_task_payload()).json()
        second = client.post("/api/tasks", json=_task_payload()).json()
        assert first["id"] != second["id"]

    def test_created_task_appears_in_get_tasks(self, client):
        """A created task is retrievable via GET /api/tasks afterwards."""
        created = client.post("/api/tasks", json=_task_payload()).json()
        all_tasks = client.get("/api/tasks").json()
        match = next((t for t in all_tasks if t["id"] == created["id"]), None)
        assert match is not None
        assert match["title"] == created["title"]

    def test_create_task_missing_title_returns_422(self, client):
        """Omitting the required title fails Pydantic validation."""
        payload = _task_payload()
        del payload["title"]
        assert client.post("/api/tasks", json=payload).status_code == 422

    def test_create_task_missing_due_date_returns_422(self, client):
        """Omitting the required dueDate fails Pydantic validation."""
        payload = _task_payload()
        del payload["dueDate"]
        assert client.post("/api/tasks", json=payload).status_code == 422

    def test_toggle_task_flips_status(self, client):
        """PATCH toggles status pending -> completed -> pending."""
        created = client.post("/api/tasks", json=_task_payload()).json()
        task_id = created["id"]
        assert created["status"] == "pending"

        first = client.patch(f"/api/tasks/{task_id}")
        assert first.status_code == 200
        assert first.json()["status"] == "completed"

        second = client.patch(f"/api/tasks/{task_id}")
        assert second.status_code == 200
        assert second.json()["status"] == "pending"

    def test_toggle_nonexistent_task_returns_404(self, client):
        """Toggling an unknown task id returns 404 with a message."""
        response = client.patch("/api/tasks/task-does-not-exist")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_task_removes_it(self, client):
        """DELETE removes the task; it no longer appears in GET /api/tasks."""
        created = client.post("/api/tasks", json=_task_payload()).json()
        task_id = created["id"]

        response = client.delete(f"/api/tasks/{task_id}")
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["id"] == task_id

        remaining = client.get("/api/tasks").json()
        assert all(t["id"] != task_id for t in remaining)

    def test_delete_nonexistent_task_returns_404(self, client):
        """Deleting an unknown task id returns 404 with a message."""
        response = client.delete("/api/tasks/task-does-not-exist")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
