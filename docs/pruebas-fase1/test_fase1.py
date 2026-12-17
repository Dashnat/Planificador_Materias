# Fase 1: separación del calendario institucional y personal. 25 escenarios + extras.
import asyncio, json, sys, datetime, re, copy
from playwright.async_api import async_playwright
URL="file:///home/claude/planificador/v3.html"; KEY='planificador-universitario:v2'; IKEY='planificador-universitario:inst-v1'
CFG="https://calendario.test/unphu.json"
OK,BAD=[],[]
def ok(n,c,i=""):
    (OK if c else BAD).append(n); print(("PASS " if c else "FAIL ")+n+(f"  [{i}]" if i else ""),flush=True)
T=datetime.date.today(); M1=T.replace(day=1)
def d(n): return (M1+datetime.timedelta(days=n-1)).isoformat()
V48=json.load(open('/home/claude/p1/v48_state.json'))
CORS={'access-control-allow-origin':'*'}
def ev(id,title,cat,start,end='',aff=False,status='validated',**k):
    e={'id':id,'title':title,'category':cat,'section':'Sección de prueba','period':'Período de prueba','start':start,'end':end,'year':int(start[:4]),'extractedAt':'2026-12-10','publishedAt':'2026-12-01','status':status,'affectsClasses':aff}
    e.update(k); return e
def payload(version,events,gen):
    return {'schema':'unphu-calendar/1','version':version,'generatedAt':gen,'source':{'name':'Fuente de prueba','url':'https://example.test/calendario','pdfUrl':'https://example.test/cal.pdf'},'events':events}
EA=[ev('t-feriado','Feriado de prueba','Vacaciones',d(2),aff=True,sourceUrl='https://example.test/fuente',pdfUrl='https://example.test/cal.pdf'),
    ev('t-pago','Pago de prueba','Pagos',d(3)),
    ev('t-otra','Actividad especial de prueba','Programa Nuevo Inventado',d(4)),
    ev('t-pend','Receso por confirmar','Vacaciones',d(5),aff=True,status='pending'),
    ev('t-grad','Graduación extraordinaria de prueba','Graduaciones Extraordinarias',d(6)),
    ev('t-adm','Solicitud de prueba','Admisiones',d(1)),
    ev('t-vac','Vacaciones de prueba','Vacaciones',d(8),d(10),aff=True)]
PA=payload('1',EA,'2026-12-10T10:00:00Z')
class Srv:
    def __init__(s,payload=None): s.mode='ok'; s.payload=payload; s.hits=0
    async def h(s,route):
        s.hits+=1; m=s.mode
        try:
            if m=='abort': await route.abort('failed'); return
            if m in('404','500'): await route.fulfill(status=int(m),body='x',headers=CORS); return
            if m=='slow': await asyncio.sleep(12); await route.fulfill(status=200,body='{}',headers=CORS); return
            body='<html>hola</html>' if m=='html' else '{oops' if m=='badjson' else json.dumps(s.payload)
            await route.fulfill(status=200,body=body,content_type='application/json',headers=CORS)
        except Exception: pass
async def mk(b,cfg=False,state=None,srv=None,w=1200,init=None,offline=False):
    ctx=await b.new_context(viewport={'width':w,'height':900},accept_downloads=True)
    if cfg: await ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:'%s'}"%CFG)
    else: await ctx.add_init_script("window.PLANIFICADOR_CONFIG={calendarioInstitucionalUrl:''}")  # la app ya trae una dirección por defecto: «sin dirección» se pide explícitamente
    if init: await ctx.add_init_script(init)
    if offline: await ctx.set_offline(True)
    pg=await ctx.new_page(); pg.errs=[]; pg.reqs=[]
    pg.on('pageerror',lambda e:pg.errs.append(str(e))); pg.on('console',lambda m:m.type=='error' and 'Failed to load resource' not in m.text and pg.errs.append(m.text))
    pg.on('request',lambda r:'calendario.test' in r.url and pg.reqs.append(r.url))
    if srv: await ctx.route("https://calendario.test/**",srv.h)
    async def route(r):
        f='pdf.min.js' if r.request.url.endswith('pdf.min.js') else 'pdf.worker.min.js'
        await r.fulfill(path='/home/claude/pj/node_modules/pdfjs-dist/build/'+f,content_type='text/javascript')
    await pg.route("**/cdnjs.cloudflare.com/**",route)
    await pg.goto(URL); await pg.wait_for_timeout(150)
    if state is not None:
        await pg.evaluate("a=>localStorage.setItem(a[0],JSON.stringify(a[1]))",[KEY,state]); await pg.reload()
    await pg.wait_for_timeout(300)
    return ctx,pg
async def S(pg): return await pg.evaluate("k=>JSON.parse(localStorage.getItem(k))",KEY)
async def settled(pg,t=15000):
    await pg.wait_for_function("window.__inst&&(__inst.tried||__inst.st==='not_configured')&&!['idle','loading'].includes(__inst.st)",timeout=t); await pg.wait_for_timeout(150)
async def inst(pg): return await pg.evaluate("__inst.report()")
async def acad(pg,mode='acad'):
    await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(150)
    if await pg.locator('#v-calendario [data-mode=acad][aria-pressed=true]').count()==0: await pg.click('#v-calendario [data-mode=acad]')
    await pg.wait_for_timeout(150)
async def close_msg(pg,txt=None):
    sel='#mFoot button'+(f':has-text("{txt}")' if txt else '')
    await pg.locator(sel).first.click(); await pg.wait_for_timeout(250)
def base(extra=None):
    st=copy.deepcopy(V48)
    if extra: extra(st)
    return st
def clean(st):
    st['acad']=[a for a in st['acad'] if not (a['type'] in ('feriado','vacaciones') or re.search('vacacion|receso|asueto',a['title'],re.I))]
