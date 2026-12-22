# Gold TFM

Painel do ouro (XAUUSD) no navegador que cruza três leituras do mercado:

1. **Técnica e estrutura** — tendência, rompimentos (BOS) e mudanças de estrutura (CHOCH) em
   seis tempos gráficos (M1 a D1), médias (EMA 20/50/200), RSI, ATR e divergências, order
   blocks, FVG, suportes e resistências.
2. **Liquidez e armadilhas** — onde costumam ficar os stops e quando o preço os captura e volta:
   varredura de liquidez (stop hunt), falso rompimento (fakeout), bull trap e bear trap, cada
   uma marcada como **em formação**, **confirmada** ou **invalidada**.
3. **Notícias e macro** — um monitor automático que lê fontes confiáveis **a cada 5 minutos**
   (Fed, inflação, emprego, dólar, juros, geopolítica, bancos centrais, ETFs) e classifica cada
   manchete por relevância e impacto provável no ouro.

Com isso o painel apresenta **sempre três cenários** — comprador, vendedor e neutro (aguardar)
— com gatilho, região de entrada, stop técnico, alvo, risco:retorno e a contagem de
confirmações, e emite **alertas** quando algo novo acontece. Também traz as previsões do
**TimesFM 2.5** (Google Research), o cálculo do tamanho da posição e o histórico do plano do modelo.

**Os preços vêm do MetaTrader 5 da sua corretora** (ex.: ActivTrades), em somente leitura, e
nada os substitui: se o terminal fecha ou para de receber cotações, o painel avisa e suspende
a análise em vez de trocar de fonte. Tudo roda no seu computador: um pequeno servidor em
Python lê o terminal e entrega a página em `http://127.0.0.1:8765`. **Pelo celular**, o mesmo
painel abre de qualquer lugar, só nos seus aparelhos, pelo Tailscale (veja "Abrir no celular").
As marcações (liquidez, armadilhas, cenários) ficam **só no painel**: não vão mais para os
gráficos do MetaTrader 5. O que mudou em cada versão está em **`CHANGELOG.md`**.

**Começar em 3 passos:** instale (abaixo), abra o MetaTrader 5 logado e dê dois cliques no
atalho **Gold TFM**. Se algo não conectar, dê dois cliques em **`DIAGNOSTICO.bat`**.

> **Leia antes de usar com dinheiro.** O painel prioriza preservar capital: sem gatilho
> confirmado pelo preço ele manda aguardar, e notícia nenhuma vira sinal sozinha. Mesmo assim,
> nos testes com o histórico **nenhum destes sinais mostrou vantagem comprovada** depois do
> custo (os números estão em "O que o histórico mostrou"). Use-o para organizar a leitura do
> mercado e controlar o risco, não como previsão.

**Novo na 2.0: scalps de US$ 8.** A aba **Scalp** mostra quanto o ouro está andando agora, quanto
o spread come de cada operação e um laboratório que testa regras de scalp nos candles do seu
MetaTrader 5. O robô `OURO_Scalper8` executa essas regras, mas **só no Testador de Estratégia e em
conta demo**. O estudo com quase três anos de candles de 1 minuto **não aprovou nenhuma regra**
(veja "Scalps de US$ 8" e o `ESTUDO_SCALP_8.md`).

## Como instalar

### Windows (recomendado)

1. Baixe o arquivo `GoldTFM-instalador.zip`.
2. Clique com o botão direito nele e escolha **Extrair tudo**.
3. Na pasta extraída, dê dois cliques em **`INSTALAR.bat`**.
   Se aparecer "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.

O instalador (`instalar.ps1`, texto puro, pode ser lido antes):

- copia a plataforma para `C:\Users\<você>\GoldTFM`;
- instala o Python 3.12 do site oficial, só para o seu usuário, se você não tiver um Python 3.10–3.13;
- cria um ambiente virtual e instala PyTorch (CPU) e TimesFM;
- baixa o modelo (cerca de 900 MB);
- cria o atalho **Gold TFM** na Área de Trabalho e abre a plataforma.

Leva de 5 a 15 minutos na primeira vez, dependendo da internet; precisa de cerca de 3 GB livres.
Pode ser rodado de novo sem problema: reaproveita o que já estiver instalado.

Para usar depois: atalho **Gold TFM**. Abre uma janela preta (o servidor; deixe aberta) e o
navegador em `http://127.0.0.1:8765`. Para encerrar, feche a janela preta.

**Rede corporativa:** a instalação precisa acessar python.org, pypi.org,
files.pythonhosted.org, download.pytorch.org e huggingface.co; o uso diário precisa de
query1.finance.yahoo.com, api.gold-api.com, nfs.faireconomy.media (agenda) e, para as notícias,
news.google.com, www.federalreserve.gov, www.forexlive.com, www.investing.com e
feeds.finance.yahoo.com. Se algum estiver bloqueado na instalação, o instalador mostra qual etapa
falhou; no uso, a aba Notícias mostra quais fontes não responderam.

### macOS / Linux

Com Python 3.10–3.13 instalado: `./run.sh` dentro da pasta (instala na primeira vez e abre).
O MetaTrader 5 e o pacote de integração só existem para Windows: nesses sistemas o painel
funciona apenas com a referência externa (Yahoo), escolhida no campo **Fonte**.

### Manual

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # no Windows: .venv\Scripts\pip
.venv/bin/python app.py
```

## Abrir no celular (de qualquer lugar)

O painel continua rodando no seu computador, com os preços do MetaTrader 5, e o celular o abre
pela internet de forma privada, usando o **Tailscale** (gratuito): ele liga os seus aparelhos por
uma rede criptografada. **Só os aparelhos da sua conta Tailscale abrem o painel**; nada fica aberto
na internet, e o servidor continua escutando só no próprio computador.

1. Instale o **Tailscale** no computador (tailscale.com/download) e no celular (Play Store ou App
   Store) e entre nos dois com a **mesma conta** (Google, Microsoft ou Apple).
2. No computador, dê dois cliques no atalho **Gold TFM no celular** da Área de Trabalho (ou em
   `CELULAR_LIGAR.bat`, na pasta do Gold TFM). Na primeira vez, o Tailscale pode mostrar um link
   para ativar o recurso **Serve/HTTPS** da sua conta: abra, confirme e rode o atalho de novo.
3. O atalho mostra o endereço, algo como `https://meu-pc.tail1234.ts.net`. Ele também aparece na
   aba **MT5** do painel, com um botão **Copiar** (mande para você mesmo pelo WhatsApp ou e-mail).
4. No celular, com o app Tailscale ligado, abra o endereço e use **Adicionar à tela inicial** no
   menu do navegador: o painel vira um ícone, como um app.

Basta fazer uma vez: o acesso continua ligado depois de reiniciar o computador. Para desligar:
`CELULAR_DESLIGAR.bat`. O computador precisa estar **ligado**, com o **Gold TFM** e o
**MetaTrader 5** abertos (é dali que vêm os preços). No celular, os alertas aparecem dentro da
página, um de cada vez; as notificações do sistema do celular não são usadas.

O servidor só aceita pedidos endereçados a este computador (`127.0.0.1`) ou ao endereço do Tailscale
(`.ts.net`), o que também protege o painel de sites maliciosos abertos no computador. Para usar
outro nome (por exemplo, o IP do computador na rede de casa, com `HOST=0.0.0.0`), acrescente-o em
`hosts_permitidos` no `config.json`.

## Integração com o MetaTrader 5

O Gold TFM usa o pacote oficial `MetaTrader5` para Python. Com o terminal aberto e logado, ele:

- acha o terminal e confere se está conectado à corretora;
- acha o ouro sozinho (XAUUSD, GOLD ou com sufixo da corretora, sempre o cotado em dólar);
- lê os candles de **M1, M5, M15, H1, H4 e D1** direto da corretora (o H4 é o dela, alinhado
  ao relógio do servidor) e o preço de venda (bid) e de compra (ask) a cada segundo;
- detecta o fuso do servidor e mostra o gráfico **no horário da corretora**, igual ao do MT5
  (pode ser trocado para o horário do computador em Camadas);
- mostra spread, ticks e spread médio dos últimos 5 minutos (`copy_ticks_range`);
- avisa quando a conexão cai, quando o terminal perde o servidor ou quando passa de 90
  segundos sem tick com o mercado aberto — e **suspende a análise** até os preços voltarem.

**Nada substitui o preço da corretora.** Uma referência externa (gold-api.com) é consultada só
para comparar: a aba MT5 mostra a diferença e avisa se ela for anormal. O futuro de ouro do
Yahoo continua disponível no campo **Fonte** como "Referência externa", para estudo sem o MT5,
mas só entra se você o escolher.

Para começar:

1. Abra uma conta **MetaTrader 5** na sua corretora. Uma **conta demo (gratuita)** basta e é o
   ambiente recomendado para testes e simulações.
2. Abra o MetaTrader 5, faça login (marque "Salvar senha") e confira se o ouro aparece na
   Observação do Mercado.
