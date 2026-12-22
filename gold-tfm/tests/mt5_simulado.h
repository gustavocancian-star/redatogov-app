// MetaTrader 5 SIMULADO, para EXECUTAR os robos do Gold TFM nos testes (test_robo_simulado.py).
//
// O teste junta, nesta ordem: cabecalhos do C++, o shim do robo (que so declara as funcoes do MQL5), o .mq5
// traduzido e este arquivo, que da corpo as funcoes: conta, conexao, posicoes, historico, candles e arquivos.
// Depois compila e conversa com o programa por texto (veja main() no fim).
//
// NAO e o MetaTrader de verdade nem a corretora: serve para conferir as DECISOES do robo (quando opera, quando
// fica parado, o que grava). A definicao ROBO_SCALP escolhe o robo de scalp; sem ela, o de stop e alvo.
//
// O shim troca "long" por "long long", como no MQL5: por isso os %lld e nenhum #include aqui.

string::string() : texto(strdup("")) {}
string::string(const char *t) : texto(strdup(t ? t : "")) {}
string::string(const string &o) : texto(strdup(o.texto)) {}
string::~string() { free(texto); }
string &string::operator=(const string &o) { char *novo = strdup(o.texto); free(texto); texto = novo; return *this; }
string &string::operator+=(const string &o) { return *this = string((std::string(texto) + o.texto).c_str()); }
string operator+(const string &a, const string &b) { return string((std::string(a.texto) + b.texto).c_str()); }
bool operator==(const string &a, const string &b) { return strcmp(a.texto, b.texto) == 0; }
bool operator!=(const string &a, const string &b) { return strcmp(a.texto, b.texto) != 0; }

template<typename T> dynarray<T>::dynarray() : itens(NULL), total(0), reserva(0) {}
template<typename T> dynarray<T>::dynarray(const dynarray &o) : itens(NULL), total(0), reserva(0) { *this = o; }
template<typename T> dynarray<T>::~dynarray() { delete[] itens; }
template<typename T> dynarray<T> &dynarray<T>::operator=(const dynarray &o)
  {
   ArrayResize(*this, o.total);
   for(int i = 0; i < o.total; i++)
      itens[i] = o.itens[i];
   return *this;
  }
template<typename T> T &dynarray<T>::operator[](int i)
  {
   if(i < 0 || i >= total) { printf("FORA_DO_VETOR %d de %d\n", i, total); fflush(stdout); exit(3); }
   return itens[i];
  }
template<typename T> const T &dynarray<T>::operator[](int i) const { return (*const_cast<dynarray<T> *>(this))[i]; }
template<typename T> int ArraySize(const dynarray<T> &a) { return a.total; }
template<typename T> int ArrayResize(dynarray<T> &a, int n, int reserva)
  {
   if(n > a.reserva)
     {
      a.reserva = n + reserva;
      T *novo = new T[a.reserva]();
      for(int i = 0; i < a.total; i++)
         novo[i] = a.itens[i];
      delete[] a.itens;
      a.itens = novo;
     }
   for(int i = a.total; i < n; i++)
      a.itens[i] = T();
   a.total = n;
   return n;
  }

const string          _Symbol = "GOLD";
const ENUM_TIMEFRAMES _Period = PERIOD_M1;
const int             _Digits = getenv("CASAS") ? atoi(getenv("CASAS")) : 2;

