import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from django.contrib.staticfiles.management.commands.runserver import (
    Command as StaticfilesRunserverCommand,
)
from django.test import SimpleTestCase

from team.management.commands.runserver import Command
from team.network import (
    browser_probe_host,
    describe_access,
    get_lan_ipv4_addresses,
    open_browser_when_ready,
)


class _OkHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


class DescribeAccessTests(SimpleTestCase):
    def test_wildcard_bind_returns_local_browser_url_and_lan_urls(self):
        for addr in ("0.0.0.0", "", "0"):
            with self.subTest(addr=addr):
                browser_url, network_urls = describe_access(
                    addr, 8000, ["192.168.1.5", "10.0.0.8"]
                )
                self.assertEqual(browser_url, "http://127.0.0.1:8000/")
                self.assertEqual(
                    network_urls,
                    ["http://192.168.1.5:8000/", "http://10.0.0.8:8000/"],
                )

    def test_ipv6_wildcard_uses_ipv6_localhost(self):
        browser_url, network_urls = describe_access("::", 8000, ["192.168.1.5"])
        self.assertEqual(browser_url, "http://[::1]:8000/")
        self.assertEqual(network_urls, ["http://192.168.1.5:8000/"])

    def test_specific_bind_uses_that_address_only(self):
        self.assertEqual(
            describe_access("127.0.0.1", 8000, ["192.168.1.5"]),
            ("http://127.0.0.1:8000/", []),
        )
        self.assertEqual(
            describe_access("192.168.1.5", 8000, ["192.168.1.5"]),
            ("http://192.168.1.5:8000/", []),
        )
        self.assertEqual(
            describe_access("::1", 8000, ["192.168.1.5"]),
            ("http://[::1]:8000/", []),
        )

    def test_browser_probe_host(self):
        self.assertEqual(browser_probe_host("0.0.0.0"), "127.0.0.1")
        self.assertEqual(browser_probe_host(""), "127.0.0.1")
        self.assertEqual(browser_probe_host("::"), "::1")
        self.assertEqual(browser_probe_host("[::1]"), "::1")
        self.assertEqual(browser_probe_host("192.168.1.5"), "192.168.1.5")

    def test_lan_addresses_exclude_loopback(self):
        for address in get_lan_ipv4_addresses():
            self.assertFalse(address.startswith("127."))
            self.assertNotEqual(address, "0.0.0.0")


class OpenBrowserWhenReadyTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = HTTPServer(("127.0.0.1", 0), _OkHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        super().tearDownClass()

    def test_opens_browser_after_http_probe_succeeds(self):
        url = f"http://127.0.0.1:{self.port}/"
        calls = []

        def opener(target):
            calls.append(target)
            return True

        result = open_browser_when_ready(
            url,
            "127.0.0.1",
            self.port,
            timeout=3.0,
            poll_interval=0.05,
            opener=opener,
        )
        self.assertTrue(result)
        self.assertEqual(calls, [url])

    def test_opener_failure_returns_false(self):
        def broken_opener(target):
            raise RuntimeError("no browser")

        result = open_browser_when_ready(
            f"http://127.0.0.1:{self.port}/",
            "127.0.0.1",
            self.port,
            timeout=1.0,
            poll_interval=0.05,
            opener=broken_opener,
        )
        self.assertFalse(result)

    def test_timeout_does_not_call_opener(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        unused_port = sock.getsockname()[1]
        sock.close()
        calls = []

        result = open_browser_when_ready(
            f"http://127.0.0.1:{unused_port}/",
            "127.0.0.1",
            unused_port,
            timeout=0.2,
            poll_interval=0.05,
            opener=calls.append,
        )
        self.assertFalse(result)
        self.assertEqual(calls, [])


class RunserverCommandTests(SimpleTestCase):
    def test_command_extends_staticfiles_runserver(self):
        self.assertTrue(
            issubclass(Command, StaticfilesRunserverCommand)
        )
        self.assertEqual(Command.default_addr, "0.0.0.0")

    def test_parser_supports_no_browser_and_keeps_defaults(self):
        parser = Command().create_parser("manage.py", "runserver")
        options = vars(parser.parse_args(["--no-browser"]))
        self.assertEqual(Command.default_addr, "0.0.0.0")
        self.assertIsNone(options["addrport"])
        self.assertTrue(options["use_reloader"])
        self.assertTrue(options["use_static_handler"])
        self.assertTrue(options["no_browser"])

        options = vars(
            parser.parse_args(["--noreload", "9100", "--no-browser"])
        )
        self.assertEqual(options["addrport"], "9100")
        self.assertFalse(options["use_reloader"])
        self.assertTrue(options["no_browser"])
