//+------------------------------------------------------------------+
//|                                               OURO_Marcacoes.mq5 |
//|  Gold TFM - desenha no grafico do MetaTrader 5 as marcacoes      |
//|  calculadas pelo painel: regioes de liquidez, armadilhas          |
//|  (em formacao, confirmadas, invalidadas), estrutura (BOS/CHOCH), |
//|  suportes e resistencias, cenarios (entrada, stop, alvo) e        |
//|  noticias de alto impacto.                                        |
//|                                                                  |
//|  Como funciona: o painel grava um arquivo de texto em            |
//|  MQL5\Files\GoldTFM\marcacoes.txt e este indicador apenas o LE.  |
//|  Somente visualizacao: NAO envia ordens e NAO altera a conta.    |
//|                                                                  |
//|  Informacoes a direita (1.30): o quadro de informacoes fica no    |
//|  canto direito e o texto de cada nivel (liquidez, suporte,        |
//|  resistencia, entrada, SL, TP) fica na margem livre a direita do  |
//|  ultimo candle. Nenhum texto no comeco das linhas, a esquerda: o  |
//|  texto completo aparece ao passar o mouse sobre a linha.          |
//+------------------------------------------------------------------+
#property copyright "Gold TFM"
#property version   "1.30"
#property description "Marcacoes do painel Gold TFM no grafico (liquidez, armadilhas, estrutura, cenarios)."
#property description "Le o arquivo gravado pelo painel. Somente visualizacao: nao negocia."
#property indicator_chart_window
#property indicator_buffers 0
#property indicator_plots   0

enum ENUM_GTFM_CANTO
  {
   CANTO_DIREITA_AUTO = 0,    // Direita, longe do preco atual (automatico)
   CANTO_DIREITA_CIMA = 1,    // Direita, em cima
   CANTO_DIREITA_BAIXO = 2,   // Direita, embaixo
   CANTO_ESQUERDA_CIMA = 3    // Esquerda, em cima (como era antes)
  };

input string          InpFile        = "GoldTFM\\marcacoes.txt";  // Arquivo gravado pelo painel (em MQL5\Files)
input int             InpSeconds     = 2;                         // Intervalo de leitura, em segundos
input int             InpStale       = 30;                        // Segundos sem atualizacao para avisar
input bool            InpPanel       = true;                      // Mostrar o quadro de informacoes
input ENUM_GTFM_CANTO InpCorner      = CANTO_DIREITA_AUTO;        // Onde fica o quadro de informacoes
input int             InpWrap        = 34;                        // Largura do quadro, em letras
input bool            InpRight       = true;                      // Texto dos niveis na margem direita (nada no comeco das linhas)
input bool            InpCandleNames = true;                      // Nomes nos candles (BOS, CHOCH, armadilhas)
input bool            InpMargin      = true;                      // Garantir espaco livre a direita do ultimo candle

#define PFX "GTFM_"
#define PANEL_MAX 8
// cores do quadro, legiveis no fundo branco do padrao dos graficos
#define COR_TEXTO   C'60,60,60'
#define COR_COMPRA  C'0,90,230'
#define COR_VENDA   C'190,30,45'
#define COR_ALERTA  C'200,110,0'
#define COR_NEUTRA  C'70,70,70'

string   g_tf = "";            // periodo deste grafico no formato do painel ("5m", "1h"...)
long     g_stamp = -1;         // horario (UTC) do ultimo arquivo aplicado
long     g_meta_utc = 0;
string   g_meta_symbol = "";
string   g_meta_main = "";
double   g_meta_bid = 0.0;
double   g_meta_ask = 0.0;
string   g_meta_stance = "";
string   g_meta_head = "";
string   g_keep[];             // nomes dos objetos presentes no arquivo atual
int      g_keep_n = 0;
ushort   g_sep = 0;
ushort   g_space = 0;
// rotulos da margem direita: objeto, preco do nivel, cor e texto
string   g_rl_name[];
double   g_rl_price[];
color    g_rl_color[];
string   g_rl_text[];
int      g_rl_n = 0;
// nomes escritos nos candles (BOS, CHOCH, armadilhas): os que entram na margem ocupam lugar
datetime g_cl_t[];
double   g_cl_p[];
bool     g_cl_up[];
int      g_cl_size[];
string   g_cl_text[];
int      g_cl_n = 0;
// quadro de informacoes: texto, cor e destaque de cada linha
string   g_pt[];
color    g_pc[];
bool     g_pb[];
int      g_pn = 0;
int      g_band_top = -1;      // faixa (em pixels, de cima) ocupada pelo quadro quando ele fica a direita
int      g_band_bottom = -1;
int      g_band_left = -1;     // e onde o quadro comeca, contando da esquerda
bool     g_auto_bottom = false; // automatico: o quadro esta embaixo (o preco esta no alto do grafico)

