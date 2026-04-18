"""
main.py
-------
Orquestador principal del bot de monitoreo de autos.

Flujo:
  1. Para cada sitio configurado → instanciar scraper y obtener datos crudos
  2. Normalizar cada resultado
  3. Evaluar (calcular descuento y estado)
  4. Filtrar publicaciones válidas (año, km, modelo conocido)
  5. Guardar/actualizar en Google Sheets
  6. Notificar oportunidades nuevas por Telegram

Ejecución:
  python main.py
"""

import sys
import logging
from datetime import datetime

import config
from src import SCRAPERS, normalizar, evaluar, guardar_publicaciones
from src import notificar_oportunidades, notificar_resumen

# ─── LOGGING ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")


# ─── FILTRO DE RELEVANCIA ─────────────────────────────────────────────────────

def es_relevante(pub: dict) -> bool:
    """
    Descarta publicaciones que claramente no cumplen los filtros
    (año, km) o cuyo modelo no se reconoció.
    Las 'incompletas' se guardan igual pero no se evalúan como oportunidad.
    """
    if pub.get("estado") == "filtrado":
        return False
    if pub.get("modelo") == "desconocido":
        return False
    return True


# ─── ORQUESTADOR ─────────────────────────────────────────────────────────────

def ejecutar():
    inicio = datetime.now()
    logger.info("=" * 60)
    logger.info(f"  Iniciando ejecución: {inicio.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    stats = {
        "scraped":      0,
        "normalizados": 0,
        "relevantes":   0,
        "nuevas":       0,
        "actualizadas": 0,
        "oportunidades": 0,
        "errores":      0,
    }

    publicaciones_procesadas = []

    # ── 1 & 2 & 3: Scrapear → Normalizar → Evaluar ───────────────────────
    for sitio in config.SITIOS:
        clase_nombre = sitio["clase"]
        clase        = SCRAPERS.get(clase_nombre)

        if not clase:
            logger.warning(f"Scraper '{clase_nombre}' no encontrado. Saltando.")
            continue

        logger.info(f"\n▶ Scrapeando: {sitio['nombre']}")

        try:
            scraper     = clase()
            datos_crudos = scraper.scrape()
            stats["scraped"] += len(datos_crudos)

            for raw in datos_crudos:
                try:
                    pub = normalizar(raw)
                    stats["normalizados"] += 1

                    pub = evaluar(pub)

                    if es_relevante(pub):
                        stats["relevantes"] += 1
                        publicaciones_procesadas.append(pub)

                except Exception as e:
                    logger.error(f"Error normalizando/evaluando: {e}", exc_info=False)
                    stats["errores"] += 1

        except Exception as e:
            logger.error(f"Error en scraper {clase_nombre}: {e}", exc_info=True)
            stats["errores"] += 1

    logger.info(
        f"\nScrapeo completo → {stats['scraped']} crudos | "
        f"{stats['normalizados']} normalizados | "
        f"{stats['relevantes']} relevantes"
    )

    # ── 4: Guardar en Google Sheets ───────────────────────────────────────
    if publicaciones_procesadas:
        logger.info("\n▶ Guardando en Google Sheets...")
        try:
            resultado = guardar_publicaciones(publicaciones_procesadas)
            stats["nuevas"]        = len(resultado["nuevas"])
            stats["actualizadas"]  = len(resultado["actualizadas"])
            stats["oportunidades"] = len(resultado["oportunidades_nuevas"])

        except Exception as e:
            logger.error(f"Error guardando en Sheets: {e}", exc_info=True)
            stats["errores"] += 1
            resultado = {"oportunidades_nuevas": []}
    else:
        logger.info("Sin publicaciones relevantes para guardar.")
        resultado = {"oportunidades_nuevas": []}

    # ── 5: Notificar oportunidades ────────────────────────────────────────
    oportunidades = resultado.get("oportunidades_nuevas", [])

    if oportunidades:
        logger.info(f"\n▶ Notificando {len(oportunidades)} oportunidad(es)...")
        notificar_oportunidades(oportunidades)
    else:
        logger.info("\nSin oportunidades nuevas esta ejecución.")

    # ── Resumen final ─────────────────────────────────────────────────────
    duracion = (datetime.now() - inicio).seconds
    logger.info("\n" + "=" * 60)
    logger.info(f"  Ejecución completada en {duracion}s")
    logger.info(f"  Nuevas: {stats['nuevas']} | Actualizadas: {stats['actualizadas']}")
    logger.info(f"  Oportunidades: {stats['oportunidades']} | Errores: {stats['errores']}")
    logger.info("=" * 60)

    # Enviar resumen por Telegram (comentar si no quieres este mensaje)
    # notificar_resumen(stats)

    return stats


# ─── ENTRY POINT ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    ejecutar()
