# Gold TFM · plataforma CANCIAN

Plataforma do ouro (XAUUSD) para Windows, com painel no navegador, que cruza três leituras do mercado:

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
confirmações, e **avisa por som e voz** quando algo novo e relevante acontece. Também traz as previsões do
**TimesFM 2.5** (Google Research), o cálculo do tamanho da posição e o histórico do plano do modelo.

**Os preços vêm do MetaTrader 5 da sua corretora** (ex.: ActivTrades), em somente leitura, e
nada os substitui: se o terminal fecha ou para de receber cotações, o painel avisa e suspende
a análise em vez de trocar de fonte. Tudo roda no seu computador: um pequeno servidor em
Python lê o terminal e entrega a página em `http://127.0.0.1:8765`. **Pelo celular ou tablet**, o
mesmo painel abre de qualquer lugar, só nos seus aparelhos, pelo Tailscale (veja "Abrir no celular
e no tablet"). A leitura da IA também aparece, limpa, **dentro dos gráficos do MetaTrader 5**, com
um botão que oculta tudo (veja "Organizar o MetaTrader 5"). O que mudou em cada versão está em
**`CHANGELOG.md`**.

**Começar em 3 passos:** instale (abaixo), abra o MetaTrader 5 logado e dê dois cliques no
atalho **Gold TFM**. Se algo não conectar, dê dois cliques em **`DIAGNOSTICO.bat`**.

> **Leia antes de usar com dinheiro.** O painel prioriza preservar capital: sem gatilho
> confirmado pelo preço ele manda aguardar, e notícia nenhuma vira sinal sozinha. Mesmo assim,
> nos testes com o histórico **nenhum destes sinais mostrou vantagem comprovada** depois do
> custo (os números estão em "O que o histórico mostrou"). Use-o para organizar a leitura do
> mercado e controlar o risco, não como previsão.

**Novo na 4.0: uma inteligência, várias interfaces.** Uma análise só (o CANCIAN Intelligence Core) alimenta o
programa, o Chrome, o celular e o MetaTrader 5. O **CANCIAN Voice Assistant** explica em português, com voz, o que
acabou de acontecer, e nunca diz a mesma coisa em dois lugares. O programa ganhou janela, ícone, instalador e
desinstalador próprios. Como tudo foi montado: **`ARQUITETURA.md`**.

**Gráfico limpo (desde a 3.0).** O painel e os gráficos do MetaTrader 5 mostram a mesma leitura, com as mesmas
cores e regras: nenhuma marcação cobre os candles, cada cor tem um significado só e há três modos (**Limpo**,
**Análise** e **Completo**). Um selo no alto diz se o sistema está mesmo funcionando, com base em 14 medições.

**Scalps de US$ 8 (desde a 2.0).** A aba **Scalp** mostra quanto o ouro está andando agora, quanto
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

O instalador (`instalar.ps1`, texto puro, pode ser lido antes) mostra 7 etapas:

- se já houver outra versão instalada, espera você fechá-la e guarda uma **cópia dela** (com o histórico e as
  configurações) em `Documentos\Gold TFM - versoes anteriores`; para voltar, basta o `INSTALAR.bat` dessa pasta;
- copia a plataforma para `C:\Users\<você>\GoldTFM`. **As suas configurações e os históricos ficam como estão**;
- instala o Python 3.12 do site oficial, só para o seu usuário, se você não tiver um Python 3.10–3.13;
- instala as bibliotecas (PyTorch e TimesFM) e o modelo (cerca de 900 MB);
- instala a voz em português (cerca de 130 MB). Se falhar, o programa usa a voz do Windows, e o
  `INSTALAR_VOZ.bat` tenta de novo quando você quiser;
- cria os atalhos na **Área de Trabalho** e no **Menu Iniciar** (pasta Gold TFM), com o ícone oficial, e registra o
  programa em **Aplicativos instalados** do Windows;
- abre o programa e oferece a configuração do MetaTrader 5 (veja "Organizar o MetaTrader 5"), que você pode deixar
  para depois.

Leva de 5 a 15 minutos na primeira vez, dependendo da internet; precisa de cerca de 3 GB livres. Pode ser rodado de
novo sem problema: reaproveita o que já estiver instalado e **não duplica atalhos**, nem se você tiver mudado o nome
deles.

**Para usar depois:** atalho **Gold TFM**. Abre a janela do programa, com o estado do sistema e o assistente de voz, e
o painel no navegador. Deixe a janela aberta (pode minimizar); fechá-la encerra o programa.

**Para fixar na barra de tarefas:** Menu Iniciar → pasta **Gold TFM** → botão direito em **Gold TFM** → **Mais → Fixar na
barra de tarefas**. Fixe por ali, e não pela janela aberta.

**Para desinstalar:** Configurações do Windows → **Aplicativos instalados** → **Gold TFM** (ou `DESINSTALAR.bat`, na pasta
do programa). Ele pergunta antes de cada coisa e remove os atalhos. Os seus históricos e configurações ficam, a não ser que
você peça para apagar. Ele também pode tirar o indicador e os robôs do MetaTrader 5; os seus gráficos e desenhos ficam.

**Rede corporativa:** a instalação precisa acessar python.org, pypi.org,
files.pythonhosted.org, download.pytorch.org e huggingface.co; o uso diário precisa de
query1.finance.yahoo.com, api.gold-api.com, nfs.faireconomy.media (agenda) e, para as notícias,
news.google.com, www.federalreserve.gov, www.forexlive.com, www.investing.com e
feeds.finance.yahoo.com. Se algum estiver bloqueado na instalação, o instalador mostra qual etapa
falhou; no uso, a aba Notícias mostra quais fontes não responderam. **A voz funciona sem internet.**

### macOS / Linux

Com Python 3.10–3.13 instalado: `./run.sh` dentro da pasta (instala na primeira vez e abre).
O MetaTrader 5 e o pacote de integração só existem para Windows: nesses sistemas o painel
funciona apenas com a referência externa (Yahoo), escolhida em **Ajustes → Fonte dos preços**.

### Manual

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # no Windows: .venv\Scripts\pip
.venv/bin/python app.py
```

## Abrir no celular e no tablet (de qualquer lugar)

O painel continua rodando no seu computador, com os preços do MetaTrader 5, e o celular ou tablet o
abre pela internet de forma privada, usando o **Tailscale** (gratuito): ele liga os seus aparelhos por
uma rede criptografada. **Só os aparelhos da sua conta Tailscale abrem o painel**; nada fica aberto
na internet, e o servidor continua escutando só no próprio computador.

1. Instale o **Tailscale** no computador (tailscale.com/download) e no celular ou tablet (Play Store ou
   App Store) e entre em todos com a **mesma conta** (Google, Microsoft ou Apple).
2. No computador, dê dois cliques no atalho **Gold TFM no celular** da Área de Trabalho (ou em
   `CELULAR_LIGAR.bat`, na pasta do Gold TFM). Na primeira vez, o Tailscale pode mostrar um link
   para ativar o recurso **Serve/HTTPS** da sua conta: abra, confirme e rode o atalho de novo.
3. O atalho mostra o endereço, algo como `https://meu-pc.tail1234.ts.net`. Ele também aparece na
   aba **Sistema** do painel, com um botão **Copiar** (mande para você mesmo pelo WhatsApp ou e-mail).
4. No celular ou tablet, com o app Tailscale ligado, abra o endereço no Chrome, toque nos três pontinhos
   e em **Adicionar à tela inicial** (ou **Instalar app**): o painel vira um ícone e abre em tela cheia.

Basta fazer uma vez: o acesso continua ligado depois de reiniciar o computador. Para desligar:
`CELULAR_DESLIGAR.bat`. O computador precisa estar **ligado**, com o **Gold TFM** e o
**MetaTrader 5** abertos (é dali que vêm os preços). Nas telas de toque, **tocar** numa marcação faz o
papel do mouse. Os alertas aparecem dentro da página. Para o celular ou tablet também **falar**, abra a aba **Alertas →
Ajustes → Quem fala primeiro** e escolha **Um celular ou tablet**; ele só fala com a página aberta e a tela acesa.
Se o computador for desligado ou a internet cair, a página avisa **Programa sem
resposta** e deixa de mostrar qualquer sinal como atual.

O servidor só aceita pedidos endereçados a este computador (`127.0.0.1`) ou ao endereço do Tailscale
(`.ts.net`), o que também protege o painel de sites maliciosos abertos no computador. Para usar
outro nome (por exemplo, o IP do computador na rede de casa, com `HOST=0.0.0.0`), acrescente-o em
`hosts_permitidos` no `config.json`.

## Avisos por som e voz: CANCIAN Voice Assistant

O assistente acompanha o ouro junto com o painel e só interrompe você quando há algo novo e relevante. Exemplo, com os
preços reais de 5 de outubro de 2026, às 5h:

> "Cancian. Possível oportunidade vendedora no ouro, gráfico de quinze minutos. Varredura da máxima da sessão asiática, com
> estrutura e tempo maior de baixa e região de oferta. Confirma com fechamento abaixo de quatro mil cento e cinquenta e
> oito. Invalida acima de quatro mil cento e sessenta e seis."

Cada aviso diz a situação, a direção, o que a fundamenta, o que confirmaria e o que invalidaria. A frase vem de regras,
não de texto livre: **o que não foi medido não é dito**.

### Os sinais

| Sinal | Som | Quando |
|---|---|---|
| **Atenção** | uma nota suave | uma estrutura começou a se formar, ou a estrutura mudou de lado |
| **Possível oportunidade** | duas notas subindo | vários critérios independentes convergem; ainda **não** é confirmação |
| **Confirmação técnica** | três notas subindo | o preço fechou além do nível e o conjunto inteiro de critérios foi atendido |
| **Risco** | duas notas graves descendo | cenário invalidado, volatilidade fora do normal, notícia ou indicador dos EUA próximo |
| **Risco crítico** | o risco, repetido | um cenário que já estava confirmado deixou de valer, ou a volatilidade ficou extrema |

| Prioridade | O que acontece |
|---|---|
| Baixa | fica só no registro; nunca interrompe |
| Média | formação com bons fundamentos (só o sinal), possível oportunidade, mudança de estrutura no M15: respeita o intervalo entre mensagens |
| Alta | confirmação, mudança de estrutura no H1, notícia de alto impacto: passa na frente das outras |
| Crítica | sai na hora e interrompe a mensagem que estiver no ar |

**Para não virar barulho:** nunca há duas vozes ao mesmo tempo; o mesmo movimento visto em vários períodos ou por várias
técnicas é um aviso só; um cenário só volta a ser dito quando muda de fase (confirmou, invalidou, chegou ao alvo ou
perdeu a validade); e há um intervalo mínimo entre mensagens (1 minuto; você escolhe). Em quatro meses de preços
reais (julho a outubro de 2026), isso deu cerca de **13 a 16 mensagens por dia de pregão**, somando os três períodos e
sem contar as de notícias.

### Modo Silencioso

O botão está na janela do programa, no alto do painel e na aba Alertas: 15 minutos, 1 hora, 4 horas ou até você
voltar. Ele para os sons e a voz; **a análise, o registro e a tela continuam iguais**. Depois de voltar, o assistente não
repete o que passou.

### Central de Alertas Inteligentes (aba Alertas)

| Parte | O que tem |
|---|---|
| **Assistente** | estado, o que está sendo analisado agora, última comunicação, último evento, quem fala, pausar, ligar e desligar a voz, **Ouvir agora** (a situação do ouro neste momento), testar, volume e velocidade |
| **Alertas** | cenários em acompanhamento e os avisos recentes; clicar mostra fundamentos, condições e o que foi feito com cada um |
| **Histórico** | todos os avisos, com filtros, resultado medido depois e planilha para baixar |
| **Mensagens** | o que foi dito, onde e quando; e, quando algo não foi dito, por quê |
| **Ajustes** | sons, voz, qual voz, explicação completa ou curta, intervalo mínimo, o que cada tipo de aviso faz (voz, só som ou só registrar), períodos falados e quais interfaces podem tocar |

### Quem fala

Uma interface por vez. No automático: a **janela do programa**; sem ela, o **Chrome**; sem ele, o **MetaTrader 5**.
As outras mostram o aviso, sem som. Você pode escolher outra ordem e ligar ou desligar sons, voz e avisos de cada
uma: por exemplo, calar o Chrome e manter o programa, ou silenciar só o MetaTrader 5 pelo botão **Silenciar** do
gráfico.

### No Chrome

- O Chrome só toca som depois de um clique seu: use **Ativar som neste navegador**, na aba Alertas.
- Minimizado ou em outra aba, a página continua recebendo e tocando os avisos enquanto o Chrome a mantiver aberta.
  Para ele não descarregar a página: **Configurações → Desempenho → Sempre manter estes sites ativos** → adicione
  `127.0.0.1`.
- **O programa fala mesmo com o Chrome fechado.** É o caminho mais confiável.
- Avisos na tela: o programa mostra um cartão discreto no canto do Windows. Sem o programa, valem as notificações
  do Chrome (botão **Ativar notificações**).

### As vozes

- **Faber** (padrão) e **Cadu**: vozes neurais brasileiras, no seu computador, sem internet. Para instalar ou
  reparar: `INSTALAR_VOZ.bat`. Ambas são masculinas.
- **Voz do Windows:** aparece na lista quando o seu Windows tem uma voz em português. Serve também de reserva
  automática. As vozes que você acrescenta em **Configurações → Fala** podem não aparecer aqui, porque o Windows as
  guarda em outro lugar.
- Sem nenhuma das duas, o Chrome usa a voz dele.

## Integração com o MetaTrader 5

O Gold TFM usa o pacote oficial `MetaTrader5` para Python. Com o terminal aberto e logado, ele:

- acha o terminal e confere se está conectado à corretora;
- acha o ouro sozinho (XAUUSD, GOLD ou com sufixo da corretora, sempre o cotado em dólar);
- lê os candles de **M1, M5, M15, H1, H4 e D1** direto da corretora (o H4 é o dela, alinhado
  ao relógio do servidor) e o preço de venda (bid) e de compra (ask) a cada segundo;
- detecta o fuso do servidor e mostra o gráfico **no horário da corretora**, igual ao do MT5
  (pode ser trocado para o horário do computador em **Ajustes**);
- mostra spread, ticks e spread médio dos últimos 5 minutos (`copy_ticks_range`);
- avisa quando a conexão cai, quando o terminal perde o servidor ou quando passa de 90
  segundos sem tick com o mercado aberto — e **suspende a análise** até os preços voltarem.

**Nada substitui o preço da corretora.** Uma referência externa (gold-api.com) é consultada só
para comparar: a aba **Sistema** mostra a diferença e avisa se ela for anormal. O futuro de ouro do
Yahoo continua disponível em **Ajustes → Fonte dos preços** como "Referência externa", para estudo
sem o MT5, mas só entra se você o escolher.

Para começar:

1. Abra uma conta **MetaTrader 5** na sua corretora. Uma **conta demo (gratuita)** basta e é o
   ambiente recomendado para testes e simulações.
2. Abra o MetaTrader 5, faça login (marque "Salvar senha") e confira se o ouro aparece na
   Observação do Mercado.
3. Abra o Gold TFM. Em até 10 segundos o indicador no topo mostra a corretora e o símbolo.

### Diagnóstico (etapas 1 e 2)

Dois cliques em **`DIAGNOSTICO.bat`** (ou o botão na aba **Sistema** do painel) geram um relatório
que confere, sem alterar nada: Python, pacote, terminal, tipo de conta, símbolo, cotação, fuso
do servidor, candles de cada período, ticks, diferença para a referência externa e a pasta usada
pelo configurador dos gráficos. Os itens marcados com `>>>` pedem que você compare o número com a tela do
MetaTrader 5 — é a conferência de que os preços batem. O relatório fica em `diagnostico.txt`.

### O que o programa nunca faz

- O painel não envia, altera nem cancela ordens; não abre nem fecha posições; não liga robôs.
- O assistente de voz só informa: nenhum aviso abre, muda ou fecha ordem.
- Não lê saldo, posições nem histórico da conta; não pede nem guarda senha. Da conta, ele só lê o
  relatório que o robô de scalp grava com as operações dele (arquivo na pasta comum do MT5) e o sinal
  de vida do robô de stop e alvo (ligado ou não, em que gráfico e o que o impede).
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
| `mt5_leitura` | `false` deixa de entregar as marcações e os avisos aos gráficos do MetaTrader 5 (eles continuam no painel) |
| `history_enabled` | `false` desliga o histórico das marcações da IA (registro e avaliação) |
| `hosts_permitidos` | outros nomes de endereço aceitos pelo painel (ex.: `["192.168.0.10"]`); por padrão, só este computador e o Tailscale (`.ts.net`) |
| `mt5_common_files` | pasta `Common\Files` do MetaTrader 5, onde o robô de scalp grava o relatório, se a detecção automática errar |
| `scalp_candles_lab` | quantos candles de 1 minuto o laboratório da aba Scalp usa (padrão 100000, cerca de 70 dias; de 3000 a 200000) |

## Organizar o MetaTrader 5

Dois cliques em **`mt5\INSTALAR_NO_MT5.bat`** (ou no atalho **Configurar MetaTrader 5 (Gold TFM)** da
Área de Trabalho, que faz o mesmo). Leva uns três minutos, e cada passo aparece na tela:

| Passo | O que ele faz |
|---|---|
| 1 | encontra o MetaTrader 5 e o ouro da sua corretora |
| 2 | pede a sua licença, fecha o programa como o X da janela (nunca à força) e guarda uma **cópia de segurança** dos gráficos, perfis e modelos |
| 3 | copia e compila os arquivos com o MetaEditor do próprio terminal. Se algo não compilar, para aqui, sem tocar nos gráficos |
| 4 | deixa os gráficos **M1, M5, M15, H1 e H4** do ouro no padrão (abre os que faltarem), com o indicador da leitura da IA, e salva o modelo **`XAUUSD_OPERACAO_LIMPA`** |
| 5 | fecha e põe o robô de stop e alvo num gráfico do ouro que fica salvo |
| 6 | reabre e **confere o reinício**: os cinco gráficos e o robô precisam responder de novo |
| 7 | se o painel estiver aberto, mede as 14 verificações de saúde |

No fim abre um **relatório** com fotos dos gráficos, o que mudou em cada um e, se sobrar algo para você
fazer, o passo exato. Ele fica em `Documentos\Gold TFM - MetaTrader 5\<data e hora>`, com a cópia de
segurança, o modelo novo e o registro (`registro.txt`).

**Para voltar atrás:** dois cliques em **`mt5\DESFAZER_NO_MT5.bat`**. Ele lista as cópias por data,
volta a que você escolher e guarda também o que existe agora.

**Para tirar o Gold TFM do MetaTrader 5:** o `DESINSTALAR.bat` do programa pergunta se você quer. Saem o indicador, os
scripts, os robôs e as marcações do Gold TFM; os seus gráficos, desenhos, modelos e outros robôs ficam. Sem o robô de
stop e alvo, as ordens novas deixam de receber stop e alvo automáticos.

**O que é seu fica:** desenhos, robôs, indicadores, zoom, perfis e todos os modelos. Só saem dos gráficos
do ouro as peças antigas do próprio Gold TFM (as médias coloridas e as janelas de RSI e ATR que vinham com
elas). O instalador não envia ordens, não toca em posições e não pede senha.

### Padrão de cores

Conferido por `tests/test_cores.py` (inclusive o contraste de cada cor com o fundo, pela fórmula do WCAG)
e por `tests/test_configurar_script.py` (o que fica em cada gráfico e modelo):

| Elemento | Cor | Propriedade do MetaTrader 5 |
|---|---|---|
| Fundo | branco (255,255,255), uniforme | `CHART_COLOR_BACKGROUND` |
| Eixos, escalas e preços | quase preto (20,20,20) | `CHART_COLOR_FOREGROUND` |
| Candles de alta: corpo, pavio e borda | azul (0,90,230) | `CHART_COLOR_CANDLE_BULL`, `CHART_COLOR_CHART_UP` |
| Candles de baixa: corpo, pavio e borda | preto (0,0,0) | `CHART_COLOR_CANDLE_BEAR`, `CHART_COLOR_CHART_DOWN` |
| Doji (abertura = fechamento) | cinza-escuro (90,90,90) | `CHART_COLOR_CHART_LINE` |
| Grade, volume e linha de compra (ask) | desligados, para não competir com os candles | `CHART_SHOW_GRID`, `CHART_SHOW_VOLUMES`, `CHART_SHOW_ASK_LINE` |
| Linha do preço de venda (bid) | cinza (110,110,110) | `CHART_COLOR_BID` |
| Stop e alvo de posições | laranja (210,120,0) | `CHART_COLOR_STOP_LEVEL` |

Nos gráficos de outros ativos abertos no mesmo perfil mudam só as cores.

### O modelo XAUUSD_OPERACAO_LIMPA

- Os cinco gráficos voltam iguais depois de reiniciar: o MetaTrader 5 guarda o perfil ao fechar.
- **Gráfico novo do ouro:** botão direito → **Modelos → XAUUSD_OPERACAO_LIMPA**. O MetaTrader 5 não tem
  como ligar um modelo a um ativo ou período, então esse clique é seu. O modelo `default`, que ele usa em
  todo gráfico novo, passa a ter só as cores do padrão; o que existia antes fica como `default-original`.
- Aplicar um modelo troca o conteúdo do gráfico: os desenhos e o robô daquele gráfico saem. Use em gráfico
  novo, não no que tem o `OURO_StopAlvo`.

### A leitura da IA dentro do gráfico

O indicador `OURO_Leitura_IA` só **desenha**: quem analisa é o painel, que precisa estar aberto no mesmo
computador. Sem ele, o gráfico continua limpo e avisa que o painel parou; nenhuma leitura antiga aparece
como atual. As regras de cor, estado e modo são as mesmas do painel (veja "O que aparece na tela").

- **Limpo, Análise, Completo:** botões no alto do gráfico. O modo inicial é o Limpo, e cada período
  lembra o modo escolhido.
- **Ocultar:** apaga todas as marcações com um clique; **Mostrar IA** as traz de volta.
- **`<<` e `>>`:** abrem e fecham o painel lateral (Assistente CANCIAN, Mercado, Análise da IA, Notícias e Status do robô).
- **Assistente CANCIAN:** no alto do painel lateral, o estado, quem fala e os avisos mais recentes, com o que confirma e o
  que invalida. São os mesmos do programa e do Chrome.
- **Silenciar** (no painel lateral; com ele fechado, o botão **Som/Mudo** no alto): cala só o MetaTrader 5, em todos os
  gráficos. A análise e as outras interfaces continuam.
- **Mouse sobre uma marcação:** janela curta com significado, motivo, critérios, interpretação, o que
  confirma, o que invalida e o grau de confiança. **Clique:** a mesma análise, completa, no painel lateral.

**Som e voz no MetaTrader 5.** O gráfico toca o aviso quando é ele que fala: se você escolher **MetaTrader 5** em *Alertas →
Ajustes → Quem fala primeiro*, ou quando a janela do programa e o Chrome não puderem tocar. O MetaTrader 5 não
tem voz própria; quem prepara o áudio é o programa, e o indicador só o toca. Com vários gráficos abertos, só um toca.
O caminho completo está no `ARQUITETURA.md`, parte 6.

Para tirar o indicador de vez: **Navegador → Scripts → OURO_Remover_Marcacoes**. Para voltar:
**Scripts → GoldTFM → OURO_Configurar**.

### Se preferir instalar à mão

O passo a passo está em `mt5\LEIA-ME-MT5.txt`. Pelo painel, a aba **Sistema → Gráficos do MetaTrader 5 →
Se preferir à mão** copia os arquivos; depois é só dar dois cliques em **Scripts → GoldTFM →
OURO_Configurar**, no Navegador do MetaTrader 5.

### Janelas e segurança no terminal

- **Observação do Mercado** (`Ctrl+M`): botão direito → **Colunas → Spread** mostra compra, venda e spread.
- **Caixa de Ferramentas** (`Ctrl+T`), abas **Experts** e **Diário**: mensagens dos indicadores e robôs.
- O painel não precisa do botão **Algo Trading**. Ele fica ligado por causa do robô de stop e alvo
  (`OURO_StopAlvo`), o único programa do Gold TFM que altera posições, e só o stop e o alvo das que
  você abriu.
- Em **Ferramentas → Opções → Negociação**, deixe **Negociação com um clique** desmarcada.
- Use conta demo para testes. O diagnóstico avisa se a conta for real ou se o Algo Trading estiver ligado.

**O que foi e o que não foi testado:** cada função MQL5 usada foi conferida na documentação oficial; os
arquivos passam numa checagem de sintaxe e de tipos; o script, o indicador e os robôs são **executados** num
MetaTrader 5 simulado, e o instalador roda de ponta a ponta contra um Windows simulado. **Nada disso rodou
num MetaTrader 5 de verdade**: ele só existe para Windows, e o programa foi escrito num ambiente sem Windows.
Por isso o próprio instalador confere tudo no seu computador e diz o que não deu certo.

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

**Instalar:** ele vem junto no **`mt5\INSTALAR_NO_MT5.bat`** (veja "Organizar o MetaTrader 5"), que o
põe num gráfico do ouro, liga o **Algo Trading** e, depois de reabrir o MetaTrader 5, confere se ele deu
sinal de vida. Confira o nome `OURO_StopAlvo` com um chapéu azul no canto de cima, à direita, e faça o
primeiro teste com **0,01 lote**. O estado dele também aparece no painel, em **Resumo → Status do robô**.

**Se você instalou a 2.0.1 ou anterior, instale de novo.** Aquele instalador punha o robô num gráfico que
o MetaTrader 5 não guarda: no primeiro reinício ele sumia, e as ordens ficavam **sem stop automático**.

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

**Topo.** Preço (o de venda — bid — da corretora, o mesmo do gráfico dela), variação do dia, Bid, Ask e
spread, e três selos: a **saúde do sistema**, o estado do mercado (ao vivo, fechado, parado) e a corretora
com o símbolo. Clicar no selo de saúde abre a aba Sistema.

**Gráfico.** Fundo branco, sem grade, candles azuis nas altas e pretos nas baixas, igual ao do MetaTrader 5.
A regra principal: **nenhuma marcação cobre os candles**. Linhas e faixas ficam atrás deles; os textos vão
para a margem direita, em ordem de preço, ou para um lugar sem candle. Quando duas marcações disputam o mesmo
lugar, a mais importante fica e a outra entra na etiqueta dela (`R 3.666,39 · OB`).

| Modo | O que mostra |
|---|---|
| **Limpo** (inicial) | candles, tendência principal (média de 200), o suporte e a resistência mais importantes e o sinal mais relevante (cenário ou armadilha ativa) |
| **Análise** | mais: liquidez, armadilhas, BOS, CHOCH, FVG, Order Blocks, média de 50 e horários de indicadores |
| **Completo** | tudo, inclusive marcações antigas e invalidadas, notícias, divergências, rejeições e média de 20; volume, previsão e plano do modelo podem ser ligados em **Categorias** |

**Ocultar** tira tudo com um clique, e **Categorias** liga e desliga cada grupo. Nada disso muda a análise: a
IA continua calculando o que está escondido.

Cada cor tem um significado só, o mesmo no painel, no histórico e no MetaTrader 5:

| Cor | Significado | Siglas |
|---|---|---|
| Verde-azulado | possível oportunidade de compra | `Compra?`, `SL` (stop), `TP` (alvo), `TRAP` (armadilha de baixa) |
| Laranja | possível oportunidade de venda | `Venda?`, `SL`, `TP`, `TRAP` (armadilha de alta) |
| Roxo | região de liquidez | `LIQ`; `PDH`/`PDL` e `PWH`/`PWL`: máxima e mínima do pregão e da semana anterior |
| Verde | suporte e interesse comprador | `S`, `FVG`, `OB` |
| Terracota | resistência e interesse vendedor | `R`, `FVG`, `OB` |
| Cinza-azulado | tendência e estrutura | `BOS`, `CHOCH`, médias |
| Cinza | neutro, pendente ou invalidado | `REJ`, eventos |

O estado não depende da cor, e uma possibilidade nunca aparece como confirmação:

| Estado | Linha | Símbolo |
|---|---|---|
| **Possível** (em formação) | tracejada | seta vazada e `?` no texto |
| **Confirmada** (critérios atendidos) | contínua | seta cheia |
| **Invalidada** | cinza, apagada | X |
| **Neutra** (só aviso) | cinza pontilhada | ponto |

**Explicações.** Passe o mouse (ou toque) sobre uma marcação: aparecem nome, significado, motivo, critérios,
interpretação, o que confirma, o que invalida e o grau de confiança. A porcentagem de acerto só aparece
quando o seu histórico tem pelo menos 30 análises daquele tipo já avaliadas; antes disso, a janela diz que não
há base estatística. Clicar abre a análise completa no painel lateral.

**Painel lateral.** O botão **Recolher painel** dá a tela toda ao gráfico.

- **Resumo:** quatro blocos que abrem e fecham. *Mercado* (preço, Bid, Ask, spread, volatilidade, tendência);
  *Análise da IA* (último sinal, armadilhas, liquidez, estrutura e os três cenários); *Notícias* (as últimas
  relevantes, com o efeito no ouro, e os próximos eventos); *Status do robô* (módulo de IA, conexão, última
  atualização, última análise, robô de stop e alvo e erros).
- **Cenário:** o painel de oportunidades: postura (aguardar, comprador, vendedor ou suspensa), tendência,
  estrutura em cada tempo gráfico, volatilidade, grau de confiança e, quando houver, a **divergência entre o
  macro e o gráfico**; os três cenários; os indicadores (EMA 20/50/200, RSI 14, ATR 14); a lista de liquidez,
  suportes e resistências; e os próximos indicadores dos EUA.
- **Notícias:** o estado do monitor, dólar (DXY), juro de 10 anos, o saldo das notícias e a lista, cada item
  com manchete e link, veículo, horário, relevância, impacto para o ouro (positivo, negativo, incerto), tipo
  (fato, dado, declaração, expectativa…), justificativa, a reação do preço desde a publicação e a **relação
  com o gráfico**. "Histórico 7 dias" mostra o que o programa guardou.
- **Alertas:** a Central de Alertas Inteligentes: assistente de voz, avisos, histórico, mensagens ditas e ajustes (veja
  "Avisos por som e voz").
- **Risco:** o plano do TimesFM, o tamanho da posição pelo risco e o histórico (backtest) desse plano. Os preços não esperam
  pelo modelo: a previsão entra alguns segundos depois deles.
- **Scalp:** quanto o ouro está andando, quanto o spread come do alvo de US$ 8, os minutos que ele leva para
  andar US$ 8 em cada hora do dia, o laboratório das regras do robô e o relatório do `OURO_Scalper8`.
- **Sistema:** as 14 verificações, a conexão com a corretora, o papel de cada período, a configuração dos
  gráficos do MetaTrader 5, o endereço do painel no celular e o diagnóstico.

Papel de cada período: **M1** curtíssimo prazo, **M5** movimentos rápidos e armadilhas, **M15**
confirmação, **H1** tendência predominante, **H4** contexto geral. O período escolhido no
painel é o principal da análise; a confirmação vem do período seguinte (M5 → M15, M15 → H1…).

## Saúde do sistema: as 14 verificações

O selo no alto não diz que o programa está aberto; ele diz o que foi **medido**. As 14 verificações rodam a
cada 15 segundos (e na hora, quando a conexão muda), e o verde só aparece com medição recente. O que não dá
para medir agora (mercado fechado, por exemplo) fica cinza, nunca verde.

| # | Verificação | Como é medida |
|---|---|---|
| 1 | MetaTrader 5 conectado | o terminal responde e está ligado ao servidor da corretora |
| 2 | Ativo certo | símbolo do ouro à vista em dólar, contrato e comparação com uma referência externa |
| 3 | Preços iguais aos do terminal | Bid e Ask comparados com os que o próprio gráfico do MetaTrader 5 devolve |
| 4 | Ticks atualizando | idade do último tick |
| 5 | Candles corretos | candles maiores refeitos a partir dos de M1 |
| 6 | Indicadores calculados | médias, RSI e ATR refeitos por outra conta e comparados com os do MetaTrader 5 |
| 7 | Marcações sendo geradas | leitura em dia nos cinco períodos |
| 8 | Critérios técnicos | cada marcação conferida de novo, direto nos candles |
| 9 | Explicações | os 8 campos preenchidos e o teste do mouse feito pela página e pelo gráfico |
| 10 | Histórico registrando | última busca e última análise guardada |
| 11 | Notícias | quantas fontes responderam, há quanto tempo, e se a agenda econômica chegou |
| 12 | Erros nos registros | erros do programa na última hora e do Diário do MetaTrader 5 |
| 13 | Velocidade e carga | tempo de cada leitura e uso do processador |
| 14 | Módulos se comunicando | o que o indicador leu e desenhou em cada gráfico |

Estados do selo: **Conectado e recebendo dados**; **Conectado, mas sem novos ticks**; **Dados
desatualizados**; **IA funcionando** ou **IA sem novas análises**; **Monitoramento de notícias funcionando**; e
**Falha em algum módulo**, com o nome dele. Nos primeiros segundos depois de abrir o programa, o selo fica cinza
com **Conectando ao MetaTrader 5**: ainda não há o que acusar. Se o programa for fechado ou a rede cair, a página mostra
**Programa sem resposta** em vermelho e apaga os sinais.

## Como o programa é dividido

Cada parte faz uma coisa só, e mudar a aparência não muda a análise:

| Parte | Arquivos | O que faz |
|---|---|---|
| Motor de análise | `structure.py`, `indicators.py`, `scenario.py`, `news.py` | encontra os padrões e monta os cenários; não sabe que existe tela |
| Representação gráfica | `visual.py` → `static/marcas.js` (painel) e `OURO_Leitura_IA.mq5` (MetaTrader 5) | decide cor, símbolo, linha, lugar e modo; não calcula sinal |
| Painel de informações | `painel.py` | as linhas dos quatro blocos do Resumo, iguais no painel e no MetaTrader 5 |
| CANCIAN Intelligence Core | `nucleo.py` (estende `scenario.AlertEngine`) | junta o que é o mesmo acontecimento, acompanha cada cenário, classifica, não repete e guarda o histórico |
| CANCIAN Voice Assistant | `assistente.py`, `falas.py`, `voz.py`, `sons.py` | decide o que merece som ou voz e por qual interface |
| Interfaces | `programa.py`, `static/`, `OURO_Leitura_IA.mq5` | mostram e tocam o que receberam; não interpretam o mercado |
| Conexão com o MetaTrader 5 | `mt5feed.py` (preços, só leitura) e `mt5bridge.py` (arquivos que o indicador lê) | nenhuma ordem passa por aqui |
| Saúde | `saude.py` | só mede e informa |

As decisões de arquitetura e os caminhos que foram recusados estão no `ARQUITETURA.md`.

Os critérios de detecção (armadilhas, BOS/CHOCH, FVG, order blocks, suportes) são **os mesmos da 2.0.1**:
`tests/test_visual.py` falha se algum parâmetro mudar.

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

## O que gera aviso

| Tipo (liga e desliga em Ajustes) | O que é |
|---|---|
| Estrutura começando a se formar | o preço varreu um nível de liquidez e voltou, ou chegou a um order block ou FVG a favor da estrutura |
| Possível oportunidade | critérios convergindo: 5 pontos ou mais, 2 de vantagem sobre o lado oposto, retorno de 1,5 ou mais e nada crítico contra |
| Confirmação técnica | fechamento além do nível, com o conjunto inteiro de critérios atendido |
| Cenário invalidado ou encerrado | fechamento além do limite, alvo atingido ou prazo vencido |
| Mudança de estrutura | CHOCH; e quando ele contraria um cenário em andamento |
| Volatilidade acima do normal | barra várias vezes maior que a média do período |
| Notícias e dados econômicos | notícia de alto impacto confirmada, indicador dos EUA nos próximos 15 minutos, movimento brusco do dólar ou dos juros |
| Conexão com o MetaTrader 5 | conexão perdida, preços parados e o retorno |

**Um indicador sozinho nunca vira oportunidade**, e nenhuma notícia vira sinal de entrada. A previsão do TimesFM não conta
pontos: nos testes, acertou a direção como cara ou coroa (veja "O que o histórico mostrou").

Os avisos técnicos usam **barras fechadas** de M5, M15 e H1 (com o MetaTrader 5), verificadas a cada 15 segundos,
qualquer que seja o gráfico aberto. Se os preços da corretora pararem, nada é dito como se fosse atual.

**Cada aviso fica guardado** com data, ativo, período, tipo, direção, fundamentos, condição de confirmação e de
invalidação. Depois, o programa mede com os candles do MetaTrader 5 o que o preço fez. O número de critérios (8 de 10, por
exemplo) é uma **contagem, não uma probabilidade**. A taxa de acerto só aparece com 20 resultados medidos ou mais, com a
margem de incerteza. Os avisos de prioridade baixa ficam só na lista recente.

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

- **Quatro rotinas independentes:** a de **mercado** (a cada 2 segundos: conexão com o MetaTrader 5,
  avisos técnicos e os históricos), a de **notícias** (a cada 5 minutos), a de **leitura** (a cada 5 segundos:
  marcações dos gráficos do MetaTrader 5 e as 14 verificações) e a do **assistente** (som, voz e fila). Uma não espera
  pela outra.
- **Funciona:** enquanto o programa Gold TFM e o MetaTrader 5 estiverem abertos, as quatro rotinas
  rodam **mesmo com a página fechada ou com outra aba em uso**. Ao reabrir a página, o que
  aconteceu nesse meio-tempo está na lista.
- **Não funciona:** com o programa fechado ou o computador desligado ou suspenso, não há
  monitoramento.
- **Para monitorar o dia todo:** deixe o programa abrir junto com o Windows (tecle `Win + R`,
  digite `shell:startup` e copie para a pasta que abrir o atalho **Gold TFM** da Área de
  Trabalho) e desative a suspensão automática do computador.
- **No celular e no tablet:** o painel abre pelo Tailscale (veja "Abrir no celular e no tablet") enquanto o computador
  estiver ligado com o programa aberto; os avisos aparecem dentro da página, com som se você escolher. **Avisos com o
  computador desligado** exigiriam um servidor ligado 24 horas e um canal de envio (por exemplo,
  um bot do Telegram): isso **não está incluído**.

## Como o plano do modelo é calculado

Este é o plano da aba **Risco**, baseado só na previsão do TimesFM.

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

### Os avisos da 4.0 com preços reais

O núcleo rodou sobre candles de 1 minuto reais de julho a outubro de 2026 (outro servidor MetaTrader 5, 91 dias de pregão),
como se estivesse ao vivo, e o resultado de cada cenário foi medido depois:

| Cenários | Chegaram ao alvo | Invalidados antes | Em aberto | Acerto (margem de 95%) | Entradas sorteadas |
|---|---|---|---|---|---|
| **Confirmação técnica** (todos os critérios) | 67 | 162 | 23 | 29% (24% a 35%) | 34% |
| Toda armadilha confirmada, com ou sem o conjunto | 556 | 489 | 104 | 53% (50% a 56%) | 52% |

A última coluna é a comparação com o acaso: milhares de entradas sorteadas nos mesmos meses, com as mesmas distâncias até o
alvo e até a invalidação e as mesmas regras de fim. Nenhum número desconta o spread.

- **A confirmação técnica não mostrou vantagem.** Acertou menos que o sorteio, e a diferença cabe na margem de erro. O
  alvo fica, na mediana, 2,3 vezes mais longe que o stop, por isso a taxa é baixa nos dois casos.
- As armadilhas em geral acertam mais porque o alvo delas fica mais perto, e o sorteio acerta praticamente o mesmo.
- Por isso o assistente diz "possível oportunidade" e "confirmação técnica", nunca "compre" ou "venda". Ele serve para você
  não perder o que aconteceu e saber onde a análise deixa de valer.
- As notícias não entraram nessa medição: não há histórico de manchetes com horário.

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
  simulado** que imita o pacote oficial (27 testes); a conexão com o seu terminal, os arquivos
  MQL5, os robôs de stop e alvo e de scalp, a janela do programa, os instaladores, o desinstalador, o som no
  Windows e o acesso pelo celular e tablet (Tailscale) ainda precisam ser conferidos no seu computador. O instalador do MetaTrader 5, a aba
  **Sistema** e o `DIAGNOSTICO.bat` existem para isso.
- **Som e voz:** o Chrome só toca depois de um clique seu e pode descarregar uma aba parada (veja "No Chrome"). O celular
  só fala com a página aberta e a tela acesa. O MetaTrader 5 precisa estar aberto para tocar, e o som dele não funciona no
  Testador de Estratégia. Com o computador desligado ou suspenso, não há avisos.
- **As vozes neurais são geradas por computador:** a pronúncia de um número ou de uma sigla pode sair estranha às vezes. O
  texto exato está sempre na tela.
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
| `INSTALAR.bat`, `instalar.ps1`, `atalhos.ps1` | instalador para Windows e as regras dos atalhos |
| `DESINSTALAR.bat`, `desinstalar.ps1`, `arquivos.txt` | desinstalador e a lista do que pertence ao programa |
| `INSTALAR_VOZ.bat`, `instalar_voz.py` | instala ou repara a voz em português |
| `CONFIGURAR_MT5.bat` | chama o instalador do MetaTrader 5, da pasta `mt5` |
| `CELULAR_LIGAR.bat`, `CELULAR_DESLIGAR.bat`, `celular.ps1` | ligam e desligam o acesso pelo celular e tablet (Tailscale) |
| `DIAGNOSTICO.bat`, `diagnostico.py` | relatório do ambiente e da conexão com o MetaTrader 5 |
| `CHANGELOG.md`, `VERSION`, `ARQUITETURA.md`, `RELATORIO_4.0.0.md` | o que mudou, o número da versão, como a plataforma foi montada e o relatório dos testes da 4.0 |
| `programa.py` | a janela do programa no Windows |
| `nucleo.py` | CANCIAN Intelligence Core: eventos únicos, memória dos cenários, prioridades e histórico |
| `assistente.py`, `falas.py`, `sons.py`, `voz.py`, `voz_local.py`, `voz_windows.ps1` | CANCIAN Voice Assistant: decisão e fila, frases, sinais e vozes |
| `run.bat`, `run.sh` | abrem a plataforma sem a janela própria, no terminal (Windows / macOS e Linux) |
| `app.py` | servidor, dados, modelo, plano, backtest, agenda e as rotinas em segundo plano |
| `structure.py`, `indicators.py`, `scenario.py` | motor de análise: estrutura, armadilhas, zonas, indicadores, cenários e detecção dos fatos |
| `news.py`, `marketcal.py` | monitor de notícias e de macro; calendário de pregão do ouro |
| `visual.py`, `painel.py` | marcações prontas para desenhar; linhas do painel lateral |
| `leitura.py`, `saude.py` | rotina que entrega a leitura à tela e ao MetaTrader 5; as 14 verificações |
| `mt5feed.py`, `mt5bridge.py` | leitura do MetaTrader 5 (somente leitura); arquivos trocados com o indicador e cópia dos `.mq5` |
| `historico.py`, `static/historico.*` | histórico das marcações da IA: registro imutável, avaliação, estatísticas, planilha e a página |
| `scalp.py`, `ESTUDO_SCALP_8.md` | aba Scalp e o estudo completo dos scalps de US$ 8 |
| `spotfeed.py` | referência externa de preço: validação do MT5 e basis da fonte Yahoo |
| `config.exemplo.json` | modelo de configuração opcional |
| `static/` | página, estilos, `app.js` (painel), `assistente.js` (assistente e Central de Alertas), `marcas.js` (desenho das marcações), sinais sonoros, identidade e a biblioteca de gráficos |
| `marca/` | arquivos oficiais da identidade visual e `gera.py`, que só os redimensiona para cada uso |
| `mt5/` | `INSTALAR_NO_MT5.bat`, `DESFAZER_NO_MT5.bat`, `instalar_mt5.ps1`, `LEIA-ME-MT5.txt` e os cinco `.mq5`: `OURO_Leitura_IA` (indicador: marcações, avisos, som e voz), `OURO_Configurar` (padrão visual), `OURO_StopAlvo` (stop e alvo), `OURO_Scalper8` (scalp, só testador e demo) e `OURO_Remover_Marcacoes` |

**Testes** (`tests/`; cada arquivo roda sozinho com `python tests/<arquivo>`):

| Arquivo | O que confere |
|---|---|
| `test_logic.py`, `test_indicators.py`, `test_structure.py`, `test_scenario.py`, `test_news.py`, `test_feed.py` | plano e simulador, indicadores, estrutura e armadilhas, cenários e alertas, notícias (com amostras reais dos feeds) e referência externa |
| `test_mt5.py`, `test_bridge.py` | leitura do terminal com um MetaTrader 5 simulado; arquivos trocados com o indicador e diagnóstico |
| `test_visual.py`, `test_marcas_js.py`, `test_cores.py` | marcações e estados sem mudar os critérios; nada sobre os candles em gráficos sorteados, em 6 tamanhos de tela e nos 3 modos; paleta e contraste |
| `test_pagina.py` | a página de verdade num navegador: períodos, modos, mouse, clique, painel, celular, tablet, ticks parados, terminal e programa fechados |
| `test_nucleo.py`, `test_assistente.py`, `test_voz.py` | eventos únicos, fases dos cenários e histórico; fila, prioridades, silêncio e escolha de quem fala; frases, sinais e vozes |
| `test_central.py` | a Central de Alertas no navegador de verdade: autorização do som, aba escondida, Modo Silencioso, celular, histórico |
| `test_programa.py` | a janela do programa: abertura, avisos, silêncio, fechar, porta ocupada |
| `test_instalar.py` | instalador e desinstalador no PowerShell, contra um Windows simulado: atalhos, atualização, dados preservados |
| `test_saude.py`, `test_leitura_ia.py` | as 14 verificações; o indicador rodando num gráfico simulado, com avisos e som |
| `test_configurar_script.py`, `test_instalar_mt5.py`, `test_mq5_syntax.py` | o que o script muda nos gráficos e modelos; o instalador, o desfazer e a retirada no PowerShell, contra um Windows simulado; sintaxe e tipos dos `.mq5` |
| `test_robo_simulado.py`, `test_scalp.py` | os dois robôs executados num MetaTrader 5 simulado: trava de conta, reinícios, operações e relatório |
| `test_historico.py`, `test_historico_app.py`, `test_celular.py`, `test_inicio.py` | histórico das marcações; endereços aceitos, tela inicial e Tailscale; abertura do programa |
| `test_safety.py` | nenhuma função de negociação fora das duas exceções e a trava da conta real |

Variáveis de ambiente: `PORT` (8765), `HOST` (127.0.0.1), `OPEN_BROWSER` (1), `TFM_CONTEXT` (1024),
`GOLD_TFM_RADAR` (`0` desliga o monitor de notícias e os alertas).

Licenças: TimesFM 2.5 (código e pesos) Apache-2.0; TradingView Lightweight Charts Apache-2.0. A voz neural é instalada à
parte, na pasta `.voz`, direto dos autores: Piper (`piper-tts`, GPL-3.0-or-later, usado como programa separado), ONNX
Runtime (MIT) e NumPy (BSD), com as vozes `pt_BR-faber-medium` e `pt_BR-cadu-medium` do projeto Piper Voices, feitas de
gravações em domínio público (CC0). Os sinais sonoros foram criados para esta plataforma. O logotipo Gold TFM é seu e não
foi alterado, só redimensionado.
