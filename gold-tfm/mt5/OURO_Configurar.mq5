//+------------------------------------------------------------------+
//|                                              OURO_Configurar.mq5 |
//|  Gold TFM - padrao visual dos graficos do ouro.                  |
//|                                                                  |
//|  Nos graficos M1, M5, M15, H1 e H4 do ouro (abre os que faltam): |
//|  fundo branco, candles azuis na alta e pretos na baixa, sem      |
//|  grade, sem volume, e o indicador OURO Leitura IA, que mostra as |
//|  marcacoes e o painel lateral. Salva o modelo                    |
//|  XAUUSD_OPERACAO_LIMPA e o padrao dos graficos novos.            |
//|                                                                  |
//|  O que e seu fica: desenhos, robos, zoom, outros indicadores e   |
//|  todos os modelos que ja existiam. So saem do grafico as pecas   |
//|  antigas do proprio Gold TFM (medias coloridas e as janelas de   |
//|  RSI e ATR que vinham com elas).                                 |
//|                                                                  |
//|  Este script NAO envia ordens, NAO liga robos e NAO altera nada  |
//|  da conta. (O robo de stop e alvo, quando pedido, e ligado pelo  |
//|  proprio terminal, a pedido do instalador.)                      |
//|                                                                  |
//|  Dois jeitos de usar:                                            |
//|  1) dois cliques nele no Navegador do MetaTrader 5;              |
//|  2) pelo INSTALAR_NO_MT5.bat, que abre o MetaTrader 5 ja         |
//|     mandando rodar este script. Ai ele le o pedido em            |
//|     MQL5\Files\GoldTFM\pedido.txt e conta o que fez em           |
//|     MQL5\Files\GoldTFM\configuracao.txt, com uma foto de cada    |
//|     grafico em MQL5\Files\GoldTFM\telas.                         |
//+------------------------------------------------------------------+
#property copyright "Gold TFM"
#property version   "3.00"
#property description "Aplica o padrao XAUUSD_OPERACAO_LIMPA nos graficos do ouro (M1, M5, M15, H1 e H4):"
#property description "fundo branco, candles azuis (alta) e pretos (baixa) e a leitura da IA com painel lateral."
#property description "Salva o modelo e mantem os seus desenhos, robos e modelos. Nao negocia."

input string InpSymbol = "";     // Simbolo do ouro (vazio = detectar sozinho)

#define REQ_FILE    "GoldTFM\\pedido.txt"
#define RES_FILE    "GoldTFM\\configuracao.txt"
#define EST_FILE    "GoldTFM\\estado.txt"
#define FOTOS       "GoldTFM\\telas"
#define REQ_MAX_AGE 900
#define TEMP_PERIOD PERIOD_M2          // grafico provisorio em que o instalador roda este script
#define TPL_PERIOD  PERIOD_M3          // grafico provisorio usado so para gravar os modelos
#define TPL_LIMPO   "XAUUSD_OPERACAO_LIMPA"
#define TPL_BACKUP  "default-original" // copia do modelo padrao que existia antes do Gold TFM
#define TPL_ROBO    "GoldTFM-robo"     // modelo provisorio com o robo; o instalador le e apaga
#define ROBO        "OURO_StopAlvo"    // robo de stop e alvo nas posicoes abertas a mao
#define LEITURA     "OURO Leitura IA"  // nome curto do indicador
#define LEITURA_EX5 "GoldTFM\\OURO_Leitura_IA"
#define PFX         "XAUIA_"           // comeco do nome dos desenhos do indicador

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

bool   g_auto = false;         // chamado pelo instalador (ha um pedido recente)
bool   g_close_self = false;   // o instalador abriu um grafico provisorio so para rodar o script
bool   g_robo = false;         // o instalador ligou o robo de stop e alvo no grafico provisorio: gravar o modelo dele
bool   g_programa = false;     // o painel Gold TFM esta aberto: espera as marcacoes para a foto
string g_token = "";
string g_req_symbol = "";
string g_temp_symbol = "";     // simbolo do grafico provisorio (pode nao ser o ouro)
long   g_tpl_chart = -1;       // grafico provisorio dos modelos (fica fora da contagem)
string g_reg = "";             // registro do que mudou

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
//| Anota uma mudanca (vai para o registro do instalador).           |
//+------------------------------------------------------------------+
void Anota(const string graf, const string texto)
  {
   g_reg += "reg;" + graf + ";" + texto + "\r\n";
  }

