"""Construção segura de argv para `su -c` em core.android_bridge.

O modo root antigo usava `subprocess.list2cmdline(cmd)` dentro de `su -c`,
o que deixava metacaracteres de shell nos argumentos. Os testes garantem
que cada argumento é citado e que o caminho privilegiado usa argv de lista.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import android_bridge as ab


class SuArgvTests(unittest.TestCase):
    def test_build_su_argv_quotes_metacharacters(self) -> None:
        argv = ab.build_su_argv(
            "/data/adb/magisk/magisk", ["sh", "-c", "echo a; rm -rf /tmp/x"]
        )
        self.assertEqual(argv[:2], ["/data/adb/magisk/magisk", "-c"])
        self.assertIn(";", argv[2])
        self.assertIn("'", argv[2])
        # O comando perigoso fica dentro da citação do argumento, sem virar shell.
        self.assertIn("'echo a; rm -rf /tmp/x'", argv[2])

    def test_empty_command_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ab.build_su_argv("su", [])

    def test_nul_argument_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ab.build_su_argv("su", ["tool", "bad\x00arg"])

    def test_root_path_uses_quoted_argv(self) -> None:
        fake = mock.Mock(returncode=0, stdout="ok\n", stderr="")
        with (
            mock.patch.object(ab, "is_android", lambda: True),
            mock.patch.object(ab, "has_root", lambda: True),
            mock.patch.object(
                ab, "root_status", lambda: {"su_path": "/data/adb/magisk/magisk"}
            ),
            mock.patch.object(ab.subprocess, "run", return_value=fake) as run,
        ):
            ab.run_privileged(
                ["sh", "-c", "echo a; rm -rf /tmp/x"], prefer="su"
            )
            argv = run.call_args.args[0]
            self.assertEqual(argv[0], "/data/adb/magisk/magisk")
            self.assertEqual(argv[1], "-c")
            self.assertIn("'echo a; rm -rf /tmp/x'", argv[2])

    def test_non_root_fallback_keeps_plain_argv(self) -> None:
        fake = mock.Mock(returncode=0, stdout="ok", stderr="")
        with (
            mock.patch.object(ab, "is_android", lambda: False),
            mock.patch.object(ab.subprocess, "run", return_value=fake) as run,
        ):
            ab.run_privileged(["echo", "ok"], prefer="su")
            argv = run.call_args.args[0]
            self.assertEqual(argv, ["echo", "ok"])


if __name__ == "__main__":
    unittest.main()
