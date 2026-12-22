//+------------------------------------------------------------------+
//|                                              OURO_Scalper8.mq5   |
//|                                                    Gold TFM 2.0.1|
//|                                                                  |
//| Robo de SCALP no ouro com alvo de US$ 8 (de preco).              |
//|                                                                  |
//| SO FUNCIONA NO TESTADOR DE ESTRATEGIA E EM CONTA DEMO. Em conta  |
//| real (ou com a conta nao identificada) ele nao abre nada; nao    |
//| existe parametro que libere conta real.                          |
//|                                                                  |
//| NAO APROVADO: no estudo do Gold TFM (candles de 1 minuto de      |
//| servidores MT5, jan/2024 a dez/2026) nenhuma das regras deu      |
//| lucro depois do spread. Serve para TESTAR, nao para ganhar       |
//| dinheiro. Veja ESTUDO_SCALP_8.md.                                |
//|                                                                  |
//| Risco: uma posicao por vez, lote fixo, stop e alvo enviados com  |
//| a ordem, limite de operacoes e de perdas por dia, filtro de      |
//| spread e de horario. Sem martingale, sem grade, sem aumentar o   |
//| lote depois de perda.                                            |
//+------------------------------------------------------------------+
#property copyright "Gold TFM"
#property version   "2.01"
#property description "Scalp de US$ 8 no ouro. SO Testador de Estrategia e conta DEMO. NAO APROVADO: serve para testar."

#include <Trade\Trade.mqh>

//--- INICIO DA LOGICA (so contas; o teste compila este trecho fora do MT5 e compara com o painel)
enum ENUM_REGRA_SCALP
  {
   ROMPIMENTO_CONTRA  = 0, // Rompimento contrariado, a favor da tendencia
   ROMPIMENTO_A_FAVOR = 1, // Rompimento seguido
   RECUO_NA_EMA       = 2, // Recuo na EMA, a favor da tendencia
   EXAGERO_BOLLINGER  = 3, // Exagero na Bollinger, a favor da tendencia
   EXPLOSIVO_SEGUIR   = 4, // Candle explosivo: seguir
   EXPLOSIVO_CONTRA   = 5  // Candle explosivo: contrariar
  };

// Numeros do candle de M1 que acabou de fechar (e dos anteriores), ja lidos do MT5.
struct Velas
  {
   double c, h, l;          // fechamento, maxima e minima do candle fechado
   double hAnt, lAnt;       // maxima e minima do candle anterior a ele
   double maxN, minN;       // maxima e minima dos N candles antes do fechado
   double ema200, ema200Ant;// EMA 200 no candle fechado e 15 candles antes
   double emaRecuo;         // EMA do recuo (20 ou 50) no candle fechado
   double bandaSup, bandaInf; // Bollinger (20 candles) no candle fechado
   double atrAnt;           // ATR(60) no candle anterior ao fechado
  };

bool TendenciaAlta(const Velas &v)  { return v.c > v.ema200 && v.ema200 > v.ema200Ant; }
bool TendenciaBaixa(const Velas &v) { return v.c < v.ema200 && v.ema200 < v.ema200Ant; }

