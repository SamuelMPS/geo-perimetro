"""Leitura e validação dos pontos nomeados.

Formatos aceitos, um ponto por linha, três campos:

- ``nome;latitude;longitude`` em graus decimais (``-20,5`` ou
  ``-20.5``), graus e minutos decimais (``20°30,5'S``) ou graus,
  minutos e segundos (``20°30'00"S``). Hemisfério aceito: N, S, E, W
  ou O (oeste).
- ``nome;norte;este`` em UTM (metros), somente com fuso e hemisfério
  informados explicitamente. Nenhum fuso ou hemisfério é presumido.

Separadores de campo: ``;``, tabulação ou ``,``. Com ``;`` ou
tabulação, os números podem usar o formato brasileiro (``7.752.366,29``).
Com ``,`` como separador, o decimal precisa ser ponto (``-20.5``),
porque a vírgula já separa os campos. Linhas vazias e linhas iniciadas
por ``#`` são ignoradas. Um cabeçalho opcional (``nome;latitude;longitude``
ou ``nome;norte;este``) é reconhecido e define a ordem das colunas.
"""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass

from .geodesia import GeoPerimetroError, datum_utm, utm_para_latlon

MAX_PONTOS = 500

_ANGULAR_RE = re.compile(
    r"""^\s*([+-]?\d+(?:[.,]\d+)?)\s*
        (?:[°º]\s*(\d+(?:[.,]\d+)?)\s*
            (?:['′]\s*(?:(\d+(?:[.,]\d+)?)\s*(?:["″])?)?)?
        )?
        \s*([NSEWO])?\s*$""",
    re.IGNORECASE | re.VERBOSE,
)


@dataclass(frozen=True)
class Ponto:
    nome: str
    latitude: float
    longitude: float


def _numero_brasileiro(texto: str, linha: int, rotulo: str, utm: bool = False) -> float:
    bruto = str(texto).strip().replace(" ", "")
    if "," in bruto and "." in bruto:
        if bruto.rfind(",") > bruto.rfind("."):
            bruto = bruto.replace(".", "").replace(",", ".")
        else:
            bruto = bruto.replace(",", "")
    elif "," in bruto:
        bruto = bruto.replace(",", ".")
    elif utm and re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", bruto):
        # Em UTM, "500.000" é quinhentos mil metros, não quinhentos.
        bruto = bruto.replace(".", "")
    try:
        valor = float(bruto)
    except ValueError as exc:
        raise GeoPerimetroError(f"Linha {linha}: informe {rotulo} numérico.") from exc
    if not math.isfinite(valor):
        raise GeoPerimetroError(f"Linha {linha}: {rotulo} precisa ser um número válido.")
    return valor


