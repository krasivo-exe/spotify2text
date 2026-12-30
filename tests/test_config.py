"""Tests for spotify2text.config."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from spotify2text.config import load_credentials, parse_dotenv_file


class TestConfig(unittest.TestCase):
    def test_parse_dotenv_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                "\n".join(
                    [
                        "# Comment line",
                        'SPOTIFY_CLIENT_ID="cid_from_dotenv"',
                        "export SPOTIFY_CLIENT_SECRET='csec_from_dotenv'",
                        "SPOTIFY_ACCESS_TOKEN=tok_inline # trailing comment",
                        "EMPTY_KEY=",
                    ]
                ),
                encoding="utf-8",
            )
            parsed = parse_dotenv_file(env_file)
            self.assertEqual(parsed["SPOTIFY_CLIENT_ID"], "cid_from_dotenv")
            self.assertEqual(parsed["SPOTIFY_CLIENT_SECRET"], "csec_from_dotenv")
            self.assertEqual(parsed["SPOTIFY_ACCESS_TOKEN"], "tok_inline")
            self.assertNotIn("EMPTY_KEY", parsed)

    def test_credential_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "project"
            work_dir.mkdir()
            user_cfg = Path(tmp) / "user_config.json"

            user_cfg.write_text(
                json.dumps(
                    {
                        "client_id": "from_user_cfg",
                        "client_secret": "secret_user_cfg",
                        "access_token": "tok_user_cfg",
                    }
                ),
                encoding="utf-8",
            )
            (work_dir / ".spotify2text.json").write_text(
                json.dumps({"client_id": "from_local_json", "client_secret": "secret_local_json"}),
                encoding="utf-8",
            )
            (work_dir / ".env").write_text("SPOTIFY_CLIENT_ID=from_dotenv\n", encoding="utf-8")

            with mock.patch.dict(os.environ, {"SPOTIFY_CLIENT_SECRET": "from_env"}, clear=True):
                creds = load_credentials(
                    access_token="from_cli",
                    cwd=work_dir,
                    user_config_path=user_cfg,
                )

            self.assertEqual(creds.access_token, "from_cli")  # CLI beats user_cfg
            self.assertEqual(creds.client_secret, "from_env")  # env beats local json & user_cfg
            self.assertEqual(creds.client_id, "from_dotenv")  # .env beats local json & user_cfg
            self.assertTrue(creds.has_credentials)


if __name__ == "__main__":
    unittest.main()
