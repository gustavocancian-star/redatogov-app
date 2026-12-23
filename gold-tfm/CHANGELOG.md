# Novidades do Gold TFM

## 4.0.0 — 23/12/2026 — Plataforma CANCIAN: uma inteligência, avisos por som e voz, programa com janela própria

**Atualize com o `INSTALAR.bat` e instale de novo no MetaTrader 5** (`mt5\INSTALAR_NO_MT5.bat`): o indicador novo é que
recebe os avisos. As suas configurações e os históricos ficam. O relatório completo está no `RELATORIO_4.0.0.md`.

### CANCIAN Intelligence Core

- **Uma análise só** alimenta o gráfico, os alertas, os históricos, o Chrome, o celular e o MetaTrader 5.
- **Cada cenário tem memória:** formação, desenvolvimento, confirmação, invalidação e encerramento. O programa sabe o que
  já foi avisado, inclusive depois de fechar e abrir.
- **O mesmo movimento é um aviso só**, mesmo visto em M5, M15 e H1 ou por técnicas diferentes.
- Quatro prioridades: baixa, média, alta e crítica. Um indicador sozinho nunca vira oportunidade.

### CANCIAN Voice Assistant

- **Voz em português** no seu computador, sem internet: diz a situação, a direção, os fundamentos, o que confirma e o
  que invalida. Só fala o que foi medido.
- **Seis sinais sonoros** próprios, um para cada tipo de aviso.
- **Uma mensagem por vez e uma interface só:** programa, Chrome, celular ou MetaTrader 5. Se a escolhida não responder,
  a seguinte assume.
- **Modo Silencioso** na janela, no alto do painel e na aba Alertas: para o som, não a análise.
- **Central de Alertas Inteligentes** (aba Alertas): assistente, cenários em acompanhamento, histórico com o resultado
  medido, mensagens ditas e todos os ajustes.

### Programa no Windows

- **Janela própria** com o logotipo, o estado do sistema e o assistente, no lugar da janela preta. Clicar dentro da janela
  preta pausava o programa; isso acabou.
- Aviso discreto no canto da tela, mesmo com o Chrome fechado.
- **Instalador:** ícone oficial na Área de Trabalho e no Menu Iniciar, sem duplicar atalhos em atualizações, e registro em
  Aplicativos instalados.
- **Desinstalador:** remove os atalhos e o programa. Os seus dados ficam, a não ser que você peça para apagar.

### MetaTrader 5

- Os avisos aparecem no painel lateral do gráfico, com o que confirma e o que invalida, e o gráfico pode tocar o sinal e a
  voz. Com vários gráficos abertos, só um toca.
- Botão **Silenciar**, que cala só o MetaTrader 5.
- O programa conversa com o indicador por arquivos: sem DLL, sem permissão nova e sem parar o gráfico.

### Identidade visual

- Logotipo, ícone e cores oficiais na abertura, no cabeçalho, na janela, nos ícones, na aba do Chrome, no indicador e
  nos relatórios. Os gráficos continuam no padrão que você pediu: fundo branco, candles azuis e pretos.

### Corrigido

- Os alertas e o histórico refaziam, em outro momento, a conta que o gráfico já tinha feito, e podiam discordar dele por
  alguns segundos. Agora todos usam o mesmo resultado.
- O mesmo acontecimento gerava alertas repetidos em períodos diferentes.
- **O painel esperava o modelo de previsão para mostrar os preços.** Com o computador ocupado, a espera passou de 25
  segundos num dos testes. Agora os preços e a análise aparecem primeiro, e a previsão entra sozinha. Com o programa
  limitado a 2 núcleos, os primeiros preços saem em 5 segundos; antes, em 14.
- **A agenda econômica era baixada de novo a cada 40 segundos, mais ou menos**, em vez de uma vez por hora, e se o site falhasse os
  avisos antes dos indicadores sumiam em silêncio. Agora ela fica guardada. Se não chegar, a tela e a verificação de saúde
  dizem.
- Clicar em "Testar som e voz" logo depois de ativar o som era recusado com "Nenhuma interface pode tocar agora".
- Um botão de som apertado no meio de uma fala segurava um aviso crítico até a vez dele. Agora o aviso crítico sai primeiro.
- Ao mudar dois ajustes seguidos, ou ligar e desligar o "Histórico 7 dias", uma resposta atrasada podia trazer o valor antigo
  de volta à tela. O programa guardava o certo; só a tela errava.
- No celular, "Ouvir a situação agora" era recusado quando a voz dos avisos estava com o computador e ele não podia tocar.
- Um vazio de preço (FVG) preenchido em mais de 99,5% aparecia como 100%, e a verificação de saúde o acusava como erro.

