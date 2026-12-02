"""Service teardown releases client sockets even when discovery shutdown fails."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from swift_click.mywhoosh.server import Shifter, main


class ServiceLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def exercise_shutdown(self, failure=None):
        listener = MagicMock()
        listener.__aenter__ = AsyncMock(return_value=listener)
        listener.__aexit__ = AsyncMock(return_value=False)
        writer = Mock()
        shifter = Shifter()
        shifter.clients.add(writer)
        shifter.heartbeat = AsyncMock(side_effect=asyncio.CancelledError)
        discovery = Mock()
        if failure:
            getattr(discovery, failure).side_effect = OSError("discovery shutdown failed")
        args = SimpleNamespace(ip="127.0.0.1", port=8080, web_port=8765)
        with patch("swift_click.mywhoosh.server.asyncio.start_server", new=AsyncMock(return_value=listener)), \
                patch("swift_click.mywhoosh.server.Zeroconf", return_value=discovery):
            with self.assertRaises(OSError if failure else asyncio.CancelledError):
                await main(args, shifter=shifter, controller=Mock())
        writer.close.assert_called_once()
        discovery.close.assert_called_once()
        self.assertEqual(listener.__aexit__.await_count, 2)

    async def test_cancel_closes_clients_and_listeners(self):
        await self.exercise_shutdown()

    async def test_unregister_failure_still_closes_clients_and_listeners(self):
        await self.exercise_shutdown("unregister_service")

    async def test_discovery_close_failure_still_closes_clients_and_listeners(self):
        await self.exercise_shutdown("close")
