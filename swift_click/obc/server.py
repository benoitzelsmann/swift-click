"""OpenBikeControl network service for trainer apps, with a local status panel.

Two announcements are possible, one at a time: OpenBikeControl's own mDNS service
(MyWhoosh, Incyclist and others) or Wahoo Direct Connect (TrainingPeaks Virtual)."""
import argparse
import asyncio
import errno
import logging
import socket
import subprocess
import sys
import time
import uuid

from zeroconf import IPVersion, ServiceInfo, Zeroconf

from swift_click.ble.controller import Controller
from swift_click.obc.apps import KNOWN_APPS, MAX_TEXT, SERVICE_UUID, accepts, app_info, display_name

LOG = logging.getLogger("swift_click")
SERVICE = "_openbikecontrol._tcp.local."
OPENBIKECONTROL, DIRECT_CONNECT = "openbikecontrol", "direct_connect"
SERVICES = (OPENBIKECONTROL, DIRECT_CONNECT)
DEFAULT_PORT = 8080
# Direct Connect devices usually listen on 36866; another free port is announced if it is taken.
DEFAULT_PORTS = {OPENBIKECONTROL: DEFAULT_PORT, DIRECT_CONNECT: 36866}
# The service is open to the local network without authentication: bound the
# number of sockets a neighbour can hold open.
MAX_CLIENTS = 8
# A client must name itself (0x04 application information) this soon after connecting.
# MyWhoosh does so within milliseconds; silent sockets would otherwise hold a slot.
IDENTIFY_TIMEOUT = 10


