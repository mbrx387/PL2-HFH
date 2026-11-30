"""scripts/certbot-deploy-hook.sh: welches Zertifikat gehoert zu nginx?

Der Hook laeuft auf INT und PROD. Auf einem neuen Server (PROD) wird das
erste Zertifikat ausgestellt, BEVOR der erste Deploy PUBLIC_HOST in die .env
schreibt - der Hostname muss dann aus APP_PUBLIC_URL kommen.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "scripts" / "certbot-deploy-hook.sh"
PROD_HOST = "v2202610444932546348.hotsrv.de"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash fehlt")


def run_hook(tmp_path: Path, env_lines: list[str], lineage_name: str) -> subprocess.CompletedProcess:
    app_dir = tmp_path / "app"
    (app_dir / "nginx" / "certs").mkdir(parents=True)
    (app_dir / ".env").write_text("\n".join(env_lines) + "\n")

    lineage = tmp_path / "live" / lineage_name
    lineage.mkdir(parents=True)
    (lineage / "fullchain.pem").write_text("CHAIN")
    (lineage / "privkey.pem").write_text("KEY")

    # docker nur als Attrappe: der Hook ruft "docker compose exec ... nginx".
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_docker = bin_dir / "docker"
    fake_docker.write_text("#!/bin/sh\nexit 0\n")
    fake_docker.chmod(0o755)

    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "APP_DIR": str(app_dir),
        "RENEWED_LINEAGE": str(lineage),
    }
    return subprocess.run(["bash", str(HOOK)], env=env, capture_output=True, text=True, check=False)


def test_hook_uses_app_public_url_before_first_deploy(tmp_path):
    result = run_hook(tmp_path, [f"APP_PUBLIC_URL=https://{PROD_HOST}"], PROD_HOST)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "app" / "nginx" / "certs" / "fullchain.pem").read_text() == "CHAIN"
    assert (tmp_path / "app" / "nginx" / "certs" / "privkey.pem").read_text() == "KEY"


def test_hook_ignores_other_certificates(tmp_path):
    result = run_hook(tmp_path, [f"APP_PUBLIC_URL=https://{PROD_HOST}"], "other.example.org")

    assert result.returncode == 0, result.stderr
    assert "nichts zu tun" in result.stdout
    assert not (tmp_path / "app" / "nginx" / "certs" / "fullchain.pem").exists()


def test_hook_keeps_int_default_without_env_values(tmp_path):
    result = run_hook(tmp_path, ["ENVIRONMENT=production"], "projekthfh.tech")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "app" / "nginx" / "certs" / "fullchain.pem").read_text() == "CHAIN"
