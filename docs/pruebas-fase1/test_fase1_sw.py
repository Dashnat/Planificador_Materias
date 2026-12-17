# El JSON institucional no debe quedar en la caché del service worker y siempre debe venir de la red.
import asyncio, json, shutil, subprocess, time, os
from playwright.async_api import async_playwright
D='/home/claude/p1/swtmp'; shutil.rmtree(D,ignore_errors=True); shutil.copytree('/home/claude/planificador',D,ignore=shutil.ignore_patterns('node_modules','.git'))
def pl(v,title):
    return {'schema':'unphu-calendar/1','version':v,'generatedAt':'2026-12-1%sT00:00:00Z'%v,'events':[{'id':'a1','title':title,'category':'Pagos','start':'2027-02-01','status':'validated','affectsClasses':False}]}
open(D+'/inst.json','w').write(json.dumps(pl('1','Evento v1')))
srv=subprocess.Popen(['python3','-m','http.server','8767','-d',D],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1)
OKS=[];BADS=[]
def ok(n,c,i=''): (OKS if c else BADS).append(n); print(('PASS ' if c else 'FAIL ')+n+(f' [{i}]' if i else ''))
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); ctx=await b.new_context(); await ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:'http://localhost:8767/inst.json'}")
        pg=await ctx.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
        await pg.goto('http://localhost:8767/index.html?welcome=0'); await pg.wait_for_timeout(2500)
        await pg.reload(); await pg.wait_for_function("__inst.tried",timeout=8000)
        ok('SW activo (la página está controlada)',await pg.evaluate("!!navigator.serviceWorker.controller"))
        r=await pg.evaluate("__inst.report()"); ok('carga el JSON v1 desde la red',r['estado']=='ok' and r['version']=='1',r)
        keys=await pg.evaluate("caches.keys().then(async ks=>{let o=[];for(const k of ks){const c=await caches.open(k);o.push(...(await c.keys()).map(r=>r.url))}return o})")
        ok('inst.json NO está en la caché del service worker',not any('inst.json' in k for k in keys),keys)
        open(D+'/inst.json','w').write(json.dumps(pl('2','Evento v2')))
        await pg.reload(); await pg.wait_for_function("__inst.tried",timeout=8000); r=await pg.evaluate("__inst.report()")
        ok('tras cambiar el archivo el SW no sirve la versión vieja (llega v2)',r['version']=='2',r)
        srv.terminate(); time.sleep(0.5)
        await pg.reload(); await pg.wait_for_function("__inst.tried",timeout=8000); r=await pg.evaluate("__inst.report()")
        ok('servidor caído: usa la copia propia de la app (v2) y no una del SW',r['estado']=='cached' and r['version']=='2' and r['eventos']==1,r)
        ok('sin errores de página',errs==[],errs); await b.close()
asyncio.run(main()); print(len(OKS),'ok',BADS)
