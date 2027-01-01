"""Tests del cargador GTFS con un GTFS de juguete (dos líneas, solo nos quedamos con la 687)."""
import io
import zipfile
from datetime import date

import pytest

import cargar_gtfs as g

GTFS = {
    "routes.txt": "route_id,route_short_name,route_long_name\n8__687___,687,Madrid (Moncloa) - Collado Villalba\n8__691___,691,Otra linea\n",
    "trips.txt": ("route_id,service_id,trip_id,trip_headsign,direction_id\n"
                  "8__687___,LAB,T1,Collado Villalba,0\n8__687___,FES,T2,Madrid (Moncloa),1\n8__691___,LAB,T9,Otra,0\n"),
    "stop_times.txt": ("trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                       "T1,07:00:00,07:00:00,P_MONCLOA,1\nT1,07:45:00,07:45:00,P_VILLALBA,2\n"
                       "T2,25:10:00,25:10:00,P_VILLALBA,1\nT9,08:00:00,08:00:00,P_OTRA,1\n"),
    "stops.txt": ("stop_id,stop_code,stop_name,stop_lat,stop_lon\nP_MONCLOA,11111,Moncloa,40.43,-3.71\n"
                  "P_VILLALBA,22222,Collado Villalba,40.63,-4.00\nP_OTRA,33333,Otra,40.0,-3.0\n"),
    "calendar.txt": ("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                     "LAB,1,1,1,1,1,0,0,20270101,20271231\nFES,0,0,0,0,0,1,1,20270101,20271231\n"),
    "calendar_dates.txt": "service_id,date,exception_type\nLAB,20270106,2\nFES,20270106,1\n",
}


def zip_gtfs(ficheros, anidado=False):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, c in ficheros.items():
            z.writestr(n, "\ufeff" + c)       # con BOM, como muchos GTFS reales
    if not anidado:
        return buf
    fuera = io.BytesIO()
    with zipfile.ZipFile(fuera, "w") as z:
        z.writestr("google_transit_M89.zip", buf.getvalue())
    return fuera


def test_hora_a_segundos_admite_mas_de_24h():
    assert g.hora_a_segundos("07:45:00") == 27900
    assert g.hora_a_segundos("25:10:00") == 90600
    assert g.hora_a_segundos("") is None


def test_fecha_gtfs():
    assert g.fecha_gtfs("20270106") == date(2027, 1, 6)
    assert g.fecha_gtfs("mal") is None


@pytest.mark.parametrize("anidado", [False, True])
def test_extraer_solo_la_687(tmp_path, anidado):
    f = tmp_path / "gtfs.zip"
    f.write_bytes(zip_gtfs(GTFS, anidado).getvalue())
    filas = g.extraer_lineas(g.abrir_gtfs(f), {"687"}, "crtm")

    assert [r[2] for r in filas["rutas"]] == ["687"]
    assert {v[1] for v in filas["viajes"]} == {"T1", "T2"}                  # T9 es de la 691
    assert {p[1] for p in filas["paradas"]} == {"P_MONCLOA", "P_VILLALBA"}  # P_OTRA fuera
    assert ("crtm", "T2", 1, "P_VILLALBA", "25:10:00", 90600) in filas["horarios"]
    lab = next(c for c in filas["calendario"] if c[1] == "LAB")
    assert lab[2:9] == (True, True, True, True, True, False, False) and lab[9] == date(2027, 1, 1)
    assert ("crtm", "LAB", date(2027, 1, 6), 2) in filas["calendario_excepciones"]


def test_zip_que_no_es_gtfs(tmp_path):
    f = tmp_path / "otro.zip"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("hola.txt", "nada")
    with pytest.raises(SystemExit):
        g.abrir_gtfs(f)
