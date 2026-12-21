"""
explorar_api.py -> Fase 0: conocer los datos reales de la EMT antes de diseñar nada.

Hace login, llama a cada endpoint que va a usar MadFlow y genera:
  - data/raw/exploracion/AAAAMMDD_HHMMSS/*.json   respuestas tal cual (para mirarlas con calma)
  - docs/exploracion_api.md                       informe: campos, tipos, ejemplos, latencia,
                                                   límite diario y si los datos cambian entre consultas

Uso (desde la raíz del proyecto, con el .venv activado):
    python ingesta/explorar_api.py
    python ingesta/explorar_api.py --paradas 72 1234 --repeticiones 4 --intervalo 30

Gasta pocas peticiones: unas 4 + (paradas x repeticiones).
"""
import argparse
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import configuracion as cfg  # noqa: E402
from emt_cliente import ClienteEMT, ErrorEMT  # noqa: E402


# ----------------------------------------------------------------------
# Describir la estructura de un JSON: ruta de cada campo, tipo y un ejemplo
# ----------------------------------------------------------------------
def describir(obj, ruta="", filas=None):
    """Recorre el JSON. De las listas solo mira el primer elemento (los demás son iguales)."""
    filas = [] if filas is None else filas
    if isinstance(obj, dict):
        for clave, valor in obj.items():
            describir(valor, f"{ruta}.{clave}" if ruta else clave, filas)
    elif isinstance(obj, list):
        filas.append((f"{ruta}[]", f"lista ({len(obj)})", ""))
        if obj:
            describir(obj[0], f"{ruta}[]", filas)
    else:
        ejemplo = "" if obj is None else str(obj)
        filas.append((ruta, type(obj).__name__, ejemplo[:60]))
    return filas


def huella(datos) -> str:
    """Huella del contenido útil (sin la marca de tiempo), para saber si ha cambiado."""
    util = {k: v for k, v in datos.items() if k not in ("datetime", "description")}
    return hashlib.sha256(json.dumps(util, sort_keys=True, default=str).encode()).hexdigest()[:12]


def llamar(nombre, funcion, carpeta, resultados):
    """Llama a un endpoint, mide el tiempo, guarda el JSON y apunta el resultado."""
    inicio = time.perf_counter()
    try:
        datos = funcion()
        error = None
    except ErrorEMT as e:
        datos, error = None, str(e)
    ms = round((time.perf_counter() - inicio) * 1000)

    if datos is not None:
        (carpeta / f"{nombre}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    resultados.append({"nombre": nombre, "ms": ms, "error": error, "datos": datos})
    estado = "OK" if error is None else f"ERROR: {error}"
    print(f"  {nombre:<32} {ms:>6} ms  {estado}")
    return datos


# ----------------------------------------------------------------------
# Informe en Markdown
# ----------------------------------------------------------------------
def escribir_informe(resultados, cambios, contador, momento, paradas, intervalo) -> Path:
    l = []
    l.append("# Exploración de la API de EMT MobilityLabs\n")
    l.append(f"Generado por `ingesta/explorar_api.py` el {momento:%d/%m/%Y a las %H:%M}.\n")

    l.append("## Límite de uso\n")
    if contador:
        l.append("| Campo | Valor |\n|---|---|")
        for clave, valor in contador.items():
            if not isinstance(valor, (dict, list)):
                l.append(f"| {clave} | {valor} |")
    else:
        l.append("El login no ha devuelto `apiCounter`.")
    l.append("")

    l.append("## Resumen de llamadas\n")
    l.append("| Endpoint | Tiempo (ms) | Resultado |\n|---|---|---|")
    for r in resultados:
        l.append(f"| {r['nombre']} | {r['ms']} | {'OK' if r['error'] is None else r['error']} |")
    l.append("")

    if cambios:
        l.append(f"## ¿Cambian las llegadas entre consultas? (cada {intervalo} s)\n")
        l.append("| Parada | Huellas de cada consulta | Consultas distintas |\n|---|---|---|")
        for parada, huellas in cambios.items():
            l.append(f"| {parada} | {' '.join(huellas)} | {len(set(huellas))} de {len(huellas)} |")
        l.append("\nSi casi todas son distintas, los datos se actualizan más rápido que el intervalo usado.\n")

    l.append("## Campos de cada endpoint\n")
    vistos = set()
    for r in resultados:
        base = r["nombre"].split("__")[0]          # llegadas_72__1 y llegadas_72__2 son el mismo
        if r["datos"] is None or base in vistos:
            continue
        vistos.add(base)
        l.append(f"### {base}\n")
        l.append("| Campo | Tipo | Ejemplo |\n|---|---|---|")
        for ruta, tipo, ejemplo in describir(r["datos"]):
            ejemplo = ejemplo.replace("|", "/").replace("\n", " ")
            l.append(f"| `{ruta}` | {tipo} | {ejemplo} |")
        l.append("")

    l.append("## Paradas consultadas\n")
    l.append(", ".join(str(p) for p in paradas) + "\n")

    salida = cfg.CARPETA_DOCS / "exploracion_api.md"
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text("\n".join(l), encoding="utf-8")
    return salida


def main():
    parser = argparse.ArgumentParser(description="Exploración de la API de la EMT (fase 0 de MadFlow)")
    parser.add_argument("--paradas", type=int, nargs="+", default=cfg.PARADAS_EXPLORACION)
    parser.add_argument("--repeticiones", type=int, default=3, help="consultas de llegadas por parada")
    parser.add_argument("--intervalo", type=int, default=30, help="segundos entre repeticiones")
    args = parser.parse_args()

    momento = datetime.now()
    carpeta = cfg.CARPETA_RAW / "exploracion" / momento.strftime("%Y%m%d_%H%M%S")
    carpeta.mkdir(parents=True, exist_ok=True)

    cliente = ClienteEMT()
    resultados = []

    print("1. Login")
    try:
        cliente.login()
    except ErrorEMT as e:
        print(f"  No se ha podido hacer login: {e}")
        sys.exit(1)
    print(f"  Token OK. Caduca a las {datetime.fromtimestamp(cliente.caduca_en):%H:%M}")
    if cliente.contador_api:
        print(f"  Uso de la API: {cliente.contador_api.get('current')} de {cliente.contador_api.get('dailyUse')} al día")

    print("2. Datos generales")
    llamar("hola", cliente.hola, carpeta, resultados)
    llamar("info_lineas", cliente.info_lineas, carpeta, resultados)
    llamar("estaciones_bicimad", cliente.estaciones_bicimad, carpeta, resultados)

    print("3. Paradas")
    for parada in args.paradas:
        llamar(f"detalle_parada_{parada}", lambda p=parada: cliente.detalle_parada(p), carpeta, resultados)

    print(f"4. Llegadas ({args.repeticiones} consultas por parada, cada {args.intervalo} s)")
    cambios = {p: [] for p in args.paradas}
    for i in range(1, args.repeticiones + 1):
        for parada in args.paradas:
            datos = llamar(f"llegadas_{parada}__{i}", lambda p=parada: cliente.llegadas(p), carpeta, resultados)
            if datos is not None:
                cambios[parada].append(huella(datos))
        if i < args.repeticiones:
            time.sleep(args.intervalo)

    informe = escribir_informe(resultados, cambios, cliente.contador_api, momento, args.paradas, args.intervalo)
    print(f"\nPeticiones hechas: {cliente.peticiones}")
    print(f"JSON guardados en: {carpeta}")
    print(f"Informe:           {informe}")


if __name__ == "__main__":
    main()
