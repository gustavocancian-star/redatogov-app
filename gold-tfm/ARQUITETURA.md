# Arquitetura da plataforma CANCIAN · Gold TFM

Este documento diz como a 4.0 foi montada, por que cada solução foi escolhida e quais regras não podem mudar.
Para usar o programa, leia o `README.md`.

## A ideia em uma figura

```
   MetaTrader 5 (preços, só leitura)      notícias, agenda, dólar e juros
                    |                                  |
                    v                                  v
          leitura única de cada período  (leitura.py + motor de análise)
                    |
                    v
          CANCIAN INTELLIGENCE CORE  (nucleo.py)
          junta o que é o mesmo acontecimento, acompanha cada cenário do início ao fim,
          classifica por tipo e prioridade, não avisa duas vezes, guarda o histórico
                    |
                    v
          CANCIAN VOICE ASSISTANT  (assistente.py)
          decide o que merece som ou voz, organiza a fila, escolhe UMA interface para falar
                    |
      +-------------+------------------+-----------------------+
      v             v                  v                       v
  programa no    página no Chrome   celular e tablet     indicador dentro do
  Windows        (mesmo computador) (pelo Tailscale)     MetaTrader 5
```

Só existe uma análise. As quatro interfaces recebem o mesmo evento, com o mesmo número (`C000123`), e nenhuma
delas interpreta o mercado.

## O que já existia e foi aproveitado

| Já existia (3.0) | Como ficou na 4.0 |
|---|---|
| Motor de análise (`structure.py`, `indicators.py`, `scenario.py`, `news.py`) | **igual**. Um teste falha se algum parâmetro mudar |
| Motor de alertas (`scenario.AlertEngine`) | o núcleo é uma **extensão** dele: a detecção de cada fato é a mesma, e a memória foi acrescentada |
| Leitura dos gráficos (`leitura.py`) | virou a leitura **única**. Antes, os alertas e o histórico refaziam a conta que o gráfico já tinha feito; agora usam o mesmo resultado |
| Histórico das marcações (`historico.py`) | o histórico dos alertas usa o mesmo armazenamento (cadeia de códigos) e o mesmo avaliador |
| Indicador do MetaTrader 5 e troca de arquivos (`mt5bridge.py`) | ganhou um arquivo a mais: `avisos.txt` |
| Servidor local (`app.py`) | ganhou os endereços do assistente e um canal de eventos ao vivo |

## 1. Leitura única

A cada período novo ou candle fechado, `leitura.Leitura.read` calcula uma vez estrutura, armadilhas, zonas,
indicadores e cenários. O gráfico, o painel, os alertas, os dois históricos e o MetaTrader 5 usam esse resultado.
Por isso um alerta nunca diz algo diferente do que está desenhado.

## 2. Núcleo: eventos únicos e memória de cenários

Cada acontecimento técnico (uma varredura, um order block testado) vira um **cenário** com identidade própria:
ativo + período + lado + candle de origem + nível. O cenário só anda para a frente:

| Fase | Quando | Tipo do aviso | Prioridade |
|---|---|---|---|
| formação | o preço varreu um nível ou chegou a uma região a favor da estrutura | Atenção | baixa ou média |
| oportunidade | critérios independentes convergem: **5 pontos ou mais, 2 de vantagem sobre o lado oposto, retorno de 1,5 ou mais, nenhum fator crítico contra** | Possível oportunidade | média |
| reteste | confirmou, mas o preço se afastou: só vale se voltar à região | Possível oportunidade | média |
| confirmado | fechamento além do nível **e** todos os critérios do motor | Confirmação técnica | alta |
| invalidado | fechamento além do limite do cenário | Risco | crítica se já estava confirmado; alta se era oportunidade |
| encerrado | chegou ao alvo, passou do prazo ou deixou de ser atual | Informativo | baixa ou média |

Os números da convergência são os que o motor já exigia para um cenário prevalecer. **Um indicador sozinho nunca
vira oportunidade.** Contam até 10 pontos: estrutura do período, tempo maior, preço barato ou caro na faixa, armadilha
confirmada, evidência forte na varredura, order block ou FVG junto da entrada, espaço até o alvo, notícias e macro, pavio de
rejeição e lado da média de 50.

**O que aparece, mas não soma pontos**

- **Previsão do TimesFM:** em 22 mil previsões testadas, acertou a direção em metade das vezes, como cara ou coroa (veja o
  README). Usá-la como critério daria uma confiança que ela não tem. Continua no gráfico e na aba Risco.
- **Divergência de RSI:** entra como observação no cenário.
- **Volatilidade:** tem aviso próprio, de risco.

