import atexit
import os
import tempfile
import threading
import time
import uuid

from django.contrib.staticfiles.management.commands.runserver import (
    Command as StaticfilesRunserverCommand,
)

from team.network import (
    WILDCARD_ADDRS,
    browser_probe_host,
    describe_access,
    get_lan_ipv4_addresses,
    open_browser_when_ready,
)

READY_FILE_ENV = "SOCCER_RUNSERVER_READY_FILE"


class Command(StaticfilesRunserverCommand):
    default_addr = "0.0.0.0"
    help = "启动开发服务器（默认监听所有网卡），打印局域网地址并自动打开浏览器。"

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            "--no-browser",
            action="store_true",
            dest="no_browser",
            help="启动后不要自动打开本机浏览器。",
        )

    def handle(self, *args, **options):
        self.open_browser_enabled = not options.get("no_browser", False)
        self._ready_file = None
        self._direct_open_on_bind = False
        super().handle(*args, **options)

    def run(self, **options):
        use_reloader = options["use_reloader"]
        is_reloader_child = os.environ.get("RUN_MAIN") == "true"

        if is_reloader_child:
            self._ready_file = os.environ.get(READY_FILE_ENV)
            super().run(**options)
            return

        if self.open_browser_enabled and use_reloader:
            ready_file = os.path.join(
                tempfile.gettempdir(),
                f"soccer-runserver-{os.getpid()}-{uuid.uuid4().hex}.ready",
            )
            os.environ[READY_FILE_ENV] = ready_file
            atexit.register(self._cleanup_ready_file, ready_file)
            watcher = threading.Thread(
                target=self._wait_for_ready_and_open,
                args=(ready_file,),
                name="open-browser-after-bind",
                daemon=True,
            )
            watcher.start()
        else:
            self._direct_open_on_bind = self.open_browser_enabled and not use_reloader

        super().run(**options)

    def on_bind(self, server_port):
        super().on_bind(server_port)
        browser_url, network_urls = describe_access(
            self.addr, server_port, get_lan_ipv4_addresses()
        )

        if self.addr in WILDCARD_ADDRS:
            self.stdout.write(self.style.SUCCESS(f"本地访问：{browser_url}"))
            if network_urls:
                self.stdout.write(
                    self.style.SUCCESS("局域网访问（同一网络的其他设备）：")
                )
                for url in network_urls:
                    self.stdout.write(f"  {url}")
            else:
                self.stdout.write(
                    self.style.WARNING(
                        "未检测到可用的局域网 IPv4 地址，请检查网络连接。"
                    )
                )

        if self._ready_file:
            try:
                with open(self._ready_file, "w", encoding="utf-8") as handle:
                    handle.write(str(server_port))
            except OSError:
                pass
        elif self._direct_open_on_bind:
            opener_thread = threading.Thread(
                target=self._open_browser,
                args=(browser_url, browser_probe_host(self.addr), server_port, 5.0),
                name="open-browser",
                daemon=True,
            )
            opener_thread.start()

    def _wait_for_ready_and_open(self, ready_file):
        deadline = time.monotonic() + 25.0
        port = None
        while time.monotonic() < deadline:
            if os.path.exists(ready_file):
                try:
                    with open(ready_file, encoding="utf-8") as handle:
                        content = handle.read().strip()
                except OSError:
                    content = ""
                if content.isdigit():
                    port = int(content)
                    break
            time.sleep(0.15)

        if port is None:
            return
        browser_url, _ = describe_access(self.addr, port, [])
        self._open_browser(browser_url, browser_probe_host(self.addr), port, 5.0)

    def _open_browser(self, url, host, port, timeout):
        opened = open_browser_when_ready(
            url, host, port, timeout=timeout, poll_interval=0.1
        )
        if not opened:
            self.stderr.write(f"未能自动打开浏览器，请手动访问 {url}")

    @staticmethod
    def _cleanup_ready_file(path):
        try:
            os.remove(path)
        except OSError:
            pass
