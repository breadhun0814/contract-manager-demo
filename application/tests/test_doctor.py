import hashlib
import io
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import doctor
from store import metadata, configure


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "requirements.lock").write_text("pip==1.0\n", encoding="utf-8")
        (self.root / "dist/assets").mkdir(parents=True)
        (self.root / "dist/index.html").write_text('<script src="/assets/app.js"></script>', encoding="utf-8")
        (self.root / "dist/assets/app.js").write_text("/* synthetic */", encoding="utf-8")
        self.env = {"DATABASE_URL": "sqlite:///" + (self.root / "missing.sqlite").as_posix(),
                    "OPENAI_API_KEY": "synthetic-secret-do-not-echo"}

    def collect(self, **kwargs):
        with patch("doctor.metadata.version", return_value="1.0"):
            return doctor.collect(self.root, self.env, **kwargs)

    def test_ocr_lists_languages_from_inside_a_non_ascii_data_folder(self):
        folder = str(self.root / "한국어")
        result = subprocess.CompletedProcess([], 0, 'List of available languages in "./" (2):\neng\nkor\n')
        with patch("doctor.shutil.which", return_value="tesseract.exe"), patch(
                "doctor.subprocess.run", return_value=result) as run:
            actual = doctor.ocr_languages({"OCR_TESSDATA": folder})
        self.assertEqual(actual["required"], ["eng", "kor"])
        self.assertEqual(run.call_args.args[0][1:], ["--list-langs", "--tessdata-dir", "."])
        self.assertEqual(run.call_args.kwargs["cwd"], folder)

    def test_missing_database_and_disabled_ai_do_not_create_files_or_echo_secrets(self):
        before = sorted(file.relative_to(self.root).as_posix() for file in self.root.rglob("*"))
        report = self.collect()
        self.assertTrue(report["passed"], report)
        self.assertFalse(report["model_inference"])
        self.assertFalse(report["network_requests"])
        encoded = json.dumps(report)
        self.assertNotIn(self.env["OPENAI_API_KEY"], encoded)
        self.assertNotIn(str(self.root), encoded)
        self.assertEqual(sorted(file.relative_to(self.root).as_posix() for file in self.root.rglob("*")), before)

    def test_wrong_python_reports_the_required_runtime_before_other_checks(self):
        with patch("doctor.sys.version_info", (3, 11, 9)), patch("doctor.dependencies") as packages:
            report = self.collect()
        self.assertFalse(report["passed"])
        self.assertEqual([row["name"] for row in report["checks"]], ["python"])
        self.assertEqual(report["checks"][0]["required"], "3.12")
        packages.assert_not_called()

    def test_current_sqlite_is_queried_read_only_without_contract_contents(self):
        file = self.root / "existing.sqlite"
        engine = configure("sqlite:///" + file.as_posix())
        try:
            metadata.create_all(engine)
        finally:
            engine.dispose()
        with closing(sqlite3.connect(file)) as connection, connection:
            connection.execute("CREATE TABLE alembic_version(version_num TEXT)")
            connection.execute("INSERT INTO alembic_version VALUES ('0003')")
            connection.execute("INSERT INTO users VALUES(1, 'private-user-name', 'private-hash', 'admin')")
        before = hashlib.sha256(file.read_bytes()).hexdigest()
        self.env["DATABASE_URL"] = "sqlite:///" + file.as_posix()
        report = self.collect()
        self.assertTrue(report["passed"], report)
        self.assertEqual(next(check["schema"] for check in report["checks"] if check["name"] == "database"), "0003")
        self.assertNotIn("private-user-name", json.dumps(report))
        self.assertNotIn("private-hash", json.dumps(report))
        self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), before)

    def test_corrupt_database_and_escaping_frontend_asset_fail_with_safe_messages(self):
        file = self.root / "corrupt.sqlite"
        file.write_bytes(b"not a database: private-contract")
        self.env["DATABASE_URL"] = "sqlite:///" + file.as_posix()
        (self.root / "dist/index.html").write_text('<script src="../outside.js"></script>', encoding="utf-8")
        (self.root / "outside.js").write_text("// exists outside dist", encoding="utf-8")
        report = self.collect()
        self.assertFalse(report["passed"])
        errors = {check["name"] for check in report["checks"] if check["status"] == "error"}
        self.assertEqual(errors, {"frontend", "database"})
        self.assertNotIn(str(self.root), json.dumps(report))
        self.assertNotIn("private-contract", json.dumps(report))

    def test_stopped_wal_database_does_not_create_sidecars_and_active_wal_is_deferred(self):
        file = self.root / "wal.sqlite"
        engine = configure("sqlite:///" + file.as_posix())
        try:
            metadata.create_all(engine)
        finally:
            engine.dispose()
        self.env["DATABASE_URL"] = "sqlite:///" + file.as_posix()
        with closing(sqlite3.connect(file)) as connection, connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("CREATE TABLE alembic_version(version_num TEXT)")
            connection.execute("INSERT INTO alembic_version VALUES ('0003')")
        before = {path.name: path.read_bytes() for path in self.root.glob("*.sqlite*")}
        report = self.collect()
        self.assertEqual(next(row["status"] for row in report["checks"] if row["name"] == "database"), "ok")
        self.assertEqual({path.name: path.read_bytes() for path in self.root.glob("*.sqlite*")}, before)
        with closing(sqlite3.connect(file)) as connection:
            connection.execute("CREATE TABLE active_write (value TEXT)")
            connection.commit()
            active_before = {path.name: path.read_bytes() for path in self.root.glob("*.sqlite*")}
            report = self.collect()
            self.assertEqual(next(row["status"] for row in report["checks"] if row["name"] == "database"), "warn")
            self.assertEqual({path.name: path.read_bytes() for path in self.root.glob("*.sqlite*")}, active_before)

    def test_model_shards_and_local_package_versions_are_checked_without_loading(self):
        model = self.root / "model"
        model.mkdir()
        (model / "config.json").write_text("{}", encoding="utf-8")
        (model / "tokenizer.json").write_text("{}", encoding="utf-8")
        (model / "part-one.safetensors").write_bytes(b"synthetic")
        index = model / "model.safetensors.index.json"
        index.write_text(json.dumps({"weight_map": {"one": "part-one.safetensors", "two": "part-two.safetensors"}}), encoding="utf-8")
        self.env["AI_LOCAL_MODEL"] = str(model)
        (self.root / "requirements-ml.lock").write_text("torch==1.0\n", encoding="utf-8")
        with patch("doctor.metadata.version", return_value="1.0+cpu"):
            report = doctor.collect(self.root, self.env)
        self.assertFalse(report["passed"])
        self.assertEqual([check["name"] for check in report["checks"] if check["status"] == "error"], ["local_model"])
        (model / "part-two.safetensors").write_bytes(b"synthetic")
        with patch("doctor.metadata.version", return_value="1.0+cpu"):
            self.assertTrue(doctor.collect(self.root, self.env)["passed"])

    def test_postgres_credentials_are_not_reported_or_used_for_connections(self):
        self.env["DATABASE_URL"] = "postgresql://private-user:secret-password@private-host/private-db"
        report = self.collect()
        self.assertTrue(report["passed"])
        encoded = json.dumps(report)
        for secret in ("private-user", "secret-password", "private-host", "private-db"):
            self.assertNotIn(secret, encoded)

    def test_cli_failure_status_and_existing_output_are_preserved(self):
        report = {"passed": False, "checks": [{"status": "error", "detail": "가상 진단 실패"}]}
        output = self.root / "report.json"
        with patch("doctor.collect", return_value=report), patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(doctor.main(["--output", str(output)]), 1)
        before = output.read_bytes()
        self.assertEqual(json.loads(before.decode("utf-8")), report)
        with patch("doctor.collect", return_value=report), patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as failure:
                doctor.main(["--output", str(output)])
        self.assertEqual(failure.exception.code, 2)
        self.assertEqual(output.read_bytes(), before)

    def test_ocr_failure_never_echoes_executable_stderr_or_a_private_path(self):
        self.env.update(OCR_TESSERACT="fictional-tool", OCR_TESSDATA="private-language-path")
        result = __import__("subprocess").CompletedProcess([], 1, "", "synthetic-secret-do-not-echo private-language-path")
        with patch("doctor.shutil.which", return_value="fictional-tool"), patch("doctor.subprocess.run", return_value=result):
            report = self.collect(check_ocr=True)
        self.assertFalse(report["passed"])
        self.assertNotIn("private-language-path", json.dumps(report))
        self.assertNotIn("synthetic-secret-do-not-echo", json.dumps(report))

    def test_cli_emits_utf8_with_ascii_environment_and_preserves_exit_codes(self):
        root = Path(doctor.__file__).resolve().parent
        env = dict(os.environ, PYTHONIOENCODING="ascii", PYTHONUTF8="0", AI_LOCAL_MODEL="", AI_LOCAL_ADAPTER="",
                   AI_LOCAL_EMBED_MODEL="", AI_ALLOW_OPENAI="0", OPENAI_API_KEY=self.env["OPENAI_API_KEY"],
                   DATABASE_URL=self.env["DATABASE_URL"])
        command = [sys.executable, str(root / "doctor.py")]
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        normal = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=20, **flags)
        self.assertEqual(normal.returncode, 0, normal.stderr.decode("utf-8", errors="replace"))
        self.assertTrue(json.loads(normal.stdout.decode("utf-8"))["passed"])
        self.assertIn("설치 사전".encode("utf-8"), normal.stdout)
        self.assertNotIn(self.env["OPENAI_API_KEY"].encode(), normal.stdout + normal.stderr)
        output = self.root / "keep.json"
        output.write_bytes(b"existing-report")
        existing = subprocess.run([*command, "--output", str(output)], cwd=root, env=env,
                                  capture_output=True, timeout=20, **flags)
        self.assertEqual(existing.returncode, 2, existing.stderr.decode("utf-8", errors="replace"))
        self.assertIn("기존 파일".encode("utf-8"), existing.stderr)
        self.assertEqual(output.read_bytes(), b"existing-report")


if __name__ == "__main__":
    unittest.main()