**Como as repetições são evitadas**

- O mesmo movimento visto em M5, M15 e H1, ou por duas técnicas (varredura e order block), entra no mesmo
  grupo. O que chega depois completa o aviso que já existe, sem som novo.
- Barras fortes seguidas são um episódio só de volatilidade. Volta a avisar apenas se piorar muito.
- A mesma notícia publicada por vários veículos em 30 minutos é um aviso só; indicadores no mesmo horário
  também.
- Se o programa ficou fechado, o que terminou nesse intervalo é encerrado em silêncio. Passado não é novidade.
- A memória fica em disco: fechar e abrir o programa não repete avisos.

## 3. Assistente: o que merece ser dito

Cada evento passa por uma decisão só: **registrar**, **tocar um som** ou **falar**. Fica só no registro, com o
motivo escrito, o que tem prioridade baixa; o que chega com o assistente pausado ou em Modo Silencioso; o tipo ou
período que você desligou; a invalidação de algo que não foi comunicado; o mesmo movimento, já dito em outro
período; e a mesma frase dita há menos de uma hora.

**Regras da fila**

- Uma mensagem por vez. Só uma prioridade crítica corta outra em andamento, e nunca corta outra crítica.
- Intervalo mínimo entre mensagens (padrão 60 segundos; as críticas não esperam).
- A atualização de um cenário substitui a anterior que ainda não foi dita.
- O que passou da validade não é dito, nem o que depende de preços que pararam de chegar.
- Uma queda de conexão só é falada se durar 12 segundos.

**Quem fala.** Uma interface só. Na escolha automática: programa, depois Chrome, depois MetaTrader 5. Se a
escolhida não confirmar que começou a tocar (4 segundos para o navegador, 8 para o MetaTrader 5), a próxima
assume. Celular e tablet só falam se você escolher. As outras interfaces mostram o aviso, sem som.

## 4. Voz

As frases são montadas por `falas.py` a partir dos dados do evento: situação, direção, fundamentos, o que
confirma e o que invalida. **Não há texto gerado livremente**, então a voz não tem como citar algo que não foi
medido. Números de preço são escritos por extenso, para a pronúncia sair certa.

| Opção avaliada | Decisão |
|---|---|
| Voz neural no computador (Piper, vozes brasileiras Faber e Cadu) | **escolhida**. Natural, sem internet, sem custo por uso. Roda em processo separado, na pasta `.voz` |
| Voz instalada no Windows | reserva automática, se a neural não estiver instalada ou falhar |
| Voz do Chrome | segunda reserva, só quando a página é quem fala |
| Serviço de voz na internet | recusado: enviaria as análises para fora, exigiria chave paga e pararia sem internet |

Sinal e fala saem em **um arquivo de som só**. O MetaTrader 5 interrompe o som que está tocando quando outro
começa; com dois arquivos, um cortaria o outro.

## 5. Chrome

- O áudio é liberado com um clique em **Ativar som neste navegador** (o Chrome não permite tocar sem um gesto). O programa
  sabe se a página conseguiu e, se não, outra interface fala.
- Os eventos chegam por um canal aberto (`/api/fluxo`), e não por consultas repetidas. O Chrome atrasa os
  relógios de páginas em segundo plano, mas não esse canal: no teste, com a aba escondida por 6 minutos e meio, o
  som saiu 0,1 segundo depois do pedido.
- O que o Chrome pode impedir: o modo **Economia de memória** pode descartar a aba, e o celular suspende a
  página com a tela apagada. Por isso quem fala primeiro é o programa.

## 6. MetaTrader 5

| Caminho avaliado | Conclusão |
|---|---|
| **Arquivos na pasta `MQL5\Files`** | **escolhido**. Funciona em indicador, não pede permissão, não trava o gráfico e continua de onde parou depois de uma queda. Atraso de cerca de 1 segundo |
| Sockets e WebRequest | o MetaTrader 5 não permite em indicadores; exigiria um robô no gráfico |
| Pipes | a leitura pode segurar o gráfico enquanto espera |
| DLL própria | exige liberar "importação de DLL", e uma falha derrubaria o terminal |

O indicador **só mostra e toca**. Ele não calcula sinal e não tem nenhuma função de ordem.