//+------------------------------------------------------------------+
string TfCode(const ENUM_TIMEFRAMES tf)
  {
   switch(tf)
     {
      case PERIOD_M1:
         return("1m");
      case PERIOD_M5:
         return("5m");
      case PERIOD_M15:
         return("15m");
      case PERIOD_H1:
         return("1h");
      case PERIOD_H4:
         return("4h");
      case PERIOD_D1:
         return("1d");
      default:
         break;
     }
   return("");
  }

//+------------------------------------------------------------------+
string TfName(const string code)
  {
   if(code == "1m")
      return("M1");
   if(code == "5m")
      return("M5");
   if(code == "15m")
      return("M15");
   if(code == "1h")
      return("H1");
   if(code == "4h")
      return("H4");
   if(code == "1d")
      return("D1");
   return(code);
  }

//+------------------------------------------------------------------+
void Keep(const string name)
  {
   ArrayResize(g_keep, g_keep_n + 1, 64);
   g_keep[g_keep_n] = name;
   g_keep_n++;
  }

//+------------------------------------------------------------------+
bool Kept(const string name)
  {
   for(int i = 0; i < g_keep_n; i++)
      if(g_keep[i] == name)
         return(true);
   return(false);
  }

//+------------------------------------------------------------------+
int Dpi()
  {
   int dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
   if(dpi <= 0)
      dpi = 96;
   return(dpi);
  }

//+------------------------------------------------------------------+
//| Altura de uma linha de texto, em pixels, pela resolucao da tela. |
//+------------------------------------------------------------------+
int RowHeight(const int font_size)
  {
   return((int)MathCeil(font_size * Dpi() / 72.0 * 1.45));
  }

//+------------------------------------------------------------------+
//| Largura aproximada de um texto em Arial, em pixels (com folga).  |
//+------------------------------------------------------------------+
int TextWidth(const string text, const int font_size, const bool bold)
  {
   double em = 0.56;
   if(bold)
      em = 0.62;
   return((int)MathCeil(StringLen(text) * font_size * Dpi() / 72.0 * em));
  }

//+------------------------------------------------------------------+
//| Cor do texto de um nivel: a da linha, mais escura (o texto e      |
//| pequeno e precisa de mais contraste no fundo branco que a linha). |
//+------------------------------------------------------------------+
color Darker(const color c)
  {
   int v = (int)c;
   int r = (v & 0xFF) * 7 / 10;
   int g = ((v >> 8) & 0xFF) * 7 / 10;
   int b = ((v >> 16) & 0xFF) * 7 / 10;
   return((color)(r | (g << 8) | (b << 16)));
  }

//+------------------------------------------------------------------+
//| Propriedades comuns. show = escrever o texto no proprio objeto    |
//| (o MetaTrader 5 escreve no comeco da linha, a esquerda); sem ele, |
//| o texto completo fica so na dica que aparece com o mouse.         |
//+------------------------------------------------------------------+
void Common(const string name, const color c, const string text, const bool back, const bool show)
  {
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_BACK, back);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   if(show)
      ObjectSetString(0, name, OBJPROP_TEXT, text);
   else
      ObjectSetString(0, name, OBJPROP_TEXT, "");
   ObjectSetString(0, name, OBJPROP_TOOLTIP, text);
  }

//+------------------------------------------------------------------+
void DrawTrend(const string name, const datetime t1, const double p1, const datetime t2, const double p2,
               const color c, const int style, const int width, const bool ray, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TREND, 0, t1, p1, t2, p2);
   else
     {
      ObjectMove(0, name, 0, t1, p1);
      ObjectMove(0, name, 1, t2, p2);
     }
   ObjectSetInteger(0, name, OBJPROP_STYLE, style);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, width);
   ObjectSetInteger(0, name, OBJPROP_RAY_RIGHT, ray);
   ObjectSetInteger(0, name, OBJPROP_RAY_LEFT, false);
   Common(name, c, text, false, !InpRight);
   Keep(name);
  }

