// Declaracoes minimas do MQL5 para CHECAR A SINTAXE e os tipos dos arquivos .mq5 com um
// compilador C++ (g++ -fsyntax-only). NAO e o compilador do MetaEditor: serve para pegar
// erro de digitacao, parenteses, numero e tipo dos argumentos. As assinaturas abaixo foram
// copiadas da documentacao oficial (https://www.mql5.com/en/docs). So entra aqui o que os
// arquivos do Gold TFM usam; uma funcao fora desta lista faz a checagem falhar de proposito.
//
// De proposito NAO existe aqui nenhuma funcao de negociacao (OrderSend, CTrade, PositionSelect...).
#pragma once
#include <cstddef>

typedef unsigned char      uchar;
typedef unsigned short     ushort;
typedef unsigned int       uint;
typedef unsigned long long ulong_t;
typedef long long          datetime;
typedef unsigned int       color;
#define long long long
typedef ulong_t ulong;

struct string
  {
   char *texto;             // so tem uso quando o teste executa o robo (mt5_simulado.h)
   string();
   string(const char *text);
   string(const string &other);
   ~string();
   string &operator=(const string &other);
   string &operator+=(const string &other);
  };
string operator+(const string &a, const string &b);
bool   operator==(const string &a, const string &b);
bool   operator!=(const string &a, const string &b);

template<typename T> struct dynarray
  {
   T  *itens;               // idem
   int total, reserva;
   dynarray();
   dynarray(const dynarray &other);
   ~dynarray();
   dynarray &operator=(const dynarray &other);
   T       &operator[](int index);
   const T &operator[](int index) const;
  };

color color_rgb(int r, int g, int b);

// ------------------------------------------------------------------ constantes
enum ENUM_TIMEFRAMES { PERIOD_CURRENT, PERIOD_M1, PERIOD_M2, PERIOD_M3, PERIOD_M5, PERIOD_M15, PERIOD_H1, PERIOD_H4, PERIOD_D1 };
enum ENUM_CHART_PROPERTY_INTEGER
  {
   CHART_MODE, CHART_SHOW_GRID, CHART_SHOW_VOLUMES, CHART_SHOW_BID_LINE, CHART_SHOW_ASK_LINE, CHART_SHOW_PERIOD_SEP,
   CHART_SHOW_OHLC, CHART_SHOW_ONE_CLICK, CHART_SHOW_OBJECT_DESCR, CHART_SHIFT, CHART_AUTOSCROLL, CHART_SCALE,
   CHART_COLOR_BACKGROUND, CHART_COLOR_FOREGROUND, CHART_COLOR_GRID, CHART_COLOR_CHART_UP, CHART_COLOR_CHART_DOWN,
   CHART_COLOR_CANDLE_BULL, CHART_COLOR_CANDLE_BEAR, CHART_COLOR_CHART_LINE, CHART_COLOR_VOLUME, CHART_COLOR_BID,
   CHART_COLOR_ASK, CHART_COLOR_LAST, CHART_COLOR_STOP_LEVEL, CHART_WINDOWS_TOTAL, CHART_BRING_TO_TOP,
   CHART_WIDTH_IN_PIXELS, CHART_HEIGHT_IN_PIXELS, CHART_FIRST_VISIBLE_BAR, CHART_FOREGROUND, CHART_EVENT_MOUSE_MOVE,
   CHART_SHOW_TRADE_LEVELS, CHART_SHOW_TICKER
  };
enum ENUM_CHART_PROPERTY_DOUBLE { CHART_SHIFT_SIZE, CHART_PRICE_MIN, CHART_PRICE_MAX };
enum ENUM_CHART_PROPERTY_STRING { CHART_COMMENT, CHART_EXPERT_NAME, CHART_SCRIPT_NAME };
enum ENUM_CHART_POSITION { CHART_BEGIN, CHART_CURRENT_POS, CHART_END };
enum ENUM_ALIGN_MODE { ALIGN_LEFT, ALIGN_CENTER, ALIGN_RIGHT };
enum ENUM_CHART_MODE { CHART_BARS, CHART_CANDLES, CHART_LINE };
enum ENUM_CHART_VOLUME_MODE { CHART_VOLUME_HIDE, CHART_VOLUME_TICK, CHART_VOLUME_REAL };
enum ENUM_APPLIED_PRICE { PRICE_CLOSE, PRICE_OPEN };
enum ENUM_SYMBOL_INFO_STRING { SYMBOL_CURRENCY_PROFIT, SYMBOL_DESCRIPTION };
enum ENUM_SYMBOL_INFO_DOUBLE { SYMBOL_BID, SYMBOL_ASK, SYMBOL_POINT, SYMBOL_TRADE_TICK_SIZE, SYMBOL_TRADE_TICK_VALUE,
                               SYMBOL_TRADE_TICK_VALUE_PROFIT, SYMBOL_TRADE_TICK_VALUE_LOSS, SYMBOL_VOLUME_MIN,
                               SYMBOL_VOLUME_MAX, SYMBOL_VOLUME_STEP };