def advertised_hostname():
    host = socket.gethostname().rstrip(".")
    if sys.platform == "darwin":
        try:
            host = subprocess.check_output(["/usr/sbin/scutil", "--get", "LocalHostName"],
                                           text=True, timeout=2).strip()
        except (OSError, subprocess.SubprocessError):
            host = host.split(".")[0]
    return host if host.lower().endswith(".local") else host + ".local"


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 9))  # Route selection only; no packet is sent.
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Shifter:
    def __init__(self, *, frame_timeout=5, identify_timeout=None):
        self.clients = set()
        self.joined = {}
        self.identify_timeout = IDENTIFY_TIMEOUT if identify_timeout is None else identify_timeout
        self.app_info = {}
        self.locks = {}
        self.write_lock = asyncio.Lock()
        self.generation = 0
        self.last_error = ""
        self.last_sent = None
        self.last_received = None
        self.frame_timeout = frame_timeout

    def drop(self, writer):
        self.clients.discard(writer)
        self.app_info.pop(writer, None)
        self.joined.pop(writer, None)
        writer.close()

    def reset(self):
        self.generation += 1
        for writer in list(self.clients):
            self.drop(writer)

    @staticmethod
    def peer_host(writer):
        peer = writer.get_extra_info("peername")
        return peer[0] if isinstance(peer, tuple) and peer else None

    def app_clients(self):
        """Connected apps that named themselves, oldest first."""
        return sorted((w for w in self.clients if w in self.app_info), key=lambda w: self.joined.get(w, 0))

    game_clients = app_clients

    def targets(self, button):
        return [w for w in self.app_clients() if accepts(self.app_info[w], button)]

    def capabilities(self):
        """Advertised button IDs, for diagnostics and the action picker."""
        return sorted({b for w in self.app_clients() for b in self.app_info[w]["buttons"]})

    def connected_apps(self):
        return [dict(self.app_info[w], name=display_name(self.app_info[w]["id"])) for w in self.app_clients()]

    def app_name(self, button=None):
        """Names of the apps that take this button (all apps without one), for status texts."""
        clients = self.app_clients() if button is None else self.targets(button)
        return ", ".join(dict.fromkeys(display_name(self.app_info[w]["id"]) for w in clients))

    def supports(self, button):
        if not self.app_clients():
            return None
        return bool(self.targets(button))

    def protected(self, writer):
        """Known trainer apps keep their slot when the service is full."""
        return self.app_info.get(writer, {}).get("id") in KNOWN_APPS

    def admit(self, writer):
        """Register a new connection, closing a spare one when the service is full."""
        if len(self.clients) >= MAX_CLIENTS:
            # Silent sockets go first, then apps Swift Click does not know; never a known game.
            spare = sorted((w for w in self.clients if not self.protected(w)),
                           key=lambda w: (w in self.app_info, self.joined.get(w, 0)))
            if not spare:
                LOG.warning("Connection refused: too many clients")
                writer.close()
                return False
            LOG.warning("Too many clients: closing the oldest one that is not a known app")
            self.drop(spare[0])
        self.clients.add(writer)
        # Strictly increasing: the Windows clock is coarse, equal stamps would lose the join order.
        self.joined[writer] = max(time.monotonic(), max(self.joined.values(), default=0) + 1e-6)
        return True

    def identify(self, writer, info):
        """Record an app's announcement; the same app restarting on the same device replaces its old link."""
        # Another device naming itself the same app must not be able to disconnect it: both stay connected.
        host = self.peer_host(writer)
        replaced = [w for w in self.app_clients() if w is not writer
                    and self.app_info[w]["id"] == info["id"] and self.peer_host(w) == host]
        for previous in replaced:
            self.drop(previous)
        if replaced:
            # Presses queued for the old link must not reach the new one late.
            self.generation += 1
        self.last_error = ""
        self.app_info[writer] = info
        LOG.info("Application %s (%s), buttons: %s", info["id"] or "unnamed", info["version"], info["buttons"])

    async def send(self, data, targets=None):
        async with self.write_lock:
            return await self._send(data, targets)

    async def _send(self, data, targets=None):
        delivered = []
        for writer in list(self.clients if targets is None else targets):
            if writer not in self.clients:
                continue
            try:
                writer.write(data)
                await asyncio.wait_for(writer.drain(), 2)
                delivered.append(writer)
            except (TimeoutError, OSError) as exc:
                self.last_error = "Sending to the app failed"
                LOG.warning("TCP send failed: %s", type(exc).__name__)
                self.drop(writer)
        return delivered

    async def client(self, reader, writer):
        sock = writer.get_extra_info("socket")
        if sock is not None:
            try:
                # asyncio leaves this off on Windows: quick presses would wait for the app's acknowledgements.
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                if hasattr(socket, "SIO_KEEPALIVE_VALS"):
                    with sock.dup() as native_socket:
                        native_socket.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 30000, 10000))
            except (OSError, AttributeError):
                LOG.warning("TCP options unavailable")
        if not self.admit(writer):
            return
        identify_by = time.monotonic() + self.identify_timeout
        async def exact(size):
            return await asyncio.wait_for(reader.readexactly(size), self.frame_timeout)
        LOG.info("Client connected: %s", writer.get_extra_info("peername"))
        try:
            await self.send(bytes.fromhex("02 ff 01"), [writer])
            while True:
                if writer in self.app_info:
                    data = await reader.read(1)
                else:
                    remaining = identify_by - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("no application information")
                    data = await asyncio.wait_for(reader.read(1), remaining)
                if not data:
                    break
                self.last_received = time.monotonic()
                if data == b"\x00":
                    continue  # Keepalive byte sent by MyWhoosh
                if data == b"\x04":
                    version, size = await exact(2)
                    if version != 1 or size > MAX_TEXT:
                        raise ValueError("Invalid application information")
                    app_id = await exact(size)
                    size = (await exact(1))[0]
                    if size > MAX_TEXT:
                        raise ValueError("Application version too long")
                    app_version = await exact(size)
                    buttons = await exact((await exact(1))[0])
                    self.identify(writer, app_info(app_id, app_version, buttons))
                elif data == b"\x03":
                    await exact(3)  # Haptic feedback, not implemented.
                else:
                    # The protocol has no frame length. Keep the session and record the byte for diagnosis.
                    LOG.warning("Unknown OpenBikeControl message type 0x%s ignored", data.hex())
        except (TimeoutError, OSError, asyncio.IncompleteReadError, ValueError) as exc:
            LOG.info("Connection interrupted: %s", exc)
        finally:
            self.drop(writer)
            LOG.info("Client disconnected")

    async def shift(self, button, *, state=1, duration=0.1):
        if not 1 <= button <= 255 or not 1 <= state <= 255 or not 0 <= duration <= 2:
            raise ValueError("Invalid command or duration")
        queued = time.monotonic()
        generation = self.generation
        async with self.locks.setdefault(button, asyncio.Lock()):
            # Rapid presses queue behind the same button; only a reconnection makes them stale.
            if generation != self.generation or time.monotonic() - queued > 5:
                self.last_error = "Command expired during reconnection"
                LOG.warning("Command 0x%02x discarded after reconnection or delay", button)
                return False
            clients = self.targets(button)
            if not clients:
                return False
            if duration == 0:
                delivered = await self.send(bytes([1,button,state,1,button,0]), clients)
                LOG.info("Command 0x%02x sent without delay to %s client(s)", button, len(delivered))
                return bool(delivered)
            targets = await self.send(bytes([1, button, state]), clients)
            try:
                await asyncio.sleep(duration)
            finally:
                released = await self.send(bytes([1, button, 0]), targets)
            LOG.info("OpenBikeControl command 0x%02x sent to %s client(s)", button, len(released))
            if released:
                self.last_sent = time.monotonic()
                self.last_error = ""
            return bool(released)

    async def hold(self, button, stop, *, limit=30):
        """Keep a navigation button pressed until stop is set; always send its release."""
        if not 1 <= button <= 255:
            raise ValueError("Invalid command")
        clients = self.targets(button)
        if not clients:
            return False
        generation = self.generation
        async with self.locks.setdefault(button, asyncio.Lock()):
            targets = await self.send(bytes([1, button, 1]), clients)
            if not targets:
                return False
            LOG.info("Command 0x%02x held", button)
            started = time.monotonic()
            try:
                while (not stop.is_set() and generation == self.generation
                       and any(w in self.clients for w in targets) and time.monotonic() - started < limit):
                    await asyncio.sleep(.02)
            finally:
                released = await self.send(bytes([1, button, 0]), targets)
                LOG.info("Command 0x%02x released after %.2f s", button, time.monotonic() - started)
            if released:
                self.last_sent = time.monotonic()
            return bool(released)

    async def heartbeat(self):
        while True:
            await asyncio.sleep(30)
            # Status messages exist only on the OpenBikeControl link, not inside Direct Connect.
            await self.send(bytes.fromhex("02 ff 01"), [w for w in self.clients if not getattr(w, "tunnelled", False)])


