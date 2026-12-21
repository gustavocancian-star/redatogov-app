// MetaTrader 5 SIMULADO para EXECUTAR o indicador OURO_Marcacoes fora do terminal (tests/test_marcacoes_layout.py).
//
// Diferente de mql5_shim.h (que so declara as funcoes, para checar a sintaxe), aqui as funcoes funcionam:
// os objetos ficam numa lista, o arquivo de marcacoes e lido do disco e o grafico tem largura, altura,
// escala e margem a direita, para converter horario/preco em pixels. Serve para conferir onde o quadro e
// os textos ficam e se a logica do indicador nao estoura um vetor (no MetaTrader 5 isso derruba o indicador).
// NAO e o MetaTrader 5: a fonte, o desenho e o terminal de verdade nao estao aqui.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

typedef unsigned char  uchar;
typedef unsigned short ushort;
typedef unsigned int   uint;
typedef long long      datetime;
typedef unsigned int   color;

// ------------------------------------------------------------------ texto (UTF-32 por dentro, UTF-8 nas pontas)
inline std::u32string utf8_to_u32(const std::string &b)
  {
   std::u32string out;
   for(size_t i = 0; i < b.size();)
     {
      unsigned char c = (unsigned char)b[i];
      char32_t cp = c;
      int extra = 0;
      if(c >= 0xF0) { cp = c & 0x07; extra = 3; }
      else if(c >= 0xE0) { cp = c & 0x0F; extra = 2; }
      else if(c >= 0xC0) { cp = c & 0x1F; extra = 1; }
      for(int k = 1; k <= extra && i + k < b.size(); k++)
         cp = (cp << 6) | ((unsigned char)b[i + k] & 0x3F);
      out.push_back(cp);
      i += 1 + extra;
     }
   return out;
  }

inline std::string u32_to_utf8(const std::u32string &u)
  {
   std::string out;
   for(char32_t cp : u)
     {
      if(cp < 0x80) out.push_back((char)cp);
      else if(cp < 0x800) { out.push_back((char)(0xC0 | (cp >> 6))); out.push_back((char)(0x80 | (cp & 0x3F))); }
      else if(cp < 0x10000)
        {
         out.push_back((char)(0xE0 | (cp >> 12)));
         out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
         out.push_back((char)(0x80 | (cp & 0x3F)));
        }
      else
        {
         out.push_back((char)(0xF0 | (cp >> 18)));
         out.push_back((char)(0x80 | ((cp >> 12) & 0x3F)));
         out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
         out.push_back((char)(0x80 | (cp & 0x3F)));
        }
     }
   return out;
  }

struct string
  {
   std::u32string s;
   string() {}
   string(const char *text) : s(utf8_to_u32(text)) {}
   explicit string(const std::u32string &u) : s(u) {}
   string &operator+=(const string &o) { s += o.s; return *this; }
   std::string utf8() const { return u32_to_utf8(s); }
  };
inline string operator+(const string &a, const string &b) { return string(a.s + b.s); }
inline bool   operator==(const string &a, const string &b) { return a.s == b.s; }
inline bool   operator!=(const string &a, const string &b) { return a.s != b.s; }

// vetor dinamico com conferencia de limite (no MQL5, indice fora do vetor derruba o programa)
template<typename T> struct dynarray
  {
   std::deque<T> v;
   T &operator[](int i)
     {
      if(i < 0 || i >= (int)v.size()) { fprintf(stderr, "ERRO: indice %d fora do vetor (tamanho %d)\n", i, (int)v.size()); exit(3); }
      return v[i];
     }
   const T &operator[](int i) const
     {
      if(i < 0 || i >= (int)v.size()) { fprintf(stderr, "ERRO: indice %d fora do vetor (tamanho %d)\n", i, (int)v.size()); exit(3); }
      return v[i];
     }
  };
template<typename T> int ArrayResize(dynarray<T> &a, int n, int reserve = 0) { a.v.resize(n); return n; }

inline color color_rgb(int r, int g, int b) { return (color)(r | (g << 8) | (b << 16)); }

