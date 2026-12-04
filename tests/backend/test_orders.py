"""
Tests for the Orders API endpoints, focused on creating restock orders
(POST /api/orders) and the demand fields the Restocking tab relies on.
"""
import pytest


def _restock_payload():
    """A valid restock-order request body (two line items)."""
    return {
        "customer": "Internal Restock",
        "items": [
            {"sku": "WDG-001", "name": "Industrial Widget Type A", "quantity": 150, "unit_price": 120.0},
            {"sku": "FLT-405", "name": "Oil Filter Cartridge", "quantity": 150, "unit_price": 35.0},
        ],
        "total_value": 150 * 120.0 + 150 * 35.0,
        "order_date": "2025-12-04T09:00:00",
        "expected_delivery": "2025-12-12T09:00:00",
        "status": "Submitted",
    }


class TestCreateOrderEndpoint:
    """Test suite for POST /api/orders (restock order creation)."""

    def test_create_order_returns_created_order(self, client):
        """Submitting a restock order returns 200 with a generated id/order_number."""
        payload = _restock_payload()
        response = client.post("/api/orders", json=payload)
        assert response.status_code == 200

        order = response.json()
        # Server-generated identifiers
        assert "id" in order and order["id"]
        assert order["order_number"].startswith("RST-2025-")
        # Echoed request fields
        assert order["status"] == "Submitted"
        assert order["customer"] == "Internal Restock"
        assert order["total_value"] == payload["total_value"]
        assert order["expected_delivery"] == payload["expected_delivery"]
        # New restock orders have no actual delivery yet
        assert order["actual_delivery"] is None

    def test_create_order_items_structure(self, client):
        """Created order preserves the submitted line items."""
        response = client.post("/api/orders", json=_restock_payload())
        assert response.status_code == 200

        items = response.json()["items"]
        assert isinstance(items, list)
        assert len(items) == 2
        for item in items:
            assert "sku" in item
            assert "name" in item
            assert "quantity" in item
            assert "unit_price" in item

    def test_created_order_appears_in_get_orders(self, client):
        """A submitted order is retrievable via GET /api/orders afterwards."""
        created = client.post("/api/orders", json=_restock_payload()).json()
        created_id = created["id"]

        all_orders = client.get("/api/orders").json()
        # Assert by the returned id (the in-memory list persists across tests,
        # so we must not rely on list length).
        match = next((o for o in all_orders if o["id"] == created_id), None)
        assert match is not None
        assert match["status"] == "Submitted"
        assert match["order_number"] == created["order_number"]

    def test_created_order_can_be_fetched_by_id(self, client):
        """A submitted order is retrievable via GET /api/orders/{id}."""
        created = client.post("/api/orders", json=_restock_payload()).json()
        response = client.get(f"/api/orders/{created['id']}")
        assert response.status_code == 200
        assert response.json()["id"] == created["id"]

    def test_create_order_ids_are_unique(self, client):
        """Two consecutive submissions get distinct ids and order numbers."""
        first = client.post("/api/orders", json=_restock_payload()).json()
        second = client.post("/api/orders", json=_restock_payload()).json()
        assert first["id"] != second["id"]
        assert first["order_number"] != second["order_number"]

    def test_create_order_missing_required_field_returns_422(self, client):
        """Omitting a required field (customer) fails Pydantic validation."""
        payload = _restock_payload()
        del payload["customer"]
        response = client.post("/api/orders", json=payload)
        assert response.status_code == 422

    def test_submitted_order_counts_as_pending_on_dashboard(self, client):
        """A newly submitted order increments the dashboard pending count."""
        before = client.get("/api/dashboard/summary").json()["pending_orders"]
        client.post("/api/orders", json=_restock_payload())
        after = client.get("/api/dashboard/summary").json()["pending_orders"]
        assert after == before + 1


class TestDemandForecastFields:
    """Demand data must expose unit_cost/lead_time_days for restock pricing."""

    def test_demand_items_have_cost_and_lead_time(self, client):
        """Every demand forecast item exposes unit_cost and lead_time_days."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for item in data:
            assert "unit_cost" in item
            assert "lead_time_days" in item
            assert isinstance(item["unit_cost"], (int, float))
            assert item["unit_cost"] >= 0
            assert isinstance(item["lead_time_days"], int)
            assert item["lead_time_days"] > 0