//+------------------------------------------------------------------+
//| Pedido do instalador (se houver e for recente).                  |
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
   bool   closeSelf = false;
   bool   robo = false;
   bool   programa = false;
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
      if(f[0] == "robo")
         robo = (f[1] == "1");
      if(f[0] == "programa")
         programa = (f[1] == "1");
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
   g_robo = robo;
   g_programa = programa;
   g_temp_symbol = tempSym;
   if(g_temp_symbol == "")
      g_temp_symbol = sym;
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
//| Muda uma opcao do grafico so se ela estiver diferente, e anota o |
//| valor que havia antes.                                           |
//+------------------------------------------------------------------+
void Opcao(const long id, const string graf, const ENUM_CHART_PROPERTY_INTEGER prop, const string nome, const long valor)
  {
   long antes = ChartGetInteger(id, prop);
   if(antes == valor)
      return;
   if(ChartSetInteger(id, prop, valor))
      Anota(graf, nome + ": " + IntegerToString(antes) + " -> " + IntegerToString(valor));
   else
      Anota(graf, nome + ": nao consegui mudar (erro " + IntegerToString(GetLastError()) + ")");
  }

//+------------------------------------------------------------------+
string RGB(const long c)
  {
   return(IntegerToString(c & 255) + "," + IntegerToString((c >> 8) & 255) + "," + IntegerToString((c >> 16) & 255));
  }

//+------------------------------------------------------------------+
void Cor(const long id, const string graf, const ENUM_CHART_PROPERTY_INTEGER prop, const string nome, const color valor)
  {
   long antes = ChartGetInteger(id, prop);
   if(antes == (long)valor)
      return;
   if(ChartSetInteger(id, prop, valor))
      Anota(graf, "cor " + nome + ": " + RGB(antes) + " -> " + RGB((long)valor));
   else
      Anota(graf, "cor " + nome + ": nao consegui mudar (erro " + IntegerToString(GetLastError()) + ")");
  }

//+------------------------------------------------------------------+
//| Cores do padrao. Pavio e borda acompanham o corpo de cada candle:|
//| CHART_COLOR_CHART_UP e CHART_COLOR_CHART_DOWN pintam pavios e    |
//| bordas; CANDLE_BULL e CANDLE_BEAR, os corpos.                    |
//+------------------------------------------------------------------+
void ApplyColors(const long id, const string graf)
  {
   Opcao(id, graf, CHART_SHOW_GRID, "grade", false);
   Cor(id, graf, CHART_COLOR_BACKGROUND,  "do fundo", COR_FUNDO);
   Cor(id, graf, CHART_COLOR_FOREGROUND,  "dos eixos e textos", COR_TEXTO);
   Cor(id, graf, CHART_COLOR_GRID,        "da grade", COR_GRADE);
   Cor(id, graf, CHART_COLOR_CHART_UP,    "do pavio e da borda de alta", COR_ALTA);
   Cor(id, graf, CHART_COLOR_CANDLE_BULL, "do corpo de alta", COR_ALTA);
   Cor(id, graf, CHART_COLOR_CHART_DOWN,  "do pavio e da borda de baixa", COR_BAIXA);
   Cor(id, graf, CHART_COLOR_CANDLE_BEAR, "do corpo de baixa", COR_BAIXA);
   Cor(id, graf, CHART_COLOR_CHART_LINE,  "do candle sem corpo", COR_DOJI);
   Cor(id, graf, CHART_COLOR_VOLUME,      "do volume", COR_VOLUME);
   Cor(id, graf, CHART_COLOR_BID,         "da linha de venda (Bid)", COR_BID);
   Cor(id, graf, CHART_COLOR_ASK,         "da linha de compra (Ask)", COR_ASK);
   Cor(id, graf, CHART_COLOR_LAST,        "da linha do ultimo negocio", COR_BID);
   Cor(id, graf, CHART_COLOR_STOP_LEVEL,  "das linhas de stop e alvo", COR_STOP);
  }

