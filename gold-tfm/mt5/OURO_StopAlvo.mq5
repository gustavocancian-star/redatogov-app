//+------------------------------------------------------------------+
//|                                               OURO_StopAlvo.mq5  |
//|  Gold TFM: stop (SL) e alvo (TP) automaticos nas posicoes novas  |
//+------------------------------------------------------------------+
//| Como funciona                                                    |
//|  - Fica ligado num grafico do ouro (GOLD / XAUUSD).              |
//|  - Quando aparece uma posicao nova nesse simbolo sem stop ou sem |
//|    alvo, coloca os dois a uma distancia fixa do preco de entrada |
//|    (padrao: US$ 15 no preco).                                    |
//|      compra a 3.540,00 -> stop 3.525,00 e alvo 3.555,00          |
//|      venda  a 3.540,00 -> stop 3.555,00 e alvo 3.525,00          |
//|  - Vale para ordens abertas no computador ou no celular, desde   |
//|    que este MetaTrader 5 esteja aberto com o robo no grafico.    |
//|  - Posicoes abertas enquanto o MetaTrader 5 estava fechado (pelo |
//|    celular, por exemplo) sao tratadas quando ele abrir de novo.  |
//| O que NUNCA faz                                                  |
//|  - Abrir, fechar, aumentar ou inverter posicoes.                 |
//|  - Mudar um stop ou alvo que voce mesmo colocou ou mudou depois. |
//+------------------------------------------------------------------+
#property copyright   "Gold TFM"
#property version     "1.00"
#property description "Coloca stop (SL) e alvo (TP) automáticos em toda posição nova do símbolo deste gráfico."
#property description "Padrão: US$ 15 no preço. Nunca abre nem fecha posições e não muda stop ou alvo que você já colocou."

#include <Trade\Trade.mqh>

enum ENUM_MODO_DISTANCIA
  {
   MODO_PRECO = 0,    // Distância no preço (15 = US$ 15 no preço do ouro)
   MODO_DINHEIRO = 1  // Valor em dinheiro por posição (moeda da conta)
  };

input ENUM_MODO_DISTANCIA Modo        = MODO_PRECO; // Como medir a distância
input double DistanciaStop            = 15.0;       // Stop (SL): distância
input double DistanciaAlvo            = 15.0;       // Alvo (TP): distância
input bool   ColocarStop              = true;       // Colocar o stop (SL)
input bool   ColocarAlvo              = true;       // Colocar o alvo (TP)
input bool   SoOrdensManuais          = true;       // Só posições abertas à mão (ignora outros robôs)
input bool   IncluirPosicoesJaAbertas = false;      // Também posições que já estavam abertas antes do robô

struct Tentativa
  {
   ulong    ticket;
   int      vezes;
   datetime proxima;
   bool     avisado;
  };

CTrade    g_trade;
ulong     g_feitos[];               // posicoes ja tratadas: o robo nao mexe nelas de novo
Tentativa g_tentativas[];           // posicoes em que a alteracao falhou e sera tentada de novo
bool      g_avisoPermissao = false;

//--- nome da variavel global que guarda ate quando o robo esteve ligado (por conta e simbolo)
string NomeMarcaTempo()
  {
   return "OURO_StopAlvo." + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "." + _Symbol;
  }

bool Contem(const ulong &lista[], const ulong valor)
  {
   int n = ArraySize(lista);
   for(int i = 0; i < n; i++)
      if(lista[i] == valor)
         return true;
   return false;
  }

void Acrescentar(ulong &lista[], const ulong valor)
  {
   if(Contem(lista, valor))
      return;
   int n = ArraySize(lista);
   ArrayResize(lista, n + 1);
   lista[n] = valor;
  }

int IndiceTentativa(const ulong ticket)
  {
   int n = ArraySize(g_tentativas);
   for(int i = 0; i < n; i++)
      if(g_tentativas[i].ticket == ticket)
         return i;
   return -1;
  }

//--- a posicao esta resolvida: nao sera mais alterada pelo robo
void Concluir(const ulong ticket)
  {
   Acrescentar(g_feitos, ticket);
   int i = IndiceTentativa(ticket);
   if(i >= 0)
     {
      int n = ArraySize(g_tentativas);
      g_tentativas[i] = g_tentativas[n - 1];
      ArrayResize(g_tentativas, n - 1);
     }
  }

string Ticket(const ulong ticket)
  {
   return "#" + IntegerToString((long)ticket);
  }

void Avisar(const string texto)
  {
   Print(texto);
   Alert(texto);
  }

