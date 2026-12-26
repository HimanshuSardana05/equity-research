"""A run NSE refuses keeps the last good list, and never publishes an empty site. Run: python -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import run  # noqa: E402
import universe  # noqa: E402


class Universe(unittest.TestCase):
    def test_refused_download_uses_the_committed_list(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(universe, "SITE_DATA", Path(d)), \
                mock.patch.object(universe.requests, "get", side_effect=OSError("403")):
            self.assertGreater(len(universe.refresh_universe()), 400)
            self.assertTrue((Path(d) / "universe.json").exists())

    def test_an_empty_list_stops_the_run(self):
        with mock.patch.object(run, "refresh_universe", return_value=[]), mock.patch.object(run, "build_all") as build, \
                mock.patch.object(sys, "argv", ["run.py", "daily"]):
            with self.assertRaises(SystemExit) as e:
                run.main()
        self.assertNotIn(e.exception.code, (0, None))
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
