"""Zwift Click V2 right, firmware 1.2.0. No image blocks are transferred."""
import asyncio

CONTROL = '00000102-19ca-4651-86e5-fa29dcdd09d1'
IDENTIFY = '00000100-19ca-4651-86e5-fa29dcdd09d1'
FIRMWARE = '00002a26-0000-1000-8000-00805f9b34fb'
HEADER = bytes.fromhex('3d b8 f3 96 00 00 00 00 00 01 00 00 00 b0 03 00 00 00')


async def open_session(client, *, allow_secondary_slot_erase=False,
                       log=lambda *a, **kw: None, timeout=5, before_identify=lambda: None):
    if not allow_secondary_slot_erase:
        raise PermissionError('Explicit acknowledgement of secondary firmware slot erasure is required')
    firmware = (await client.read_gatt_char(FIRMWARE)).decode(errors='replace').strip('\0')
    if firmware != '1.2.0':
        raise ValueError('This experiment is limited to the observed right Click firmware 1.2.0')
    queues = {CONTROL: asyncio.Queue(), IDENTIFY: asyncio.Queue()}
    subscribed = []
    async def exchange(uuid, payload, prefix=None):
        queue = queues[uuid]
        while not queue.empty():
            queue.get_nowait()
        log('tx', uuid=uuid, hex=payload.hex())
        await asyncio.wait_for(client.write_gatt_char(uuid, payload, response=False), timeout)
        async def wait_reply():
            while True:
                reply = await queue.get()
                if prefix is None or (reply and reply[0] in prefix):
                    return reply
        return await asyncio.wait_for(wait_reply(), timeout)
    try:
        for uuid, queue in queues.items():
            def notify(_, data, q=queue, source=uuid):
                log('rx', uuid=source, hex=bytes(data).hex())
                q.put_nowait(bytes(data))
            await client.start_notify(uuid, notify)
            subscribed.append(uuid)
        block = await exchange(CONTROL, b'\x01', b'\x01')
        if len(block) < 3 or not 20 <= int.from_bytes(block[1:3], 'little') <= 512:
            raise ValueError('Invalid OAD block size; aborting before image identification')
        before_identify()
        status = await exchange(IDENTIFY, HEADER)
        if not status or status[0] != 0:
            raise ValueError('Image identification rejected; StartOad will not be sent')
        # TI OAD acknowledges StartOad by requesting the first image block:
        # 12 <status> <block uint32>. The actual Click returned 12 00 00000000.
        status = await exchange(CONTROL, b'\x03', b'\x03\x12')
        if len(status) < 2 or status[1] != 0 or (status[0] == 0x12 and len(status) < 6):
            raise ValueError('StartOad rejected; aborting without retry')
        log('oad_open', block_size=int.from_bytes(block[1:3], 'little'))
    finally:
        for uuid in reversed(subscribed):
            try:
                await client.stop_notify(uuid)
            except Exception:
                pass


async def control_reply(client, opcode, timeout=4):
    reply = asyncio.get_running_loop().create_future()

    def notified(_, data):
        if data[:1] in (opcode, b'\xff') and not reply.done():
            reply.set_result(bytes(data))

    async with asyncio.timeout(timeout):
        await client.start_notify(CONTROL, notified)
        try:
            await client.write_gatt_char(CONTROL, opcode, response=False)
            return await reply
        finally:
            await client.stop_notify(CONTROL)


async def image_status(client):
    reply = await control_reply(client, bytes([8]))
    if len(reply) != 2 or reply[0] != 8:
        raise ValueError(f"Unknown OAD status ({reply.hex()})")
    return reply[1]


async def cancel_session(client, timeout=4):
    status = await control_reply(client, bytes([5]), timeout)
    if status == b'\x05\x05':  # TI OAD_NOT_STARTED
        return "No active OAD session on the controller"
    if status != b'\x05\x00':
        raise ValueError(f"OAD cancellation not confirmed ({status.hex()})")
    return "OAD cancellation confirmed"