namespace sim
  {
   struct Conta { long login; int modo; int conectado; std::string moeda; };
   struct Posicao { ulong ticket; long login; datetime tempo; int lado; double volume, preco, sl, tp; long magico; };
   struct Negocio { ulong ticket, posicao; long login; datetime tempo; int tipo, entrada, motivo; double volume, preco, lucro; long magico; };
   struct Vela { datetime t; double o, h, l, c, sp, ema200, emaRecuo, sup, inf, atr; };

   Conta conta = {0, 0, 0, ""};
   int   sincronizada = 1, testador = 0, algo = 1;    // sincronizada = 0: conectou, mas as posicoes ainda nao chegaram
   int   recusar = 0;                                 // 1: a corretora recusa as alteracoes (mercado fechado)
   int   preso = 0;                                   // relatorio aberto em outro programa: 1 so da para ler, 2 nem isso
   datetime agora = 0;
   double bid = 0, ask = 0, desliz = 0.05;
   long   magico = 0;
   ulong  proximo = 1001;
   int    escolhida = -1;
   std::vector<Posicao> pos;
   std::vector<Negocio> neg;
   std::vector<size_t> historico;                     // negocios selecionados: so eles podem ser consultados
   std::vector<size_t> fila;                          // negocios que ainda vao avisar o robo
   std::vector<Vela> velas;
   std::vector<FILE *> arquivos;
   std::map<std::string, double> globais;
   std::string pasta, tela;

   std::string txt(const string &s) { return s.texto; }
   std::string txt(const char *s) { return s; }
   std::string txt(double v) { char b[64]; snprintf(b, sizeof b, "%g", v); return b; }
   std::string txt(long v) { char b[32]; snprintf(b, sizeof b, "%lld", v); return b; }
   std::string txt(ulong v) { return txt((long)v); }
   std::string txt(int v) { return txt((long)v); }
   std::string txt(uint v) { return txt((long)v); }
   template<typename... A> std::string junta(const A &... a) { std::string s; ((s += txt(a)), ...); return s; }

   // As posicoes que o MetaTrader mostra agora: so as da conta atual, e so depois de conectar e sincronizar.
   std::vector<int> visiveis()
     {
      std::vector<int> v;
      if(conta.conectado && sincronizada)
         for(size_t i = 0; i < pos.size(); i++)
            if(pos[i].login == conta.login)
               v.push_back((int)i);
      return v;
     }
   int achar(ulong ticket)
     {
      for(int i : visiveis())
         if(pos[i].ticket == ticket)
            return i;
      return -1;
     }
  }

template<typename... A> void Print(A... args) { printf("DIARIO %s\n", sim::junta(args...).c_str()); }
template<typename... A> void Alert(A... args) { printf("ALERTA %s\n", sim::junta(args...).c_str()); }
template<typename... A> void PrintFormat(string format, A...) { printf("DIARIO %s\n", format.texto); }

int      GetLastError() { return 0; }
datetime TimeCurrent() { return sim::agora; }
double   MathRound(double v) { return round(v); }
double   NormalizeDouble(double v, int casas) { double f = pow(10.0, casas); return round(v * f) / f; }
string   IntegerToString(long v, int, ushort) { return string(sim::txt(v).c_str()); }
string   DoubleToString(double v, int casas) { char b[64]; snprintf(b, sizeof b, "%.*f", casas, v); return string(b); }

int TerminalInfoInteger(ENUM_TERMINAL_INFO_INTEGER p)
  {
   return p == TERMINAL_CONNECTED ? sim::conta.conectado : p == TERMINAL_TRADE_ALLOWED ? sim::algo : 0;
  }

double SymbolInfoDouble(string, ENUM_SYMBOL_INFO_DOUBLE p)
  {
   double tick = pow(10.0, -_Digits);
   switch(p)
     {
      case SYMBOL_BID: return sim::bid;
      case SYMBOL_ASK: return sim::ask;
      case SYMBOL_POINT: case SYMBOL_TRADE_TICK_SIZE: return tick;
      case SYMBOL_VOLUME_MIN: case SYMBOL_VOLUME_STEP: return 0.01;
      case SYMBOL_VOLUME_MAX: return 50.0;
      default: return 100.0 * tick;                    // valor de um tick com 1 lote (100 oncas)
     }
  }
long SymbolInfoInteger(string, ENUM_SYMBOL_INFO_INTEGER p) { return p == SYMBOL_DIGITS ? _Digits : 0; }

int   PositionsTotal() { return (int)sim::visiveis().size(); }
ulong PositionGetTicket(int i)
  {
   std::vector<int> v = sim::visiveis();
   if(i < 0 || i >= (int)v.size())
      return 0;
   sim::escolhida = v[i];
   return sim::pos[v[i]].ticket;
  }
bool  PositionSelectByTicket(ulong ticket)
  {
   int i = sim::achar(ticket);
   if(i >= 0)
      sim::escolhida = i;
   return i >= 0;
  }
