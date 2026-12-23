# Gold TFM 4.0.0 · plataforma CANCIAN: relatório de entrega

23/12/2026

## Resumo

- O que foi pedido está implementado: identidade visual, avisos por som e voz, uma inteligência única para o programa, o
  Chrome, o celular e o MetaTrader 5, Central de Alertas, histórico, instalador e desinstalador. As exceções estão em
  "Limitações".
- **371 testes automáticos** passaram no Python 3.12, o que o instalador usa. No 3.13 passaram 370; o da janela foi pulado,
  porque o Python 3.13 deste ambiente não tem a biblioteca de janelas.
- **Ainda não foi testado num Windows nem num MetaTrader 5 de verdade.** O ambiente onde o programa foi escrito não tem
  nenhum dos dois; os testes usaram um Windows e um MetaTrader 5 simulados, com preços reais do ouro. A conferência final
  acontece no seu computador, e o instalador mostra o que não deu certo.
- **Os avisos não mostraram vantagem de acerto** nos quatro meses medidos (números abaixo). Eles servem para acompanhar o
  mercado e saber onde a análise deixa de valer, não para dizer quando entrar.

## O que foi concluído

| Pedido | Situação | Observação |
|---|---|---|
| 1. Identidade visual | concluído | abertura, cabeçalho, menus, janela, ícones, aba do Chrome, indicador, histórico e relatórios. O logotipo foi só redimensionado |
| 1.1 Atalhos e instalador | concluído | Área de Trabalho e Menu Iniciar, sem duplicar; desinstalador; dados preservados |
| 2. Avisos inteligentes | concluído, com uma exceção | cruza até 10 critérios (estrutura, tempo maior, zonas, varreduras, notícias e outros); um indicador sozinho nunca vira oportunidade. A previsão do TimesFM não conta: veja as limitações |
| 3. Explicações por voz | concluído | voz neural em português, no computador, sem internet; reserva: voz do Windows e do Chrome |
| 4. Chrome | concluído, com os limites do navegador | precisa de um clique para liberar o som |
| 5. MetaTrader 5 | concluído, falta conferir no terminal real | avisos, som e voz pelo indicador; sem DLL e sem permissão nova |
| 6. Central de Alertas e Modo Silencioso | concluído | aba Alertas |
| 7. Histórico | concluído | com o resultado medido depois |
| 8. Segurança | concluído | nenhum aviso envia, altera ou fecha ordens |
| 3 (segunda parte). Voice Assistant | concluído | memória por cenário, 4 prioridades, uma mensagem por vez |
| 12. Intelligence Core | concluído | uma análise só; as decisões estão no `ARQUITETURA.md` |

**Dois pontos da identidade que você deve saber**

- Nenhum dos arquivos de logotipo que você enviou contém a palavra **CANCIAN**: eles dizem "GOLD TFM". Para não alterar o
  original, CANCIAN aparece ao lado, como texto, nas cores da marca. Se existir um logotipo CANCIAN, me envie que eu
  incluo.
- Os gráficos continuam no padrão que você pediu antes (fundo branco, candles azuis e pretos). A marca fica em volta
  deles.

## Os 12 testes pedidos

| # | O que foi pedido | Resultado | Como foi verificado |
|---|---|---|---|
| 1 | Identidade em todas as telas | passou | fotos de cada tela no computador, no tablet e no celular; indicador e relatórios |
| 2 | Atalho criado pelo instalador | passou (simulado) | instalação de ponta a ponta num Windows simulado |
| 3 | Ícone no Windows e na aba do Chrome | passou (simulado no Windows) | ícone oficial nos atalhos, na janela e na página |
| 4 | Sons | passou | 6 sinais diferentes; tocados no Chrome de verdade e no indicador simulado |
| 5 | Voz em português | passou | 59 frases geradas; outro programa, que só ouvia o áudio, reconheceu 86% das palavras |
| 6 | Avisos iguais ao que aconteceu no gráfico | passou | 10.484 conferências em quatro meses de preços reais, por uma conta separada: nenhuma diferença |
| 7 | Sem alertas duplicados | passou | 4 gráficos disputando 300 avisos: 300 tocados, nenhum repetido. Duas abas do Chrome: uma voz só. Quatro meses reais: 1.317 mensagens, nenhuma sobreposta, e nenhum dos 4.056 cenários repetiu o mesmo aviso |
| 8 | Chrome minimizado | passou, com limites | aba escondida, inclusive por 6 minutos e meio: som em até 1,3 segundo |
| 9 | MetaTrader 5 estável | passou (simulado) | arquivos ruins, incompletos ou velhos não travam o indicador; falta o terminal real |
| 10 | Modo Silencioso | passou | cala na hora, inclusive no meio de uma frase; a análise e o registro continuam |
| 11 | Histórico | passou | 370 avisos de 24 dias reais: os 370 resultados iguais aos de uma conta separada |
| 12 | Instalação e atualização preservam os dados | passou (simulado) | atualização da 3.0.0: configurações e históricos idênticos, byte a byte |

