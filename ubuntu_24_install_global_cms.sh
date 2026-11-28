#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/home/gcadmin/Global"
APP_USER="gcadmin"
DB_NAME="${DB_NAME:-GMS}"
DB_USER="${DB_USER:-GMS}"
DB_PASSWORD="${DB_PASSWORD:-GMS@123}"
APP_PORT="${APP_PORT:-8000}"
SERVICE_NAME="global-cms"
NGINX_SITE="global-cms"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run this script with sudo:"
  echo "sudo bash ubuntu_24_install_global_cms.sh"
  exit 1
fi

echo "=========================================="
echo "Global Calibration CMS Ubuntu 24.04 Install"
echo "Project: ${PROJECT_DIR}"
echo "Database: ${DB_NAME}"
echo "=========================================="

if [[ ! -d "${PROJECT_DIR}" ]]; then
  echo "Project folder not found: ${PROJECT_DIR}"
  echo "Extract/copy the CMS project to ${PROJECT_DIR} first."
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

echo ""
echo "1. Installing Ubuntu packages..."
apt-get update
apt-get install -y \
  python3 \
  python3-venv \
  python3-dev \
  python3-pip \
  build-essential \
  pkg-config \
  nginx \
  postgresql \
  postgresql-contrib \
  libpq-dev \
  libcairo2 \
  libcairo2-dev \
  libpango-1.0-0 \
  libpango1.0-dev \
  libpangocairo-1.0-0 \
  libgdk-pixbuf-2.0-0 \
  libffi-dev \
  shared-mime-info \
  fonts-dejavu-core \
  libreoffice \
  unzip \
  curl

echo ""
echo "2. Enabling PostgreSQL and Nginx..."
systemctl enable --now postgresql
systemctl enable --now nginx

echo ""
echo "3. Preparing PostgreSQL database and user..."
sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();
DROP DATABASE IF EXISTS "${DB_NAME}";
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${DB_USER}') THEN
    CREATE ROLE "${DB_USER}" LOGIN PASSWORD '${DB_PASSWORD}';
  ELSE
    ALTER ROLE "${DB_USER}" LOGIN PASSWORD '${DB_PASSWORD}';
  END IF;
END
\$\$;
CREATE DATABASE "${DB_NAME}" OWNER "${DB_USER}";
GRANT ALL PRIVILEGES ON DATABASE "${DB_NAME}" TO "${DB_USER}";
SQL

echo ""
echo "4. Creating Python virtual environment..."
cd "${PROJECT_DIR}"
python3 -m venv venv
"${PROJECT_DIR}/venv/bin/python" -m pip install --upgrade pip setuptools wheel

echo ""
echo "5. Installing Python packages..."
if [[ -f "${PROJECT_DIR}/requirements_full.txt" ]]; then
  "${PROJECT_DIR}/venv/bin/python" -m pip install -r "${PROJECT_DIR}/requirements_full.txt"
elif [[ -f "${PROJECT_DIR}/requirements.txt" ]]; then
  "${PROJECT_DIR}/venv/bin/python" -m pip install -r "${PROJECT_DIR}/requirements.txt"
else
  "${PROJECT_DIR}/venv/bin/python" -m pip install flask flask-login flask-sqlalchemy python-dotenv psycopg2-binary openpyxl reportlab xhtml2pdf waitress requests pillow weasyprint
fi

echo ""
echo "6. Writing environment file..."
cat > "${PROJECT_DIR}/.env" <<ENV
SECRET_KEY=$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
)
DB_USER=${DB_USER}
DB_PASSWORD=${DB_PASSWORD}
DB_HOST=localhost
DB_PORT=5432
DB_NAME=${DB_NAME}
SESSION_COOKIE_SECURE=false
ENV
chown "${APP_USER}:${APP_USER}" "${PROJECT_DIR}/.env" || true
chmod 600 "${PROJECT_DIR}/.env"

