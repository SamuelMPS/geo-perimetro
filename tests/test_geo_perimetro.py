"""Testes com casos-ouro conferidos fora do código testado.

Quadrado de 0,001° no equador: o lado em longitude mede
a * rad(0,001°) = 111,3195 m (a = 6.378.137 m); o lado em latitude
mede cerca de 110,5744 m (arco de meridiano junto ao equador).
Perímetro esperado: cerca de 443,79 m. Área esperada: cerca de
110,5744 * 111,3195 = 12.309,1 m². As tolerâncias (0,02 m no
perímetro, 1,5 m² na área) cobrem o arredondamento desses valores de
referência, não erro de método.

Distância de Vincenty: exemplo clássico publicado pelo próprio
Vincenty (1975), 54.972,271 m e azimute inicial 306,86816°.
"""

import io
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from geo_perimetro import (
    GeoPerimetroError,
    analisar_texto,
    converter_angular,
    converter_ponto,
    datum_utm,
    distancia_azimute,
    gerar_kml,
    gerar_memorial,
    ler_pontos,
    utm_para_latlon,
)
from geo_perimetro.cli import main

QUADRADO_EQUADOR = """\
P1;0,000;0,000
P2;0,000;0,001
P3;0,001;0,001
P4;0,001;0,000
"""


class TestCasosOuro(unittest.TestCase):
    def test_quadrado_equador_area_e_perimetro(self):
        resultado = analisar_texto(QUADRADO_EQUADOR)
        self.assertAlmostEqual(resultado.area_m2, 12_309.1, delta=1.5)
        self.assertAlmostEqual(resultado.area_ha, 1.23091, delta=0.0002)
        self.assertAlmostEqual(resultado.perimetro_m, 443.79, delta=0.02)
        self.assertFalse(resultado.auto_intersecta)
        distancias = [lado.distancia_m for lado in resultado.lados]
        self.assertAlmostEqual(distancias[0], 111.3195, delta=0.001)
        self.assertAlmostEqual(distancias[1], 110.5744, delta=0.001)
        azimutes = [lado.azimute_graus for lado in resultado.lados]
        self.assertEqual([round(a) for a in azimutes], [90, 0, 270, 180])
        self.assertAlmostEqual(resultado.centroide.latitude, 0.0005, places=12)
        self.assertAlmostEqual(resultado.centroide.longitude, 0.0005, places=12)

    def test_vincenty_exemplo_classico(self):
        resultado = distancia_azimute(
            -37.95103342, 144.42486789, -37.65282114, 143.92649553
        )
        self.assertEqual(resultado.metodo, "vincenty")
        self.assertAlmostEqual(resultado.distancia_m, 54_972.271, delta=0.01)
        self.assertAlmostEqual(resultado.azimute_graus, 306.86816, delta=0.0001)

    def test_fallback_antipodal_declarado(self):
        resultado = distancia_azimute(0.0, 0.0, 0.0, 180.0)
        self.assertEqual(resultado.metodo, "esferico-fallback")
        self.assertAlmostEqual(
            resultado.distancia_m, math.pi * 6_371_008.8, delta=1.0
        )

    def test_utm_meridiano_central_e_equador(self):
        # Este 500000 = meridiano central; fuso 23 -> longitude -45.
        # Norte 10000000 no hemisfério sul = equador -> latitude 0.
        latitude, longitude = utm_para_latlon(500_000, 10_000_000, fuso=23, hemisferio="S")
        self.assertAlmostEqual(latitude, 0.0, places=9)
        self.assertAlmostEqual(longitude, -45.0, places=9)
        latitude, longitude = utm_para_latlon(500_000, 0, fuso=23, hemisferio="N")
        self.assertAlmostEqual(latitude, 0.0, places=9)
        self.assertAlmostEqual(longitude, -45.0, places=9)

    def test_datum_declarado_por_fuso(self):
        self.assertEqual(datum_utm(23, "S"), "SIRGAS 2000 (GRS80)")
        self.assertEqual(datum_utm(22, "N"), "SIRGAS 2000 (GRS80)")
        self.assertEqual(datum_utm(1, "S"), "WGS 84")
        self.assertEqual(datum_utm(23, "N"), "WGS 84")


