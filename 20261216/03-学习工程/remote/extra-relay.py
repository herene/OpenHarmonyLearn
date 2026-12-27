#!/usr/bin/env python3
"""Extra VNC/HDC relays for VM instances 3..6 inside oh-stu05."""
import asyncio
import os

HERE = os.path.dirname(os.path.abspath(__file__))


async def relay(reader, writer, host, port):
    async def copy(src, dst):
        try:
            while data := await src.read(65536):
                dst.write(data)
                await dst.drain()
        finally:
            dst.close()

    try:
        guest_reader, guest_writer = await asyncio.open_connection(host, port)
        await asyncio.gather(copy(reader, guest_writer), copy(guest_reader, writer))
    except OSError:
        pass
    finally:
        writer.close()


async def main():
    servers = []
    for j in (3, 4, 5, 6):
        mappings = [
            (5900 + j, "127.0.0.1", 5900 + j),
            (7000 + j, "127.0.0.1", 7000 + j),
            (55555 + j, "192.168.122.1%d" % j, 55555),
        ]
        for port, host, target in mappings:
            path = os.path.join(HERE, "%d.sock" % port)
            if os.path.lexists(path):
                os.unlink(path)
            servers.append(await asyncio.start_unix_server(
                lambda r, w, h=host, t=target: relay(r, w, h, t), path))
    await asyncio.gather(*(server.serve_forever() for server in servers))


asyncio.run(main())