//+------------------------------------------------------------------+
//| Aparencia do padrao. Zoom, painel de um clique e linhas das suas |
//| ordens sao escolhas de operacao: ficam como estao.               |
//+------------------------------------------------------------------+
void Style(const long id, const string graf, const bool novo)
  {
   Opcao(id, graf, CHART_MODE, "tipo de grafico", CHART_CANDLES);
   Opcao(id, graf, CHART_SHOW_VOLUMES, "volume no rodape", CHART_VOLUME_HIDE);
   Opcao(id, graf, CHART_SHOW_BID_LINE, "linha de venda (Bid)", true);
   Opcao(id, graf, CHART_SHOW_ASK_LINE, "linha de compra (Ask)", false);
   Opcao(id, graf, CHART_SHOW_PERIOD_SEP, "separadores de periodo", true);
   Opcao(id, graf, CHART_SHOW_OHLC, "abertura, maxima, minima e fechamento no canto", false);
   Opcao(id, graf, CHART_SHOW_OBJECT_DESCR, "descricao dos objetos", false);
   Opcao(id, graf, CHART_SHIFT, "margem a direita", true);
   Opcao(id, graf, CHART_AUTOSCROLL, "rolagem automatica", true);
   if(novo)
      ChartSetInteger(id, CHART_SCALE, 3);
   ApplyColors(id, graf);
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
//| Tira os indicadores que comecam com este texto ("" = todos).     |
//| De tras para a frente: a janela de um indicador some com ele.    |
//+------------------------------------------------------------------+
int RemoveIndicators(const long id, const string graf, const string prefix)
  {
   int n = 0;
   for(int w = ChartWindows(id) - 1; w >= 0; w--)
      for(int k = ChartIndicatorsTotal(id, w) - 1; k >= 0; k--)
        {
         string nome = ChartIndicatorName(id, w, k);
         if(prefix != "" && StringFind(nome, prefix) != 0)
            continue;
         if(!ChartIndicatorDelete(id, w, nome))
           {
            Anota(graf, "indicador " + nome + ": nao consegui tirar (erro " + IntegerToString(GetLastError()) + ")");
            continue;
           }
         Anota(graf, "indicador retirado: " + nome);
         n++;
        }
   return(n);
  }

//+------------------------------------------------------------------+
//| Pecas antigas do Gold TFM. RSI e ATR so saem se vieram com as    |
//| medias dele; se nao, sao seus e ficam. O painel mostra os dois.  |
//+------------------------------------------------------------------+
void RemoveOld(const long id, const string graf)
  {
   bool nosso = HasIndicator(id, "OURO Medias");
   RemoveIndicators(id, graf, "OURO Medias");
   RemoveIndicators(id, graf, "OURO Marcacoes");
   if(nosso && HasIndicator(id, "RSI(14)") && HasIndicator(id, "ATR(14)"))
     {
      RemoveIndicators(id, graf, "RSI(14)");
      RemoveIndicators(id, graf, "ATR(14)");
     }
  }

//+------------------------------------------------------------------+
//| Poe o indicador OURO Leitura IA no grafico.                      |
//+------------------------------------------------------------------+
bool AddReading(const long id, const string graf, const string sym, const ENUM_TIMEFRAMES tf)
  {
   if(HasIndicator(id, LEITURA))
      return(true);
   ResetLastError();
   int h = iCustom(sym, tf, LEITURA_EX5);
   if(h == INVALID_HANDLE)
     {
      Anota(graf, "indicador OURO_Leitura_IA nao encontrado em MQL5\\Indicators\\GoldTFM (erro " + IntegerToString(GetLastError()) + ")");
      return(false);
     }
   if(!ChartIndicatorAdd(id, 0, h))
     {
      Anota(graf, "indicador " + LEITURA + ": nao consegui adicionar (erro " + IntegerToString(GetLastError()) + ")");
      return(false);
     }
   if(graf != "")
      Anota(graf, "indicador adicionado: " + LEITURA);
   return(true);
  }

//+------------------------------------------------------------------+
//| Em que grafico salvo o robo de stop e alvo ja esta ("" = nenhum).|
//| O provisorio nao conta: ele some quando este script termina.     |
//+------------------------------------------------------------------+
string RoboNoGrafico(const string sym, const long provisorio)
  {
   for(long id = ChartFirst(); id >= 0; id = ChartNext(id))
      if(id != provisorio && ChartSymbol(id) == sym && ChartGetString(id, CHART_EXPERT_NAME) == ROBO)
         return(IntegerToString(PeriodSeconds(ChartPeriod(id)) / 60));
   return("");
  }

//+------------------------------------------------------------------+
//| O instalador abriu o grafico provisorio ja com o robo de stop e  |
//| alvo. Este grafico nao fica salvo no perfil; o modelo gravado    |
//| aqui, sim, e e dele que o instalador copia o robo para o grafico |
//| M5. Quem liga o robo e o terminal, nunca este script.            |
//+------------------------------------------------------------------+
bool SalvaRobo()
  {
   for(int k = 0; k < 40 && ChartGetString(0, CHART_EXPERT_NAME) != ROBO; k++)
      Sleep(500);
   if(ChartGetString(0, CHART_EXPERT_NAME) != ROBO)
     {
      Anota("robo", "o terminal nao ligou o " + ROBO + " no grafico provisorio");
      return(false);
     }
   ResetLastError();
   if(ChartSaveTemplate(0, TPL_ROBO))
      return(true);
   Anota("robo", "nao consegui gravar o modelo com o " + ROBO + " (erro " + IntegerToString(GetLastError()) + ")");
   return(false);
  }

//+------------------------------------------------------------------+
//| Procura um grafico aberto desse simbolo e periodo, a partir de   |
//| outro (-1 = do comeco). O provisorio dos modelos nao conta.      |
//+------------------------------------------------------------------+
long FindChart(const string sym, const ENUM_TIMEFRAMES tf, const long depois)
  {
   long id = (depois < 0 ? ChartFirst() : ChartNext(depois));
   while(id >= 0)
     {
      if(id != g_tpl_chart && ChartSymbol(id) == sym && ChartPeriod(id) == tf)
         return(id);
      id = ChartNext(id);
     }
   return(-1);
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
            ApplyColors(id, ChartSymbol(id));
            ChartRedraw(id);
            n++;
           }
        }
      id = ChartNext(id);
     }
   return(n);
  }

