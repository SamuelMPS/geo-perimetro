"""Cálculos geodésicos com somente a biblioteca padrão.

Métodos
-------
- Conversão UTM -> latitude/longitude: série inversa de Transverse
  Mercator (fórmulas de Snyder/USGS, termos até D**6 na latitude e
  D**5 na longitude). Dentro do fuso, o erro da série fica abaixo de
  1 mm. Nos fusos brasileiros (17 a 25 no hemisfério sul, 17 a 22 no
  norte) o elipsoide é o GRS80, do SIRGAS 2000; fora deles, o WGS 84.
  O datum usado é sempre declarado no resultado, nunca presumido em
  silêncio.
- Distância e azimute entre dois pontos: fórmula inversa de Vincenty
  sobre o elipsoide WGS 84 (precisão da ordem de 0,5 mm quando
  converge). Para pontos quase antipodais, em que Vincenty pode não
  convergir, há um fallback esférico (raio médio) declarado no campo
  ``metodo`` do resultado; nesse caso o erro pode chegar a cerca de
  0,5% da distância.
- Área geodésica do polígono: latitudes geodésicas convertidas para
  latitudes autálicas e soma de Chamberlain-Duquette sobre a esfera
  autálica, com cada lado subdividido em trechos de no máximo
  0,001 rad. A projeção autálica preserva área; para polígonos locais
  (lados de até dezenas de quilômetros) o erro do método fica muito
  abaixo de 0,001% da área, ou seja, o erro prático vem das
  coordenadas de entrada, não da fórmula. É área sobre o elipsoide,
  não área de projeção plana nem área de matrícula.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


class GeoPerimetroError(ValueError):
    """Erro de entrada ou de geometria, com mensagem para o usuário."""


# Elipsoides: (semieixo maior em metros, achatamento)
_WGS84 = (6_378_137.0, 1.0 / 298.257223563)
_GRS80 = (6_378_137.0, 1.0 / 298.257222101)

_RAIO_MEDIO = 6_371_008.8  # raio médio terrestre, só para o fallback esférico


def datum_utm(fuso: int, hemisferio: str) -> str:
    """Nome do datum da conversão UTM para o fuso e hemisfério dados."""
    hemisferio = _validar_hemisferio(hemisferio)
    _validar_fuso(fuso)
    if hemisferio == "S" and 17 <= fuso <= 25:
        return "SIRGAS 2000 (GRS80)"
    if hemisferio == "N" and 17 <= fuso <= 22:
        return "SIRGAS 2000 (GRS80)"
    return "WGS 84"


def _validar_fuso(fuso: int | None) -> int:
    if fuso is None:
        raise GeoPerimetroError(
            "Coordenada UTM exige o fuso informado explicitamente "
            "(--fuso N na linha de comando); nenhum fuso é presumido."
        )
    if isinstance(fuso, bool) or not isinstance(fuso, int) or not 1 <= fuso <= 60:
        raise GeoPerimetroError(f"Fuso UTM inválido: {fuso!r}. Deve ser inteiro de 1 a 60.")
    return fuso


def _validar_hemisferio(hemisferio: str | None) -> str:
    if hemisferio is None or str(hemisferio).strip() == "":
        raise GeoPerimetroError(
            "Coordenada UTM exige o hemisfério informado explicitamente "
            "(--hemisferio S ou N na linha de comando); nenhum hemisfério é presumido."
        )
    valor = str(hemisferio).strip().upper()
    if valor not in ("S", "N"):
        raise GeoPerimetroError(f"Hemisfério inválido: {hemisferio!r}. Use S ou N.")
    return valor


def utm_para_latlon(
    este: float,
    norte: float,
    fuso: int | None = None,
    hemisferio: str | None = None,
) -> tuple[float, float]:
    """Converte UTM (este, norte em metros) para (latitude, longitude).

    Fuso e hemisfério são obrigatórios: sem eles, levanta
    ``GeoPerimetroError``. O datum segue ``datum_utm``: SIRGAS 2000
    (GRS80) nos fusos brasileiros, WGS 84 nos demais.
    """
    fuso = _validar_fuso(fuso)
    hemisferio = _validar_hemisferio(hemisferio)
    if not math.isfinite(este) or not 100_000.0 <= este <= 900_000.0:
        raise GeoPerimetroError(
            f"Coordenada Este (E = {este}) fora da faixa válida da projeção UTM "
            "(100000 a 900000 m). Confira a ordem nome;norte;este."
        )
    if not math.isfinite(norte) or not 0.0 <= norte <= 10_000_000.0:
        raise GeoPerimetroError(
            f"Coordenada Norte (N = {norte}) fora da faixa válida da projeção UTM "
            "(0 a 10000000 m). Confira a ordem nome;norte;este."
        )

    if datum_utm(fuso, hemisferio).startswith("SIRGAS"):
        a, f = _GRS80
    else:
        a, f = _WGS84
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    falso_este = 500_000.0
    falso_norte = 10_000_000.0 if hemisferio == "S" else 0.0
    lon0 = math.radians((fuso - 1) * 6 - 180 + 3)

    m = (norte - falso_norte) / k0
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0))
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0) * math.sin(4.0 * mu)
        + (151.0 * e1**3 / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * e1**4 / 512.0) * math.sin(8.0 * mu)
    )
    sin1, cos1, tan1 = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    n1 = a / math.sqrt(1.0 - e2 * sin1**2)
    r1 = a * (1.0 - e2) / (1.0 - e2 * sin1**2) ** 1.5
    t1 = tan1**2
    c1 = ep2 * cos1**2
    d = (este - falso_este) / (n1 * k0)

    latitude = phi1 - (n1 * tan1 / r1) * (
        d**2 / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1**2 - 9.0 * ep2) * d**4 / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1**2 - 252.0 * ep2 - 3.0 * c1**2)
        * d**6
        / 720.0
    )
    longitude = lon0 + (
        d
        - (1.0 + 2.0 * t1 + c1) * d**3 / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 8.0 * c1**2 + 8.0 * ep2 + 24.0 * t1**2)
        * d**5
        / 120.0
    ) / cos1

    lat_graus = math.degrees(latitude)
    lon_graus = (math.degrees(longitude) + 540.0) % 360.0 - 180.0
    if not -90.0 <= lat_graus <= 90.0:
        raise GeoPerimetroError("A conversão UTM resultou em latitude fora de -90 a 90.")
    return lat_graus, lon_graus


@dataclass(frozen=True)
class DistanciaAzimute:
    distancia_m: float
    azimute_graus: float  # azimute inicial, 0 = norte, sentido horário
    metodo: str  # "vincenty" ou "esferico-fallback"


def distancia_azimute(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> DistanciaAzimute:
    """Distância geodésica e azimute inicial entre dois pontos (WGS 84)."""
    if lat1 == lat2 and lon1 == lon2:
        return DistanciaAzimute(0.0, 0.0, "vincenty")

    a, f = _WGS84
    b = a * (1.0 - f)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    diferenca_lon = math.radians((lon2 - lon1 + 540.0) % 360.0 - 180.0)
    u1 = math.atan((1.0 - f) * math.tan(phi1))
    u2 = math.atan((1.0 - f) * math.tan(phi2))
    sin_u1, cos_u1 = math.sin(u1), math.cos(u1)
    sin_u2, cos_u2 = math.sin(u2), math.cos(u2)

    lam = diferenca_lon
    for _ in range(200):
        sin_lam, cos_lam = math.sin(lam), math.cos(lam)
        sin_sigma = math.hypot(cos_u2 * sin_lam, cos_u1 * sin_u2 - sin_u1 * cos_u2 * cos_lam)
        if sin_sigma == 0.0:
            break
        cos_sigma = sin_u1 * sin_u2 + cos_u1 * cos_u2 * cos_lam
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = cos_u1 * cos_u2 * sin_lam / sin_sigma
        cos2_alpha = 1.0 - sin_alpha**2
        if cos2_alpha == 0.0:
            cos2_sigma_m = 0.0
        else:
            cos2_sigma_m = cos_sigma - 2.0 * sin_u1 * sin_u2 / cos2_alpha
        c = f / 16.0 * cos2_alpha * (4.0 + f * (4.0 - 3.0 * cos2_alpha))
        lam_anterior = lam
        lam = diferenca_lon + (1.0 - c) * f * sin_alpha * (
            sigma
            + c
            * sin_sigma
            * (cos2_sigma_m + c * cos_sigma * (-1.0 + 2.0 * cos2_sigma_m**2))
        )
        if abs(lam - lam_anterior) < 1e-12:
            u2_quadrado = cos2_alpha * (a**2 - b**2) / b**2
            coef_a = 1.0 + u2_quadrado / 16384.0 * (
                4096.0 + u2_quadrado * (-768.0 + u2_quadrado * (320.0 - 175.0 * u2_quadrado))
            )
            coef_b = u2_quadrado / 1024.0 * (
                256.0 + u2_quadrado * (-128.0 + u2_quadrado * (74.0 - 47.0 * u2_quadrado))
            )
            delta_sigma = coef_b * sin_sigma * (
                cos2_sigma_m
                + coef_b
                / 4.0
                * (
                    cos_sigma * (-1.0 + 2.0 * cos2_sigma_m**2)
                    - coef_b
                    / 6.0
                    * cos2_sigma_m
                    * (-3.0 + 4.0 * sin_sigma**2)
                    * (-3.0 + 4.0 * cos2_sigma_m**2)
                )
            )
            distancia = b * coef_a * (sigma - delta_sigma)
            azimute = math.degrees(
                math.atan2(
                    cos_u2 * math.sin(lam),
                    cos_u1 * sin_u2 - sin_u1 * cos_u2 * math.cos(lam),
                )
            ) % 360.0
            return DistanciaAzimute(distancia, azimute, "vincenty")

    # Pontos quase antipodais: Vincenty não convergiu. Fallback esférico
    # declarado; o erro pode chegar a cerca de 0,5% da distância.
    sin_phi1, cos_phi1 = math.sin(phi1), math.cos(phi1)
    sin_phi2, cos_phi2 = math.sin(phi2), math.cos(phi2)
    cos_sigma = (
        sin_phi1 * sin_phi2
        + cos_phi1 * cos_phi2 * math.cos(diferenca_lon)
    )
    sigma = math.acos(max(-1.0, min(1.0, cos_sigma)))
    azimute = math.degrees(
        math.atan2(
            math.sin(diferenca_lon) * cos_phi2,
            cos_phi1 * sin_phi2 - sin_phi1 * cos_phi2 * math.cos(diferenca_lon),
        )
    ) % 360.0
    return DistanciaAzimute(_RAIO_MEDIO * sigma, azimute, "esferico-fallback")


def _latitude_autalica(lat_graus: float, e: float, qp: float) -> float:
    phi = math.radians(lat_graus)
    sin_phi = math.sin(phi)
    if abs(sin_phi) >= 1.0:
        return math.copysign(math.pi / 2.0, phi)
    q = (1.0 - e**2) * (
        sin_phi / (1.0 - e**2 * sin_phi**2)
        - math.log((1.0 - e * sin_phi) / (1.0 + e * sin_phi)) / (2.0 * e)
    )
    return math.asin(max(-1.0, min(1.0, q / qp)))


def area_geodesica_m2(pontos: list[tuple[float, float]]) -> float:
    """Área geodésica (m²) do polígono de vértices (latitude, longitude).

    Esfera autálica do WGS 84 com soma de Chamberlain-Duquette; cada
    lado é subdividido em trechos de no máximo 0,001 rad ao longo do
    círculo máximo autálico. Ver a precisão esperada no topo do módulo.
    """
    a, f = _WGS84
    e = math.sqrt(f * (2.0 - f))
    qp = (1.0 - e**2) * (
        1.0 / (1.0 - e**2) - math.log((1.0 - e) / (1.0 + e)) / (2.0 * e)
    )
    raio_autalico = a * math.sqrt(qp / 2.0)

    vetores: list[tuple[float, float, float]] = []
    for lat, lon in pontos:
        beta = _latitude_autalica(lat, e, qp)
        lam = math.radians(lon)
        vetores.append(
            (math.cos(beta) * math.cos(lam), math.cos(beta) * math.sin(lam), math.sin(beta))
        )

    total = 0.0
    quantidade = len(vetores)
    for i in range(quantidade):
        v1 = vetores[i]
        v2 = vetores[(i + 1) % quantidade]
        produto = max(-1.0, min(1.0, sum(x * y for x, y in zip(v1, v2))))
        angulo = math.acos(produto)
        trechos = max(1, min(2000, math.ceil(angulo / 0.001)))
        sin_angulo = math.sin(angulo)
        anterior = v1
        for passo in range(1, trechos + 1):
            if passo == trechos or sin_angulo == 0.0:
                atual = v2
            else:
                t = passo / trechos
                c1 = math.sin((1.0 - t) * angulo) / sin_angulo
                c2 = math.sin(t * angulo) / sin_angulo
                atual = tuple(c1 * x + c2 * y for x, y in zip(v1, v2))
            lon_anterior = math.atan2(anterior[1], anterior[0])
            lon_atual = math.atan2(atual[1], atual[0])
            delta_lon = (lon_atual - lon_anterior + math.pi) % (2.0 * math.pi) - math.pi
            total += delta_lon * (2.0 + anterior[2] + atual[2])
            anterior = atual
    return abs(total) * raio_autalico**2 / 2.0
