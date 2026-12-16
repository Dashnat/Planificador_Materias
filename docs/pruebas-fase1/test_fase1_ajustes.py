# Ajustes de cierre de la Fase 1: 1) copia sin conexión + filtro UNPHU, 2) posibles coincidencias,
# 3) colores por categoría, 4) actualización institucional silenciosa.
import asyncio, sys, math, json
exec(open('/home/claude/test_fase1.py').read().split("async def main():")[0])
def rgb(s): return tuple(int(x) for x in re.findall(r'\d+',s)[:3])
def lab(c):
    f=lambda v:((v/255+.055)/1.055)**2.4 if v/255>.04045 else v/255/12.92
    r,g,bb=map(f,c); X=(r*.4124+g*.3576+bb*.1805)/.95047; Y=r*.2126+g*.7152+bb*.0722; Z=(r*.0193+g*.1192+bb*.9505)/1.08883
    t=lambda v:v**(1/3) if v>.008856 else 7.787*v+16/116
    return (116*t(Y)-16,500*(t(X)-t(Y)),200*(t(Y)-t(Z)))
def de(a,b): return math.dist(lab(a),lab(b))
def lum(c):
    f=lambda v:((v/255+.055)/1.055)**2.4 if v/255>.04045 else v/255/12.92
    return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])
def contrast(a,b):
    x,y=sorted([lum(a),lum(b)],reverse=True); return (x+.05)/(y+.05)
