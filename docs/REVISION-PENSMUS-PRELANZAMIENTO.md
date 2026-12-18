# Revisión de pensums antes del lanzamiento público

> **Documento interno.** No forma parte de la interfaz del estudiante. Es la lista de control que debe completarse **antes del lanzamiento público de UniTrack**: mientras un pensum no tenga la revisión completa y su evidencia anotada, su estado sigue siendo «sin verificar».

## 1. Por qué existe

Los pensums de la biblioteca institucional se extrajeron automáticamente de los PDF de UNPHUSIST (campo `file` de cada pensum en `LIB_DATA`, dentro de `index.html`). Una extracción automática puede dejar nombres cortados, créditos que no cuadran, prerrequisitos mal leídos o períodos movidos. Por eso **ninguno está verificado**.

La interfaz del estudiante ya no muestra avisos como «pendiente de revisión», «extraído de un PDF» o «compáralo con UNPHUSIST»: muestra nombres limpios («Pensum 2024-1», «Pensum sin año»). Eso es **solo presentación**. Los metadatos internos se conservan intactos en los datos y este documento es el lugar donde se lleva el estado de revisión:

| Metadato interno | Dónde vive | Qué significa |
| --- | --- | --- |
| `status` | `LIB_DATA.pensums[]` | `extraido` = salido del PDF sin verificar. Solo pasa a `verificado`/`oficial`/`publicado` con evidencia (sección 3). |
| `file` | `LIB_DATA.pensums[]` | PDF de origen (fuente del pensum). |
| `label` | `LIB_DATA.pensums[]` | Nombre de la versión tal como salió del archivo. El año que se muestra sale **solo** de este texto: nunca se inventa. |
| `chk` | `LIB_DATA.pensums[]` | Comprobación que hizo el extractor (p. ej. créditos por período = totales impresos en el PDF). No sustituye la revisión humana. |
| `added` | `LIB_DATA.pensums[]` | Fecha en que entró a la biblioteca. |
| `meta.review` | pensum personal del estudiante | `pendiente` / `revisado`: lo marca el propio estudiante en «Información de mi pensum». No cambia el estado de la biblioteca. |

Está **prohibido** declarar un pensum como oficial o verificado sin haberlo comprobado, inventar años para pensums sin fecha confirmada, o corregir materias, créditos o períodos sin evidencia.

## 2. Lista de control por carrera y versión

Para **cada** pensum de la sección 4, completar todos estos puntos comparando con la información institucional disponible (pensum oficial en UNPHUSIST, reglamento o documento de la escuela):

1. **Nombre correcto de la carrera** (tal como lo escribe la UNPHU).
2. **Año o versión del pensum** (confirmar el año; si no hay fecha confirmada se queda «sin año»).
3. **Cantidad de materias** (coincide con el documento institucional).
4. **Distribución por períodos** (cada materia en el período correcto).
5. **Créditos** (por materia y total).
6. **Nombres de materias** (sin cortes ni errores de lectura).
7. **Códigos de materias**, si existen (sin duplicados ni caracteres cambiados).
8. **Prerrequisitos** y correquisitos (y mínimos de créditos aprobados).
9. **Optativas / electivas** (cuáles son y cuántas se exigen).
10. **Materias comunes** con otras carreras (mismo código y mismo nombre/créditos).
11. **Comparación con la información institucional disponible** (anotar documento, fecha y quién la hizo).

## 3. Cómo se marca una revisión

- Una casilla `[x]` solo se marca con **evidencia**: documento institucional concreto (nombre, versión/fecha) y quién lo comprobó.
- Anotar la evidencia en la columna «Evidencia / observaciones» de la tabla de la carrera, en el mismo commit que cambie cualquier dato.
- Cuando los 11 puntos estén completos y con evidencia, el responsable cambia el estado a `verificado` (o `oficial` si es un documento oficial) y deja constancia aquí. Solo entonces puede cambiar `status` en `LIB_DATA`.
- Cualquier diferencia detectada se anota en «Diferencias detectadas» **antes** de corregir; las correcciones de datos son una tarea aparte (no forman parte de este documento ni de la limpieza de presentación).
- **Este checklist es obligatorio antes del lanzamiento público.** Estado global actual: **0 de 25 pensums verificados.**

## 4. Estado de revisión por pensum