// +1 = compra, -1 = venda, 0 = nada.
int Sinal(const int regra, const Velas &v, const bool filtroTendencia, const double multiploExplosivo)
  {
   bool compra = false, venda = false;
   if(regra == ROMPIMENTO_CONTRA || regra == ROMPIMENTO_A_FAVOR)
     {
      bool sobe = v.c > v.maxN;
      bool cai  = v.c < v.minN;
      if(regra == ROMPIMENTO_A_FAVOR) { compra = sobe; venda = cai; }
      else                            { compra = cai;  venda = sobe; }
      if(filtroTendencia)
        {
         compra = compra && TendenciaAlta(v);
         venda  = venda && TendenciaBaixa(v);
        }
     }
   else if(regra == RECUO_NA_EMA)
     {
      compra = TendenciaAlta(v) && v.l <= v.emaRecuo && v.c > v.emaRecuo && v.c > v.hAnt;
      venda  = TendenciaBaixa(v) && v.h >= v.emaRecuo && v.c < v.emaRecuo && v.c < v.lAnt;
     }
   else if(regra == EXAGERO_BOLLINGER)
     {
      compra = TendenciaAlta(v) && v.c < v.bandaInf;
      venda  = TendenciaBaixa(v) && v.c > v.bandaSup;
     }
   else if(regra == EXPLOSIVO_SEGUIR || regra == EXPLOSIVO_CONTRA)
     {
      double amp = v.h - v.l;
      bool grande = v.atrAnt > 0 && amp >= multiploExplosivo * v.atrAnt;
      bool sobe = grande && (v.c - v.l) >= 0.75 * amp;
      bool cai  = grande && (v.h - v.c) >= 0.75 * amp;
      if(regra == EXPLOSIVO_SEGUIR) { compra = sobe; venda = cai; }
      else                          { compra = cai;  venda = sobe; }
     }
   if(compra && !venda)
      return 1;
   if(venda && !compra)
      return -1;
   return 0;
  }
//--- FIM DA LOGICA

input ENUM_REGRA_SCALP Regra = ROMPIMENTO_CONTRA; // Regra de entrada
input double AlvoDolares         = 8.0;   // Alvo: US$ de preco a favor (0,01 lote = US$ 8)
input double StopDolares         = 12.0;  // Stop: US$ de preco contra
input int    TempoMaximoMin      = 60;    // Sai a mercado depois de (minutos)
input int    CandlesRompimento   = 60;    // Rompimento: candles de M1 olhados para tras
input bool   FiltroTendencia     = true;  // Rompimento: so a favor da EMA 200 de M1
input int    PeriodoEmaRecuo     = 20;    // Recuo: periodo da EMA de M1
input double DesviosBollinger    = 3.0;   // Bollinger: desvios (20 candles de M1)
input double MultiploExplosivo   = 3.0;   // Candle explosivo: amplitude minima em ATR(60)
input double Lote                = 0.0;   // Lote fixo (0 = lote minimo do simbolo)
input int    MaxOperacoesDia     = 10;    // Maximo de operacoes por dia
input int    MaxPerdasDia        = 3;     // Para o dia depois de quantas operacoes no prejuizo
input double PerdaMaximaDia      = 0.0;   // Para o dia ao perder isto na moeda da conta (0 = desligado)
input double SpreadMaximo        = 0.60;  // Nao entra com spread acima de (US$)
input int    MinutosAposAbertura = 15;    // Sem entrada nos primeiros minutos da sessao
input int    MinutosAntesDoFim   = 30;    // Sem entrada nos ultimos minutos antes da pausa
input int    FecharAntesDoFimMin = 5;     // Fecha a posicao antes da pausa (minutos)
input long   NumeroMagico        = 8808;  // Numero que identifica as ordens deste robo

CTrade   g_trade;
int      g_hEma200 = INVALID_HANDLE, g_hEmaRecuo = INVALID_HANDLE, g_hBandas = INVALID_HANDLE, g_hAtr = INVALID_HANDLE;
datetime g_ultimoCandle = 0;
bool     g_avisouConta = false;
int      g_negocios = -1;            // negocios no historico da conta quando o relatorio ficou completo
string   g_situacao = "";

struct Dia
  {
   int    operacoes;
   int    perdas;
   double resultado;
  };

bool NoTestador()
  {
   return MQLInfoInteger(MQL_TESTER) != 0 || MQLInfoInteger(MQL_OPTIMIZATION) != 0;
  }

// Ao abrir o MetaTrader 5 ou trocar de conta, os dados da conta podem levar alguns segundos para
// chegar. Ate la o numero vem 0 e o tipo pode vir zerado, que e o mesmo valor de "demo". Por isso
// so conta como identificada a conta conectada, com numero e moeda.
bool ContaIdentificada()
  {
   return AccountInfoInteger(ACCOUNT_LOGIN) > 0 && TerminalInfoInteger(TERMINAL_CONNECTED) != 0 &&
          AccountInfoString(ACCOUNT_CURRENCY) != "";
  }

