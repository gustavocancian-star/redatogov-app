# Novidades do Gold TFM

## 1.10.1 — 21/12/2026 — Instalação mais segura

- **O instalador espera você fechar o Gold TFM aberto.** Antes, com a janela preta aberta, a versão
  antiga continuava rodando por baixo e a nova não aparecia. Agora ele avisa e espera.
- **Ao abrir, o programa reconhece uma versão anterior ainda aberta** e pede para fechar a janela
  dela, em vez de mostrar a versão antiga.
- **Conferido com o Python 3.12 e os pacotes reais** que o instalador baixa:
  - o modelo TimesFM 2.5 baixa e roda;
  - previsão, plano, cenários, backtest e a página funcionam, sem erros;
  - os pacotes do Windows (MetaTrader5 5.0.6231 e PyTorch 2.16) existem para os Pythons 3.11 a 3.13.
- 182 testes automáticos passando, nos Pythons 3.12 e 3.13.

## 1.10.0 — 21/12/2026 — Painel no celular, marcações só no painel e revisão

Feita sobre a versão de 16/11/2026, a que estava instalada. Ao instalar por cima, a configuração
(`config.json`) e os históricos (marcações, alertas e notícias) continuam como estão.

### Novo

- **Painel no celular, de qualquer lugar.** Com o Tailscale (gratuito) no computador e no celular,
  o atalho **Gold TFM no celular** (`CELULAR_LIGAR.bat`) libera o painel para os **seus aparelhos**,
  num endereço como `https://meu-pc.tail1234.ts.net`. Nada fica aberto na internet. No celular,
  **Adicionar à tela inicial** transforma o painel num ícone, como um app. O endereço aparece na aba
  MT5, com um botão **Copiar**. Para desligar: `CELULAR_DESLIGAR.bat`.
- **Stop e alvo automáticos no MetaTrader 5.** O robô `OURO_StopAlvo` coloca stop e alvo de US$ 15
  no preço (ajustável) em toda posição nova do ouro que você abrir, no computador ou no celular.
  Ele nunca abre, fecha ou aumenta posições e não mexe no que você mudar depois.
- **Instalador de dois cliques para o MetaTrader 5** (`mt5\INSTALAR_NO_MT5.bat`): instala o robô,
  limpa as marcações antigas dos gráficos (com cópia de segurança) e reabre o MetaTrader 5 com o robô
  num gráfico GOLD M5.

### Mudou

- **As marcações ficam só no painel.** Liquidez, armadilhas, BOS/CHOCH e cenários não vão mais para
  os gráficos do MetaTrader 5:
  - o painel não grava mais o arquivo de marcações;
  - o indicador `OURO_Marcacoes` saiu do programa;
  - os configuradores não o colocam nos gráficos;
  - o botão "Enviar marcações ao MT5" saiu.

  Para limpar gráficos antigos, use o `INSTALAR_NO_MT5.bat` ou o script `OURO_Remover_Marcacoes`.
- **Avisos no celular:** um de cada vez, curtos, colados embaixo, sem cobrir o gráfico. Ao abrir a
  página, só o aviso mais recente aparece; os outros ficam na aba Alertas.

### Corrigido

- **ATR igual ao do MetaTrader 5.** O ATR(14) do terminal é a média **simples** da amplitude
  verdadeira das últimas 14 barras. O painel usava a média de Wilder, e o valor não batia com o
  gráfico do MT5. Os níveis medidos em ATR (stops, armadilhas, tolerâncias) passam a reagir um
  pouco mais rápido às mudanças de volatilidade.
- **Previsão do TimesFM uma vez por candle.** A previsão era refeita a cada atualização do painel,
  porque o preço do candle em formação fazia parte da chave do cache. Eram alguns segundos de
  processador a cada poucos segundos. Agora o modelo usa só candles fechados e roda uma vez por
  candle, com o mesmo horizonte.
- **Spread nas casas decimais do símbolo.** Antes era arredondado em 2 casas fixas, o que errava em
  corretoras que cotam o ouro com 3 casas.
- **Suportes e resistências com no máximo 0,6 ATR de largura.** Antes, topos e fundos encadeados
  podiam formar uma "região" de vários ATR, com um preço médio enganoso.

### Segurança

- O painel só responde a pedidos endereçados a este computador ou ao endereço do Tailscale. Isso
  protege contra sites maliciosos abertos no computador ("DNS rebinding"). O servidor continua
  escutando só no próprio computador.
- O robô de stop e alvo só consegue **alterar stop e alvo**: nos testes, qualquer chamada que abra,
  feche, compre ou venda é recusada na checagem do código.

### Testes

- 179 testes automáticos passando.
- Novos testes: ATR conferido com a conta do MetaTrader 5; previsão só com candles fechados; spread
  com 3 casas; largura dos suportes e resistências; o instalador do MT5 rodado no PowerShell num
  MetaTrader 5 simulado; o acesso pelo celular (endereços aceitos e recusados, tela inicial e o
  script do Tailscale).
- **Não testado num MetaTrader 5 nem num Windows de verdade**, nem com uma conta Tailscale real:
  confira no seu computador, começando com 0,01 lote no robô.