bool NegociacaoPermitida()
  {
   bool ok = TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) != 0 && MQLInfoInteger(MQL_TRADE_ALLOWED) != 0 &&
             AccountInfoInteger(ACCOUNT_TRADE_EXPERT) != 0;
   if(!ok && !g_avisoPermissao)
      Avisar("OURO_StopAlvo: o MetaTrader 5 não está deixando o robô colocar stop e alvo. Ligue o botão Algo Trading e marque 'Permitir Algo Trading' nas propriedades do robô (aba Comum).");
   g_avisoPermissao = !ok;
   return ok;
  }

double ArredondarPreco(const double preco)
  {
   double tick = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tick > 0.0)
      return NormalizeDouble(MathRound(preco / tick) * tick, _Digits);
   return NormalizeDouble(preco, _Digits);
  }

//--- distancia em preco do stop (perda = true) ou do alvo, conforme o modo escolhido
double DistanciaEmPreco(const double distancia, const double volume, const bool perda)
  {
   if(Modo == MODO_PRECO)
      return distancia;
   double tickSize  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double tickValue = SymbolInfoDouble(_Symbol, perda ? SYMBOL_TRADE_TICK_VALUE_LOSS : SYMBOL_TRADE_TICK_VALUE_PROFIT);
   if(tickValue <= 0.0)
      tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickSize <= 0.0 || tickValue <= 0.0 || volume <= 0.0)
      return 0.0;
   return distancia / (volume * tickValue / tickSize);
  }

//--- true enquanto ainda for cedo para tentar de novo esta posicao
bool Aguardando(const ulong ticket)
  {
   int i = IndiceTentativa(ticket);
   return i >= 0 && TimeCurrent() < g_tentativas[i].proxima;
  }

void RegistrarFalha(const ulong ticket, const string motivo, const uint retcode)
  {
   int i = IndiceTentativa(ticket);
   if(i < 0)
     {
      i = ArraySize(g_tentativas);
      ArrayResize(g_tentativas, i + 1);
      g_tentativas[i].ticket  = ticket;
      g_tentativas[i].vezes   = 0;
      g_tentativas[i].avisado = false;
     }
   g_tentativas[i].vezes++;
   if(g_tentativas[i].vezes >= 20)
     {
      Avisar("OURO_StopAlvo: desisti de colocar stop/alvo na posição " + Ticket(ticket) + " depois de 20 tentativas (" + motivo + "). Coloque manualmente.");
      Concluir(ticket);
      return;
     }
   int espera = 5 * g_tentativas[i].vezes;
   if(retcode == TRADE_RETCODE_MARKET_CLOSED || espera > 60)
      espera = 60;
   g_tentativas[i].proxima = TimeCurrent() + espera;
   if(!g_tentativas[i].avisado)
     {
      Avisar("OURO_StopAlvo: não consegui colocar stop/alvo na posição " + Ticket(ticket) + " (" + motivo + "). Vou tentar de novo sozinho; se continuar, coloque manualmente.");
      g_tentativas[i].avisado = true;
     }
   else
      PrintFormat("OURO_StopAlvo: nova falha na posição %s (%s), tentativa %d.", Ticket(ticket), motivo, g_tentativas[i].vezes);
  }

