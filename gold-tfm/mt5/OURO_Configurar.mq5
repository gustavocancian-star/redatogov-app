//+------------------------------------------------------------------+
//|                                              OURO_Configurar.mq5 |
//|  Gold TFM - monta os graficos do ouro para acompanhamento:       |
//|  M1, M5, M15, H1 e H4 em candles, com medias (EMA 20/50/200),    |
//|  volume, linhas de compra e venda e, no grafico principal (M5),  |
//|  RSI 14 e ATR 14. Salva os modelos OURO-ANALISE e OURO-LIMPO.    |
//|                                                                  |
//|  Padrao de cores (todos os graficos, modelos e graficos novos):  |
//|  fundo branco, textos e eixos quase pretos, grade desligada,     |
//|  candles de alta azuis e de baixa pretos (corpo, pavio e borda). |
//|  O modelo "default" (usado em todo grafico novo) passa a ter     |
//|  esse padrao; o anterior fica guardado como "default-original".  |
//|                                                                  |
//|  Somente visualizacao: este script NAO envia ordens, NAO liga    |
//|  robos e NAO altera nada da conta.                               |
//|                                                                  |
//|  Dois jeitos de usar:                                            |
//|  1) dois cliques nele no Navegador do MetaTrader 5;              |
//|  2) pelo CONFIGURAR_GRAFICOS.bat (ou CONFIGURAR_MT5.bat), que    |
//|     abre o MetaTrader 5 ja mandando rodar este script. Ai ele le |
//|     o pedido em                                                  |
//|     MQL5\Files\GoldTFM\pedido.txt e grava o que fez em           |
//|     MQL5\Files\GoldTFM\configuracao.txt (so esses dois arquivos).|
//+------------------------------------------------------------------+
#property copyright "Gold TFM"
#property version   "1.20"
#property description "Monta os graficos do ouro (M1, M5, M15, H1, H4) com candles, medias, RSI, ATR e volume."
#property description "Fundo branco, candles azuis (alta) e pretos (baixa). Salva os modelos OURO-ANALISE,"
#property description "OURO-LIMPO e o padrao dos graficos novos. Nao negocia."

input string InpSymbol = "";     // Simbolo do ouro (vazio = detectar sozinho)
input bool   InpMarks  = false;  // Incluir as marcacoes do painel Gold TFM (o CONFIGURAR_MT5 liga)
input bool   InpReuse  = true;   // Reaproveitar graficos do ouro ja abertos

#define REQ_FILE    "GoldTFM\\pedido.txt"
#define RES_FILE    "GoldTFM\\configuracao.txt"
#define REQ_MAX_AGE 900
#define TEMP_PERIOD PERIOD_M2
#define TPL_PERIOD  PERIOD_M3          // grafico provisorio usado so para gravar o modelo padrao
#define TPL_BACKUP  "default-original" // copia do modelo padrao que existia antes

// padrao de cores: fundo claro e uniforme, candles azuis (alta) e pretos (baixa), textos escuros
#define COR_FUNDO   C'255,255,255'
#define COR_TEXTO   C'20,20,20'
#define COR_GRADE   C'235,235,235'
#define COR_ALTA    C'0,90,230'
#define COR_BAIXA   C'0,0,0'
#define COR_DOJI    C'90,90,90'
#define COR_VOLUME  C'180,180,180'
#define COR_BID     C'110,110,110'
#define COR_ASK     C'205,85,85'
#define COR_STOP    C'210,120,0'

bool   g_auto = false;         // chamado pelo configurador (ha um pedido recente)
bool   g_close_self = false;   // o configurador abriu um grafico provisorio so para rodar o script
bool   g_marks = false;        // incluir o indicador de marcacoes do painel (o pedido pode ligar)
string g_token = "";
string g_req_symbol = "";
string g_temp_symbol = "";     // simbolo do grafico provisorio (pode nao ser o ouro)
long   g_tpl_chart = -1;       // grafico provisorio do modelo padrao (fica fora da contagem)