// ------------------------------------------------------------------ constantes (so as que o indicador usa)
enum ENUM_TIMEFRAMES { PERIOD_CURRENT, PERIOD_M1, PERIOD_M2, PERIOD_M3, PERIOD_M5, PERIOD_M15, PERIOD_H1, PERIOD_H4, PERIOD_D1 };
enum ENUM_CHART_PROPERTY_INTEGER { CHART_SHIFT, CHART_SCALE, CHART_WIDTH_IN_PIXELS, CHART_HEIGHT_IN_PIXELS };
enum ENUM_CHART_PROPERTY_DOUBLE { CHART_SHIFT_SIZE };
enum ENUM_SYMBOL_INFO_DOUBLE { SYMBOL_BID, SYMBOL_ASK };
enum ENUM_TERMINAL_INFO_INTEGER { TERMINAL_BUILD, TERMINAL_SCREEN_DPI };
enum ENUM_OBJECT { OBJ_TREND, OBJ_RECTANGLE, OBJ_ARROW, OBJ_TEXT, OBJ_VLINE, OBJ_LABEL };
enum ENUM_OBJECT_PROPERTY_INTEGER
  {
   OBJPROP_COLOR, OBJPROP_BACK, OBJPROP_SELECTABLE, OBJPROP_HIDDEN, OBJPROP_STYLE, OBJPROP_WIDTH, OBJPROP_RAY_RIGHT,
   OBJPROP_RAY_LEFT, OBJPROP_FILL, OBJPROP_ARROWCODE, OBJPROP_FONTSIZE, OBJPROP_ANCHOR, OBJPROP_CORNER,
   OBJPROP_XDISTANCE, OBJPROP_YDISTANCE
  };
enum ENUM_OBJECT_PROPERTY_STRING { OBJPROP_TEXT, OBJPROP_TOOLTIP, OBJPROP_FONT };
enum ENUM_ANCHOR_POINT { ANCHOR_LEFT_UPPER, ANCHOR_LEFT_LOWER, ANCHOR_RIGHT_UPPER, ANCHOR_RIGHT_LOWER };
enum ENUM_BASE_CORNER { CORNER_LEFT_UPPER, CORNER_RIGHT_UPPER, CORNER_RIGHT_LOWER };
enum ENUM_CHART_EVENT { CHARTEVENT_CHART_CHANGE };
enum ENUM_CUSTOMIND_PROPERTY_STRING { INDICATOR_SHORTNAME };
enum ENUM_INIT_RETCODE { INIT_SUCCEEDED, INIT_FAILED };

const int  INVALID_HANDLE = -1;
const int  FILE_READ = 1, FILE_TXT = 16, FILE_ANSI = 32, FILE_SHARE_READ = 128, FILE_SHARE_WRITE = 256;
const uint CP_ACP = 0, CP_UTF8 = 65001;

// ------------------------------------------------------------------ o grafico simulado
struct SimChart
  {
   int      W = 1200, H = 620, scale = 3, dpi = 96, period = 300;
   double   shift = 18.0, pmin = 0.0, pmax = 1.0, bid = 0.0;
   bool     shift_on = true;
   datetime last = 0, now = 0;
   std::string files = ".";
  };
inline SimChart g_sim;

string          _Symbol = "GOLD";
ENUM_TIMEFRAMES _Period = PERIOD_M5;
int             _Digits = 2;

inline double sim_xlast() { return g_sim.W * (1.0 - (g_sim.shift_on ? g_sim.shift : 0.0) / 100.0); }
inline double sim_bar() { return (double)(1 << g_sim.scale); }
inline double sim_x(datetime t) { return sim_xlast() + (double)(t - g_sim.last) / g_sim.period * sim_bar(); }
inline double sim_y(double p) { return (g_sim.pmax - p) / (g_sim.pmax - g_sim.pmin) * g_sim.H; }