void TratarPosicao(const ulong ticket)
  {
   if(!PositionSelectByTicket(ticket))
      return;
   bool   compra   = ((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY);
   double abertura = PositionGetDouble(POSITION_PRICE_OPEN);
   double slAtual  = PositionGetDouble(POSITION_SL);
   double tpAtual  = PositionGetDouble(POSITION_TP);
   double volume   = PositionGetDouble(POSITION_VOLUME);

   bool precisaSL = ColocarStop && DistanciaStop > 0.0 && slAtual == 0.0;
   bool precisaTP = ColocarAlvo && DistanciaAlvo > 0.0 && tpAtual == 0.0;
   if(!precisaSL && !precisaTP)
     {
      Concluir(ticket);              // ja tem stop e alvo (colocados por voce ou antes)
      return;
     }
   if(Aguardando(ticket))
      return;

   //--- o servidor compara stop e alvo com o preco de saida: bid nas compras, ask nas vendas
   double referencia = compra ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(referencia <= 0.0)
      return;                        // ainda sem cotacao: tenta de novo no proximo segundo

   double novoSL = slAtual;
   double novoTP = tpAtual;
   if(precisaSL)
     {
      double d = DistanciaEmPreco(DistanciaStop, volume, true);
      if(d > 0.0)
         novoSL = ArredondarPreco(compra ? abertura - d : abertura + d);
     }
   if(precisaTP)
     {
      double d = DistanciaEmPreco(DistanciaAlvo, volume, false);
      if(d > 0.0)
         novoTP = ArredondarPreco(compra ? abertura + d : abertura - d);
     }

   //--- stop e alvo precisam ficar do lado certo do preco, com a distancia minima da corretora
   long   stops  = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   long   freeze = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_FREEZE_LEVEL);
   double minimo = (double)(stops > freeze ? stops : freeze) * SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   string problema = "";
   if(novoSL != slAtual)
     {
      bool slValido = compra ? (novoSL < referencia - minimo) : (novoSL > referencia + minimo);
      if(!slValido)
        {
         problema = problema + "o preço já passou do nível do stop (" + DoubleToString(novoSL, _Digits) + ")";
         novoSL = slAtual;
        }
     }
   if(novoTP != tpAtual)
     {
      bool tpValido = compra ? (novoTP > referencia + minimo) : (novoTP < referencia - minimo);
      if(!tpValido)
        {
         if(problema != "")
            problema = problema + "; ";
         problema = problema + "o preço já passou do nível do alvo (" + DoubleToString(novoTP, _Digits) + ")";
         novoTP = tpAtual;
        }
     }
   if(novoSL == slAtual && novoTP == tpAtual)
     {
      if(problema != "")
         Avisar("OURO_StopAlvo: a posição " + Ticket(ticket) + " ficou sem stop/alvo automático: " + problema + ". Confira essa posição.");
      Concluir(ticket);
      return;
     }

   bool enviado = g_trade.PositionModify(ticket, novoSL, novoTP);
   uint rc = g_trade.ResultRetcode();
   if(enviado && (rc == TRADE_RETCODE_DONE || rc == TRADE_RETCODE_NO_CHANGES))
     {
      string slTxt = novoSL > 0.0 ? DoubleToString(novoSL, _Digits) : "sem";
      string tpTxt = novoTP > 0.0 ? DoubleToString(novoTP, _Digits) : "sem";
      PrintFormat("OURO_StopAlvo: posição %s (%s de %s lote a %s): stop %s, alvo %s.", Ticket(ticket),
                  compra ? "compra" : "venda", DoubleToString(volume, 2), DoubleToString(abertura, _Digits), slTxt, tpTxt);
      if(problema != "")
         Avisar("OURO_StopAlvo: posição " + Ticket(ticket) + ": " + problema + ". O restante foi colocado.");
      Concluir(ticket);
      return;
     }
   RegistrarFalha(ticket, g_trade.ResultRetcodeDescription() + " [" + IntegerToString(rc) + "]", rc);
  }

void Processar()
  {
   if(!NegociacaoPermitida())
      return;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || Contem(g_feitos, ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;
      if(SoOrdensManuais && PositionGetInteger(POSITION_MAGIC) != 0)
        {
         Acrescentar(g_feitos, ticket);   // posicao de outro robo: nao e da nossa conta
         continue;
        }
      TratarPosicao(ticket);
     }
  }

int OnInit()
  {
   if(DistanciaStop < 0.0 || DistanciaAlvo < 0.0)
     {
      Alert("OURO_StopAlvo: as distâncias de stop e alvo não podem ser negativas.");
      return INIT_PARAMETERS_INCORRECT;
     }
   ArrayResize(g_feitos, 0);
   ArrayResize(g_tentativas, 0);
   if(!IncluirPosicoesJaAbertas)
     {
      //--- posicoes que ja existiam enquanto o robo estava ligado ficam como estao; as abertas com ele
      //--- desligado (pelo celular com o computador fechado, por exemplo) sao tratadas agora
      string   nome      = NomeMarcaTempo();
      datetime ultimaVez = 0;
      if(GlobalVariableCheck(nome))
         ultimaVez = (datetime)GlobalVariableGet(nome);
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong ticket = PositionGetTicket(i);
         if(ticket == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol)
            continue;
         datetime aberta = (datetime)PositionGetInteger(POSITION_TIME);
         if(ultimaVez == 0 || aberta < ultimaVez)
            Acrescentar(g_feitos, ticket);
        }
     }
   GlobalVariableSet(NomeMarcaTempo(), (double)TimeCurrent());
   string stopTxt = ColocarStop ? DoubleToString(DistanciaStop, 2) : "desligado";
   string alvoTxt = ColocarAlvo ? DoubleToString(DistanciaAlvo, 2) : "desligado";
   PrintFormat("OURO_StopAlvo ligado em %s: stop %s e alvo %s (%s).", _Symbol, stopTxt, alvoTxt,
               Modo == MODO_PRECO ? "distância no preço" : "valor em dinheiro por posição");
   EventSetTimer(1);
   Processar();
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   GlobalVariableSet(NomeMarcaTempo(), (double)TimeCurrent());
  }

void OnTimer()
  {
   GlobalVariableSet(NomeMarcaTempo(), (double)TimeCurrent());
   Processar();
  }

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   //--- negocio novo neste simbolo: trata na hora, sem esperar o proximo segundo
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD && trans.symbol == _Symbol)
      Processar();
  }

void OnTick()
  {
  }
//+------------------------------------------------------------------+
