# geo-perimetro

Calcula área geodésica, perímetro, distância e azimute dos lados de um
polígono a partir de uma lista de pontos nomeados, gera um memorial
descritivo em texto e exporta KML. Python 3.10 ou mais novo, somente
biblioteca padrão: nada para instalar, nenhuma rede, nenhuma conta.

Fiz para uma conferência pequena e concreta: a partir das
coordenadas dos vértices, quanto mede um perímetro e qual é a área
sobre o elipsoide, sem abrir um SIG completo e sem depender de
serviço externo.

## Limites, antes de qualquer número

- É apoio de cálculo. Não substitui levantamento topográfico,
  memorial oficial nem profissional habilitado.
- A área é geodésica, sobre o elipsoide. Não é área de projeção
  plana (como a área calculada direto das coordenadas UTM) nem área
  de matrícula.
- O "centroide" informado é a média simples dos vértices, não o
  centroide de área do polígono.
- A detecção de auto-interseção usa uma projeção local simples; não
  serve para polígonos que cruzam um polo ou abrangem um hemisfério.
- Não faz: desenho em mapa, edição de vértices, conversão para
  outros sistemas de referência além do descrito abaixo, nem
  qualquer juízo sobre confrontantes, titularidade ou registro.
- Identificação do imóvel não é presumida: este cálculo não consulta
  CIB/Sinter nem cadastro imobiliário municipal/SNCR do Incra, e o
  polígono informado não prova inscrição, valor de referência ou
  vinculação do redutor de ajuste (Atos Conjuntos RFB/CGIBS nº 11 e
  nº 30/2026). Quem chama declara a identificação fora daqui.

## Como rodar

Na raiz do repositório:

```
python3 -m geo_perimetro exemplos/poligono-sintetico.csv
```

Saída:

```
Vértices: 4 (coordenadas geográficas em graus (WGS 84))
Área geodésica: 12.309,07 m² (1,2309 ha)
Perímetro: 443,79 m
  P1 -> P2: 111,32 m, azimute 90,00°
  P2 -> P3: 110,57 m, azimute 0,00°
  P3 -> P4: 111,32 m, azimute 270,00°
  P4 -> P1: 110,57 m, azimute 180,00°
Centroide (média simples dos vértices): 0.00050000°, 0.00050000°
```

Opções:

```
python3 -m geo_perimetro arquivo.csv [--fuso N --hemisferio S|N] [--kml saida.kml] [--memorial]
```

- `--memorial` imprime o memorial descritivo completo (vértices,
  lados, área, perímetro e o aviso de limites).
- `--kml saida.kml` grava o polígono e os vértices em KML.
- `--fuso` e `--hemisferio` são obrigatórios quando a entrada é UTM.
  Nenhum fuso ou hemisfério é presumido: sem eles, o programa para
  com erro em vez de chutar uma região.

Exemplo UTM (também sintético):

```
python3 -m geo_perimetro exemplos/poligono-utm-sintetico.csv --fuso 23 --hemisferio S
```

## Formato de entrada

Um ponto por linha, três campos. Linhas vazias e linhas começadas
por `#` são ignoradas. Um cabeçalho opcional (`nome;latitude;longitude`
ou `nome;norte;este`) é reconhecido. Máximo de 500 pontos; mínimo de
3 vértices distintos. Repetir o primeiro vértice no fim, para fechar
o anel, é aceito.

Coordenadas geográficas, `nome;latitude;longitude`, em graus
decimais, graus e minutos decimais ou graus, minutos e segundos:

```
P1;-20,500000;-45,500000
P2;20°30'00"S;45°30'00"W
P3;20°30,5'S;45°30,5'W
```

Hemisfério aceito: N, S, E, W ou O (oeste). Sinal e hemisfério
contraditórios são erro.

Coordenadas UTM em metros, `nome;norte;este`, sempre com `--fuso` e
`--hemisferio`:

```
nome;norte;este
P1;10.000.000;500.000
P2;10.000.000;500.100
P3;9.999.900;500.100
```

Separadores de campo: `;`, tabulação ou `,`. Com `;` ou tabulação,
os números podem usar o formato brasileiro (`7.752.366,29`). Com `,`
separando os campos, o decimal precisa ser ponto (`-20.5`), porque a
vírgula já separa os campos.

Os arquivos em `exemplos/` são sintéticos e fictícios: coordenadas
inventadas, de números redondos, sem relação com imóvel, pessoa ou
lugar real.

## Método e precisão

Tudo implementado neste repositório, sem biblioteca externa:

- **UTM → latitude/longitude**: série inversa de Transverse Mercator
  (fórmulas de Snyder/USGS). Dentro do fuso, o erro da série fica
  abaixo de 1 mm. Nos fusos brasileiros (17 a 25 no hemisfério sul,
  17 a 22 no norte) o elipsoide é o GRS80, do SIRGAS 2000; fora
  deles, o WGS 84. A saída declara qual datum foi usado.
  Coordenadas geográficas de entrada são tratadas como WGS 84.
- **Distância e azimute de cada lado**: fórmula inversa de Vincenty
  sobre o WGS 84, precisão da ordem de 0,5 mm quando converge. Para
  pontos quase antipodais, em que Vincenty pode não convergir, há
  um fallback esférico declarado na saída; nesse caso o erro pode
  chegar a cerca de 0,5% da distância.
- **Área**: latitudes convertidas para latitudes autálicas e soma de
  Chamberlain-Duquette sobre a esfera autálica, com cada lado
  subdividido em trechos de no máximo 0,001 rad. Para polígonos
  locais (lados de até dezenas de quilômetros), o erro do método
  fica muito abaixo de 0,001% da área; na prática, quem manda é a
  precisão das coordenadas de entrada.

Os testes trazem casos-ouro conferidos fora do código: o quadrado de
0,001° no equador (área de cerca de 12.309,1 m², perímetro de cerca
de 443,79 m), o exemplo clássico publicado por Vincenty
(54.972,271 m) e o ponto UTM no meridiano central sobre o equador.

## Testes

```
python3 -m unittest discover -s tests -v
```

## Uso como biblioteca

```python
from geo_perimetro import analisar_texto, gerar_memorial, gerar_kml

resultado = analisar_texto(open("pontos.csv", encoding="utf-8").read())
print(resultado.area_m2, resultado.perimetro_m)
print(gerar_memorial(resultado))
```

Para entrada UTM, passe `fuso=` e `hemisferio=` a `analisar_texto`;
sem eles, a leitura levanta erro, como na linha de comando.

## Manutenção

Postei como está, sem suporte, sem garantia e sem prazo de resposta.
Correções e sugestões são bem-vindas, mas podem ficar sem resposta
por tempo indeterminado. Confira qualquer número que for
usar em trabalho real com uma segunda fonte.

## Licença

MIT, ver `LICENSE`. Ver também `NOTICE`.


## Governança — Congelado como referência (2026-12-26)

Este repositório está **congelado como referência**. A fonte única ativa para perímetro/geo é **`veritax-web`**.