echo ""
echo "7. Restoring or initializing database..."
DB_DUMP=""
if [[ -f "${PROJECT_DIR}/database/Final_GCR_Pune_database.sql" ]]; then
  DB_DUMP="${PROJECT_DIR}/database/Final_GCR_Pune_database.sql"
elif [[ -f "${PROJECT_DIR}/Final_GCR_Pune_database.sql" ]]; then
  DB_DUMP="${PROJECT_DIR}/Final_GCR_Pune_database.sql"
fi

if [[ -n "${DB_DUMP}" ]]; then
  # PostgreSQL 17 pg_dump adds transaction_timeout, which PostgreSQL 16 and older do not recognize.
  # Restore a temporary compatible copy so the supplied dump remains unchanged.
  COMPATIBLE_DUMP="$(mktemp)"
  sed -E '/^[[:space:]]*SET[[:space:]]+transaction_timeout[[:space:]]*=/d' "${DB_DUMP}" > "${COMPATIBLE_DUMP}"
  PGPASSWORD="${DB_PASSWORD}" psql -h localhost -U "${DB_USER}" -d "${DB_NAME}" -v ON_ERROR_STOP=1 -f "${COMPATIBLE_DUMP}"
  rm -f "${COMPATIBLE_DUMP}"
elif [[ -f "${PROJECT_DIR}/init_db.py" ]]; then
  "${PROJECT_DIR}/venv/bin/python" "${PROJECT_DIR}/init_db.py"
else
  echo "No database dump or init_db.py found. The app will create tables at first start if supported."
fi

echo ""
echo "8. Fixing file permissions..."
chown -R "${APP_USER}:${APP_USER}" "${PROJECT_DIR}" || true
find "${PROJECT_DIR}" -type d -exec chmod 755 {} \;
find "${PROJECT_DIR}" -type f -exec chmod 644 {} \;
chmod +x "${PROJECT_DIR}/venv/bin/python" || true

echo ""
echo "9. Creating systemd service..."
cat > "/etc/systemd/system/${SERVICE_NAME}.service" <<SERVICE
[Unit]
Description=Global Calibration CMS
After=network.target postgresql.service
Requires=postgresql.service

[Service]
Type=simple
User=${APP_USER}
Group=${APP_USER}
WorkingDirectory=${PROJECT_DIR}
EnvironmentFile=${PROJECT_DIR}/.env
ExecStart=${PROJECT_DIR}/venv/bin/python ${PROJECT_DIR}/app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVICE

systemctl daemon-reload
systemctl enable --now "${SERVICE_NAME}"

echo ""
echo "10. Creating Nginx site..."
cat > "/etc/nginx/sites-available/${NGINX_SITE}" <<NGINX
server {
    listen 80;
    server_name _;

    client_max_body_size 100M;

    location /static/ {
        alias ${PROJECT_DIR}/app/static/;
        expires 7d;
        add_header Cache-Control "public";
    }

    location / {
        proxy_pass http://127.0.0.1:${APP_PORT};
        proxy_http_version 1.1;

        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header X-Forwarded-Host \$host;
        proxy_set_header X-Forwarded-Port \$server_port;

        proxy_connect_timeout 60s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }
}
NGINX

ln -sf "/etc/nginx/sites-available/${NGINX_SITE}" "/etc/nginx/sites-enabled/${NGINX_SITE}"
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo ""
echo "11. Status check..."
systemctl --no-pager --full status "${SERVICE_NAME}" || true

echo ""
echo "=========================================="
echo "Installation complete."
echo "Open: http://SERVER-IP/"
echo "Local app: http://127.0.0.1:${APP_PORT}/"
echo "Service commands:"
echo "  sudo systemctl status ${SERVICE_NAME}"
echo "  sudo systemctl restart ${SERVICE_NAME}"
echo "  sudo journalctl -u ${SERVICE_NAME} -f"
echo "=========================================="
