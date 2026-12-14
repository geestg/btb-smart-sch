"""Prove persistence and real database outage recovery on an isolated Compose project.

Uses only synthetic data. Never deletes volumes. Requires the local .env and built image.
"""
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parent.parent
PROJECT = "btb-stage1-" + uuid.uuid4().hex[:10]
ENV = dict(os.environ, WEB_PORT="18001", WEB_BIND_ADDRESS="127.0.0.1")
BASE = "http://127.0.0.1:18001"


def compose(*arguments, capture=False):
    result = subprocess.run(["docker", "compose", "-p", PROJECT, *arguments], cwd=ROOT, env=ENV,
                            text=True, encoding="utf-8", capture_output=capture, check=True)
    return result.stdout if capture else ""


def http(path, cookie=None):
    request = urllib.request.Request(BASE + path, headers={"Cookie": f"sessionid={cookie}"} if cookie else {})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def shell(code):
    return compose("exec", "-T", "web", "python", "manage.py", "shell", "-c", code, capture=True).strip().splitlines()[-1]


def main():
    if compose("ps", "--all", "--quiet", capture=True).strip():
        raise SystemExit("An acceptance container already exists. Inspect it first; this script will not modify it.")
    output = ROOT / "tmp" / "acceptance"
    output.mkdir(parents=True, exist_ok=True)
    result = {"project": PROJECT}
    try:
        compose("up", "-d", "--wait", "db")
        compose("run", "--rm", "web", "python", "manage.py", "migrate", "--noinput")
        compose("run", "--rm", "web", "python", "manage.py", "setup_roles")
        compose("up", "-d", "--wait", "web")
        assert http("/health/ready/")[0] == 200
        session = shell("from django.contrib.auth import get_user_model; from django.test import Client; "
                        "u,_=get_user_model().objects.get_or_create(username='demo.runtime',defaults={'is_demo':True}); "
                        "c=Client(); c.force_login(u); print(c.cookies['sessionid'].value)")
        assert http("/portal/", session)[0] == 200
        marker = shell("from datetime import date; from modules.academics.models import AcademicYear; "
                       "from django.core.files.storage import default_storage; from django.core.files.base import ContentFile; "
                       "from hashlib import sha256; "
                       "y,_=AcademicYear.objects.get_or_create(name='DEMO runtime sintetis',defaults={'starts_on':date(2026,7,1),'ends_on':date(2027,6,30)}); "
                       "p=default_storage.save('acceptance-marker.txt',ContentFile(b'stage1-synthetic-marker')); "
                       "print(str(y.pk)+'|'+p+'|'+sha256(default_storage.open(p,'rb').read()).hexdigest())")
        result["clean_startup"] = True
        compose("restart", "web", "db")
        # Wait on a bounded readiness poll, rather than assuming a restart is ready.
        for _ in range(20):
            try:
                if http("/health/ready/")[0] == 200:
                    break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        else:
            raise AssertionError("Services did not recover after restart")
        result["restart"] = True
        compose("down")  # Intentionally no -v: preserve application data.
        compose("up", "-d", "--wait")
        year_id, stored_path, digest = marker.split("|")
        check = shell("from modules.academics.models import AcademicYear; from django.core.files.storage import default_storage; from hashlib import sha256; "
                      f"print(str(AcademicYear.objects.get(name='DEMO runtime sintetis').pk)+'|'+sha256(default_storage.open({stored_path!r},'rb').read()).hexdigest())")
        assert check == f"{year_id}|{digest}"
        assert http("/portal/", session)[0] == 200
        result["recreated_containers_preserve_database_files_and_session"] = True
        compose("stop", "db")
        status, body = http("/health/ready/")
        assert status == 503 and json.loads(body) == {"status": "unavailable"}
        status, body = http("/portal/", session)
        assert status == 503 and "Koneksi layanan sedang terganggu" in body
        assert "Traceback" not in body and "POSTGRES_PASSWORD" not in body
        result["database_outage_returns_503_without_details"] = True
        compose("up", "-d", "--wait", "db")
        assert http("/health/ready/")[0] == 200
        assert http("/portal/", session)[0] == 200
        result["recovers_after_database_returns"] = True
        image_check = compose("exec", "-T", "web", "python", "-c",
                              "from pathlib import Path; import os; "
                              "assert os.getuid()!=0; "
                              "assert not any(Path('/app').rglob('*.pdf')); "
                              "assert not Path('/app/.env').exists(); "
                              "assert not Path('/app/docs').exists(); print('ok')", capture=True)
        assert "ok" in image_check
        result["image_nonroot_and_no_source_documents_or_env"] = True
        (output / "runtime-results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
    finally:
        compose("down")


if __name__ == "__main__":
    main()
