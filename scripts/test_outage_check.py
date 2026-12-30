"""Refusal cases must never need a database, Docker or application credentials."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

if __package__:
    from . import outage_check
else:
    import outage_check


class OutageGuardTests(unittest.TestCase):
    def setUp(self):
        self.target = dict(
            host="127.0.0.1",
            port=55432,
            database="fb_outage_123",
            username="postgres",
            query={},
        )
        self.runtime = MagicMock(local=True)
        self.runtime.engine.url = SimpleNamespace(**self.target)
        self.runtime.database_url.return_value = SimpleNamespace(**self.target)
        self.connection = (
            self.runtime.engine.connect.return_value.__enter__.return_value
        )
        self.row = self.connection.exec_driver_sql.return_value.one
        self.row.return_value = ("fb_outage_123", "456")

    def verify(self):
        outage_check.verify_target(self.runtime, "fb_outage_123", 55432, "456")

    def test_only_one_local_docker_binding(self):
        self.assertEqual(outage_check.published_port("127.0.0.1:55432\n"), 55432)
        for binding in (
            "",
            "0.0.0.0:55432",
            "127.0.0.1:0",
            "127.0.0.1:65536",
            "127.0.0.1:55432\n127.0.0.1:55433",
        ):
            with self.subTest(binding=binding), self.assertRaises(RuntimeError):
                outage_check.published_port(binding)

    def test_cloud_and_non_probe_database_are_refused_before_connecting(self):
        self.runtime.local = False
        with self.assertRaises(RuntimeError):
            self.verify()
        self.runtime.local = True
        with self.assertRaises(RuntimeError):
            outage_check.verify_target(self.runtime, "demo", 55432, "456")
        self.runtime.engine.connect.assert_not_called()

    def test_both_target_urls_must_match_before_connecting(self):
        for url in (self.runtime.engine.url, self.runtime.database_url.return_value):
            for field, value in dict(
                host="example.invalid",
                port=55433,
                database="demo",
                username="other",
                query={"host": "example.invalid"},
            ).items():
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    setattr(url, field, value)
                    self.verify()
                setattr(url, field, self.target[field])
        self.runtime.engine.connect.assert_not_called()

    def test_correct_address_but_wrong_database_or_server(self):
        for actual in [("demo", "456"), ("fb_outage_123", "789")]:
            self.row.return_value = actual
            with self.subTest(actual=actual), self.assertRaises(RuntimeError):
                self.verify()

    def test_isolated_target(self):
        self.verify()
        self.runtime.database_url.assert_called_once_with(direct=True)
        self.row.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
