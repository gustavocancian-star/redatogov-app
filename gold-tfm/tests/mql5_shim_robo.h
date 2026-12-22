// Funcoes usadas SO pelo robo de scalp OURO_Scalper8 (Testador de Estrategia e conta DEMO). Alem do que o
// mql5_shim.h ja tem: indicadores (EMA, Bollinger, ATR), candles, tick, sessoes, historico do proprio robo
// (para os limites do dia e o relatorio) e, da biblioteca de negociacao, so comprar e vender a mercado com
// stop e alvo, e fechar a propria posicao. Nao ha OrderSend, ordens pendentes nem leitura de saldo:
// se o robo usar algo fora desta lista, a checagem falha.
#pragma once
#include "mql5_shim.h"

enum ENUM_MA_METHOD { MODE_SMA, MODE_EMA, MODE_SMMA, MODE_LWMA };
enum ENUM_DAY_OF_WEEK { SUNDAY, MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY };
enum ENUM_FILE_POSITION { SEEK_SET, SEEK_CUR, SEEK_END };
enum ENUM_POSITION_PROPERTY_INTEGER { POSITION_TYPE, POSITION_MAGIC, POSITION_TIME };
enum ENUM_POSITION_PROPERTY_STRING { POSITION_SYMBOL };
enum ENUM_MQL_INFO_INTEGER { MQL_TRADE_ALLOWED, MQL_TESTER, MQL_OPTIMIZATION };
enum ENUM_ACCOUNT_INFO_INTEGER { ACCOUNT_LOGIN, ACCOUNT_TRADE_MODE };
enum ENUM_ACCOUNT_INFO_STRING { ACCOUNT_CURRENCY };
enum ENUM_ACCOUNT_TRADE_MODE { ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_CONTEST, ACCOUNT_TRADE_MODE_REAL };
enum ENUM_DEAL_PROPERTY_INTEGER { DEAL_TIME, DEAL_TYPE, DEAL_ENTRY, DEAL_MAGIC, DEAL_REASON, DEAL_POSITION_ID };
enum ENUM_DEAL_PROPERTY_DOUBLE { DEAL_VOLUME, DEAL_PRICE, DEAL_COMMISSION, DEAL_SWAP, DEAL_PROFIT };
enum ENUM_DEAL_PROPERTY_STRING { DEAL_SYMBOL };
enum ENUM_DEAL_ENTRY { DEAL_ENTRY_IN, DEAL_ENTRY_OUT, DEAL_ENTRY_INOUT, DEAL_ENTRY_OUT_BY };
enum ENUM_DEAL_TYPE { DEAL_TYPE_BUY, DEAL_TYPE_SELL };
enum ENUM_DEAL_REASON { DEAL_REASON_CLIENT, DEAL_REASON_MOBILE, DEAL_REASON_WEB, DEAL_REASON_EXPERT, DEAL_REASON_SL,
                        DEAL_REASON_TP, DEAL_REASON_SO };
enum ENUM_TRADE_TRANSACTION_TYPE { TRADE_TRANSACTION_DEAL_ADD, TRADE_TRANSACTION_POSITION };

const int    FILE_COMMON = 4096;
const int    TIME_DATE = 1, TIME_MINUTES = 2, TIME_SECONDS = 4;
const double EMPTY_VALUE = 1.7976931348623157e308;
const uint   TRADE_RETCODE_PLACED = 10008, TRADE_RETCODE_DONE = 10009;

struct MqlRates { datetime time; double open; double high; double low; double close; long tick_volume; int spread; long real_volume; };
struct MqlTick { datetime time; double bid; double ask; double last; ulong volume; long time_msc; uint flags; double volume_real; };
struct MqlDateTime { int year; int mon; int day; int hour; int min; int sec; int day_of_week; int day_of_year; };
struct MqlTradeTransaction { ulong deal; ENUM_TRADE_TRANSACTION_TYPE type; string symbol; };
struct MqlTradeRequest { ulong position; double sl; double tp; };
struct MqlTradeResult { uint retcode; };

class CTrade
  {
public:
   void   SetExpertMagicNumber(const ulong magic);
   void   SetDeviationInPoints(const ulong deviation);
   bool   SetTypeFillingBySymbol(const string symbol);
   bool   Buy(const double volume, const string symbol, double price, const double sl, const double tp, const string comment);
   bool   Sell(const double volume, const string symbol, double price, const double sl, const double tp, const string comment);
   bool   PositionClose(const ulong ticket);
   uint   ResultRetcode() const;
   string ResultRetcodeDescription() const;
  };

template<typename... A> void Comment(A... args);
double   MathFloor(double value);
int      iMA(string symbol, ENUM_TIMEFRAMES period, int ma_period, int ma_shift, ENUM_MA_METHOD ma_method,
             ENUM_APPLIED_PRICE applied_price);
int      iBands(string symbol, ENUM_TIMEFRAMES period, int bands_period, int bands_shift, double deviation,
                ENUM_APPLIED_PRICE applied_price);
int      CopyBuffer(int indicator_handle, int buffer_num, int start_pos, int count, dynarray<double> &buffer);
bool     IndicatorRelease(int indicator_handle);
int      CopyRates(string symbol, ENUM_TIMEFRAMES timeframe, int start_pos, int count, dynarray<MqlRates> &rates_array);
bool     SymbolInfoTick(string symbol, MqlTick &tick);
bool     SymbolInfoSessionTrade(string name, ENUM_DAY_OF_WEEK day_of_week, uint session_index, datetime &from, datetime &to);
bool     TimeToStruct(datetime dt, MqlDateTime &dt_struct);
string   TimeToString(datetime value, int mode = TIME_DATE | TIME_MINUTES);
ulong    FileSize(int file_handle);
bool     FileSeek(int file_handle, long offset, ENUM_FILE_POSITION origin);

int      PositionsTotal();
ulong    PositionGetTicket(int index);
bool     PositionSelectByTicket(ulong ticket);
long     PositionGetInteger(ENUM_POSITION_PROPERTY_INTEGER property_id);
string   PositionGetString(ENUM_POSITION_PROPERTY_STRING property_id);
int      MQLInfoInteger(ENUM_MQL_INFO_INTEGER property_id);
long     AccountInfoInteger(ENUM_ACCOUNT_INFO_INTEGER property_id);
string   AccountInfoString(ENUM_ACCOUNT_INFO_STRING property_id);
bool     HistorySelect(datetime from_date, datetime to_date);
bool     HistorySelectByPosition(long position_id);
bool     HistoryDealSelect(ulong ticket);
int      HistoryDealsTotal();
ulong    HistoryDealGetTicket(int index);
long     HistoryDealGetInteger(ulong ticket_number, ENUM_DEAL_PROPERTY_INTEGER property_id);
double   HistoryDealGetDouble(ulong ticket_number, ENUM_DEAL_PROPERTY_DOUBLE property_id);
string   HistoryDealGetString(ulong ticket_number, ENUM_DEAL_PROPERTY_STRING property_id);
