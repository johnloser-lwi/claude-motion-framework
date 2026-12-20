#!/usr/bin/env python3
"""Lets http://motionreview.localhost/ open Motion Review with no port number.

macOS (launchd) listens on the standard web port of this Mac only, 127.0.0.1:80 and [::1]:80,
and starts this helper on the first visit. The helper passes each connection on to the running
Motion Review server, whatever port it is on. Nothing is reachable from the network.
Installed and removed by `review_server.py --install-address` / `--remove-address`.
"""
import asyncio
import ctypes
import json
import os
import socket
from pathlib import Path

HOME = Path(os.environ.get("MOTION_REVIEW_HOME",
                           Path.home() / "Library/Application Support/Motion Kit/Review Server"))
PAGE = (b"<!doctype html><meta charset=utf-8><title>Motion Review</title>"
        b"<body style='background:#000;color:#eee;font:16px system-ui;text-align:center;padding:20vh 24px'>"
        b"<h1 style='font-size:20px'>Motion Review is not running</h1>"
        b"<p style='color:#aaa'>Open Motion Review from Spotlight, then reload this page.</p>")
NOT_RUNNING = (b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/html; charset=utf-8\r\n"
               b"Cache-Control: no-store\r\nConnection: close\r\nContent-Length: "
               + str(len(PAGE)).encode() + b"\r\n\r\n" + PAGE)


def launchd_sockets(name=b"Listeners"):
    """The listening sockets launchd opened for this helper (see the Sockets key of its plist)."""
    libc = ctypes.CDLL(None, use_errno=True)
    fds, count = ctypes.POINTER(ctypes.c_int)(), ctypes.c_size_t()
    error = libc.launch_activate_socket(name, ctypes.byref(fds), ctypes.byref(count))
    if error:
        raise OSError(error, os.strerror(error))
    sockets = [socket.socket(fileno=fds[i]) for i in range(count.value)]
    libc.free(fds)
    return sockets


def server_port():
    return int(json.loads((HOME / "runtime.json").read_text())["port"])


async def copy(reader, writer):
    """Passes bytes one way until either side closes."""
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except OSError:
        pass
    finally:
        writer.close()


async def forward(client_reader, client_writer):
    try:
        server_reader, server_writer = await asyncio.open_connection("127.0.0.1", server_port())
    except (OSError, ValueError, KeyError, TypeError):
        try:  # read the request first, so the browser shows the page instead of a reset
            await asyncio.wait_for(client_reader.read(65536), 2)
            client_writer.write(NOT_RUNNING)
            await client_writer.drain()
        except (OSError, asyncio.TimeoutError):
            pass
        client_writer.close()
        return
    await asyncio.gather(copy(client_reader, server_writer), copy(server_reader, client_writer))


async def main():
    servers = [await asyncio.start_server(forward, sock=sock) for sock in launchd_sockets()]
    await asyncio.gather(*(server.serve_forever() for server in servers))


if __name__ == "__main__":
    asyncio.run(main())