def converter_angular(valor: str | float | int, rotulo: str = "coordenada") -> float:
    """Converte graus decimais, DMM ou DMS para graus decimais com sinal."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        numero = float(valor)
        if not math.isfinite(numero):
            raise GeoPerimetroError(f"{rotulo} inválida.")
        return numero
    texto = str(valor or "").strip()
    if not texto:
        raise GeoPerimetroError(f"Informe {rotulo}.")
    casamento = _ANGULAR_RE.match(texto)
    if not casamento:
        raise GeoPerimetroError(f"Formato inválido para {rotulo}: {texto!r}")

    graus_texto, minutos_texto, segundos_texto, hemisferio = casamento.groups()
    graus = float(graus_texto.replace(",", "."))
    minutos = float(minutos_texto.replace(",", ".")) if minutos_texto else 0.0
    segundos = float(segundos_texto.replace(",", ".")) if segundos_texto else 0.0
    if minutos_texto and graus != int(graus):
        raise GeoPerimetroError(
            f"{rotulo}: com minutos, os graus precisam ser inteiros (ex.: 20°30'S)."
        )
    if segundos_texto and minutos != int(minutos):
        raise GeoPerimetroError(
            f"{rotulo}: com segundos, os minutos precisam ser inteiros (ex.: 20°30'00\"S)."
        )
    if minutos >= 60 or segundos >= 60:
        raise GeoPerimetroError(f"{rotulo}: minutos e segundos devem ser menores que 60.")

    hemisferio = (hemisferio or "").upper()
    sinal = -1.0 if graus < 0 else 1.0
    if hemisferio in ("S", "W", "O"):
        if graus > 0 and graus_texto.strip().startswith("+"):
            raise GeoPerimetroError(f"{rotulo}: sinal e hemisfério contraditórios.")
        sinal = -1.0
    elif hemisferio in ("N", "E"):
        if graus < 0:
            raise GeoPerimetroError(f"{rotulo}: sinal e hemisfério contraditórios.")
        sinal = 1.0
    return sinal * (abs(graus) + minutos / 60.0 + segundos / 3600.0)


def converter_ponto(
    formato: str,
    primeiro: str | float | int,
    segundo: str | float | int,
    fuso: int | None = None,
    hemisferio: str | None = None,
) -> tuple[float, float]:
    """Converte um ponto para (latitude, longitude) em graus decimais.

    Formatos: ``decimal``, ``dms``/``dmm`` (primeiro = latitude,
    segundo = longitude) e ``utm`` (primeiro = este, segundo = norte,
    em metros). UTM exige ``fuso`` e ``hemisferio`` explícitos.
    """
    fmt = (formato or "").strip().lower()
    if fmt == "utm":
        este = _numero_brasileiro(str(primeiro), 1, "a coordenada Este (E)", utm=True)
        norte = _numero_brasileiro(str(segundo), 1, "a coordenada Norte (N)", utm=True)
        return utm_para_latlon(este, norte, fuso=fuso, hemisferio=hemisferio)
    if fmt in ("decimal", "dms", "dmm"):
        latitude = converter_angular(primeiro, "latitude")
        longitude = converter_angular(segundo, "longitude")
        if not -90.0 <= latitude <= 90.0:
            raise GeoPerimetroError("Latitude deve estar entre -90 e 90 graus.")
        if not -180.0 <= longitude <= 180.0:
            raise GeoPerimetroError("Longitude deve estar entre -180 e 180 graus.")
        return latitude, longitude
    raise GeoPerimetroError(
        f"Formato de coordenada desconhecido: {formato!r}. Use decimal, dms, dmm ou utm."
    )


def _dividir_linha(linha: str) -> list[str]:
    if "\t" in linha:
        separador = "\t"
    elif ";" in linha:
        separador = ";"
    elif "," in linha:
        separador = ","
    else:
        return linha.rsplit(maxsplit=2)
    try:
        return next(csv.reader([linha], delimiter=separador, skipinitialspace=True))
    except (csv.Error, StopIteration):
        return []


_CABECALHOS = {
    ("latitude", "longitude"): "latlon",
    ("lat", "lon"): "latlon",
    ("norte", "este"): "utm",
    ("n", "e"): "utm",
    ("este", "norte"): "utm-invertido",
    ("e", "n"): "utm-invertido",
}


def ler_pontos(
    texto: str,
    fuso: int | None = None,
    hemisferio: str | None = None,
) -> tuple[list[Ponto], str]:
    """Lê os pontos e devolve (pontos, descrição da origem das coordenadas).

    A descrição declara o datum quando a entrada é UTM. Sem fuso e
    hemisfério explícitos, entrada UTM é erro, nunca presunção.
    """
    if not isinstance(texto, str) or not texto.strip():
        raise GeoPerimetroError("Informe pelo menos três pontos.")

    modo_cabecalho: str | None = None
    registros: list[tuple[int, str, str, str]] = []
    for numero_linha, linha_bruta in enumerate(texto.lstrip("\ufeff").splitlines(), start=1):
        linha = linha_bruta.strip()
        if not linha or linha.startswith("#"):
            continue
        campos = [campo.strip() for campo in _dividir_linha(linha)]
        if len(campos) == 3 and campos[0].lower() in ("nome", "ponto", "vertice", "vértice"):
            chave = (campos[1].lower(), campos[2].lower())
            if chave in _CABECALHOS and not registros:
                modo_cabecalho = _CABECALHOS[chave]
                continue
        if len(campos) != 3 or not campos[0]:
            raise GeoPerimetroError(
                f"Linha {numero_linha}: use nome;latitude;longitude ou nome;norte;este, "
                "separados por ponto e vírgula, vírgula ou tabulação. "
                "Com vírgula separando os campos, o decimal precisa ser ponto."
            )
        registros.append((numero_linha, campos[0], campos[1], campos[2]))
        if len(registros) > MAX_PONTOS:
            raise GeoPerimetroError(f"O limite é de {MAX_PONTOS} pontos por polígono.")

    if len(registros) < 3:
        raise GeoPerimetroError("Informe pelo menos três pontos.")

    pontos: list[Ponto] = []
    origem = "coordenadas geográficas em graus (WGS 84)"
    for numero_linha, nome, primeiro, segundo in registros:
        if modo_cabecalho in ("utm", "utm-invertido"):
            eh_utm = True
        elif modo_cabecalho == "latlon":
            eh_utm = False
        else:
            # Sem cabeçalho: valor acima de 180 só pode ser metro (UTM),
            # na ordem documentada nome;norte;este.
            try:
                v1 = _numero_brasileiro(primeiro, numero_linha, "a primeira coordenada", utm=True)
                v2 = _numero_brasileiro(segundo, numero_linha, "a segunda coordenada", utm=True)
                eh_utm = abs(v1) > 180.0 or abs(v2) > 180.0
            except GeoPerimetroError:
                eh_utm = False  # pode ser DMS; o erro real aparece abaixo

        if eh_utm:
            if modo_cabecalho == "utm-invertido":
                este_texto, norte_texto = primeiro, segundo
            else:
                norte_texto, este_texto = primeiro, segundo
            norte = _numero_brasileiro(norte_texto, numero_linha, "a coordenada Norte (N)", utm=True)
            este = _numero_brasileiro(este_texto, numero_linha, "a coordenada Este (E)", utm=True)
            try:
                latitude, longitude = utm_para_latlon(
                    este, norte, fuso=fuso, hemisferio=hemisferio
                )
            except GeoPerimetroError as exc:
                raise GeoPerimetroError(f"Linha {numero_linha}: {exc}") from exc
            origem = (
                f"UTM fuso {fuso} hemisfério {str(hemisferio).strip().upper()}, "
                f"datum {datum_utm(fuso, hemisferio)}"  # type: ignore[arg-type]
            )
        else:
            latitude = converter_angular(primeiro, f"latitude da linha {numero_linha}")
            longitude = converter_angular(segundo, f"longitude da linha {numero_linha}")

        if not -90.0 <= latitude <= 90.0:
            raise GeoPerimetroError(
                f"Linha {numero_linha}: a latitude deve estar entre -90 e 90."
            )
        if not -180.0 <= longitude <= 180.0:
            raise GeoPerimetroError(
                f"Linha {numero_linha}: a longitude deve estar entre -180 e 180."
            )
        pontos.append(Ponto(nome, latitude, longitude))

    # Vértice de fechamento repetido no fim é aceito e removido.
    if len(pontos) > 1 and _mesmo_local(pontos[0], pontos[-1]):
        pontos.pop()
    if len(pontos) < 3:
        raise GeoPerimetroError("O polígono precisa ter pelo menos três pontos distintos.")

    vistos: set[tuple[float, float]] = set()
    for ponto in pontos:
        local = (ponto.latitude, ponto.longitude)
        if local in vistos:
            raise GeoPerimetroError(
                f"Há coordenadas repetidas no ponto {ponto.nome!r}. "
                "Cada vértice precisa ter uma localização diferente."
            )
        vistos.add(local)
    return pontos, origem


def _mesmo_local(primeiro: Ponto, segundo: Ponto) -> bool:
    return math.isclose(
        primeiro.latitude, segundo.latitude, abs_tol=1e-12
    ) and math.isclose(primeiro.longitude, segundo.longitude, abs_tol=1e-12)