//+------------------------------------------------------------------+
//| Tira espacos e quebras de linha do fim do texto.                 |
//+------------------------------------------------------------------+
string Trim(const string s)
  {
   int n = StringLen(s);
   while(n > 0)
     {
      ushort ch = StringGetCharacter(s, n - 1);
      if(ch != 13 && ch != 10 && ch != 32 && ch != 9)
         break;
      n--;
     }
   if(n <= 0)
      return("");
   return(StringSubstr(s, 0, n));
  }

//+------------------------------------------------------------------+
//| Pedido do configurador (se houver e for recente).                |
//+------------------------------------------------------------------+
void ReadRequest()
  {
   if(!FileIsExist(REQ_FILE))
      return;
   int h = FileOpen(REQ_FILE, FILE_READ | FILE_TXT | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE);
   if(h == INVALID_HANDLE)
      return;
   long   utc = 0;
   string token = "";
   string sym = "";
   string tempSym = "";
   string marks = "";
   bool   closeSelf = false;
   ushort sep = StringGetCharacter(";", 0);
   string f[];
   while(!FileIsEnding(h))
     {
      string line = Trim(FileReadString(h));
      if(StringSplit(line, sep, f) < 2)
         continue;
      if(f[0] == "token")
         token = f[1];
      if(f[0] == "utc")
         utc = StringToInteger(f[1]);
      if(f[0] == "simbolo")
         sym = f[1];
      if(f[0] == "fechar")
         closeSelf = (f[1] == "1");
      if(f[0] == "provisorio")
         tempSym = f[1];
      if(f[0] == "marcacoes")
         marks = f[1];
     }
   FileClose(h);
   FileDelete(REQ_FILE);                         // vale uma vez so
   long age = (long)TimeGMT() - utc;
   if(token == "" || age < -REQ_MAX_AGE || age > REQ_MAX_AGE)
      return;                                    // pedido velho: age como se fosse aberto a mao
   g_auto = true;
   g_token = token;
   g_req_symbol = sym;
   g_close_self = closeSelf;
   g_temp_symbol = tempSym;
   if(g_temp_symbol == "")
      g_temp_symbol = sym;
   if(marks != "")
      g_marks = (marks == "1");
  }

//+------------------------------------------------------------------+
//| Nota de um simbolo: 1000 = nao e o ouro em dolar; menor = melhor.|
//+------------------------------------------------------------------+
int GoldScore(const string name)
  {
   string up = name;
   StringToUpper(up);
   if(StringFind(up, "XAU") < 0 && StringFind(up, "GOLD") < 0)
      return(1000);
   if(StringFind(up, "EUR") >= 0 || StringFind(up, "AUD") >= 0 || StringFind(up, "GBP") >= 0 ||
      StringFind(up, "CHF") >= 0 || StringFind(up, "JPY") >= 0 || StringFind(up, "CNH") >= 0 ||
      StringFind(up, "SGD") >= 0 || StringFind(up, "TRY") >= 0 || StringFind(up, "XAG") >= 0 ||
      StringFind(up, "SILVER") >= 0 || StringFind(up, "MINER") >= 0 || StringFind(up, "ETF") >= 0)
      return(1000);
   string profit = SymbolInfoString(name, SYMBOL_CURRENCY_PROFIT);
   if(profit != "USD" && profit != "")
      return(1000);
   if(up == "XAUUSD")
      return(0);
   if(up == "GOLD")
      return(1);
   if(StringFind(up, "XAUUSD") == 0)
      return(2);
   if(StringFind(up, "GOLD") == 0)
      return(3);
   return(6);
  }

//+------------------------------------------------------------------+
//| Acha o ouro em dolar na lista da corretora (XAUUSD, GOLD, ...).  |
//+------------------------------------------------------------------+
string GoldSymbol()
  {
   if(InpSymbol != "")
     {
      if(SymbolSelect(InpSymbol, true))
         return(InpSymbol);
      Print("OURO_Configurar: o simbolo informado nao existe: ", InpSymbol);
      return("");
     }
   if(g_req_symbol != "" && SymbolSelect(g_req_symbol, true))
      return(g_req_symbol);                      // o mesmo simbolo que o painel Gold TFM usa
   if(GoldScore(_Symbol) < 1000)
      return(_Symbol);                           // o grafico em que o script foi solto ja e o do ouro
   string best = "";
   int bestScore = 1000;
   int total = SymbolsTotal(false);
   for(int i = 0; i < total; i++)
     {
      string name = SymbolName(i, false);
      int score = GoldScore(name);
      if(score >= 1000)
         continue;
      if(score < bestScore || (score == bestScore && StringLen(name) < StringLen(best)))
        {
         bestScore = score;
         best = name;
        }
     }
   if(best != "")
      SymbolSelect(best, true);
   return(best);
  }