3. Abra o Gold TFM. Em até 10 segundos o indicador no topo mostra a corretora e o símbolo.

### Diagnóstico (etapas 1 e 2)

Dois cliques em **`DIAGNOSTICO.bat`** (ou o botão na aba **MT5** do painel) geram um relatório
que confere, sem alterar nada: Python, pacote, terminal, tipo de conta, símbolo, cotação, fuso
do servidor, candles de cada período, ticks, diferença para a referência externa e a pasta usada
pelo configurador dos gráficos. Os itens marcados com `>>>` pedem que você compare o número com a tela do
MetaTrader 5 — é a conferência de que os preços batem. O relatório fica em `diagnostico.txt`.

### O que o programa nunca faz

- O painel não envia, altera nem cancela ordens; não abre nem fecha posições; não liga robôs.
- Não lê saldo, posições nem histórico da conta; não pede nem guarda senha. Da conta, ele só lê o
  relatório que o robô de scalp grava com as operações dele (arquivo na pasta comum do MT5).
- Não altera nenhuma configuração financeira da conta.
- Um teste automático (`tests/test_safety.py`) falha se qualquer função de negociação aparecer
  no código, em Python ou em MQL5, fora das duas exceções abaixo.
- **Duas exceções, pedidas por você, ambas na pasta `mt5`, fora do painel:**
  - o robô `OURO_StopAlvo` coloca stop e alvo nas posições que **você** abre (veja "Stop e alvo
    automáticos"). Ele nunca abre, fecha ou aumenta posições; os testes conferem que ele só
    consegue alterar stop e alvo;
  - o robô `OURO_Scalper8` abre e fecha as próprias posições **só no Testador de Estratégia e em
    conta demo** (veja "Scalps de US$ 8"). Em conta real, de torneio ou não identificada, ele não
    abre nada, e nenhum parâmetro muda isso; os testes conferem a trava. O instalador não o coloca
    em gráfico nenhum.

Ajustes opcionais: copie `config.exemplo.json` como `config.json`.

| Campo | Para que serve |
|---|---|
| `mt5_symbol` | nome exato do ouro, se a detecção automática escolher o símbolo errado |
| `mt5_path` | caminho do `terminal64.exe`, se houver mais de um MetaTrader 5 instalado |
| `mt5_utc_offset_hours` | fuso do servidor do MT5 em horas, se a detecção automática errar |
| `mt5_autostart` | `true` faz o Gold TFM abrir o MetaTrader 5 sozinho |
| `mt5_enabled` | `false` desliga a integração |
| `radar_enabled` | `false` desliga as rotinas de mercado e de notícias em segundo plano |
| `history_enabled` | `false` desliga o histórico das marcações da IA (registro e avaliação) |
| `hosts_permitidos` | outros nomes de endereço aceitos pelo painel (ex.: `["192.168.0.10"]`); por padrão, só este computador e o Tailscale (`.ts.net`) |
| `mt5_common_files` | pasta `Common\Files` do MetaTrader 5, onde o robô de scalp grava o relatório, se a detecção automática errar |
| `scalp_candles_lab` | quantos candles de 1 minuto o laboratório da aba Scalp usa (padrão 100000, cerca de 70 dias; de 3000 a 200000) |

## Organizar o MetaTrader 5

O pacote de Python não mexe em gráficos, então a organização visual é feita por arquivos MQL5
(pasta `mt5/`) que rodam **dentro do MetaTrader 5**:

| Arquivo | Tipo | O que faz |
|---|---|---|
| `OURO_Configurar.mq5` | script | abre os gráficos do ouro em M1, M5, M15, H1 e H4 no **padrão de cores** (abaixo): candles, volume, linhas de compra e venda, separadores de período, médias; RSI 14 e ATR 14 só no M5 (o principal), para não poluir; salva os modelos **OURO-ANALISE** (completo) e **OURO-LIMPO** (só médias e volume) e troca o modelo **default** (o que o MetaTrader 5 usa em todo gráfico novo), guardando o anterior como **default-original** |
| `OURO_Medias.mq5` | indicador | EMA 20 (laranja), 50 (verde) e 200 (magenta, mais grossa) num indicador só; cores escolhidas para não se confundirem com os candles azuis e pretos |
| `OURO_StopAlvo.mq5` | robô (Expert) | coloca stop e alvo automáticos (padrão: US$ 15 no preço) em toda posição nova do ouro que você abrir; nunca abre nem fecha posições (veja "Stop e alvo automáticos") |
| `OURO_Remover_Marcacoes.mq5` | script | tira de todos os gráficos abertos o antigo indicador de marcações do Gold TFM e os desenhos dele; os seus desenhos e os outros indicadores ficam |

### Padrão de cores

Todos os gráficos montados pelo script seguem o mesmo padrão, conferido por `tests/test_cores.py`
(inclusive o contraste de cada cor com o fundo, pela fórmula do WCAG):

| Elemento | Cor | Propriedade do MetaTrader 5 |
|---|---|---|
| Fundo | branco (255,255,255), uniforme | `CHART_COLOR_BACKGROUND` |
| Eixos, escalas, preços e OHLC | quase preto (20,20,20) | `CHART_COLOR_FOREGROUND` |
| Candles de alta: corpo | azul (0,90,230) | `CHART_COLOR_CANDLE_BULL` |
| Candles de alta: pavio e borda | o mesmo azul | `CHART_COLOR_CHART_UP` |
| Candles de baixa: corpo | preto (0,0,0) | `CHART_COLOR_CANDLE_BEAR` |
| Candles de baixa: pavio e borda | o mesmo preto | `CHART_COLOR_CHART_DOWN` |
| Grade | desligada (se religada: cinza 235) | `CHART_SHOW_GRID`, `CHART_COLOR_GRID` |
| Doji (abertura = fechamento) | cinza-escuro (90,90,90) | `CHART_COLOR_CHART_LINE` |
| Volume | cinza-claro (180,180,180) | `CHART_COLOR_VOLUME` |
| Linha de venda (bid) / compra (ask) | cinza (110,110,110) / vermelho suave (205,85,85) | `CHART_COLOR_BID`, `CHART_COLOR_ASK` |
| Stop e alvo de posições | laranja (210,120,0) | `CHART_COLOR_STOP_LEVEL` |

Onde vale: nos cinco gráficos (M1, M5, M15, H1, H4), nos modelos OURO-ANALISE e OURO-LIMPO, no
modelo **default** (gráficos novos já abrem assim) e nos outros gráficos que estiverem abertos no
mesmo perfil (só as cores; indicadores e períodos deles não mudam). O MetaTrader 5 grava o perfil
ao fechar e os modelos são arquivos em `MQL5\Profiles\Templates`, então tudo continua igual depois
de fechar e reabrir.

Para voltar ao modelo de antes nos gráficos novos: num gráfico qualquer, botão direito → **Modelos
→ default-original**; depois botão direito → **Modelos → Salvar modelo…** → `default`.

### Com um duplo clique

Há dois configuradores; os dois fazem a mesma coisa no MetaTrader 5 e só pedem uma resposta sua:

- **Só os gráficos, sem instalar o painel** — `mt5\CONFIGURAR_GRAFICOS.bat` (também entregue
  sozinho como `GoldTFM-graficos-MT5.zip`, com um `LEIA-ME.txt`). Usa só o PowerShell que já vem
  no Windows; não instala nada. Põe nos gráficos as médias, o RSI e o ATR, sem as marcações do painel.
- **Com o painel instalado** — `CONFIGURAR_MT5.bat` (atalho **Configurar MetaTrader 5 (Gold TFM)**
  na Área de Trabalho). Faz o mesmo, a partir do painel. Nenhum dos dois põe marcações nos gráficos:
  elas ficam só no painel.

O que acontece, sempre mostrado na tela:

1. Acha o MetaTrader 5 aberto e a pasta de dados dele (se houver dois abertos, pergunta qual).
2. Copia os arquivos para a pasta do terminal e os compila com o MetaEditor do próprio terminal.
   Se a compilação falhar, **para aqui**, sem mexer no MetaTrader 5, e guarda a mensagem do
   MetaEditor no relatório.
3. Pergunta se pode fechar e reabrir o MetaTrader 5. Sem o seu "S", nada é fechado.
4. Pede ao MetaTrader 5 para fechar (como o X da janela; nunca à força) e o reabre com um arquivo
   de configuração de inicialização — recurso documentado pela MetaQuotes (`terminal64.exe
   /config:arquivo`, seção `[StartUp]`, chave `Script`) — num perfil novo, `OURO - MONITORAMENTO E
   ANALISE`. O script monta os cinco gráficos e grava o que fez em `MQL5\Files\GoldTFM\configuracao.txt`.
5. Fecha e reabre o MetaTrader 5 do jeito normal, já no perfil novo (o terminal grava o perfil ao
   fechar), e diz o que sobrou: apertar `Alt+R`. Os gráficos antigos continuam no perfil de antes.

O arquivo de configuração tem só o perfil, o script e o gráfico provisório em que o script roda:
nada de conta, senha ou robôs. O relatório fica em `configuracao_graficos.txt` (ou
`configuracao_mt5.txt`), na pasta do configurador.

**O que foi e o que não foi testado:** cada função MQL5 usada foi conferida na documentação
oficial; os três arquivos passam numa checagem de sintaxe e de tipos (compilador C++ contra as
assinaturas documentadas, `tests/test_mq5_syntax.py`); os dois configuradores rodam de ponta a
ponta contra um Windows e um MetaTrader 5 simulados (`tests/test_configurar.py` e
`tests/test_configurar_graficos.py`, este no PowerShell). **Nada disso rodou num MetaTrader 5 de
verdade**: o MetaEditor só existe para Windows e não pôde ser instalado no ambiente em que o
programa foi escrito. Se algo falhar, o relatório traz a mensagem exata.

### Passo a passo manual

1. Com o MetaTrader 5 aberto, vá à aba **MT5** do painel e clique em **Copiar arquivos para o
   MT5** (ou copie os arquivos à mão: **Arquivo → Abrir pasta de dados**, `MQL5\Indicators\GoldTFM`
   e `MQL5\Scripts\GoldTFM`).
2. No MetaTrader 5, abra o **Navegador** (`Ctrl+N`), clique com o botão direito em **Scripts**
   e escolha **Atualizar**. Se `GoldTFM` não aparecer, abra o MetaEditor (`F4`), abra cada
   arquivo de `Scripts\GoldTFM` e `Indicators\GoldTFM` e tecle `F7` (Compilar).
3. Dê dois cliques em **Scripts → GoldTFM → OURO_Configurar**.
4. Tecle **`Alt+R`** (Janela → Lado a lado) para arrumar os cinco gráficos.
5. **Arquivo → Perfis → Salvar como…** e digite **`OURO - MONITORAMENTO E ANÁLISE`**. O perfil
   guarda os gráficos e a arrumação; ele reabre junto com o terminal.

Para abrir um gráfico novo já configurado: botão direito no gráfico → **Modelos →
OURO-ANALISE** (ou OURO-LIMPO).

### Janelas (não dá para automatizar: o MetaTrader 5 não oferece comando para isso)

- **Observação do Mercado** (`Ctrl+M`), à esquerda: botão direito → **Ocultar tudo** e deixe só
  o ouro (e o que mais você acompanhar); botão direito → **Colunas** → marque **Spread**, para
  ver compra, venda e spread.
- **Navegador** (`Ctrl+N`), abaixo da Observação do Mercado.
- **Caixa de Ferramentas** (`Ctrl+T`), embaixo: abas Alertas e Diário (as mensagens dos
  indicadores aparecem em Experts).
- **Janela de Dados** (`Ctrl+D`), se quiser os valores da barra sob o cursor.
- Para ganhar espaço, esconda as barras que não usa em **Exibir → Barras de Ferramentas**.

### Recomendações de segurança no terminal

- O painel não precisa do botão **Algo Trading**. Ele só precisa ficar ligado se você usar o robô
  de stop e alvo (`OURO_StopAlvo`), o único programa do Gold TFM que pode alterar posições — e só o
  stop e o alvo das que você abriu.
- Em **Ferramentas → Opções → Negociação**, deixe **Negociação com um clique** desmarcada.
- Use conta demo para testes. O diagnóstico avisa se a conta for real ou se o Algo Trading
  estiver ligado.

### Se preferir configurar à mão

1. Abra o gráfico do ouro e escolha o período (M5).
2. `F8` (Propriedades): aba **Comum** → Candles; marque Mostrar OHLC, linha Bid, linha Ask,
   separadores de período e volume de ticks; desmarque a grade. Aba **Cores**: fundo branco,
   primeiro plano (textos e eixos) preto, barra de alta e corpo do candle de alta azuis, barra de
   baixa e corpo do candle de baixa pretos (a "barra" é a cor do pavio e da borda).
3. **Inserir → Indicadores → Tendência → Moving Average**: período 20, método Exponential,
   aplicar a Close, cor laranja. Repita com 50 (verde) e com 200 (magenta).
4. **Inserir → Indicadores → Osciladores → Relative Strength Index** (período 14) e
   **Average True Range** (período 14).
5. Botão direito no gráfico → **Modelos → Salvar modelo…** → `OURO-ANALISE`.
6. Abra os outros períodos (M1, M15, H1, H4), aplique o modelo, tecle `Alt+R` e salve o perfil.
7. Para os gráficos novos abrirem no mesmo padrão: num gráfico só com as cores (sem indicadores),
   **Modelos → Salvar modelo…** → `default` (guarde antes o atual com outro nome, se quiser).

### Marcações: só no painel

A seu pedido, as marcações do painel (liquidez, suportes e resistências, armadilhas, BOS/CHOCH,
cenários) **não vão mais para os gráficos do MetaTrader 5**: o painel não grava mais o arquivo
que o indicador lia, o indicador `OURO_Marcacoes` saiu do programa e os configuradores não o colocam
nos gráficos. Para tirar dos seus gráficos as marcações que ficaram de versões anteriores:

- **`mt5\INSTALAR_NO_MT5.bat`** (recomendado): limpa todos os gráficos e modelos salvos, com uma
  cópia de segurança antes (pasta `MQL5\Profiles-copia-GoldTFM-DATA`), e instala o robô de stop
  e alvo; ou
- o script **OURO_Remover_Marcacoes** (Navegador → Scripts), que limpa os gráficos abertos.

## Stop e alvo automáticos (robô OURO_StopAlvo)

Um robô pequeno, à parte do painel, que roda dentro do MetaTrader 5: assim que aparece uma posição
nova no ouro **sem stop ou sem alvo**, ele coloca os dois a uma distância fixa do preço de entrada.
Padrão: **US$ 15 no preço**.

| Você abre | Stop | Alvo |
|---|---|---|
| compra a 3.540,00 | 3.525,00 | 3.555,00 |
| venda a 3.540,00 | 3.555,00 | 3.525,00 |

- Vale para ordens abertas no computador **ou no celular**, desde que o MetaTrader 5 do computador
  esteja aberto com o robô no gráfico; ordens abertas com o computador desligado recebem stop e alvo
  quando você abrir o MetaTrader 5 de novo (o preço pode ter andado nesse tempo).
- **Nunca abre, fecha, aumenta ou inverte posições.** Se você mudar ou tirar o stop ou o alvo de uma
  posição depois, ele não coloca de volta. Posições que já estavam abertas antes de ligá-lo pela
  primeira vez ficam como estão (opção para incluí-las).
- Se não conseguir colocar (mercado fechado, stop já ultrapassado, Algo Trading desligado), mostra um
  alerta e tenta de novo sozinho; as mensagens ficam em **Ferramentas → Experts**.
- **Quanto se arrisca:** US$ 15 no preço = **US$ 15 para cada 0,01 lote** (0,04 lote = US$ 60;
  0,10 lote = US$ 150), mais o spread. Some todas as posições abertas antes de abrir outra.
- Opções (dois cliques no nome do robô no gráfico → **Entradas**): a distância do stop e do alvo;
  medir em **distância no preço** (padrão) ou em **valor em dinheiro por posição** (15 = perder ou
  ganhar US$ 15 por posição, qualquer que seja o lote); colocar só o stop ou só o alvo.

**Instalar:** na pasta `mt5`, dois cliques em **`INSTALAR_NO_MT5.bat`**. Ele pede licença para fechar
o MetaTrader 5 (as posições continuam abertas na corretora), copia e compila os robôs (o de scalp
fica instalado, mas desligado) e o script de remoção, limpa as marcações antigas (com cópia de segurança) e reabre o MetaTrader 5 com o
**Algo Trading** ligado e o robô num gráfico **GOLD M5**. Confira o nome `OURO_StopAlvo` com um
chapéu azul no canto de cima, à direita, e faça o primeiro teste com **0,01 lote**. O passo a passo
manual está em `mt5\LEIA-ME-MT5.txt`. O robô e o instalador foram conferidos com um compilador e
com o PowerShell num MetaTrader 5 simulado, **não num terminal de verdade**: se o MetaEditor apontar
algum erro, o instalador mostra a mensagem e o registro fica em `mt5\instalar_mt5.log`.

## Scalps de US$ 8: aba Scalp e robô OURO_Scalper8 (só teste)

**Resultado do estudo: NÃO APROVADO.** O estudo testou 54 variantes de 5 famílias de regras de
scalp, com alvo de US$ 8, em quase três anos de candles de 1 minuto de servidores MetaTrader 5
(2024 a 2026), com spread e deslizamento. Todas perderam na fase de escolha. A regra escolhida
perdeu de novo na validação, em 5 dos 6 critérios. Nenhuma variante foi positiva nas três provas
(escolha, validação e um segundo servidor). Os números estão em **`ESTUDO_SCALP_8.md`**.

Duas lições do estudo:

- **Taxa de acerto alta não é lucro.** Entradas sorteadas com alvo de 8 e stop de 15 acertaram 63%
  das vezes em 2026 e ainda perderam dinheiro: o alvo é menor que o stop e o spread é pago sempre.
- **O spread pesa:** com 0,30 de spread, cada operação começa perdendo cerca de 4% do alvo.

### A aba Scalp

Tudo com os candles do **seu** MetaTrader 5 e o spread de cada candle, nada de fora:

- **Agora:** amplitude dos últimos 30 minutos, spread e quanto ele come do alvo.
- **Por hora do dia:** os minutos que o ouro leva, na mediana, para andar US$ 8. Em 2026 isso foi de
  6 a 9 minutos na abertura de Nova York e de 10 a 24 minutos de madrugada.
- **Entradas ao acaso:** o que comprar ou vender por sorteio teria dado nos últimos 30 dias. É o
  custo de operar sem vantagem nenhuma.
- **Laboratório do robô:** as 6 regras do robô, com stops de 5, 8 e 12, nos últimos ~70 dias. Uma
  regra só vira "candidata" com evidência forte: t ≥ 3, fator de lucro ≥ 1,10, lucro também com
  spread maior e acima das entradas sorteadas. Candidata não é aprovada: é a próxima a testar na
  demo.
- **Relatório do robô:** o resultado do `OURO_Scalper8` no Testador e na demo, lido do arquivo que o
  próprio robô grava.

### O robô OURO_Scalper8

- **Só funciona no Testador de Estratégia e em conta demo.** Em conta real ou de torneio, ele mostra
  um alerta e não abre nada. Enquanto o MetaTrader ainda não identificou a conta, ele espera, também
  sem abrir nada. Não existe parâmetro que libere conta real.
- Uma posição por vez, lote fixo (padrão: o lote mínimo), stop e alvo enviados junto com a ordem.
  Sem martingale, sem grade, sem aumentar o lote depois de perda.
- Limites por dia: 10 operações e 3 operações no prejuízo (ajustáveis), além de uma perda máxima
  opcional.
- Não entra com spread acima de 0,60, nos primeiros 15 minutos da sessão nem nos 30 minutos antes
  da pausa. Fecha a posição 5 minutos antes da pausa e depois de 60 minutos.
- Regra padrão: **rompimento contrariado**, com alvo de US$ 8 e stop de US$ 12. Foi a que mais se
  destacou nos últimos meses, mas não passou no critério (veja o estudo). As outras 5 regras estão
  na aba **Entradas** do robô.
- As contas da regra são as mesmas do laboratório do painel: um teste compila a lógica do robô e
  confere, candle a candle, que ele decide igual ao painel.

**Testar no Testador de Estratégia (comece por aqui).** No MetaTrader 5:

1. **Exibir → Testador de Estratégia** (Ctrl+R).
2. Expert **OURO_Scalper8**, símbolo **GOLD**, período **M1**, modelagem **Todos os ticks
   baseados em ticks reais**.
3. Escolha as datas (por exemplo, os últimos 3 meses) e clique em **Iniciar**.

O relatório vai para a aba Scalp sozinho. Antes de olhar o resultado, decida o que conta como
"bom": testar combinações até uma dar lucro engana, porque alguma sempre dá, por acaso.

**Testar na conta demo (depois do Testador).**

1. Entre numa conta **demo do MetaTrader 5**. A conta ActivTrader (o aplicativo da ActivTrades) é
   outro sistema e não aceita robôs.
2. Arraste o `OURO_Scalper8` (Navegador → Experts) para um gráfico do ouro.
3. Marque **Permitir Algo Trading** e ligue o botão **Algo Trading**.
4. Deixe o computador ligado, com o MetaTrader 5 aberto: o robô só trabalha assim. Se o MetaTrader
   reiniciar, o robô espera a conta conectar e continua sozinho.

A aba Scalp só dá veredito com **pelo menos 200 operações**: resultado médio positivo e t ≥ 2. A
regra padrão faz cerca de 50 por mês, então são uns 4 meses. Como a conta demo da ActivTrades vence
em 30 dias, o painel **soma as contas demo**: quando uma vencer, abra outra, entre nela e confira se
o botão **Algo Trading** continua ligado. Só entram na mesma soma as operações feitas com os mesmos
ajustes; mudar a regra, o alvo, o stop, o lote ou um limite começa outra contagem.

O relatório da demo sai do histórico da conta. Por isso entram também as operações que a corretora
encerrou com o computador desligado e as que você fechou à mão. Para julgar a regra, deixe o robô
trabalhar sozinho.

Mesmo que passe, o robô continua travado fora da demo; usar dinheiro real seria outra decisão, sua.

**Você também opera à mão no MetaTrader 5 deste computador?** Cada MetaTrader 5 fica conectado a uma
conta por vez. Para deixar o robô na demo sem parar de operar na sua conta, instale um segundo
MetaTrader 5 em outra pasta, só para a demo. O instalador do Gold TFM cuida apenas do primeiro que
encontrar; no segundo, copie o robô à mão (passo a passo no fim do `LEIA-ME-MT5.txt`). Se o painel
passar a ler o MetaTrader errado, indique o certo em `mt5_path`, no `config.json`.

**Scalps de US$ 8 feitos à mão.** Para que as suas ordens manuais já saiam com alvo de US$ 8, use o
`OURO_StopAlvo` com **Alvo (TP): distância = 8** (dois cliques no nome do robô no gráfico →
Entradas). O stop fica no valor que você escolher (padrão 15). No padrão, o `OURO_StopAlvo` não mexe
nas posições do `OURO_Scalper8`: ele só cuida das ordens abertas à mão.

## O que aparece na tela

**Topo.** Preço (o de venda — bid — da corretora, o mesmo do gráfico dela), preço de compra
(ask), variação do dia, ATR, máxima e mínima do pregão anterior, spread, máxima e mínima de
hoje, e os indicadores de conexão: corretora e símbolo, estado do mercado (ao vivo, fechado,
sem preços), notícias e modelo. O horário mostra o relógio do computador e o da corretora.

**Visual.** O painel segue o mesmo padrão dos gráficos do MetaTrader 5: fundo branco e
uniforme, sem grade, candles azuis nas altas e pretos nas baixas (pavio e borda da mesma cor do
candle) e eixos e preços em quase preto. Nos textos, azul quer dizer alta, compra ou positivo;
vermelho-escuro, baixa, venda ou negativo (os candles de baixa continuam pretos); âmbar, atenção.

**Gráfico.** Candles do ouro em M1, M5, M15, H1, H4 ou D1, atualizados a cada tick. O botão
**Camadas** liga e desliga cada desenho, e **Modo simples** esconde o que é secundário:

| Desenho | Cor | O que mostra |
|---|---|---|
| Possível compra / possível venda | azul / vermelho | região de entrada do cenário, com a linha do stop (SL) e a do alvo (TP) |
| Armadilha de alta (bull trap) | magenta | rompeu um topo, atraiu compradores e voltou: caixa na região da entrada precipitada, ponto no extremo (reversão), linha de confirmação e seta para o alvo provável |
| Armadilha de baixa (bear trap) | azul-petróleo | o mesmo, abaixo de um fundo |
| Em formação × confirmada × invalidada | contorno tracejado × cheio × cinza | o estado de cada armadilha |
| Regiões de liquidez | dourado-escuro tracejado | topos e fundos ainda não varridos, topos/fundos iguais, máxima e mínima do pregão anterior (PDH/PDL), da semana anterior (PWH/PWL) e da sessão asiática |
| BOS / CHOCH | cinza-escuro pontilhado (CHOCH em preto) | continuação e mudança de estrutura, por fechamento |
| Order blocks e FVG | azul (demanda) / vermelho (oferta) | zonas ainda não invalidadas (camada desligada por padrão) |
| Notícia de alto impacto | roxo | linha no horário de publicação |
| Indicador dos EUA / incerteza | âmbar / hachurado cinza | horário do indicador e a janela em que os cenários ficam bloqueados |
| Volume | barras cinza-claro no rodapé | ticks da corretora (MetaTrader 5) ou contratos do futuro (referência externa) |
| Médias | laranja, verde e magenta | EMA 20, 50 e 200, com a mesma fórmula do MetaTrader 5 |
| Divergência de RSI | vermelho (de baixa) / azul (de alta) | liga os dois topos (ou fundos) em que o RSI não acompanhou o preço |
| Ask | pontilhado vermelho | preço de compra da corretora (o candle mostra o de venda) |
| TimesFM | cinza-grafite | mediana prevista e faixas de 80% e 40%; o plano do modelo é uma camada opcional |

**Aba Cenário.** O painel de oportunidades: postura (aguardar, comprador, vendedor ou suspensa),
tendência predominante, direção provável, estrutura em cada tempo gráfico (o **período
principal** vem sublinhado e o usado na confirmação, pontilhado), volatilidade, grau de
confiança e, quando houver, a **divergência entre o macro e o gráfico**; os três cenários; os
indicadores (EMA 20/50/200, RSI 14, ATR 14 e divergências); o cruzamento das três dimensões; a
lista de liquidez, suportes e resistências; e os próximos indicadores dos EUA.

Papel de cada período: **M1** curtíssimo prazo, **M5** movimentos rápidos e armadilhas, **M15**
confirmação, **H1** tendência predominante, **H4** contexto geral. O período escolhido no
painel é o principal da análise; a confirmação vem do período seguinte (M5 → M15, M15 → H1…).

**Aba Notícias.** O estado do monitor (última verificação, próxima, fontes que responderam),
dólar (DXY), juro de 10 anos e ouro em 30 minutos, o saldo das notícias e a lista, cada item com
manchete e link, veículo, horário de publicação, relevância (alta, média, baixa), impacto para
o ouro (positivo, negativo, incerto), tipo (fato, dado, declaração, expectativa, prévia, não
confirmado, análise), justificativa econômica, possível consequência para o XAU/USD, a reação
do preço desde a publicação e a **relação com o gráfico** (coerente, divergente ou sem
confirmação do preço). "Histórico 7 dias" mostra o que o programa guardou.

**Aba Alertas.** O histórico de alertas (guardado em disco), o botão para ativar as
notificações do navegador e o som.

**Aba Risco.** O plano do TimesFM, o tamanho da posição pelo risco e o histórico (backtest)
desse plano.

**Aba Scalp.** Quanto o ouro está andando agora, o spread e quanto ele come do alvo de US$ 8, os
minutos que o ouro leva para andar US$ 8 em cada hora do dia (no seu horário), o que entradas
sorteadas dariam, o laboratório das regras do robô e o relatório do robô `OURO_Scalper8` (veja
"Scalps de US$ 8").

**Aba MT5.** Estado da conexão, terminal, corretora, tipo de conta, símbolo e especificação,
cotação, spread, relógio do servidor, conferência com a referência externa, o papel de cada
período, o botão para copiar os arquivos ao MetaTrader 5, o endereço do painel no celular e o diagnóstico.

## Como os cenários são montados

Os dois cenários direcionais só existem quando o **preço** dá um motivo. Em ordem de preferência:

1. **Armadilha confirmada** a favor (liquidez capturada + retorno + fechamento de confirmação):
   entrada na faixa entre o nível capturado e o nível de confirmação, stop além do extremo da
   varredura, alvo na liquidez oposta mais próxima.
2. **Armadilha em formação:** o cenário fica "aguardando gatilho" e diz qual fechamento confirma.
3. **Recuo até order block ou FVG a favor da estrutura:** aguarda a reação na zona.
4. Sem nada disso: "sem gatilho", com o nível de liquidez a observar.

O **alvo** é a próxima região de liquidez; se ela estiver a mais de 3 vezes o risco, o painel
propõe parcial em 3R e informa onde a liquidez está. Se o preço já se afastou mais de 0,6 ATR da
confirmação, o cenário pede para **esperar o reteste** em vez de perseguir.

**Grau de confiança** é a contagem, de 0 a 10, das confirmações a favor: estrutura do período,
tempo gráfico maior, preço em desconto (compra) ou premium (venda), armadilha confirmada,
evidência forte na varredura (volume ou rejeição), order block ou FVG junto da entrada, R:R de
pelo menos 1,5, notícias e macro, pavio de rejeição e posição em relação à média de 50 barras.
**Não é probabilidade de acerto.**

Um lado só **prevalece** se tiver gatilho confirmado em barra fechada, pelo menos 5
confirmações, 2 a mais que o lado oposto, R:R de 1,5 ou mais e nenhum fator crítico contra
(estrutura e tempo maior contrários, alvo perto demais, spread acima de 15% do risco, notícia de
alto impacto recente no sentido contrário). Em qualquer outro caso prevalece o **neutro**.

**Bloqueios** (valem para os dois lados): indicador de alto impacto dos EUA de 30 minutos antes
até 10 minutos depois, notícia de alto impacto confirmada nos últimos 15 minutos, mercado
fechado e preço com mais de 3 minutos de atraso.

**As notícias nunca criam uma entrada.** Elas somam ou tiram uma confirmação de um gatilho que o
preço já deu, e podem bloquear ou marcar como crítico um cenário.

**Divergência entre o macro e o gráfico.** Quando as notícias apontam para um lado e o gráfico
mostra um sinal forte para o outro — por exemplo, notícia favorável ao ouro, mas o preço
capturou a liquidez acima de uma resistência, rejeitou e confirmou uma bull trap —, o painel
mostra a divergência no topo da aba Cenário, coloca-a entre os motivos para aguardar e emite um
alerta. Cada notícia recente também traz a sua relação com o gráfico.

**Dados parados bloqueiam tudo.** Sem conexão com o MetaTrader 5, sem servidor ou sem tick há
mais de 90 segundos com o mercado aberto, os cenários ficam suspensos e o gráfico aparece
esmaecido com o horário do último preço: nada antigo é mostrado como atual.

## Como as armadilhas são detectadas

- **Nível de liquidez:** topo ou fundo relevante (5 barras de cada lado), topos ou fundos iguais
  (dentro de 0,1 ATR), PDH/PDL, PWH/PWL e extremos da sessão asiática. Um topo só passa a existir
  5 barras depois: nada usa informação do futuro.
- **Varredura de liquidez (stop hunt):** só o pavio passa do nível e a barra fecha de volta.
- **Falso rompimento (fakeout):** a barra fecha além do nível e, em até 4 barras, o preço fecha
  de volta. Acima de um topo é uma **bull trap**; abaixo de um fundo, uma **bear trap**.
- **Em formação:** o preço voltou para dentro. **Confirmada:** fechou além do extremo interno da
  barra da varredura, em até 8 barras. **Invalidada:** fechou além do extremo da varredura.
- **Para não chamar volatilidade comum de manipulação:** o nível precisa ser ultrapassado em
  pelo menos 0,03 ATR; se o preço avançar mais de 1,5 ATR ou ficar além do nível por mais de 4
  barras, é rompimento de verdade e não armadilha; e cada caso recebe uma **pontuação de
  evidência de 0 a 100** (qualidade do nível, rejeição no pavio, profundidade, rapidez do retorno
  e volume relativo), com mínimo de 45 para aparecer. A pontuação e as evidências ficam visíveis.
- **Volume relativo:** o volume da barra dividido pelo normal para aquele horário do dia.
- **Máxima e mínima do dia e da semana anteriores:** em M1, M5 e M15 saem das barras de 1 hora,
  porque a janela desses períodos não contém o dia nem a semana anterior inteiros.

## Monitor de notícias (a cada 5 minutos)

Roda dentro do programa, numa rotina própria, **independente do gráfico e de a página estar
aberta**. A cada 5 minutos ele:

1. consulta as fontes: feeds oficiais do **Federal Reserve** (comunicados e discursos),
   **investingLive** (ex-ForexLive), **Investing.com**, **Yahoo Finance** e seis buscas do
   **Google Notícias** (ouro, Fed, dados dos EUA, dólar e juros, risco e geopolítica, bancos
   centrais e ETFs), que informam o veículo original de cada manchete;
2. descarta o que não tem data válida, tem data no futuro, tem mais de 36 horas, vem de veículo
   fora da lista de confiança (agências, grande imprensa financeira e órgãos oficiais; a lista
   está em `news.py`) ou não tem relação direta com o ouro (resultados de mineradoras, preço do
   ouro em joalherias, criptomoedas, análise de outros ativos);
3. agrupa a mesma notícia publicada por vários veículos e mostra o horário da **primeira
   publicação** — matéria antiga republicada não aparece como nova; três ou mais veículos
   confiáveis com a mesma notícia aumentam a relevância;
4. classifica cada manchete por regras: assunto, **relevância**, **impacto** e **tipo**. Prévias,
   rumores ("sources say", "reportedly", "considering"), expectativas e análises saem marcados
   como **não confirmados** e pesam pouco ou nada; perguntas não contam como afirmação;
5. mede a **reação do preço** desde a publicação (em múltiplos do movimento normal para o tempo
   decorrido) e destaca a notícia de alto impacto que o preço ainda não refletiu;
6. acompanha **DXY** e **juro de 10 anos dos EUA** em barras de 5 minutos e marca mudança brusca
   (mais de 3 desvios do normal dos últimos dias);
7. atualiza o saldo das notícias — cada tema conta uma vez, por mais veículos que o repitam — e
   os cenários.

Limites que você precisa conhecer: a classificação lê **só a manchete, em inglês**, por
palavras-chave. Não é inteligência artificial e pode errar em títulos ambíguos ou irônicos;
confira o link antes de decidir. Dados oficiais (CPI, payroll) chegam pelas agências que os
noticiam em segundos, não direto do órgão. Se uma fonte falhar, a aba mostra qual.

## Alertas

Gerados pelo programa, uma única vez por evento, e só para o que acabou de acontecer:

- captura de liquidez seguida de reversão (armadilha confirmada) e armadilha em formação;
- falso rompimento e armadilha invalidada;
- mudança de estrutura (CHOCH) e rompimento (BOS, informativo);
- notícia de alto impacto confirmada e indicador dos EUA nos próximos 15 minutos;
- mudança brusca no dólar (DXY) ou no juro de 10 anos;
- volatilidade atípica no ouro (barra com 2,5 vezes a amplitude média);
- confluência entre notícia relevante e sinal técnico na mesma direção;
- divergência entre as notícias e o gráfico;
- **perda de conexão com o MetaTrader 5**, terminal sem servidor, preços parados e o retorno.

Os alertas técnicos usam **barras fechadas** de M5, M15 e H1 (com o MetaTrader 5), verificadas a
cada 15 segundos, qualquer que seja o gráfico aberto. O histórico fica guardado e reaparece ao
reabrir o programa. Aparecem na aba Alertas, num aviso no canto da tela,
com som, e como notificação do navegador (clique em **Ativar notificações**).

## Histórico das marcações da IA e avaliação de desempenho

Botão **Histórico da IA**, no canto direito da barra do painel (ou o endereço
`http://127.0.0.1:8765/historico`). O objetivo é medir, com os preços reais da corretora, a
qualidade do que a IA marca no gráfico, e não confiar no que ela diz de si mesma.

### O que é registrado, e quando

Enquanto o painel está aberto, com o **MetaTrader 5 conectado** e o mercado funcionando, a cada
barra que fecha em **M1, M5, M15, H1 e H4** o programa procura marcações novas e grava cada uma
**no momento em que surge**:

| Tipo | Direção esperada | Confirmação | Invalidação | Alvo |
|---|---|---|---|---|
| Armadilha de liquidez (em formação ou confirmada) | bear trap: alta; bull trap: baixa | fechamento do próprio tempo gráfico além do nível de confirmação, em até 8 barras | fechamento além do extremo da armadilha | liquidez oposta mais próxima (ou projeção do percurso), por toque, depois da confirmação |
| Cenário de entrada (comprador ou vendedor) | alta ou baixa | o preço tocar a região de entrada (gatilho) | stop técnico, por toque | alvo do cenário, por toque |
| BOS e CHOCH | a do rompimento | fechamento de 1 min a 1 ATR a favor | fechamento de 1 min de volta além do nível rompido (no máximo 1,5 ATR) | 1 ATR a favor |
| Divergência de RSI | a da divergência | fechamento de 1 min a 1 ATR a favor | fechamento além do extremo da divergência (no máximo 1,5 ATR) | 1 ATR a favor |
| Notícia de alto impacto (fato confirmado, positiva ou negativa para o ouro) | a do impacto | fechamento de 1 min a 1 ATR de M15 a favor | 1 ATR de M15 contra | 1 ATR de M15 a favor |

Cada registro guarda: data e hora exatas, preço de compra e de venda da corretora, ativo e tempo
gráfico, tipo de padrão, a interpretação da IA, as justificativas técnicas, a direção esperada, o
grau de confiança (quantas das 10 confirmações do cenário do mesmo lado estavam a favor naquele
momento; nas armadilhas, também a evidência de 0 a 100), as condições de confirmação e de
invalidação, o alvo, o prazo de avaliação, o contexto (sessão, volatilidade em relação ao normal
recente, tendência do tempo maior a favor ou contra, notícias de alto impacto da última hora,
próximo indicador dos EUA) e um **retrato do gráfico**: as 80 barras de antes e o desenho da
marcação.

Regras para o registro não enganar:

- só entram marcações feitas com preços do **MetaTrader 5**, em **barras fechadas**;
- só entra o que surgiu nas **duas últimas barras**: depois de uma queda de conexão, o que
  apareceu no intervalo não é gravado como se tivesse sido visto agora;
- ao abrir o painel, o que já estava no gráfico é anotado, mas **não** entra: nada é reconstruído do
  passado;
- **um cenário por lado e tempo gráfico de cada vez**: enquanto um cenário comprador de M5 ainda não
  tem resultado, outro comprador de M5 não entra (sem isso, cada barra geraria um cenário quase igual
  e ele dominaria as estatísticas).

### Como cada marcação é avaliada

A avaliação usa **somente as barras do MetaTrader 5** (de 1 minuto; de 5 minutos quando o prazo
passa de 24 horas ou quando o histórico de 1 minuto já não cobre a marcação). A previsão nunca é
usada como prova dela mesma. O prazo conta **minutos de pregão**: M1, 60 min; M5, 4 h; M15, 8 h;
H1, 24 h; H4, 3 dias; notícias, 2 h.

A avaliação tem duas etapas:

1. **Resultado.** É decidido uma única vez, pelos critérios gravados com a marcação: alvo,
   invalidação, expiração ou fim do prazo. Depois de decidido, **não muda mais**, nem que o preço
   faça outra coisa em seguida.
2. **Acompanhamento.** Continua até o fim do prazo, mesmo com o resultado já decidido: o
   deslocamento em 5, 15, 30 e 60 minutos (e em 4 h e 24 h quando o prazo chega lá) e o
   comportamento do preço no prazo. Uma marcação que bateu o alvo em 5 minutos também mostra onde o
   preço estava em 15, 30 e 60 minutos, e se seguiu na direção esperada (continuidade) ou voltou
   (reversão).

Também ficam gravados o tempo até a confirmação e até o resultado, se o alvo foi atingido, se houve
invalidação e o **maior movimento a favor e contra até o resultado** (zero quando o preço nunca foi
para aquele lado).

| Resultado | Quando |
|---|---|
| **ACERTO** | atingiu o alvo antes da invalidação, pelos critérios gravados (no BOS, CHOCH, divergência e notícia, por **fechamento**: um pavio que passa do alvo não conta) |
| **PARCIAL** | prazo encerrado sem alvo e sem invalidação, mas andou ao menos **metade do caminho** até o alvo, por fechamento |
| **ERRO** | invalidada (ou stop atingido) antes do alvo, ou terminou o prazo contra o esperado por ao menos metade da distância |
| **NÃO CONFIRMADO** | o prazo acabou sem o gatilho, sem a confirmação (a armadilha tem 8 barras para confirmar) ou com movimento pequeno demais para julgar |
| **INCONCLUSIVO** | o desfecho veio até 30 min depois de um indicador dos EUA de alto impacto (marcações técnicas), o stop e o alvo caíram na mesma barra de 1 min, ou faltaram dados do MetaTrader 5 |

Enquanto não há resultado, a marcação aparece como **EM ANDAMENTO** e não entra nas porcentagens.
Os números não descontam spread nem custos e usam o preço de venda (bid), o mesmo dos candles.

### O registro não pode ser reescrito

Tudo fica na pasta `historico_ia`, dentro da pasta do Gold TFM: `registros.jsonl` (uma linha por
marcação, gravada uma única vez) e `avaliacoes.jsonl` (primeira avaliação, resultado decidido e
encerramento do acompanhamento). Cada linha leva
o código (hash SHA-256) da anterior. O programa não tem nenhuma função que altere um registro. Se
alguém editar ou apagar uma linha fora do programa, o topo da página do histórico avisa e o
registro aparece como **ALTERADO** (também na planilha). O resultado, depois de decidido, não é
reescrito: as avaliações seguintes só acrescentam o acompanhamento até o fim do prazo. Para guardar
o histórico, copie essa pasta; para recomeçar do zero, apague-a com o painel fechado.

### A página do histórico

- **Resumo:** total de marcações, acertos, parciais, erros, percentual de acerto (acertos ÷
  avaliadas, com intervalo de confiança de 95%), percentual de não confirmadas (entre as que já têm
  resultado), inconclusivas, tempo médio até a confirmação e até o resultado, e o maior movimento
  médio a favor e contra até o resultado (em ATR).
- **Gráficos de desempenho:** por tipo de padrão, tempo gráfico, comprador × vendedor, notícias
  (análises de notícias, técnicas perto de notícias e técnicas sem notícias), grau de confiança,
  sessão, volatilidade, tempo maior a favor ou contra, versão dos critérios, e evolução semanal.
  Grupos com menos de 20 avaliações aparecem como "amostra pequena".
- **O que o histórico sugere:** compara cada grupo com o restante e só aponta uma diferença quando
  os intervalos de confiança de 95% não se sobrepõem (mínimo de 20 avaliações de cada lado); avisa
  também quando o grau de confiança não está separando acertos de erros. São **sugestões**: nenhum
  critério muda sozinho.
- **Registros:** tabela com filtros por data e período, tipo, tempo gráfico, direção, resultado,
  grau de confiança, sessão, volatilidade, tempo maior, notícias e texto. Clicar numa linha abre a
  **comparação**: o gráfico como a IA viu (barras em tom claro) e o que veio depois (azul e preto),
  com alvo, invalidação, confirmação e os pontos de gatilho, alvo e invalidação; ao lado, o registro
  original com a justificativa, o resultado observado, os deslocamentos em cada janela e a linha do
  tempo da avaliação.
- **Exportar planilha (CSV):** os registros filtrados, em ponto e vírgula, com vírgula decimal e
  acentos corretos, para abrir direto no Excel em português ou em qualquer programa de estatística.

### Mudança de critério

Os critérios têm versão (`CRITERIA_VERSION` em `historico.py`) e um histórico de mudanças
(`CRITERIA_LOG`, mostrado no fim da página). Cada registro guarda a versão dos critérios e a
assinatura dos parâmetros de detecção em uso. Toda mudança ganha uma versão nova, e o quadro **Por
versão dos critérios** compara o desempenho antes e depois.

Para desligar o registro: `"history_enabled": false` no `config.json`.

## O que roda em segundo plano — e o que não roda

- **Duas rotinas independentes:** a de **mercado** (a cada 2 segundos: conexão com o
  MetaTrader 5, alertas técnicos e o histórico das marcações) e a de **notícias** (a cada 5 minutos). Uma não
  espera pela outra.
- **Funciona:** enquanto o programa Gold TFM e o MetaTrader 5 estiverem abertos, as duas rotinas
  rodam **mesmo com a página fechada ou com outra aba em uso**. Ao reabrir a página, o que
  aconteceu nesse meio-tempo está na lista.
- **Não funciona:** com o programa fechado ou o computador desligado ou suspenso, não há
  monitoramento. As notificações do navegador só aparecem enquanto a página estiver aberta em
  alguma aba.
- **Para monitorar o dia todo:** deixe o programa abrir junto com o Windows (tecle `Win + R`,
  digite `shell:startup` e copie para a pasta que abrir o atalho **Gold TFM** da Área de
  Trabalho) e desative a suspensão automática do computador.
- **No celular:** o painel abre pelo Tailscale (veja "Abrir no celular") enquanto o computador
  estiver ligado com o programa aberto; os avisos aparecem dentro da página. **Avisos com o
  computador desligado** exigiriam um servidor ligado 24 horas e um canal de envio (por exemplo,
  um bot do Telegram): isso **não está incluído**.

## Como o plano do modelo é calculado

Este é o plano da aba **Modelo e risco**, baseado só na previsão do TimesFM.

1. O TimesFM recebe os últimos 1.024 fechamentos e devolve, para cada barra futura, os quantis
   de 10% a 90%.
2. **Direção:** para onde a mediana aponta no fim do horizonte. Se o movimento previsto for menor
   que `Filtro × ATR`, o painel mostra "sem viés" e desenha o plano esmaecido. Você também pode
   escolher **Compra** ou **Venda** para avaliar uma ideia sua com as mesmas contas.
3. **Entrada:** agora, a mercado. **Stop:** `Stop × ATR(14)` do período. **Alvo:** `Alvo ×` o
   risco. **Saída por tempo:** fim do horizonte, se nada for tocado antes.
4. **Acerto para empatar:** `(1 + custo) ÷ (1 + alvo)`, com o custo do spread em múltiplos do
   risco. É a taxa de acerto abaixo da qual o plano perde dinheiro.

### Como o histórico é simulado

- Uma janela por intervalo de `horizonte` barras, sem sobreposição, ancorada no relógio (as
  mesmas janelas de um dia para o outro). Em cada uma, o modelo só vê os dados até aquele ponto.
- Entrada no fechamento da barra; o spread é descontado de cada operação.
- Barra que abre além do stop ou do alvo: saída no preço de abertura.
- Barra que toca stop **e** alvo: a ordem real é desconhecida, então entra o valor esperado
  (chance de cada um proporcional à distância a partir da abertura). Um teste automático confere
  que, em mercado simulado sem tendência, esse simulador dá o mesmo resultado da simulação passo
  a passo.
- O resultado médio vem com intervalo de confiança de 95%, calculado de forma que operações
  da mesma semana (que costumam ganhar ou perder juntas) não o deixem estreito demais. Se o
  intervalo inclui o zero, o painel diz que não há evidência de vantagem.

## O que o histórico mostrou

Antes de confiar no painel, as previsões foram refeitas barra a barra sobre todo o histórico
disponível (em cada ponto o modelo só vê os dados até ali), num total de 22 mil previsões.

| Período | Histórico | Previsões | Direção certa na barra seguinte | Plano padrão: resultado médio por operação | Custo do spread |
|---|---|---|---|---|---|
| 15 min | 2 meses | 4.054 | 50,8% | −0,05R (de −0,14 a +0,05) | ~5% do risco |
| 1 hora | 2 anos e 4 meses | 13.212 | 50,1% | −0,01R (de −0,08 a +0,05) | ~3% do risco |
| 4 horas | 2 anos e 4 meses | 3.091 | 50,9% | 0,00R (de −0,12 a +0,12) | ~1% do risco |
| Diário | 10 anos | 2.001 | 48,4% | −0,15R (de −0,30 a −0,01) | ~1% do risco |

Plano padrão: direção do modelo com filtro de 0,25× ATR, stop de 1 ATR, alvo de 1,5× o risco,
horizonte de 24 barras, spread de US$ 0,35. Entre parênteses, o intervalo de confiança de 95%.
R é o valor arriscado em cada operação.

O que dá para concluir:

- **A direção prevista pelo modelo não tem vantagem.** No intraday ela acerta metade das vezes,
  igual a cara ou coroa, em todos os horizontes testados e também só no período posterior ao
  lançamento do modelo. No diário foi pior que o acaso: o modelo tende a prever volta para
  preços mais baixos, e o ouro subiu durante a década.
- **O plano não ganha nem perde além do custo.** Sem vantagem na direção, o resultado esperado
  é o spread com sinal negativo. Por isso o painel chama a direção do modelo de "viés", não de
  ordem, e mostra o acerto necessário para empatar.
- **Stop curto e período curto custam caro.** Com stop de 0,5 ATR em 1 hora o resultado foi
  −0,07R por operação, de forma consistente. Em 15 min o spread consome cerca de 5% do risco a
  cada operação; em 4 horas, cerca de 1%.
- **As faixas são confiáveis para dimensionar.** O preço ficou dentro da faixa de 80% em 80% a
  83% das vezes (4 barras à frente), em todos os períodos. Elas não superam uma faixa simples
  baseada na volatilidade recente, mas servem para escolher stop e alvo realistas.
- **A regra da primeira versão do painel dava prejuízo.** Ela escolhia o melhor par de entrada e
  saída ao longo da mediana: previa ganho médio de US$ 10,57 por operação e entregou US$ 1,11,
  perdendo 0,10R por operação depois do spread em 11,5 mil operações simuladas de 1 hora. O
  número mostrado como "probabilidade do modelo" variava no sentido contrário ao do acerto real.
  Foi substituída.

Também foram testados, sem resultado que se sustente: reversão e rompimento nas faixas, filtro de
tendência por média móvel de 200, apenas os sinais mais fortes, viés por horário do dia e
"Nova York segue Londres".

### Armadilhas de liquidez e confirmações

Estas medições usaram os períodos de 15 minutos, 1 hora, 4 horas e diário. **M1 e M5 não foram
medidos** (não havia histórico suficiente deles); neles o custo do spread pesa ainda mais.

As armadilhas foram detectadas barra a barra, sem olhar o futuro, e cada confirmação virou uma
operação simulada: entrada no fechamento da barra de confirmação, stop além do extremo da
varredura, alvo de 1,5 vez o risco, saída por tempo e spread de US$ 0,35.

| Período | Histórico | Armadilhas confirmadas | Resultado médio por operação | Mesma entrada na direção contrária |
|---|---|---|---|---|
| 15 min | 2 meses | 149 | −0,07R (de −0,23 a +0,10) | −0,02R |
| 1 hora | 2 anos e 4 meses | 536 | −0,02R (de −0,11 a +0,06) | +0,05R |
| 4 horas | 2 anos e 4 meses | 110 | +0,01R (de −0,16 a +0,17) | 0,00R |
| Diário | 10 anos | 60 | −0,03R (de −0,29 a +0,22) | +0,05R |

- **Armadilha confirmada, sozinha, não deu vantagem.** O resultado não se distingue de zero em
  nenhum período, nem do de operar na direção contrária. Cerca de metade das armadilhas em
  formação chega a confirmar; das confirmadas, 42% a 52% tocaram a liquidez oposta em até 40
  barras e 51% a 63% acabaram fechando além do extremo.
- **Evidência fraca foi pior, mas a diferença não é segura.** Em 1 hora, pontuação de 75 ou mais
  rendeu +0,07R (de −0,08 a +0,21) e abaixo de 60, −0,19R (de −0,41 a +0,02); em 15 min, +0,23R
  e −0,23R. Varreduras com volume abaixo do normal foram piores que as de volume alto nos três
  períodos intraday (1 hora: −0,10R contra +0,01R). Os intervalos se sobrepõem: é uma indicação,
  não uma prova. Por isso a evidência fraca aparece como ponto contra.
- **Mais confirmações técnicas não melhoraram o resultado.** Com o montador de cenários rodando
  no histórico de 1 hora (416 cenários com gatilho): de 0 a 2 confirmações, +0,05R; de 3 a 4,
  −0,05R; de 5 a 6, −0,10R; de 7 a 10, −0,09R. Os 50 casos em que o painel diria "prevalece"
  renderam +0,10R, com intervalo de −0,26 a +0,45: inconclusivo.
- **As notícias não puderam ser testadas:** não há histórico de manchetes com horário. O efeito
  delas nos cenários é uma hipótese razoável, não um resultado medido.

Na prática: o painel não diz quando comprar ou vender. Ele organiza a leitura do mercado, obriga
a esperar confirmação, mostra onde a operação fica errada (stop técnico e invalidação), avisa de
notícias e indicadores e ajuda a dimensionar o lote pelo risco. A decisão e o risco são seus.

## Limites que você precisa conhecer

- **Sem o MetaTrader 5 os preços são aproximados:** futuro do Yahoo menos o basis, mais o spot
  ao vivo de gold-api.com. O basis é medido com futuro e spot do mesmo instante e fica preciso
  depois de uns 10 minutos com o painel aberto (antes disso aparece com "≈"). Candles antigos
  podem ficar alguns dólares deslocados por causa da troca mensal do contrato futuro. Confirme
  sempre o preço na plataforma em que você opera.
- **Liquidez é inferida, não observada.** O painel não vê ordens nem posições de ninguém: as
  "regiões de liquidez" são os lugares onde stops costumam ficar (além de topos e fundos). Dizer
  que houve "captura de liquidez" é uma leitura do movimento do preço, não um fato comprovado.
- **Não existe volume consolidado do ouro spot** (é um mercado de balcão). O volume mostrado é o
  do contrato futuro GC (Yahoo) ou o número de ticks da corretora (MetaTrader 5). Serve como
  aproximação da atividade, não como volume financeiro real.
- **O que não foi testado no MetaTrader 5 de verdade:** esta versão foi desenvolvida num
  ambiente sem Windows e sem MetaTrader 5. A leitura do terminal foi testada com um **terminal
  simulado** que imita o pacote oficial (25 testes); a conexão com o seu terminal, os arquivos
  MQL5, os robôs de stop e alvo e de scalp, os instaladores e o acesso pelo celular (Tailscale)
  ainda precisam ser conferidos no seu computador — o `DIAGNOSTICO.bat` existe para isso.
- **Scalps de US$ 8:** o estudo usou candles de outros servidores MT5, não da ActivTrades, e
  candles de 1 minuto não mostram a ordem dos preços dentro do minuto. Quem decide é o Testador de
  Estratégia com os ticks reais da sua corretora, seguido da conta demo.
- **Volume no MetaTrader 5 é volume em ticks** (número de mudanças de preço), não volume
  financeiro: o ouro à vista não tem volume consolidado.
- **Referência externa (Yahoo):** os candles chegam com cerca de 10 minutos de atraso e os
  últimos minutos são estimados pelo spot. Só é usada se você a escolher.
- **M1 e M5 são ruidosos:** quanto menor o período, mais armadilhas aparentes e maior o peso do
  spread no resultado. O painel avisa quando o spread passa de 15% do risco.
- **Notícias:** classificação por regras sobre a manchete em inglês (ver acima); o painel não lê
  o texto da matéria.
- O calendário de pregão ignora feriados.
- O histórico cobre o período disponível na fonte (de 2 meses no período de 15 min a 10 anos no
  diário) e algumas centenas de janelas ainda são uma amostra pequena: o intervalo de confiança
  mostra o quanto.
- Ferramenta educacional. Não é recomendação de investimento.

## Arquivos

| Arquivo | Função |
|---|---|
| `INSTALAR.bat`, `instalar.ps1` | instalador para Windows (cria os atalhos Gold TFM, Configurar MetaTrader 5 e Gold TFM no celular) |
| `CELULAR_LIGAR.bat`, `CELULAR_DESLIGAR.bat`, `celular.ps1` | ligam e desligam o acesso ao painel pelo celular (Tailscale) |
| `CHANGELOG.md`, `VERSION` | o que mudou em cada versão e o número da versão |
| `run.bat`, `run.sh` | abrem a plataforma (Windows / macOS e Linux) |
| `app.py` | servidor, dados, modelo, plano, backtest, agenda e a rotina em segundo plano |
| `structure.py` | estrutura de mercado: topos e fundos, BOS/CHOCH, liquidez, armadilhas, order blocks, FVG |
| `scenario.py` | os três cenários, o cruzamento das dimensões e o motor de alertas |
| `historico.py` | histórico das marcações da IA: registro imutável, avaliação com o MetaTrader 5, estatísticas, sugestões e planilha |
| `static/historico.html`, `historico.js`, `historico.css` | a página do histórico |
| `news.py` | monitor de notícias e de macro (fontes, classificação, reação do preço) |
| `marketcal.py` | calendário de pregão do ouro |
| `mt5feed.py` | leitura do MetaTrader 5: candles, cotação, ticks e saúde da conexão (somente leitura) |
| `scalp.py`, `ESTUDO_SCALP_8.md` | aba Scalp: velocidade do ouro, entradas sorteadas, laboratório das regras do robô e leitura do relatório dele; o estudo completo dos scalps de US$ 8 |
| `mt5bridge.py` | instala os arquivos MQL5 dos gráficos (OURO_Configurar e OURO_Medias) na pasta do MetaTrader 5 |
| `mt5/` | `OURO_Configurar.mq5` e `OURO_Medias.mq5`; `CONFIGURAR_GRAFICOS.bat` e `configurar_graficos.ps1` (só os gráficos, sem o painel) e o `LEIA-ME.txt` desse pacote; `OURO_StopAlvo.mq5` (stop e alvo automáticos), `OURO_Scalper8.mq5` (scalp de US$ 8, só testador e demo), `OURO_Remover_Marcacoes.mq5`, `INSTALAR_NO_MT5.bat`, `instalar_mt5.ps1` e `LEIA-ME-MT5.txt` |
| `configurar_mt5.py`, `CONFIGURAR_MT5.bat` | monta os gráficos no MetaTrader 5 com um duplo clique (sem marcações: elas ficam no painel) |
| `diagnostico.py`, `DIAGNOSTICO.bat` | relatório do ambiente e da conexão com o MetaTrader 5 |
| `indicators.py` | EMA 20/50/200, RSI 14, ATR 14 e divergências de RSI |
| `spotfeed.py` | referência externa de preço: validação do MT5 e basis da fonte Yahoo |
| `config.exemplo.json` | modelo de configuração opcional |
| `static/` | página, estilos, script e a biblioteca de gráficos |
| `tests/` | testes: `test_logic.py` (plano, simulador, janelas), `test_feed.py` (spot e basis), `test_mt5.py` (com um MT5 simulado), `test_structure.py` (estrutura e armadilhas), `test_news.py` (notícias, com amostras reais dos feeds em `tests/fixtures/`), `test_scenario.py` (cenários e alertas), `test_indicators.py`, `test_bridge.py` (instalador dos `.mq5` e diagnóstico), `test_configurar.py` e `test_configurar_graficos.py` (os dois configuradores, com um Windows simulado; o segundo usa `fake_windows.ps1` e precisa do PowerShell), `test_mq5_syntax.py` (sintaxe e tipos dos `.mq5`, com `mql5_shim.h`; o robô de stop e alvo, com `mql5_shim_negociacao.h`, que só tem a alteração de stop e alvo; o robô de scalp, com `mql5_shim_robo.h`, que só tem comprar e vender a mercado e fechar a própria posição), `test_scalp.py` (simulação das operações, laboratório, relatório do robô e o robô decidindo igual ao painel, candle a candle), `test_robo_simulado.py` (executa os dois robôs num MetaTrader 5 simulado, `mt5_simulado.h`: a trava de conta, os reinícios, as operações e o relatório), `test_instalar_mt5.py` (o `INSTALAR_NO_MT5` no PowerShell, num MetaTrader 5 simulado), `test_celular.py` (endereços aceitos, tela inicial e o script do Tailscale), `test_cores.py` (padrão de cores e contraste), `test_historico.py` e `test_historico_app.py` (histórico das marcações) e `test_safety.py` (nenhuma função de negociação; no robô de stop e alvo, só stop e alvo; no de scalp, a trava de testador e demo) |

Variáveis de ambiente: `PORT` (8765), `HOST` (127.0.0.1), `OPEN_BROWSER` (1), `TFM_CONTEXT` (1024),
`GOLD_TFM_RADAR` (`0` desliga o monitor de notícias e os alertas).

Licenças: TimesFM 2.5 (código e pesos) Apache-2.0; TradingView Lightweight Charts Apache-2.0.
