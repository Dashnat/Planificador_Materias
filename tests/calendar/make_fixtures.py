"""Genera la instantánea SINTÉTICA usada por las pruebas (sin red).

Reproduce la estructura observada en la página oficial el 2026-12-16 (secciones section-*, tablas con encabezado de dos
filas, pestañas de recinto y datos embebidos RSC) a partir de datos_sd.tsv (transcripción de lo que mostraba la
vista de Santo Domingo) y de las listas de convocatorias POMA/PACE observadas. NO es una captura real: una instantánea
real se obtiene con `python -m tools.calendar.run --live` y debe revalidarse contra el parser.

    python tests/calendar/make_fixtures.py         (desde la raíz del repositorio)
"""
import datetime
import hashlib
import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'fixtures', 'calendar', 'web-sintetica-2026-12-16')
SECTIONS = {'ADMISIONES': ('admisiones', 'Admisiones'), 'MATRICULACIÓN': ('matriculacion', 'Matriculación'),
            'ACADÉMICO': ('academico', 'Académico'), 'PRUEBAS': ('pruebas', 'Pruebas'),
            'GRADUACIONES': ('graduaciones', 'Graduaciones'), 'PAGOS': ('pagos', 'Pagos')}
STD_PERIODS = ['Enero-Abril', 'Mayo-Agosto', 'Septiembre-Diciembre']
GRAD_PERIODS = ['ENERO — ESPECIAL', 'ABRIL — ORDINARIA*', 'JULIO — ESPECIAL', 'NOVIEMBRE — ORDINARIA*']
SD_GEN = ['2027-01-11', '2027-01-18', '2027-02-01', '2027-02-08', '2027-02-15', '2027-02-22', '2027-03-01', '2027-03-08',
          '2027-03-29', '2027-04-05', '2027-04-12', '2027-04-19']
SD_EDU = ['2027-03-19']
LV_GEN = ['2027-01-15', '2027-01-29', '2027-02-05', '2027-02-12', '2027-02-19', '2027-02-26', '2027-03-05', '2027-03-12',
          '2027-04-02', '2027-04-16']


def dmy(iso):
    y, m, d = iso.split('-')
    return '%s/%s/%s' % (d, m, y[2:])