| Carrera | Versión mostrada | Estado | Revisión |
| --- | --- | --- | --- |
| Licenciatura en Arquitectura y Urbanismo | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Diseño de Interiores | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Doctor en Medicina | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Doctor en Medicina Veterinaria | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Doctor en Odontología | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Farmacia | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Ingeniería Agronómica, mención Producción de Cultivos | Pensum sin año | Extraído del PDF · sin verificar | 0/11 |
| Ingeniería Civil | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Ingeniería Geomática | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Ingeniería Industrial | Pensum sin año | Extraído del PDF · sin verificar | 0/11 |
| Ingeniería Química | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Ingeniería en Sistemas Computacionales | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Técnico en Agrimensura | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Administración Hotelera | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Administración de Empresas | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Contabilidad y Auditoría | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Derecho | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Gestión Aeronáutica | Pensum sin año | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Mercadotecnia | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Negocios Internacionales | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Educación, mención Educación Especial | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Educación, orientación Matemática y Física | Pensum sin año | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Psicología Clínica | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Psicología Educativa | Pensum 2024-1 | Extraído del PDF · sin verificar | 0/11 |
| Licenciatura en Psicología Organizacional | Pensum sin año | Extraído del PDF · sin verificar | 0/11 |

## 5. Detalle por carrera

Las cifras de cada ficha se calcularon desde `LIB_DATA` el 2026-12-18 y son lo que hay que **comparar con el documento institucional**; no son una verificación.

### Licenciatura en Arquitectura y Urbanismo — Pensum 2024-1

- **Facultad:** Facultad de Arquitectura y Artes · **Id:** `pen-arq-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-arquitectura-y-urbanismo_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 77 materias · 12 períodos · 228 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 9/21 · P2: 9/21 · P3: 9/21 · P4: 7/21 · P5: 7/21 · P6: 7/20 · P7: 6/20 · P8: 6/21 · P9: 6/20 · P10: 5/18 · P11: 4/15 · P12: 2/9
- **Prerrequisitos:** 59 materias con prerrequisito · 6 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 19 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 228 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Diseño de Interiores — Pensum 2024-1

- **Facultad:** Facultad de Arquitectura y Artes · **Id:** `pen-int-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-diseno-de-interiores_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 68 materias · 12 períodos · 207 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/20 · P2: 7/19 · P3: 7/21 · P4: 6/19 · P5: 6/19 · P6: 6/19 · P7: 6/19 · P8: 7/21 · P9: 6/17 · P10: 5/16 · P11: 3/11 · P12: 1/6
- **Prerrequisitos:** 49 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 12 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 207 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Doctor en Medicina — Pensum 2024-1

- **Facultad:** Facultad de Ciencias de la Salud · **Id:** `pen-med-1` · **Estado interno:** `extraido` · **Archivo de origen:** `doctor-en-medicina_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 98 materias · 16 períodos · 418 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 12/28 · P2: 12/27 · P3: 12/31 · P4: 11/28 · P5: 8/25 · P6: 8/24 · P7: 6/23 · P8: 6/23 · P9: 8/23 · P10: 1/28 · P11: 1/28 · P12: 1/28 · P13: 4/33 · P14: 2/24 · P15: 3/23 · P16: 3/22
- **Prerrequisitos:** 60 materias con prerrequisito · 56 con correquisito · 51 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 38 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 30.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (16 períodos, 418 créditos). Los laboratorios aparecen con 0 créditos, como en el documento.

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Doctor en Medicina Veterinaria — Pensum 2024-1

- **Facultad:** Facultad de Ciencias de la Salud · **Id:** `pen-vet-1` · **Estado interno:** `extraido` · **Archivo de origen:** `doctor-en-medicina-veterinaria_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 59 materias · 13 períodos · 202 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 6/19 · P2: 6/19 · P3: 5/19 · P4: 5/17 · P5: 5/16 · P6: 5/17 · P7: 5/17 · P8: 6/20 · P9: 5/17 · P10: 6/17 · P11: 2/8 · P12: 2/10 · P13: 1/6
- **Prerrequisitos:** 45 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 1 referencias a códigos que no están en este pensum (**revisar**).
- **Materias comunes:** 14 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los impresos, salvo el período 3: el PDF imprime 32 y las asignaturas suman 19. Además la cabecera dice 213 créditos y las asignaturas suman 202. Pendiente de revisar.

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Doctor en Odontología — Pensum 2024-1

