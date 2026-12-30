"""A small public-network-only browser proxy. DNS results are pinned per connection."""
import ipaddress
import select
import socket
import socketserver
from urllib.parse import urlsplit


def public_addresses(host, port):
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('Private, internal, and reserved network addresses are not allowed.')
    return addresses


def validate_url(url):
    if len(url) > 2048 or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise ValueError('Enter a valid URL of at most 2048 characters.')
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
        raise ValueError('Use a complete http:// or https:// URL without credentials.')
    if p.port not in (None, 80, 443):
        raise ValueError('Only standard website ports (80 and 443) are supported.')
    public_addresses(p.hostname, p.port or (443 if p.scheme == 'https' else 80))
    return url


class ProxyHandler(socketserver.StreamRequestHandler):
    def handle(self):
        upstream = None
        try:
            self.connection.settimeout(20)
            line = self.rfile.readline(8193).decode('latin1').strip()
            method, target, version = line.split(' ')
            headers = []
            for _ in range(100):
                header = self.rfile.readline(8193)
                if header in (b'\r\n', b'\n', b''):
                    break
                if len(header) > 8192:
                    raise ValueError('Header too long')
                headers.append(header)
            if method == 'CONNECT':
                p = urlsplit('https://' + target)
                host, port = p.hostname, p.port or 443
            else:
                p = urlsplit(target)
                if p.scheme != 'http' or p.username or p.password:
                    raise ValueError('Unsupported proxy target')
                host, port = p.hostname, p.port or 80
            if not host or port not in (80, 443):
                raise ValueError('Unsupported port')
            addresses = public_addresses(host, port)
            family, kind, proto, _, address = addresses[0]
            upstream = socket.socket(family, kind, proto)
            upstream.settimeout(20)
            upstream.connect(address)  # Never re-resolve the validated hostname.
            if method == 'CONNECT':
                self.connection.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
            else:
                path = (p.path or '/') + ('?' + p.query if p.query else '')
                safe_headers = [h for h in headers if not h.lower().startswith((b'proxy-', b'connection:'))]
                upstream.sendall(f'{method} {path} HTTP/1.1\r\n'.encode() + b''.join(safe_headers) + b'Connection: close\r\n\r\n')
            for _ in range(6000):
                ready, _, _ = select.select([self.connection, upstream], [], [], 20)
                if not ready:
                    break
                for source in ready:
                    data = source.recv(65536)
                    if not data:
                        return
                    (upstream if source is self.connection else self.connection).sendall(data)
        except (ValueError, OSError):
            try:
                self.connection.sendall(b'HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
            except OSError:
                pass
        finally:
            if upstream:
                upstream.close()


class PublicProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


PublicProxy.RequestHandlerClass = ProxyHandler