// ------------------------------------------------------------------ funcoes
template<typename... A> void Print(A... args) {}
inline void     ResetLastError() {}
inline datetime TimeGMT() { return g_sim.now; }
inline double   MathAbs(double v) { return std::fabs(v); }
inline double   MathCeil(double v) { return std::ceil(v); }
inline int      TerminalInfoInteger(ENUM_TERMINAL_INFO_INTEGER p) { return p == TERMINAL_SCREEN_DPI ? g_sim.dpi : 0; }
inline double   SymbolInfoDouble(string name, ENUM_SYMBOL_INFO_DOUBLE p) { return g_sim.bid; }

inline int    StringLen(string s) { return (int)s.s.size(); }
inline int    StringFind(string s, string m, int start = 0)
  {
   size_t p = s.s.find(m.s, (size_t)start);
   return p == std::u32string::npos ? -1 : (int)p;
  }
inline string StringSubstr(string s, int start, int len = -1)
  {
   if(start < 0 || start >= (int)s.s.size()) return string();
   return string(len < 0 ? s.s.substr(start) : s.s.substr(start, len));
  }
inline ushort StringGetCharacter(string s, int pos) { return pos >= 0 && pos < (int)s.s.size() ? (ushort)s.s[pos] : 0; }
inline int    StringSplit(const string text, const ushort sep, dynarray<string> &res)
  {
   res.v.clear();
   if(text.s.empty()) return 0;
   std::u32string cur;
   for(char32_t c : text.s)
     {
      if(c == sep) { res.v.push_back(string(cur)); cur.clear(); }
      else cur.push_back(c);
     }
   res.v.push_back(string(cur));
   return (int)res.v.size();
  }
inline long   StringToInteger(string v) { return std::strtol(v.utf8().c_str(), nullptr, 10); }
inline double StringToDouble(string v) { return std::strtod(v.utf8().c_str(), nullptr); }
inline color  StringToColor(string v)
  {
   int r = 0, g = 0, b = 0;
   std::sscanf(v.utf8().c_str(), "%d,%d,%d", &r, &g, &b);
   return color_rgb(r, g, b);
  }
inline string IntegerToString(long n, int len = 0, ushort fill = ' ') { return string(std::to_string(n).c_str()); }
inline string DoubleToString(double v, int digits = 8)
  {
   char buf[64];
   std::snprintf(buf, sizeof(buf), "%.*f", digits, v);
   return string(buf);
  }

// arquivo (o caminho e relativo a pasta MQL5\Files simulada)
struct SimFile { std::vector<std::string> lines; size_t pos = 0; };
inline std::map<int, SimFile> g_files;
inline int FileOpen(string name, int flags, short delimiter = '\t', uint codepage = CP_ACP)
  {
   std::string path = name.utf8();
   std::replace(path.begin(), path.end(), '\\', '/');
   std::ifstream f(g_sim.files + "/" + path, std::ios::binary);
   if(!f) return INVALID_HANDLE;
   std::stringstream ss;
   ss << f.rdbuf();
   std::string all = ss.str(), cur;
   SimFile sf;
   for(char c : all)
     {
      if(c == '\n') { sf.lines.push_back(cur); cur.clear(); }
      else cur.push_back(c);                    // o "\r" fica: o indicador tem de tirar
     }
   if(!cur.empty()) sf.lines.push_back(cur);
   int h = (int)g_files.size() + 1;
   g_files[h] = sf;
   return h;
  }
inline bool   FileIsEnding(int h) { return g_files[h].pos >= g_files[h].lines.size(); }
inline string FileReadString(int h, int length = -1) { SimFile &f = g_files[h]; return string(f.lines[f.pos++].c_str()); }
inline void   FileClose(int h) { g_files.erase(h); }

// objetos
struct SimObj
  {
   std::string name;
   int type = 0;
   datetime t[2] = {0, 0};
   double p[2] = {0.0, 0.0};
   std::map<int, long long> ints;
   std::map<int, std::string> strs;
  };
inline std::vector<SimObj> g_objs;
inline int sim_find(const std::string &n)
  {
   for(size_t i = 0; i < g_objs.size(); i++)
      if(g_objs[i].name == n) return (int)i;
   return -1;
  }
