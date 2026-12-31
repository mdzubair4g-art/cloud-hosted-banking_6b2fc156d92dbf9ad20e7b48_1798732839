from __future__ import annotations

import hmac
import os
import re
import secrets
import sqlite3
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from dotenv import load_dotenv
from werkzeug.security import check_password_hash, generate_password_hash

from database import close_db, get_db, init_db
from services.aws_banking import AwsBankingIntegration

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-secret-key"),
        DATABASE=os.environ.get("DATABASE_PATH", str(Path(app.instance_path) / "cloudbank.sqlite3")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0").lower() in {"1", "true", "yes"},
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        MAX_CONTENT_LENGTH=1 * 1024 * 1024,
        AWS_INTEGRATION_ENABLED=os.environ.get("AWS_INTEGRATION_ENABLED", "0").lower() in {"1", "true", "yes"},
        AWS_REGION=os.environ.get("AWS_REGION", ""),
        DYNAMODB_USERS_TABLE=os.environ.get("DYNAMODB_USERS_TABLE", "CloudBankUsers"),
        DYNAMODB_TRANSACTIONS_TABLE=os.environ.get("DYNAMODB_TRANSACTIONS_TABLE", "CloudBankTransactions"),
        SNS_TOPIC_ARN=os.environ.get("SNS_TOPIC_ARN", ""),
        SUSPICIOUS_TRANSACTION_THRESHOLD_PAISE=int(os.environ.get("SUSPICIOUS_TRANSACTION_THRESHOLD_PAISE", "1000000")),
    )
    if test_config:
        app.config.update(test_config)

    aws_integration = None
    if app.config.get("AWS_INTEGRATION_ENABLED"):
        if not app.config.get("AWS_REGION") or not app.config.get("SNS_TOPIC_ARN"):
            raise RuntimeError("AWS_INTEGRATION_ENABLED requires AWS_REGION and SNS_TOPIC_ARN.")
        aws_integration = AwsBankingIntegration(
            region_name=app.config["AWS_REGION"],
            users_table_name=app.config["DYNAMODB_USERS_TABLE"],
            transactions_table_name=app.config["DYNAMODB_TRANSACTIONS_TABLE"],
            sns_topic_arn=app.config["SNS_TOPIC_ARN"],
            suspicious_threshold_paise=app.config["SUSPICIOUS_TRANSACTION_THRESHOLD_PAISE"],
            logger=app.logger,
        )

    def mirror_user_to_cloud(user_id: int) -> None:
        if aws_integration is None:
            return
        try:
            row = get_db().execute(
                """SELECT u.id, u.full_name, u.email, u.created_at, a.account_number
                   FROM users u JOIN accounts a ON a.user_id=u.id WHERE u.id=?""",
                (user_id,),
            ).fetchone()
            if row:
                aws_integration.put_user(dict(row))
        except Exception:
            # The local ledger remains available; the error is visible in server logs.
            app.logger.exception("Could not synchronize user %s to DynamoDB", user_id)

    def mirror_reference_to_cloud(reference: str, event_type: str) -> None:
        if aws_integration is None:
            return
        try:
            rows = get_db().execute(
                """SELECT t.*, a.account_number,
                          cp.account_number AS counterparty_number
                   FROM transactions t
                   JOIN accounts a ON a.id=t.account_id
                   LEFT JOIN accounts cp ON cp.id=t.counterparty_account_id
                   WHERE t.reference=? ORDER BY t.id""",
                (reference,),
            ).fetchall()
            if not rows:
                return
            for row in rows:
                aws_integration.put_transaction(dict(row))
            first = rows[0]
            counterparty = rows[1]["account_number"] if len(rows) > 1 else None
            aws_integration.publish_transaction_event(
                event_type=event_type,
                reference=reference,
                amount_paise=int(first["amount_paise"]),
                account_number=first["account_number"],
                counterparty_account_number=counterparty,
            )
        except Exception:
            # Never expose AWS error details or credentials to the browser.
            app.logger.exception("Could not synchronize transaction %s to DynamoDB/SNS", reference)

    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    @app.before_request
    def csrf_and_user_context():
        g.user = None
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        if request.method == "POST":
            submitted = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
            expected = session.get("csrf_token", "")
            if not submitted or not hmac.compare_digest(submitted, expected):
                abort(400, description="Your form security token is missing or expired. Refresh the page and try again.")
        user_id = session.get("user_id")
        if user_id is not None:
            g.user = get_db().execute(
                "SELECT id, full_name, email, created_at FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if g.user is None:
                session.clear()

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.context_processor
    def template_helpers():
        return {"csrf_token": lambda: session.get("csrf_token", ""), "money": format_money}

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please sign in to continue.", "info")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    def current_account():
        account = get_db().execute(
            "SELECT * FROM accounts WHERE user_id = ? ORDER BY id LIMIT 1", (g.user["id"],)
        ).fetchone()
        if account is None:
            abort(404)
        return account

    def amount_to_paise(raw: str) -> int:
        try:
            amount = Decimal(raw.strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except (InvalidOperation, AttributeError):
            raise ValueError("Enter a valid amount, such as 250.00.")
        if not amount.is_finite() or amount <= 0 or amount > Decimal("10000000"):
            raise ValueError("Amount must be greater than zero and no more than Rs. 1,00,00,000.")
        return int(amount * 100)

    def new_account_number(db: sqlite3.Connection) -> str:
        for _ in range(20):
            candidate = "41" + "".join(str(secrets.randbelow(10)) for _ in range(10))
            exists = db.execute("SELECT 1 FROM accounts WHERE account_number = ?", (candidate,)).fetchone()
            if not exists:
                return candidate
        raise RuntimeError("Could not generate a unique account number. Please retry.")

    def add_transaction(db, account_id, counterparty_id, txn_type, amount_paise, reference, description, user_id):
        db.execute(
            """INSERT INTO transactions
               (account_id, counterparty_account_id, txn_type, amount_paise, reference, description, initiated_by)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (account_id, counterparty_id, txn_type, amount_paise, reference, description, user_id),
        )

    @app.get("/health")
    def health():
        # Minimal load-balancer/operations probe; exposes no account or secret data.
        return {"status": "ok", "service": "cloudbank"}, 200

    @app.get("/")
    def index():
        return redirect(url_for("dashboard" if g.user else "login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if len(name) < 2 or len(name) > 80:
                flash("Enter your full name (2 to 80 characters).", "error")
            elif not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
                flash("Enter a valid email address.", "error")
            elif len(password) < 10:
                flash("Use a password with at least 10 characters.", "error")
            else:
                db = get_db()
                try:
                    db.execute("BEGIN IMMEDIATE")
                    cursor = db.execute(
                        "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
                        (name, email, generate_password_hash(password)),
                    )
                    db.execute(
                        "INSERT INTO accounts (user_id, account_number) VALUES (?, ?)",
                        (cursor.lastrowid, new_account_number(db)),
                    )
                    db.commit()
                    mirror_user_to_cloud(cursor.lastrowid)
                    flash("Your CloudBank profile and savings account are ready. Please sign in.", "success")
                    return redirect(url_for("login"))
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash("An account with that email already exists.", "error")
                except Exception:
                    db.rollback()
                    app.logger.exception("Registration failed")
                    flash("Registration could not be completed. Please try again.", "error")
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user_id"] = user["id"]
                session["csrf_token"] = secrets.token_urlsafe(32)
                session.permanent = True
                destination = request.args.get("next", "")
                if not destination.startswith("/") or destination.startswith("//"):
                    destination = url_for("dashboard")
                return redirect(destination)
            flash("Email or password is incorrect.", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("You have been signed out.", "success")
        return redirect(url_for("login"))

    @app.get("/dashboard")
    @login_required
    def dashboard():
        account = current_account()
        db = get_db()
        totals = db.execute(
            """SELECT
               COALESCE(SUM(CASE WHEN txn_type IN ('DEPOSIT','TRANSFER_IN') THEN amount_paise ELSE 0 END),0) AS credits,
               COALESCE(SUM(CASE WHEN txn_type IN ('WITHDRAWAL','TRANSFER_OUT') THEN amount_paise ELSE 0 END),0) AS debits,
               COUNT(*) AS count
               FROM transactions WHERE account_id = ?""", (account["id"],)
        ).fetchone()
        recent = db.execute(
            """SELECT t.*, a.account_number AS counterparty_number
               FROM transactions t LEFT JOIN accounts a ON a.id = t.counterparty_account_id
               WHERE t.account_id = ? ORDER BY t.id DESC LIMIT 6""", (account["id"],)
        ).fetchall()
        monthly = db.execute(
            """SELECT substr(created_at,1,7) AS month,
               SUM(CASE WHEN txn_type IN ('DEPOSIT','TRANSFER_IN') THEN amount_paise ELSE 0 END) AS credits,
               SUM(CASE WHEN txn_type IN ('WITHDRAWAL','TRANSFER_OUT') THEN amount_paise ELSE 0 END) AS debits
               FROM transactions WHERE account_id = ? AND created_at >= date('now','-5 months')
               GROUP BY substr(created_at,1,7) ORDER BY month""", (account["id"],)
        ).fetchall()
        max_total = max([max(row["credits"], row["debits"]) for row in monthly] + [1])
        chart = [{"month": r["month"], "credits": r["credits"], "debits": r["debits"],
                  "credit_pct": round(r["credits"] * 100 / max_total),
                  "debit_pct": round(r["debits"] * 100 / max_total)} for r in monthly]
        return render_template("dashboard.html", account=account, totals=totals, recent=recent, chart=chart)

    @app.get("/account")
    @login_required
    def account():
        return render_template("account.html", account=current_account())

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            name = request.form.get("full_name", "").strip()
            if not 2 <= len(name) <= 80:
                flash("Name must contain 2 to 80 characters.", "error")
            else:
                get_db().execute("UPDATE users SET full_name = ? WHERE id = ?", (name, g.user["id"]))
                get_db().commit()
                flash("Profile updated.", "success")
                return redirect(url_for("profile"))
        user = get_db().execute("SELECT full_name, email, created_at FROM users WHERE id = ?", (g.user["id"],)).fetchone()
        return render_template("profile.html", profile=user)

    @app.route("/deposit", methods=["GET", "POST"])
    @login_required
    def deposit():
        account = current_account()
        if request.method == "POST":
            try:
                amount = amount_to_paise(request.form.get("amount", ""))
                reference = "CB" + secrets.token_hex(8).upper()
                db = get_db()
                db.execute("BEGIN IMMEDIATE")
                changed = db.execute(
                    "UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ? AND status = 'ACTIVE'",
                    (amount, account["id"]),
                ).rowcount
                if changed != 1:
                    db.rollback()
                    raise ValueError("This account is not active.")
                add_transaction(db, account["id"], None, "DEPOSIT", amount, reference, "Cash deposit (demo transaction)", g.user["id"])
                db.commit()
                mirror_reference_to_cloud(reference, "DEPOSIT")
                flash(f"Deposit of {format_money(amount)} recorded. Reference: {reference}.", "success")
                return redirect(url_for("dashboard"))
            except ValueError as exc:
                flash(str(exc), "error")
            except Exception:
                get_db().rollback()
                app.logger.exception("Deposit failed")
                flash("Deposit could not be completed.", "error")
        return render_template("transaction_form.html", page_title="Deposit money", action=url_for("deposit"), button="Add deposit", helper="This records a simulated deposit in the demo ledger.")

    @app.route("/withdraw", methods=["GET", "POST"])
    @login_required
    def withdraw():
        account = current_account()
        if request.method == "POST":
            try:
                amount = amount_to_paise(request.form.get("amount", ""))
                reference = "CB" + secrets.token_hex(8).upper()
                db = get_db()
                db.execute("BEGIN IMMEDIATE")
                changed = db.execute(
                    "UPDATE accounts SET balance_paise = balance_paise - ? WHERE id = ? AND status = 'ACTIVE' AND balance_paise >= ?",
                    (amount, account["id"], amount),
                ).rowcount
                if changed != 1:
                    db.rollback()
                    raise ValueError("Insufficient balance or account is not active.")
                add_transaction(db, account["id"], None, "WITHDRAWAL", amount, reference, "Cash withdrawal (demo transaction)", g.user["id"])
                db.commit()
                mirror_reference_to_cloud(reference, "WITHDRAWAL")
                flash(f"Withdrawal of {format_money(amount)} recorded. Reference: {reference}.", "success")
                return redirect(url_for("dashboard"))
            except ValueError as exc:
                flash(str(exc), "error")
            except Exception:
                get_db().rollback()
                app.logger.exception("Withdrawal failed")
                flash("Withdrawal could not be completed.", "error")
        return render_template("transaction_form.html", page_title="Withdraw money", action=url_for("withdraw"), button="Withdraw", helper="A withdrawal cannot exceed the available balance.")

    @app.route("/transfer", methods=["GET", "POST"])
    @login_required
    def transfer():
        account = current_account()
        if request.method == "POST":
            try:
                amount = amount_to_paise(request.form.get("amount", ""))
                recipient_number = request.form.get("recipient_account", "").strip()
                if not re.fullmatch(r"\d{12}", recipient_number):
                    raise ValueError("Enter a valid 12-digit recipient account number.")
                db = get_db()
                reference = "CB" + secrets.token_hex(8).upper()
                db.execute("BEGIN IMMEDIATE")
                recipient = db.execute(
                    "SELECT * FROM accounts WHERE account_number = ? AND status = 'ACTIVE'",
                    (recipient_number,),
                ).fetchone()
                if recipient is None:
                    db.rollback()
                    raise ValueError("The recipient account was not found or is not active.")
                if recipient["id"] == account["id"]:
                    db.rollback()
                    raise ValueError("You cannot transfer money to your own account.")
                changed = db.execute(
                    "UPDATE accounts SET balance_paise = balance_paise - ? WHERE id = ? AND status = 'ACTIVE' AND balance_paise >= ?",
                    (amount, account["id"], amount),
                ).rowcount
                if changed != 1:
                    db.rollback()
                    raise ValueError("Insufficient balance or account is not active.")
                credited = db.execute(
                    "UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ? AND status = 'ACTIVE'",
                    (amount, recipient["id"]),
                ).rowcount
                if credited != 1:
                    db.rollback()
                    raise ValueError("The recipient account is not active.")
                add_transaction(db, account["id"], recipient["id"], "TRANSFER_OUT", amount, reference, "Transfer to " + recipient_number, g.user["id"])
                add_transaction(db, recipient["id"], account["id"], "TRANSFER_IN", amount, reference, "Transfer from " + account["account_number"], g.user["id"])
                db.commit()
                mirror_reference_to_cloud(reference, "TRANSFER")
                flash(f"Transfer of {format_money(amount)} completed. Reference: {reference}.", "success")
                return redirect(url_for("dashboard"))
            except ValueError as exc:
                flash(str(exc), "error")
            except Exception:
                get_db().rollback()
                app.logger.exception("Transfer failed")
                flash("Transfer could not be completed.", "error")
        return render_template("transfer.html")

    @app.get("/transactions")
    @login_required
    def transactions():
        account = current_account()
        rows = None
        if aws_integration is not None:
            try:
                rows = aws_integration.query_account_transactions(account["id"], limit=100)
            except Exception:
                app.logger.exception("DynamoDB transaction history query failed; using local ledger fallback")
        if rows is None:
            rows = get_db().execute(
                """SELECT t.*, a.account_number AS counterparty_number FROM transactions t
                   LEFT JOIN accounts a ON a.id = t.counterparty_account_id
                   WHERE t.account_id = ? ORDER BY t.id DESC LIMIT 100""", (account["id"],)
            ).fetchall()
        return render_template("transactions.html", transactions=rows)

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=getattr(error, "description", "The request could not be processed.")), 400

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="The page or account could not be found."), 404

    return app


def format_money(paise: int | None) -> str:
    value = Decimal(int(paise or 0)) / Decimal(100)
    return "Rs. " + format(value, ",.2f")


app = create_app()

if __name__ == "__main__":
    # Local development only. Use a production WSGI server for deployment.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
