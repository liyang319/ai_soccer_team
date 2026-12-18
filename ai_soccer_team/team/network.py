import http.client
import ipaddress
import socket
import time
import webbrowser

WILDCARD_ADDRS = {"", "0", "0.0.0.0", "::", "[::]"}


def get_lan_ipv4_addresses():
    addresses = []

    def add(value):
        candidate = (value or "").strip()
        if not candidate or candidate in addresses:
            return
        try:
            parsed = ipaddress.ip_address(candidate)
        except ValueError:
            return
        if parsed.version != 4 or parsed.is_loopback or parsed.is_unspecified:
            return
        addresses.append(str(parsed))

    probe = None
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        add(probe.getsockname()[0])
    except OSError:
        pass
    finally:
        if probe is not None:
            probe.close()

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass

    return addresses


def _format_host(host):
    host = (host or "").strip()
    if host.startswith("[") and host.endswith("]"):
        return host
    if ":" in host:
        return f"[{host}]"
    return host


def describe_access(addr, port, lan_ips=None):
    normalized = (addr or "").strip()
    lan_addresses = list(lan_ips or [])

    if normalized in WILDCARD_ADDRS:
        browser_host = "[::1]" if normalized == "::" else "127.0.0.1"
        network_urls = [f"http://{ip}:{port}/" for ip in lan_addresses]
    else:
        browser_host = _format_host(normalized)
        network_urls = []

    return f"http://{browser_host}:{port}/", network_urls


def browser_probe_host(addr):
    normalized = (addr or "").strip()
    if normalized == "::":
        return "::1"
    if normalized in WILDCARD_ADDRS:
        return "127.0.0.1"
    if normalized.startswith("[") and normalized.endswith("]"):
        return normalized[1:-1]
    return normalized


def open_browser_when_ready(
    url, host, port, *, timeout=15.0, poll_interval=0.2, opener=None
):
    opener = opener or webbrowser.open
    deadline = time.monotonic() + timeout
    ready = False

    while time.monotonic() < deadline:
        connection = None
        try:
            connection = http.client.HTTPConnection(host, port, timeout=0.5)
            connection.request("GET", "/")
            response = connection.getresponse()
            response.read()
            ready = True
            break
        except (OSError, http.client.HTTPException):
            time.sleep(poll_interval)
        finally:
            if connection is not None:
                try:
                    connection.close()
                except OSError:
                    pass

    if not ready:
        return False

    try:
        opened = opener(url)
    except Exception:
        return False
    return opened is not False
