"""On-demand HTTPS listener for devices on the Mac's private network."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import tempfile
import threading
import time
from http.cookies import SimpleCookie


def addresses():
    found = []
    for n in range(8):
        result = subprocess.run(["/usr/sbin/ipconfig", "getifaddr", f"en{n}"],
                                text=True, capture_output=True)
        if result.returncode == 0:
            addr = ipaddress.ip_address(result.stdout.strip())
            if addr.is_private and not addr.is_loopback and not addr.is_link_local:
                found.append(str(addr))
    return found


def certificate(home, address):
    folder = home / "devices"
    folder.mkdir(mode=0o700, exist_ok=True)
    cert, key = (folder / f"{address}.{ext}" for ext in ("crt", "key"))
    if not cert.exists() or not key.exists() or time.time()-cert.stat().st_mtime > 80*86400:
        with tempfile.TemporaryDirectory(dir=folder) as stage:
            stage = Path(stage)
            config = stage / "openssl.cnf"
            config.write_text("[req]\nprompt=no\ndistinguished_name=name\nx509_extensions=ext\n"
                              "[name]\nCN=Motion Review\n[ext]\nbasicConstraints=critical,CA:FALSE\n"
                              f"extendedKeyUsage=serverAuth\nsubjectAltName=IP:{address}\n")
            subprocess.run(["/usr/bin/openssl", "req", "-newkey", "rsa:2048", "-nodes", "-x509",
                            "-sha256", "-days", "90", "-config", str(config), "-out", str(stage/"crt"),
                            "-keyout", str(stage/"key")], capture_output=True, check=True)
            (stage/"key").chmod(0o600)
            os.replace(stage/"key", key)
            os.replace(stage/"crt", cert)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
    return ctx, fingerprint


class Devices:
    def __init__(self, home, server):
        self.home = home
        self.parent = server
        self.lock = threading.RLock()
        self.listener = None
        self.sessions = {}
        self.ticket = None
        self.deadline = 0

    def stop(self):
        with self.lock:
            old, self.listener = self.listener, None
            self.sessions.clear()
            self.ticket = None
        if old:
            old.shutdown()
            old.server_close()
        return {"active": False}

    def status(self):
        with self.lock:
            return dict(active=bool(self.listener), paired=sum(t>time.monotonic() for t in self.sessions.values()))

    def invite(self):
        with self.lock:
            if not self.listener:
                candidates = addresses()
                if not candidates:
                    raise ValueError("No private Wi-Fi or Ethernet address found on this Mac.")
                addr = candidates[0]
                context, self.fingerprint = certificate(self.home, addr)
                parent = self.parent
                class SecureServer(type(parent)):
                    def process_request_thread(self, request, client_address):
                        try:
                            request.settimeout(20)
                            stream = context.wrap_socket(request, server_side=True)
                        except OSError:
                            request.close()
                            return
                        super().process_request_thread(stream, client_address)
                listener = SecureServer((addr, 0), parent.RequestHandlerClass)
                listener.registry = parent.registry
                listener.devices = self
                listener.remote = True
                listener.origin = f"https://{addr}:{listener.server_port}"
                self.listener = listener
                threading.Thread(target=listener.serve_forever, daemon=True).start()
            self.ticket = secrets.token_urlsafe(32)
            self.deadline = time.monotonic()+600
            return dict(url=self.listener.origin+"/#pair="+self.ticket, fingerprint=self.fingerprint)

    def authorize(self, handler, path, method, ui):
        with self.lock:
            if handler.server is not self.listener:
                handler.fail(403, "Sharing ended")
            elif path == "/api/pair" and method == "POST":
                body = handler.body_json()
                ticket = str(body.get("ticket", "")) if isinstance(body, dict) else ""
                if not self.ticket or time.monotonic() >= self.deadline or not secrets.compare_digest(ticket.encode(), self.ticket.encode()):
                    handler.fail(403, "Request a fresh link on the Mac.")
                else:
                    self.ticket = None
                    sid = secrets.token_urlsafe(32)
                    self.sessions[sid] = time.monotonic()+43200
                    handler.send_response(204)
                    handler.send_header("Set-Cookie", f"__Host-review={sid}; Max-Age=43200; Path=/; HttpOnly; Secure; SameSite=Strict")
                    handler.send_header("Cache-Control","no-store")
                    handler.end_headers()
            elif path == "/" and method == "GET":
                handler.send_file(ui / "pair.html", "text/html; charset=utf-8")
            else:
                cookies = SimpleCookie(handler.headers.get("Cookie", ""))
                sid = cookies.get("__Host-review")
                if sid and self.sessions.get(sid.value,0)>time.monotonic():
                    return True
                handler.fail(403, "A link from the Mac is required.")
            return False