//+------------------------------------------------------------------+
//| Procura um grafico ja aberto desse simbolo e periodo.            |
//+------------------------------------------------------------------+
long FindChart(const string sym, const ENUM_TIMEFRAMES tf)
  {
   long id = ChartFirst();
   while(id >= 0)
     {
      if(ChartSymbol(id) == sym && ChartPeriod(id) == tf)
         return(id);
      id = ChartNext(id);
     }
   return(-1);
  }

//+------------------------------------------------------------------+
//| Cores do padrao. Pavio e borda acompanham o corpo de cada candle:|
//| CHART_COLOR_CHART_UP e CHART_COLOR_CHART_DOWN pintam pavios e    |
//| bordas; CANDLE_BULL e CANDLE_BEAR, os corpos.                    |
//+------------------------------------------------------------------+
void ApplyColors(const long id)
  {
   ChartSetInteger(id, CHART_SHOW_GRID, false);
   ChartSetInteger(id, CHART_COLOR_BACKGROUND,  COR_FUNDO);
   ChartSetInteger(id, CHART_COLOR_FOREGROUND,  COR_TEXTO);
   ChartSetInteger(id, CHART_COLOR_GRID,        COR_GRADE);
   ChartSetInteger(id, CHART_COLOR_CHART_UP,    COR_ALTA);
   ChartSetInteger(id, CHART_COLOR_CANDLE_BULL, COR_ALTA);
   ChartSetInteger(id, CHART_COLOR_CHART_DOWN,  COR_BAIXA);
   ChartSetInteger(id, CHART_COLOR_CANDLE_BEAR, COR_BAIXA);
   ChartSetInteger(id, CHART_COLOR_CHART_LINE,  COR_DOJI);
   ChartSetInteger(id, CHART_COLOR_VOLUME,      COR_VOLUME);
   ChartSetInteger(id, CHART_COLOR_BID,         COR_BID);
   ChartSetInteger(id, CHART_COLOR_ASK,         COR_ASK);
   ChartSetInteger(id, CHART_COLOR_LAST,        COR_BID);
   ChartSetInteger(id, CHART_COLOR_STOP_LEVEL,  COR_STOP);
  }

//+------------------------------------------------------------------+
//| Aparencia: candles, volume, compra/venda e as cores do padrao.   |
//+------------------------------------------------------------------+
void Style(const long id)
  {
   ChartSetInteger(id, CHART_MODE, CHART_CANDLES);
   ChartSetInteger(id, CHART_SHOW_VOLUMES, CHART_VOLUME_TICK);
   ChartSetInteger(id, CHART_SHOW_BID_LINE, true);
   ChartSetInteger(id, CHART_SHOW_ASK_LINE, true);
   ChartSetInteger(id, CHART_SHOW_PERIOD_SEP, true);
   ChartSetInteger(id, CHART_SHOW_OHLC, true);
   ChartSetInteger(id, CHART_SHOW_ONE_CLICK, false);
   ChartSetInteger(id, CHART_SHOW_OBJECT_DESCR, true);
   ChartSetInteger(id, CHART_SHIFT, true);
   ChartSetDouble(id, CHART_SHIFT_SIZE, 18.0);
   ChartSetInteger(id, CHART_AUTOSCROLL, true);
   ChartSetInteger(id, CHART_SCALE, 3);
   ApplyColors(id);
  }

//+------------------------------------------------------------------+
//| Numero de janelas do grafico (a consulta espera os comandos      |
//| anteriores terminarem).                                          |
//+------------------------------------------------------------------+
int ChartWindows(const long id)
  {
   return((int)ChartGetInteger(id, CHART_WINDOWS_TOTAL));
  }