### Não mudou

- Os critérios de detecção, os indicadores e os cenários. Um teste falha se algum parâmetro mudar.
- As travas: nenhum aviso envia, altera ou fecha ordens; o robô de stop e alvo só altera stop e alvo; o de scalp só
  funciona no Testador e em conta demo.

### Testes

- 371 testes automáticos passando no Python 3.12 e 370 no 3.13 (o da janela foi pulado: falta a biblioteca de janelas no
  ambiente de testes).
- Quatro meses de preços reais passados pelo núcleo e pelo assistente: 13 a 16 mensagens por dia, nenhuma sobreposta.
- Cada aviso desses quatro meses foi conferido com o gráfico por uma conta separada: 10.484 verificações, nenhuma diferença.
- 370 avisos de 24 dias reais tiveram o resultado refeito por uma conta separada: os 370 iguais.
- **A confirmação técnica não mostrou vantagem:** 29% de acerto em 229 cenários decididos, contra 34% de entradas sorteadas
  com as mesmas distâncias (veja o README, "Os avisos da 4.0 com preços reais").
- **Ainda não conferido num Windows nem num MetaTrader 5 de verdade.** O instalador faz a conferência no seu computador.

## 3.0.0 — 23/12/2026 — Gráfico limpo, leitura da IA reorganizada e saúde medida

**Instale de novo também no MetaTrader 5:** `mt5\INSTALAR_NO_MT5.bat`. Além do gráfico novo, isso
corrige um defeito importante do robô de stop e alvo (primeiro item abaixo).

### Corrigido

- **O robô de stop e alvo sumia no primeiro reinício do MetaTrader 5 (erro da 2.0.1 e anteriores).** O
  instalador o punha num gráfico que o MetaTrader 5 não guarda ao fechar. Depois do reinício, as ordens
  novas ficavam **sem stop automático**, sem aviso. Agora o robô vai para um gráfico salvo, o instalador
  reabre o programa e confere se ele voltou, e o painel mostra se ele está ligado.
- **O selo de conexão continuava verde com o programa fechado ou o tablet sem rede.** A página agora mostra
  "Programa sem resposta", apaga os sinais e volta sozinha quando a resposta volta.
