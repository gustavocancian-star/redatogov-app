# Estudo: scalps de US$ 8 no ouro

Gold TFM 2.0, 21/12/2026. Seção 7 acrescentada em 22/12/2026.

**Resultado: NÃO APROVADO.** Nenhuma regra testada deu lucro consistente depois do spread. O robô
`OURO_Scalper8` existe para você **testar** no Testador de Estratégia e na conta demo. Ele não foi
feito para ganhar dinheiro, e em conta real não abre nada.

Valores em US$ de preço. Com 0,01 lote (1 onça), US$ 1 de preço vale US$ 1 de resultado.

## A pergunta

Dá para pegar scalps rápidos de US$ 8 no ouro (XAU/USD), de forma automática, com lucro depois dos
custos?

## Os dados

- **Candles de 1 minuto exportados de servidores MetaTrader 5**, publicados no Hugging Face:
  - principal: FundedNext-Server-3, de 01/01/2024 a 04/12/2026 (1.006.089 candles);
  - conferência: FivePercentOnline-Real e MetaQuotes-Demo, ambos de 2026.
- **Falta quase todo o mês de novembro de 2026** (dias 5 a 30) no FundedNext e no MetaQuotes. O
  FivePercent tem esse mês, menos o dia 30.
- Os servidores concordam entre si. A diferença mediana dos fechamentos foi de 0,18 (FivePercent) e
  de 0,07 (MetaQuotes).
- Esses dados serviram **só para este estudo de viabilidade**. No painel, a aba Scalp usa apenas os
  candles do **seu** MetaTrader 5, com o spread de cada candle. Nenhum preço de fora substitui o da
  sua corretora.

## Como foi feito

O plano foi escrito **antes** de rodar os testes: regras, custos e critérios fixados de antemão.

### Execução simulada

- O sinal sai no fechamento do candle de 1 minuto e a entrada acontece na abertura do candle
  seguinte.
- A compra paga o spread: entra no preço de compra (ask).
- Alvo e stop são conferidos do lado certo: no preço de venda (bid) para a compra, no de compra
  (ask) para a venda.
- Se alvo e stop cabem no mesmo candle, conta stop (o pior caso).
- A operação fecha a mercado depois de 60 minutos ou antes da pausa diária.
- Uma posição por vez. Sem martingale, sem grade e sem aumentar o lote.

### Custos

| Cenário | Spread | Deslizamento no stop e nas saídas a mercado |
|---|---|---|
| Base | 0,30 | 0,05 |
| Estresse | 0,50 | 0,10 |

### Regras testadas

Foram 54 variantes: 5 famílias de regras, com parâmetros diferentes e stops de 5, 8 e 12.

| Família | Ideia |
|---|---|
| 1. Rompimento | O candle fecha além da máxima ou da mínima dos 20 ou 60 anteriores. Seguir ou contrariar, com ou sem filtro de tendência (EMA 200 de M1). |
| 2. Recuo na tendência | Com a tendência da EMA 200, o preço toca a EMA 20 (ou a 50) e fecha de volta a favor. |
| 3. Exagero contra a tendência | O fechamento sai da Bollinger (20; 2 ou 3 desvios) contra a tendência. Entra a favor da tendência. |
| 4. Candle explosivo | Amplitude de 2 ou 3 vezes o ATR(60), fechando no extremo. Seguir ou contrariar. |
| 5. Faixa de abertura | Rompimento da faixa dos 15 primeiros minutos de Londres ou de Nova York. |

### Duas fases e seis critérios

- **Escolha da regra** com os dados de jan/2024 a jun/2025.
- **Validação, uma única vez**, com os dados de jul/2025 a dez/2026, que a escolha não viu.
- Para aprovar, a regra precisava passar nos **seis critérios ao mesmo tempo**:
  1. média por operação acima de zero, com estatística t de pelo menos 2;
  2. fator de lucro (ganhos ÷ perdas) de pelo menos 1,10;
  3. lucro também com o custo de estresse;
  4. lucro também no segundo servidor (FivePercent 2026);
  5. pelo menos 4 de 6 trimestres positivos;
  6. resultado melhor que 95% das rodadas de entradas sorteadas, com o mesmo alvo, stop e horários.