enum ENUM_SYMBOL_INFO_INTEGER { SYMBOL_DIGITS, SYMBOL_TRADE_STOPS_LEVEL, SYMBOL_TRADE_FREEZE_LEVEL };
enum ENUM_TERMINAL_INFO_INTEGER { TERMINAL_BUILD, TERMINAL_SCREEN_DPI, TERMINAL_TRADE_ALLOWED, TERMINAL_CONNECTED };
enum ENUM_OBJECT { OBJ_TREND, OBJ_RECTANGLE, OBJ_ARROW, OBJ_TEXT, OBJ_VLINE, OBJ_LABEL, OBJ_RECTANGLE_LABEL, OBJ_BITMAP_LABEL };
enum ENUM_OBJECT_PROPERTY_INTEGER
  {
   OBJPROP_COLOR, OBJPROP_BACK, OBJPROP_SELECTABLE, OBJPROP_HIDDEN, OBJPROP_STYLE, OBJPROP_WIDTH, OBJPROP_RAY_RIGHT,
   OBJPROP_RAY_LEFT, OBJPROP_FILL, OBJPROP_ARROWCODE, OBJPROP_FONTSIZE, OBJPROP_ANCHOR, OBJPROP_CORNER,
   OBJPROP_XDISTANCE, OBJPROP_YDISTANCE, OBJPROP_XSIZE, OBJPROP_YSIZE, OBJPROP_BGCOLOR, OBJPROP_BORDER_TYPE
  };
enum ENUM_BORDER_TYPE { BORDER_FLAT };
enum ENUM_LINE_STYLE { STYLE_SOLID, STYLE_DASH, STYLE_DOT };
enum ENUM_DRAW_TYPE { DRAW_NONE, DRAW_LINE };
enum ENUM_ARROW_ANCHOR { ANCHOR_TOP, ANCHOR_BOTTOM };
enum ENUM_OBJECT_PROPERTY_STRING { OBJPROP_TEXT, OBJPROP_TOOLTIP, OBJPROP_FONT, OBJPROP_BMPFILE };
enum ENUM_ANCHOR_POINT { ANCHOR_LEFT_UPPER, ANCHOR_LEFT, ANCHOR_LEFT_LOWER, ANCHOR_RIGHT_UPPER, ANCHOR_RIGHT_LOWER };
enum ENUM_BASE_CORNER { CORNER_LEFT_UPPER, CORNER_RIGHT_UPPER, CORNER_RIGHT_LOWER };
enum ENUM_CHART_EVENT { CHARTEVENT_MOUSE_MOVE, CHARTEVENT_CLICK, CHARTEVENT_OBJECT_CLICK, CHARTEVENT_CHART_CHANGE };
enum ENUM_CUSTOMIND_PROPERTY_STRING { INDICATOR_SHORTNAME };
enum ENUM_CUSTOMIND_PROPERTY_INTEGER { INDICATOR_DIGITS };
enum ENUM_PLOT_PROPERTY_INTEGER { PLOT_DRAW_BEGIN, PLOT_DRAW_TYPE };
enum ENUM_INDEXBUFFER_TYPE { INDICATOR_DATA, INDICATOR_COLOR_INDEX, INDICATOR_CALCULATIONS };
enum ENUM_INIT_RETCODE { INIT_SUCCEEDED, INIT_FAILED, INIT_PARAMETERS_INCORRECT };

const int  INVALID_HANDLE = -1;
const int  FILE_READ = 1, FILE_WRITE = 2, FILE_BIN = 4, FILE_CSV = 8, FILE_TXT = 16, FILE_ANSI = 32, FILE_UNICODE = 64,
           FILE_SHARE_READ = 128, FILE_SHARE_WRITE = 256;