- **Dois avisos falsos a cada abertura do programa** ("MetaTrader 5 não conectado" e, segundos depois, "Conexão
  restabelecida"), antes mesmo de a conexão ser tentada. Agora aparece só "Conectando ao MetaTrader 5".
- **Os candles podiam sumir ao trocar de período com o volume desligado** (falha da biblioteca de gráficos,
  contornada).
- O calendário econômico fora do ar podia atrasar as análises. Agora só uma rotina espera por ele, no máximo
  uma vez a cada dois minutos.
- A página do histórico usava uma cor que não existia mais.

### Gráfico e marcações (painel e MetaTrader 5)

- **Três modos:** Limpo (o inicial), Análise e Completo. Um botão oculta tudo, e as categorias podem ser
  ligadas e desligadas. A análise continua igual com as marcações escondidas.
- **Nada cobre os candles.** Linhas finas e faixas transparentes atrás deles; textos curtos na margem, em
  ordem de preço, sem um sobre o outro. Marcações próximas dividem uma etiqueta; as antigas perdem destaque.
- **Uma cor para cada significado**, igual no painel, no histórico e no MetaTrader 5. O estado (possível,
  confirmada, invalidada, neutra) aparece pela linha e pelo símbolo, não só pela cor.
- **Explicação ao passar o mouse**, com 8 campos, e análise completa no painel lateral ao clicar. Nas telas de
  toque, basta tocar.
- **As marcações voltaram ao MetaTrader 5**, no indicador novo `OURO_Leitura_IA`, com os mesmos modos, as
  mesmas explicações e o botão **Ocultar**. Se atrapalharem, um clique as esconde.
- **Painel lateral recolhível** com Mercado, Análise da IA, Notícias e Status do robô.
- Saíram: textos longos sobre os candles, setas de "alvo provável", médias coloridas, legenda grande, faixa
  de volume fixa e avisos sobre o painel.

### MetaTrader 5

- **Um instalador só**, com cópia de segurança antes de mudar, teste de reinício, fotos e relatório.
- **`DESFAZER_NO_MT5.bat`** volta os gráficos e modelos ao que eram.
- Modelo **`XAUUSD_OPERACAO_LIMPA`** aplicado em M1, M5, M15, H1 e H4. Seus desenhos, robôs, indicadores e
  modelos ficam.
- `OURO_Remover_Marcacoes` também reconhece o indicador novo.
- O `INSTALAR.bat` guarda a versão instalada do Gold TFM, com o histórico e as configurações, antes de atualizar.

### Saúde do sistema

- **14 verificações** com medições de verdade: preços comparados com os do gráfico, candles refeitos a partir
  do M1, indicadores recalculados por outra conta, marcações conferidas de novo nos candles. O verde só aparece
  com medição recente.

### Não mudou

- Os critérios de detecção de armadilhas, estrutura, FVG, order blocks e suportes, e os cálculos dos
  indicadores e dos cenários. Um teste falha se algum parâmetro mudar.
- As travas: o painel só lê; o robô de stop e alvo só altera stop e alvo; o de scalp só funciona no Testador e
  em conta demo.

### Testes

- 268 testes automáticos passando, nos Pythons 3.12 e 3.13. Entre os novos: o desenho em centenas de
  gráficos sorteados, a página num navegador de verdade (inclusive com o terminal e o programa fechados) e o
  indicador e o script rodando num MetaTrader 5 simulado.
- **Ainda não conferido num MetaTrader 5 de verdade.** O instalador faz essa conferência no seu computador e
  mostra o resultado no relatório.

## 2.0.1 — 22/12/2026 — Correções nos robôs e no relatório da demo

**Atualize também os robôs:** rode de novo o `INSTALAR_NO_MT5.bat` da pasta `mt5`. As correções
abaixo só valem depois disso.

### Corrigido

- **O veredito da demo era impossível de alcançar (erro da 2.0.0).** O painel julgava cada conta demo
  em separado, mas a demo da ActivTrades vence em 30 dias e a regra padrão faz cerca de 50 operações
  por mês. As 200 operações nunca chegariam. Agora o painel soma as contas demo que usaram os mesmos
  ajustes: regra, alvo, stop, lote e limites.
- **O relatório da demo perdia operações (erro da 2.0.0).** Ficavam de fora as que a corretora encerrava
  com o MetaTrader fechado, as que você fechava à mão e as encerradas com o arquivo aberto no Excel.
  Agora o relatório sai do histórico da conta demo e se completa sozinho.
- **`OURO_Scalper8` podia sair do gráfico ao abrir o MetaTrader (erro da 2.0.0).** O MetaTrader inicia
  os robôs antes de conectar, e o robô recusava a conta ainda sem identificação. Agora ele espera no
  gráfico, sem abrir nada, e continua sozinho quando a conta conecta.
- **Trava de conta do `OURO_Scalper8` mais rígida.** Um tipo de conta ainda não carregado vale zero, e
  zero também quer dizer "demo". Num MetaTrader simulado, com uma conta real nesse estado, o robô da
  2.0.0 chegou a enviar ordens. Não sabemos se isso acontece no MetaTrader de verdade. Agora ele só
  aceita a conta conectada, com número, moeda e tipo demo.
- **`OURO_StopAlvo` podia mexer em posição antiga depois de reiniciar o MetaTrader.** No MetaTrader
  simulado, quando o programa abria sem conectar na hora, as posições existentes pareciam novas, e o
  robô colocava de volta o stop ou o alvo que você tinha tirado. Agora ele compara o horário de
  abertura de cada posição com a última vez em que esteve ligado.
- **`OURO_StopAlvo` podia deixar posição sem stop** em dois casos: aberta com o Algo Trading
  desligado, quando ele era ligado pelas propriedades do robô; e aberta pelo celular em outra conta,
  quando você entrava nela no computador. Agora as duas recebem stop e alvo.

### Mudou

- O relatório do `OURO_Scalper8` grava também o alvo, o stop e os outros ajustes. A aba Scalp mostra
  esses dados e avisa quando há mais de um teste na demo: quanto mais combinações, maior a chance de
  uma passar por sorte. Mostra também quantas operações foram fechadas à mão.
- **Estudo:** nova seção sobre tamanho da conta e spread. Com spread de 0,30 a regra padrão empata;
  com 0,40 ela perde. Também ficou escrito que falta novembro de 2026 em dois dos três servidores.
- As instruções da demo explicam o vencimento em 30 dias, o tempo do teste (uns 4 meses) e o que fazer
  se você também opera à mão no mesmo computador.

### Testes

- **Os robôs agora são executados nos testes**, num MetaTrader 5 simulado, com conta, conexão,
  posições, histórico e arquivos. Os testes conferem:
  - que as operações do `OURO_Scalper8` são iguais às da simulação do painel, uma a uma, nas 6 regras;
  - que nenhuma ordem sai fora do Testador ou de uma demo identificada, com a conta caindo, trocando e
    voltando em qualquer candle;
  - que o relatório da demo não perde nem repete operação;
  - os limites do dia, o relatório lido pelo painel e os reinícios dos dois robôs.
- Os robôs da 2.0.0 não passam em 8 desses 11 testes.
- 214 testes automáticos passando, nos Pythons 3.12 e 3.13.
- **Ainda não conferido num MetaTrader 5 de verdade.**

## 2.0.0 — 21/12/2026 — Scalps de US$ 8: estudo, aba Scalp e robô de teste

**Antes de tudo, o resultado:** o estudo dos scalps de US$ 8 **não aprovou nenhuma regra**. Foram
54 variantes de regras simples, testadas em quase três anos de candles de 1 minuto de servidores
MetaTrader 5, com spread e deslizamento. Nenhuma deu lucro de forma consistente. O robô desta versão
serve para **testar** no Testador de Estratégia e na conta demo. Em conta real ele não abre nada.

### Novo

- **Estudo completo** em `ESTUDO_SCALP_8.md`, com plano escrito antes dos testes, duas fases
  (escolha e validação) e seis critérios de aprovação.
  - A regra escolhida perdeu na validação: −US$ 0,14 por operação, 350 operações, 5 dos 6 critérios
    reprovados.
  - Entradas sorteadas com alvo de 8 e stop de 15 acertaram 63% das vezes em 2026 e ainda assim
    perderam: **taxa de acerto alta não é lucro**.
- **Aba Scalp** no painel, sempre com os candles do seu MetaTrader 5 e o spread de cada candle:
  - quanto o ouro está andando agora e quanto o spread come do alvo de US$ 8;
  - os minutos que o ouro leva para andar US$ 8 em cada hora do dia, no seu horário;
  - o que entradas sorteadas teriam dado nos últimos 30 dias (o custo de operar sem vantagem);
  - **laboratório do robô:** as 6 regras, com stops de 5, 8 e 12, nos últimos ~70 dias. Uma regra
    só vira "candidata" com evidência forte (t ≥ 3, fator de lucro ≥ 1,10, lucro com spread maior e
    melhor que o acaso). Candidata não é aprovada: é a próxima a testar na demo;
  - **relatório do robô:** o resultado no Testador e na demo, lido do arquivo que o próprio robô
    grava. Na demo, o veredito só sai com pelo menos 200 operações.
- **Robô `OURO_Scalper8`** (pasta `mt5`), alvo de US$ 8 com 6 regras de entrada (padrão:
  rompimento contrariado, stop de US$ 12):
  - **só opera no Testador de Estratégia e em conta demo.** Em conta real, de torneio ou não
    identificada, mostra um alerta e não abre nada; nenhum parâmetro muda isso. A conta é conferida
    ao ligar, a cada tick e de novo logo antes de cada ordem;
  - uma posição por vez, lote fixo (padrão: o lote mínimo), stop e alvo enviados junto com a ordem;
  - limites por dia (10 operações, 3 no prejuízo, perda máxima opcional), filtro de spread e de
    horário, saída depois de 60 minutos e antes da pausa diária;
  - sem martingale, sem grade e sem aumentar o lote depois de perda.

### Mudou

- **O `INSTALAR_NO_MT5.bat` também copia e compila o `OURO_Scalper8`**, mas não o coloca em
  gráfico nenhum. O único robô que ele liga continua sendo o `OURO_StopAlvo`.
- O painel passa a ler o spread de cada candle de 1 minuto do MetaTrader 5, usado no laboratório.
- As abas cabem numa linha só também no celular, agora que são seis.

### Testes

- Novos testes conferem:
  - que o robô **decide igual ao painel, candle a candle**: a lógica do robô é compilada à parte e
    comparada com a do laboratório;
  - a trava de conta: o teste reprova o robô se alguém liberar conta real, criar um parâmetro para
    isso, tirar a segunda trava, usar ordem pendente, aumentar o lote ou abrir mais de uma posição;
  - que o robô de scalp nem consegue chamar ordens pendentes, `OrderSend`, mudança de stop de outra
    posição, leitura de saldo ou internet;
  - que, num preço sorteado sem tendência, o laboratório não acha vantagem nenhuma (se um erro
    deixasse a simulação "ver" o candle seguinte, este teste reprovaria).
- 202 testes automáticos passando, nos Pythons 3.12 e 3.13.
- **Ainda não conferido num MetaTrader 5 de verdade:** o robô passou pela checagem de sintaxe com
  um compilador C++ e o instalador pelo PowerShell num MT5 simulado. Se o MetaEditor apontar algum
  erro, o instalador mostra a mensagem.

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