// So Testador de Estrategia ou conta DEMO identificada com certeza. Real, torneio ou conta
// nao identificada: nao opera.
bool ContaPermitida()
  {
   if(NoTestador())
      return true;
   long modo = AccountInfoInteger(ACCOUNT_TRADE_MODE);
   return ContaIdentificada() && modo == ACCOUNT_TRADE_MODE_DEMO;
  }

string NomeRegra()
  {
   switch(Regra)
     {
      case ROMPIMENTO_CONTRA:  return "rompimento contrariado";
      case ROMPIMENTO_A_FAVOR: return "rompimento seguido";
      case RECUO_NA_EMA:       return "recuo na EMA";
      case EXAGERO_BOLLINGER:  return "exagero na Bollinger";
      case EXPLOSIVO_SEGUIR:   return "candle explosivo (seguir)";
      case EXPLOSIVO_CONTRA:   return "candle explosivo (contrariar)";
     }
   return "?";
  }

bool SimboloDeOuro()
  {
   string nome = _Symbol;
   StringToUpper(nome);
   bool ouro = StringFind(nome, "XAU") >= 0 || StringFind(nome, "GOLD") >= 0;
   string moeda = SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT);
   return ouro && (moeda == "USD" || moeda == "");   // vazia: ainda carregando; PodeEntrar() confere de novo
  }

double LoteValido()
  {
   double minimo = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maximo = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double passo  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double lote = Lote > 0 ? Lote : minimo;
   if(passo > 0)
      lote = MathFloor(lote / passo + 1e-9) * passo;
   if(lote < minimo)
      lote = minimo;
   if(maximo > 0 && lote > maximo)
      lote = maximo;
   return NormalizeDouble(lote, 2);
  }

double NormalizarPreco(const double preco)
  {
   double passo = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(passo <= 0)
      return NormalizeDouble(preco, _Digits);
   return NormalizeDouble(MathRound(preco / passo) * passo, _Digits);
  }

// Um arquivo por conta demo, com o numero da conta no momento de gravar.
string NomeDoRelatorio()
  {
   if(NoTestador())
      return "OURO_Scalper8_testador.csv";
   return "OURO_Scalper8_demo_" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ".csv";
  }

// Tudo o que muda a decisao ou o resultado, alem da regra, do alvo e do stop: a conta demo vence e o
// painel soma as contas, mas so as operacoes feitas com os mesmos ajustes.
string Ajustes()
  {
   return "lote " + DoubleToString(LoteValido(), 2) + " tempo " + IntegerToString(TempoMaximoMin) +
          " candles " + IntegerToString(CandlesRompimento) + " tendencia " + IntegerToString(FiltroTendencia ? 1 : 0) +
          " recuo " + IntegerToString(PeriodoEmaRecuo) + " bollinger " + DoubleToString(DesviosBollinger, 2) +
          " explosivo " + DoubleToString(MultiploExplosivo, 2) + " dia " + IntegerToString(MaxOperacoesDia) + "/" +
          IntegerToString(MaxPerdasDia) + "/" + DoubleToString(PerdaMaximaDia, 2) + " spread " +
          DoubleToString(SpreadMaximo, 2) + " horario " + IntegerToString(MinutosAposAbertura) + "/" +
          IntegerToString(MinutosAntesDoFim) + "/" + IntegerToString(FecharAntesDoFimMin) + " moeda " +
          AccountInfoString(ACCOUNT_CURRENCY);
  }

bool Registrar(const string linha)
  {
   if(MQLInfoInteger(MQL_OPTIMIZATION) != 0)
      return true;
   string arquivo = NomeDoRelatorio();
   int h = FileOpen(arquivo, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ);
   if(h == INVALID_HANDLE)
     {
      Print("OURO_Scalper8: nao consegui gravar o relatorio ", arquivo, " (erro ", GetLastError(), ")");
      return false;
     }
   if(FileSize(h) == 0)
      FileWriteString(h, "saida;conta;modo;regra;posicao;lado;volume;preco_entrada;preco_saida;resultado;motivo;minutos;" +
                      "alvo;stop;ajustes\r\n");
   FileSeek(h, 0, SEEK_END);
   FileWriteString(h, linha + "\r\n");
   FileClose(h);
   return true;
  }