//+------------------------------------------------------------------+
void DrawRect(const string name, const datetime t1, const double p1, const datetime t2, const double p2,
              const color c, const bool fill, const int style, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE, 0, t1, p1, t2, p2);
   else
     {
      ObjectMove(0, name, 0, t1, p1);
      ObjectMove(0, name, 1, t2, p2);
     }
   ObjectSetInteger(0, name, OBJPROP_STYLE, style);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_FILL, fill);
   Common(name, c, text, true, !InpRight);
   Keep(name);
  }

//+------------------------------------------------------------------+
void DrawArrow(const string name, const datetime t, const double p, const int code, const color c, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, t, p);
   else
      ObjectMove(0, name, 0, t, p);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 2);
   Common(name, c, text, false, !InpRight);
   Keep(name);
  }

//+------------------------------------------------------------------+
void DrawText(const string name, const datetime t, const double p, const color c, const int size,
              const string anchor, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, t, p);
   else
      ObjectMove(0, name, 0, t, p);
   ObjectSetString(0, name, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, size);
   if(anchor == "U")
      ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);   // texto acima do ponto
   else
      ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);   // texto abaixo do ponto
   Common(name, c, text, false, true);
   Keep(name);
  }

//+------------------------------------------------------------------+
void DrawVLine(const string name, const datetime t, const color c, const int style, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_VLINE, 0, t, 0.0);
   else
      ObjectMove(0, name, 0, t, 0.0);
   ObjectSetInteger(0, name, OBJPROP_STYLE, style);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   Common(name, c, text, true, true);
   Keep(name);
  }

//+------------------------------------------------------------------+
//| Guarda o rotulo de um nivel para a margem direita.               |
//+------------------------------------------------------------------+
void AddRight(const string name, const double price, const color c, const string text)
  {
   ArrayResize(g_rl_name, g_rl_n + 1, 32);
   ArrayResize(g_rl_price, g_rl_n + 1, 32);
   ArrayResize(g_rl_color, g_rl_n + 1, 32);
   ArrayResize(g_rl_text, g_rl_n + 1, 32);
   g_rl_name[g_rl_n] = name;
   g_rl_price[g_rl_n] = price;
   g_rl_color[g_rl_n] = c;
   g_rl_text[g_rl_n] = text;
   g_rl_n++;
   Keep(name);
  }

//+------------------------------------------------------------------+
void AddCandleName(const datetime t, const double p, const bool up, const int size, const string text)
  {
   ArrayResize(g_cl_t, g_cl_n + 1, 16);
   ArrayResize(g_cl_p, g_cl_n + 1, 16);
   ArrayResize(g_cl_up, g_cl_n + 1, 16);
   ArrayResize(g_cl_size, g_cl_n + 1, 16);
   ArrayResize(g_cl_text, g_cl_n + 1, 16);
   g_cl_t[g_cl_n] = t;
   g_cl_p[g_cl_n] = p;
   g_cl_up[g_cl_n] = up;
   g_cl_size[g_cl_n] = size;
   g_cl_text[g_cl_n] = text;
   g_cl_n++;
  }

//+------------------------------------------------------------------+
void DrawRightText(const string name, const datetime t, const double p, const color c, const string text)
  {
   if(ObjectFind(0, name) < 0)
     {
      ObjectCreate(0, name, OBJ_TEXT, 0, t, p);
      ObjectSetString(0, name, OBJPROP_FONT, "Arial");
      ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
      ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);   // texto logo acima da linha
      ObjectSetInteger(0, name, OBJPROP_BACK, false);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
     }
   else
      ObjectMove(0, name, 0, t, p);
   ObjectSetInteger(0, name, OBJPROP_COLOR, Darker(c));
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetString(0, name, OBJPROP_TOOLTIP, text);
  }

//+------------------------------------------------------------------+
//| Prioridade do rotulo quando falta lugar: entrada, SL e TP dos     |
//| cenarios; depois o nivel que confirma uma armadilha; suporte e    |
//| resistencia; por ultimo, liquidez.                                |
//+------------------------------------------------------------------+
int Priority(const string name)
  {
   if(StringFind(name, PFX + "SC_") == 0)
      return(3);
   if(StringFind(name, "_cf_r") > 0)
      return(2);
   if(StringFind(name, PFX + "SR_") == 0)
      return(1);
   return(0);
  }

