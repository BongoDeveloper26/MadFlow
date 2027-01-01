"""
descubrir_paradas.py -> Fase 1.1: elegir qué paradas va a vigilar MadFlow.

Para cada línea de configuracion.LINEAS_EMT y cada sentido:
  1. Pide a la EMT todas sus paradas, en orden de recorrido.
  2. Quita las cabeceras (primera y última parada) y elige PARADAS_POR_SENTIDO paradas
     intermedias repartidas a lo largo del recorrido.

     ¿Por qué sin cabeceras? En la cabecera los buses esperan parados a su hora de salida
     y las estimaciones no dicen nada útil. Además, la cabecera de ida es la última parada
     de la vuelta, así que se repetiría en los dos sentidos y gastaríamos cupo en balde.
  3. Lo guarda en ingesta/paradas_seleccionadas.json

Ese fichero SÍ se sube a Git: así cualquiera que clone el repo vigila las mismas paradas
y no hace falta llamar a la API para saberlo. Solo se vuelve a ejecutar si cambian las líneas.

Uso:
    python ingesta/descubrir_paradas.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuracion as cfg  # noqa: E402
from emt_cliente import ClienteEMT, ErrorEMT  # noqa: E402

# Nombres posibles de cada campo (la API no siempre usa los mismos en todos los endpoints)
CLAVES_ID = ("stop", "node", "stopId", "codStop")
CLAVES_NOMBRE = ("name", "stopName", "nombre")


def _primera(d: dict, claves):
    for c in claves:
        if c in d and d[c] not in (None, ""):
            return d[c]
    return None


def extraer_paradas(datos) -> list[dict]:
    """
    Busca dentro de la respuesta la lista de paradas, esté donde esté, y la devuelve
    normalizada: [{"parada": 72, "nombre": "...", "lon": ..., "lat": ...}, ...] en orden.
    """
    encontradas = []

    def recorrer(obj):
        if isinstance(obj, list):
            # Una lista de diccionarios que tienen id de parada -> es la lista que buscamos
            candidatos = [x for x in obj if isinstance(x, dict) and _primera(x, CLAVES_ID) is not None]
            if len(candidatos) >= 2 and not encontradas:
                encontradas.extend(candidatos)
                return
            for x in obj:
                recorrer(x)
        elif isinstance(obj, dict):
            for v in obj.values():
                recorrer(v)

    recorrer(datos.get("data", datos))

    paradas = []
    for p in encontradas:
        try:
            id_parada = int(str(_primera(p, CLAVES_ID)).split("_")[-1])
        except ValueError:
            continue
        coords = (p.get("geometry") or {}).get("coordinates") or [None, None]
        paradas.append({
            "parada": id_parada,
            "nombre": str(_primera(p, CLAVES_NOMBRE) or "").strip(),
            "lon": coords[0],
            "lat": coords[1],
        })
    return paradas


def intermedias(lista: list) -> list:
    """La lista sin la primera ni la última parada (las cabeceras)."""
    return lista[1:-1] if len(lista) > 2 else list(lista)


def repartir(lista: list, n: int) -> list:
    """Elige n elementos repartidos uniformemente, incluyendo el primero y el último."""
    if n <= 0 or not lista:
        return []
    if n >= len(lista):
        return list(lista)
    if n == 1:
        return [lista[len(lista) // 2]]
    paso = (len(lista) - 1) / (n - 1)
    return [lista[round(i * paso)] for i in range(n)]


def main():
    cliente = ClienteEMT()
    seleccion = []
    carpeta_raw = cfg.CARPETA_RAW / "paradas_linea"
    carpeta_raw.mkdir(parents=True, exist_ok=True)

    for linea, descripcion in cfg.LINEAS_EMT.items():
        print(f"Línea {linea}: {descripcion}")
        for sentido in cfg.SENTIDOS:
            try:
                datos = cliente.paradas_linea(linea, sentido)
            except ErrorEMT as e:
                print(f"  Sentido {sentido}: ERROR -> {e}")
                print("  Revisa la ruta de 'paradas_linea' en configuracion.py con la documentación (Block 3 -> line stops)")
                sys.exit(1)

            (carpeta_raw / f"linea_{linea}_sentido_{sentido}.json").write_text(
                json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

            todas = extraer_paradas(datos)
            if not todas:
                print(f"  Sentido {sentido}: no he encontrado paradas en la respuesta. "
                      f"Mira data/raw/paradas_linea/linea_{linea}_sentido_{sentido}.json")
                sys.exit(1)

            elegidas = repartir(intermedias(todas), cfg.PARADAS_POR_SENTIDO)
            print(f"  Sentido {sentido}: {len(todas)} paradas en total, elegidas:")
            for orden, p in enumerate(elegidas, 1):
                print(f"    {p['parada']:>5}  {p['nombre']}")
                seleccion.append({"linea": linea, "sentido": sentido, "orden": orden, **p})

    salida = {
        "generado": datetime.now().isoformat(timespec="seconds"),
        "paradas_por_sentido": cfg.PARADAS_POR_SENTIDO,
        "paradas": seleccion,
    }
    cfg.FICHERO_PARADAS.write_text(json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8")

    distintas = len({p["parada"] for p in seleccion})
    print(f"\n{len(seleccion)} paradas elegidas ({distintas} distintas) -> {cfg.FICHERO_PARADAS}")
    print(f"Peticiones al día consultando cada minuto: {distintas * 1440:,}".replace(",", "."))


if __name__ == "__main__":
    main()
