import asyncio,os
async def relay(r,w,host,port):
    async def copy(a,b):
        try:
            while data:=await a.read(65536):
                b.write(data)
                await b.drain()
        finally:b.close()
    try:
        a,b=await asyncio.open_connection(host,port)
        await asyncio.gather(copy(r,b),copy(a,w))
    except OSError:pass
    finally:w.close()
async def main():
    servers=[]
    for j in [1,2]:
        for port,host,target in [(5900+j,'127.0.0.1',5900+j),(7000+j,'127.0.0.1',7000+j),(55555+j,f'192.168.122.1{j}',55555)]:
            path=f'.cache/{port}.sock'
            if os.path.lexists(path):os.unlink(path)
            servers.append(await asyncio.start_unix_server(lambda r,w,h=host,t=target:relay(r,w,h,t),path))
    await asyncio.gather(*(s.serve_forever() for s in servers))
asyncio.run(main())
