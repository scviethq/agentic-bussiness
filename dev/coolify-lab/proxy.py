"""Proxy CONNECT tí hon: chỉ nhận *.lab.test, đưa vào cổng 443 của "server" giả."""
import asyncio


async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except OSError:
        pass
    finally:
        writer.close()


async def handle(reader, writer):
    words = (await reader.readline()).decode().split()
    while (await reader.readline()).strip():
        pass
    if len(words) < 2 or words[0] != "CONNECT" or not words[1].rsplit(":", 1)[0].endswith(".lab.test"):
        writer.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
        return writer.close()
    to_reader, to_writer = await asyncio.open_connection("host", 443)
    writer.write(b"HTTP/1.1 200 OK\r\n\r\n")
    await asyncio.gather(pipe(reader, to_writer), pipe(to_reader, writer))


async def main():
    async with await asyncio.start_server(handle, "0.0.0.0", 18081) as server:
        await server.serve_forever()


asyncio.run(main())