long  PositionGetInteger(ENUM_POSITION_PROPERTY_INTEGER p)
  {
   const sim::Posicao &x = sim::pos[sim::escolhida];
   return p == POSITION_TIME ? x.tempo : p == POSITION_MAGIC ? x.magico : (x.lado > 0 ? 0 : 1);
  }
string PositionGetString(ENUM_POSITION_PROPERTY_STRING) { return _Symbol; }

#ifdef ROBO_SCALP
// ------------------------------------------------------------------ OURO_Scalper8

namespace sim
  {
   bool contaDemo() { return testador || (conta.login > 0 && conta.conectado && conta.modo == ACCOUNT_TRADE_MODE_DEMO && conta.moeda != ""); }

   void ordem(const char *qual)                        // a trava: nenhuma ordem fora do testador ou da demo
     {
      if(!contaDemo())
         printf("PROIBIDO %s conta %lld modo %d conectado %d\n", qual, conta.login, conta.modo, conta.conectado);
     }

   void negocio(const Posicao &p, int entrada, int motivo, double preco)
     {
      Negocio n = {proximo++, p.ticket, p.login, agora, 0, entrada, motivo, p.volume, preco, 0.0, p.magico};
      n.tipo = (p.lado > 0) == (entrada == DEAL_ENTRY_IN) ? DEAL_TYPE_BUY : DEAL_TYPE_SELL;
      if(entrada == DEAL_ENTRY_OUT)
         n.lucro = (p.lado > 0 ? preco - p.preco : p.preco - preco) * p.volume * 100.0;
      if(motivo == DEAL_REASON_CLIENT)
         n.magico = 0;
      neg.push_back(n);
      fila.push_back(neg.size() - 1);
     }

   bool abrir(int lado, double volume, double sl, double tp)
     {
      ordem("abrir");
      Posicao p = {proximo++, conta.login, agora, lado, volume, lado > 0 ? ask : bid, sl, tp, magico};
      pos.push_back(p);
      negocio(p, DEAL_ENTRY_IN, DEAL_REASON_EXPERT, p.preco);
      printf("ENTRADA %lld %d %.8f %.8f %.8f %.2f %lld\n", agora, lado, p.preco, sl, tp, volume, conta.login);
      return true;
     }

   void fechar(size_t i, double preco, int motivo)
     {
      Posicao p = pos[i];
      negocio(p, DEAL_ENTRY_OUT, motivo, preco);
      printf("SAIDA %lld %lld %d %.8f %s %lld\n", p.tempo, agora, p.lado, neg.back().lucro / (p.volume * 100.0),
             motivo == DEAL_REASON_TP ? "alvo" : motivo == DEAL_REASON_SL ? "stop" :
             motivo == DEAL_REASON_CLIENT ? "mao" : "mercado", p.login);
      pos.erase(pos.begin() + i);
     }

   // A corretora confere stop e alvo com a maxima e a minima do candle; os dois no mesmo candle contam como stop.
   void corretora(double h, double l, double sp)
     {
      for(size_t i = pos.size(); i-- > 0;)
        {
         const Posicao p = pos[i];
         bool stop = p.lado > 0 ? l <= p.sl : h + sp >= p.sl;
         bool alvo = p.lado > 0 ? h >= p.tp : l + sp <= p.tp;
         if(stop)
            fechar(i, p.sl - p.lado * desliz, DEAL_REASON_SL);
         else if(alvo)
            fechar(i, p.tp, DEAL_REASON_TP);
        }
     }

   void avisar()                                       // os avisos chegam ao robo depois do OnTick, como no MetaTrader
     {
      while(!fila.empty())
        {
         Negocio n = neg[fila.front()];
         fila.erase(fila.begin());
         if(n.login != conta.login || !conta.conectado)
            continue;
         MqlTradeTransaction t;
         t.deal = n.ticket;
         t.type = TRADE_TRANSACTION_DEAL_ADD;
         t.symbol = _Symbol;
         OnTradeTransaction(t, MqlTradeRequest(), MqlTradeResult());
        }
     }

   void vela(const Vela &v)
     {
      velas.push_back(v);
      agora = v.t; bid = v.o; ask = v.o + v.sp;
      OnTick();
      avisar();
      corretora(v.h, v.l, v.sp);
      avisar();
      agora = v.t + 59; bid = v.c; ask = v.c + v.sp;
      OnTick();
      avisar();
     }

   void fecharNaMao()                                  // o usuario fecha o que estiver aberto nesta conta
     {
      for(size_t i = pos.size(); i-- > 0;)
         if(pos[i].login == conta.login)
            fechar(i, pos[i].lado > 0 ? bid : ask, DEAL_REASON_CLIENT);
      avisar();
     }

   const Negocio *acharNegocio(ulong ticket)
     {
      for(size_t i : historico)
         if(neg[i].ticket == ticket)
            return &neg[i];
      return NULL;
     }

   bool parametro(const std::string &nome, double v)
     {
      if(nome == "Regra") Regra = (ENUM_REGRA_SCALP)(int)v;
      else if(nome == "StopDolares") StopDolares = v;
      else if(nome == "MaxOperacoesDia") MaxOperacoesDia = (int)v;
      else if(nome == "MaxPerdasDia") MaxPerdasDia = (int)v;
      else return false;
      return true;
     }
  }

