import os
import tempfile
import unittest

from app import create_app
from database import get_db


class CloudBankTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-that-is-long-enough",
            "DATABASE": os.path.join(self.temp_dir.name, "test.sqlite3"),
            "SESSION_COOKIE_SECURE": False,
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def token(self):
        with self.client.session_transaction() as sess:
            return sess["csrf_token"]

    def post(self, path, data=None, follow_redirects=True):
        payload = dict(data or {})
        payload["csrf_token"] = self.token()
        return self.client.post(path, data=payload, follow_redirects=follow_redirects)

    def register(self, name, email, password="StrongDemoPass123"):
        self.client.get("/register")
        response = self.post("/register", {
            "full_name": name,
            "email": email,
            "password": password,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"account", response.data.lower())

    def login(self, email, password="StrongDemoPass123"):
        self.client.get("/login")
        return self.post("/login", {"email": email, "password": password})

    def account_for(self, email):
        with self.app.app_context():
            return get_db().execute(
                "SELECT a.* FROM accounts a JOIN users u ON u.id=a.user_id WHERE u.email=?", (email,)
            ).fetchone()

    def test_health_endpoint_returns_minimal_status(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok", "service": "cloudbank"})

    def test_registration_creates_user_and_account(self):
        self.register("Asha Rao", "asha@example.com")
        account = self.account_for("asha@example.com")
        self.assertIsNotNone(account)
        self.assertEqual(account["balance_paise"], 0)
        self.assertEqual(len(account["account_number"]), 12)

    def test_login_dashboard_and_logout(self):
        self.register("Asha Rao", "asha@example.com")
        response = self.login("asha@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"ACCOUNT OVERVIEW", response.data)
        logout_response = self.post("/logout")
        self.assertIn(b"Sign in to CloudBank", logout_response.data)

    def test_deposit_and_withdrawal_update_balance_and_ledger(self):
        self.register("Asha Rao", "asha@example.com")
        self.login("asha@example.com")
        self.post("/deposit", {"amount": "500.50"})
        self.post("/withdraw", {"amount": "125.25"})
        account = self.account_for("asha@example.com")
        self.assertEqual(account["balance_paise"], 37525)
        with self.app.app_context():
            rows = get_db().execute("SELECT txn_type, amount_paise FROM transactions ORDER BY id").fetchall()
        self.assertEqual([(r["txn_type"], r["amount_paise"]) for r in rows], [("DEPOSIT", 50050), ("WITHDRAWAL", 12525)])

    def test_insufficient_withdrawal_is_rejected_without_balance_change(self):
        self.register("Asha Rao", "asha@example.com")
        self.login("asha@example.com")
        response = self.post("/withdraw", {"amount": "50"})
        self.assertIn(b"Insufficient balance", response.data)
        self.assertEqual(self.account_for("asha@example.com")["balance_paise"], 0)
        with self.app.app_context():
            count = get_db().execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        self.assertEqual(count, 0)

    def test_transfer_is_atomic_and_creates_two_ledger_entries(self):
        self.register("Asha Rao", "asha@example.com")
        donor_account = self.account_for("asha@example.com")
        self.post("/login", {"email": "asha@example.com", "password": "StrongDemoPass123"})
        self.post("/deposit", {"amount": "1000"})
        self.post("/logout")
        self.register("Ben Kumar", "ben@example.com")
        receiver_account = self.account_for("ben@example.com")
        self.login("asha@example.com")
        response = self.post("/transfer", {
            "recipient_account": receiver_account["account_number"],
            "amount": "350.75",
        })
        self.assertIn(b"Transfer", response.data)
        self.assertEqual(self.account_for("asha@example.com")["balance_paise"], 64925)
        self.assertEqual(self.account_for("ben@example.com")["balance_paise"], 35075)
        with self.app.app_context():
            entries = get_db().execute("SELECT txn_type, reference FROM transactions WHERE txn_type LIKE 'TRANSFER%' ORDER BY id").fetchall()
        self.assertEqual([e["txn_type"] for e in entries], ["TRANSFER_OUT", "TRANSFER_IN"])
        self.assertEqual(entries[0]["reference"], entries[1]["reference"])

    def test_transfer_rejects_insufficient_balance(self):
        self.register("Asha Rao", "asha@example.com")
        self.account_for("asha@example.com")
        self.post("/logout")
        self.register("Ben Kumar", "ben@example.com")
        recipient = self.account_for("ben@example.com")
        self.login("asha@example.com")
        response = self.post("/transfer", {"recipient_account": recipient["account_number"], "amount": "1"})
        self.assertIn(b"Insufficient balance", response.data)
        self.assertEqual(self.account_for("asha@example.com")["balance_paise"], 0)
        self.assertEqual(self.account_for("ben@example.com")["balance_paise"], 0)

    def test_history_is_scoped_to_signed_in_user(self):
        self.register("Asha Rao", "asha@example.com")
        self.login("asha@example.com")
        self.post("/deposit", {"amount": "99"})
        response = self.client.get("/transactions")
        self.assertIn(b"DEPOSIT", response.data)
        self.assertIn(b"99.00", response.data)


    def test_transaction_history_does_not_show_another_users_entries(self):
        self.register("Asha Rao", "asha@example.com")
        self.login("asha@example.com")
        self.post("/deposit", {"amount": "275"})
        self.post("/logout")
        self.register("Ben Kumar", "ben@example.com")
        self.login("ben@example.com")
        response = self.client.get("/transactions")
        self.assertIn(b"No transactions recorded", response.data)
        self.assertNotIn(b"275.00", response.data)

    def test_csrf_token_is_required(self):
        self.client.get("/register")
        response = self.client.post("/register", data={
            "full_name": "Asha Rao", "email": "asha@example.com", "password": "StrongDemoPass123"
        })
        self.assertEqual(response.status_code, 400)

    def test_authenticated_pages_redirect_when_signed_out(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
