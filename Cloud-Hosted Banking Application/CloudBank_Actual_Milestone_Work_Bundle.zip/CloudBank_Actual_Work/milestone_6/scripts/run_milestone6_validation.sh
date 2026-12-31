#!/usr/bin/env bash
# Run from the root of the integrated CloudBank source tree.
set -Eeuo pipefail
PYTHON="${PYTHON:-python3}"
LOG_DIR="${EVIDENCE_DIR:-evidence/milestone6}"
mkdir -p "$LOG_DIR"

run_test() {
  local name="$1"; shift
  echo "===== $name =====" | tee "$LOG_DIR/$name.log"
  "$@" 2>&1 | tee -a "$LOG_DIR/$name.log"
}

run_test "flask_application_tests" "$PYTHON" -m unittest discover -s tests -p 'test_app.py' -v
run_test "aws_banking_tests" "$PYTHON" -m unittest discover -s tests -p 'test_aws_banking.py' -v
run_test "aws_provisioning_tests" "$PYTHON" -m unittest discover -s tests -p 'test_provision_aws.py' -v

if [[ -n "${PUBLIC_APP_URL:-}" ]]; then
  echo "===== deployed_health_check =====" | tee "$LOG_DIR/deployed_health_check.log"
  curl --fail --silent --show-error --max-time 15 "${PUBLIC_APP_URL%/}/health" 2>&1 | tee -a "$LOG_DIR/deployed_health_check.log"
else
  echo "PUBLIC_APP_URL is unset; deployed health check was not run." | tee "$LOG_DIR/deployed_health_check.NOT_RUN.txt"
fi

echo "Validation command sequence finished. Inspect each log; a recorded log is not proof of a test passing unless it ends with OK/exit 0."