## Resultados

### 1. Escolha (jan/2024 a jun/2025)

**Todas as 54 variantes perderam dinheiro.** A menos ruim foi o rompimento da faixa dos 15
primeiros minutos de Nova York, com stop de 5: média de **−0,11** por operação em 385 operações
(t = −0,42). Nesse período, só 7% a 23% das operações chegavam aos US$ 8 em 60 minutos.

### 2. Validação (jul/2025 a dez/2026) da regra escolhida

| Critério | Resultado | Situação |
|---|---|---|
| Média > 0 com t ≥ 2 | −0,14 por operação (t = −0,42; 350 operações) | falhou |
| Fator de lucro ≥ 1,10 | 0,95 | falhou |
| Lucro com custo de estresse | −0,38 por operação | falhou |
| Lucro no segundo servidor | −0,48 por operação (238 operações) | falhou |
| 4 de 6 trimestres positivos | 4 de 6 | passou |
| Melhor que 95% das entradas sorteadas | −0,14, contra 0,16 do sorteio | falhou |

**Veredito: NÃO APROVADO.** Cinco dos seis critérios falharam.

### 3. Diagnóstico das 54 variantes na validação

Esta parte é só diagnóstico e não serve para aprovar nada.

- Só **2 das 54** variantes ficaram positivas no período de validação. As duas são o rompimento de
  60 candles contrariado, a favor da tendência:
  - com stop 12: +0,18 por operação (t = 0,70);
  - com stop 8: +0,12 por operação.
- Essa mesma regra perdeu na fase de escolha (t = −1,06 com stop 12).
- **Nenhuma variante foi positiva nas três provas:** escolha, validação e segundo servidor.

É o retrato de quem não tem vantagem: o que funciona num período não se repete no outro.

### 4. Entradas sorteadas: o "acaso"

Comprar ou vender por sorteio, com alvo de US$ 8, em 2026 (FundedNext, spread 0,30):

| Stop | Acerto (bateu o alvo) | Média por operação | Duração média |
|---|---|---|---|
| 5 | 36,0% | −0,32 | 16 min |
| 8 | 48,3% | −0,22 | 24 min |
| 15 | 62,9% | −0,15 | 39 min |

Acertar 63% das vezes com stop de 15 **ainda perde dinheiro**: o alvo é menor que o stop e o spread
é pago em toda operação. **Taxa de acerto alta não é lucro.**

### 5. Quando o ouro anda US$ 8 mais rápido

- Em 2026, na abertura de Nova York, o ouro levou **6 a 9 minutos** (mediana) para andar US$ 8 para
  algum lado.
  - De novembro a março, isso é das 10h às 13h de Brasília.
  - No horário de verão dos EUA, uma hora mais cedo.
- De madrugada, levou de 10 a 24 minutos.
- Somando 2024, 2025 e 2026, as medianas vão de 16 minutos (abertura de Nova York) a 96 minutos
  (logo depois da reabertura diária): o ouro de 2026 anda bem mais rápido que o de 2024.

A aba Scalp do painel mostra esse quadro com os candles da sua corretora, no seu horário.

### 6. Laboratório do painel nos últimos 82 dias

Rodado com o mesmo código da aba Scalp, sobre os últimos 100 mil candles do FivePercent (até
dez/2026). A regra que mais se destacou foi o rompimento contrariado:

| Stop | Operações | Média por operação | t | Fator de lucro |
|---|---|---|---|---|
| 8 | 182 | +1,35 | 2,64 | 1,52 |
| 12 | 179 | +1,46 | 2,63 | 1,55 |

Parece bom, mas não basta, por três motivos:

- É o mesmo tipo de regra que perdeu em 2024 e 2025.
- O laboratório testa 18 combinações. Com tantas tentativas, achar um t perto de 2,6 por acaso é
  comum. Por isso ele exige t ≥ 3 e classifica a regra como "sem vantagem comprovada".
