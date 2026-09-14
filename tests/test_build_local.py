from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts.build_local import artifact_name


class BuildNameTests(unittest.TestCase):
    @patch("scripts.build_local.platform.machine", return_value="AMD64")
    @patch("scripts.build_local.platform.system", return_value="Windows")
    def test_windows_name(self, _system, _machine) -> None:
        self.assertEqual(artifact_name(), "ucas-sign-in-windows-x86_64.exe")

    @patch("scripts.build_local.platform.machine", return_value="arm64")
    @patch("scripts.build_local.platform.system", return_value="Darwin")
    def test_macos_name(self, _system, _machine) -> None:
        self.assertEqual(artifact_name(), "ucas-sign-in-macos-arm64")

    @patch("scripts.build_local.platform.machine", return_value="x86_64")
    @patch("scripts.build_local.platform.system", return_value="Linux")
    def test_linux_name(self, _system, _machine) -> None:
        self.assertEqual(artifact_name(), "ucas-sign-in-linux-x86_64")


if __name__ == "__main__":
    unittest.main()