class TestConversaoAngular(unittest.TestCase):
    def test_dms_para_decimal(self):
        self.assertAlmostEqual(converter_angular("20°30'00\"S"), -20.5, places=12)
        self.assertAlmostEqual(converter_angular("45°00'00\"W"), -45.0, places=12)
        self.assertAlmostEqual(converter_angular("45°00'00\"O"), -45.0, places=12)
        self.assertAlmostEqual(converter_angular("10°15'30\"N"), 10 + 15 / 60 + 30 / 3600)

    def test_dmm_para_decimal(self):
        self.assertAlmostEqual(converter_angular("20°30,5'S"), -(20 + 30.5 / 60))

    def test_decimal_brasileiro_e_sinal(self):
        self.assertAlmostEqual(converter_angular("-20,5"), -20.5)
        self.assertAlmostEqual(converter_angular("20,5 S"), -20.5)

    def test_erros_angulares(self):
        for texto in ("20°60'S", "20°30'60\"S", "-20°30'N", "abc", ""):
            with self.assertRaises(GeoPerimetroError, msg=texto):
                converter_angular(texto)


class TestEntrada(unittest.TestCase):
    def test_separadores_e_formatos(self):
        virgula = "P1,0.0,0.0\nP2,0.0,0.001\nP3,0.001,0.001\n"
        pontos, _ = ler_pontos(virgula)
        self.assertEqual(len(pontos), 3)
        tabulacao = "P1\t0,0\t0,0\nP2\t0,0\t0,001\nP3\t0,001\t0,001\n"
        pontos, _ = ler_pontos(tabulacao)
        self.assertEqual(len(pontos), 3)
        dms = "P1;0°00'00\"N;0°00'00\"E\nP2;0°00'00\"N;0°00'03,6\"E\nP3;0°00'03,6\"N;0°00'03,6\"E\n"
        pontos, _ = ler_pontos(dms)
        self.assertAlmostEqual(pontos[1].longitude, 0.001, places=9)

    def test_cabecalho_e_comentario(self):
        texto = "# comentário\nnome;latitude;longitude\n" + QUADRADO_EQUADOR
        pontos, origem = ler_pontos(texto)
        self.assertEqual(len(pontos), 4)
        self.assertIn("WGS 84", origem)

    def test_utm_com_fuso_explicito(self):
        texto = (
            "nome;norte;este\n"
            "P1;10.000.000;500.000\n"
            "P2;10.000.000;500.100\n"
            "P3;9.999.900;500.100\n"
            "P4;9.999.900;500.000\n"
        )
        resultado = analisar_texto(texto, fuso=23, hemisferio="S")
        self.assertIn("SIRGAS 2000", resultado.origem)
        # Lado de 100 m na projeção vale cerca de 100/0,9996 m no terreno
        # junto ao meridiano central: perímetro perto de 400,16 m.
        self.assertAlmostEqual(resultado.perimetro_m, 400.16, delta=0.05)
        self.assertAlmostEqual(resultado.area_m2, 10_008.0, delta=2.0)

    def test_utm_sem_fuso_ou_hemisferio_e_erro(self):
        texto = "P1;10.000.000;500.000\nP2;10.000.000;500.100\nP3;9.999.900;500.100\n"
        with self.assertRaises(GeoPerimetroError):
            analisar_texto(texto)
        with self.assertRaises(GeoPerimetroError):
            analisar_texto(texto, fuso=23)
        with self.assertRaises(GeoPerimetroError):
            analisar_texto(texto, hemisferio="S")
        with self.assertRaises(GeoPerimetroError):
            utm_para_latlon(500_000, 10_000_000)
        with self.assertRaises(GeoPerimetroError):
            converter_ponto("utm", 500_000, 10_000_000)
        with self.assertRaises(GeoPerimetroError):
            converter_ponto("utm", 500_000, 10_000_000, fuso=23)

    def test_erros_de_validacao(self):
        casos = [
            "P1;0;0\nP2;0;0,001\n",  # menos de 3
            "P1;0;0\nP2;0;0,001\nP3;0;0,001\n",  # ponto repetido
            "P1;91;0\nP2;0;0,001\nP3;0,001;0,001\n",  # latitude inválida
            "P1;0;181\nP2;0;0,001\nP3;0,001;0,001\n",  # longitude inválida
            "P1;0\nP2;0;0,001\nP3;0,001;0,001\n",  # campo faltando
            "P1;0;0\nP2;0,001;0\nP3;0,002;0\n",  # alinhados, sem área
        ]
        for texto in casos:
            with self.assertRaises(GeoPerimetroError, msg=texto):
                analisar_texto(texto)

    def test_limite_de_pontos(self):
        linhas = [f"P{i};{i / 10000};{i / 10000}" for i in range(501)]
        with self.assertRaises(GeoPerimetroError):
            ler_pontos("\n".join(linhas))

    def test_fechamento_repetido_aceito(self):
        pontos, _ = ler_pontos(QUADRADO_EQUADOR + "P1;0,000;0,000\n")
        self.assertEqual(len(pontos), 4)


