"""Exercise the actual loopback HTTP handler with real local socket connections."""
import asyncio
import unittest
from unittest.mock import AsyncMock, Mock

from swift_click.obc.local_http import serve_request


class LocalHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.controller = Mock()
        self.controller.status.return_value = {"connected": False}
        self.controller.scan = AsyncMock(return_value=[])
        self.shifter = Mock(clients=set(), app_info={})
        self.shifter.connected_apps.return_value = []
        self.shifter.supports.return_value = True
        self.shifter.shift = AsyncMock(return_value=True)
        self.server = await asyncio.start_server(
            lambda reader, writer: serve_request(reader, writer, self.shifter, self.controller), "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def request(self, path="/status", *, method="GET", headers=None, body=b"", host=None):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        host = host or f"127.0.0.1:{self.port}"
        lines = [f"{method} {path} HTTP/1.1", f"Host: {host}", f"Content-Length: {len(body)}", *(headers or [])]
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
        await writer.drain()
        result = await asyncio.wait_for(reader.read(), 4)
        writer.close()
        await writer.wait_closed()
        return result

    async def test_status_and_same_origin_action_work(self):
        self.assertIn(b'200 OK', await self.request())
        response = await self.request("/action", method="POST", body=b'{"action":"shift_up"}',
            headers=[f"Origin: http://127.0.0.1:{self.port}", "Sec-Fetch-Site: same-origin"])
        self.assertIn(b'200 OK', response)
        self.shifter.shift.assert_awaited_once_with(1)

    async def test_cross_origin_requests_cannot_read_or_write(self):
        for path, method in (("/status", "GET"), ("/ble/config", "POST"), ("/up", "POST")):
            response = await self.request(path, method=method, headers=["Origin: https://example.com"])
            self.assertIn(b'403 Forbidden', response)
        self.controller.save.assert_not_called()
        self.shifter.shift.assert_not_awaited()

    async def test_rebinding_and_cross_site_forms_are_refused(self):
        self.assertIn(b'403 Forbidden', await self.request(host=f"attacker.example:{self.port}"))
        self.assertIn(b'403 Forbidden', await self.request("/up", method="POST", headers=["Sec-Fetch-Site: cross-site"]))
        self.assertIn(b'403 Forbidden', await self.request("/up", method="POST", headers=["Origin: null"]))
        self.shifter.shift.assert_not_awaited()

    async def test_invalid_input_returns_an_error_without_dispatch(self):
        for body in (b'[]', b'{bad', b'{"action":[]}', b'{"action":"missing"}'):
            self.assertIn(b'400 Bad Request', await self.request("/action", method="POST", body=body))
        self.assertIn(b'400 Bad Request', await self.request(headers=["Content-Length: 8"]))
        self.assertIn(b'413 Content Too Large', await self.request(body=b'x' * 16385))
        self.shifter.shift.assert_not_awaited()

    async def test_failed_save_returns_error_and_status_remains_available(self):
        self.controller.save.side_effect = OSError("disk full")
        self.assertIn(b'503 Service Unavailable', await self.request("/ble/config", method="POST", body=b'{}'))
        self.assertIn(b'200 OK', await self.request())