- **Facultad:** Facultad de Ciencias de la Salud · **Id:** `pen-odo-1` · **Estado interno:** `extraido` · **Archivo de origen:** `doctor-en-odontologia_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 93 materias · 14 períodos · 227 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 10/28 · P2: 7/22 · P3: 8/22 · P4: 10/22 · P5: 9/18 · P6: 9/17 · P7: 7/13 · P8: 7/15 · P9: 6/12 · P10: 6/14 · P11: 7/16 · P12: 5/10 · P13: 1/12 · P14: 1/6
- **Prerrequisitos:** 70 materias con prerrequisito · 47 con correquisito · 28 con mínimo de créditos · 136 referencias a códigos que no están en este pensum (**revisar**).
- **Materias comunes:** 17 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (14 períodos, 227 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Farmacia — Pensum 2024-1

- **Facultad:** Facultad de Ciencias de la Salud · **Id:** `pen-far-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-farmacia_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 105 materias · 13 períodos · 256 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 10/23 · P2: 10/24 · P3: 9/22 · P4: 11/22 · P5: 10/24 · P6: 10/24 · P7: 9/23 · P8: 9/20 · P9: 8/20 · P10: 8/20 · P11: 9/22 · P12: 1/6 · P13: 1/6
- **Prerrequisitos:** 83 materias con prerrequisito · 72 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 42 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (13 períodos, 256 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Ingeniería Agronómica, mención Producción de Cultivos — Pensum sin año

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-agr-1` · **Estado interno:** `extraido` · **Archivo de origen:** `ingenieria-agronomica-mencion-produccion-de-cultivos.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 112 materias · 13 períodos · 241 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 9/21 · P2: 8/20 · P3: 10/21 · P4: 8/20 · P5: 9/21 · P6: 11/22 · P7: 11/21 · P8: 9/20 · P9: 13/21 · P10: 11/20 · P11: 11/20 · P12: 1/8 · P13: 1/6
- **Prerrequisitos:** 89 materias con prerrequisito · 80 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 35 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (13 períodos, 241 créditos). Los períodos 8, 11 no traen total impreso en el PDF; el total del plan sí coincide.

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Ingeniería Civil — Pensum 2024-1

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-civ-1` · **Estado interno:** `extraido` · **Archivo de origen:** `ingenieria-civil_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 76 materias · 13 períodos · 237 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/21 · P2: 6/21 · P3: 7/20 · P4: 6/19 · P5: 7/20 · P6: 6/20 · P7: 6/19 · P8: 6/20 · P9: 6/18 · P10: 7/20 · P11: 6/20 · P12: 4/13 · P13: 1/6
- **Prerrequisitos:** 59 materias con prerrequisito · 2 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 42 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (13 períodos, 237 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Ingeniería Geomática — Pensum 2024-1

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-geo-1` · **Estado interno:** `extraido` · **Archivo de origen:** `ingenieria-geomatica_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 66 materias · 12 períodos · 214 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 5/15 · P2: 5/16 · P3: 5/16 · P4: 6/16 · P5: 6/18 · P6: 6/17 · P7: 5/18 · P8: 6/19 · P9: 6/21 · P10: 5/18 · P11: 5/17 · P12: 6/23
- **Prerrequisitos:** 46 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 40 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 214 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Ingeniería Industrial — Pensum sin año

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-ind-1` · **Estado interno:** `extraido` · **Archivo de origen:** `ingenieria-industrial.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 82 materias · 13 períodos · 246 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 7/21 · P2: 7/21 · P3: 8/21 · P4: 8/20 · P5: 7/19 · P6: 7/19 · P7: 7/20 · P8: 6/21 · P9: 7/19 · P10: 6/19 · P11: 7/21 · P12: 4/19 · P13: 1/6
- **Prerrequisitos:** 63 materias con prerrequisito · 10 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 37 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (13 períodos, 246 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Ingeniería Química — Pensum 2024-1

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-qui-1` · **Estado interno:** `extraido` · **Archivo de origen:** `ingenieria-quimica_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 72 materias · 13 períodos · 237 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 7/20 · P2: 6/19 · P3: 5/17 · P4: 6/19 · P5: 6/19 · P6: 7/20 · P7: 5/19 · P8: 5/20 · P9: 7/24 · P10: 8/25 · P11: 5/20 · P12: 4/9 · P13: 1/6
- **Prerrequisitos:** 52 materias con prerrequisito · 17 con correquisito · 7 con mínimo de créditos · 12 referencias a códigos que no están en este pensum (**revisar**).
- **Materias comunes:** 33 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (13 períodos, 237 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Ingeniería en Sistemas Computacionales — Pensum 2024-1

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-sis-1` · **Estado interno:** `extraido` · **Archivo de origen:** `ingenieria-en-sistemas-computacionales_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 71 materias · 12 períodos · 216 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 7/18 · P2: 7/19 · P3: 7/21 · P4: 7/21 · P5: 6/19 · P6: 7/20 · P7: 6/18 · P8: 6/18 · P9: 6/18 · P10: 5/15 · P11: 5/15 · P12: 2/14
- **Prerrequisitos:** 56 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 2 referencias a códigos que no están en este pensum (**revisar**).
- **Materias comunes:** 31 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 2.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 216 créditos). Este PDF no trae horas teóricas ni prácticas por asignatura.

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Técnico en Agrimensura — Pensum 2024-1

- **Facultad:** Facultad de Ciencias y Tecnología · **Id:** `pen-agm-1` · **Estado interno:** `extraido` · **Archivo de origen:** `tecnico-en-agrimensura_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 36 materias · 7 períodos · 110 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 6/18 · P2: 6/20 · P3: 6/19 · P4: 6/16 · P5: 5/15 · P6: 6/17 · P7: 1/5
- **Prerrequisitos:** 22 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 34 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (7 períodos, 110 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Administración Hotelera — Pensum 2024-1

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-aho-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-administracion-hotelera_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 76 materias · 11 períodos · 223 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 9/23 · P2: 7/24 · P3: 9/24 · P4: 7/20 · P5: 8/24 · P6: 7/20 · P7: 8/22 · P8: 7/22 · P9: 7/20 · P10: 6/18 · P11: 1/6
- **Prerrequisitos:** 53 materias con prerrequisito · 11 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 27 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (11 períodos, 223 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Administración de Empresas — Pensum 2024-1

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-ade-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-administracion-de-empresas_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 54 materias · 9 períodos · 175 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/22 · P2: 6/19 · P3: 6/21 · P4: 7/22 · P5: 7/22 · P6: 6/19 · P7: 6/18 · P8: 7/20 · P9: 1/12
- **Prerrequisitos:** 39 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 42 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (9 períodos, 175 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Contabilidad y Auditoría — Pensum 2024-1

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-con-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-contabilidad-y-auditoria_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 55 materias · 9 períodos · 179 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 7/21 · P2: 7/20 · P3: 6/21 · P4: 6/19 · P5: 7/21 · P6: 7/23 · P7: 7/21 · P8: 7/21 · P9: 1/12
- **Prerrequisitos:** 40 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 35 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (9 períodos, 179 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Derecho — Pensum 2024-1

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-der-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-derecho_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 89 materias · 13 períodos · 262 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/21 · P2: 7/21 · P3: 8/23 · P4: 7/21 · P5: 7/21 · P6: 7/22 · P7: 7/21 · P8: 7/21 · P9: 7/22 · P10: 7/21 · P11: 8/21 · P12: 8/21 · P13: 1/6
- **Prerrequisitos:** 72 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 15 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (13 períodos, 262 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Gestión Aeronáutica — Pensum sin año

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-aer-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-gestion-aeronautica.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 64 materias · 11 períodos · 206 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 7/18 · P2: 7/20 · P3: 6/20 · P4: 7/19 · P5: 6/20 · P6: 6/22 · P7: 6/20 · P8: 6/19 · P9: 6/20 · P10: 5/17 · P11: 2/11
- **Prerrequisitos:** 41 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 30 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (11 períodos, 206 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Mercadotecnia — Pensum 2024-1

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-mer-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-mercadotecnia_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 54 materias · 9 períodos · 175 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 7/19 · P2: 6/19 · P3: 6/21 · P4: 6/19 · P5: 7/22 · P6: 7/21 · P7: 7/20 · P8: 7/22 · P9: 1/12
- **Prerrequisitos:** 40 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 32 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (9 períodos, 175 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Negocios Internacionales — Pensum 2024-1

- **Facultad:** Facultad de Ciencias Sociales y Jurídicas · **Id:** `pen-nin-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-negocios-internacionales_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 66 materias · 10 períodos · 211 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/22 · P2: 8/24 · P3: 7/24 · P4: 7/22 · P5: 7/22 · P6: 7/22 · P7: 7/21 · P8: 7/21 · P9: 7/21 · P10: 1/12
- **Prerrequisitos:** 48 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 29 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (10 períodos, 211 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Educación, mención Educación Especial — Pensum 2024-1

- **Facultad:** Facultad de Humanidades y Educación · **Id:** `pen-esp-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-educacion-mencion-educacion-especial_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 59 materias · 11 períodos · 184 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/20 · P2: 7/19 · P3: 6/18 · P4: 5/17 · P5: 6/20 · P6: 5/17 · P7: 5/18 · P8: 6/20 · P9: 5/16 · P10: 5/13 · P11: 1/6
- **Prerrequisitos:** 37 materias con prerrequisito · 2 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 14 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (11 períodos, 184 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Educación, orientación Matemática y Física — Pensum sin año

- **Facultad:** Facultad de Humanidades y Educación · **Id:** `pen-emf-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-educacion-orientacion-matematica-y-fisica.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 71 materias · 12 períodos · 209 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/19 · P2: 7/21 · P3: 6/19 · P4: 6/18 · P5: 7/18 · P6: 7/19 · P7: 6/20 · P8: 5/19 · P9: 6/20 · P10: 6/17 · P11: 6/16 · P12: 1/3
- **Prerrequisitos:** 50 materias con prerrequisito · 12 con correquisito · 1 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 9 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 209 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Psicología Clínica — Pensum 2024-1

- **Facultad:** Facultad de Humanidades y Educación · **Id:** `pen-pcl-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-psicologia-clinica_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 74 materias · 12 períodos · 241 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/22 · P2: 8/23 · P3: 7/18 · P4: 7/21 · P5: 7/19 · P6: 7/21 · P7: 7/23 · P8: 7/22 · P9: 7/23 · P10: 4/22 · P11: 4/21 · P12: 1/6
- **Prerrequisitos:** 59 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 44 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 241 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Psicología Educativa — Pensum 2024-1

- **Facultad:** Facultad de Humanidades y Educación · **Id:** `pen-ped-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-psicologia-educativa_2024-1.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 73 materias · 12 períodos · 236 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/22 · P2: 7/20 · P3: 8/21 · P4: 7/21 · P5: 8/22 · P6: 7/22 · P7: 7/21 · P8: 6/20 · P9: 7/22 · P10: 4/21 · P11: 3/18 · P12: 1/6
- **Prerrequisitos:** 48 materias con prerrequisito · 0 con correquisito · 1 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 46 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 236 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

### Licenciatura en Psicología Organizacional — Pensum sin año

- **Facultad:** Facultad de Humanidades y Educación · **Id:** `pen-por-1` · **Estado interno:** `extraido` · **Archivo de origen:** `licenciatura-en-psicologia-organizacional.pdf` · **Añadido:** 2026-12-15
- **Cifras para comparar:** 73 materias · 12 períodos · 237 créditos · 0 electivas/optativas.
- **Distribución por períodos (materias / créditos):** P1: 8/22 · P2: 7/20 · P3: 8/21 · P4: 7/21 · P5: 8/22 · P6: 7/21 · P7: 6/20 · P8: 7/22 · P9: 7/22 · P10: 4/22 · P11: 3/18 · P12: 1/6
- **Prerrequisitos:** 51 materias con prerrequisito · 0 con correquisito · 0 con mínimo de créditos · 0 referencias a códigos que no están en este pensum.
- **Materias comunes:** 48 códigos aparecen también en otro pensum de la biblioteca. **Materias sin créditos:** 0.
- **Comprobación del extractor (`chk`):** Créditos por período iguales a los totales impresos en el PDF (12 períodos, 237 créditos).

| # | Punto de control | Hecho | Evidencia / observaciones |
| --- | --- | --- | --- |
| 1 | Nombre correcto de la carrera | [ ] | |
| 2 | Año o versión del pensum | [ ] | |
| 3 | Cantidad de materias | [ ] | |
| 4 | Distribución por períodos | [ ] | |
| 5 | Créditos | [ ] | |
| 6 | Nombres de materias | [ ] | |
| 7 | Códigos de materias | [ ] | |
| 8 | Prerrequisitos y correquisitos | [ ] | |
| 9 | Optativas / electivas | [ ] | |
| 10 | Materias comunes | [ ] | |
| 11 | Comparación con la información institucional | [ ] | |

**Diferencias detectadas / información pendiente de confirmar:** _(ninguna anotada todavía)_

**Estado de revisión:** SIN VERIFICAR · **Revisó:** — · **Fecha:** —