template<typename... A> void Comment(A... args) { sim::tela = sim::junta(args...); }

long   AccountInfoInteger(ENUM_ACCOUNT_INFO_INTEGER p) { return p == ACCOUNT_LOGIN ? sim::conta.login : sim::conta.modo; }
string AccountInfoString(ENUM_ACCOUNT_INFO_STRING) { return string(sim::conta.moeda.c_str()); }
int    MQLInfoInteger(ENUM_MQL_INFO_INTEGER p) { return p == MQL_TRADE_ALLOWED ? 1 : p == MQL_TESTER ? sim::testador : 0; }
string SymbolInfoString(string, ENUM_SYMBOL_INFO_STRING) { return "USD"; }
bool   StringToUpper(string &s) { for(char *c = s.texto; *c; c++) *c = (char)toupper(*c); return true; }
int    StringFind(string s, string parte, int de)
  {
   const char *onde = strstr(s.texto + de, parte.texto);
   return onde ? (int)(onde - s.texto) : -1;
  }
double MathFloor(double v) { return floor(v); }

int  iMA(string, ENUM_TIMEFRAMES, int periodo, int, ENUM_MA_METHOD, ENUM_APPLIED_PRICE) { return periodo == 200 ? 1 : 2; }
int  iBands(string, ENUM_TIMEFRAMES, int, int, double, ENUM_APPLIED_PRICE) { return 3; }
int  iATR(string, ENUM_TIMEFRAMES, int) { return 4; }
bool IndicatorRelease(int) { return true; }
int  CopyBuffer(int handle, int buffer, int de, int quantos, dynarray<double> &b)
  {
   int i = (int)sim::velas.size() - 1 - de;
   if(de < 1)
      printf("OLHOU_FUTURO indicador %d\n", handle);   // o candle de agora ainda esta se formando
   if(quantos != 1 || i < 0)
      return 0;
   const sim::Vela &v = sim::velas[i];
   double x = handle == 1 ? v.ema200 : handle == 2 ? v.emaRecuo : handle == 4 ? v.atr : buffer == 1 ? v.sup : v.inf;
   ArrayResize(b, 1);
   b[0] = x != x ? EMPTY_VALUE : x;                    // nan: o indicador ainda nao tem valor
   return 1;
  }
int  CopyRates(string, ENUM_TIMEFRAMES, int de, int quantos, dynarray<MqlRates> &r)
  {
   int ultimo = (int)sim::velas.size() - 1 - de, primeiro = ultimo - quantos + 1;
   if(de < 1)
      printf("OLHOU_FUTURO candles\n");
   if(primeiro < 0)
      return -1;
   ArrayResize(r, quantos);
   for(int i = 0; i < quantos; i++)
     {
      const sim::Vela &v = sim::velas[primeiro + i];
      r[i].time = v.t; r[i].open = v.o; r[i].high = v.h; r[i].low = v.l; r[i].close = v.c;
     }
   return quantos;
  }
