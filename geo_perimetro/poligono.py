"""Análise do polígono, memorial descritivo determinístico e KML."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .entrada import Ponto, ler_pontos
from .geodesia import GeoPerimetroError, area_geodesica_m2, distancia_azimute

AVISO_LIMITES = (
    "Apoio de cálculo: não substitui levantamento topográfico, memorial "
    "oficial nem profissional habilitado. A área é geodésica, sobre o "
    "elipsoide; não é área de projeção plana nem área de matrícula. "
    "O centroide informado é a média simples dos vértices."
)


@dataclass(frozen=True)
class Lado:
    de: str
    para: str
    distancia_m: float
    azimute_graus: float
    metodo: str


@dataclass(frozen=True)
class Resultado:
    pontos: tuple[Ponto, ...]
    area_m2: float
    perimetro_m: float
    lados: tuple[Lado, ...]
    centroide: Ponto  # média simples dos vértices, não centroide de área
    auto_intersecta: bool
    intersecoes: tuple[str, ...]
    origem: str
    usou_fallback_esferico: bool

    @property
    def area_ha(self) -> float:
        return self.area_m2 / 10_000.0


def analisar_texto(
    texto: str,
    fuso: int | None = None,
    hemisferio: str | None = None,
) -> Resultado:
    pontos, origem = ler_pontos(texto, fuso=fuso, hemisferio=hemisferio)
    return analisar_poligono(pontos, origem=origem)


def analisar_poligono(
    pontos: list[Ponto] | tuple[Ponto, ...],
    origem: str = "coordenadas geográficas em graus (WGS 84)",
) -> Resultado:
    pontos = tuple(pontos)
    if len(pontos) < 3:
        raise GeoPerimetroError("O polígono precisa ter pelo menos três pontos distintos.")

    lados: list[Lado] = []
    perimetro = 0.0
    fallback = False
    for i, ponto in enumerate(pontos):
        seguinte = pontos[(i + 1) % len(pontos)]
        resultado = distancia_azimute(
            ponto.latitude, ponto.longitude, seguinte.latitude, seguinte.longitude
        )
        lados.append(
            Lado(ponto.nome, seguinte.nome, resultado.distancia_m,
                 resultado.azimute_graus, resultado.metodo)
        )
        perimetro += resultado.distancia_m
        fallback = fallback or resultado.metodo == "esferico-fallback"

    if _todos_alinhados(pontos):
        raise GeoPerimetroError(
            "Os pontos não formam uma área válida. Confira se não estão alinhados."
        )
    intersecoes = _detectar_intersecoes(pontos)
    area = area_geodesica_m2([(p.latitude, p.longitude) for p in pontos])
    if area < 1e-6 and not intersecoes:
        raise GeoPerimetroError(
            "Os pontos não formam uma área válida. Confira se não estão alinhados."
        )

    centroide = Ponto(
        "centroide (média dos vértices)",
        sum(p.latitude for p in pontos) / len(pontos),
        sum(p.longitude for p in pontos) / len(pontos),
    )
    return Resultado(
        pontos=pontos,
        area_m2=area,
        perimetro_m=perimetro,
        lados=tuple(lados),
        centroide=centroide,
        auto_intersecta=bool(intersecoes),
        intersecoes=tuple(intersecoes),
        origem=origem,
        usou_fallback_esferico=fallback,
    )


def _projetar_local(pontos: tuple[Ponto, ...]) -> list[tuple[float, float]]:
    """Projeção local simples (metros) só para testar auto-interseção.

    Não serve para polígonos que cruzam um polo ou abrangem um
    hemisfério; para perímetros locais, preserva o cruzamento dos lados.
    """
    lat_media = sum(p.latitude for p in pontos) / len(pontos)
    seno = sum(math.sin(math.radians(p.longitude)) for p in pontos)
    cosseno = sum(math.cos(math.radians(p.longitude)) for p in pontos)
    lon_centro = math.degrees(math.atan2(seno, cosseno))
    escala_x = math.radians(1.0) * 6_371_008.8 * math.cos(math.radians(lat_media))
    escala_y = math.radians(1.0) * 6_371_008.8
    projetados = []
    for ponto in pontos:
        delta_lon = (ponto.longitude - lon_centro + 540.0) % 360.0 - 180.0
        projetados.append((delta_lon * escala_x, (ponto.latitude - lat_media) * escala_y))
    return projetados


def _todos_alinhados(pontos: tuple[Ponto, ...]) -> bool:
    projetados = _projetar_local(pontos)
    origem = projetados[0]
    referencia = max(
        projetados[1:], key=lambda p: (p[0] - origem[0]) ** 2 + (p[1] - origem[1]) ** 2
    )
    return all(
        _sinal_cruzado(origem, referencia, ponto) == 0 for ponto in projetados
    )


def _sinal_cruzado(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> int:
    """Sinal do produto vetorial (b-a) x (c-a), com tolerância relativa."""
    v1 = (b[0] - a[0], b[1] - a[1])
    v2 = (c[0] - a[0], c[1] - a[1])
    cruzado = v1[0] * v2[1] - v1[1] * v2[0]
    escala = math.hypot(*v1) * math.hypot(*v2)
    if escala == 0.0 or abs(cruzado) <= 1e-12 * escala:
        return 0
    return 1 if cruzado > 0 else -1


def _no_segmento(
    a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]
) -> bool:
    tolerancia = 1e-7
    return (
        min(a[0], b[0]) - tolerancia <= p[0] <= max(a[0], b[0]) + tolerancia
        and min(a[1], b[1]) - tolerancia <= p[1] <= max(a[1], b[1]) + tolerancia
    )


def _segmentos_cruzam(p1, p2, p3, p4) -> bool:
    s1 = _sinal_cruzado(p1, p2, p3)
    s2 = _sinal_cruzado(p1, p2, p4)
    s3 = _sinal_cruzado(p3, p4, p1)
    s4 = _sinal_cruzado(p3, p4, p2)
    if s1 * s2 < 0 and s3 * s4 < 0:
        return True
    return (
        (s1 == 0 and _no_segmento(p1, p2, p3))
        or (s2 == 0 and _no_segmento(p1, p2, p4))
        or (s3 == 0 and _no_segmento(p3, p4, p1))
        or (s4 == 0 and _no_segmento(p3, p4, p2))
    )


def _detectar_intersecoes(pontos: tuple[Ponto, ...]) -> list[str]:
    projetados = _projetar_local(pontos)
    quantidade = len(pontos)
    intersecoes: list[str] = []
    for i in range(quantidade):
        i_seguinte = (i + 1) % quantidade
        for j in range(i + 1, quantidade):
            j_seguinte = (j + 1) % quantidade
            rotulo = (
                f"{pontos[i].nome}–{pontos[i_seguinte].nome} cruza "
                f"{pontos[j].nome}–{pontos[j_seguinte].nome}"
            )
            if i_seguinte == j or j_seguinte == i:
                # Lados vizinhos: só é problema se um volta sobre o outro.
                compartilhado = i_seguinte if i_seguinte == j else i
                externo_i = i if compartilhado == i_seguinte else i_seguinte
                externo_j = j_seguinte if compartilhado == j else j
                centro = projetados[compartilhado]
                v1 = (projetados[externo_i][0] - centro[0],
                      projetados[externo_i][1] - centro[1])
                v2 = (projetados[externo_j][0] - centro[0],
                      projetados[externo_j][1] - centro[1])
                cruzado = v1[0] * v2[1] - v1[1] * v2[0]
                escalar = v1[0] * v2[0] + v1[1] * v2[1]
                escala = math.hypot(*v1) * math.hypot(*v2)
                if escala > 0 and abs(cruzado) <= 1e-12 * escala and escalar > 0:
                    intersecoes.append(rotulo)
                continue
            if _segmentos_cruzam(
                projetados[i], projetados[i_seguinte],
                projetados[j], projetados[j_seguinte],
            ):
                intersecoes.append(rotulo)
    return intersecoes


def formatar_numero(valor: float, casas: int = 2) -> str:
    """Número no formato brasileiro: 12.309,07."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "\0").replace(".", ",").replace("\0", ".")