**Formato dos arquivos** (`MQL5\Files\GoldTFM\`)

```
avisos.txt  (o programa escreve; o indicador lê a cada segundo)
  #GoldTFM;3;avisos
  A;hora utc;hora do servidor;ativo|silenciado|pausado;texto;mostrar;ok|aviso|falha;quem fala
  P;contador de interrupções
  T;número;tocar até;GoldTFM\aviso_N.wav;segundos           só quando o MetaTrader 5 é quem fala
  E;número;hora utc;hora do servidor;tipo;prioridade;período;direção;título;detalhe;fase;confirma;invalida
  #END;quantidade de linhas

retorno_<período>.txt  (cada gráfico escreve; o programa lê)
  ... o que leu e desenhou; número do último som; se tocou; se está silenciado
```

- **Sem duplicidade:** com cinco gráficos abertos, só um toca. O primeiro que reserva o número do aviso numa
  variável global do terminal ganha; a reserva é uma operação única do MetaTrader 5. No teste com 4 processos
  disputando 300 avisos: 300 tocados, nenhum repetido, nenhum perdido.
- **Sem mensagem velha:** cada som vale 8 segundos e cada número só cresce. Um arquivo incompleto (sem a última
  linha) é ignorado.
- **Depois de uma desconexão:** o indicador lê o estado atual e os últimos 6 avisos, sem tocar os que passaram.
- **Botão Silenciar no gráfico:** cala só o MetaTrader 5. A análise e as outras interfaces continuam.
- `PlaySound` toca apenas WAV e não funciona no Testador de Estratégia.

## 7. Programa no Windows

`programa.py` abre a janela própria com o logotipo, o estado real do sistema e o assistente. O servidor roda
dentro dela.

- Substitui a antiga janela preta. Clicar dentro daquela janela pausava o programa; isso acabou. As mensagens
  técnicas vão para `programa.log`.
- Os avisos na tela são desenhados pelo próprio programa, no canto da tela. O aviso nativo do Windows
  exigiria registrar o programa de um jeito que não pôde ser conferido aqui.
- Se o Python do computador não tiver o componente de janelas, o programa abre do jeito antigo e tudo o mais
  funciona.

## 8. Histórico dos alertas

Todo aviso de prioridade média ou maior é gravado para sempre, com data, ativo, período, tipo, direção,
fundamentos, o que confirmaria e o que invalidaria. Depois, o programa mede **com os candles do MetaTrader 5** o
que o preço fez. O registro usa uma cadeia de códigos: alterar uma linha antiga aparece na tela.

Não há "nível de confiança" em porcentagem. O que aparece é a **contagem de critérios** (por exemplo, 8 de 10), com o
aviso de que não é probabilidade. A taxa de acerto só é mostrada depois de 20 resultados medidos, sempre com a
faixa de incerteza (Wilson, 95%).

## 9. Instalador

- Continua sendo PowerShell em texto puro, que pode ser lido antes de rodar. Um instalador `.exe` precisaria de
  assinatura digital paga para não ser bloqueado pelo Windows.
- `arquivos.txt` lista o que é do programa. A atualização troca e remove só isso; o desinstalador apaga só isso e
  o que o programa gerou. Suas configurações e históricos ficam.
- Os atalhos são reconhecidos **pelo que abrem**, não pelo nome. Um atalho renomeado é atualizado, não duplicado,
  e um atalho opcional que você apagou não volta.

## 10. Segurança: o que não muda

- O painel, o programa, o assistente e o indicador **não enviam, alteram nem fecham ordens**. `tests/test_safety.py`
  falha se qualquer função de negociação aparecer fora das duas exceções pedidas (abaixo).
- `OURO_StopAlvo` só coloca stop e alvo nas posições que o usuário abriu. `OURO_Scalper8` só funciona no Testador e
  em conta demo; nenhuma configuração libera conta real.
- O programa não pede senha, não lê saldo e não envia nada para fora, além de buscar notícias e a cotação de
  comparação.
- O servidor só aceita pedidos deste computador e dos aparelhos do seu Tailscale. Mudar configurações exige um
  cabeçalho que sites de terceiros não conseguem enviar.

## 11. Onde fica cada coisa

| Arquivo | Papel |
|---|---|
| `nucleo.py` | CANCIAN Intelligence Core |
| `assistente.py` | CANCIAN Voice Assistant: decisão, fila, escolha da interface, configurações |
| `falas.py` | as frases, montadas dos dados |
| `sons.py` | os sinais sonoros, gerados por cálculo |
| `voz.py`, `voz_local.py`, `voz_windows.ps1`, `instalar_voz.py` | vozes e arquivos de som |
| `programa.py` | janela no Windows |
| `static/assistente.js`, `static/app.css` | assistente e Central de Alertas na página |
| `marca/`, `static/marca/` | arquivos oficiais da identidade e as imagens geradas deles por `marca/gera.py` |
| `atalhos.ps1`, `instalar.ps1`, `desinstalar.ps1`, `arquivos.txt` | instalação |