datetime iTime(const string, ENUM_TIMEFRAMES, int n)
  {
   int i = (int)sim::velas.size() - 1 - n;
   return i < 0 ? 0 : sim::velas[i].t;
  }

bool SymbolInfoTick(string, MqlTick &t) { t.time = sim::agora; t.bid = sim::bid; t.ask = sim::ask; return sim::bid > 0; }
bool SymbolInfoSessionTrade(string, ENUM_DAY_OF_WEEK, uint i, datetime &de, datetime &ate)
  {
   if(i > 1)
      return false;
   de = i == 0 ? 0 : 23 * 3600;                        // pausa diaria das 22h as 23h, como nas series dos testes
   ate = i == 0 ? 22 * 3600 : 24 * 3600;
   return true;
  }
bool TimeToStruct(datetime t, MqlDateTime &d)
  {
   time_t x = (time_t)t;
   struct tm g;
   gmtime_r(&x, &g);
   d.year = g.tm_year + 1900; d.mon = g.tm_mon + 1; d.day = g.tm_mday; d.hour = g.tm_hour; d.min = g.tm_min;
   d.sec = g.tm_sec; d.day_of_week = g.tm_wday; d.day_of_year = g.tm_yday;
   return true;
  }
string TimeToString(datetime t, int)
  {
   MqlDateTime d;
   TimeToStruct(t, d);
   char b[40];
   snprintf(b, sizeof b, "%04d.%02d.%02d %02d:%02d:%02d", d.year, d.mon, d.day, d.hour, d.min, d.sec);
   return string(b);
  }

int FileOpen(string nome, int modo, short, uint)
  {
   if((modo & FILE_COMMON) == 0 || sim::preso == 2 || (sim::preso == 1 && (modo & FILE_WRITE) != 0))
      return INVALID_HANDLE;
   std::string caminho = sim::pasta + "/" + nome.texto;
   FILE *f = fopen(caminho.c_str(), (modo & FILE_WRITE) != 0 ? "r+b" : "rb");
   if(!f && (modo & FILE_WRITE) != 0)
      f = fopen(caminho.c_str(), "w+b");
   if(!f)
      return INVALID_HANDLE;
   sim::arquivos.push_back(f);
   return (int)sim::arquivos.size() - 1;
  }
bool FileIsExist(const string nome, int comum)
  {
   FILE *f = comum == FILE_COMMON ? fopen((sim::pasta + "/" + nome.texto).c_str(), "rb") : NULL;
   if(f)
      fclose(f);
   return f != NULL;
  }
bool FileIsEnding(int h)
  {
   int c = fgetc(sim::arquivos[h]);
   ungetc(c, sim::arquivos[h]);
   return c == EOF;
  }
string FileReadString(int h, int)                      // arquivo de texto: uma linha por vez, sem o fim de linha
  {
   std::string s;
   for(int c = fgetc(sim::arquivos[h]); c != EOF && c != '\n'; c = fgetc(sim::arquivos[h]))
      if(c != '\r')
         s += (char)c;
   return string(s.c_str());
  }
ulong FileSize(int h) { FILE *f = sim::arquivos[h]; fseek(f, 0, 2); return (ulong)ftell(f); }
bool  FileSeek(int h, long de, ENUM_FILE_POSITION origem) { return fseek(sim::arquivos[h], de, (int)origem) == 0; }
uint  FileWriteString(int h, const string s, int) { return (uint)fwrite(s.texto, 1, strlen(s.texto), sim::arquivos[h]); }
void  FileClose(int h) { fclose(sim::arquivos[h]); sim::arquivos[h] = NULL; }
bool  FileDelete(const string nome, int) { return remove((sim::pasta + "/" + nome.texto).c_str()) == 0; }

bool HistorySelect(datetime de, datetime ate)
  {
   sim::historico.clear();
   for(size_t i = 0; i < sim::neg.size(); i++)
      if(sim::neg[i].login == sim::conta.login && sim::neg[i].tempo >= de && sim::neg[i].tempo <= ate)
         sim::historico.push_back(i);
   return true;
  }