def gerar_memorial(resultado: Resultado) -> str:
    """Memorial descritivo determinístico, gerado só dos números calculados."""
    linhas = [
        "MEMORIAL DESCRITIVO (cálculo automático a partir das coordenadas informadas)",
        f"Origem das coordenadas: {resultado.origem}.",
        "",
        "Vértices:",
    ]
    for ponto in resultado.pontos:
        linhas.append(
            f"  {ponto.nome}: latitude {ponto.latitude:.8f}°, "
            f"longitude {ponto.longitude:.8f}°"
        )
    linhas.append("")
    linhas.append("Lados (distância geodésica e azimute inicial):")
    for lado in resultado.lados:
        linhas.append(
            f"  {lado.de} -> {lado.para}: {formatar_numero(lado.distancia_m)} m, "
            f"azimute {formatar_numero(lado.azimute_graus)}°"
        )
    linhas.append("")
    linhas.append(
        f"Área geodésica: {formatar_numero(resultado.area_m2)} m² "
        f"({formatar_numero(resultado.area_ha, 4)} ha)"
    )
    linhas.append(f"Perímetro: {formatar_numero(resultado.perimetro_m)} m")
    linhas.append(
        "Centroide (média simples dos vértices): "
        f"latitude {resultado.centroide.latitude:.8f}°, "
        f"longitude {resultado.centroide.longitude:.8f}°"
    )
    if resultado.auto_intersecta:
        linhas.append("")
        linhas.append(
            "ATENÇÃO: auto-interseção detectada ("
            + "; ".join(resultado.intersecoes)
            + "). A área acima não representa uma parcela simples; "
            "confira a ordem dos vértices."
        )
    if resultado.usou_fallback_esferico:
        linhas.append("")
        linhas.append(
            "ATENÇÃO: algum lado liga pontos quase antipodais e usou o "
            "fallback esférico declarado; a distância desse lado pode "
            "errar cerca de 0,5%."
        )
    linhas.append("")
    linhas.append(AVISO_LIMITES)
    return "\n".join(linhas) + "\n"