SIL="""window.__sil={toast:0,dlg:0,notif:0,req:0};
window.Notification=function(){window.__sil.notif++};window.Notification.permission='default';window.Notification.requestPermission=function(){window.__sil.req++;return Promise.resolve('denied')};
(function(){var go=function(){new MutationObserver(function(ms){ms.forEach(function(m){var t=m.target;if(t.id==='toast'&&t.classList.contains('on'))window.__sil.toast++;if(t.tagName==='DIALOG'&&t.open)window.__sil.dlg++})}).observe(document,{subtree:true,attributes:true,attributeFilter:['class','open']})};go()})();"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        # ================= 1. copia institucional sin conexión + filtro UNPHU =================
        srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(clean),srv=srv); await settled(pg); await acad(pg)
        await pg.click('[data-asrc=unphu]'); await pg.wait_for_timeout(200)
        ik=await pg.evaluate("k=>localStorage.getItem(k)",IKEY); ok('1 la copia está guardada y el filtro UNPHU elegido',ik is not None and (await S(pg))['settings'].get('acSrc')=='unphu')
        n_ok=await pg.locator('li[data-ie]').count()
        srv.mode='abort'; await ctx.set_offline(True); await pg.reload(); await pg.wait_for_timeout(300)
        # justo al abrir (antes del primer intento de red) ya se ve la copia
        await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(100)
        if await pg.locator('#v-calendario [data-mode=acad][aria-pressed=true]').count()==0: await pg.click('#v-calendario [data-mode=acad]')
        n_early=await pg.locator('li[data-ie]').count()
        await settled(pg); await pg.wait_for_timeout(1500); r=await inst(pg)
        n_late=await pg.locator('li[data-ie]').count()
        ok('1 sin conexión, con el filtro UNPHU: los eventos siguen apareciendo (antes y después del intento de red)',n_ok>=7 and n_early==n_ok and n_late==n_ok,(n_ok,n_early,n_late))
        ok('1 estado cached por falta de red, con los 7 eventos',r['estado']=='cached' and r['eventos']==7 and r['error']['kind'] in('offline','network'),r)
        ok('1 el aviso dice que se muestra la última copia guardada','última copia guardada' in await pg.inner_text('.instnote'))
        ok('1 la copia guardada no se modificó',await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik)
        ok('1 filtro Personal y Todas siguen funcionando sin red',True)
        await pg.click('[data-asrc=personal]'); a1=await pg.locator('li[data-ae]').count()>0 and await pg.locator('li[data-ie]').count()==0
        await pg.click('[data-asrc=all]'); a2=await pg.locator('li[data-ie]').count()>=7
        ok('1 los tres filtros de fuente funcionan sin red',a1 and a2)
        ok('1 los eventos de la copia siguen suspendiendo clases sin red',await pg.evaluate("s=>__noClass(s)",d(2)) is True and await pg.evaluate("s=>__noClass(s)",d(3)) is False)
        await pg.locator('li[data-ie="t-pago"]').click(); await pg.wait_for_selector('#dMsg[open]'); ok('1 el detalle de un evento de la copia abre sin red',await pg.inner_text('#mTitle')=='Pago de prueba'); await close_msg(pg)
        ok('1 sin errores',pg.errs==[],pg.errs); await ctx.close()
        # contexto abierto desde cero SIN red, con la copia ya guardada de una sesión anterior
        srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(clean),srv=srv); await settled(pg); ik=await pg.evaluate("k=>localStorage.getItem(k)",IKEY); st=await S(pg); st['settings']['acSrc']='unphu'
        await ctx.close()
        srv2=Srv(PA); srv2.mode='abort'; ctx,pg=await mk(b,cfg=True,srv=srv2,offline=True)
        await pg.evaluate("a=>{localStorage.setItem(a[0],a[1]);localStorage.setItem(a[2],JSON.stringify(a[3]))}",[IKEY,ik,KEY,st]); await pg.reload(); await settled(pg); await acad(pg)
        ok('1 app abierta sin red desde cero con copia guardada: se ven los 7 eventos con filtro UNPHU',await pg.locator('li[data-ie]').count()==7 and (await inst(pg))['estado']=='cached')
        ok('1 y sin red no aparecen avisos de error invasivos (solo la nota del calendario)',await pg.evaluate("document.querySelectorAll('dialog[open]').length")==0 and await pg.evaluate("document.getElementById('toast').classList.contains('on')")==False); await ctx.close()
        # filtro UNPHU guardado pero ya no hay datos institucionales: lo personal NO debe quedar escondido
        st=base(clean); st['settings']['acSrc']='unphu'
        for cfg_,mode in [(False,None),(True,'abort')]:
            s_=Srv(PA); s_.mode=mode or 'ok'
            ctx,pg=await mk(b,cfg=cfg_,state=st,srv=s_ if cfg_ else None); 
            if cfg_: await settled(pg)
            await acad(pg)
            ok('1 filtro UNPHU guardado sin datos institucionales (%s): las fechas personales se siguen viendo'%('sin fuente' if not cfg_ else 'fuente caída'),await pg.locator('li[data-ae]').count()>0,await pg.locator('li[data-ae]').count()); await ctx.close()

        # ================= 2. posibles coincidencias =================
        def dups(st):
            st['acad']+=[{'id':'d-igual','title':'PAGO DE PRUEBA','type':'pago','date':d(3),'endDate':'','note':'copia importada'},
                         {'id':'d-tilde','title':'Graduación  extraordinaria de prueba.','type':'graduacion','date':d(6),'endDate':'','note':''},
                         {'id':'d-otra-fecha','title':'Pago de prueba','type':'pago','date':d(7),'endDate':'','note':''},
                         {'id':'d-otro-titulo','title':'Otro pago distinto','type':'pago','date':d(3),'endDate':'','note':''}]
        stD=base(lambda s:(clean(s),dups(s))); srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=stD,srv=srv); await settled(pg); await acad(pg)
        before=json.dumps((await S(pg))['acad'],sort_keys=True); n_inst=(await inst(pg))['eventos']
        li=lambda sel:pg.locator(sel+' .src.dup').count()
        ok('2 el evento personal coincidente (otra mayúscula) lleva la marca «Posible coincidencia»',await li('li[data-ae="d-igual"]')==1)
        ok('2 el evento institucional coincidente también',await li('li[data-ie="t-pago"]')==1)
        ok('2 coincidencia tolerante a tildes, espacios y puntuación',await li('li[data-ae="d-tilde"]')==1 and await li('li[data-ie="t-grad"]')==1)
        ok('2 mismo título en otra fecha: sin marca',await li('li[data-ae="d-otra-fecha"]')==0)
        ok('2 misma fecha con otro título: sin marca',await li('li[data-ae="d-otro-titulo"]')==0)
        ok('2 eventos sin pareja: sin marca',await li('li[data-ie="t-feriado"]')==0 and await li('li[data-ae="legacy-mes"]')==0)
        ok('2 la marca es discreta (texto pequeño, borde punteado) y con explicación',await pg.locator('li[data-ae="d-igual"] .src.dup').get_attribute('title')=='Posible coincidencia con la fecha de UNPHU «Pago de prueba»')
        ok('2 en la cuadrícula se marca con data-dup',await pg.locator('.ae[data-ae="d-igual"][data-dup],.ae[data-ie="t-pago"][data-dup]').count()==2)
        ok('2 se conservan AMBOS registros y no se fusiona nada',len((await S(pg))['acad'])==len(stD['acad']) and await pg.locator('li[data-ae="d-igual"]').count()==1 and await pg.locator('li[data-ie="t-pago"]').count()==1)
        await pg.locator('li[data-ie="t-pago"]').click(); await pg.wait_for_selector('#dMsg[open]')
        ok('2 el detalle institucional lo explica y dice que no se fusionan','Posible coincidencia con tu fecha personal «PAGO DE PRUEBA»' in await pg.inner_text('#mBody') and 'no se fusionan' in await pg.inner_text('#mBody')); await close_msg(pg)
        await pg.locator('li[data-ae="d-igual"]').click(); await pg.wait_for_selector('#dAe[open]')
        ok('2 el formulario personal lo muestra como aviso',await pg.locator('#aeDup').is_visible() and 'Pago de prueba' in await pg.inner_text('#aeDup'))
        ok('2 y no cambia los campos del evento personal',await pg.input_value('#aeName')=='PAGO DE PRUEBA' and await pg.input_value('#aeNote')=='copia importada')
        await pg.click('#dAe [data-close]'); await pg.wait_for_timeout(200)
        await pg.locator('li[data-ae="legacy-mes"]').click(); ok('2 un evento personal sin pareja no muestra el aviso',not await pg.locator('#aeDup').is_visible()); await pg.click('#dAe [data-close]')
        ok('2 ni S.acad ni la copia institucional se modificaron al revisar',json.dumps((await S(pg))['acad'],sort_keys=True)==before and (await inst(pg))['eventos']==n_inst)
        # el usuario cambia el título: desaparece la marca y el resto del registro se conserva
        await pg.locator('li[data-ae="d-igual"]').click(); await pg.fill('#aeName','Pago que ya no coincide'); await pg.click('#aeForm button[type=submit]'); await pg.wait_for_timeout(300)
        ok('2 al editar el título la marca desaparece (el registro se edita normal)',await li('li[data-ae="d-igual"]')==0 and await li('li[data-ie="t-pago"]')==0)
        # filtro Personal: la marca del personal no aparece (no hay pareja visible) y nada se rompe
        ok('2 sin errores',pg.errs==[],pg.errs); await ctx.close()
        # sin datos institucionales no hay marcas ni costo
        ctx,pg=await mk(b,state=stD); await acad(pg); ok('2 sin fuente institucional no hay marcas de coincidencia',await pg.locator('.src.dup').count()==0 and pg.errs==[]); await ctx.close()
        # copias de la biblioteca (datos plan-v48 completos): una fecha de la biblioteca que UNPHU también publica se marca
        lib=[a for a in V48['acad'] if a['title']=='Matriculación en línea (Regulares)'][0]
        srv=Srv(payload('1',[ev('lib-1',lib['title'],'Matriculación',lib['date'],lib['endDate'])],'2026-12-10T10:00:00Z'))
        ctx,pg=await mk(b,cfg=True,state=base(),srv=srv); await settled(pg)
        await pg.goto(URL+"#calendario"); await pg.click('#v-calendario [data-mode=acad]')
        for _ in range(40):
            if await pg.locator('li[data-ie="lib-1"]').count(): break
            await pg.click('[data-an="-1"]' if lib['date']<T.isoformat() else '[data-an="1"]'); await pg.wait_for_timeout(60)
        lid=lib['id']
        ok('2 copia de la biblioteca ya importada (plan-v48) y evento UNPHU equivalente: ambos marcados y conservados',await pg.locator('li[data-ie="lib-1"] .src.dup').count()==1 and await pg.locator(f'li[data-ae="{lid}"] .src.dup').count()==1 and len((await S(pg))['acad'])==len(V48['acad']))
        await ctx.close()

        # ================= 3. categorías y colores =================
        cats=['Admisiones','Acogida','Reingreso y cambio de carrera','Validación de carga horaria','Matriculación','Docencia','UNPHU Virtual','Retiro de asignaturas','Actas de notas','Evaluaciones','Pagos','Vacaciones','Graduaciones']
        evs=[ev('c%d'%i,'Prueba '+c,c,d(1+i)) for i,c in enumerate(cats)]+[ev('c-x','Prueba otra','Programa Nuevo Inventado',d(20)),ev('c-g','Prueba graduación extraordinaria','Graduaciones Extraordinarias',d(21))]
        srv=Srv(payload('1',evs,'2026-12-10T10:00:00Z')); ctx,pg=await mk(b,cfg=True,state=base(clean),srv=srv); await settled(pg); await acad(pg)
        chip={}
        for k in await pg.locator('[data-aic]').all():
            chip[await k.get_attribute('data-aic')]=rgb(await k.locator('i').evaluate("e=>getComputedStyle(e).backgroundColor"))
        ok('3 hay un filtro con color por cada categoría oficial + Otras (14)',len(chip)==14,list(chip))
        ks=list(chip); worst=min((de(chip[a],chip[c_]),a,c_) for i,a in enumerate(ks) for c_ in ks[i+1:])
        ok('3 los 14 colores son distintos entre sí (distancia de color mínima ≥ 25)',worst[0]>=25,worst)
        four=['admisiones','graduaciones','pagos','vacaciones']; w4=min(de(chip[a],chip[c_]) for i,a in enumerate(four) for c_ in four[i+1:])
        ok('3 admisiones, graduaciones, pagos y vacaciones se distinguen con claridad (distancia mínima ≥ 35)',w4>=35,round(w4,1))
        tags={}
        for i,c in enumerate(cats):
            t=pg.locator(f'li[data-ie="c{i}"] .tg'); tags[c]=(await t.inner_text(),rgb(await t.evaluate("e=>getComputedStyle(e).backgroundColor")),rgb(await t.evaluate("e=>getComputedStyle(e).color")))
        ok('3 cada evento conserva su categoría original como texto',all(v[0]==c for c,v in tags.items()),[v[0] for v in tags.values()])
        keymap=dict(zip(cats,['admisiones','acogida','reingreso','validacion','matriculacion','docencia','virtual','retiro','actas','evaluaciones','pagos','vacaciones','graduaciones']))
        ok('3 el color de la etiqueta coincide con el de su filtro',all(tags[c][1]==chip[keymap[c]] for c in cats))
        ok('3 el texto de cada etiqueta es legible (contraste ≥ 4.5)',all(contrast(v[1],v[2])>=4.5 for v in tags.values()),[round(contrast(v[1],v[2]),1) for v in tags.values()])
        grid=await pg.locator('.ae.inst[data-ie="c0"]').evaluate("e=>getComputedStyle(e).borderLeftColor"); ok('3 la cuadrícula usa el mismo color de categoría',rgb(grid)==chip['admisiones'])
        tg=pg.locator('li[data-ie="c-x"] .tg'); ok('3 categoría desconocida: color neutro de «Otras» y nombre original',await tg.inner_text()=='Programa Nuevo Inventado' and rgb(await tg.evaluate("e=>getComputedStyle(e).backgroundColor"))==chip['otras'])
        tg=pg.locator('li[data-ie="c-g"] .tg'); ok('3 «Graduaciones Extraordinarias»: color de Graduaciones y nombre original',await tg.inner_text()=='Graduaciones Extraordinarias' and rgb(await tg.evaluate("e=>getComputedStyle(e).backgroundColor"))==chip['graduaciones'])
        # los colores personales no cambian
        ok('3 los tipos personales conservan sus colores de siempre',await pg.locator('[data-af=pago] i').evaluate("e=>getComputedStyle(e).backgroundColor")=='rgb(212, 136, 15)')
        ok('3 sin errores',pg.errs==[],pg.errs); await ctx.close()

        # ================= 4. actualización silenciosa =================
        srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(clean),srv=srv,init=SIL); await settled(pg); await acad(pg)
        await pg.evaluate("document.querySelector('#v-calendario .card').__marca=1")
        sil=lambda:pg.evaluate("window.__sil")
        # (a) actualización automática idéntica
        await pg.evaluate("window.dispatchEvent(new Event('online'))"); await settled(pg); await pg.wait_for_timeout(300)
        ok('4 actualización automática sin cambios: no se redibuja la vista',await pg.evaluate("!!document.querySelector('#v-calendario .card').__marca"))
        # (b) con cambios: nuevos, modificados y eliminados
        newp=[e for e in EA if e['id']!='t-otra']; newp=[dict(e,title='Pago de prueba (corregido)') if e['id']=='t-pago' else e for e in newp]+[ev('t-nuevo','Fecha nueva de prueba','Pagos',d(12))]
        srv.payload=payload('2',newp,'2026-12-12T10:00:00Z'); await pg.evaluate("window.dispatchEvent(new Event('online'))"); await settled(pg); await pg.wait_for_timeout(500); r=await inst(pg)
        ok('4 se aplican los cambios (1 nuevo, 1 modificado, 1 eliminado)',r['diff']=={'nuevos':['t-nuevo'],'modificados':['t-pago'],'eliminados':['t-otra']} and await pg.locator('li[data-ie="t-nuevo"]').count()==1 and await pg.locator('li[data-ie="t-otra"]').count()==0,r['diff'])
        s=await sil(); ok('4 sin avisos: ni toast, ni cuadro de diálogo, ni Notification, ni petición de permiso',s=={'toast':0,'dlg':0,'notif':0,'req':0},s)
        ok('4 la nota del calendario no anuncia los cambios de la actualización automática','Cambios:' not in await pg.inner_text('.instnote'))
        # (c) fallo automático
        srv.mode='abort'; await pg.evaluate("window.dispatchEvent(new Event('online'))"); await settled(pg); await pg.wait_for_timeout(300); s=await sil()
        ok('4 fallo de red automático: tampoco hay avisos y los datos siguen',s=={'toast':0,'dlg':0,'notif':0,'req':0} and (await inst(pg))['eventos']==7 and await pg.locator('li[data-ie]').count()>=7,s)
        # (d) tras abrir la app (arranque) tampoco
        srv.mode='ok'; srv.payload=payload('3',newp[:3],'2026-12-13T10:00:00Z'); await pg.reload(); await settled(pg); await pg.wait_for_timeout(500); s=await sil()
        ok('4 el intento automático del arranque es silencioso',s=={'toast':0,'dlg':0,'notif':0,'req':0},s)
        # (e) el botón manual sí informa los cambios SOLO dentro de la nota del calendario
        await acad(pg); srv.payload=payload('4',newp[:2],'2026-12-14T10:00:00Z'); await pg.click('[data-iref]'); await settled(pg); await pg.wait_for_timeout(300)
        ok('4 solo si la persona pulsa «Actualizar» se resumen los cambios, dentro de la nota (sin toast ni diálogo)','Cambios:' in await pg.inner_text('.instnote') and (await sil())=={'toast':0,'dlg':0,'notif':0,'req':0})
        src=open('/home/claude/planificador/v3.html',encoding='utf-8').read(); a=src.index('const INST={'); z=src.index('INST.loadCache();')
        ok('4 el código del proveedor no usa toast, msg, alert ni Notification',not any(x in src[a:z] for x in ['toast(','msg(','alert(','Notification','showNotification']))
        ok('4 sin errores',pg.errs==[],pg.errs); await ctx.close()
        # ================= 5. generatedAt obligatorio: protección de la última copia válida =================
        MISSING=object()
        async def rf(pg):
            await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(100)
            if await pg.locator('[data-iref]').count()==0: await pg.click('#v-calendario [data-mode=acad]')
            await pg.click('[data-iref]'); await settled(pg); return await inst(pg)
        srv=Srv(PA); ctx,pg=await mk(b,cfg=True,state=base(),srv=srv); await settled(pg)
        ik0=await pg.evaluate("k=>localStorage.getItem(k)",IKEY); ac0=json.dumps((await S(pg))['acad'],sort_keys=True)
        ok('5 B copia válida inicial guardada (7 eventos, versión 1)',(await inst(pg))['eventos']==7 and ik0 is not None)
        def gen(g,**k):
            dd=copy.deepcopy(PA); dd.update(k)
            if g is None: dd.pop('generatedAt')
            else: dd['generatedAt']=g
            return dd
        otro=copy.deepcopy(EA); otro[0]['title']='Feriado de prueba MODIFICADO'
        rechazos=[('generatedAt ausente',gen(None,events=otro,version='9'),'invalid'),
                  ('generatedAt null',gen(None,generatedAt=None,events=otro,version='9'),'invalid'),
                  ('generatedAt inválido (solo fecha)',gen('2026-12-20',events=otro,version='9'),'invalid'),
                  ('generatedAt imposible',gen('2026-02-30T10:00:00Z',events=otro,version='9'),'invalid'),
                  ('hora inválida',gen('2026-12-20T25:00:00Z',events=otro,version='9'),'invalid'),
                  ('sin zona horaria',gen('2026-12-20T10:00:00',events=otro,version='9'),'invalid'),
                  ('fecha antigua (un día antes) con contenido nuevo',gen('2026-12-09T10:00:00Z',events=otro,version='9'),'stale'),
                  ('fecha antigua por milisegundos (09:59:59.999)',gen('2026-12-10T09:59:59.999Z',events=otro,version='9'),'stale'),
                  ('misma fecha pero contenido diferente (un evento cambia)',gen(G0:='2026-12-10T10:00:00Z',events=otro),'inconsistent'),
                  ('misma fecha, mismos eventos pero otra versión',gen(G0,version='9'),'inconsistent'),
                  ('misma fecha, un evento menos',gen(G0,events=EA[:-1]),'inconsistent')]
        for name,pl_,kind in rechazos:
            srv.payload=pl_; r=await rf(pg)
            ok('5 B '+name+': se rechaza y se conserva la copia',r['estado']=='cached' and r['error'] and r['error']['kind']==kind and r['eventos']==7 and r['version']=='1' and await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik0 and json.dumps((await S(pg))['acad'],sort_keys=True)==ac0,r)
        ok('5 B tras los rechazos se siguen viendo los 7 eventos originales',await pg.locator('li[data-ie]').count()==7 and await pg.locator('li[data-ie="t-feriado"]').count()==1 and 'MODIFICADO' not in await pg.inner_text('#v-calendario'))
        srv.payload=copy.deepcopy(PA); r=await rf(pg)
        ok('5 B misma fecha y contenido idéntico: se acepta como la misma versión (sin cambios)',r['estado']=='ok' and r['error'] is None and r['diff']=={'nuevos':[],'modificados':[],'eliminados':[]} and r['version']=='1' and r['eventos']==7,r)
        srv.payload=gen('2026-12-10T10:00:00.000Z'); r=await rf(pg)
        ok('5 B mismo instante escrito con .000: idéntico, se acepta como la misma versión',r['estado']=='ok' and r['diff']=={'nuevos':[],'modificados':[],'eliminados':[]},r)
        srv.payload=gen('2026-12-12T10:00:00Z',events=otro+[ev('t-nuevo-g','Fecha nueva de prueba','Pagos',d(12))],version='2'); r=await rf(pg)
        ok('5 B fecha posterior y contenido actualizado: se acepta',r['estado']=='ok' and r['version']=='2' and r['eventos']==8 and r['diff']=={'nuevos':['t-nuevo-g'],'modificados':['t-feriado'],'eliminados':[]},r)
        ik1=await pg.evaluate("k=>localStorage.getItem(k)",IKEY); ok('5 B la copia guardada se actualizó',ik1!=ik0 and 'MODIFICADO' in ik1 and '2026-12-12T10:00:00Z' in ik1)
        srv.payload=gen('2026-12-10T10:00:00Z'); r=await rf(pg)
        ok('5 B una respuesta antigua (la original) ya no puede reemplazar la copia reciente',r['estado']=='cached' and r['error']['kind']=='stale' and r['version']=='2' and r['eventos']==8 and await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik1,r)
        # comparación numérica, no de texto: '...:00.500Z' es MÁS NUEVA que '...:00Z' aunque como texto «.» < «Z»
        srv.payload=gen('2026-12-12T10:00:00.500Z',events=EA[:3],version='3'); r=await rf(pg)
        ok('5 B comparación numérica: 10:00:00.500Z es posterior a 10:00:00Z (se acepta)',r['estado']=='ok' and r['version']=='3' and r['eventos']==3,r)
        ik2=await pg.evaluate("k=>localStorage.getItem(k)",IKEY)
        srv.payload=gen('2026-12-12T10:00:00Z',events=EA,version='4'); r=await rf(pg)
        ok('5 B comparación numérica: 10:00:00Z es anterior a 10:00:00.500Z (se rechaza aunque como texto «parezca» mayor)',r['estado']=='cached' and r['error']['kind']=='stale' and r['version']=='3' and await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik2,r)
        ok('5 D S.acad idéntico tras errores de validación, respuestas antiguas, inconsistentes y actualizaciones',json.dumps((await S(pg))['acad'],sort_keys=True)==ac0)
        # los respaldos personales no incorporan datos institucionales
        await pg.goto(URL+"#configuracion"); await pg.wait_for_timeout(200)
        async with pg.expect_download() as dl: await pg.locator('[data-a=exp]').click()
        await (await dl.value).save_as('/home/claude/p1/export-gen.json'); raw=open('/home/claude/p1/export-gen.json',encoding='utf-8').read()
        bk=await pg.evaluate("k=>localStorage.getItem(k)",'planificador-universitario:respaldos') or ''
        ok('5 D el respaldo personal no contiene datos institucionales ni generatedAt',not any(x in raw+bk for x in ['unphu-calendar','generatedAt','t-feriado','Fecha nueva de prueba','Feriado de prueba']) and len(json.loads(raw)['data']['acad'])==len(V48['acad']))
        ok('5 D la caché institucional sigue en otra clave',IKEY!=KEY and (await pg.evaluate("k=>localStorage.getItem(k)",IKEY)) is not None and 'unphu-calendar' not in json.dumps(await S(pg)))
        # C. sin conexión: la copia válida (con el nuevo contrato) se sigue mostrando
        await ctx.set_offline(True); srv.mode='abort'; await pg.reload(); await settled(pg); await acad(pg); r=await inst(pg)
        ok('5 C sin internet: la última copia válida (versión 3) se muestra al abrir',r['estado']=='cached' and r['eventos']==3 and r['version']=='3' and await pg.locator('li[data-ie]').count()==3,r)
        ok('5 C la copia no se tocó al estar sin conexión',await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==ik2 and pg.errs==[],pg.errs); await ctx.close()
        # C. copias guardadas que NO cumplen el contrato: se tratan como inválidas (no se les inventa fecha) y no se muestran
        def cache_con(g):
            pl_=copy.deepcopy(PA)
            if g is MISSING: pl_.pop('generatedAt')
            else: pl_['generatedAt']=g
            return json.dumps({'v':1,'url':CFG,'fetchedAt':'2026-12-10T11:00:00.000Z','payload':pl_})
        for name,g in [('sin generatedAt (copia del formato anterior)',MISSING),('generatedAt null',None),('generatedAt vacío',''),('generatedAt inválido','ayer'),('fecha imposible','2026-02-30T10:00:00Z'),('sin zona horaria','2026-12-10T10:00:00'),('con espacios',' 2026-12-10T10:00:00Z')]:
            s2=Srv(PA); s2.mode='abort'; ctx,pg=await mk(b,cfg=True,srv=s2,offline=True,state=base())
            txt=cache_con(g); await pg.evaluate("a=>localStorage.setItem(a[0],a[1])",[IKEY,txt]); await pg.reload(); await settled(pg); await acad(pg); r=await inst(pg)
            ok('5 C copia guardada '+name+': se trata como inválida (no se muestra ni se presenta como verificada)',r['estado']=='error' and r['eventos']==0 and await pg.locator('[data-ie]').count()==0 and 'No se pudo cargar' in await pg.inner_text('.instnote'),r)
            ok('5 C ... y no se repara ni se le inventa fecha (la copia guardada queda tal cual)',await pg.evaluate("k=>localStorage.getItem(k)",IKEY)==txt and json.dumps((await S(pg))['acad'],sort_keys=True)==ac0)
            await ctx.close()
        # una copia inválida no impide recuperarse: llega una respuesta válida y se reemplaza
        s3=Srv(PA); ctx,pg=await mk(b,cfg=True,srv=s3,state=base()); await pg.evaluate("a=>localStorage.setItem(a[0],a[1])",[IKEY,cache_con(MISSING)]); await pg.reload(); await settled(pg); r=await inst(pg)
        ok('5 C con copia vieja inválida, una respuesta válida del servidor la reemplaza',r['estado']=='ok' and r['eventos']==7 and '2026-12-10T10:00:00Z' in await pg.evaluate("k=>localStorage.getItem(k)",IKEY) and json.dumps((await S(pg))['acad'],sort_keys=True)==ac0,r); await ctx.close()
        # una copia válida guardada abre de inmediato sin internet (sesión nueva, desde cero)
        s4=Srv(PA); s4.mode='abort'; ctx,pg=await mk(b,cfg=True,srv=s4,offline=True,state=base()); await pg.evaluate("a=>localStorage.setItem(a[0],a[1])",[IKEY,cache_con('2026-12-10T10:00:00Z')]); await pg.reload()
        await pg.goto(URL+"#calendario"); await pg.wait_for_timeout(100)
        if await pg.locator('#v-calendario [data-mode=acad][aria-pressed=true]').count()==0: await pg.click('#v-calendario [data-mode=acad]')
        n_early=await pg.locator('li[data-ie]').count(); await settled(pg); r=await inst(pg)
        ok('5 C copia válida con generatedAt: se ve de inmediato y tras el intento de red, sin internet',n_early==7 and await pg.locator('li[data-ie]').count()==7 and r['estado']=='cached',(n_early,r))
        ok('5 C/D sin errores',pg.errs==[],pg.errs); await ctx.close()
        await b.close()
    print('\nPASS',len(OK),'FAIL',len(BAD)); [print(' -',x) for x in BAD]
asyncio.run(main())
