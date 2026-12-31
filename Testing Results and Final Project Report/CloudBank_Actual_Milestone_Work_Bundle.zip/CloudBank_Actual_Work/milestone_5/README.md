# Milestone 5 deployment artifacts

This folder contains the Gunicorn systemd unit, Nginx reverse-proxy virtual host, EC2 deployment script, health-check script, and an environment-file template. The app includes a minimal `/health` endpoint for a load balancer/availability probe.

The deployment script assumes a Milestone 4 Amazon Linux 2023 host, its IAM instance profile, networking, and a separately provisioned `/etc/cloudbank/cloudbank.env`. It expects a ZIP whose root contains `app.py` and `requirements.txt`. It does not create AWS infrastructure and must only be run after checking the assigned lab rules and cost limits.

The supplied Nginx configuration uses HTTP port 80 for the lab demonstration. For public production exposure, configure HTTPS/TLS, DNS, secure cookies (`COOKIE_SECURE=1`), and any required WAF/load-balancer controls before use.