//+------------------------------------------------------------------+
//| O texto de base em y (ocupa de y-h ate y) nao encosta em nenhum   |
//| lugar ja ocupado na margem (de top[k] ate bottom[k])?             |
//+------------------------------------------------------------------+
bool Free(const int y, const int h, int &top[], int &bottom[], const int n)
  {
   for(int k = 0; k < n; k++)
      if(y - h < bottom[k] && y > top[k])
         return(false);
   return(true);
  }

//+------------------------------------------------------------------+
//| O texto cairia por cima do quadro de informacoes?                 |
//+------------------------------------------------------------------+
bool UnderPanel(const int y, const int h, const int x, const int w)
  {
   return(g_band_top >= 0 && y > g_band_top && y - h < g_band_bottom && x + w > g_band_left);
  }

//+------------------------------------------------------------------+
//| Rotulos dos niveis na margem livre, dois candles depois do        |
//| ultimo, logo acima da linha. Os mais importantes escolhem lugar   |
//| primeiro (e, entre iguais, os mais perto do preco atual). Lugar   |
//| ocupado: o rotulo sobe ou desce, no maximo duas linhas de texto   |
//| (mais que isso ficaria longe do proprio nivel). Sem lugar perto,  |
//| ou por cima do quadro de informacoes, o rotulo nao e escrito: a   |
//| linha continua no grafico e o texto aparece ao passar o mouse.    |
//+------------------------------------------------------------------+
void PlaceRight()
  {
   if(g_rl_n == 0)
      return;
   datetime bar = iTime(_Symbol, _Period, 0);
   if(bar <= 0)
      return;
   datetime t = bar + 2 * PeriodSeconds(_Period);
   int h = RowHeight(8);
   int height = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS, 0);
   int scale = (int)ChartGetInteger(0, CHART_SCALE, 0);
   int step = 1 << scale;                       // distancia entre candles, em pixels, nesta escala
   int xb = 0;
   int yb = -1;
   if(!ChartTimePriceToXY(0, 0, bar, SymbolInfoDouble(_Symbol, SYMBOL_BID), xb, yb))
      yb = height / 2;
   int xs[];
   int ys[];
   int order[];
   int rank[];
   double px[];
   bool show[];
   int otop[];
   int obot[];
   ArrayResize(xs, g_rl_n);
   ArrayResize(ys, g_rl_n);
   ArrayResize(order, g_rl_n);
   ArrayResize(rank, g_rl_n);
   ArrayResize(px, g_rl_n);
   ArrayResize(show, g_rl_n);
   ArrayResize(otop, g_rl_n + g_cl_n);
   ArrayResize(obot, g_rl_n + g_cl_n);
   // nomes nos candles que avancam pela margem (perto do ultimo candle) ja ocupam aquele lugar
   int no = 0;
   int xm = xb + 2 * step;
   for(int k = 0; k < g_cl_n; k++)
     {
      int cx = 0;
      int cy = -1;
      if(!ChartTimePriceToXY(0, 0, g_cl_t[k], g_cl_p[k], cx, cy))
         continue;
      if(cx + TextWidth(g_cl_text[k], g_cl_size[k], false) < xm)
         continue;                              // termina antes da margem
      int ch = RowHeight(g_cl_size[k]);
      if(g_cl_up[k])
        {
         otop[no] = cy - ch;                    // texto acima do ponto
         obot[no] = cy;
        }
      else
        {
         otop[no] = cy;                         // texto abaixo do ponto
         obot[no] = cy + ch;
        }
      no++;
     }
   for(int i = 0; i < g_rl_n; i++)
     {
      int x = 0;
      int y = -1;
      if(!ChartTimePriceToXY(0, 0, bar, g_rl_price[i], x, y))
         y = -1;
      xs[i] = x;
      ys[i] = y;
      px[i] = g_rl_price[i];
      order[i] = i;
      show[i] = false;
      int dist = y - yb;
      if(dist < 0)
         dist = -dist;
      rank[i] = (3 - Priority(g_rl_name[i])) * 100000 + dist;   // menor = escolhe lugar antes
     }
   for(int i = 1; i < g_rl_n; i++)                              // insercao: sao poucos rotulos
     {
      int k = order[i];
      int j = i - 1;
      while(j >= 0 && rank[order[j]] > rank[k])
        {
         order[j + 1] = order[j];
         j--;
        }
      order[j + 1] = k;
     }
   for(int m = 0; m < g_rl_n; m++)
     {
      int i = order[m];
      int y0 = ys[i];
      if(y0 < 0 || y0 > height)
        {
         show[i] = true;                        // fora da tela: fica no proprio preco
         continue;
        }
      int x0 = xs[i] + 2 * step;
      int w = TextWidth(g_rl_text[i], 8, false);
      // candidatos: o proprio nivel; ocupado, logo abaixo ou logo acima de um lugar ja ocupado
      int best = -1;
      int bestd = 2 * h + 1;
      for(int c = -1; c < no; c++)
        {
         for(int sd = 0; sd < 2; sd++)
           {
            if(c < 0 && sd == 1)
               continue;
            int cand = y0;
            if(c >= 0)
              {
               cand = obot[c] + h;
               if(sd == 1)
                  cand = otop[c];
               if(cand - h < 0 || cand > height)
                  continue;
              }
            int d = cand - y0;
            if(d < 0)
               d = -d;
            if(d >= bestd || !Free(cand, h, otop, obot, no) || UnderPanel(cand, h, x0, w))
               continue;
            best = cand;
            bestd = d;
           }
        }
      if(best < 0)
         continue;                              // sem lugar perto do proprio nivel
      if(best != y0)
        {
         int sub = 0;
         datetime tt = 0;
         double pp = 0.0;
         if(!ChartXYToTimePrice(0, xs[i], best, sub, tt, pp) || sub != 0)
            continue;
         px[i] = pp;
        }
      otop[no] = best - h;
      obot[no] = best;
      no++;
      show[i] = true;
     }
   for(int i = 0; i < g_rl_n; i++)
     {
      if(show[i])
         DrawRightText(g_rl_name[i], t, px[i], g_rl_color[i], g_rl_text[i]);
      else
         if(ObjectFind(0, g_rl_name[i]) >= 0)
            ObjectDelete(0, g_rl_name[i]);
     }
  }

