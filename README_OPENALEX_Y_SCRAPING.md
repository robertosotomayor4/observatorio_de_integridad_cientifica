# Piloto OpenAlex, Crossref, Retraction Watch y scraping — v1.6

## Estado

La versión v1.6 estabiliza el piloto de 30 revistas y está validada mediante GitHub Actions y pruebas de regresión.

Resultados comprobados:

- 30 revistas procesadas;
- 221 eventos explícitos y deduplicados;
- 19 eventos prioritarios;
- 12 retractaciones;
- 2 expresiones de preocupación;
- 2 remociones;
- 3 retiros;
- 0 consultas Crossref incompletas.

Los resultados automatizados no constituyen una conclusión general sobre la revista.

## Reglas estructurales

1. Se mantienen separados:
   - artículo afectado;
   - aviso editorial;
   - revista;
   - evidencia automatizada;
   - revisión humana.
2. Una retractación aislada no prueba una conducta global de la revista.
3. Una consulta vacía solo significa «sin hallazgos» cuando terminó completamente.
4. Los estados parciales, fallidos o truncados bloquean la publicación.
5. Las correcciones, erratas, corrigendas y adendas son informativas.
6. Las retractaciones, expresiones de preocupación, retiros y remociones ingresan a revisión prioritaria.
7. Un bloqueo de scraping es una limitación técnica, no una señal negativa.

## Orientación y deduplicación

La v1.6:

- fusiona relaciones recíprocas sin perder procedencia;
- orienta artículo y aviso usando título, rol de consulta y fecha como apoyo;
- conserva avisos alternativos;
- genera identificadores estables de evento;
- impide dobles conteos entre Crossref, Retraction Watch y OpenAlex;
- conserva eventos de registro único.

### Evento de registro único

Cuando el mismo DOI representa la obra retirada/removida y no existe un aviso DOI distinto comprobado:

- `work_doi` conserva el DOI;
- `notice_doi` queda vacío;
- no se inventa un aviso;
- la interfaz muestra «Fecha del evento».

Cuando existen obra y aviso diferentes, la interfaz muestra «Fecha del aviso».

## Estados de consulta

- `not_run`
- `complete_no_findings`
- `complete_with_findings`
- `partial`
- `failed`

Solo los dos estados `complete_*` permiten publicar un resultado completo.

## Revisión humana

`pending_human_review` pertenece a la evidencia automatizada. No significa que la revisión humana haya comenzado.

La fuente pública de autoridad para la revisión humana es exclusivamente:

`data/human_reviews.json`

Reglas:

- sin registro explícito → `No iniciado`;
- `En proceso` exige registro, responsable y fecha;
- la conclusión humana se publica únicamente con evidencia, responsable, fecha y decisión aprobada;
- una decisión `Observada`, una reclasificación o una ambigüedad relevante exige segunda revisión.

## Archivos principales

- `.github/workflows/openalex_evidencias_piloto.yml`
- `scripts/crossref_pilot.py`
- `scripts/validate_crossref_pilot.py`
- `scripts/build_pilot_summary.py`
- `scripts/build_web_integration.py`
- `tests/test_crossref_pilot.py`
- `tests/event_dedup.test.js`
- `tests/presentation_corrections.test.js`
- `tests/render_regression.test.js`
- `data/evidencias/crossref_updates.json`
- `data/evidencias/crossref_events_clean.json`
- `data/evidencias/web_scraping_pilot.json`
- `data/complementary/pilot_integrated.json`
- `data/piloto/resumen_piloto.md`
- `data/human_reviews.json`

## Operación

El workflow continúa siendo manual.

1. Abrir `Actions`.
2. Seleccionar `Piloto OpenAlex y evidencias v1.6`.
3. Mantener 30 revistas durante la validación humana.
4. No ampliar la cobertura hasta completar el circuito piloto.
5. Si cualquier control falla, no reejecutar sin revisar el error.
6. Registrar versión, responsable, pruebas y commit.

## Commits de referencia

- `6b58e06`: v1.4.
- `9e4d87b`: v1.5.
- `7d7c5d2`: v1.6.
- `04c42d1`: publicación de datos del piloto.
- `4332810`: corrección de estado humano y fechas.
- `9f0a088`: actualización de regresión humana.

## Pendientes

1. Revisar humanamente los 19 eventos prioritarios.
2. Asignar responsables y segunda revisión.
3. Implementar la consulta exhaustiva de retractaciones OpenAlex.
4. Ampliar Crossref/Retraction Watch solo por lotes compatibles con la capacidad humana.
5. Mantener el scraping en lotes controlados.
6. Aprobar una frecuencia de actualización.