//+------------------------------------------------------------------+
//| Os outros graficos abertos ficam com as mesmas cores. -> quantos.|
//+------------------------------------------------------------------+
int RecolorOthers(const string sym, const long skip)
  {
   int n = 0;
   long id = ChartFirst();
   while(id >= 0)
     {
      if(id != skip && id != g_tpl_chart)
        {
         bool ours = false;
         if(ChartSymbol(id) == sym)
           {
            ENUM_TIMEFRAMES p = ChartPeriod(id);
            ours = (p == PERIOD_M1 || p == PERIOD_M5 || p == PERIOD_M15 || p == PERIOD_H1 || p == PERIOD_H4);
           }
         if(!ours)
           {
            ApplyColors(id);
            ChartRedraw(id);
            n++;
           }
        }
      id = ChartNext(id);
     }
   return(n);
  }

//+------------------------------------------------------------------+
//| Modelo "default": o MetaTrader 5 o aplica em todo grafico novo.  |
//| Antes de troca-lo, guarda o atual como default-original (se ele  |
//| ja esta no padrao, a copia de antes e mantida). -> gravou?       |
//+------------------------------------------------------------------+
bool SaveDefaultTemplate(const string sym, string &backup)
  {
   backup = "falhou";
   ResetLastError();
   long tmp = ChartOpen(sym, TPL_PERIOD);
   if(tmp <= 0)
     {
      Print("OURO_Configurar: nao consegui abrir o grafico provisorio do modelo padrao. Erro ", GetLastError());
      return(false);
     }
   g_tpl_chart = tmp;
   ChartWindows(tmp);                            // o grafico novo ja veio com o modelo padrao atual
   bool already = ((color)ChartGetInteger(tmp, CHART_COLOR_BACKGROUND) == COR_FUNDO &&
                   (color)ChartGetInteger(tmp, CHART_COLOR_CANDLE_BULL) == COR_ALTA &&
                   (color)ChartGetInteger(tmp, CHART_COLOR_CANDLE_BEAR) == COR_BAIXA);
   if(already)
      backup = "existente";
   else
      if(ChartSaveTemplate(tmp, TPL_BACKUP))
         backup = "nova";
   bool saved = false;
   if(backup != "falhou")                        // sem a copia, o modelo padrao de antes nao e trocado
     {
      Style(tmp);
      ChartRedraw(tmp);
      ChartWindows(tmp);
      saved = ChartSaveTemplate(tmp, "default");
      if(!saved)
         Print("OURO_Configurar: nao consegui salvar o modelo padrao. Erro ", GetLastError());
     }
   else
      Print("OURO_Configurar: nao consegui guardar a copia do modelo padrao; ele nao foi trocado. Erro ", GetLastError());
   ChartClose(tmp);                              // fecha o grafico provisorio que este script abriu
   return(saved);
  }

//+------------------------------------------------------------------+
//| O grafico ja tem um indicador cujo nome comeca com este texto?   |
//+------------------------------------------------------------------+
bool HasIndicator(const long id, const string prefix)
  {
   int wins = ChartWindows(id);
   for(int w = 0; w < wins; w++)
     {
      int n = ChartIndicatorsTotal(id, w);
      for(int k = 0; k < n; k++)
         if(StringFind(ChartIndicatorName(id, w, k), prefix) == 0)
            return(true);
     }
   return(false);
  }

//+------------------------------------------------------------------+
//| Poe um indicador numa janela nova, abaixo do grafico.            |
//+------------------------------------------------------------------+
bool AddSubWindow(const long id, const int handle)
  {
   if(handle == INVALID_HANDLE)
      return(false);
   int before = ChartWindows(id);
   ResetLastError();
   if(!ChartIndicatorAdd(id, before, handle))
     {
      Print("OURO_Configurar: nao consegui adicionar um indicador em janela separada. Erro ", GetLastError());
      return(false);
     }
   for(int k = 0; k < 40 && ChartWindows(id) <= before; k++)
      Sleep(50);                                 // espera a janela nova existir (ate 2 s)
   return(true);
  }