def gerar_kml(pontos: list[Ponto] | tuple[Ponto, ...], nome: str = "Polígono") -> str:
    """KML do polígono (anel fechado) e dos vértices, com escape de XML."""
    namespace = "http://www.opengis.net/kml/2.2"
    ET.register_namespace("", namespace)

    def elemento(pai, tag, texto=None):
        filho = ET.SubElement(pai, f"{{{namespace}}}{tag}")
        if texto is not None:
            filho.text = texto
        return filho

    raiz = ET.Element(f"{{{namespace}}}kml")
    documento = elemento(raiz, "Document")
    elemento(documento, "name", nome)

    placemark = elemento(documento, "Placemark")
    elemento(placemark, "name", nome)
    poligono = elemento(placemark, "Polygon")
    elemento(poligono, "tessellate", "1")
    anel_externo = elemento(poligono, "outerBoundaryIs")
    anel = elemento(anel_externo, "LinearRing")
    fechados = list(pontos) + [pontos[0]]
    elemento(
        anel,
        "coordinates",
        " ".join(f"{p.longitude:.10f},{p.latitude:.10f},0" for p in fechados),
    )

    for ponto in pontos:
        marca = elemento(documento, "Placemark")
        elemento(marca, "name", ponto.nome)
        geometria = elemento(marca, "Point")
        elemento(
            geometria,
            "coordinates",
            f"{ponto.longitude:.10f},{ponto.latitude:.10f},0",
        )

    ET.indent(raiz, space="  ")
    return ET.tostring(raiz, encoding="unicode", xml_declaration=True) + "\n"
