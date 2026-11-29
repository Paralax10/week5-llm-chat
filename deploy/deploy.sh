#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $# -ne 1 ]]; then
    echo "Usage: deploy.sh <40-character-git-sha>" >&2
    exit 1
fi

COMMIT_SHA="$1"

if [[ ! "$COMMIT_SHA" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Invalid Git commit SHA" >&2
    exit 1
fi

REPO_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

APP_DIR="/opt/chatapp/app"
VENV_DIR="/opt/chatapp/venv"
ENV_DIR="/etc/chatapp"
NGINX_SNIPPET="/etc/nginx/snippets/viikko5.conf"
SERVICE_FILE="/etc/systemd/system/viikko5.service"

BACKUP_DIR="$(mktemp -d)"
TEMP_ENV=""
DEPLOYMENT_STARTED=0

cleanup() {
    if [[ -n "${TEMP_ENV:-}" ]]; then
        rm -f "$TEMP_ENV"
    fi
    rm -rf "$BACKUP_DIR"
}

restore_previous() {
    echo "Restoring the previous Week 5 deployment..." >&2
    set +e

    # Restore the previous application code.
    if [[ -d "$BACKUP_DIR/app" ]]; then
        sudo -n rm -rf "$APP_DIR"
        sudo -n cp -a "$BACKUP_DIR/app" "$APP_DIR"

        sudo -n chown -R ubuntu:chatapp "$APP_DIR"
        sudo -n find "$APP_DIR" -type d -exec chmod 750 {} +
        sudo -n find "$APP_DIR" -type f -exec chmod 640 {} +
    fi

    # Restore the previous Nginx and systemd configurations.
    sudo -n install -o root -g root -m 644 \
        "$BACKUP_DIR/viikko5.conf" "$NGINX_SNIPPET"

    sudo -n install -o root -g root -m 644 \
        "$BACKUP_DIR/viikko5.service" "$SERVICE_FILE"

    # Restore the previous deployed commit identifier.
    if [[ -f "$BACKUP_DIR/deployment.env.present" ]]; then
        sudo -n install -o root -g chatapp -m 640 \
            "$BACKUP_DIR/deployment.env" "$ENV_DIR/deployment.env"
    else
        sudo -n rm -f "$ENV_DIR/deployment.env"
    fi

    # Reactivate the previous configuration and service.
    sudo -n systemctl daemon-reload

    if sudo -n nginx -t; then
        sudo -n systemctl reload nginx
    fi

    sudo -n systemctl restart viikko5.service

    if sudo -n systemctl is-active --quiet viikko5.service; then
        echo "Previous Week 5 service is active again."
    else
        echo "WARNING: Previous service did not become active." >&2
        sudo -n systemctl status viikko5.service --no-pager
    fi
}

on_error() {
    local status=$?
    trap - ERR

    if [[ "$DEPLOYMENT_STARTED" -eq 1 ]]; then
        restore_previous
    fi

    echo "Deployment failed with exit code $status." >&2
    exit "$status"
}

trap cleanup EXIT
trap on_error ERR

# Check that the repository contains the deployment files.
for file in \
    "$REPO_DIR/nginx/viikko5.conf" \
    "$REPO_DIR/systemd/viikko5.service" \
    "$REPO_DIR/requirements.txt"
do
    if [[ ! -f "$file" ]]; then
        echo "Missing required deployment file: $file" >&2
        exit 1
    fi
done

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    echo "Production Python environment not found: $VENV_DIR" >&2
    exit 1
fi

# Back up the currently deployed application and configurations.
sudo -n cp -a "$APP_DIR" "$BACKUP_DIR/app"

sudo -n cp "$NGINX_SNIPPET" "$BACKUP_DIR/viikko5.conf"
sudo -n cp "$SERVICE_FILE" "$BACKUP_DIR/viikko5.service"

if sudo -n test -f "$ENV_DIR/deployment.env"; then
    sudo -n cp "$ENV_DIR/deployment.env" "$BACKUP_DIR/deployment.env"
    touch "$BACKUP_DIR/deployment.env.present"
fi

# From this point onward, failures trigger rollback.
DEPLOYMENT_STARTED=1

echo "Deploying commit: $COMMIT_SHA"

# Update the application without touching server-side secrets.
rsync -a --delete \
    --exclude='.git/' \
    --exclude='.venv/' \
    --exclude='venv/' \
    --exclude='__pycache__/' \
    --exclude='.pytest_cache/' \
    --exclude='.ruff_cache/' \
    --exclude='.env' \
    --exclude='.env.*' \
    --exclude='*.env' \
    "$REPO_DIR/" "$APP_DIR/"

sudo -n chown -R ubuntu:chatapp "$APP_DIR"
sudo -n find "$APP_DIR" -type d -exec chmod 750 {} +
sudo -n find "$APP_DIR" -type f -exec chmod 640 {} +

# Install dependencies in the existing production virtual environment.
sudo -n "$VENV_DIR/bin/python" -m pip install \
    --disable-pip-version-check \
    -r "$APP_DIR/requirements.txt"

# Write the actual commit SHA separately from the secret environment file.
TEMP_ENV="$(mktemp)"
printf 'GIT_SHA=%s\n' "$COMMIT_SHA" > "$TEMP_ENV"

sudo -n install \
    -o root -g chatapp -m 640 \
    "$TEMP_ENV" "$ENV_DIR/deployment.env"

# Install the repository's Week 5 configurations only.
sudo -n install -o root -g root -m 644 \
    "$REPO_DIR/nginx/viikko5.conf" "$NGINX_SNIPPET"

sudo -n install -o root -g root -m 644 \
    "$REPO_DIR/systemd/viikko5.service" "$SERVICE_FILE"

# Validate configurations before applying them.
sudo -n systemd-analyze verify "$SERVICE_FILE"
sudo -n nginx -t

# Reload Nginx and restart only the Week 5 application.
sudo -n systemctl daemon-reload
sudo -n systemctl reload nginx
sudo -n systemctl restart viikko5.service

# Wait for the new version to become available.
HEALTH_JSON=""

for attempt in $(seq 1 30); do
    if HEALTH_JSON="$(curl -fsS \
        --connect-timeout 2 \
        --max-time 5 \
        http://127.0.0.1/viikko5/health 2>/dev/null)"; then
        break
    fi

    sleep 2
done

if [[ -z "$HEALTH_JSON" ]]; then
    echo "Health endpoint did not become available." >&2
    sudo -n systemctl status viikko5.service --no-pager || true
    false
fi

ACTUAL_SHA="$(
    printf '%s' "$HEALTH_JSON" |
        /usr/bin/python3 -c \
        'import json, sys; print(json.load(sys.stdin)["commit"])'
)"

if [[ "$ACTUAL_SHA" != "$COMMIT_SHA" ]]; then
    echo "Deployment verification failed." >&2
    echo "Expected: $COMMIT_SHA" >&2
    echo "Received: $ACTUAL_SHA" >&2
    false
fi

DEPLOYMENT_STARTED=0

echo "Deployment successful!"
echo "Verified commit: $ACTUAL_SHA"
echo "$HEALTH_JSON"