//+------------------------------------------------------------------+
//| Medias (em todos) e RSI + ATR (so no grafico principal).         |
//+------------------------------------------------------------------+
void AddBase(const long id, const string sym, const ENUM_TIMEFRAMES tf, const bool full, bool &okMa, bool &okSub)
  {
   okMa = false;
   okSub = false;
   if(HasIndicator(id, "OURO Medias"))
      ChartIndicatorDelete(id, 0, "OURO Medias");
   if(HasIndicator(id, "OURO Marcacoes"))
      ChartIndicatorDelete(id, 0, "OURO Marcacoes");
   ChartWindows(id);
   ResetLastError();
   int hMa = iCustom(sym, tf, "GoldTFM\\OURO_Medias");
   if(hMa == INVALID_HANDLE)
      Print("OURO_Configurar: indicador GoldTFM\\OURO_Medias nao encontrado (compile-o no MetaEditor). Erro ", GetLastError());
   else
     {
      okMa = ChartIndicatorAdd(id, 0, hMa);
      if(!okMa)
         Print("OURO_Configurar: nao consegui adicionar as medias. Erro ", GetLastError());
     }
   if(full)
     {
      bool rsi = HasIndicator(id, "RSI(");
      if(!rsi)
         rsi = AddSubWindow(id, iRSI(sym, tf, 14, PRICE_CLOSE));
      bool atr = HasIndicator(id, "ATR(");
      if(!atr)
         atr = AddSubWindow(id, iATR(sym, tf, 14));
      okSub = (rsi && atr);
     }
  }

//+------------------------------------------------------------------+
//| Marcacoes calculadas pelo painel Gold TFM.                       |
//+------------------------------------------------------------------+
bool AddMarks(const long id, const string sym, const ENUM_TIMEFRAMES tf)
  {
   if(!g_marks)
      return(false);
   ResetLastError();
   int hMk = iCustom(sym, tf, "GoldTFM\\OURO_Marcacoes");
   if(hMk == INVALID_HANDLE)
     {
      Print("OURO_Configurar: indicador GoldTFM\\OURO_Marcacoes nao encontrado (compile-o no MetaEditor). Erro ", GetLastError());
      return(false);
     }
   return(ChartIndicatorAdd(id, 0, hMk));
  }

