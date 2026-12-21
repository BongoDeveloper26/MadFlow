# Exploración de la API de EMT MobilityLabs

Generado por `ingesta/explorar_api.py` el 21/12/2026 a las 22:44.

## Límite de uso

| Campo | Valor |
|---|---|
| current | 0 |
| dailyUse | 20000 |
| owner | 0 |
| licenceUse | Please mention EMT Madrid MobilityLabs as data source. Thank you and enjoy! |
| aboutUses | If you need to extend the daily use of this API, please, register your App in Mobilitylabs and use your own X-ClientId and  passKey instead of generic login (more info in https://mobilitylabs.emtmadrid.es/doc/new-app and https://apidocs.emtmadrid.es/#api-Block_1_User_identity-login) |

## Resumen de llamadas

| Endpoint | Tiempo (ms) | Resultado |
|---|---|---|
| hola | 30 | OK |
| info_lineas | 134 | OK |
| estaciones_bicimad | 198 | OK |
| detalle_parada_72 | 260 | OK |
| llegadas_72__1 | 626 | OK |
| llegadas_72__2 | 749 | OK |
| llegadas_72__3 | 836 | OK |

## ¿Cambian las llegadas entre consultas? (cada 30 s)

| Parada | Huellas de cada consulta | Consultas distintas |
|---|---|---|
| 72 | 7c4640bec515 f6137c3b85d8 4e567d1312e6 | 3 de 3 |

Si casi todas son distintas, los datos se actualizan más rápido que el intervalo usado.

## Campos de cada endpoint

### hola

| Campo | Tipo | Ejemplo |
|---|---|---|
| `APIVersion.apiver` | str | 00110 |
| `APIVersion.description` | str | Deploy 20/02/2024 |
| `SourceCli` | str | 95.39.179.160 |
| `SourceIP` | str | 95.39.179.160 |
| `code` | str | 00 |
| `developerPortal` | str | https://mobilitylabs.emtmadrid.es |
| `instant` | str | 2026-12-21T22:44:53.813109 |
| `message` | str | Hello, here openapi.emtmadrid.es, I am running Ok and I feel |
| `morehelp` | str | https://gitlab.com/mobilitylabsmadrid |
| `poweredBy` | str | Empresa Municipal de Transportes de Madrid, S.A. |
| `versions[]` | lista (4) |  |
| `versions[]` | str | v1 |

### info_lineas

| Campo | Tipo | Ejemplo |
|---|---|---|
| `code` | str | 00 |
| `description` | str |  Data recovered OK (lapsed: 63 millsecs) |
| `data[]` | lista (238) |  |
| `data[].line` | str | 361 |
| `data[].label` | str | 001 |
| `data[].nameA` | str | ESTACION DE ATOCHA |
| `data[].nameB` | str | MONCLOA |
| `data[].group` | str | 110 |
| `data[].startDate` | str | 21/12/2026 |
| `data[].endDate` | str | 21/12/2026 |

### estaciones_bicimad

| Campo | Tipo | Ejemplo |
|---|---|---|
| `code` | str | 00 |
| `description` | str | 681 bases recovered |
| `datetime` | str | 2026-12-21T22:44:53.781487 |
| `data[]` | lista (681) |  |
| `data[].activate` | int | 1 |
| `data[].address` | str | Calle Fuencarral, 106 |
| `data[].dock_bikes` | int | 8 |
| `data[].free_bases` | int | 17 |
| `data[].geofenced_capacity` | int | 20 |
| `data[].geometry.type` | str | Point |
| `data[].geometry.coordinates[]` | lista (2) |  |
| `data[].geometry.coordinates[]` | float | -3.7021354 |
| `data[].id` | int | 1409 |
| `data[].light` | int | 2 |
| `data[].name` | str | 5 - Fuencarral |
| `data[].no_available` | int | 0 |
| `data[].number` | str | 5 |
| `data[].reservations_count` | int | 0 |
| `data[].tipo_estacionPBSC` | str | FIXED |
| `data[].total_bases` | int | 27 |
| `data[].virtualDelete` | bool | False |
| `data[].image` | str |  |
| `data[].lightNoOnTrip` | int | 2 |
| `data[].bikesGo[]` | lista (0) |  |
| `data[].overflow` | bool | False |

### detalle_parada_72

| Campo | Tipo | Ejemplo |
|---|---|---|
| `code` | str | 00 |
| `description` | str | Data recovered OK |
| `datetime` | str | 2026-12-21T22:44:53.999548 |
| `data[]` | lista (1) |  |
| `data[].stops[]` | lista (1) |  |
| `data[].stops[].stop` | str | 72 |
| `data[].stops[].name` | str | Cibeles-Casa de América |
| `data[].stops[].postalAddress` | str | Pº de Recoletos, 2 (Pza. de Cibeles) |
| `data[].stops[].geometry.type` | str | Point |
| `data[].stops[].geometry.coordinates[]` | lista (2) |  |
| `data[].stops[].geometry.coordinates[]` | float | -3.69214452424823 |
| `data[].stops[].pmv` | str | 60996 |
| `data[].stops[].dataLine[]` | lista (14) |  |
| `data[].stops[].dataLine[].line` | str | 005 |
| `data[].stops[].dataLine[].label` | str | 5 |
| `data[].stops[].dataLine[].direction` | str | B |
| `data[].stops[].dataLine[].maxFreq` | str | 22 |
| `data[].stops[].dataLine[].minFreq` | str | 10 |
| `data[].stops[].dataLine[].headerA` | str | SOL/SEVILLA |
| `data[].stops[].dataLine[].headerB` | str | CHAMARTIN |
| `data[].stops[].dataLine[].startTime` | str | 06:30 |
| `data[].stops[].dataLine[].stopTime` | str | 22:58 |
| `data[].stops[].dataLine[].dayType` | str | LA |

### llegadas_72

| Campo | Tipo | Ejemplo |
|---|---|---|
| `code` | str | 00 |
| `description` | str |  Data recovered OK  (lapsed: 511 millsecs) |
| `datetime` | str | 2026-12-21T22:44:54.263728 |
| `data[]` | lista (1) |  |
| `data[].Arrive[]` | lista (16) |  |
| `data[].Arrive[].line` | str | 27 |
| `data[].Arrive[].stop` | str | 72 |
| `data[].Arrive[].isHead` | str | False |
| `data[].Arrive[].destination` | str | PLAZA CASTILLA |
| `data[].Arrive[].deviation` | int | 0 |
| `data[].Arrive[].bus` | int | 513 |
| `data[].Arrive[].geometry.type` | str | Point |
| `data[].Arrive[].geometry.coordinates[]` | lista (2) |  |
| `data[].Arrive[].geometry.coordinates[]` | float | -3.6939172164189396 |
| `data[].Arrive[].estimateArrive` | int | 255 |
| `data[].Arrive[].DistanceBus` | int | 1173 |
| `data[].Arrive[].positionTypeBus` | str | 0 |
| `data[].StopInfo[]` | lista (1) |  |
| `data[].StopInfo[].lines[]` | lista (14) |  |
| `data[].StopInfo[].lines[].label` | str | 14 |
| `data[].StopInfo[].lines[].line` | str | 014 |
| `data[].StopInfo[].lines[].nameA` | str | CONDE DE CASAL |
| `data[].StopInfo[].lines[].nameB` | str | PIO XII |
| `data[].StopInfo[].lines[].metersFromHeader` | int | 3321 |
| `data[].StopInfo[].lines[].to` | str | B |
| `data[].StopInfo[].lines[].color` | str | 0072ce |
| `data[].StopInfo[].stopId` | str | 72 |
| `data[].StopInfo[].stopName` | str | Cibeles-Casa de América |
| `data[].StopInfo[].geometry.type` | str | Point |
| `data[].StopInfo[].geometry.coordinates[]` | lista (2) |  |
| `data[].StopInfo[].geometry.coordinates[]` | float | -3.692139136326868 |
| `data[].StopInfo[].Direction` | str | Pº de Recoletos, 2 (Pza. de Cibeles)                    |
| `data[].ExtraInfo[]` | lista (0) |  |
| `data[].Incident.ListaIncident.data[]` | lista (39) |  |
| `data[].Incident.ListaIncident.data[].title` | str | Evento sociocultural en varios distritos. Afectadas 102 líne |
| `data[].Incident.ListaIncident.data[].guid` | str | 734A91ED-5230-4077-9832-617C37BEBD2E |
| `data[].Incident.ListaIncident.data[].description` | str | El 19 de diciembre de 10:00 a 13:30 horas aproximadamente, l |
| `data[].Incident.ListaIncident.data[].pubDate` | str | Fri, 18 Dec 2026 08:53:32 GMT |
| `data[].Incident.ListaIncident.data[].rssFrom` | str | 19/12/2026 10:00:00 |
| `data[].Incident.ListaIncident.data[].rssTo` | str | 19/12/2026 13:30:00 |
| `data[].Incident.ListaIncident.data[].cause` | str | 13 - Evento socio-cultural |
| `data[].Incident.ListaIncident.data[].effect` | str | 05 - Desvío programado |
| `data[].Incident.ListaIncident.data[].moreInfo.@url` | str | http://feeds.emtmadrid.es:8082/docs/20261219-Papanoelada-Mot |
| `data[].Incident.ListaIncident.data[].moreInfo.@type` | str | application/pdf |
| `data[].Incident.ListaIncident.data[].moreInfo.@length` | str | 74655 |

## Paradas consultadas

72
