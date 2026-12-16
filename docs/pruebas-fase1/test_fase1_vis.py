import asyncio, sys
exec(open('/home/claude/test_fase1.py').read().split("async def main():")[0])
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); allok=True
        for w in (390,768,1024,1440):
            srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(),srv=srv,w=w); await settled(pg); await acad(pg)
            ov=await pg.evaluate("document.documentElement.scrollWidth-innerWidth")
            cells=await pg.evaluate("[...document.querySelectorAll('#v-calendario .mc,#v-calendario .alist li,#v-calendario .instnote,#v-calendario .srcrow')].filter(e=>e.scrollWidth>e.clientWidth+2&&getComputedStyle(e).overflow==='visible').length")
            print(w,'desborde página:',ov,'| elementos desbordados:',cells,'| errores:',pg.errs); allok&=ov<=0 and cells==0 and pg.errs==[]
            if w in(390,1440): await pg.wait_for_timeout(700); await pg.screenshot(path=f'/home/claude/p1/f1_{w}.png',full_page=False)
            await ctx.close()
        print('TODO OK' if allok else 'REVISAR'); await b.close()
asyncio.run(main())