//+------------------------------------------------------------------+
//| Uma linha do arquivo -> um objeto no grafico.                    |
//+------------------------------------------------------------------+
void Apply(string &f[], const int n)
  {
   if(n < 4)
      return;
   if(f[0] != "*" && f[0] != g_tf)
      return;                                   // marcacao de outro periodo
   string kind = f[1];
   string name = PFX + f[2];
   if(kind == "T" && n >= 12)
     {
      DrawTrend(name, (datetime)StringToInteger(f[3]), StringToDouble(f[4]), (datetime)StringToInteger(f[5]),
                StringToDouble(f[6]), StringToColor(f[7]), (int)StringToInteger(f[8]), (int)StringToInteger(f[9]),
                StringToInteger(f[10]) != 0, f[11]);
      if(InpRight && n >= 13 && f[12] != "")
         AddRight(name + "_r", StringToDouble(f[6]), StringToColor(f[7]), f[12]);
     }
   else
      if(kind == "R" && n >= 11)
         DrawRect(name, (datetime)StringToInteger(f[3]), StringToDouble(f[4]), (datetime)StringToInteger(f[5]),
                  StringToDouble(f[6]), StringToColor(f[7]), StringToInteger(f[8]) != 0, (int)StringToInteger(f[9]), f[10]);
      else
         if(kind == "A" && n >= 8)
            DrawArrow(name, (datetime)StringToInteger(f[3]), StringToDouble(f[4]), (int)StringToInteger(f[5]),
                      StringToColor(f[6]), f[7]);
         else
            if(kind == "L" && n >= 9)
              {
               if(InpCandleNames)
                 {
                  DrawText(name, (datetime)StringToInteger(f[3]), StringToDouble(f[4]), StringToColor(f[5]),
                           (int)StringToInteger(f[6]), f[7], f[8]);
                  AddCandleName((datetime)StringToInteger(f[3]), StringToDouble(f[4]), f[7] == "U", (int)StringToInteger(f[6]), f[8]);
                 }
              }
            else
               if(kind == "V" && n >= 7)
                  DrawVLine(name, (datetime)StringToInteger(f[3]), StringToColor(f[4]), (int)StringToInteger(f[5]), f[6]);
  }