// As linhas que ja estao no relatorio. false: o arquivo existe, mas agora nao deu para ler.
bool LerRelatorio(string &linhas[])
  {
   ArrayResize(linhas, 0);
   string arquivo = NomeDoRelatorio();
   if(!FileIsExist(arquivo, FILE_COMMON))
      return true;
   int h = FileOpen(arquivo, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE);
   if(h == INVALID_HANDLE)
      return false;
   while(!FileIsEnding(h))
     {
      int n = ArraySize(linhas);
      ArrayResize(linhas, n + 1, 256);
      linhas[n] = FileReadString(h);
     }
   FileClose(h);
   return true;
  }

// Uma linha no relatorio para cada saida da posicao que ainda nao esta nele. false: nao deu para gravar tudo.
bool GravarPosicao(const long posicao, const string &gravadas[])
  {
   if(!HistorySelectByPosition(posicao))
      return false;
   bool completo = true;
   double precoEntrada = 0, custoEntrada = 0;
   datetime entrada = 0;
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
     {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0)
         continue;
      datetime hora = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
      if(HistoryDealGetInteger(deal, DEAL_ENTRY) == DEAL_ENTRY_IN)
        {
         precoEntrada = HistoryDealGetDouble(deal, DEAL_PRICE);
         custoEntrada += HistoryDealGetDouble(deal, DEAL_COMMISSION);
         entrada = hora;
         continue;
        }
      double resultado = HistoryDealGetDouble(deal, DEAL_PROFIT) + HistoryDealGetDouble(deal, DEAL_SWAP) +
                         HistoryDealGetDouble(deal, DEAL_COMMISSION) + custoEntrada;
      custoEntrada = 0;
      string quando = TimeToString(hora, TIME_DATE | TIME_SECONDS);
      string numero = ";" + IntegerToString(posicao) + ";";
      bool gravada = false;
      for(int k = ArraySize(gravadas) - 1; k >= 0 && !gravada; k--)
         gravada = StringFind(gravadas[k], quando) == 0 && StringFind(gravadas[k], numero) > 0;
      if(gravada)
         continue;
      long motivo = HistoryDealGetInteger(deal, DEAL_REASON);
      string porque = "a mercado";
      if(motivo == DEAL_REASON_TP)
         porque = "alvo";
      else if(motivo == DEAL_REASON_SL)
         porque = "stop";
      else if(!NoTestador() && (motivo == DEAL_REASON_CLIENT || motivo == DEAL_REASON_MOBILE || motivo == DEAL_REASON_WEB))
         porque = "a mao";
      string lado = HistoryDealGetInteger(deal, DEAL_TYPE) == DEAL_TYPE_SELL ? "compra" : "venda";  // a saida e o contrario
      string linha = quando + ";" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ";" +
                     (NoTestador() ? "testador" : "demo") + ";" + NomeRegra() + numero + lado + ";" +
                     DoubleToString(HistoryDealGetDouble(deal, DEAL_VOLUME), 2) + ";" + DoubleToString(precoEntrada, _Digits) +
                     ";" + DoubleToString(HistoryDealGetDouble(deal, DEAL_PRICE), _Digits) + ";" +
                     DoubleToString(resultado, 2) + ";" + porque + ";" + IntegerToString((long)((hora - entrada) / 60)) + ";" +
                     DoubleToString(AlvoDolares, 2) + ";" + DoubleToString(StopDolares, 2) + ";" + Ajustes();
      if(!Registrar(linha))
         completo = false;
     }
   return completo;
  }

