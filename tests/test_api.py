import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import main


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_path = main.DB_PATH
        main.DB_PATH = Path(self.tempdir.name) / "test.sqlite3"
        main.initialise_db()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.DB_PATH = self.original_path
        self.tempdir.cleanup()

    def test_health(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_dashboard_is_labelled_demo(self):
        response = self.client.get("/api/v1/dashboard")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["demo"])
        self.assertEqual(len(body["agents"]), 3)
        self.assertIn("synthetic", body["notice"])

    def test_shared_supplier_limit_denies(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Apex Payments",
            "amount_minor": 180000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["outcome"], "DENY")
        self.assertEqual(response.json()["reason_code"], "SHARED_LIMIT_EXCEEDED")
        self.assertTrue(response.json()["simulated"])

    def test_within_supplier_limit_allows(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 180000,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["outcome"], "ALLOW")

    def test_revoked_mandate_denies(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-expired-03",
            "supplier": "Apex Payments",
            "amount_minor": 10000,
            "currency": "GBP"
        })
        self.assertEqual(response.json()["outcome"], "DENY")
        self.assertEqual(response.json()["reason_code"], "AUTHORITY_INACTIVE")

    def test_decision_is_recorded_as_simulation(self):
        self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Northstar Supplies",
            "amount_minor": 10000,
            "currency": "GBP"
        })
        response = self.client.get("/api/v1/decisions?limit=8")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["simulated"])
        self.assertEqual(len(response.json()["items"]), 1)

    def test_invalid_amount_is_rejected(self):
        response = self.client.post("/api/v1/simulate", json={
            "agent_id": "agent-procurement-01",
            "supplier": "Apex Payments",
            "amount_minor": 0,
            "currency": "GBP"
        })
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
