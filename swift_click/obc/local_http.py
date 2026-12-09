"""Loopback control panel with explicit browser-origin and request boundaries."""
import asyncio
import json

from swift_click.core.paths import resource
from swift_click.core.settings import ACTIONS


class RequestError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def parse_request(header, port):
    lines = header.decode("ascii").split("\r\n")
    method, path, version = lines[0].split()
    if version not in ("HTTP/1.0", "HTTP/1.1") or method not in ("GET", "POST"):
        raise RequestError("400 Bad Request", "Unsupported request")
    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        if key in headers:
            raise RequestError("400 Bad Request", "Duplicate header")
        headers[key] = value.strip()
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if port == 80:
        hosts.update(("127.0.0.1", "localhost"))
    host = headers.get("host", "").lower()
    if host not in hosts:
        raise RequestError("403 Forbidden", "Use the local Swift Click address")
    origin = headers.get("origin")
    if origin is not None and origin.lower() != "http://" + host:
        raise RequestError("403 Forbidden", "Cross-origin requests are not allowed")
    if headers.get("sec-fetch-site", "none") not in ("none", "same-origin"):
        raise RequestError("403 Forbidden", "Cross-origin requests are not allowed")
    if "transfer-encoding" in headers:
        raise RequestError("400 Bad Request", "Transfer encoding is not supported")
    length = int(headers.get("content-length", "0"))
    if not 0 <= length <= 16384:
        raise RequestError("413 Content Too Large", "Request too large")
    return method, path, length


async def dispatch(method, path, raw, shifter, controller):
    if method == "GET" and path == "/":
        return "200 OK", "text/html; charset=utf-8", resource("panel.html").read_text(encoding="utf8")
    if method == "GET" and path == "/status":
        return "200 OK", "application/json", json.dumps({"clients": len(shifter.clients),
            "apps": shifter.connected_apps(), "bluetooth": controller.status()})
    if method != "POST":
        raise RequestError("404 Not Found", "Not found")
    if path == "/action":
        data = json.loads(raw)
        action = data.get("action") if isinstance(data, dict) else None
        if not isinstance(action, str) or action not in ACTIONS:
            raise RequestError("400 Bad Request", "Unknown action")
        button = ACTIONS[action][0]
        if button is None:
            result = {"ok": False}
        elif shifter.supports(button) is False:
            raise RequestError("400 Bad Request", "Command not supported by the connected app")
        else:
            result = {"ok": await shifter.shift(button)}
    elif path == "/ble/scan":
        result = await controller.scan()
    elif path == "/ble/config":
        controller.save(json.loads(raw))
        result = {"ok": True}
    elif path == "/ble/connect":
        controller.start()
        result = {"ok": True}
    elif path == "/ble/disconnect":
        await controller.stop()
        result = {"ok": True}
    elif path in ("/up", "/down"):
        ok = await shifter.shift(1 if path == "/up" else 2)
        return "200 OK", "text/plain; charset=utf-8", "Command sent · check the gear in the app." if ok else "No client connected."
    else:
        raise RequestError("404 Not Found", "Not found")
    return "200 OK", "application/json", json.dumps(result)


async def serve_request(reader, writer, shifter, controller):
    try:
        try:
            header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 3)
            if len(header) > 16384:
                raise RequestError("431 Request Header Fields Too Large", "Headers too large")
            port = writer.get_extra_info("sockname")[1]
            method, path, length = parse_request(header, port)
            raw = await asyncio.wait_for(reader.readexactly(length), 3) if length else b"{}"
            status, content_type, body = await dispatch(method, path, raw, shifter, controller)
        except RequestError as exc:
            status, content_type, body = exc.status, "application/json", json.dumps({"error": str(exc)})
        except (ValueError, TypeError, RecursionError, asyncio.IncompleteReadError):
            status, content_type, body = "400 Bad Request", "application/json", json.dumps({"error": "Invalid request"})
        except (TimeoutError, asyncio.LimitOverrunError):
            status, content_type, body = "408 Request Timeout", "application/json", json.dumps({"error": "Request incomplete"})
        except (OSError, RuntimeError):
            status, content_type, body = "503 Service Unavailable", "application/json", json.dumps({"error": "The operation could not be completed"})
        payload = body.encode("utf8")
        response = (f"HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {len(payload)}\r\n"
                    "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
                    "Content-Security-Policy: frame-ancestors 'none'\r\nConnection: close\r\n\r\n")
        writer.write(response.encode("ascii") + payload)
        await asyncio.wait_for(writer.drain(), 3)
    except (TimeoutError, OSError):
        pass
    finally:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), 3)
        except (TimeoutError, OSError):
            pass