//+------------------------------------------------------------------+
//| Apaga o que saiu do arquivo (menos o quadro de informacoes).     |
//+------------------------------------------------------------------+
void Sweep()
  {
   int total = ObjectsTotal(0, -1, -1);
   for(int i = total - 1; i >= 0; i--)
     {
      string nm = ObjectName(0, i, -1, -1);
      if(StringFind(nm, PFX) != 0)
         continue;
      if(StringFind(nm, PFX + "P") == 0 && StringLen(nm) == StringLen(PFX) + 2)
         continue;                              // linhas do quadro: GTFM_P0 .. GTFM_P7
      if(!Kept(nm))
         ObjectDelete(0, nm);
     }
  }

//+------------------------------------------------------------------+
//| Quadro de informacoes: monta as linhas e depois mostra.          |
//+------------------------------------------------------------------+
void PanelReset()
  {
   g_pn = 0;
  }

//+------------------------------------------------------------------+
void PanelAdd(const string text, const color c, const bool bold)
  {
   if(g_pn >= PANEL_MAX || text == "")
      return;
   ArrayResize(g_pt, g_pn + 1, PANEL_MAX);
   ArrayResize(g_pc, g_pn + 1, PANEL_MAX);
   ArrayResize(g_pb, g_pn + 1, PANEL_MAX);
   g_pt[g_pn] = text;
   g_pc[g_pn] = c;
   g_pb[g_pn] = bold;
   g_pn++;
  }

//+------------------------------------------------------------------+
//| Quebra um texto longo em linhas curtas (o quadro e estreito para  |
//| caber na margem direita). Passou de max_lines: corta com "...".   |
//+------------------------------------------------------------------+
void PanelAddWrapped(const string text, const int width, const int max_lines, const color c)
  {
   string words[];
   int n = StringSplit(text, g_space, words);
   string line = "";
   int lines = 0;
   bool cut = false;
   for(int i = 0; i < n; i++)
     {
      string w = words[i];
      if(w == "")
         continue;
      if(StringLen(w) > width)
         w = StringSubstr(w, 0, width);
      if(line == "")
        {
         line = w;
         continue;
        }
      if(StringLen(line) + 1 + StringLen(w) <= width)
        {
         line = line + " " + w;
         continue;
        }
      if(lines >= max_lines - 1)
        {
         cut = true;
         break;
        }
      PanelAdd(line, c, false);
      lines++;
      line = w;
     }
   if(line == "")
      return;
   if(cut)
     {
      if(StringLen(line) > width - 3)
         line = StringSubstr(line, 0, width - 3);
      line = line + "...";
     }
   PanelAdd(line, c, false);
  }

//+------------------------------------------------------------------+
//| No automatico, o quadro fica do lado oposto ao do preco atual:    |
//| preco no alto do grafico, quadro embaixo, e vice-versa (com folga |
//| para nao ficar trocando de lugar quando o preco esta no meio).    |
//+------------------------------------------------------------------+
bool PanelAtBottom()
  {
   if(InpCorner == CANTO_DIREITA_BAIXO)
      return(true);
   if(InpCorner != CANTO_DIREITA_AUTO)
      return(false);
   int height = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS, 0);
   datetime bar = iTime(_Symbol, _Period, 0);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   int x = 0;
   int y = -1;
   if(height > 0 && bar > 0 && bid > 0.0 && ChartTimePriceToXY(0, 0, bar, bid, x, y))
     {
      if(y < height * 0.4)
         g_auto_bottom = true;
      else
         if(y > height * 0.6)
            g_auto_bottom = false;
     }
   return(g_auto_bottom);
  }

