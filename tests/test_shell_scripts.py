"""Shell-Skripte muessen mit dem Shebang beginnen.

Steht "#!/usr/bin/env bash" nicht in Zeile 1, startet das System das Skript
(direkt aufgerufen oder per Cron) mit /bin/sh. Bash-Befehle wie [[ ... ]] oder
${BASH_SOURCE[0]} schlagen dann fehl - so lief scripts/backup_db.sh auf PROD
nicht.
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = ("scripts/*.sh", "keycloak/*.sh", "nginx/docker-entrypoint.d/*.sh")
SCRIPTS = sorted(p for pattern in PATTERNS for p in ROOT.glob(pattern))


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_script_starts_with_shebang(script):
    name = script.relative_to(ROOT)
    assert script.read_bytes().startswith(b"#!"), f"{name}: Shebang muss in Zeile 1 stehen"


def test_configure_gives_admin_client_the_admin_api_scope():
    # Keycloak ab 26.8.2: ohne kc-admin-api lehnt die Admin-API das Token mit 401 ab.
    script = (ROOT / "keycloak" / "configure.sh").read_text(encoding="utf-8")
    assert "kc-admin-api" in script
    assert 'clients/$ADMIN_CID/default-client-scopes/' in script