bool HistorySelectByPosition(long posicao)
  {
   sim::historico.clear();
   for(size_t i = 0; i < sim::neg.size(); i++)
      if(sim::neg[i].login == sim::conta.login && (long)sim::neg[i].posicao == posicao)
         sim::historico.push_back(i);
   return !sim::historico.empty();
  }
bool  HistoryDealSelect(ulong ticket)                  // como no MetaTrader: troca a lista selecionada por este negocio
  {
   for(size_t i = 0; i < sim::neg.size(); i++)
      if(sim::neg[i].ticket == ticket && sim::neg[i].login == sim::conta.login)
        {
         sim::historico.assign(1, i);
         return true;
        }
   return false;
  }
int   HistoryDealsTotal() { return (int)sim::historico.size(); }
ulong HistoryDealGetTicket(int i) { return i < 0 || i >= HistoryDealsTotal() ? 0 : sim::neg[sim::historico[i]].ticket; }
long  HistoryDealGetInteger(ulong ticket, ENUM_DEAL_PROPERTY_INTEGER p)
  {
   const sim::Negocio *n = sim::acharNegocio(ticket);
   if(!n)
      return 0;
   switch(p)
     {
      case DEAL_TIME: return n->tempo;
      case DEAL_TYPE: return n->tipo;
      case DEAL_ENTRY: return n->entrada;
      case DEAL_MAGIC: return n->magico;
      case DEAL_REASON: return n->motivo;
      default: return (long)n->posicao;
     }
  }
double HistoryDealGetDouble(ulong ticket, ENUM_DEAL_PROPERTY_DOUBLE p)
  {
   const sim::Negocio *n = sim::acharNegocio(ticket);
   return !n ? 0.0 : p == DEAL_VOLUME ? n->volume : p == DEAL_PRICE ? n->preco : p == DEAL_PROFIT ? n->lucro : 0.0;
  }
string HistoryDealGetString(ulong, ENUM_DEAL_PROPERTY_STRING) { return _Symbol; }

void   CTrade::SetExpertMagicNumber(const ulong m) { sim::magico = (long)m; }
void   CTrade::SetDeviationInPoints(const ulong) {}
bool   CTrade::SetTypeFillingBySymbol(const string) { return true; }
bool   CTrade::Buy(const double v, const string, double, const double sl, const double tp, const string) { return sim::abrir(1, v, sl, tp); }
bool   CTrade::Sell(const double v, const string, double, const double sl, const double tp, const string) { return sim::abrir(-1, v, sl, tp); }
bool   CTrade::PositionClose(const ulong ticket)
  {
   sim::ordem("fechar");
   int i = sim::achar(ticket);
   if(i < 0)
      return false;
   int lado = sim::pos[i].lado;
   sim::fechar(i, (lado > 0 ? sim::bid : sim::ask) - lado * sim::desliz, DEAL_REASON_EXPERT);
   return true;
  }
uint   CTrade::ResultRetcode() const { return TRADE_RETCODE_DONE; }
string CTrade::ResultRetcodeDescription() const { return "ok"; }

#else
// ------------------------------------------------------------------ OURO_StopAlvo

long   AccountInfoInteger(ENUM_ACCOUNT_INFO_INTEGER p) { return p == ACCOUNT_LOGIN ? sim::conta.login : sim::conta.conectado; }
int    MQLInfoInteger(ENUM_MQL_INFO_INTEGER) { return 1; }
bool   EventSetTimer(int) { return true; }
void   EventKillTimer() {}
double PositionGetDouble(ENUM_POSITION_PROPERTY_DOUBLE p)
  {
   const sim::Posicao &x = sim::pos[sim::escolhida];
   return p == POSITION_PRICE_OPEN ? x.preco : p == POSITION_SL ? x.sl : p == POSITION_TP ? x.tp : x.volume;
  }
bool     GlobalVariableCheck(const string n) { return sim::globais.count(n.texto) > 0; }
double   GlobalVariableGet(const string n) { return sim::globais.count(n.texto) ? sim::globais[n.texto] : 0.0; }
datetime GlobalVariableSet(const string n, double v) { sim::globais[n.texto] = v; return sim::agora; }
bool     CTrade::PositionModify(const ulong ticket, const double sl, const double tp)
  {
   int i = sim::achar(ticket);
   if(i < 0 || sim::recusar)
      return false;
   sim::pos[i].sl = sl;
   sim::pos[i].tp = tp;
   printf("MODIFICOU %lld %.2f %.2f\n", (long)ticket, sl, tp);
   return true;
  }