inline bool ObjectCreate(long chart_id, string name, ENUM_OBJECT type, int sub_window, datetime time1, double price1,
                         datetime time2 = 0, double price2 = 0)
  {
   if(sim_find(name.utf8()) >= 0) return false;
   SimObj o;
   o.name = name.utf8();
   o.type = type;
   o.t[0] = time1; o.p[0] = price1; o.t[1] = time2; o.p[1] = price2;
   g_objs.push_back(o);
   return true;
  }
inline bool ObjectMove(long chart_id, string name, int point_index, datetime time, double price)
  {
   int i = sim_find(name.utf8());
   if(i < 0 || point_index < 0 || point_index > 1) return false;
   g_objs[i].t[point_index] = time;
   g_objs[i].p[point_index] = price;
   return true;
  }
inline bool ObjectDelete(long chart_id, string name)
  {
   int i = sim_find(name.utf8());
   if(i < 0) return false;
   g_objs.erase(g_objs.begin() + i);
   return true;
  }
inline int    ObjectFind(long chart_id, string name) { return sim_find(name.utf8()) >= 0 ? 0 : -1; }
inline string ObjectName(long chart_id, int pos, int sub_window = -1, int type = -1) { return string(g_objs.at(pos).name.c_str()); }
inline int    ObjectsTotal(long chart_id, int sub_window = -1, int type = -1) { return (int)g_objs.size(); }
inline int    ObjectsDeleteAll(long chart_id, const string prefix, int sub_window = -1, int object_type = -1)
  {
   std::string p = prefix.utf8();
   size_t before = g_objs.size();
   g_objs.erase(std::remove_if(g_objs.begin(), g_objs.end(), [&](const SimObj &o) { return o.name.rfind(p, 0) == 0; }),
                g_objs.end());
   return (int)(before - g_objs.size());
  }
inline bool ObjectSetInteger(long chart_id, string name, ENUM_OBJECT_PROPERTY_INTEGER prop_id, long long v)
  {
   int i = sim_find(name.utf8());
   if(i < 0) return false;
   g_objs[i].ints[prop_id] = v;
   return true;
  }
inline bool ObjectSetString(long chart_id, string name, ENUM_OBJECT_PROPERTY_STRING prop_id, string v)
  {
   int i = sim_find(name.utf8());
   if(i < 0) return false;
   g_objs[i].strs[prop_id] = v.utf8();
   return true;
  }

// grafico
inline void ChartRedraw(long chart_id = 0) {}
inline bool ChartSetInteger(long chart_id, ENUM_CHART_PROPERTY_INTEGER prop_id, long long value)
  {
   if(prop_id == CHART_SHIFT) g_sim.shift_on = value != 0;
   return true;
  }
inline bool ChartSetDouble(long chart_id, ENUM_CHART_PROPERTY_DOUBLE prop_id, double value)
  {
   if(prop_id == CHART_SHIFT_SIZE) g_sim.shift = value;
   return true;
  }
inline double ChartGetDouble(long chart_id, ENUM_CHART_PROPERTY_DOUBLE prop_id, int sub_window = 0) { return g_sim.shift; }
inline long long ChartGetInteger(long chart_id, ENUM_CHART_PROPERTY_INTEGER prop_id, int sub_window = 0)
  {
   switch(prop_id)
     {
      case CHART_SHIFT: return g_sim.shift_on;
      case CHART_SCALE: return g_sim.scale;
      case CHART_WIDTH_IN_PIXELS: return g_sim.W;
      case CHART_HEIGHT_IN_PIXELS: return g_sim.H;
     }
   return 0;
  }
inline bool ChartTimePriceToXY(long chart_id, int sub_window, datetime time, double price, int &x, int &y)
  {
   x = (int)std::lround(sim_x(time));
   y = (int)std::lround(sim_y(price));
   return true;
  }
inline bool ChartXYToTimePrice(long chart_id, int x, int y, int &sub_window, datetime &time, double &price)
  {
   sub_window = 0;
   price = g_sim.pmax - (double)y / g_sim.H * (g_sim.pmax - g_sim.pmin);
   time = g_sim.last + (datetime)std::floor((x - sim_xlast()) / sim_bar()) * g_sim.period;
   return true;
  }
