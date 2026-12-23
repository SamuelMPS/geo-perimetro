"""Geo-perímetro: área, perímetro e memorial de polígono de coordenadas.

Somente biblioteca padrão do Python. Ver o README para formatos de
entrada, precisão das fórmulas e limites de uso.
"""

from .entrada import MAX_PONTOS, Ponto, converter_angular, converter_ponto, ler_pontos
from .geodesia import (
    GeoPerimetroError,
    datum_utm,
    distancia_azimute,
    utm_para_latlon,
)
from .poligono import (
    Lado,
    Resultado,
    analisar_poligono,
    analisar_texto,
    gerar_kml,
    gerar_memorial,
)

__all__ = [
    "MAX_PONTOS",
    "GeoPerimetroError",
    "Lado",
    "Ponto",
    "Resultado",
    "analisar_poligono",
    "analisar_texto",
    "converter_angular",
    "converter_ponto",
    "datum_utm",
    "distancia_azimute",
    "gerar_kml",
    "gerar_memorial",
    "ler_pontos",
    "utm_para_latlon",
]
