//+------------------------------------------------------------------+
//|                                                  OURO_Medias.mq5 |
//|  Gold TFM - medias moveis exponenciais de 20, 50 e 200 barras,   |
//|  cada uma com a sua cor, legiveis no fundo branco e diferentes   |
//|  dos candles (azul e preto). Somente visualizacao: nao negocia.  |
//+------------------------------------------------------------------+
#property copyright "Gold TFM"
#property version   "1.10"
#property description "EMA 20, 50 e 200 em um unico indicador (somente visualizacao)."
#property indicator_chart_window
#property indicator_buffers 3
#property indicator_plots   3

#property indicator_label1  "EMA 20"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrDarkOrange
#property indicator_style1  STYLE_SOLID
#property indicator_width1  1

#property indicator_label2  "EMA 50"
#property indicator_type2   DRAW_LINE
#property indicator_color2  clrForestGreen
#property indicator_style2  STYLE_SOLID
#property indicator_width2  1

#property indicator_label3  "EMA 200"
#property indicator_type3   DRAW_LINE
#property indicator_color3  clrMediumVioletRed
#property indicator_style3  STYLE_SOLID
#property indicator_width3  2

input int InpFast = 20;    // Media rapida
input int InpMid  = 50;    // Media intermediaria
input int InpSlow = 200;   // Media lenta

double BufFast[];
double BufMid[];
double BufSlow[];

//+------------------------------------------------------------------+
int OnInit()
  {
   SetIndexBuffer(0, BufFast, INDICATOR_DATA);
   SetIndexBuffer(1, BufMid,  INDICATOR_DATA);
   SetIndexBuffer(2, BufSlow, INDICATOR_DATA);
   ArraySetAsSeries(BufFast, false);
   ArraySetAsSeries(BufMid,  false);
   ArraySetAsSeries(BufSlow, false);
   PlotIndexSetInteger(0, PLOT_DRAW_BEGIN, InpFast);
   PlotIndexSetInteger(1, PLOT_DRAW_BEGIN, InpMid);
   PlotIndexSetInteger(2, PLOT_DRAW_BEGIN, InpSlow);
   IndicatorSetString(INDICATOR_SHORTNAME, "OURO Medias");
   IndicatorSetInteger(INDICATOR_DIGITS, _Digits);
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
//| Media exponencial iniciada no primeiro preco (igual a do MT5).   |
//+------------------------------------------------------------------+
void Ema(const int rates_total, const int prev_calculated, const double &price[], const int period, double &buffer[])
  {
   if(period < 1)
      return;
   double k = 2.0 / (period + 1.0);
   int start = prev_calculated - 1;
   if(start < 1)
     {
      buffer[0] = price[0];
      start = 1;
     }
   for(int i = start; i < rates_total; i++)
      buffer[i] = price[i] * k + buffer[i - 1] * (1.0 - k);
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
   if(rates_total < 2)
      return(0);
   ArraySetAsSeries(close, false);
   Ema(rates_total, prev_calculated, close, InpFast, BufFast);
   Ema(rates_total, prev_calculated, close, InpMid,  BufMid);
   Ema(rates_total, prev_calculated, close, InpSlow, BufSlow);
   return(rates_total);
  }
//+------------------------------------------------------------------+