// Na demo, o relatorio sai do historico da conta. Assim entra tambem o que nao passa pelo robo: o stop ou o alvo
// que a corretora executa com o MetaTrader 5 fechado, a posicao que voce fecha a mao e o que nao deu para gravar
// na hora porque o arquivo estava aberto em outro programa.
void CompletarRelatorio()
  {
   if(!HistorySelect(0, TimeCurrent() + 86400) || HistoryDealsTotal() == g_negocios)
      return;                        // nada de novo desde a ultima vez
   string gravadas[];
   if(!LerRelatorio(gravadas))
      return;
   long posicoes[];
   int n = 0, total = HistoryDealsTotal();
   ArrayResize(posicoes, total);
   for(int i = 0; i < total; i++)
     {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0 || HistoryDealGetInteger(deal, DEAL_ENTRY) != DEAL_ENTRY_IN ||
         HistoryDealGetInteger(deal, DEAL_MAGIC) != NumeroMagico || HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol)
         continue;
      posicoes[n] = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      n++;
     }
   bool completo = true;
   for(int i = 0; i < n; i++)
      if(!GravarPosicao(posicoes[i], gravadas))
         completo = false;
   if(completo)
      g_negocios = total;
  }

void AbrirRelatorio()
  {
   if(NoTestador() && MQLInfoInteger(MQL_OPTIMIZATION) == 0)
      FileDelete(NomeDoRelatorio(), FILE_COMMON);  // cada teste comeca um relatorio novo; o da demo so cresce
  }

// Sessoes de ontem, hoje e amanha (horario do servidor), juntando as que encostam; devolve a que contem 'agora'.
bool SessaoAtual(const datetime agora, datetime &inicio, datetime &fim)
  {
   MqlDateTime d;
   TimeToStruct(agora, d);
   datetime meiaNoite = agora - (d.hour * 3600 + d.min * 60 + d.sec);
   datetime ini[30];
   datetime fin[30];
   int n = 0;
   for(int dia = -1; dia <= 1; dia++)
     {
      datetime base = meiaNoite + dia * 86400;
      int semana = (d.day_of_week + dia + 7) % 7;
      for(int s = 0; s < 10 && n < 30; s++)
        {
         datetime de = 0, ate = 0;
         if(!SymbolInfoSessionTrade(_Symbol, (ENUM_DAY_OF_WEEK)semana, s, de, ate))
            break;
         ini[n] = base + (long)de;
         fin[n] = base + (long)ate;
         n++;
        }
     }
   for(int i = 0; i < n; i++)
     {
      datetime a = ini[i], b = fin[i];
      bool mudou = true;
      while(mudou)
        {
         mudou = false;
         for(int j = 0; j < n; j++)
           {
            if(ini[j] >= b && ini[j] <= b + 120 && fin[j] > b) { b = fin[j]; mudou = true; }
            if(fin[j] <= a && fin[j] >= a - 120 && ini[j] < a) { a = ini[j]; mudou = true; }
           }
        }
      if(agora >= a && agora < b)
        {
         inicio = a;
         fim = b;
         return true;
        }
     }
   return false;
  }

void ResumoDoDia(Dia &d)
  {
   d.operacoes = 0;
   d.perdas = 0;
   d.resultado = 0.0;
   datetime agora = TimeCurrent();
   MqlDateTime t;
   TimeToStruct(agora, t);
   datetime inicio = agora - (t.hour * 3600 + t.min * 60 + t.sec);
   if(!HistorySelect(inicio, agora + 60))
      return;
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; i++)
     {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0 || HistoryDealGetInteger(deal, DEAL_MAGIC) != NumeroMagico ||
         HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol)
         continue;
      double r = HistoryDealGetDouble(deal, DEAL_PROFIT) + HistoryDealGetDouble(deal, DEAL_SWAP) +
                 HistoryDealGetDouble(deal, DEAL_COMMISSION);
      d.resultado += r;
      if(HistoryDealGetInteger(deal, DEAL_ENTRY) == DEAL_ENTRY_OUT)
        {
         d.operacoes++;
         if(r < 0)
            d.perdas++;
        }
     }
  }

ulong MinhaPosicao()
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == NumeroMagico)
         return ticket;
     }
   return 0;
  }

