# Genera datos reales con la app plan-v48 (copia previa a los cambios): estado guardado + respaldo exportado.
import asyncio, json, sys, datetime
from playwright.async_api import async_playwright
sys.argv=['x','1200']
exec(open('/home/claude/mob.py').read().split("async def main")[0])
OLD="file:///home/claude/p1/v3.before.html"
KEY='planificador-universitario:v2'
T=datetime.date.today(); M1=T.replace(day=1)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); ctx=await b.new_context(viewport={'width':1200,'height':900},accept_downloads=True); pg=await ctx.new_page(); errs=[]
        pg.on('pageerror',lambda e:errs.append(str(e))); pg.on('console',lambda m:m.type=='error' and errs.append(m.text))
        await pg.goto(OLD); await pg.evaluate("localStorage.clear()"); await pg.reload(); await pg.wait_for_timeout(300)
        st=await pg.evaluate("k=>JSON.parse(localStorage.getItem(k))",KEY)
        d=seed()['data']; per=d['periods'][0]
        per['start']=(M1-datetime.timedelta(days=40)).isoformat(); per['end']=(M1+datetime.timedelta(days=120)).isoformat()
        for s in d['subjects']:
            s['sessions']=[{'id':'q%s%d'%(s['id'],i),'day':i,'start':600,'end':660,'place':'A'} for i in range(7)]
        st['periods']=d['periods']; st['subjects']=d['subjects'][:2]; st['currentPeriodId']='p1'
        st['activities']=[dict(a,name=a['title'],subjectId='s%d'%(i%2)) for i,a in enumerate(d['activities'])]
        await pg.evaluate("a=>localStorage.setItem(a[0],JSON.stringify(a[1]))",[KEY,st]); await pg.reload(); await pg.wait_for_timeout(300)
        # importar el calendario de la biblioteca (copia a S.acad), como haría un estudiante con plan-v48
        await pg.goto(OLD+"#ayuda"); await pg.wait_for_timeout(300)
        await pg.click('[data-hc=calendario]'); await pg.wait_for_timeout(250)
        await pg.locator('#v-ayuda details.hit summary').first.click(); await pg.click('[data-lcal]'); await pg.wait_for_timeout(500)
        # importar texto
        await pg.goto(OLD+"#calendario"); await pg.wait_for_timeout(200)
        await pg.click('[data-mode=acad]'); await pg.click('[data-aimp]')
        await pg.fill('#aiText',"Inicio de clases: 12 de enero de 2027\nFeriado Día de la Altagracia: 21 de enero de 2027\nVacaciones de Semana Santa: del 29 de marzo de 2027 al 4 de abril de 2027")
        await pg.click('#aiGo'); await pg.wait_for_selector('#aiBody .rvl',timeout=10000); await pg.click('#aiSave'); await pg.wait_for_timeout(300)
        # registros personales "difíciles": feriado con rango, 'otro' con vacaciones, notas con caracteres especiales, mes actual
        st=await pg.evaluate("k=>JSON.parse(localStorage.getItem(k))",KEY)
        dd=lambda n:(M1+datetime.timedelta(days=n-1)).isoformat()
        st['acad']+=[
         {'id':'legacy-feriado','title':'Feriado propio','type':'feriado','date':dd(14),'endDate':'','note':'nota con "comillas" & <b>negrita</b>'},
         {'id':'legacy-receso','title':'Receso de prueba','type':'otro','date':dd(16),'endDate':dd(17),'note':''},
         {'id':'legacy-mes','title':'Mi entrega personal','type':'evaluacion','date':dd(12),'endDate':'','note':'Llevar maqueta'}]
        await pg.evaluate("a=>localStorage.setItem(a[0],JSON.stringify(a[1]))",[KEY,st]); await pg.reload(); await pg.wait_for_timeout(400)
        st=await pg.evaluate("k=>JSON.parse(localStorage.getItem(k))",KEY)
        json.dump(st,open('/home/claude/p1/v48_state.json','w'),ensure_ascii=False)
        await pg.goto(OLD+"#configuracion"); await pg.wait_for_timeout(200)
        async with pg.expect_download() as dl: await pg.locator('[data-a=exp]').click()
        await (await dl.value).save_as('/home/claude/p1/backup-v48.json')
        print('acad v48:',len(st['acad']),'| periodos',len(st['periods']),'| errores',errs)
        await b.close()
asyncio.run(main())