const uint CP_ACP = 0, CP_UTF8 = 65001;
const int  TIME_DATE = 1, TIME_MINUTES = 2, TIME_SECONDS = 4;
const color clrGold = 1, clrDodgerBlue = 2, clrMediumOrchid = 3, clrSilver = 4, clrOrange = 5, clrLimeGreen = 6,
            clrTomato = 7;

struct MqlTick
  {
   datetime time;
   double   bid, ask, last;
   ulong    volume;
   long     time_msc;
   uint     flags;
   double   volume_real;
  };

extern const string          _Symbol;
extern const ENUM_TIMEFRAMES _Period;
extern const int             _Digits;

// ------------------------------------------------------------------ funcoes (somente as usadas)
template<typename... A> void Print(A... args);
template<typename... A> void Alert(A... args);
template<typename... A> void PrintFormat(string format, A... args);
template<typename... A> string StringFormat(string format, A... args);
void     Sleep(int milliseconds);
ulong    GetTickCount64();
ulong    GetMicrosecondCount();
int      GetLastError();
void     ResetLastError();
datetime TimeGMT();
datetime TimeLocal();
string   TimeToString(datetime value, int mode = TIME_DATE | TIME_MINUTES);
bool     PlaySound(string filename);
double   MathAbs(double value);
double   MathCeil(double value);
double   MathRound(double value);
double   MathSqrt(double value);
double   MathMax(double value1, double value2);
double   MathMin(double value1, double value2);
double   NormalizeDouble(double value, int digits);
datetime TimeCurrent();
int      TerminalInfoInteger(ENUM_TERMINAL_INFO_INTEGER property_id);

int      StringLen(string string_value);
int      StringFind(string string_value, string match_substring, int start_pos = 0);
string   StringSubstr(string string_value, int start_pos, int length = -1);
ushort   StringGetCharacter(string string_value, int pos);
string   ShortToString(ushort symbol_code);
int      StringReplace(string &str, const string find, const string replacement);
bool     StringToUpper(string &string_var);
bool     StringToLower(string &string_var);
int      StringSplit(const string string_value, const ushort separator, dynarray<string> &result);
long     StringToInteger(string value);
double   StringToDouble(string value);
color    StringToColor(string color_string);
string   IntegerToString(long number, int str_len = 0, ushort fill_symbol = ' ');
string   DoubleToString(double value, int digits = 8);

template<typename T> int  ArrayResize(dynarray<T> &array, int new_size, int reserve_size = 0);
template<typename T> int  ArraySize(const dynarray<T> &array);
template<typename T> bool ArraySetAsSeries(const dynarray<T> &array, bool flag);

int      FileOpen(string file_name, int open_flags, short delimiter = '\t', uint codepage = CP_ACP);
void     FileClose(int file_handle);
bool     FileIsEnding(int file_handle);
bool     FileIsExist(const string file_name, int common_flag = 0);
bool     FileDelete(const string file_name, int common_flag = 0);
bool     FolderCreate(string folder_name, int common_flag = 0);
string   FileReadString(int file_handle, int length = -1);
uint     FileWriteString(int file_handle, const string text_string, int length = -1);

int      SymbolsTotal(bool selected);
string   SymbolName(int pos, bool selected);
bool     SymbolSelect(string name, bool select);
string   SymbolInfoString(string name, ENUM_SYMBOL_INFO_STRING prop_id);
double   SymbolInfoDouble(string name, ENUM_SYMBOL_INFO_DOUBLE prop_id);
long     SymbolInfoInteger(string name, ENUM_SYMBOL_INFO_INTEGER prop_id);
bool     SymbolInfoTick(string symbol, MqlTick &tick);

bool     GlobalVariableCheck(string name);
double   GlobalVariableGet(string name);
datetime GlobalVariableSet(string name, double value);
void     GlobalVariablesFlush();
bool     GlobalVariableSetOnCondition(string name, double value, double check_value);
bool     GlobalVariableTemp(string name);

bool     TextSetFont(const string name, int size, uint flags, int orientation = 0);
bool     TextGetSize(const string text, uint &width, uint &height);