void Mostrar()
  {
   Dia d;
   ResumoDoDia(d);
   string modo = "sem conta demo";
   if(NoTestador())
      modo = "TESTADOR";
   else if(ContaPermitida())
      modo = "DEMO";
   Comment("OURO_Scalper8 (" + modo + ") - regra: " + NomeRegra() + " - alvo US$ " + DoubleToString(AlvoDolares, 2) +
           ", stop US$ " + DoubleToString(StopDolares, 2) + "\n" +
           "Hoje: " + IntegerToString(d.operacoes) + " operacoes, " + IntegerToString(d.perdas) + " no prejuizo, resultado " +
           DoubleToString(d.resultado, 2) + "\n" + g_situacao + "\n" +
           "NAO APROVADO: no estudo nenhuma regra deu lucro depois do spread. Use so para testar.");
  }

bool PodeEntrar(string &motivo)
  {
   if(!NoTestador() && (!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED)))
     {
      motivo = "Parado: ligue o botao Algo Trading do MetaTrader 5.";
      return false;
     }
   if(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT) != "USD")
     {
      motivo = "Aguardando os dados do simbolo.";
      return false;
     }
   Dia d;
   ResumoDoDia(d);
   if(d.operacoes >= MaxOperacoesDia)
     {
      motivo = "Parado hoje: chegou ao limite de " + IntegerToString(MaxOperacoesDia) + " operacoes.";
      return false;
     }
   if(d.perdas >= MaxPerdasDia)
     {
      motivo = "Parado hoje: " + IntegerToString(d.perdas) + " operacoes no prejuizo.";
      return false;
     }
   if(PerdaMaximaDia > 0 && d.resultado <= -PerdaMaximaDia)
     {
      motivo = "Parado hoje: perda do dia chegou ao limite.";
      return false;
     }
   MqlTick tk;
   if(!SymbolInfoTick(_Symbol, tk) || tk.bid <= 0 || tk.ask <= 0)
     {
      motivo = "Aguardando preco.";
      return false;
     }
   if(tk.ask - tk.bid > SpreadMaximo)
     {
      motivo = "Spread alto agora (" + DoubleToString(tk.ask - tk.bid, 2) + "): sem entrada.";
      return false;
     }
   datetime inicio = 0, fim = 0, agora = TimeCurrent();
   if(!SessaoAtual(agora, inicio, fim))
     {
      motivo = "Fora do horario de negociacao.";
      return false;
     }
   if(agora - inicio < MinutosAposAbertura * 60 || fim - agora < MinutosAntesDoFim * 60)
     {
      motivo = "Perto da pausa diaria: sem entrada.";
      return false;
     }
   motivo = "Procurando entrada.";
   return true;
  }

// Desvio e tipo de preenchimento vem dos dados do simbolo: ajusta logo antes de cada ordem.
void AjustarOrdem()
  {
   double ponto = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   g_trade.SetDeviationInPoints(ponto > 0 ? (ulong)MathRound(0.30 / ponto) : 30);   // ate US$ 0,30 de desvio
   g_trade.SetTypeFillingBySymbol(_Symbol);
  }

void Fechar(const ulong ticket, const string porque)
  {
   AjustarOrdem();
   if(!g_trade.PositionClose(ticket))
      Print("OURO_Scalper8: nao consegui fechar a posicao ", ticket, " (", porque, "): ", g_trade.ResultRetcodeDescription());
  }

void CuidarDaPosicao(const ulong ticket)
  {
   if(!PositionSelectByTicket(ticket))
      return;
   datetime agora = TimeCurrent();
   datetime aberta = (datetime)PositionGetInteger(POSITION_TIME);
   if(agora - aberta >= TempoMaximoMin * 60)
     {
      Fechar(ticket, "tempo maximo");
      return;
     }
   datetime inicio = 0, fim = 0;
   if(SessaoAtual(agora, inicio, fim) && fim - agora <= FecharAntesDoFimMin * 60)
      Fechar(ticket, "pausa do mercado");
  }