//+------------------------------------------------------------------+
//| Escreve o quadro no canto escolhido. A direita, o texto fica      |
//| alinhado pela borda direita do grafico, na margem livre.          |
//+------------------------------------------------------------------+
void PanelShow()
  {
   bool bottom = PanelAtBottom();
   int corner = CORNER_RIGHT_UPPER;
   int anchor = ANCHOR_RIGHT_UPPER;
   int top = 8;
   if(bottom)
     {
      corner = CORNER_RIGHT_LOWER;
      anchor = ANCHOR_RIGHT_LOWER;
     }
   else
      if(InpCorner == CANTO_ESQUERDA_CIMA)
        {
         corner = CORNER_LEFT_UPPER;
         anchor = ANCHOR_LEFT_UPPER;
         top = 24;                              // abaixo do nome do ativo, que o MetaTrader 5 escreve ali
        }
   int count = g_pn;
   if(!InpPanel)
      count = 0;
   int ypos[];
   int sizes[];
   ArrayResize(ypos, PANEL_MAX);
   ArrayResize(sizes, PANEL_MAX);
   int acc = top;
   int widest = 0;
   for(int k = 0; k < count; k++)
     {
      int i = k;
      if(bottom)
         i = count - 1 - k;                     // de baixo para cima: a primeira linha fica no alto do bloco
      sizes[i] = 8;
      if(g_pb[i])
         sizes[i] = 9;
      ypos[i] = acc;
      acc += RowHeight(sizes[i]);
      int w = TextWidth(g_pt[i], sizes[i], g_pb[i]);
      if(w > widest)
         widest = w;
     }
   // area ocupada pelo quadro (em pixels), para os rotulos dos niveis nao ficarem por baixo dele
   g_band_top = -1;
   g_band_bottom = -1;
   g_band_left = -1;
   if(count > 0 && InpCorner != CANTO_ESQUERDA_CIMA)
     {
      g_band_left = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS, 0) - 8 - widest - 6;
      if(!bottom)
        {
         g_band_top = 0;
         g_band_bottom = acc + 4;
        }
      else
        {
         int height = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS, 0);
         g_band_top = height - acc - 4;
         g_band_bottom = height;
        }
     }
   for(int i = 0; i < PANEL_MAX; i++)
     {
      string name = PFX + "P" + IntegerToString(i);
      if(i >= count)
        {
         if(ObjectFind(0, name) >= 0)
            ObjectDelete(0, name);
         continue;
        }
      if(ObjectFind(0, name) < 0)
        {
         ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
         ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
        }
      ObjectSetInteger(0, name, OBJPROP_CORNER, corner);
      ObjectSetInteger(0, name, OBJPROP_ANCHOR, anchor);
      ObjectSetInteger(0, name, OBJPROP_XDISTANCE, 8);
      ObjectSetInteger(0, name, OBJPROP_YDISTANCE, ypos[i]);
      if(g_pb[i])
         ObjectSetString(0, name, OBJPROP_FONT, "Arial Bold");
      else
         ObjectSetString(0, name, OBJPROP_FONT, "Arial");
      ObjectSetInteger(0, name, OBJPROP_FONTSIZE, sizes[i]);
      ObjectSetString(0, name, OBJPROP_TEXT, g_pt[i]);
      ObjectSetInteger(0, name, OBJPROP_COLOR, g_pc[i]);
     }
  }

