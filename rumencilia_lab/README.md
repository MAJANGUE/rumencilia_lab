# RúmenCilia Lab

Aplicação Flask para segmentação exploratória e morfometria de objectos candidatos a ciliados ruminais em imagens de microscopia óptica. Inclui hospedeiros ovino, caprino, bovino e búfalo, SQLite, curadoria taxonómica, API e CSV.

## Instalação

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

No Windows, activar com `.venv\\Scripts\\activate`. Abrir http://127.0.0.1:5000.

## Protocolo de utilização

1. Calibrar cada configuração microscópica com micrómetro de platina e calcular `µm/pixel = comprimento conhecido em µm / comprimento observado em pixels`.
2. Capturar microfotografias com metadados de amostra, hospedeiro, ampliação, preparação, fixação, data e operador (os últimos podem ser registados em observações).
3. Escolher polaridade do contraste e área mínima; verificar visualmente os contornos numerados.
4. Rever artefactos, detritos, organismos sobrepostos e células truncadas; a aplicação não possui ferramenta de exclusão individual de candidatos, pelo que exportações devem ser curadas antes da inferência estatística.
5. Introduzir género e espécie apenas quando os caracteres diagnósticos permitirem; assinalar validação manual.
6. Exportar CSV, conservar imagens originais separadamente e realizar análises estatísticas com unidades experimentais adequadas.

## Definições

Comprimento/largura: eixos maior/menor de elipse ajustada ao contorno; não necessariamente comprimento anatómico.
Área: área 2D projectada; perímetro: comprimento do contorno; circularidade: 4πA/P²; razão de eixos: maior/menor; solidez: A/área do casco convexo; diâmetro equivalente: sqrt(4A/π).

## Limitações científicas e técnicas

- **Não existe classificador de IA treinado ou validado.** Segmentação por Otsu e operações morfológicas não constituem identificação taxonómica.
- Não quantifica ciliados por mL, pois não recolhe volume de amostra, diluição nem geometria de câmara de contagem.
- Não corrige distorções ópticas, sobreposição, contraste variável, artefactos de preparação nem viés de segmentação.
- Requer validação independente por espécie/hospedeiro e comparação com medições manuais, incluindo concordância entre observadores.
- Os valores calculados são de objectos candidatos e não devem ser tratados como observações biológicas confirmadas sem curadoria.
- Para disponibilização pública: adicionar autenticação, CSRF, HTTPS, controlo de acesso, limites de taxa, backups e servidor WSGI; o servidor embutido é apenas local.

## Referências

- Dehority, *Laboratory Manual for Classification and Morphology of Rumen Ciliate Protozoa*: https://searchworks.stanford.edu/view/14180495
- Vale, *Taxonomia e morfologia de protozoários ciliados...*: https://repositorio.ufjf.br/items/27d23949-36aa-470c-ab88-d52184927182
- OpenCV contour properties: https://docs.opencv.org/4.11.0/d1/d32/tutorial_py_contour_properties.html
- Flask file uploads: https://github.com/pallets/flask/blob/master/docs/patterns/fileuploads.rst
