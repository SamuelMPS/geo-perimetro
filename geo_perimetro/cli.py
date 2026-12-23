"""Linha de comando: python3 -m geo_perimetro arquivo.csv [opções]."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .geodesia import GeoPerimetroError
from .poligono import analisar_texto, formatar_numero, gerar_kml, gerar_memorial


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="geo_perimetro",
        description=(
            "Área geodésica, perímetro, lados e memorial descritivo de um "
            "polígono de pontos nomeados (graus decimais, DMS/DMM ou UTM)."
        ),
    )
    parser.add_argument("arquivo", help="arquivo de pontos (nome;latitude;longitude ou nome;norte;este)")
    parser.add_argument("--fuso", type=int, default=None,
                        help="fuso UTM (obrigatório se a entrada for UTM; nenhum fuso é presumido)")
    parser.add_argument("--hemisferio", choices=["S", "N", "s", "n"], default=None,
                        help="hemisfério UTM: S ou N (obrigatório se a entrada for UTM)")
    parser.add_argument("--kml", metavar="SAIDA.kml", default=None,
                        help="grava o polígono em KML neste arquivo")
    parser.add_argument("--memorial", action="store_true",
                        help="imprime o memorial descritivo completo")
    argumentos = parser.parse_args(argv)

    try:
        texto = Path(argumentos.arquivo).read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"Erro: não foi possível ler {argumentos.arquivo}: {exc.strerror or exc}",
              file=sys.stderr)
        return 2

    hemisferio = argumentos.hemisferio.upper() if argumentos.hemisferio else None
    try:
        resultado = analisar_texto(texto, fuso=argumentos.fuso, hemisferio=hemisferio)
        if argumentos.kml:
            Path(argumentos.kml).write_text(
                gerar_kml(resultado.pontos), encoding="utf-8"
            )
    except GeoPerimetroError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Erro: não foi possível gravar o KML: {exc.strerror or exc}", file=sys.stderr)
        return 2

    if argumentos.memorial:
        print(gerar_memorial(resultado), end="")
    else:
        print(f"Vértices: {len(resultado.pontos)} ({resultado.origem})")
        print(
            f"Área geodésica: {formatar_numero(resultado.area_m2)} m² "
            f"({formatar_numero(resultado.area_ha, 4)} ha)"
        )
        print(f"Perímetro: {formatar_numero(resultado.perimetro_m)} m")
        for lado in resultado.lados:
            print(
                f"  {lado.de} -> {lado.para}: {formatar_numero(lado.distancia_m)} m, "
                f"azimute {formatar_numero(lado.azimute_graus)}°"
            )
        print(
            "Centroide (média simples dos vértices): "
            f"{resultado.centroide.latitude:.8f}°, {resultado.centroide.longitude:.8f}°"
        )
        if resultado.auto_intersecta:
            print(
                "ATENÇÃO: auto-interseção detectada ("
                + "; ".join(resultado.intersecoes)
                + "). A área não representa uma parcela simples.",
                file=sys.stderr,
            )
    if argumentos.kml:
        print(f"KML gravado em {argumentos.kml}", file=sys.stderr)
    return 0