//+------------------------------------------------------------------+
//| Conta ao configurador o que foi feito (MQL5\Files\GoldTFM).      |
//+------------------------------------------------------------------+
void WriteResult(const bool ok, const string note, const string sym, const string done, const string failed,
                 const int opened, const int nMa, const int nMk, const bool sub, const bool tplMain,
                 const bool tplClean, const int others, const bool tplDefault, const string backup)
  {
   ResetLastError();
   int h = FileOpen(RES_FILE, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
     {
      Print("OURO_Configurar: nao consegui gravar MQL5\\Files\\", RES_FILE, ". Erro ", GetLastError());
      return;
     }
   string t = "#GoldTFM-resultado;1\r\n";
   t += "token;" + g_token + "\r\n";
   t += "utc;" + IntegerToString((long)TimeGMT()) + "\r\n";
   t += "ok;" + (ok ? "1" : "0") + "\r\n";
   t += "nota;" + note + "\r\n";
   t += "automatico;" + (g_auto ? "1" : "0") + "\r\n";
   t += "simbolo;" + sym + "\r\n";
   t += "graficos;" + done + "\r\n";
   t += "falhas;" + failed + "\r\n";
   t += "novos;" + IntegerToString(opened) + "\r\n";
   t += "medias;" + IntegerToString(nMa) + "\r\n";
   t += "marcacoes;" + IntegerToString(nMk) + "\r\n";
   t += "rsi_atr;" + (sub ? "1" : "0") + "\r\n";
   t += "modelo_analise;" + (tplMain ? "1" : "0") + "\r\n";
   t += "modelo_limpo;" + (tplClean ? "1" : "0") + "\r\n";
   t += "outros_graficos;" + IntegerToString(others) + "\r\n";
   t += "modelo_padrao;" + (tplDefault ? "1" : "0") + "\r\n";
   t += "copia_padrao;" + backup + "\r\n";
   t += "build;" + IntegerToString(TerminalInfoInteger(TERMINAL_BUILD)) + "\r\n";
   t += "#END\r\n";
   FileWriteString(h, t);
   FileClose(h);
  }

//+------------------------------------------------------------------+
void OnStart()
  {
   g_marks = InpMarks;
   ReadRequest();
   string sym = GoldSymbol();
   if(sym == "")
     {
      string why = "nao encontrei o ouro (XAUUSD ou GOLD) na lista de simbolos da corretora";
      WriteResult(false, why, "", "", "", 0, 0, 0, false, false, false, 0, false, "");
      if(g_auto)
         Print("OURO_Configurar: ", why);
      else
         Alert("OURO_Configurar: " + why + ". Abra um grafico do ouro e de dois cliques no script com ele selecionado.");
      return;
     }
   // o grafico provisorio aberto pelo configurador (em M2) nao entra na conta e e fechado no fim
   bool temp = (g_auto && g_close_self && _Symbol == g_temp_symbol && _Period == TEMP_PERIOD);
   string backup = "";
   bool savedDefault = SaveDefaultTemplate(sym, backup);   // primeiro: os graficos abertos depois ja nascem no padrao
   ENUM_TIMEFRAMES tfs[5] = {PERIOD_M5, PERIOD_M1, PERIOD_M15, PERIOD_H1, PERIOD_H4};
   string names[5] = {"M5", "M1", "M15", "H1", "H4"};
   long mainId = -1;
   int  opened = 0;
   int  nMa = 0;
   int  nMk = 0;
   bool sub = false;
   bool savedMain = false;
   bool savedClean = false;
   string done = "";
   string failed = "";
   for(int i = 0; i < 5; i++)
     {
      long id = -1;
      if(InpReuse)
         id = FindChart(sym, tfs[i]);
      if(id < 0)
        {
         ResetLastError();
         id = ChartOpen(sym, tfs[i]);
         if(id <= 0)
           {
            Print("OURO_Configurar: nao consegui abrir o grafico de ", names[i], ". Erro ", GetLastError());
            failed += (failed == "" ? "" : ",") + names[i];
            continue;
           }
         opened++;
        }
      Style(id);
      bool okMa = false;
      bool okSub = false;
      AddBase(id, sym, tfs[i], tfs[i] == PERIOD_M5, okMa, okSub);
      ChartRedraw(id);
      if(okMa)
         nMa++;
      if(tfs[i] == PERIOD_H1)
        {
         ChartWindows(id);                       // espera o grafico aplicar tudo antes de salvar o modelo
         savedClean = ChartSaveTemplate(id, "OURO-LIMPO");   // candles, volume e medias, sem marcacoes
        }
      if(AddMarks(id, sym, tfs[i]))
         nMk++;
      ChartRedraw(id);
      if(tfs[i] == PERIOD_M5)
        {
         mainId = id;
         sub = okSub;
        }
      done += (done == "" ? "" : ",") + names[i];
     }
   Sleep(800);
   if(mainId > 0)
     {
      ChartWindows(mainId);
      savedMain = ChartSaveTemplate(mainId, "OURO-ANALISE");
      ChartSetInteger(mainId, CHART_BRING_TO_TOP, true);
     }
   long self = ChartID();
   long skip = -1;
   if(temp)
      skip = self;
   int others = RecolorOthers(sym, skip);
   bool ok = (failed == "" && done != "");
   WriteResult(ok, "", sym, done, failed, opened, nMa, nMk, sub, savedMain, savedClean, others, savedDefault, backup);

   string msg = "Graficos do ouro prontos (" + sym + "): " + done + ". Novos: " + IntegerToString(opened) + ".";
   if(failed != "")
      msg += " NAO consegui abrir: " + failed + ".";
   msg += savedMain ? " Modelo OURO-ANALISE salvo." : " Nao consegui salvar o modelo OURO-ANALISE.";
   msg += savedClean ? " Modelo OURO-LIMPO salvo." : "";
   msg += savedDefault ? " Graficos novos tambem abrem no padrao (o modelo anterior ficou como default-original)."
                       : " Nao consegui trocar o modelo padrao dos graficos novos.";
   if(g_auto)
     {
      Print("OURO_Configurar: ", msg);
      if(temp)
         ChartClose(0);                          // fecha so o grafico provisorio em que o script rodou
      return;
     }
   msg += " Agora: Alt+R organiza lado a lado; depois Arquivo > Perfis > Salvar como: OURO - MONITORAMENTO E ANALISE.";
   Alert(msg);
  }
//+------------------------------------------------------------------+