inline datetime iTime(const string symbol, ENUM_TIMEFRAMES timeframe, int shift) { return g_sim.last - (datetime)shift * g_sim.period; }
inline int      PeriodSeconds(ENUM_TIMEFRAMES period = PERIOD_CURRENT) { return g_sim.period; }

inline bool EventSetTimer(int seconds) { return true; }
inline void EventKillTimer() {}
inline bool IndicatorSetString(ENUM_CUSTOMIND_PROPERTY_STRING prop_id, string prop_value) { return true; }

// ------------------------------------------------------------------ saida: os objetos em JSON (uma linha cada)
inline std::string sim_json_str(const std::string &s)
  {
   std::string o = "\"";
   for(unsigned char c : s)
     {
      if(c == '"' || c == '\\') { o.push_back('\\'); o.push_back((char)c); }
      else if(c == '\n') o += "\\n";
      else if(c == '\r') o += "\\r";
      else if(c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
      else o.push_back((char)c);
     }
   return o + "\"";
  }

inline void sim_dump()
  {
   static const char *IN[] = {"color", "back", "selectable", "hidden", "style", "width", "ray_right", "ray_left", "fill",
                              "arrowcode", "fontsize", "anchor", "corner", "xdistance", "ydistance"};
   static const char *ST[] = {"text", "tooltip", "font"};
   std::printf("{\"chart\":{\"W\":%d,\"H\":%d,\"scale\":%d,\"shift\":%.2f,\"shift_on\":%d,\"last\":%lld,\"period\":%d,"
               "\"pmin\":%.5f,\"pmax\":%.5f,\"dpi\":%d}}\n", g_sim.W, g_sim.H, g_sim.scale, g_sim.shift, g_sim.shift_on ? 1 : 0,
               g_sim.last, g_sim.period, g_sim.pmin, g_sim.pmax, g_sim.dpi);
   for(const SimObj &o : g_objs)
     {
      std::printf("{\"name\":%s,\"type\":%d,\"t\":[%lld,%lld],\"p\":[%.5f,%.5f]", sim_json_str(o.name).c_str(), o.type,
                  o.t[0], o.t[1], o.p[0], o.p[1]);
      for(auto &kv : o.ints) std::printf(",\"%s\":%lld", IN[kv.first], kv.second);
      for(auto &kv : o.strs) std::printf(",\"%s\":%s", ST[kv.first], sim_json_str(kv.second).c_str());
      std::printf("}\n");
     }
  }

// le a configuracao do grafico simulado (variaveis de ambiente SIM_*)
inline void sim_setup()
  {
   auto env = [](const char *k, const char *d) { const char *v = std::getenv(k); return std::string(v ? v : d); };
   g_sim.W = std::stoi(env("SIM_W", "1200"));
   g_sim.H = std::stoi(env("SIM_H", "620"));
   g_sim.scale = std::stoi(env("SIM_SCALE", "3"));
   g_sim.dpi = std::stoi(env("SIM_DPI", "96"));
   g_sim.period = std::stoi(env("SIM_PERIOD", "300"));
   g_sim.shift = std::stod(env("SIM_SHIFT", "18"));
   g_sim.shift_on = env("SIM_SHIFT_ON", "1") == "1";
   g_sim.pmin = std::stod(env("SIM_PMIN", "0"));
   g_sim.pmax = std::stod(env("SIM_PMAX", "1"));
   g_sim.bid = std::stod(env("SIM_BID", "0"));
   g_sim.last = std::stoll(env("SIM_LAST", "0"));
   g_sim.now = std::stoll(env("SIM_NOW", "0"));
   g_sim.files = env("SIM_FILES", ".");
   _Symbol = string(env("SIM_SYMBOL", "GOLD").c_str());
   std::string tf = env("SIM_TF", "5m");
   _Period = tf == "1m" ? PERIOD_M1 : tf == "15m" ? PERIOD_M15 : tf == "1h" ? PERIOD_H1 : tf == "4h" ? PERIOD_H4 : PERIOD_M5;
  }