//+------------------------------------------------------------------+
//| Le o arquivo do painel e atualiza o grafico.                     |
//+------------------------------------------------------------------+
void Refresh()
  {
   ResetLastError();
   int h = FileOpen(InpFile, FILE_READ | FILE_TXT | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE, '\t', CP_UTF8);
   if(h == INVALID_HANDLE)
     {
      PanelReset();
      PanelAdd("GOLD TFM: sem o arquivo de marcacoes", COR_ALERTA, true);
      PanelAdd("Abra o painel Gold TFM e, na aba MT5,", COR_TEXTO, false);
      PanelAdd("ligue 'Enviar marcacoes ao MT5'.", COR_TEXTO, false);
      PanelShow();
      ChartRedraw(0);
      return;
     }
   string lines[];
   int count = 0;
   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      int len = StringLen(line);
      while(len > 0 && (StringGetCharacter(line, len - 1) == 13 || StringGetCharacter(line, len - 1) == 10))
         len--;                                  // tira a quebra de linha que sobrar no fim
      if(len < 2)
         continue;
      if(len < StringLen(line))
         line = StringSubstr(line, 0, len);
      ArrayResize(lines, count + 1, 256);
      lines[count] = line;
      count++;
     }
   FileClose(h);
   // so aplica um arquivo completo (o painel termina com a linha #END)
   if(count < 2 || StringFind(lines[count - 1], "#END") != 0)
      return;

   string f[];
   for(int i = 0; i < count; i++)
     {
      int n = StringSplit(lines[i], g_sep, f);
      if(n >= 9 && f[0] == "META")
        {
         g_meta_utc = StringToInteger(f[1]);
         g_meta_symbol = f[3];
         g_meta_main = f[4];
         g_meta_bid = StringToDouble(f[5]);
         g_meta_ask = StringToDouble(f[6]);
         g_meta_stance = f[7];
         g_meta_head = f[8];
         break;
        }
     }
   long age = (long)TimeGMT() - g_meta_utc;
   bool stale = age > InpStale;
   bool mine = (g_meta_symbol == _Symbol);

   if(mine && g_meta_utc != g_stamp)
     {
      g_keep_n = 0;
      g_rl_n = 0;
      g_cl_n = 0;
      for(int i = 0; i < count; i++)
        {
         int n = StringSplit(lines[i], g_sep, f);
         if(n < 4 || f[0] == "META" || StringFind(f[0], "#") == 0)
            continue;
         Apply(f, n);
        }
      Sweep();
      g_stamp = g_meta_utc;
     }
   if(!mine)
     {
      g_keep_n = 0;
      g_rl_n = 0;
      g_cl_n = 0;
      Sweep();
      g_stamp = -1;
     }

   // quadro de informacoes (curto: cabe na margem direita)
   PanelReset();
   if(!mine)
     {
      PanelAdd("GOLD TFM: grafico de " + _Symbol, COR_ALERTA, true);
      PanelAdd("O painel analisa " + g_meta_symbol + ".", COR_TEXTO, false);
     }
   else
     {
      color c0 = COR_NEUTRA;
      if(g_meta_stance == "COMPRADOR")
         c0 = COR_COMPRA;
      else
         if(g_meta_stance == "VENDEDOR")
            c0 = COR_VENDA;
         else
            if(g_meta_stance == "SUSPENSA")
               c0 = COR_ALERTA;
      PanelAdd("GOLD TFM  |  " + g_meta_stance, c0, true);
      int width = InpWrap;
      if(width < 16)
         width = 16;                            // largura minima: abaixo disso o resumo nao se le
      PanelAddWrapped(g_meta_head, width, 3, COR_TEXTO);
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      PanelAdd("Painel " + DoubleToString(g_meta_bid, _Digits) + "  |  grafico " + DoubleToString(bid, _Digits), COR_TEXTO, false);
      string l = "Periodo principal: " + TfName(g_meta_main);
      if(g_meta_main == g_tf)
         l += "  (este)";
      PanelAdd(l, COR_TEXTO, false);
     }
   if(stale)
     {
      PanelAdd("PAINEL PARADO HA " + IntegerToString(age) + " s", COR_VENDA, true);
      PanelAdd("as marcacoes podem estar velhas", COR_TEXTO, false);
     }
   else
      if(mine)
        {
         long shown = age;
         if(shown < 0)
            shown = 0;
         PanelAdd("atualizado ha " + IntegerToString(shown) + " s", COR_TEXTO, false);
        }
   PanelShow();
   PlaceRight();
   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
//| Eventos do indicador (ficam no fim: usam as funcoes acima).      |
//+------------------------------------------------------------------+
int OnInit()
  {
   g_tf = TfCode(_Period);
   g_sep = StringGetCharacter(";", 0);
   g_space = StringGetCharacter(" ", 0);
   IndicatorSetString(INDICATOR_SHORTNAME, "OURO Marcacoes");
   if(InpMargin)
     {
      // espaco livre a direita do ultimo candle: e onde ficam o quadro e os textos dos niveis
      ChartSetInteger(0, CHART_SHIFT, true);
      if(ChartGetDouble(0, CHART_SHIFT_SIZE) < 15.0)
         ChartSetDouble(0, CHART_SHIFT_SIZE, 18.0);
     }
   int secs = InpSeconds;
   if(secs < 1)
      secs = 1;
   EventSetTimer(secs);
   Refresh();
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, PFX);
   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
void OnTimer()
  {
   Refresh();
  }

//+------------------------------------------------------------------+
//| Rolou, aproximou ou mudou o tamanho do grafico: reposiciona os    |
//| textos dos niveis na margem direita.                              |
//+------------------------------------------------------------------+
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      PanelShow();
      PlaceRight();
      ChartRedraw(0);
     }
  }

//+------------------------------------------------------------------+
int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
  {
   return(rates_total);
  }

//+------------------------------------------------------------------+