Nenhum teste enviou ordens nem usou conta real.

## Problemas encontrados e corrigidos

- **O painel esperava o modelo de previsão para mostrar os preços.** Com o computador ocupado, a espera passou de 25
  segundos num dos testes. Agora os preços e a análise aparecem primeiro, e a previsão entra sozinha. Com o programa
  limitado a 2 núcleos, os primeiros preços saem em 5 segundos; antes, em 14.
- **A agenda econômica era baixada de novo a cada 40 segundos, mais ou menos**, em vez de uma vez por hora. Se o site falhasse, os avisos
  antes dos indicadores sumiam em silêncio. Agora ela fica guardada e, se não chegar, a tela avisa.
- **Os alertas podiam discordar do gráfico** por alguns segundos, porque a conta era feita duas vezes. Agora é uma só.
- **O mesmo movimento gerava alertas repetidos** em períodos diferentes. Agora é um aviso só.
- **Clicar dentro da janela preta pausava o programa.** A janela nova não tem esse problema.
- **"Testar som e voz" era recusado** quando clicado logo depois de ativar o som no Chrome.
- **Um aviso crítico podia esperar atrás de um botão** apertado durante uma fala. Agora ele sai primeiro.
- **Um ajuste podia voltar ao valor antigo na tela**, embora o programa guardasse o novo.
- Um vazio de preço quase todo preenchido deixava o indicador de saúde vermelho sem motivo.

## O que os números mostram

Quatro meses de preços reais (julho a outubro de 2026), sem contar notícias:

- **Quantidade:** 13 a 16 mensagens por dia, somando M5, M15 e H1.
- **Confirmação técnica** (todos os critérios atendidos): 67 cenários chegaram ao alvo e 162 foram invalidados antes. São
  **29% de acerto** (margem de 24% a 35%). Entradas sorteadas nos mesmos meses, com as mesmas distâncias e regras,
  acertaram 34%. Ou seja: **sem vantagem medida**.
- **Todas as armadilhas confirmadas**, com alvo mais perto: 53% de acerto (50% a 56%), contra 52% do sorteio.
- Esses números não descontam o spread.

Por isso a voz nunca diz "compre" ou "venda", e a tela mostra contagem de critérios, não porcentagem de chance.

## Limitações

- **Chrome:** só toca som depois de um clique seu, e pode descarregar uma aba parada para poupar memória. O programa no
  computador fala mesmo com o Chrome fechado.
- **Celular e tablet:** só falam com a página aberta e a tela acesa, e se você escolher o aparelho nos ajustes.
- **MetaTrader 5:** não tem voz própria. O programa prepara o áudio e o indicador toca. O programa precisa estar aberto.
- **Avisos na tela do Windows:** são desenhados pelo programa. O aviso nativo do Windows ficou para o Chrome, porque não
  havia como conferir o do programa neste ambiente.
- **Vozes neurais:** as duas incluídas são masculinas. A pronúncia de um número ou de uma sigla pode
  sair estranha; o texto exato está sempre na tela.
- **Previsão do TimesFM:** você pediu que os avisos cruzassem também as previsões do modelo. Deixei de fora da contagem: em
  22 mil previsões testadas, ele acertou a direção em metade das vezes, como cara ou coroa. A previsão continua no gráfico e
  na aba Risco.
- **Computador desligado ou suspenso:** não há análise nem avisos.
- **Notícias:** não entraram na medição de acerto, porque não existe histórico de manchetes com horário.

## O que depende de você

1. Extraia o `GoldTFM-instalador.zip` e dê dois cliques em **`INSTALAR.bat`**. As configurações e os históricos ficam.
2. Aceite a configuração do **MetaTrader 5** no fim, ou use depois o atalho **Configurar MetaTrader 5**. O indicador novo é
   que recebe os avisos.
3. Na janela do programa, clique em **Testar som e voz**. No Chrome, abra a aba **Alertas** e clique em **Ativar som neste
   navegador**.
4. Mande uma foto do relatório que o instalador do MetaTrader 5 abre no fim. É a primeira conferência num terminal de
   verdade.

Para voltar à versão anterior: `INSTALAR.bat` da pasta `Documentos\Gold TFM - versoes anteriores`. Para voltar os gráficos do
MetaTrader 5: `mt5\DESFAZER_NO_MT5.bat`.