class TestPoligono(unittest.TestCase):
    def test_auto_intersecao_gravata_borboleta(self):
        texto = "P1;0;0\nP2;0,002;0,002\nP3;0;0,002\nP4;0,002;0\n"
        resultado = analisar_texto(texto)
        self.assertTrue(resultado.auto_intersecta)
        self.assertTrue(resultado.intersecoes)
        self.assertIn("auto-interseção", gerar_memorial(resultado))

    def test_memorial_contem_area_perimetro_e_limites(self):
        memorial = gerar_memorial(analisar_texto(QUADRADO_EQUADOR))
        self.assertIn("12.309,07 m²", memorial)
        self.assertIn("443,79 m", memorial)
        self.assertIn("não substitui levantamento topográfico", memorial)
        self.assertIn("média simples dos vértices", memorial)
        for nome in ("P1", "P2", "P3", "P4"):
            self.assertIn(nome, memorial)

    def test_kml_bem_formado_e_com_escape(self):
        pontos, _ = ler_pontos(QUADRADO_EQUADOR.replace("P1", "P1 & <teste>"))
        kml = gerar_kml(pontos, nome="Área & <teste>")
        raiz = ET.fromstring(kml)  # levanta se o XML estiver malformado
        textos = [elemento.text or "" for elemento in raiz.iter()]
        self.assertIn("Área & <teste>", textos)
        coordenadas = [t for t in textos if t.count(",") >= 4]
        self.assertTrue(coordenadas)
        # Anel fechado: primeiro e último par iguais.
        pares = coordenadas[0].split()
        self.assertEqual(pares[0], pares[-1])
        self.assertEqual(len(pares), 5)


class TestCli(unittest.TestCase):
    def _rodar(self, conteudo, *argumentos):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "pontos.csv"
            arquivo.write_text(conteudo, encoding="utf-8")
            saida, erros = io.StringIO(), io.StringIO()
            with redirect_stdout(saida), redirect_stderr(erros):
                codigo = main([str(arquivo), *argumentos])
            return codigo, saida.getvalue(), erros.getvalue()

    def test_cli_resumo_e_memorial(self):
        codigo, saida, _ = self._rodar(QUADRADO_EQUADOR)
        self.assertEqual(codigo, 0)
        self.assertIn("12.309,07 m²", saida)
        codigo, saida, _ = self._rodar(QUADRADO_EQUADOR, "--memorial")
        self.assertEqual(codigo, 0)
        self.assertIn("MEMORIAL DESCRITIVO", saida)

    def test_cli_utm_sem_fuso_retorna_erro(self):
        texto = "P1;10.000.000;500.000\nP2;10.000.000;500.100\nP3;9.999.900;500.100\n"
        codigo, _, erros = self._rodar(texto)
        self.assertEqual(codigo, 2)
        self.assertIn("fuso", erros)
        codigo, saida, _ = self._rodar(texto, "--fuso", "23", "--hemisferio", "S")
        self.assertEqual(codigo, 0)
        self.assertIn("SIRGAS 2000", saida)

    def test_cli_kml(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "pontos.csv"
            destino = Path(pasta) / "saida.kml"
            arquivo.write_text(QUADRADO_EQUADOR, encoding="utf-8")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                codigo = main([str(arquivo), "--kml", str(destino)])
            self.assertEqual(codigo, 0)
            ET.fromstring(destino.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