def read_tsv():
    data, cur = {}, None
    with open(os.path.join(HERE, 'datos_sd.tsv'), encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line:
                continue
            if '\t' not in line:
                cur = SECTIONS[line.strip()][0]
                data[cur] = []
            else:
                parts = line.split('\t')
                data[cur].append((parts[0], parts[1:]))
    return data


def iso(t):
    d, m, y = t.split('/')
    return '20%s-%s-%s' % (y, m, d)


def table_html(sec, periods, rows):
    h = ['<section id="section-%s" class="x"><h2>%s</h2><table><thead><tr><th rowspan="2">Actividad</th>' % (sec, sec.upper())]
    h += ['<th colspan="2">%s</th>' % html.escape(p) for p in periods] + ['</tr><tr>']
    h += ['<th>Inicio</th><th>Final</th>'] * len(periods) + ['</tr></thead><tbody>']
    for label, cells in rows:
        h.append('<tr><td>%s</td>' % html.escape(label))
        h += ['<td><span>%s</span></td>' % html.escape(c) for c in cells] + ['</tr>']
    h.append('</tbody></table></section>')
    return ''.join(h)


def tabs_html(selected):
    t = '<div role="tablist">'
    for name in ('Santo Domingo', 'La Vega'):
        t += '<button role="tab" aria-selected="%s"><span>%s</span></button>' % ('true' if name == selected else 'false', name)
    return t + '</div>'


def dom_view(view, data):
    body = tabs_html('Santo Domingo' if view == 'santo-domingo' else 'La Vega')
    if view == 'santo-domingo':
        for key, (sec, _name) in SECTIONS.items():
            rows = data[sec]
            periods = GRAD_PERIODS if sec == 'graduaciones' else STD_PERIODS
            body += table_html(sec, periods, rows)
    else:
        body += table_html('academico', ['Enero-Abril'], [('example message', ['15/09/26', '20/09/26'])])
        body += table_html('pruebas', ['Enero-Abril', 'Mayo-Agosto'],
                           [('POMA/PACE Carreras generales (La Vega)', ['15/01/27', '15/01/27', '02/04/27', '02/04/27'])])
    return '<main>%s</main>' % body


def records(data):
    recs, n = [], 0

    def add(label, category, date, end=None, period=None, campus=None, featured=None):
        nonlocal n
        n += 1
        r = {'label': label, 'createdAt': '2026-03-17T02:50:05.590Z', 'category': category, 'date': date}
        if end and end != date:
            r['endDate'] = end
        if period:
            r['period'] = period
        if campus:
            r['campus'] = campus
        if featured is not None:
            r['featured'] = featured
        r['updatedAt'] = '2026-09-14T19:22:06.046Z'
        r['id'] = 'fx%04d' % n
        recs.append(r)

    for sec, (_k, name) in ((v[0], v) for v in SECTIONS.values()):
        periods = GRAD_PERIODS if sec == 'graduaciones' else STD_PERIODS
        for label, cells in data[sec]:
            if label.startswith('POMA/PACE'):
                continue
            for k, p in enumerate(periods):
                a, b = cells[2 * k], cells[2 * k + 1]
                if a == '/' and b == '/':
                    continue
                camp = 'santo-domingo' if label == 'Fecha límite para Medicina' else None
                add(label, name, iso(a), iso(b), p.split(' ')[0].lower().replace('-', '-') if sec != 'graduaciones' else p.split(' ')[0].lower(), camp)
    # registros repetidos con otra capitalización, como en la página real
    add('Encuentro de acogida a estudiantes de nuevo ingreso Grado', 'Académico', '2027-01-05', None, 'enero-abril')
    add('Encuentro de acogida a estudiantes de nuevo ingreso POSTGRADO', 'Académico', '2027-09-01', None, 'septiembre-diciembre')
    add('example message', 'Académico', '2026-09-15', '2026-09-20', 'enero-abril', 'la-vega')
    for d in SD_GEN:
        add('POMA/PACE Carreras generales (Santo Domingo)', 'Pruebas', d, campus='santo-domingo')
    for d in SD_EDU:
        add('POMA/PACE Carreras Educación (Santo Domingo)', 'Pruebas', d, campus='santo-domingo')
    for d in LV_GEN:
        add('POMA/PACE Carreras generales (La Vega)', 'Pruebas', d, campus='la-vega')
    return recs


def raw_html(recs):
    chunk = '1:"$Sreact.fragment"\n0:' + json.dumps({'P': None, 'initialData': {'items': recs}}, ensure_ascii=False) + '\n'
    return '<!DOCTYPE html><html><body><main>(contenido)</main><script>self.__next_f.push([1,%s])</script></body></html>' % json.dumps(chunk, ensure_ascii=False)


def main():
    data = read_tsv()
    recs = records(data)
    os.makedirs(OUT, exist_ok=True)
    meta = {'synthetic': True, 'note': 'Instantánea SINTÉTICA generada por tests/calendar/make_fixtures.py; no es una captura real.',
            'sourceUrl': 'https://unphu.edu.do/admisiones/calendario', 'capturedAtUtc': '2026-12-16T21:00:00Z', 'views': {}}
    for view in ('santo-domingo', 'la-vega'):
        raw, dom = raw_html(recs), dom_view(view, data)
        for suffix, text in (('raw', raw), ('dom', dom)):
            with open(os.path.join(OUT, '%s.%s.html' % (view, suffix)), 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
        meta['views'][view] = {'url': 'https://unphu.edu.do/admisiones/calendario' + ('' if view == 'santo-domingo' else '?campus=la-vega'),
                               'httpStatus': 200, 'rawSha256': hashlib.sha256(raw.encode()).hexdigest(), 'domSha256': hashlib.sha256(dom.encode()).hexdigest()}
    with open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print('Instantánea sintética escrita en', os.path.normpath(OUT), '-', len(recs), 'registros')


if __name__ == '__main__':
    main()