long     ChartID();
long     ChartFirst();
long     ChartNext(long chart_id);
string   ChartSymbol(long chart_id = 0);
ENUM_TIMEFRAMES ChartPeriod(long chart_id = 0);
long     ChartOpen(string symbol, ENUM_TIMEFRAMES period);
bool     ChartClose(long chart_id = 0);
void     ChartRedraw(long chart_id = 0);
bool     ChartSetInteger(long chart_id, ENUM_CHART_PROPERTY_INTEGER prop_id, long value);
bool     ChartSetDouble(long chart_id, ENUM_CHART_PROPERTY_DOUBLE prop_id, double value);
double   ChartGetDouble(long chart_id, ENUM_CHART_PROPERTY_DOUBLE prop_id, int sub_window = 0);
bool     ChartTimePriceToXY(long chart_id, int sub_window, datetime time, double price, int &x, int &y);
bool     ChartXYToTimePrice(long chart_id, int x, int y, int &sub_window, datetime &time, double &price);
long     ChartGetInteger(long chart_id, ENUM_CHART_PROPERTY_INTEGER prop_id, int sub_window = 0);
string   ChartGetString(long chart_id, ENUM_CHART_PROPERTY_STRING prop_id);
bool     ChartNavigate(long chart_id, ENUM_CHART_POSITION position, int shift = 0);
bool     ChartScreenShot(long chart_id, string filename, int width, int height, ENUM_ALIGN_MODE align_mode = ALIGN_RIGHT);
bool     ChartSaveTemplate(long chart_id, const string filename);
bool     ChartIndicatorAdd(long chart_id, int sub_window, int indicator_handle);
bool     ChartIndicatorDelete(long chart_id, int sub_window, const string indicator_shortname);
string   ChartIndicatorName(long chart_id, int sub_window, int index);
int      ChartIndicatorsTotal(long chart_id, int sub_window);

int      iCustom(string symbol, ENUM_TIMEFRAMES period, string name);
datetime iTime(const string symbol, ENUM_TIMEFRAMES timeframe, int shift);
double   iHigh(const string symbol, ENUM_TIMEFRAMES timeframe, int shift);
double   iLow(const string symbol, ENUM_TIMEFRAMES timeframe, int shift);
int      iBarShift(const string symbol, ENUM_TIMEFRAMES timeframe, datetime time, bool exact = false);
int      CopyBuffer(int indicator_handle, int buffer_num, int start_pos, int count, dynarray<double> &buffer);
bool     IndicatorRelease(int indicator_handle);
int      PeriodSeconds(ENUM_TIMEFRAMES period = PERIOD_CURRENT);
int      iRSI(string symbol, ENUM_TIMEFRAMES period, int ma_period, ENUM_APPLIED_PRICE applied_price);
int      iATR(string symbol, ENUM_TIMEFRAMES period, int ma_period);

bool     ObjectCreate(long chart_id, string name, ENUM_OBJECT type, int sub_window, datetime time1, double price1,
                      datetime time2 = 0, double price2 = 0);
bool     ObjectMove(long chart_id, string name, int point_index, datetime time, double price);
bool     ObjectDelete(long chart_id, string name);
int      ObjectFind(long chart_id, string name);
string   ObjectName(long chart_id, int pos, int sub_window = -1, int type = -1);
int      ObjectsTotal(long chart_id, int sub_window = -1, int type = -1);
int      ObjectsDeleteAll(long chart_id, const string prefix, int sub_window = -1, int object_type = -1);
int      ObjectsDeleteAll(long chart_id, int sub_window, int type);
bool     ObjectSetInteger(long chart_id, string name, ENUM_OBJECT_PROPERTY_INTEGER prop_id, long prop_value);
bool     ObjectSetString(long chart_id, string name, ENUM_OBJECT_PROPERTY_STRING prop_id, string prop_value);
bool     ObjectSetString(long chart_id, string name, ENUM_OBJECT_PROPERTY_STRING prop_id, int prop_modifier, string prop_value);

bool     EventSetTimer(int seconds);
void     EventKillTimer();
bool     IndicatorSetString(ENUM_CUSTOMIND_PROPERTY_STRING prop_id, string prop_value);
bool     IndicatorSetInteger(ENUM_CUSTOMIND_PROPERTY_INTEGER prop_id, int prop_value);
bool     PlotIndexSetInteger(int plot_index, ENUM_PLOT_PROPERTY_INTEGER prop_id, int prop_value);
bool     SetIndexBuffer(int index, dynarray<double> &buffer, ENUM_INDEXBUFFER_TYPE data_type = INDICATOR_DATA);