//+------------------------------------------------------------------+
//| Grava os modelos a partir de um grafico provisorio:              |
//| "default" (o MetaTrader 5 o aplica em todo grafico novo), so com |
//| as cores, guardando antes o atual como default-original; e       |
//| XAUUSD_OPERACAO_LIMPA, com o indicador. Nenhum outro e tocado.   |
//+------------------------------------------------------------------+
void SaveTemplates(const string sym, bool &padrao, bool &limpo, string &backup)
  {
   padrao = false;
   limpo = false;
   backup = "falhou";
   ResetLastError();
   long tmp = ChartOpen(sym, TPL_PERIOD);
   if(tmp <= 0)
     {
      Anota("modelos", "nao consegui abrir o grafico provisorio (erro " + IntegerToString(GetLastError()) + ")");
      return;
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
   string guarda = g_reg;                        // o provisorio nao entra no registro
   Style(tmp, "", true);
   ChartRedraw(tmp);
   ChartWindows(tmp);
   g_reg = guarda;
   if(backup != "falhou")                        // sem a copia, o modelo padrao de antes nao e trocado
      padrao = ChartSaveTemplate(tmp, "default");
   if(!padrao)
      Anota("modelos", "o modelo padrao nao foi trocado (erro " + IntegerToString(GetLastError()) + ")");
   // o modelo do ouro: so o nosso indicador, sem desenhos de ninguem
   guarda = g_reg;
   RemoveIndicators(tmp, "", "");
   g_reg = guarda;
   if(AddReading(tmp, "", sym, TPL_PERIOD))
     {
      ChartWindows(tmp);
      Sleep(700);                                // deixa o indicador comecar; os desenhos dele nao vao no modelo
      ObjectsDeleteAll(tmp, -1, -1);            // so deste grafico provisorio, que este script abriu
      ChartRedraw(tmp);
      ChartWindows(tmp);
      limpo = ChartSaveTemplate(tmp, TPL_LIMPO);
     }
   if(limpo)
      Anota("modelos", "salvo: " + TPL_LIMPO);
   else
      Anota("modelos", TPL_LIMPO + ": nao consegui salvar (erro " + IntegerToString(GetLastError()) + ")");
   if(padrao)
      Anota("modelos", backup == "nova" ? "padrao dos graficos novos trocado; o anterior ficou em default-original" :
            "padrao dos graficos novos atualizado");
   ChartClose(tmp);                              // fecha o grafico provisorio que este script abriu
   g_tpl_chart = -1;
  }

//+------------------------------------------------------------------+
//| O grafico ficou como devia? -> "" ou o que esta diferente.       |
//+------------------------------------------------------------------+
string Confere(const long id)
  {
   string falta = "";
   if(ChartGetInteger(id, CHART_MODE) != CHART_CANDLES)
      falta += ", nao esta em candles";
   if((color)ChartGetInteger(id, CHART_COLOR_BACKGROUND) != COR_FUNDO)
      falta += ", cor do fundo";
   if((color)ChartGetInteger(id, CHART_COLOR_CANDLE_BULL) != COR_ALTA || (color)ChartGetInteger(id, CHART_COLOR_CHART_UP) != COR_ALTA)
      falta += ", cor do candle de alta";
   if((color)ChartGetInteger(id, CHART_COLOR_CANDLE_BEAR) != COR_BAIXA || (color)ChartGetInteger(id, CHART_COLOR_CHART_DOWN) != COR_BAIXA)
      falta += ", cor do candle de baixa";
   if(ChartGetInteger(id, CHART_SHOW_GRID) != 0)
      falta += ", grade ligada";
   if(ChartGetInteger(id, CHART_SHOW_VOLUMES) != CHART_VOLUME_HIDE)
      falta += ", volume ligado";
   if(!HasIndicator(id, LEITURA))
      falta += ", sem o indicador " + LEITURA;
   if(HasIndicator(id, "OURO Medias") || HasIndicator(id, "OURO Marcacoes"))
      falta += ", com indicador antigo";
   if(falta == "")
      return("");
   return(StringSubstr(falta, 2));
  }

//+------------------------------------------------------------------+
//| O painel Gold TFM gravou uma leitura ha menos de 30 segundos?    |
//+------------------------------------------------------------------+
bool ProgramaVivo()
  {
   int h = FileOpen(EST_FILE, FILE_READ | FILE_TXT | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE);
   if(h == INVALID_HANDLE)
      return(false);
   ushort sep = StringGetCharacter(";", 0);
   string f[];
   long utc = 0;
   for(int k = 0; k < 2 && !FileIsEnding(h); k++)
     {
      string line = Trim(FileReadString(h));
      if(StringSplit(line, sep, f) >= 2 && f[0] == "META")
         utc = StringToInteger(f[1]);
     }
   FileClose(h);
   return(utc > 0 && (long)TimeGMT() - utc < 30);
  }

//+------------------------------------------------------------------+
//| Foto do grafico em MQL5\Files\GoldTFM\telas, no tamanho em que   |
//| ele esta na tela (o painel fica no lugar certo).                 |
//+------------------------------------------------------------------+
bool Foto(const long id, const string sym, const string nome)
  {
   int dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
   if(dpi <= 0)
      dpi = 96;
   int w = (int)ChartGetInteger(id, CHART_WIDTH_IN_PIXELS);
   int h = (int)ChartGetInteger(id, CHART_HEIGHT_IN_PIXELS);
   if(w < 200 || h < 150)                        // grafico minimizado
     {
      w = 1280;
      h = 640;
     }
   ChartRedraw(id);
   ChartWindows(id);
   ResetLastError();
   if(ChartScreenShot(id, FOTOS + "\\" + sym + "_" + nome + ".png", w + 64 * dpi / 96, h + 22 * dpi / 96, ALIGN_RIGHT))
      return(true);
   Anota(nome, "nao consegui tirar a foto (erro " + IntegerToString(GetLastError()) + ")");
   return(false);
  }

//+------------------------------------------------------------------+
//| Conta ao instalador o que foi feito.                             |
//+------------------------------------------------------------------+
void WriteResult(const bool ok, const string note, const string sym, const string done, const string failed, const string opened,
                 const string roboEm, const bool roboModelo, const bool limpo, const bool padrao, const string backup,
                 const int others, const string fotos, const string conf)
  {
   ResetLastError();
   int h = FileOpen(RES_FILE, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
     {
      Print("OURO_Configurar: nao consegui gravar MQL5\\Files\\", RES_FILE, ". Erro ", GetLastError());
      return;
     }
   string t = "#GoldTFM-resultado;2\r\n";
   t += "token;" + g_token + "\r\n";
   t += "utc;" + IntegerToString((long)TimeGMT()) + "\r\n";
   t += "ok;" + (ok ? "1" : "0") + "\r\n";
   t += "nota;" + note + "\r\n";
   t += "simbolo;" + sym + "\r\n";
   t += "graficos;" + done + "\r\n";
   t += "falhas;" + failed + "\r\n";
   t += "novos;" + opened + "\r\n";
   t += "robo_em;" + roboEm + "\r\n";            // minutos do grafico em que o robo ja esta
   t += "robo_modelo;" + (roboModelo ? TPL_ROBO : "") + "\r\n";
   t += "modelo;" + (limpo ? TPL_LIMPO : "") + "\r\n";
   t += "modelo_padrao;" + (padrao ? "1" : "0") + "\r\n";
   t += "copia_padrao;" + backup + "\r\n";
   t += "outros_graficos;" + IntegerToString(others) + "\r\n";
   t += "fotos;" + fotos + "\r\n";
   t += "build;" + IntegerToString(TerminalInfoInteger(TERMINAL_BUILD)) + "\r\n";
   t += conf;                                    // conf;M5;1; ou conf;M5;0;o que esta diferente (e graf;M5;numero do grafico)
   t += g_reg;                                   // reg;M5;o que mudou
   t += "#END\r\n";
   FileWriteString(h, t);
   FileClose(h);
  }

//+------------------------------------------------------------------+
void OnStart()
  {
   g_reg = "";
   ReadRequest();
   // logo depois de abrir, o terminal ainda esta entrando na conta: espera ate 30 s pela corretora
   for(int k = 0; k < 60 && g_auto && !TerminalInfoInteger(TERMINAL_CONNECTED); k++)
      Sleep(500);
   string sym = GoldSymbol();
   if(sym == "")
     {
      string why = "nao encontrei o ouro (XAUUSD ou GOLD) na lista de simbolos da corretora";
      WriteResult(false, why, "", "", "", "", "", false, false, false, "", 0, "", "");
      if(g_auto)
         Print("OURO_Configurar: ", why);
      else
         Alert("OURO_Configurar: " + why + ". Abra um grafico do ouro e de dois cliques no script com ele selecionado.");
      return;
     }
   // o grafico provisorio aberto pelo instalador (em M2) nao entra na conta e e fechado no fim
   bool temp = (g_auto && g_close_self && _Symbol == g_temp_symbol && _Period == TEMP_PERIOD);
   string roboEm = RoboNoGrafico(sym, temp ? ChartID() : -1);
   bool roboModelo = (g_robo && temp && roboEm == "" && _Symbol == sym && SalvaRobo());
   string backup = "";
   bool padrao = false;
   bool limpo = false;
   SaveTemplates(sym, padrao, limpo, backup);    // primeiro: os graficos abertos depois ja nascem no padrao
   ENUM_TIMEFRAMES tfs[5] = {PERIOD_M5, PERIOD_M15, PERIOD_H1, PERIOD_M1, PERIOD_H4};
   string names[5] = {"M5", "M15", "H1", "M1", "H4"};
   long   ids[5] = {-1, -1, -1, -1, -1};
   string done = "";
   string failed = "";
   string opened = "";
   for(int i = 0; i < 5; i++)
     {
      long id = FindChart(sym, tfs[i], -1);
      bool novo = (id < 0);
      if(novo)
        {
         ResetLastError();
         id = ChartOpen(sym, tfs[i]);
         if(id <= 0)
           {
            Anota(names[i], "nao consegui abrir o grafico (erro " + IntegerToString(GetLastError()) + ")");
            failed += (failed == "" ? "" : ",") + names[i];
            continue;
           }
         opened += (opened == "" ? "" : ",") + names[i];
         Anota(names[i], "grafico aberto");
        }
      ids[i] = id;
      while(id >= 0)                             // se houver mais de um grafico desse periodo, todos entram
        {
         Style(id, names[i], novo);
         RemoveOld(id, names[i]);
         AddReading(id, names[i], sym, tfs[i]);
         ChartNavigate(id, CHART_END, 0);
         ChartRedraw(id);
         id = FindChart(sym, tfs[i], id);
        }
      done += (done == "" ? "" : ",") + names[i];
     }
   long self = ChartID();
   int others = RecolorOthers(sym, temp ? self : -1);
   // espera os indicadores desenharem e, com o painel aberto, a primeira leitura dele chegar aos graficos
   for(int k = 0; k < 24; k++)
     {
      bool falta = false;
      for(int i = 0; i < 5; i++)
         falta = falta || (ids[i] > 0 && HasIndicator(ids[i], LEITURA) && ObjectFind(ids[i], PFX + "PQ0") < 0);
      if(!falta)
         break;
      Sleep(500);
     }
   for(int k = 0; k < 80 && g_programa && !ProgramaVivo(); k++)
      Sleep(500);
   Sleep(g_programa ? 6000 : 1500);
   FolderCreate(FOTOS);
   string conf = "";
   string fotos = "";
   bool certo = true;
   for(int i = 0; i < 5; i++)
     {
      if(ids[i] <= 0)
         continue;
      string errado = Confere(ids[i]);
      certo = certo && errado == "";
      conf += "conf;" + names[i] + ";" + (errado == "" ? "1" : "0") + ";" + errado + "\r\n";
      conf += "graf;" + names[i] + ";" + IntegerToString(ids[i]) + "\r\n";      // o arquivo do perfil guarda este numero
      if(Foto(ids[i], sym, names[i]))
         fotos += (fotos == "" ? "" : ",") + sym + "_" + names[i] + ".png";
     }
   if(ids[0] > 0)
      ChartSetInteger(ids[0], CHART_BRING_TO_TOP, true);
   bool ok = (failed == "" && done != "" && certo && limpo);
   WriteResult(ok, "", sym, done, failed, opened, roboEm, roboModelo, limpo, padrao, backup, others, fotos, conf);

   string msg = "Graficos do ouro (" + sym + ") no padrao: " + done + ".";
   if(failed != "")
      msg += " NAO consegui abrir: " + failed + ".";
   if(!certo)
      msg += " Alguma parte ficou diferente do padrao: veja a aba Experts.";
   msg += limpo ? " Modelo " + TPL_LIMPO + " salvo." : " NAO consegui salvar o modelo " + TPL_LIMPO + ".";
   if(g_auto)
     {
      Print("OURO_Configurar: ", msg);
      if(temp)
         ChartClose(0);                          // fecha so o grafico provisorio em que o script rodou
      return;
     }
   Alert(msg);
  }
//+------------------------------------------------------------------+
