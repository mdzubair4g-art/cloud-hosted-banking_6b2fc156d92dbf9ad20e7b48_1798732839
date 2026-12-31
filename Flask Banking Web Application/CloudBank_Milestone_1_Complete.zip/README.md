# CloudBank - Milestone 1

A responsive Flask banking web application prototype for the Skill Wallet project **Cloud-hosted Banking Data Analytics and Reporting System on AWS using EC2, DynamoDB, IAM Integration**.

## Milestone 1 scope from the supplied brief

Milestone 1 is named **Web Application Development and Setup**. The brief asks for a Flask banking application with a responsive HTML frontend, essential customer banking operations, secure authentication, session management and transaction handling. Its Week 1 Flask application deliverable describes registration, login, account management, deposits, withdrawals, transfers, transaction history and basic analytics dashboards.

This implementation covers those web-application functions. It uses SQLite as a local milestone-stage persistence layer so that the application can be run and tested without AWS credentials. DynamoDB/SNS integration, IAM/EC2 setup and cloud deployment are named in later milestones and are not represented as completed here.

## Features

- Customer registration with automatic savings-account creation.
- Password hashing using Werkzeug's password-hashing utilities.
- Sign-in/sign-out, signed Flask sessions, session timeout, HttpOnly/SameSite cookie settings and configurable Secure cookies.
- CSRF token validation for all POST requests.
- Account summary and editable customer display name.
- INR deposits, withdrawals and account-to-account transfers.
- Atomic balance updates and transaction ledger entries using SQLite transactions.
- Transaction history limited to the signed-in account.
- Dashboard totals and a simple monthly credits/debits chart.
- Responsive layout for desktop, tablet and mobile.
- Security response headers and basic server-side validation.

## Run locally

Python 3.10+ is recommended.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `SECRET_KEY` in `.env` to a long random value. The application reads environment variables directly; export them in your shell or load `.env` with your preferred local environment tool. Then start:

```bash
python app.py
```

Open `http://127.0.0.1:5000`, create a demo user, and sign in. The SQLite database is created automatically under `instance/` unless `DATABASE_PATH` is configured.

## Run automated tests

```bash
python -m unittest discover -s tests -v
```

Tests cover account registration, sign-in/sign-out, deposit/withdrawal arithmetic, insufficient-funds rejection, two-sided transfer ledger entries, private transaction history, CSRF rejection and protected-page redirects.

## Security and use limitations

This is an educational prototype, not a production banking system. It does not connect to a real bank or payment provider and it does not move real money. Do not enter real banking credentials or personal data. Before any public deployment, configure a strong secret key, HTTPS and `COOKIE_SECURE=1`, add production-grade monitoring/rate limiting/backups, conduct a security review and meet applicable financial and privacy requirements. The app currently stores its data in local SQLite; it is not yet integrated with DynamoDB, IAM, SNS or EC2.

## Project layout

```text
app.py                  Flask application and routes
database.py              SQLite schema and connection handling
templates/              Responsive HTML pages
static/css/style.css    Responsive interface styling
static/js/app.js        Small progressive enhancement
tests/test_app.py       Automated application tests
instance/               Local SQLite database (created at runtime)
```

## Milestone boundary

| Skill Wallet milestone | Scope | Status in this package |
|---|---|---|
| 1. Web Application Development and Setup | Flask UI, authentication, accounts, deposits, withdrawals, transfers, history, analytics | Implemented and locally tested |
| 2. AWS Account and Environment Setup | AWS/Troven Labs account and resource preparation | Not included |
| 3. DynamoDB Database Creation and SNS Integration | DynamoDB tables, boto3 integration and SNS alerts | Not included |
| 4. IAM Security and EC2 Instance Setup | IAM roles, permissions, EC2 and security groups | Not included |
| 5. Application Deployment Using EC2 | Cloud deployment and live URL | Not included |
| 6. Testing, Validation and Final Project Delivery | End-to-end cloud validation and final submission | Not included |
