"""
Tests for the Purchase Orders API endpoints
(POST /api/purchase-orders and GET /api/purchase-orders/{backlog_item_id}).

Purchase orders are stored in an in-memory list that persists across tests in a
session. Tests that assert on a specific PO use a unique backlog_item_id so the
per-backlog-item lookup returns their own record and not one left by another
test. The backlog-integration test uses a real backlog id from /api/backlog.
"""
import pytest


def _po_payload(backlog_item_id, supplier="Acme Industrial Supply", qty=350,
                unit_cost=14.75, delivery="2026-12-22", notes="Rush order"):
    """A valid create-purchase-order request body."""
    body = {
        "backlog_item_id": backlog_item_id,
        "supplier_name": supplier,
        "quantity": qty,
        "unit_cost": unit_cost,
        "expected_delivery_date": delivery,
    }
    if notes is not None:
        body["notes"] = notes
    return body


class TestCreatePurchaseOrderEndpoint:
    """Test suite for POST /api/purchase-orders."""

    def test_create_po_returns_created_po(self, client):
        """POST returns 200 with a generated id, defaulted status/date, echoed fields."""
        payload = _po_payload("po-create-returns")
        response = client.post("/api/purchase-orders", json=payload)
        assert response.status_code == 200

        po = response.json()
        # Server-generated fields
        assert po["id"].startswith("PO-")
        assert po["status"] == "Pending"
        assert po["created_date"]  # set server-side to today
        # Echoed request fields
        assert po["backlog_item_id"] == payload["backlog_item_id"]
        assert po["supplier_name"] == payload["supplier_name"]
        assert po["quantity"] == payload["quantity"]
        assert po["unit_cost"] == payload["unit_cost"]
        assert po["expected_delivery_date"] == payload["expected_delivery_date"]
        assert po["notes"] == payload["notes"]

    def test_create_po_without_notes(self, client):
        """notes is optional and defaults to null when omitted."""
        payload = _po_payload("po-no-notes", notes=None)
        po = client.post("/api/purchase-orders", json=payload).json()
        assert po["notes"] is None

    def test_create_po_ids_are_unique(self, client):
        """Two consecutive creates get distinct ids."""
        first = client.post("/api/purchase-orders", json=_po_payload("po-unique-a")).json()
        second = client.post("/api/purchase-orders", json=_po_payload("po-unique-b")).json()
        assert first["id"] != second["id"]

    def test_create_po_missing_supplier_returns_422(self, client):
        """Omitting the required supplier_name fails Pydantic validation."""
        payload = _po_payload("po-missing-supplier")
        del payload["supplier_name"]
        assert client.post("/api/purchase-orders", json=payload).status_code == 422

    def test_create_po_missing_quantity_returns_422(self, client):
        """Omitting the required quantity fails Pydantic validation."""
        payload = _po_payload("po-missing-qty")
        del payload["quantity"]
        assert client.post("/api/purchase-orders", json=payload).status_code == 422


class TestGetPurchaseOrderEndpoint:
    """Test suite for GET /api/purchase-orders/{backlog_item_id}."""

    def test_created_po_fetchable_by_backlog_item(self, client):
        """A created PO is retrievable via its backlog_item_id."""
        backlog_id = "po-fetch-by-backlog"
        created = client.post("/api/purchase-orders", json=_po_payload(backlog_id)).json()

        response = client.get(f"/api/purchase-orders/{backlog_id}")
        assert response.status_code == 200

        po = response.json()
        assert po["backlog_item_id"] == backlog_id
        assert po["id"] == created["id"]
        assert po["supplier_name"] == created["supplier_name"]

    def test_get_po_for_unknown_backlog_item_returns_404(self, client):
        """Requesting a backlog item with no PO returns 404 with a message."""
        response = client.get("/api/purchase-orders/no-po-for-this-item")
        assert response.status_code == 404
        detail = response.json()["detail"].lower()
        assert "no purchase order" in detail


class TestPurchaseOrderBacklogIntegration:
    """POST /api/purchase-orders must flip has_purchase_order on /api/backlog."""

    def test_backlog_items_expose_purchase_order_id_field(self, client):
        """Every backlog item carries a purchase_order_id field (possibly null).

        The dashboard's Create PO / View PO button keys off this field, so it
        must always be present in the response.
        """
        backlog = client.get("/api/backlog").json()
        assert len(backlog) > 0
        for item in backlog:
            assert "purchase_order_id" in item

    def test_create_po_sets_backlog_link(self, client):
        """Creating a PO for a real backlog item links it in /api/backlog.

        After creation the item must report has_purchase_order == True and a
        purchase_order_id equal to the created PO's id, so the dashboard shows
        View PO (not Create PO) even after a page reload.
        """
        backlog = client.get("/api/backlog").json()
        assert len(backlog) > 0
        target_id = backlog[0]["id"]

        # Create a PO against a genuine backlog item id.
        created = client.post("/api/purchase-orders", json=_po_payload(target_id))
        assert created.status_code == 200
        created_po_id = created.json()["id"]

        refreshed = client.get("/api/backlog").json()
        match = next((b for b in refreshed if b["id"] == target_id), None)
        assert match is not None
        assert match["has_purchase_order"] is True
        assert match["purchase_order_id"] == created_po_id