uint     CTrade::ResultRetcode() const { return sim::recusar ? TRADE_RETCODE_MARKET_CLOSED : TRADE_RETCODE_DONE; }
string   CTrade::ResultRetcodeDescription() const { return "ok"; }
#endif

// Comandos, um por linha. Os dois robos: conta, sincronizada, algo, init, deinit. Scalp: param, testador, vela,
// mao, preso, tela. Stop e alvo: preco, posicao, stop, fechou, recusar, segundo, relogio.
int main(int argc, char **argv)
  {
   sim::pasta = argc > 1 ? argv[1] : ".";
   char cmd[40], s[80];
   while(scanf("%39s", cmd) == 1)
     {
      std::string c = cmd;
      if(c == "conta")
        {
         if(scanf("%lld %d %d %79s", &sim::conta.login, &sim::conta.modo, &sim::conta.conectado, s) != 4) return 2;
         sim::conta.moeda = strcmp(s, "-") == 0 ? "" : s;
        }
      else if(c == "sincronizada") { if(scanf("%d", &sim::sincronizada) != 1) return 2; }
      else if(c == "algo") { if(scanf("%d", &sim::algo) != 1) return 2; }
      else if(c == "init") printf("INIT %d\n", (int)OnInit());
      else if(c == "deinit") { int r; if(scanf("%d", &r) != 1) return 2; OnDeinit(r); }
#ifdef ROBO_SCALP
      else if(c == "param") { double v; if(scanf("%79s %lf", s, &v) != 2 || !sim::parametro(s, v)) return 2; }
      else if(c == "testador") { if(scanf("%d", &sim::testador) != 1) return 2; }
      else if(c == "mao") sim::fecharNaMao();
      else if(c == "preso") { if(scanf("%d", &sim::preso) != 1) return 2; }
      else if(c == "tela") { std::string t = sim::tela; for(char &x : t) if(x == '\n') x = '|'; printf("TELA %s\n", t.c_str()); }
      else if(c == "vela")
        {
         sim::Vela v;
         if(scanf("%lld %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf", &v.t, &v.o, &v.h, &v.l, &v.c, &v.sp, &v.ema200,
                  &v.emaRecuo, &v.sup, &v.inf, &v.atr) != 11) return 2;
         sim::vela(v);
        }
#else
      else if(c == "preco") { if(scanf("%lf %lf", &sim::bid, &sim::ask) != 2) return 2; }
      else if(c == "posicao")
        {
         sim::Posicao p;
         if(scanf("%llu %lld %lld %d %lf %lf %lf %lld", &p.ticket, &p.login, &p.tempo, &p.lado, &p.preco, &p.sl, &p.tp,
                  &p.magico) != 8) return 2;
         p.volume = 0.01;
         sim::pos.push_back(p);
        }
      else if(c == "stop")                             // o usuario muda o stop e o alvo a mao
        {
         ulong t; double sl, tp;
         if(scanf("%llu %lf %lf", &t, &sl, &tp) != 3) return 2;
         for(sim::Posicao &p : sim::pos)
            if(p.ticket == t) { p.sl = sl; p.tp = tp; }
        }
      else if(c == "fechou")                           // o usuario fecha a posicao
        {
         ulong t;
         if(scanf("%llu", &t) != 1) return 2;
         for(size_t i = sim::pos.size(); i-- > 0;)
            if(sim::pos[i].ticket == t) sim::pos.erase(sim::pos.begin() + i);
        }
      else if(c == "recusar") { if(scanf("%d", &sim::recusar) != 1) return 2; }
      else if(c == "segundo") { if(scanf("%lld", &sim::agora) != 1) return 2; OnTimer(); }
      else if(c == "relogio") { if(scanf("%lld", &sim::agora) != 1) return 2; }
#endif
      else { printf("COMANDO_DESCONHECIDO %s\n", cmd); return 2; }
     }
   return 0;
  }
