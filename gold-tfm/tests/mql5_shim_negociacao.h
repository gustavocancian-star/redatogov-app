// Funcoes de POSICAO usadas SO pelo robo OURO_StopAlvo (stop e alvo automaticos). Ele so pode ler as
// posicoes e MODIFICAR stop e alvo: o CTrade daqui tem so PositionModify. Abrir, fechar, comprar ou vender
// (OrderSend, PositionOpen, PositionClose, Buy, Sell...) nao existe aqui, entao a checagem falha se aparecer.
#pragma once
#include "mql5_shim.h"

enum ENUM_POSITION_TYPE { POSITION_TYPE_BUY, POSITION_TYPE_SELL };
enum ENUM_POSITION_PROPERTY_INTEGER { POSITION_TYPE, POSITION_MAGIC, POSITION_TIME };
enum ENUM_POSITION_PROPERTY_DOUBLE { POSITION_PRICE_OPEN, POSITION_SL, POSITION_TP, POSITION_VOLUME };
enum ENUM_POSITION_PROPERTY_STRING { POSITION_SYMBOL };
enum ENUM_MQL_INFO_INTEGER { MQL_TRADE_ALLOWED };
enum ENUM_ACCOUNT_INFO_INTEGER { ACCOUNT_LOGIN, ACCOUNT_TRADE_EXPERT };
enum ENUM_TRADE_TRANSACTION_TYPE { TRADE_TRANSACTION_DEAL_ADD, TRADE_TRANSACTION_POSITION };
const uint TRADE_RETCODE_DONE = 10009, TRADE_RETCODE_MARKET_CLOSED = 10018, TRADE_RETCODE_NO_CHANGES = 10025;

struct MqlTradeTransaction { ulong deal; ENUM_TRADE_TRANSACTION_TYPE type; string symbol; };
struct MqlTradeRequest { ulong position; double sl; double tp; };
struct MqlTradeResult { uint retcode; };

class CTrade
  {
public:
   bool   PositionModify(const ulong ticket, const double sl, const double tp);
   uint   ResultRetcode() const;
   string ResultRetcodeDescription() const;
  };

int      PositionsTotal();
ulong    PositionGetTicket(int index);
bool     PositionSelectByTicket(ulong ticket);
long     PositionGetInteger(ENUM_POSITION_PROPERTY_INTEGER property_id);
double   PositionGetDouble(ENUM_POSITION_PROPERTY_DOUBLE property_id);
string   PositionGetString(ENUM_POSITION_PROPERTY_STRING property_id);
int      MQLInfoInteger(ENUM_MQL_INFO_INTEGER property_id);
long     AccountInfoInteger(ENUM_ACCOUNT_INFO_INTEGER property_id);
bool     GlobalVariableCheck(const string name);
double   GlobalVariableGet(const string name);
datetime GlobalVariableSet(const string name, double value);