- Por isso ela é só o **padrão do robô para teste na demo**, não uma recomendação.

### 7. Tamanho da conta e spread

E se a regra padrão do robô tivesse operado numa conta pequena? A conta abaixo usa 0,01 lote, stop de
US$ 12 e os limites diários do robô (10 operações, 3 no prejuízo), nos candles do FundedNext. Cada
linha resume 603 períodos de 12 meses, um para cada dia de início possível entre jan/2024 e dez/2025.

| Saldo inicial | Spread | Terminou com lucro | Caiu à metade no caminho | Quebrou | Saldo final (mediana) |
|---|---|---|---|---|---|
| 100 | 0,30 | 33% | 79% | 61% | 11 |
| 200 | 0,30 | 63% | 56% | 0% | 218 |
| 500 | 0,30 | 63% | 0% | 0% | 518 |
| 1.000 | 0,30 | 63% | 0% | 0% | 1.018 |
| 100 | 0,40 | 7% | 95% | 87% | 10 |
| 200 | 0,40 | 20% | 82% | 21% | 131 |
| 500 | 0,40 | 20% | 0% | 0% | 437 |
| 1.000 | 0,40 | 20% | 0% | 0% | 937 |
| 100 | 0,50 | 0% | 99% | 96% | 9 |
| 200 | 0,50 | 2% | 94% | 55% | 12 |
| 500 | 0,50 | 2% | 10% | 0% | 358 |
| 1.000 | 0,50 | 2% | 0% | 0% | 858 |

- **Com spread de 0,30 a regra praticamente empata:** ganho mediano de US$ 18 em um ano.
- **Com 0,40 ela já perde.** Dez centavos a mais de spread bastam. Veja o spread da sua conta na aba
  Scalp antes de pensar em qualquer coisa.
- **Mais saldo não melhora a regra.** A perda em dólares é quase a mesma; a conta maior só demora
  mais para sentir.
- **Conta pequena não aguenta a oscilação.** Com US$ 100, cada stop leva 12% do saldo.

Leia com cautela: a conta é otimista. "Quebrou" quer dizer saldo menor que um stop, e na prática a
margem acabaria antes. Os períodos se sobrepõem, então não são 603 provas independentes. E a regra
padrão foi escolhida por ter se destacado em parte deste mesmo período.

**Quanto tempo leva o teste na demo:** a regra padrão fez cerca de 50 operações por mês (mediana de 53,
de 44 a 71 nos meses com dados completos). As 200 operações do critério são uns 4 meses.

## O que isso quer dizer na prática

1. Nenhuma regra simples de scalp de US$ 8 mostrou vantagem depois do spread.
2. O custo pesa. Um spread de 0,30 é cerca de 4% do alvo de US$ 8, pago em toda operação, e o stop
   ainda sofre deslizamento.
3. O robô `OURO_Scalper8` serve para testar com segurança:
   - no Testador de Estratégia, com os ticks reais da ActivTrades;
   - depois, na conta demo.

   Em conta real ele não abre nada, e não existe parâmetro que mude isso.
4. **Critério para levar a sério:** pelo menos 200 operações na demo, média positiva e t ≥ 2. A aba
   Scalp faz essa conta e soma as contas demo, que vencem em 30 dias na ActivTrades. Mesmo assim, usar
   dinheiro real é uma decisão sua, e o robô continua travado fora da demo.

## Limitações

- Os dados são de outros servidores, não da ActivTrades. O spread e o deslizamento da sua conta podem
  ser diferentes. Por isso quem decide é o Testador, com os ticks reais da sua corretora.
- Candles de 1 minuto não mostram a ordem dos preços dentro do minuto. Quando havia dúvida, valeu o
  pior caso.
- O robô traz as famílias 1 a 4. A família 5 (faixa de abertura) ficou de fora: foi justamente a
  escolhida na primeira fase e reprovada na validação.
- Resultado passado não garante resultado futuro. Isto é um estudo, não uma recomendação de
  investimento.