async def listen(handler, host, port):
    """Listen on the requested port, or on a free one when another program holds it.

    Returns the server and the port actually used; mDNS announces that port."""
    try:
        return await asyncio.start_server(handler, host, port), port
    except OSError as exc:
        # Windows reports a port in an excluded range (Hyper-V, WSL, Docker) as WSAEACCES.
        if not port or exc.errno not in (errno.EADDRINUSE, errno.EACCES, getattr(errno, "WSAEACCES", 10013)):
            raise
        server = await asyncio.start_server(handler, host, 0)
        used = server.sockets[0].getsockname()[1]
        LOG.warning("Port %s is unavailable (%s); listening on port %s", port, exc.errno, used)
        return server, used


async def main(args, on_ready=None, *, shifter=None, controller=None):
    owns_controller = controller is None
    shifter = shifter if shifter is not None else Shifter()
    controller = controller if controller is not None else Controller(shifter)
    # The loopback status panel is a development aid: off unless a port is given.
    web_port = getattr(args, "web_port", None)

    from contextlib import AsyncExitStack

    from swift_click.obc.local_http import serve_request

    async def http(reader, writer):
        await serve_request(reader, writer, shifter, controller)

    service = getattr(args, "service", OPENBIKECONTROL)
    if service not in SERVICES:
        raise ValueError("Unknown network service")
    async with AsyncExitStack() as stack:
        if service == DIRECT_CONNECT:
            from swift_click.obc import direct_connect
            tcp, args.port = await listen(lambda r, w: direct_connect.serve(shifter, r, w), "0.0.0.0", args.port)
        else:
            tcp, args.port = await listen(shifter.client, "0.0.0.0", args.port)
        await stack.enter_async_context(tcp)
        if web_port:
            await stack.enter_async_context(await asyncio.start_server(http, "127.0.0.1", web_port))
        zc = Zeroconf(interfaces=[args.ip], ip_version=IPVersion.V4Only)
        if service == DIRECT_CONNECT:
            info = direct_connect.service_info(args.ip, args.port, advertised_hostname() + ".")
        else:
            info = ServiceInfo(SERVICE, "Swift Click." + SERVICE,
                addresses=[socket.inet_aton(args.ip)], port=args.port,
                server=advertised_hostname() + ".",
                # A binary version byte, rather than ASCII '1', as the apps expect.
                properties={"version": b"\x01", "id": f"swift-click-{uuid.getnode():012x}",
                    "name": "Swift Click", "manufacturer": "Custom", "model": "Swift Click Desktop",
                    "service-uuids": SERVICE_UUID})
        try:
            # A second Swift Click on the same network is announced as "Swift Click-2".
            # "wahoo-fitness-tnp" is longer than the 15 bytes mDNS strictly allows a service type.
            await asyncio.to_thread(zc.register_service, info, allow_name_change=True,
                                    strict=service != DIRECT_CONNECT)
            LOG.info("Advertising %s on %s:%s", info.name, args.ip, args.port)
            LOG.info("Advertised host: %s", info.server)
            if web_port:
                LOG.info("Status panel: http://127.0.0.1:%s", web_port)
            if on_ready:
                on_ready(shifter, controller)
            await shifter.heartbeat()
        finally:
            try:
                if owns_controller:
                    await controller.stop()
            finally:
                try:
                    await asyncio.to_thread(zc.unregister_service, info)
                finally:
                    try:
                        await asyncio.to_thread(zc.close)
                    finally:
                        shifter.reset()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", default=local_ip(), help="IPv4 address of the local network adapter")
    parser.add_argument("--service", choices=SERVICES, default=OPENBIKECONTROL)
    parser.add_argument("--port", type=int, default=None, help="TCP port; the service's usual port by default")
    parser.add_argument("--web-port", type=int, default=8765, help="loopback status panel port; 0 disables it")
    args = parser.parse_args()
    if args.port is None:
        args.port = DEFAULT_PORTS[args.service]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        asyncio.run(main(args))
    except KeyboardInterrupt:
        pass