bool LerUm(const int handle, const int buffer, const int deslocamento, double &valor)
  {
   double b[];
   if(CopyBuffer(handle, buffer, deslocamento, 1, b) != 1)
      return false;
   valor = b[0];
   return valor != EMPTY_VALUE;
  }

bool LerVelas(Velas &v)
  {
   int n = CandlesRompimento;
   MqlRates r[];
   if(CopyRates(_Symbol, PERIOD_M1, 1, n + 1, r) != n + 1)
      return false;
   int u = n;                        // r[u] = candle que acabou de fechar; r[0..u-1] = os N antes dele
   v.c = r[u].close;
   v.h = r[u].high;
   v.l = r[u].low;
   v.hAnt = r[u - 1].high;
   v.lAnt = r[u - 1].low;
   v.maxN = r[0].high;
   v.minN = r[0].low;
   for(int i = 1; i < u; i++)
     {
      if(r[i].high > v.maxN)
         v.maxN = r[i].high;
      if(r[i].low < v.minN)
         v.minN = r[i].low;
     }
   return LerUm(g_hEma200, 0, 1, v.ema200) && LerUm(g_hEma200, 0, 16, v.ema200Ant) &&
          LerUm(g_hEmaRecuo, 0, 1, v.emaRecuo) && LerUm(g_hBandas, 1, 1, v.bandaSup) &&
          LerUm(g_hBandas, 2, 1, v.bandaInf) && LerUm(g_hAtr, 0, 2, v.atrAnt);
  }

void Entrar(const int lado)
  {
   if(!ContaPermitida())                        // segunda trava, logo antes de qualquer ordem
      return;
   double lote = LoteValido();
   MqlTick tk;
   if(lote <= 0 || !SymbolInfoTick(_Symbol, tk))
      return;
   double sl, tp;
   if(lado > 0)
     {
      sl = NormalizarPreco(tk.ask - StopDolares);
      tp = NormalizarPreco(tk.ask + AlvoDolares);
     }
   else
     {
      sl = NormalizarPreco(tk.bid + StopDolares);
      tp = NormalizarPreco(tk.bid - AlvoDolares);
     }
   double minimo = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   if(StopDolares <= minimo || AlvoDolares <= minimo)
     {
      g_situacao = "Stop ou alvo menor que a distancia minima da corretora: sem entrada.";
      return;
     }
   AjustarOrdem();
   bool ok;
   if(lado > 0)
      ok = g_trade.Buy(lote, _Symbol, 0.0, sl, tp, "OURO_Scalper8");
   else
      ok = g_trade.Sell(lote, _Symbol, 0.0, sl, tp, "OURO_Scalper8");
   uint rc = g_trade.ResultRetcode();
   if(!ok || (rc != TRADE_RETCODE_DONE && rc != TRADE_RETCODE_PLACED))
     {
      g_situacao = "A corretora recusou a ordem: " + g_trade.ResultRetcodeDescription();
      Print("OURO_Scalper8: ", g_situacao);
     }
   else
      g_situacao = (lado > 0 ? "Comprou " : "Vendeu ") + DoubleToString(lote, 2) + " lote.";
  }

