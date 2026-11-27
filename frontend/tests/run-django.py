"""Ejecuta Playwright sobre una base PostgreSQL temporal, con datos ficticios."""

import os
from datetime import timedelta
from pathlib import Path
from socket import socket
import subprocess
import sys
from socketserver import ThreadingMixIn
from threading import Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4
from wsgiref.simple_server import WSGIServer, make_server


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT.parent / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
from django.core.wsgi import get_wsgi_application
from django.db import connection, connections
from django.utils import timezone

django.setup()

from clinic.models import DiagnosisCode, Encounter, Role, Triage
from clinic.tests.factories import patient_factory, triage_payload, user_factory


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    """Atiende en paralelo las peticiones de las pestañas del navegador."""

    daemon_threads = True


def run_browser_tests(django_port):
    """Sirve Vite en un puerto libre y limpia su proceso al finalizar."""
    with socket() as listener:
        listener.bind(("127.0.0.1", 0))
        vite_port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{vite_port}"
    env = {**os.environ, "DJANGO_URL": f"http://127.0.0.1:{django_port}", "E2E_URL": base_url}
    node = sys.argv[1]
    vite = subprocess.Popen([
        node, str(ROOT / "node_modules/vite/bin/vite.js"),
        "--host", "127.0.0.1", "--port", str(vite_port), "--strictPort",
    ], cwd=ROOT, env=env)
    try:
        deadline = monotonic() + 30
        while monotonic() < deadline and vite.poll() is None:
            try:
                with urlopen(base_url, timeout=1):
                    break
            except (URLError, TimeoutError):
                sleep(0.2)
        else:
            raise RuntimeError("Vite no inició para las pruebas.")
        command = [node, str(ROOT / "node_modules/@playwright/test/cli.js"), "test", *sys.argv[2:]]
        return subprocess.call(command, cwd=ROOT, env=env)
    finally:
        vite.terminate()
        vite.wait(timeout=10)


def seed_admission_examples(author, triage_author):
    """Usa una historia ficticia distinta para cada recorrido que modifica datos."""
    for name in ("Cierre", "Duplicado", "Sinrespuesta", "Cambio", "Destino", "Conflicto"):
        patient = patient_factory(author, first_name=name, last_name="Prueba 002", document_type="", document_number="")
        if name in ("Cierre", "Conflicto"):
            encounter = Encounter.objects.create(patient=patient, opened_by=author)
            Encounter.objects.filter(pk=encounter.pk).update(created_at=timezone.now() - timedelta(hours=25))
        if name == "Duplicado":
            Encounter.objects.bulk_create([Encounter(patient=patient, opened_by=author) for _ in range(2)])
            finished = Encounter.objects.create(patient=patient, opened_by=author, status=Encounter.Status.FINISHED)
            Triage.objects.create(encounter=finished, author=triage_author, **triage_payload())


def run():
    # Se nombra la base antes de migrar para proteger la base de trabajo.
    name = f"test_villa_ui_{uuid4().hex[:12]}"
    connection.settings_dict["TEST"]["NAME"] = name
    old_db = connection.settings_dict["NAME"]
    connection.creation.create_test_db(verbosity=0, serialize=False)
    try:
        assert connection.settings_dict["NAME"] == name
        users = {role: user_factory(role) for role in Role}
        seed_admission_examples(users[Role.ADMISSION], users[Role.TRIAGE])
        user = user_factory(Role.ADMISSION, "cambio_obligatorio")
        user.must_change_password = True
        user.save(update_fields=["must_change_password"])
        DiagnosisCode.objects.create(code="J00", description="Rinofaringitis aguda", edition="Datos ficticios de pruebas")
        with make_server("127.0.0.1", 0, get_wsgi_application(), server_class=ThreadedWSGIServer) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                return run_browser_tests(server.server_port)
            finally:
                server.shutdown()
                worker.join()
    finally:
        connections.close_all()
        connection.creation.destroy_test_db(old_db, verbosity=0)


if __name__ == "__main__":
    raise SystemExit(run())