def keyset(st): return {a['id']:(a['title'],a['type'],a['date'],a.get('endDate',''),a.get('note','')) for a in st['acad']}
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        # ============ 1 y 21. Instalación nueva, sin dirección configurada ============
        ctx,pg=await mk(b)
        await pg.wait_for_timeout(1200)
        r=await inst(pg)
        ok('1 instalación nueva: abre sin errores',pg.errs==[],pg.errs)
        ok('1 estado inicial vacío (acad vacío)',(await S(pg))['acad']==[])
        ok('21 sin dirección: estado not_configured',r['estado']=='not_configured' and r['eventos']==0 and r['url'] is None,r)
        ok('21 no se hizo ninguna petición de red del calendario',pg.reqs==[])
        keys=await pg.evaluate("Object.keys(localStorage)")
        ok('21 no se crea la caché institucional',IKEY not in keys,keys)
        await acad(pg)
        t=await pg.inner_text('#v-calendario')
        ok('21 la vista avisa que no está conectado y no muestra fechas oficiales','todavía no está conectado' in t and await pg.locator('.ae.inst,[data-ie]').count()==0)
        ok('10 enlace al calendario oficial conservado',await pg.locator('#v-calendario .instnote a[href="https://unphu.edu.do/admisiones/calendario"]').count()==1)
        ok('1 sin cambios visuales: sin filtros de fuente cuando no hay datos UNPHU',await pg.locator('.srcrow').count()==0)
        ok('1 sigue el estado vacío original',await pg.locator('#v-calendario .empty').count()==1)
        await ctx.close()

        # ============ 2 y 3. Datos guardados por plan-v48 ============
        st0=base()
        ctx,pg=await mk(b,state=st0); await pg.wait_for_timeout(1000)
        ok('2 abre con datos plan-v48 sin errores',pg.errs==[],pg.errs)
        st1=await S(pg)
        ok('3 migración: se conservan los %d eventos de S.acad'%len(st0['acad']),len(st1['acad'])==len(st0['acad']))
        ok('3 mismos ids, fechas, títulos, tipos, rangos y notas',keyset(st1)==keyset(st0))
        ok('3 el orden de S.acad no cambia',[a['id'] for a in st1['acad']]==[a['id'] for a in st0['acad']])
        ok('3 los registros legacy no ganan campos (no oficiales/verificados)',all(set(a)<= {'id','title','type','date','endDate','note'} for a in st1['acad']),{k for a in st1['acad'] for k in a})
        ok('2 períodos, materias y actividades intactos',all(json.dumps(st1[k],sort_keys=True)==json.dumps(st0[k],sort_keys=True) for k in ['periods','subjects','activities']))
        ok('2 versión de esquema sin cambio',st1['v']==st0['v']==2)
        await acad(pg)
        ok('3 los eventos legacy se ven como Personal',await pg.locator('li[data-ae] .src.p').count()>0 and await pg.locator('li[data-ie]').count()==0)
        # ============ 4. crear fecha personal ============
        n0=len((await S(pg))['acad'])
        await pg.click('[data-aadd]'); await pg.fill('#aeName','Cita personal nueva'); await pg.select_option('#aeType','otro'); await pg.click('#aeForm button[type=submit]'); await pg.wait_for_timeout(300)
        st=await S(pg); nuevo=[a for a in st['acad'] if a['title']=='Cita personal nueva']
        ok('4 crear fecha personal',len(st['acad'])==n0+1 and len(nuevo)==1 and nuevo[0]['id'] not in keyset(st0))
        # ============ 5. editar ============
        await pg.locator(f'li[data-ae="{nuevo[0]["id"]}"]').click(); await pg.wait_for_selector('#dAe[open]')
        ok('5 el formulario trae los datos',await pg.input_value('#aeName')=='Cita personal nueva')
        await pg.fill('#aeName','Cita personal editada'); await pg.fill('#aeNote','con nota'); await pg.click('#aeForm button[type=submit]'); await pg.wait_for_timeout(300)
        st=await S(pg); e=[a for a in st['acad'] if a['id']==nuevo[0]['id']]
        ok('5 editar fecha personal',len(e)==1 and e[0]['title']=='Cita personal editada' and e[0]['note']=='con nota' and len(st['acad'])==n0+1)
        # editar una legacy
        await pg.locator('li[data-ae="legacy-mes"]').click(); await pg.fill('#aeNote','editada'); await pg.click('#aeForm button[type=submit]'); await pg.wait_for_timeout(300)
        ok('5 editar un registro legacy conserva su id',next(a for a in (await S(pg))['acad'] if a['id']=='legacy-mes')['note']=='editada')
        # ============ 6. eliminar ============
        await pg.locator(f'li[data-ae="{nuevo[0]["id"]}"]').click(); await pg.wait_for_selector('#dAe[open]'); ok('6 el botón Eliminar existe en fechas personales',await pg.locator('#aeDel').is_visible())
        await pg.click('#aeDel'); await pg.wait_for_timeout(300)
        st=await S(pg); ok('6 eliminar fecha personal',len(st['acad'])==n0 and nuevo[0]['id'] not in {a['id'] for a in st['acad']})
        ok('6 las demás siguen (solo cambió la nota editada)',{k:v for k,v in keyset(st).items() if k!='legacy-mes'}=={k:v for k,v in keyset(st0).items() if k!='legacy-mes'})
        # ============ 7. importar PDF ============
        n0=len(st['acad']); np0=len(st['periods'])
        await pg.click('[data-aimp]')
        ok('7 el diálogo aclara que se guarda en el calendario personal','calendario personal' in await pg.inner_text('#dAi'))
        await pg.set_input_files('#aiFile','/home/claude/unphu/cal.pdf'); await pg.wait_for_selector('#aiBody .rvl',timeout=30000)
        await pg.select_option('#aiGrp','Enero-Abril 2027'); await pg.wait_for_timeout(200)
        ok('7 importar el PDF de fechas que ya tienes no duplica (Guardar 0 fechas)',(await pg.inner_text('#aiSave')).startswith('Guardar 0') and await pg.locator('#aiSave').is_disabled())
        await pg.keyboard.press('Escape'); await pg.wait_for_timeout(200)
        ok('7 cancelar no cambia nada',len((await S(pg))['acad'])==n0)
        ctx7,pg7=await mk(b,state=base(lambda st:st.update(acad=st['acad'][-3:]))); n7=len((await S(pg7))['acad']); await acad(pg7)
        await pg7.click('[data-aimp]'); await pg7.set_input_files('#aiFile','/home/claude/unphu/cal.pdf'); await pg7.wait_for_selector('#aiBody .rvl',timeout=30000)
        await pg7.select_option('#aiGrp','Enero-Abril 2027'); await pg7.click('#aiSave'); await pg7.wait_for_timeout(400)
        st7=await S(pg7); ok('7 importar PDF manual agrega a S.acad (+32) y 1 período',len(st7['acad'])==n7+32 and len(st7['periods'])==2,len(st7['acad'])-n7)
        ok('7 los registros que ya había siguen intactos',all(a in st7['acad'] for a in V48['acad'][-3:]))
        ok('7 sin errores de JS en la importación',pg7.errs==[],pg7.errs); await ctx7.close()
        # ============ 8. importar texto ============
        n0=len(st['acad'])
        await pg.click('[data-aimp]'); await pg.fill('#aiText',"Entrega de láminas: 5 de mayo de 2028\nPago de cuota: 10 de mayo de 2028"); await pg.click('#aiGo'); await pg.wait_for_selector('#aiBody .rvl',timeout=10000); await pg.click('#aiSave'); await pg.wait_for_timeout(300)
        ok('8 importar texto manual (+2)',len((await S(pg))['acad'])==n0+2)
        ok('7-8 ningún evento personal importado quedó marcado como institucional',all(set(a)<= {'id','title','type','date','endDate','note'} for a in (await S(pg))['acad']))
        ok('2-8 sin errores de JavaScript',pg.errs==[],pg.errs); await ctx.close()

        # ============ 9-16. Calendario institucional conectado (servidor simulado) ============
        srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(clean),srv=srv); await settled(pg)
        r=await inst(pg)
        ok('9 el proveedor carga el JSON simulado',r['estado']=='ok' and r['eventos']==7 and r['version']=='1',r)
        await acad(pg)
        ok('12 se ven los dos calendarios juntos (cuadrícula)',await pg.locator('.ae.inst').count()>=5 and await pg.locator('.ae[data-ae]').count()>=1)
        ok('12 etiquetas U / P en la cuadrícula',await pg.locator('.ae.inst .src.u').first.get_attribute('title')=='UNPHU' and await pg.locator('.ae[data-ae] .src.p').first.get_attribute('title')=='Personal')
        ok('12 etiquetas UNPHU / Personal en la lista',await pg.locator('li[data-ie] .src.u').first.inner_text()=='UNPHU' and await pg.locator('li[data-ae] .src.p').first.inner_text()=='Personal')
        ok('12 el estado de la fuente se explica en pantalla','Calendario UNPHU versión 1' in await pg.inner_text('.instnote'))
        before=await S(pg)
        await pg.locator('li[data-ie="t-pago"]').click(); await pg.wait_for_selector('#dMsg[open]')
        body=await pg.inner_text('#mBody'); title=await pg.inner_text('#mTitle')
        ok('9 ver un evento institucional: detalle completo',title=='Pago de prueba' and 'solo de lectura' in body and 'Pagos' in body and 'Sección de prueba' in body and 'Período de prueba' in body and 'No' in body)
        ok('10 al tocar un evento institucional NO se abre el formulario de edición',await pg.locator('#dAe[open]').count()==0)
        ok('10 y no hay botón de eliminar ni de guardar',await pg.locator('#dMsg #aeDel,#dMsg button:has-text("Eliminar"),#dMsg button:has-text("Guardar")').count()==0)
        await pg.keyboard.press('Delete'); await pg.keyboard.press('Escape'); await pg.wait_for_timeout(200)
        await pg.locator('.ae.inst').first.click(); await pg.wait_for_selector('#dMsg[open]'); ok('10 desde la cuadrícula también abre solo lectura',await pg.locator('#dAe[open]').count()==0); await close_msg(pg)
        after=await S(pg)
        ok('11 no se puede eliminar: S.acad intacto y evento institucional sigue',json.dumps(before['acad'],sort_keys=True)==json.dumps(after['acad'],sort_keys=True) and (await inst(pg))['eventos']==7)
        await pg.locator('li[data-ie="t-feriado"]').click(); await pg.wait_for_selector('#dMsg[open]')
        ok('9 enlaces: fuente, PDF original y calendario oficial (solo los que existen)',await pg.locator('#mBody a[href="https://example.test/fuente"]').count()==1 and await pg.locator('#mBody a[href="https://example.test/cal.pdf"]').count()==1 and await pg.locator('#mBody a[href="https://unphu.edu.do/admisiones/calendario"]').count()==1)
        ok('9 los enlaces abren aparte y sin referrer',await pg.locator('#mBody a[target=_blank][rel*=noopener]').count()==3); await close_msg(pg)
        await pg.locator('li[data-ie="t-adm"]').click(); await pg.wait_for_selector('#dMsg[open]')
        ok('9 sin PDF en los metadatos no se inventa enlace',await pg.locator('#mBody a[href*="cal.pdf"]').count()==0 and await pg.locator('#mBody a[href*="fuente"]').count()==0); await close_msg(pg)
        txt=json.dumps(await S(pg),ensure_ascii=False)
        ok('11 nada institucional dentro de los datos personales',not any(x in txt for x in ['t-feriado','Feriado de prueba','t-pago']))
        ik=await pg.evaluate("k=>localStorage.getItem(k)",IKEY)
        ok('11 la copia institucional vive en otra clave',ik is not None and 'Feriado de prueba' in ik and IKEY!=KEY)
        # 13 filtros
        await pg.click('[data-asrc=unphu]'); await pg.wait_for_timeout(200)
        ok('13 filtro fuente UNPHU: solo institucionales',await pg.locator('li[data-ae]').count()==0 and await pg.locator('li[data-ie]').count()>=7)
        await pg.click('[data-asrc=personal]'); await pg.wait_for_timeout(200)
        ok('13 filtro fuente Personal: solo personales',await pg.locator('li[data-ie]').count()==0 and await pg.locator('li[data-ae]').count()>=1 and await pg.locator('[data-aic]').count()==0)
        await pg.click('[data-asrc=all]'); await pg.wait_for_timeout(200)
        ok('13 filtro Todas: ambos',await pg.locator('li[data-ie]').count()>=7 and await pg.locator('li[data-ae]').count()>=1)
        await pg.click('[data-aic=pagos]'); await pg.wait_for_timeout(200)
        ok('13 filtro por categoría UNPHU oculta Pagos y deja el resto',await pg.locator('li[data-ie="t-pago"]').count()==0 and await pg.locator('li[data-ie="t-feriado"]').count()==1)
        await pg.click('[data-aic=pagos]'); await pg.wait_for_timeout(200)
        ok('13 volver a activarla la muestra',await pg.locator('li[data-ie="t-pago"]').count()==1)
        await pg.click('[data-af=evaluacion]'); await pg.wait_for_timeout(200)
        ok('13 el filtro por tipo personal sigue funcionando y no oculta lo de UNPHU',await pg.locator('li[data-ae="legacy-mes"]').count()==0 and await pg.locator('li[data-ie="t-pago"]').count()==1)
        await pg.click('[data-af=evaluacion]')
        sst=await S(pg); ok('13 las preferencias de filtro se guardan en settings, no en datos de calendario',sst['settings'].get('acSrc','')=='' and sst['settings'].get('acHideInst')==[] )
        # 14 categorías desconocidas
        ok('14 categoría desconocida: grupo «Otras» visible',await pg.locator('[data-aic=otras]').inner_text()=='Otras')
        ok('14 conserva el nombre original en el evento',await pg.locator('li[data-ie="t-otra"] .tg').inner_text()=='Programa Nuevo Inventado')
        ok('14 graduación extraordinaria: grupo Graduaciones, nombre original intacto',await pg.locator('li[data-ie="t-grad"] .tg').inner_text()=='Graduaciones Extraordinarias' and await pg.locator('[data-aic=graduaciones]').count()==1)
        await pg.click('[data-aic=otras]'); await pg.wait_for_timeout(150)
        ok('14 se puede ocultar y mostrar «Otras»',await pg.locator('li[data-ie="t-otra"]').count()==0); await pg.click('[data-aic=otras]'); ok('14 nunca queda oculta por defecto',await pg.locator('li[data-ie="t-otra"]').count()==1)
        # 15-16 noClass
        nc=lambda s:pg.evaluate("s=>__noClass(s)",s)
        ok('15 institucional validado con affectsClasses suspende clases',await nc(d(2)) is True)
        ok('15 rango de vacaciones institucional suspende todo el rango',await nc(d(8)) and await nc(d(9)) and await nc(d(10)) and not await nc(d(11)) and not await nc(d(7)))
        ok('16 pago institucional NO suspende clases',await nc(d(3)) is False)
        ok('16 categoría desconocida no suspende',await nc(d(4)) is False)
        ok('16 graduación y admisión no suspenden',await nc(d(6)) is False and await nc(d(1)) is False)
        ok('15 evento sin validar no suspende aunque diga affectsClasses',await nc(d(5)) is False)
        # 14b: las 13 categorías oficiales
        cats=['Admisiones','Acogida','Reingreso y cambio de carrera','Validación de carga horaria','Matriculación','Docencia','UNPHU Virtual','Retiro de asignaturas','Actas de notas','Evaluaciones','Pagos','Vacaciones','Graduaciones']
        srv.payload=payload('2',[ev('c%d'%i,'Prueba '+c,c,d(1+i%27)) for i,c in enumerate(cats)]+[ev('c-x','Prueba sin categoría','',d(20))],'2026-12-11T10:00:00Z')
        await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(150)
        await pg.click('[data-iref]'); await settled(pg)
        chips=await pg.locator('[data-aic]').all_inner_texts()
        ok('14 las 13 categorías oficiales existen como filtro con su nombre',set(cats)<=set(chips) and 'Otras' in chips,chips)
        ok('14 sin categoría: aparece en «Otras» como «Sin categoría»',await pg.locator('li[data-ie="c-x"] .tg').inner_text()=='Sin categoría')
        # --- control de versiones y Inicio ---
        srv.payload=payload('3',[e for e in EA if e['id']!='t-otra']+[ev('t-pago','Pago de prueba (corregido)','Pagos',d(3)),ev('t-hoy','Feriado de hoy (prueba)','Vacaciones',T.isoformat(),aff=True)][1:]+[],'2026-12-12T10:00:00Z')
        srv.payload['events']=[e for e in srv.payload['events'] if e['id']!='t-pago']+[ev('t-pago','Pago de prueba (corregido)','Pagos',d(3))]
        # Para medir nuevos/modificados/eliminados contra la versión 1 volvemos primero a ella
        srv.payload=payload('1b',EA,'2026-12-12T09:00:00Z'); await pg.click('[data-iref]'); await settled(pg)
        newp=[e for e in EA if e['id']!='t-otra']; newp=[dict(e,title='Pago de prueba (corregido)') if e['id']=='t-pago' else e for e in newp]+[ev('t-hoy','Feriado de hoy (prueba)','Vacaciones',T.isoformat(),aff=True)]
        srv.payload=payload('2027.1',newp,'2026-12-13T10:00:00Z'); await pg.click('[data-iref]'); await settled(pg); r=await inst(pg)
        ok('control de versiones: nuevos / modificados / eliminados',r['diff']=={'nuevos':['t-hoy'],'modificados':['t-pago'],'eliminados':['t-otra']} and r['version']=='2027.1',r['diff'])
        ok('el aviso resume los cambios','1 nuevas, 1 modificadas, 1 eliminadas' in await pg.inner_text('.instnote'))
        await pg.goto(URL+"#inicio"); await pg.wait_for_timeout(300)
        hoy=await pg.evaluate("[...document.querySelectorAll('.card')].find(c=>/^Hoy/.test(c.textContent.trim()))?.textContent||''")
        ok('15 Inicio (Hoy): día institucional sin clases → no lista clases',('Sin clases' in hoy or 'sin clases' in hoy.lower()) and 'Estructuras' not in hoy and 'Diseño' not in hoy,hoy[:160])
        await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(150)
        if await pg.locator('#v-calendario [data-mode=personal][aria-pressed=true]').count()==0: await pg.click('#v-calendario [data-mode=personal]')
        await pg.wait_for_timeout(200); await pg.click(f'#v-calendario .mc[data-date="{T.isoformat()}"]'); await pg.wait_for_timeout(200); ok('15 Calendario personal: nota de día sin clases menciona UNPHU','Día sin clases' in await pg.inner_text('#v-calendario') and 'UNPHU: Feriado de hoy' in await pg.inner_text('#v-calendario'))
        # Reminders/Actividades: el recordatorio de clase cae en día sin clases
        # (reminders usan noClass; se verifica por la función)
        srv.payload=payload('2027.2',[e for e in newp if e['id']!='t-hoy']+[ev('t-hoy','Pago de hoy (prueba)','Pagos',T.isoformat())],'2026-12-14T10:00:00Z')
        await pg.goto(URL+"#calendario"); await pg.click('#v-calendario [data-mode=acad]'); await pg.click('[data-iref]'); await settled(pg)
        await pg.goto(URL+"#inicio"); await pg.wait_for_timeout(300)
        hoy=await pg.evaluate("[...document.querySelectorAll('.card')].find(c=>/^Hoy/.test(c.textContent.trim()))?.textContent||''")
        ok('16 Inicio (Hoy): un pago institucional el mismo día NO suspende las clases',('Estructuras' in hoy or 'Diseño' in hoy) and 'Sin clases' not in hoy,hoy[:200])
        ok('9-16 sin errores de JavaScript',pg.errs==[],pg.errs); await ctx.close()

        # ============ 18. asistencia con ambos calendarios (datos plan-v48 completos) ============
        sa=Srv(payload('2027.1',newp,'2026-12-13T10:00:00Z')); ctxa,pg=await mk(b,cfg=True,state=base(),srv=sa); await settled(pg)
        await pg.goto(URL+"#asistencia"); await pg.wait_for_timeout(400)
        sid=(await S(pg))['subjects'][0]['id']; await pg.locator(f'[data-adet="{sid}"] summary').click()
        has=lambda dt:pg.locator(f'[data-at=p][data-s="{sid}"][data-d="{dt}"]').count()
        ok('18 asistencia: no cuenta el feriado institucional',await has(d(2))==0 and await has(d(8))==0 and await has(T.isoformat())==0)
        ok('18 asistencia: no cuenta el feriado personal ni el receso personal',await has(d(14))==0 and await has(d(16))==0 and await has(d(17))==0)
        ok('18 asistencia: un pago institucional sí es día de clases',await has(d(3))==1)
        ok('18 asistencia: días normales siguen contando',await has(d(7))==1 and await has(d(11))==1)
        ok('18 sin errores',pg.errs==[],pg.errs); await ctxa.close()

        # ============ 17. feriados y vacaciones personales (sin institucional) ============
        def pers(st):
            st['acad'].append({'id':'p-vac','title':'Vacaciones de verano propias','type':'otro','date':d(20),'endDate':d(22),'note':''})
            st['acad'].append({'id':'p-fer','title':'Mi feriado','type':'feriado','date':d(25),'endDate':'','note':''})
            st['activities'].append({'id':'act-f','title':'Feriado personal','name':'Feriado personal','cat':'feriado','date':d(26),'periodId':'p1','subjectId':'','done':False})
            st['activities'].append({'id':'act-v','title':'Vacaciones personales','name':'Vacaciones personales','cat':'vacaciones','date':d(27),'endDate':d(28),'periodId':'p1','subjectId':'','done':False})
        ctx,pg=await mk(b,state=base(pers)); await pg.wait_for_timeout(300)
        nc=lambda s:pg.evaluate("s=>__noClass(s)",s)
        ok('17 acad tipo feriado (legacy) suspende',await nc(d(14)) and await nc(d(25)))
        ok("17 acad 'otro' con «Receso/Vacaciones» en el título suspende (rango)",await nc(d(16)) and await nc(d(17)) and await nc(d(20)) and await nc(d(22)) and not await nc(d(23)))
        ok('17 actividad personal feriado y vacaciones suspenden',await nc(d(26)) and await nc(d(27)) and await nc(d(28)))
        ok('17 día normal con clases',not await nc(d(11)) and not await nc(d(18)))
        ok('17 el horario semanal sigue siendo plantilla (sin fechas)',len((await S(pg))['subjects'][0]['sessions'])==7 and all('date' not in s for s in (await S(pg))['subjects'][0]['sessions']))
        ok('17 sin errores',pg.errs==[],pg.errs); await ctx.close()

        # ============ 19. exportar datos personales ============
        srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(),srv=srv); await settled(pg)
        await pg.goto(URL+"#configuracion"); await pg.wait_for_timeout(200)
        async with pg.expect_download() as dl: await pg.locator('[data-a=exp]').click()
        await (await dl.value).save_as('/home/claude/p1/export-fase1.json')
        raw=open('/home/claude/p1/export-fase1.json',encoding='utf-8').read(); ex=json.loads(raw)
        ok('19 el respaldo incluye todas las fechas personales',len(ex['data']['acad'])==len(V48['acad']) and {a['id'] for a in ex['data']['acad']}=={a['id'] for a in V48['acad']})
        ok('19 el respaldo NO incluye eventos institucionales',not any(x in raw for x in ['t-feriado','Feriado de prueba','Pago de prueba','unphu-calendar']))
        ok('19 el respaldo no gana claves nuevas (mismas claves que el respaldo plan-v48)',set(ex['data'])==set(json.load(open('/home/claude/p1/backup-v48.json'))['data']),set(ex['data'])^set(json.load(open('/home/claude/p1/backup-v48.json'))['data']))
        bk=await pg.evaluate("k=>localStorage.getItem(k)",'planificador-universitario:respaldos')
        ok('19 las copias automáticas locales tampoco incluyen eventos institucionales',bk is None or 'Feriado de prueba' not in bk)
        ok('19 sí existe la caché institucional separada','Feriado de prueba' in (await pg.evaluate("k=>localStorage.getItem(k)",IKEY)))
        # ============ 20. restaurar respaldos viejos ============
        ik0=await pg.evaluate("k=>localStorage.getItem(k)",IKEY)
        await pg.set_input_files('#impFile','/home/claude/p1/backup-v48.json'); await pg.wait_for_timeout(300)
        ok('20 el respaldo plan-v48 se reconoce',len(await pg.locator('#mFoot button').all())>=2,await pg.inner_text('#mBody'))
        await close_msg(pg,'Reemplazar'); await pg.wait_for_timeout(300)
        st=await S(pg)
        ok('20 restaurar respaldo plan-v48: S.acad idéntico (ids, fechas, títulos, notas)',keyset(st)==keyset(V48) and len(st['acad'])==len(V48['acad']))
        ok('20 la caché institucional no cambia al restaurar datos personales',await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik0 and (await inst(pg))['eventos']==7)
        await pg.set_input_files('#impFile','/home/claude/p1/backup-v48.json'); await pg.wait_for_timeout(300); await close_msg(pg,'Combinar'); await pg.wait_for_timeout(300)
        ok('20 combinar el mismo respaldo no duplica nada',len((await S(pg))['acad'])==len(V48['acad']))
        old=json.load(open('/home/claude/acad_backup.json'))
        await pg.set_input_files('#impFile','/home/claude/acad_backup.json'); await pg.wait_for_timeout(300); await close_msg(pg,'Reemplazar'); await pg.wait_for_timeout(300)
        st=await S(pg); ok('20 un respaldo más antiguo (acad_backup.json) también se restaura',len(st['acad'])==len(old['data']['acad']) and {a['id'] for a in st['acad']}=={a['id'] for a in old['data']['acad']},(len(st['acad']),len(old['data']['acad'])))
        ok('19-20 sin errores',pg.errs==[],pg.errs); await ctx.close()

        # ============ 22. fuente de datos no válida ============
        async def mal(label,payload_,expect_state='error',kind='invalid'):
            s=Srv(payload_); c,q=await mk(b,cfg=True,state=base(),srv=s); await settled(q); r=await inst(q)
            ok('22 '+label,r['estado']==expect_state and r['eventos']==0 and (r['error'] or {}).get('kind')==kind,r)
            ok('22 '+label+': los datos personales no se tocan',len((await S(q))['acad'])==len(V48['acad']) and q.errs==[],q.errs)
            await acad(q); ok('22 '+label+': la vista avisa y no muestra fechas UNPHU',await q.locator('[data-ie]').count()==0 and 'No se pudo cargar' in await q.inner_text('.instnote'))
            ok('22 '+label+': no se guardó caché',await q.evaluate("k=>localStorage.getItem(k)",IKEY) is None)
            await c.close()
        good=copy.deepcopy(PA)
        await mal('esquema desconocido',dict(good,schema='otra-cosa/9'))
        await mal('JSON sin lista de eventos',{'schema':'unphu-calendar/1','version':'1'})
        await mal('lista de eventos vacía',dict(good,events=[]))
        await mal('sin versión',{k:v for k,v in good.items() if k!='version'})
        await mal('todos los eventos inválidos',dict(good,events=[{'id':'x','title':'a','start':'2027-02-30'},{'title':'sin id','start':'2027-02-01'},{'id':'y','title':'t','start':'2027-02-10','end':'2027-02-01'}]))
        s=Srv(None); s.mode='badjson'; c,q=await mk(b,cfg=True,state=base(),srv=s); await settled(q); r=await inst(q); ok('22 texto que no es JSON',r['estado']=='error' and r['error']['kind']=='invalid',r); await c.close()
        s=Srv(None); s.mode='html'; c,q=await mk(b,cfg=True,state=base(),srv=s); await settled(q); r=await inst(q); ok('22 respuesta HTML en lugar de JSON',r['estado']=='error' and r['error']['kind']=='invalid',r); await c.close()
        # eventos parcialmente inválidos: se aceptan los buenos y se informa
        mixed=dict(good,events=EA[:3]+[ev('bad1','Fecha rota','Pagos','2027-02-30'),ev('bad2','Bool raro','Pagos',d(9),aff='sí'),dict(EA[0],id='dup-contenido'),dict(EA[1]),ev('bad3','',"Pagos",d(9)),ev('url','Con url mala','Pagos',d(9),sourceUrl='javascript:alert(1)',pdfUrl='http://inseguro.test/x.pdf')])
        s=Srv(mixed); c,q=await mk(b,cfg=True,state=base(),srv=s); await settled(q); r=await inst(q)
        ok('22 eventos parcialmente inválidos: se aceptan solo los válidos (3 + 1 con URL descartada) y se cuentan los omitidos/duplicados',r['estado']=='ok' and r['eventos']==4 and r['omitidos']==3 and r['duplicados']==2,r)
        await acad(q); await q.locator('li[data-ie="url"]').click(); await q.wait_for_selector('#dMsg[open]')
        ok('22 URLs que no son https se descartan (sin enlace a javascript: ni http:)',await q.locator('#mBody a[href^="javascript"],#mBody a[href^="http:"]').count()==0); await c.close()
        # ============ 23. fuente no disponible ============
        for m,kind in [('abort','network'),('500','http'),('404','http')]:
            s=Srv(PA); s.mode=m; c,q=await mk(b,cfg=True,state=base(),srv=s); await settled(q); r=await inst(q)
            ok(f'23 fuente no disponible ({m}): estado error sin copia previa',r['estado']=='error' and r['eventos']==0 and r['error']['kind']==kind,r)
            await acad(q); ok(f'23 ({m}): la app sigue funcionando con las fechas personales',await q.locator('li[data-ae]').count()>0 and q.errs==[],q.errs); await c.close()
        s=Srv(PA); s.mode='slow'; c,q=await mk(b,cfg=True,state=base(),srv=s); await settled(q,16000); r=await inst(q)
        ok('23 tiempo de espera agotado (10 s) no bloquea la app',r['estado']=='error' and r['error']['kind']=='timeout',r); await c.close()
        # ============ 24. copia guardada sin conexión + conservar la última versión válida ============
        s=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(),srv=s); await settled(pg); ok('24 primera carga guarda la copia',(await inst(pg))['estado']=='ok')
        ik0=await pg.evaluate("k=>localStorage.getItem(k)",IKEY)
        s.mode='abort'; await pg.reload(); await settled(pg); r=await inst(pg)
        ok('24 sin servidor: usa la última copia guardada (cached) con sus 7 eventos',r['estado']=='cached' and r['eventos']==7 and r['error']['kind']=='network',r)
        await ctx.set_offline(True); await pg.reload(); await settled(pg); r=await inst(pg)
        ok('24 sin internet: usa la copia guardada y lo dice',r['estado']=='cached' and r['eventos']==7 and r['error']['kind']=='offline',r)
        await acad(pg); ok('24 la copia se ve en el calendario con aviso',await pg.locator('li[data-ie]').count()>=7 and 'última copia guardada' in await pg.inner_text('.instnote'))
        ok('24 la copia guardada no se modifica por los fallos',await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik0)
        ok('24 el feriado de la copia sigue suspendiendo clases sin internet',await pg.evaluate("s=>__noClass(s)",d(2)) is True)
        await ctx.set_offline(False)
        for m,pl_,kind in [('ok',dict(PA,schema='x/1'),'invalid'),('ok',dict(PA,events=[]),'invalid'),('ok',payload('0',EA,'2026-01-01T00:00:00Z'),'stale'),('html',None,'invalid'),('500',None,'http')]:
            s.mode=m; s.payload=pl_ if pl_ else PA; await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(100)
            if await pg.locator('[data-iref]').count()==0: await pg.click('#v-calendario [data-mode=acad]')
            await pg.click('[data-iref]'); await settled(pg); r=await inst(pg)
            ok(f'22/23 recibe «{kind}» ({m}): conserva la última versión válida',r['estado']=='cached' and r['eventos']==7 and r['version']=='1' and r['error']['kind']==kind and await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik0,r)
        s.mode='ok'; s.payload=PA; await pg.click('[data-iref]'); await settled(pg); r=await inst(pg)
        ok('24 al volver el servidor se recupera (ok, sin cambios)',r['estado']=='ok' and r['diff']=={'nuevos':[],'modificados':[],'eliminados':[]} and r['error'] is None,r)
        # caché de otra dirección o dañada se ignora
        await pg.evaluate("k=>localStorage.setItem(k,'{rota')",IKEY); s.mode='abort'; await pg.reload(); await settled(pg); r=await inst(pg)
        ok('24 caché dañada: se ignora sin romper la app',r['estado']=='error' and r['eventos']==0 and pg.errs==[],r)
        await ctx.close()

        # ============ 25. biblioteca institucional existente ============
        ctx,pg=await mk(b,state=base(lambda st:st.update(acad=[]))); await pg.wait_for_timeout(300)
        await pg.goto(URL+"#ayuda"); await pg.wait_for_timeout(300); await pg.click('[data-hc=calendario]'); await pg.wait_for_timeout(250)
        t=await pg.inner_text('#v-ayuda'); ok('25 el calendario de la biblioteca sigue estando',('Calendario académico 2027' in t) and (await pg.evaluate("window.__libReport")) is not None)
        await pg.locator('#v-ayuda details.hit summary').first.click()
        ok('25 aclara que es una copia PERSONAL y no una sincronización','copia personal' in await pg.inner_text('#v-ayuda') and 'No es una sincronización' in await pg.inner_text('#v-ayuda'))
        ok('25 el botón dice «Agregar una copia personal»',(await pg.locator('[data-lcal]').inner_text()).startswith('Agregar una copia personal'))
        await pg.click('[data-lcal]'); await pg.wait_for_timeout(400)
        st=await S(pg); ok('25 la importación sigue agregando las 117 fechas a S.acad',len(st['acad'])==117,len(st['acad']))
        ok('25 el aviso (toast) lo describe como copia personal','copia personal' in await pg.inner_text('#tMsg'))
        ok('25 no se presentan como oficiales/tiempo real: sin marca institucional',all(set(a)<= {'id','title','type','date','endDate','note'} for a in st['acad']) and (await inst(pg))['estado']=='not_configured')
        await pg.click('#v-ayuda details.hit summary >> nth=0') if False else None
        await pg.goto(URL+"#ayuda"); await pg.click('[data-hc=calendario]'); await pg.locator('#v-ayuda details.hit summary').first.click(); await pg.click('[data-lcal]'); await pg.wait_for_timeout(300)
        ok('25 importar otra vez no duplica',len((await S(pg))['acad'])==117)
        await acad(pg); ok('25 esas fechas se muestran como Personal (no UNPHU)',await pg.locator('li[data-ae] .src.p').count()>0 and await pg.locator('li[data-ie]').count()==0)
        ok('25 sin errores',pg.errs==[],pg.errs); await ctx.close()

        # ============ 26. generatedAt obligatorio y estricto (corrección final de la Fase 1) ============
        MISSING=object()
        INVALID=[('ausente',MISSING),('null',None),('vacío',''),('solo fecha','2026-12-16'),('fecha y hora con espacio','2026-12-16 20:31:37'),('sin zona horaria','2026-12-16T20:31:37'),
                 ('formato dd/mm/aaaa','16/12/2026'),('fecha imposible (30 de febrero)','2026-02-30T20:31:37Z'),('29 de febrero de año no bisiesto','2027-02-29T00:00:00Z'),('hora inválida (25)','2026-12-16T25:30:00Z'),
                 ('hora 24:00','2026-12-16T24:00:00Z'),('minuto 60','2026-12-16T20:60:00Z'),('segundo 60','2026-12-16T20:31:60Z'),('mes 13','2026-13-16T20:31:37Z'),
                 ('zona +00:00 en vez de Z','2026-12-16T20:31:37+00:00'),('z minúscula','2026-12-16T20:31:37z'),('milisegundos de 2 dígitos','2026-12-16T20:31:37.25Z'),
                 ('espacio al inicio',' 2026-12-16T20:31:37Z'),('espacio al final','2026-12-16T20:31:37Z '),('texto permisivo para Date.parse','Dec 16 2026 20:31:37 GMT'),('texto libre','ayer'),
                 ('número',1797453097),('booleano',True),('objeto',{}),('lista',['2026-12-16T20:31:37Z'])]
        ctx,pg=await mk(b,cfg=True,state=base(),srv=Srv(PA)); await settled(pg)
        for name,val in INVALID:
            dd=copy.deepcopy(PA)
            if val is MISSING: dd.pop('generatedAt')
            else: dd['generatedAt']=val
            r=await pg.evaluate("d=>{const v=__inst.validate(d);return {ok:v.ok,n:v.events.length,e:v.error}}",dd)
            ok('26 A rechaza generatedAt: '+name,r['ok'] is False and r['n']==0 and r['e']!='',r)
        for name,val,ms in [('UTC sin milisegundos','2026-12-16T20:31:37Z',1797453097000),('UTC con milisegundos','2026-12-16T20:31:37.250Z',1797453097250),('29 de febrero bisiesto','2028-02-29T00:00:00Z',1835395200000)]:
            dd=copy.deepcopy(PA); dd['generatedAt']=val
            r=await pg.evaluate("d=>{const v=__inst.validate(d);return {ok:v.ok,n:v.events.length,ms:v.meta&&v.meta.generatedAtMs,g:v.meta&&v.meta.generatedAt}}",dd)
            ok('26 A acepta generatedAt: '+name,r['ok'] is True and r['n']==7 and r['ms']==ms and r['g']==val,r)
        ok('26 A sin errores',pg.errs==[],pg.errs); await ctx.close()
        # Documento completo rechazado (no se aceptan parcialmente sus 7 eventos válidos) y datos personales intactos
        for name,val in [('ausente',MISSING),('null',None),('vacío',''),('solo fecha','2026-12-16'),('sin zona horaria','2026-12-16T20:31:37'),('fecha imposible','2026-02-30T20:31:37Z'),('hora inválida','2026-12-16T25:30:00Z'),('número',12345)]:
            dd=copy.deepcopy(PA)
            if val is MISSING: dd.pop('generatedAt')
            else: dd['generatedAt']=val
            await mal('26 documento completo con generatedAt '+name,dd)

        # ============ extras: SW, privacidad, XSS ============
        sw=open('/home/claude/planificador/sw.js').read()
        ok("SW: no intercepta peticiones Accept: application/json (el JSON institucional no pasa por su caché)","req.headers.get('accept')" in sw and "'application/json') return;" in sw)
        xs=Srv(payload('x',[ev('x1','<img src=x onerror=window.__xss=1>','<script>window.__xss=2</script>',d(2),section='<b>s</b>')],'2026-12-10T00:00:00Z'))
        ctx,pg=await mk(b,cfg=True,state=base(),srv=xs); await settled(pg); await acad(pg); await pg.locator('li[data-ie="x1"]').click(); await pg.wait_for_selector('#dMsg[open]')
        ok('XSS: títulos y categorías con HTML se muestran como texto',await pg.evaluate("window.__xss")is None and await pg.locator('#mBody script,#v-calendario img[src=x]').count()==0 and '<b>s</b>' in await pg.inner_text('#mBody')); await ctx.close()
        await b.close()
    print('\nPASS',len(OK),'FAIL',len(BAD)); [print(' -',x) for x in BAD]
asyncio.run(main())