int OnInit()
  {
   g_avisouConta = false;
   g_negocios = -1;
   // Recusar aqui tira o robo do grafico. So recusa a conta que ja da para ver que nao e demo; com o MetaTrader 5
   // ainda conectando, o robo fica no grafico esperando, e OnTick() e Entrar() continuam barrando qualquer ordem.
   if(ContaIdentificada() && !ContaPermitida())
     {
      Alert("OURO_Scalper8: este robo so opera no Testador de Estrategia e em conta DEMO. ",
            "Nesta conta ele nao faz nada. Para testar, entre numa conta demo.");
      return INIT_FAILED;
     }
   if(!SimboloDeOuro())
     {
      Alert("OURO_Scalper8: coloque o robo num grafico do ouro (GOLD ou XAUUSD).");
      return INIT_FAILED;
     }
   if(AlvoDolares <= 0 || StopDolares <= 0 || TempoMaximoMin < 1 || CandlesRompimento < 2 || PeriodoEmaRecuo < 2 ||
      DesviosBollinger <= 0 || MultiploExplosivo <= 0 || Lote < 0 || MaxOperacoesDia < 1 || MaxPerdasDia < 1 ||
      PerdaMaximaDia < 0 || SpreadMaximo <= 0 || MinutosAposAbertura < 0 || MinutosAntesDoFim < 0 ||
      FecharAntesDoFimMin < 0 || NumeroMagico <= 0)
     {
      Alert("OURO_Scalper8: algum parametro esta zerado ou negativo. Confira a aba Parametros.");
      return INIT_PARAMETERS_INCORRECT;
     }
   g_hEma200   = iMA(_Symbol, PERIOD_M1, 200, 0, MODE_EMA, PRICE_CLOSE);
   g_hEmaRecuo = iMA(_Symbol, PERIOD_M1, PeriodoEmaRecuo, 0, MODE_EMA, PRICE_CLOSE);
   g_hBandas   = iBands(_Symbol, PERIOD_M1, 20, 0, DesviosBollinger, PRICE_CLOSE);
   g_hAtr      = iATR(_Symbol, PERIOD_M1, 60);
   if(g_hEma200 == INVALID_HANDLE || g_hEmaRecuo == INVALID_HANDLE || g_hBandas == INVALID_HANDLE || g_hAtr == INVALID_HANDLE)
     {
      Alert("OURO_Scalper8: nao consegui criar os indicadores (erro ", GetLastError(), ").");
      return INIT_FAILED;
     }
   g_trade.SetExpertMagicNumber((ulong)NumeroMagico);
   AbrirRelatorio();
   g_situacao = ContaPermitida() ? "Procurando entrada." : "Aguardando o MetaTrader 5 conectar na conta.";
   Mostrar();
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   IndicatorRelease(g_hEma200);
   IndicatorRelease(g_hEmaRecuo);
   IndicatorRelease(g_hBandas);
   IndicatorRelease(g_hAtr);
   Comment("");
  }

void OnTick()
  {
   if(!ContaPermitida())
     {
      if(ContaIdentificada() && !g_avisouConta)
        {
         Alert("OURO_Scalper8: esta conta nao e DEMO. O robo nao vai operar.");
         g_avisouConta = true;
         g_situacao = "Parado: esta conta nao e demo.";
         Mostrar();
        }
      return;
     }
   ulong ticket = MinhaPosicao();
   if(ticket > 0)
      CuidarDaPosicao(ticket);
   datetime candle = iTime(_Symbol, PERIOD_M1, 0);
   if(candle == 0 || candle == g_ultimoCandle)
      return;
   g_ultimoCandle = candle;          // decide uma vez por candle de M1 fechado
   if(!NoTestador())
      CompletarRelatorio();
   if(MinhaPosicao() > 0)
     {
      Mostrar();
      return;
     }
   string motivo = "";
   if(PodeEntrar(motivo))
     {
      Velas v;
      if(LerVelas(v))
        {
         int lado = Sinal(Regra, v, FiltroTendencia, MultiploExplosivo);
         if(lado != 0)
            Entrar(lado);
         else
            g_situacao = motivo;
        }
      else
         g_situacao = "Aguardando os indicadores (historico de M1).";
     }
   else
      g_situacao = motivo;
   Mostrar();
  }

// Grava cada operacao encerrada no relatorio (pasta Common\Files do MetaTrader 5), que o painel le.
void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD || trans.deal == 0 || !ContaPermitida())
      return;
   if(!NoTestador())
     {
      CompletarRelatorio();
      return;
     }
   if(!HistoryDealSelect(trans.deal) || HistoryDealGetInteger(trans.deal, DEAL_MAGIC) != NumeroMagico ||
      HistoryDealGetInteger(trans.deal, DEAL_ENTRY) != DEAL_ENTRY_OUT)
      return;
   string nenhuma[];
   GravarPosicao(HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID), nenhuma);
  }
