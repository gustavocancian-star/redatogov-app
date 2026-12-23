// MetaTrader 5 SIMULADO, para EXECUTAR nos testes o indicador e os scripts de grafico do Gold TFM.
//
// O teste junta, nesta ordem: cabecalhos do C++, mql5_shim.h (que so declara as funcoes do MQL5), o .mq5 traduzido
// e este arquivo, que da corpo as funcoes: graficos com largura, altura, zoom e margem a direita, candles, objetos,
// modelos (templates), indicadores, variaveis globais e os arquivos de MQL5\Files. Depois compila e conversa com o
// programa por texto (veja main() no fim).
//
// NAO e o MetaTrader 5: a fonte de verdade, o desenho e os tempos do terminal nao estao aqui. Serve para conferir a
// logica: onde cada coisa fica, o que aparece em cada modo, o mouse, os cliques e o que e gravado.
//
// O shim troca "long" por "long long", como no MQL5: por isso os %lld e nenhum #include do sistema aqui.
#include "mql5_base.h"

namespace sim
  {
   struct Vela { datetime t; double o, h, l, c; };
   struct Obj
     {
      std::string nome;
      int tipo;
      datetime t[2];
      double p[2];
      std::map<int, long> n;
      std::map<int, std::string> s;
     };
   struct Grafico
     {
      long id;
      std::string simbolo;
      ENUM_TIMEFRAMES periodo;
      std::map<int, long> n;                              // propriedades inteiras
      std::map<int, double> d;                            // propriedades reais
      std::vector<std::vector<std::string> > janelas;     // nomes curtos dos indicadores de cada janela
      std::vector<Obj> objs;
      std::string robo;                                   // robo do grafico: um modelo aplicado o tiraria
     };

   std::vector<Vela>   barras;
   std::vector<Grafico> graficos;
   std::map<std::string, Grafico> modelos;
   std::map<std::string, double> globais;
   std::map<int, std::string> indicadores;                // handle -> nome curto
   std::map<int, dynarray<double> *> buffers;
   std::map<int, int> tipo_plot;
   std::vector<std::string> compilados;                   // indicadores do Gold TFM que "existem" na pasta
   std::vector<FILE *> arquivos;
   std::string pasta = ".";
   long     este = 1, proximo = 2;
   datetime agora = 0;                                    // relogio de Greenwich
   long     fuso = 0;                                     // relogio do servidor - Greenwich, em segundos
   long     local = -10800;                               // relogio do computador - Greenwich (Brasil)
   double   bid = 0, ask = 0, folga = 0.04;               // folga do preco no alto e embaixo (escala automatica)
   double   manual_min = 0, manual_max = 0;
   int      dpi = 96, conectado = 1, rola = 0, comprados = 0;
   ulong    relogio = 1000000;                            // microssegundos
   int      fonte_tam = -120;
   bool     fonte_forte = false;
   int      cronometro = 0;
   bool     trava_arquivo = false;                        // outro programa segurando os arquivos
   std::map<std::string, int> falhas;                     // funcoes que o teste manda falhar (comando "falha")

   std::string txt(const string &s) { return s.texto; }
   std::string txt(const char *s) { return s; }
   std::string txt(double v) { char b[64]; snprintf(b, sizeof b, "%g", v); return b; }
   std::string txt(long v) { char b[32]; snprintf(b, sizeof b, "%lld", v); return b; }
   std::string txt(int v) { return txt((long)v); }
   template<typename... A> std::string junta(const A &... a) { std::string s; ((s += txt(a)), ...); return s; }

   const char *env(const char *k, const char *padrao) { const char *v = getenv(k); return v ? v : padrao; }

   ENUM_TIMEFRAMES periodo(const std::string &s)
     {
      return s == "1m" ? PERIOD_M1 : s == "2m" ? PERIOD_M2 : s == "3m" ? PERIOD_M3 : s == "15m" ? PERIOD_M15 : s == "1h" ? PERIOD_H1 :
             s == "4h" ? PERIOD_H4 : s == "1d" ? PERIOD_D1 : PERIOD_M5;
     }
   const char *nome_periodo(ENUM_TIMEFRAMES p)
     {
      return p == PERIOD_M1 ? "1m" : p == PERIOD_M2 ? "2m" : p == PERIOD_M3 ? "3m" : p == PERIOD_M15 ? "15m" : p == PERIOD_H1 ? "1h" :
             p == PERIOD_H4 ? "4h" : p == PERIOD_D1 ? "1d" : "5m";
     }
   int segundos(ENUM_TIMEFRAMES p)
     {
      return p == PERIOD_M1 ? 60 : p == PERIOD_M2 ? 120 : p == PERIOD_M3 ? 180 : p == PERIOD_M15 ? 900 : p == PERIOD_H1 ? 3600 :
             p == PERIOD_H4 ? 14400 : p == PERIOD_D1 ? 86400 : 300;
     }

   Grafico novo(const std::string &simbolo, ENUM_TIMEFRAMES per)      // como o MetaTrader 5 sai de fabrica
     {
      Grafico g;
      g.id = 0;
      g.simbolo = simbolo;
      g.periodo = per;
      g.n[CHART_MODE] = CHART_BARS;
      g.n[CHART_SHOW_GRID] = 1;
      g.n[CHART_SHOW_VOLUMES] = CHART_VOLUME_TICK;
      g.n[CHART_SHOW_BID_LINE] = 1;
      g.n[CHART_SHOW_TICKER] = 1;
      g.n[CHART_COLOR_BACKGROUND] = 0;                    // preto, com barras verdes
      g.n[CHART_COLOR_FOREGROUND] = 0xFFFFFF;
      g.n[CHART_COLOR_CHART_UP] = g.n[CHART_COLOR_CHART_DOWN] = g.n[CHART_COLOR_CHART_LINE] = 0x00FF00;
      g.n[CHART_COLOR_CANDLE_BULL] = 0;
      g.n[CHART_COLOR_CANDLE_BEAR] = 0xFFFFFF;
      g.n[CHART_SCALE] = 3;
      g.n[CHART_SHIFT] = 0;
      g.n[CHART_FOREGROUND] = 0;
      g.n[CHART_WIDTH_IN_PIXELS] = 1200;
      g.n[CHART_HEIGHT_IN_PIXELS] = 620;
      g.d[CHART_SHIFT_SIZE] = 20.0;
      g.janelas.resize(1);
      return g;
     }
   Grafico *achar(long id)
     {
      if(id == 0)
         id = este;
      for(size_t i = 0; i < graficos.size(); i++)
         if(graficos[i].id == id)
            return &graficos[i];
      return NULL;
     }
   Grafico &meu() { return *achar(0); }

   // geometria do grafico em que o indicador esta
   double largura() { return (double)meu().n[CHART_WIDTH_IN_PIXELS]; }
   double altura() { return (double)meu().n[CHART_HEIGHT_IN_PIXELS]; }
   int    passo() { return 1 << (int)meu().n[CHART_SCALE]; }
   double x_ultima()                                      // posicao da ultima barra sem rolar o grafico
     {
      double m = meu().n[CHART_SHIFT] ? meu().d[CHART_SHIFT_SIZE] / 100.0 : 0.0;
      return floor(largura() * (1.0 - m)) - passo() / 2 - 1;
     }
   int    primeira()
     {
      int s = (int)floor(x_ultima() / passo()) + rola;
      return s > (int)barras.size() - 1 ? (int)barras.size() - 1 : s;
     }
   double x_barra(double s) { return x_ultima() + (rola - s) * passo(); }
   void   limites(double &lo, double &hi)
     {
      if(manual_max > manual_min) { lo = manual_min; hi = manual_max; return; }
      lo = 1e18; hi = -1e18;
      for(int s = primeira(); s >= 0 && x_barra(s) <= largura(); s--)
        {
         const Vela &b = barras[barras.size() - 1 - s];
         if(b.h > hi) hi = b.h;
         if(b.l < lo) lo = b.l;
        }
      double f = (hi - lo) * folga;
      hi += f; lo -= f;
     }
   double y_preco(double p) { double lo, hi; limites(lo, hi); return (hi - p) / (hi - lo) * altura(); }

   // largura das letras da Segoe UI (fracao do tamanho da fonte), para medir textos sem o Windows
   double letra(unsigned int c)
     {
      static const char *MAI = "ABCDEFGHIJKLMNOPQRSTUVWXYZ", *MIN = "abcdefghijklmnopqrstuvwxyz";
      static const double LM[] = {.645, .573, .619, .701, .506, .488, .687, .710, .266, .357, .580, .471, .898, .748, .754, .560, .754, .598, .531, .524, .687, .621, .934, .590, .553, .570};
      static const double LN[] = {.509, .588, .462, .589, .523, .313, .589, .565, .242, .242, .497, .242, .861, .565, .586, .588, .589, .347, .424, .339, .565, .479, .723, .459, .484, .452};
      if(c >= '0' && c <= '9') return .539;
      if(c < 128 && strchr(MAI, (int)c) && c) return LM[strchr(MAI, (int)c) - MAI];
      if(c < 128 && strchr(MIN, (int)c) && c) return LN[strchr(MIN, (int)c) - MIN];
      switch(c)
        {
         case ' ': return .274;
         case '.': case ',': case ':': case 0xB7: return .217;
         case '?': return .448;
         case '/': return .390;
         case '(': case ')': return .302;
         case '-': return .400;
         case '+': case '<': case '>': case '=': case 0xD7: return .684;
         case 0x25B2: case 0x25BC: case 0x25CF: return .980;
         default: return c >= 0xC0 && c <= 0xDC ? .650 : c >= 0xE0 && c <= 0xFC ? .540 : .600;
        }
     }

   // decodifica o texto em letras (o MQL5 conta letras, nao bytes)
   std::vector<unsigned int> letras(const std::string &b)
     {
      std::vector<unsigned int> out;
      for(size_t i = 0; i < b.size();)
        {
         unsigned char c = (unsigned char)b[i];
         int extra = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
         unsigned int cp = extra == 3 ? c & 7 : extra == 2 ? c & 15 : extra == 1 ? c & 31 : c;
         for(int k = 1; k <= extra && i + k < b.size(); k++)
            cp = (cp << 6) | ((unsigned char)b[i + k] & 63);
         out.push_back(cp);
         i += 1 + extra;
        }
      return out;
     }
   std::string bytes(const std::vector<unsigned int> &u)
     {
      std::string o;
      for(size_t i = 0; i < u.size(); i++)
        {
         unsigned int c = u[i];
         if(c < 0x80) o += (char)c;
         else if(c < 0x800) { o += (char)(0xC0 | (c >> 6)); o += (char)(0x80 | (c & 63)); }
         else if(c < 0x10000) { o += (char)(0xE0 | (c >> 12)); o += (char)(0x80 | ((c >> 6) & 63)); o += (char)(0x80 | (c & 63)); }
         else { o += (char)(0xF0 | (c >> 18)); o += (char)(0x80 | ((c >> 12) & 63)); o += (char)(0x80 | ((c >> 6) & 63)); o += (char)(0x80 | (c & 63)); }
        }
      return o;
     }

   // indicadores nativos, calculados aqui de forma independente do painel
   double ema(int n, int desloc)
     {
      double k = 2.0 / (n + 1.0), e = barras[0].c;
      for(size_t i = 1; i + desloc < barras.size(); i++)
         e = barras[i].c * k + e * (1.0 - k);
      return e;
     }
   double rsi14(int desloc)
     {
      double g = 0, p = 0;
      size_t fim = barras.size() - desloc;
      for(size_t i = 1; i < fim; i++)
        {
         double d = barras[i].c - barras[i - 1].c, up = d > 0 ? d : 0, dn = d < 0 ? -d : 0;
         if(i <= 14) { g += up / 14; p += dn / 14; }
         else { g = (g * 13 + up) / 14; p = (p * 13 + dn) / 14; }
        }
      return p == 0 ? 100.0 : 100.0 - 100.0 / (1.0 + g / p);
     }
   double atr14(int desloc)
     {
      double soma = 0;
      size_t fim = barras.size() - desloc;
      for(size_t i = fim - 14; i < fim; i++)
        {
         double c = barras[i - 1].c, a = barras[i].h - barras[i].l, b = fabs(barras[i].h - c), d = fabs(barras[i].l - c);
         soma += a > b ? (a > d ? a : d) : (b > d ? b : d);
        }
      return soma / 14;
     }

   std::string aspas(const std::string &s)
     {
      std::string o = "\"";
      for(size_t i = 0; i < s.size(); i++)
        {
         unsigned char c = (unsigned char)s[i];
         if(c == '"' || c == '\\') { o += '\\'; o += (char)c; }
         else if(c == '\n') o += "\\n";
         else if(c < 0x20) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); o += b; }
         else o += (char)c;
        }
      return o + "\"";
     }

   long valor(const Obj &o, int k)
     {
      std::map<int, long>::const_iterator i = o.n.find(k);
      return i == o.n.end() ? 0 : i->second;
     }

   // caminho que comeca com barra e relativo a pasta MQL5 (documentacao de PlaySound e dos recursos); "pasta" e MQL5\Files
   std::string de_mql5(const std::string &nome)
     {
      std::string c = nome;
      for(size_t i = 0; i < c.size(); i++)
         if(c[i] == '\\')
            c[i] = '/';
      return c.empty() || c[0] != '/' ? std::string() : pasta + "/.." + c;
     }
   bool tamanho_bmp(const std::string &nome, int &w, int &h)
     {
      unsigned char b[26];
      FILE *f = fopen(de_mql5(nome).c_str(), "rb");
      bool ok = f && fread(b, 1, 26, f) == 26 && b[0] == 'B' && b[1] == 'M';
      if(f) fclose(f);
      if(ok) { w = b[18] | (b[19] << 8); h = b[22] | (b[23] << 8); }
      return ok;
     }

   // retangulo que o objeto ocupa na tela, em pixels (textos medidos com a mesma tabela de TextGetSize)
   bool caixa(const Obj &o, double r[4])
     {
      if(o.tipo == OBJ_BITMAP_LABEL)                       // sem o arquivo, o MetaTrader 5 nao desenha nada
        {
         int bw = 0, bh = 0;
         std::map<int, std::string>::const_iterator a = o.s.find(OBJPROP_BMPFILE);
         if(a == o.s.end() || !tamanho_bmp(a->second, bw, bh))
            return false;
         r[0] = valor(o, OBJPROP_XDISTANCE); r[1] = valor(o, OBJPROP_YDISTANCE); r[2] = r[0] + bw; r[3] = r[1] + bh;
         return true;
        }
      if(o.tipo == OBJ_RECTANGLE_LABEL)
        {
         r[0] = valor(o, OBJPROP_XDISTANCE); r[1] = valor(o, OBJPROP_YDISTANCE);
         r[2] = r[0] + valor(o, OBJPROP_XSIZE); r[3] = r[1] + valor(o, OBJPROP_YSIZE);
         return true;
        }
      if(o.tipo != OBJ_TEXT && o.tipo != OBJ_LABEL && o.tipo != OBJ_ARROW)
         return false;
      double w = 10, h = 12, x = 0, y = 0;
      if(o.tipo != OBJ_ARROW)
        {
         double em = valor(o, OBJPROP_FONTSIZE) * dpi / 72.0;
         std::map<int, std::string>::const_iterator k = o.s.find(OBJPROP_TEXT);
         std::vector<unsigned int> u = letras(k == o.s.end() ? std::string() : k->second);
         w = 0;
         for(size_t i = 0; i < u.size(); i++)
            w += letra(u[i]) * em;
         h = em * 1.33;
        }
      if(o.tipo == OBJ_LABEL) { x = valor(o, OBJPROP_XDISTANCE); y = valor(o, OBJPROP_YDISTANCE); }
      else
        {
         int n = (int)barras.size(), s = 0;
         if(n && o.t[0] > barras.back().t)
            s = -(int)((o.t[0] - barras.back().t) / segundos(_Period));
         else
            while(s < n - 1 && barras[n - 1 - s].t > o.t[0])
               s++;
         x = x_barra(s); y = y_preco(o.p[0]);
        }
      long a = valor(o, OBJPROP_ANCHOR);
      if(o.tipo == OBJ_ARROW) { x -= w / 2; y -= a == ANCHOR_BOTTOM ? h : 0; }
      else if(a == ANCHOR_LEFT) y -= h / 2;
      else if(a == ANCHOR_RIGHT_UPPER) x -= w;
      else if(a != ANCHOR_LEFT_UPPER) printf("ANCORA_NOVA %s %lld\n", o.nome.c_str(), a);
      r[0] = x; r[1] = y; r[2] = x + w; r[3] = y + h;
      return true;
     }

   void objetos(const Grafico &g, bool medir = false)
     {
      static const char *IN[] = {"cor", "atras", "selecionavel", "oculto", "estilo", "espessura", "raio_dir", "raio_esq", "cheio",
                                 "seta", "fonte_tam", "ancora", "canto", "x", "y", "larg", "alt", "fundo", "borda"};
      static const char *ST[] = {"texto", "dica", "fonte", "arquivo"};
      static const char *TP[] = {"linha", "retangulo", "seta", "texto", "vertical", "letra", "quadro", "imagem"};
      printf("[");
      for(size_t i = 0; i < g.objs.size(); i++)
        {
         const Obj &o = g.objs[i];
         printf("%s{\"nome\":%s,\"tipo\":\"%s\",\"t\":[%lld,%lld],\"p\":[%.5f,%.5f]", i ? "," : "", aspas(o.nome).c_str(), TP[o.tipo],
                o.t[0], o.t[1], o.p[0], o.p[1]);
         for(std::map<int, long>::const_iterator k = o.n.begin(); k != o.n.end(); ++k)
            printf(",\"%s\":%lld", k->first == OBJPROP_COLOR ? "cor" : IN[k->first], k->second);
         for(std::map<int, std::string>::const_iterator k = o.s.begin(); k != o.s.end(); ++k)
            printf(",\"%s\":%s", ST[k->first], aspas(k->second).c_str());
         double c[4];
         if(medir && caixa(o, c))
            printf(",\"caixa\":[%.1f,%.1f,%.1f,%.1f]", c[0], c[1], c[2], c[3]);
         printf("}");
        }
      printf("]");
     }

   void propriedades(const Grafico &g)
     {
      static const char *PN[] = {"modo", "grade", "volume", "linha_bid", "linha_ask", "separador", "ohlc", "um_clique", "descricoes",
                                 "margem", "rolagem", "escala", "cor_fundo", "cor_texto", "cor_grade", "cor_alta", "cor_baixa",
                                 "cor_corpo_alta", "cor_corpo_baixa", "cor_linha", "cor_volume", "cor_bid", "cor_ask", "cor_ultimo",
                                 "cor_stop", "janelas_", "na_frente", "W", "H", "primeira_", "preco_na_frente", "eventos_mouse",
                                 "linhas_negocio", "nome_ativo"};
      printf("\"id\":%lld,\"simbolo\":%s,\"periodo\":\"%s\",\"robo\":%s,\"margem_pct\":%.2f", g.id, aspas(g.simbolo).c_str(),
             nome_periodo(g.periodo), aspas(g.robo).c_str(), g.d.count(CHART_SHIFT_SIZE) ? g.d.at(CHART_SHIFT_SIZE) : 0.0);
      for(std::map<int, long>::const_iterator k = g.n.begin(); k != g.n.end(); ++k)
         printf(",\"%s\":%lld", PN[k->first], k->second);
      printf(",\"indicadores\":[");
      for(size_t w = 0; w < g.janelas.size(); w++)
        {
         printf("%s[", w ? "," : "");
         for(size_t i = 0; i < g.janelas[w].size(); i++)
            printf("%s%s", i ? "," : "", aspas(g.janelas[w][i]).c_str());
         printf("]");
        }
      printf("]");
     }

   void mostra()                                          // o grafico do indicador, em uma linha de JSON
     {
      double lo, hi;
      limites(lo, hi);
      printf("TELA {");
      propriedades(meu());
      printf(",\"passo\":%d,\"primeira\":%d,\"x0\":%.1f,\"x_ultima\":%.1f,\"rola\":%d,\"pmin\":%.5f,\"pmax\":%.5f,\"dpi\":%d,"
             "\"ultima\":%lld,\"segundos\":%d,\"bid\":%.3f", passo(), primeira(), x_barra(primeira()), x_barra(0), rola, lo, hi, dpi,
             barras.empty() ? 0LL : barras.back().t, segundos(_Period), bid);
      printf(",\"plots\":{");
      for(std::map<int, int>::iterator k = tipo_plot.begin(); k != tipo_plot.end(); ++k)
         printf("%s\"%d\":%d", k == tipo_plot.begin() ? "" : ",", k->first, k->second);
      printf("},\"barras\":[");
      int n = 0;
      for(int s = primeira(); s >= 0 && x_barra(s) <= largura(); s--)
        {
         const Vela &b = barras[barras.size() - 1 - s];
         printf("%s[%.1f,%.3f,%.3f,%.3f,%.3f,%lld", n++ ? "," : "", x_barra(s), b.o, b.h, b.l, b.c, b.t);
         for(std::map<int, dynarray<double> *>::iterator k = buffers.begin(); k != buffers.end(); ++k)
            printf(",%.3f", k->second->total == (int)barras.size() ? k->second->itens[barras.size() - 1 - s] : 0.0);
         printf("]");
        }
      printf("],\"objetos\":");
      objetos(meu(), true);
      printf("}\n");
      fflush(stdout);
     }

   void lista()                                           // todos os graficos e modelos (para os scripts)
     {
      for(size_t i = 0; i < graficos.size(); i++)
        {
         printf("GRAFICO {");
         propriedades(graficos[i]);
         printf(",\"objetos\":");
         objetos(graficos[i]);
         printf("}\n");
        }
      for(std::map<std::string, Grafico>::iterator k = modelos.begin(); k != modelos.end(); ++k)
        {
         printf("MODELO {\"nome\":%s,", aspas(k->first).c_str());
         propriedades(k->second);
         printf(",\"objetos\":");
         objetos(k->second);
         printf("}\n");
        }
     }

   std::string caminho(const string &nome)
     {
      std::string s = nome.texto;
      for(size_t i = 0; i < s.size(); i++)
         if(s[i] == '\\')
            s[i] = '/';
      return pasta + "/" + s;
     }
  }

const string          _Symbol = sim::env("SIM_SIMBOLO", "GOLD");
const ENUM_TIMEFRAMES _Period = sim::periodo(sim::env("SIM_PERIODO", "5m"));
const int             _Digits = 2;

color color_rgb(int r, int g, int b) { return (color)(r | (g << 8) | (b << 16)); }

template<typename... A> void Print(A... a) { printf("DIARIO %s\n", sim::junta(a...).c_str()); }
template<typename... A> void Alert(A... a) { printf("ALERTA %s\n", sim::junta(a...).c_str()); }
template<typename T> void sim_campo(std::string &f, const T &v)
  {
   size_t i = f.find('%');
   if(i == std::string::npos)
      return;
   f.replace(i, 2, sim::txt(v));
  }
template<typename... A> string StringFormat(string format, A... a) { std::string f = format.texto; (sim_campo(f, a), ...); return string(f.c_str()); }
template<typename... A> void PrintFormat(string format, A... a) { printf("DIARIO %s\n", StringFormat(format, a...).texto); }

int      GetLastError() { return 0; }
void     ResetLastError() {}
void     Sleep(int) {}
datetime TimeGMT() { return sim::agora; }
datetime TimeLocal() { return sim::agora + sim::local; }
string   TimeToString(datetime t, int modo)
  {
   time_t s = (time_t)t;
   struct tm q = *gmtime(&s);
   char d[24] = "", h[16] = "";
   if(modo & TIME_DATE) snprintf(d, sizeof d, "%04d.%02d.%02d", q.tm_year + 1900, q.tm_mon + 1, q.tm_mday);
   if(modo & TIME_SECONDS) snprintf(h, sizeof h, "%02d:%02d:%02d", q.tm_hour, q.tm_min, q.tm_sec);
   else if(modo & TIME_MINUTES) snprintf(h, sizeof h, "%02d:%02d", q.tm_hour, q.tm_min);
   return string((std::string(d) + (*d && *h ? " " : "") + h).c_str());
  }
bool     PlaySound(string nome)                           // so confere e anota: quem ouve e o teste
  {
   if(nome == string("")) { printf("SOM_PARA %lld\n", sim::agora); return true; }
   FILE *f = sim::falhas["PlaySound"] ? NULL : fopen(sim::de_mql5(nome.texto).c_str(), "rb");
   if(f) { fclose(f); printf("SOM %s %lld\n", nome.texto, sim::agora); }
   return f != NULL;
  }
datetime TimeCurrent() { return sim::agora + sim::fuso; }
ulong    GetTickCount64() { return sim::relogio / 1000; }
ulong    GetMicrosecondCount() { return sim::relogio += 3; }
double   MathAbs(double v) { return fabs(v); }
double   MathCeil(double v) { return ceil(v); }
double   MathRound(double v) { return round(v); }
double   MathSqrt(double v) { return sqrt(v); }
double   MathMax(double a, double b) { return a > b ? a : b; }
double   MathMin(double a, double b) { return a < b ? a : b; }
int      TerminalInfoInteger(ENUM_TERMINAL_INFO_INTEGER p)
  {
   return p == TERMINAL_SCREEN_DPI ? sim::dpi : p == TERMINAL_CONNECTED ? sim::conectado : p == TERMINAL_BUILD ? 4000 : 0;
  }

int    StringLen(string s) { return (int)sim::letras(s.texto).size(); }
int    StringFind(string s, string parte, int de)
  {
   std::vector<unsigned int> a = sim::letras(s.texto), b = sim::letras(parte.texto);
   for(size_t i = de; i + b.size() <= a.size(); i++)
     {
      size_t k = 0;
      while(k < b.size() && a[i + k] == b[k])
         k++;
      if(k == b.size())
         return (int)i;
     }
   return -1;
  }
string StringSubstr(string s, int de, int quantos)
  {
   std::vector<unsigned int> a = sim::letras(s.texto);
   if(de < 0 || de >= (int)a.size())
      return string("");
   size_t fim = quantos < 0 || de + quantos > (int)a.size() ? a.size() : de + quantos;
   return string(sim::bytes(std::vector<unsigned int>(a.begin() + de, a.begin() + fim)).c_str());
  }
ushort StringGetCharacter(string s, int i)
  {
   std::vector<unsigned int> a = sim::letras(s.texto);
   return i >= 0 && i < (int)a.size() ? (ushort)a[i] : 0;
  }
string ShortToString(ushort c) { return string(sim::bytes(std::vector<unsigned int>(1, c)).c_str()); }
int    StringReplace(string &s, const string de, const string por)
  {
   std::string t = s.texto;
   int n = 0;
   for(size_t i = t.find(de.texto); *de.texto && i != std::string::npos; i = t.find(de.texto, i + strlen(por.texto)), n++)
      t.replace(i, strlen(de.texto), por.texto);
   s = string(t.c_str());
   return n;
  }
bool   StringToUpper(string &s) { for(char *c = s.texto; *c; c++) *c = (char)toupper(*c); return true; }
bool   StringToLower(string &s) { for(char *c = s.texto; *c; c++) *c = (char)tolower(*c); return true; }
int    StringSplit(const string s, const ushort sep, dynarray<string> &r)
  {
   ArrayResize(r, 0);
   std::string a = s.texto, atual;
   if(a.empty())
      return 0;
   for(size_t i = 0; i <= a.size(); i++)
     {
      if(i == a.size() || a[i] == (char)sep)
        {
         ArrayResize(r, r.total + 1, 64);
         r[r.total - 1] = string(atual.c_str());
         atual.clear();
        }
      else
         atual += a[i];
     }
   return r.total;
  }
long   StringToInteger(string s) { return strtoll(s.texto, NULL, 10); }
double StringToDouble(string s) { return strtod(s.texto, NULL); }
color  StringToColor(string s) { int r = 0, g = 0, b = 0; sscanf(s.texto, "%d,%d,%d", &r, &g, &b); return color_rgb(r, g, b); }
string IntegerToString(long v, int, ushort) { return string(sim::txt(v).c_str()); }
string DoubleToString(double v, int casas) { char b[64]; snprintf(b, sizeof b, "%.*f", casas, v); return string(b); }
template<typename T> bool ArraySetAsSeries(const dynarray<T> &, bool) { return true; }

// ------------------------------------------------------------------ arquivos de MQL5\Files
int FileOpen(string nome, int modo, short, uint)
  {
   if(sim::trava_arquivo)
      return INVALID_HANDLE;
   FILE *f = fopen(sim::caminho(nome).c_str(), (modo & FILE_WRITE) != 0 ? "wb" : "rb");
   if(!f)
      return INVALID_HANDLE;
   sim::arquivos.push_back(f);
   return (int)sim::arquivos.size() - 1;
  }
bool   FileIsExist(const string nome, int) { FILE *f = fopen(sim::caminho(nome).c_str(), "rb"); if(f) fclose(f); return f != NULL; }
bool   FileIsEnding(int h) { int c = fgetc(sim::arquivos[h]); ungetc(c, sim::arquivos[h]); return c == EOF; }
string FileReadString(int h, int)                         // uma linha por vez; o "\r" fica, para o indicador tirar
  {
   std::string s;
   for(int c = fgetc(sim::arquivos[h]); c != EOF && c != '\n'; c = fgetc(sim::arquivos[h]))
      s += (char)c;
   return string(s.c_str());
  }
uint   FileWriteString(int h, const string s, int) { return (uint)fwrite(s.texto, 1, strlen(s.texto), sim::arquivos[h]); }
void   FileClose(int h) { fclose(sim::arquivos[h]); sim::arquivos[h] = NULL; }
bool   FileDelete(const string nome, int) { return remove(sim::caminho(nome).c_str()) == 0; }

// ------------------------------------------------------------------ preco, variaveis globais e texto
double SymbolInfoDouble(string, ENUM_SYMBOL_INFO_DOUBLE p) { return p == SYMBOL_BID ? sim::bid : p == SYMBOL_ASK ? sim::ask : 0.01; }
bool   SymbolInfoTick(string, MqlTick &t)
  {
   t.time = TimeCurrent();
   t.time_msc = (long)TimeCurrent() * 1000;
   t.bid = sim::bid;
   t.ask = sim::ask;
   return sim::bid > 0;
  }
string SymbolInfoString(string nome, ENUM_SYMBOL_INFO_STRING qual)
  {
   if(qual == SYMBOL_DESCRIPTION) return strstr(nome.texto, "EUR") ? "Euro vs US Dollar" : "Gold Spot";
   return strstr(nome.texto, "EUR") ? "EUR" : "USD";
  }
std::vector<std::string> sim_simbolos()
  {
   std::vector<std::string> v;
   std::string t = sim::env("SIM_SIMBOLOS", "EURUSD,XAUEUR,GOLD,SILVER"), um;
   for(size_t i = 0; i <= t.size(); i++)
      if(i == t.size() || t[i] == ',') { v.push_back(um); um.clear(); }
      else um += t[i];
   return v;
  }
int    SymbolsTotal(bool) { return (int)sim_simbolos().size(); }
string SymbolName(int i, bool) { return string(sim_simbolos().at(i).c_str()); }
bool   SymbolSelect(string nome, bool)
  {
   for(int i = 0; i < SymbolsTotal(false); i++)
      if(SymbolName(i, false) == nome)
         return true;
   return false;
  }

// As variaveis globais sao do terminal. Com SIM_GLOBAIS, um arquivo as divide entre varios graficos (um processo cada),
// com uma trava de verdade: e assim que se confere que dois graficos nao tocam o mesmo aviso.
namespace sim
  {
   std::mt19937 sorte(std::random_device{}());
   int atraso = 0;                                        // microssegundos (comando "atraso")
   struct Terminal
     {
      std::string arq, trava;
      Terminal() : arq(env("SIM_GLOBAIS", "")), trava(arq + ".trava")
        {
         if(arq.empty()) return;
         std::error_code erro;
         while(!std::filesystem::create_directory(trava, erro)) std::this_thread::sleep_for(std::chrono::microseconds(200));
         FILE *f = fopen(arq.c_str(), "r");
         char k[128]; double v;
         while(f && fscanf(f, "%127s %lf", k, &v) == 2) globais[k] = v;
         if(f) fclose(f);
        }
      void grava()
        {
         FILE *f = arq.empty() ? NULL : fopen(arq.c_str(), "w");
         for(std::map<std::string, double>::iterator q = globais.begin(); f && q != globais.end(); ++q) fprintf(f, "%s %.3f\n", q->first.c_str(), q->second);
         if(f) fclose(f);
        }
      ~Terminal()                                          // depois de soltar a trava, os graficos se cruzam de verdade
        {
         std::error_code erro;
         if(!arq.empty()) std::filesystem::remove(trava, erro);
         if(atraso) std::this_thread::sleep_for(std::chrono::microseconds(sorte() % atraso));
        }
     };
  }
bool     GlobalVariableCheck(string k) { sim::Terminal t; return sim::globais.count(k.texto) > 0; }
double   GlobalVariableGet(string k) { sim::Terminal t; return sim::globais.count(k.texto) ? sim::globais[k.texto] : 0.0; }
datetime GlobalVariableSet(string k, double v)
  {
   if(strlen(k.texto) > 63) { printf("NOME_LONGO %s\n", k.texto); exit(4); }
   sim::Terminal t;
   sim::globais[k.texto] = v;
   t.grava();
   return TimeCurrent();
  }
bool     GlobalVariableTemp(string k)                      // cria com zero; se ja existe, nao mexe e devolve false
  {
   sim::Terminal t;
   if(sim::globais.count(k.texto))
      return false;
   sim::globais[k.texto] = 0.0;
   t.grava();
   return true;
  }
bool     GlobalVariableSetOnCondition(string k, double v, double se)     // troca so se o valor ainda for o esperado
  {
   sim::Terminal t;
   if(!sim::globais.count(k.texto) || sim::globais[k.texto] != se)
      return false;
   sim::globais[k.texto] = v;
   t.grava();
   return true;
  }

void GlobalVariablesFlush() {}

bool TextSetFont(const string nome, int tam, uint, int)
  {
   sim::fonte_tam = tam;
   sim::fonte_forte = strstr(nome.texto, "Semibold") != NULL;
   return true;
  }
bool TextGetSize(const string texto, uint &w, uint &h)
  {
   double em = sim::fonte_tam < 0 ? -sim::fonte_tam / 10.0 * sim::dpi / 72.0 : sim::fonte_tam;
   double soma = 0;
   std::vector<unsigned int> u = sim::letras(texto.texto);
   for(size_t i = 0; i < u.size(); i++)
      soma += sim::letra(u[i]);
   w = (uint)ceil(soma * em * (sim::fonte_forte ? 1.06 : 1.0));
   h = (uint)ceil(em * 1.33);
   return true;
  }

// ------------------------------------------------------------------ candles e indicadores
int      PeriodSeconds(ENUM_TIMEFRAMES p) { return sim::segundos(p == PERIOD_CURRENT ? _Period : p); }
datetime iTime(const string, ENUM_TIMEFRAMES, int s) { int i = (int)sim::barras.size() - 1 - s; return s < 0 || i < 0 ? 0 : sim::barras[i].t; }
double   iHigh(const string, ENUM_TIMEFRAMES, int s) { int i = (int)sim::barras.size() - 1 - s; return s < 0 || i < 0 ? 0 : sim::barras[i].h; }
double   iLow(const string, ENUM_TIMEFRAMES, int s) { int i = (int)sim::barras.size() - 1 - s; return s < 0 || i < 0 ? 0 : sim::barras[i].l; }
int      iBarShift(const string, ENUM_TIMEFRAMES, datetime t, bool exato)
  {
   int n = (int)sim::barras.size(), a = 0, b = n - 1;
   if(n == 0)
      return -1;
   while(a < b)                                           // ultima barra que abriu ate o horario pedido
     {
      int m = (a + b + 1) / 2;
      if(sim::barras[m].t <= t) a = m; else b = m - 1;
     }
   if(exato && sim::barras[a].t != t)
      return -1;
   return n - 1 - a;
  }
int  iRSI(string, ENUM_TIMEFRAMES, int, ENUM_APPLIED_PRICE) { sim::indicadores[101] = "RSI(14)"; return 101; }
int  iATR(string, ENUM_TIMEFRAMES, int) { sim::indicadores[102] = "ATR(14)"; return 102; }
int  iCustom(string, ENUM_TIMEFRAMES, string nome)
  {
   static const char *CURTO[][2] = {{"GoldTFM\\OURO_Medias", "OURO Medias"}, {"GoldTFM\\OURO_Leitura_IA", "OURO Leitura IA"}};
   for(size_t i = 0; i < sim::compilados.size(); i++)
      for(int k = 0; k < 2; k++)
         if(sim::compilados[i] == nome.texto && sim::compilados[i] == CURTO[k][0])
           {
            sim::indicadores[200 + k] = CURTO[k][1];
            return 200 + k;
           }
   return INVALID_HANDLE;
  }
bool IndicatorRelease(int) { return true; }
int  CopyBuffer(int h, int, int de, int quantos, dynarray<double> &b)
  {
   if(quantos != 1 || (int)sim::barras.size() < 20)
      return 0;
   ArrayResize(b, 1);
   b[0] = h == 101 ? sim::rsi14(de) : sim::atr14(de);
   return 1;
  }
bool EventSetTimer(int s) { sim::cronometro = s; return true; }
void EventKillTimer() { sim::cronometro = 0; }
bool IndicatorSetString(ENUM_CUSTOMIND_PROPERTY_STRING, string) { return true; }
bool IndicatorSetInteger(ENUM_CUSTOMIND_PROPERTY_INTEGER, int) { return true; }
bool PlotIndexSetInteger(int i, ENUM_PLOT_PROPERTY_INTEGER p, int v) { if(p == PLOT_DRAW_TYPE) sim::tipo_plot[i] = v; return true; }
bool SetIndexBuffer(int i, dynarray<double> &b, ENUM_INDEXBUFFER_TYPE) { sim::buffers[i] = &b; return true; }

// ------------------------------------------------------------------ graficos
long   ChartID() { return sim::este; }
long   ChartFirst() { return sim::graficos.empty() ? -1 : sim::graficos[0].id; }
long   ChartNext(long id)
  {
   for(size_t i = 0; i + 1 < sim::graficos.size(); i++)
      if(sim::graficos[i].id == id)
         return sim::graficos[i + 1].id;
   return -1;
  }
string ChartSymbol(long id) { sim::Grafico *g = sim::achar(id); return string(g ? g->simbolo.c_str() : ""); }
ENUM_TIMEFRAMES ChartPeriod(long id) { sim::Grafico *g = sim::achar(id); return g ? g->periodo : PERIOD_CURRENT; }
long   ChartOpen(string simbolo, ENUM_TIMEFRAMES p)
  {
   if(sim::falhas[std::string("ChartOpen ") + sim::nome_periodo(p)])
      return 0;
   sim::Grafico g = sim::modelos.count("default") ? sim::modelos["default"] : sim::novo(simbolo.texto, p);
   g.id = sim::proximo++;
   g.simbolo = simbolo.texto;
   g.periodo = p;
   g.robo = "";
   sim::graficos.push_back(g);
   return g.id;
  }
bool   ChartClose(long id)
  {
   if(id == 0)
      id = sim::este;
   for(size_t i = 0; i < sim::graficos.size(); i++)
      if(sim::graficos[i].id == id)
        {
         sim::graficos.erase(sim::graficos.begin() + i);
         return true;
        }
   return false;
  }
void   ChartRedraw(long) {}
bool   ChartSetInteger(long id, ENUM_CHART_PROPERTY_INTEGER p, long v) { sim::Grafico *g = sim::achar(id); if(g) g->n[p] = v; return g != NULL; }
bool   ChartSetDouble(long id, ENUM_CHART_PROPERTY_DOUBLE p, double v)
  {
   sim::Grafico *g = sim::achar(id);
   if(g && p == CHART_SHIFT_SIZE)
      g->d[p] = v < 10 ? 10 : v > 50 ? 50 : v;            // o MetaTrader 5 aceita de 10 a 50 %
   return g != NULL;
  }
double ChartGetDouble(long id, ENUM_CHART_PROPERTY_DOUBLE p, int)
  {
   double lo, hi;
   if(p == CHART_SHIFT_SIZE)
      return sim::achar(id)->d[p];
   sim::limites(lo, hi);
   return p == CHART_PRICE_MAX ? hi : lo;
  }
long   ChartGetInteger(long id, ENUM_CHART_PROPERTY_INTEGER p, int)
  {
   sim::Grafico *g = sim::achar(id);
   if(!g)
      return 0;
   if(p == CHART_WINDOWS_TOTAL)
      return (long)g->janelas.size();
   if(p == CHART_FIRST_VISIBLE_BAR)
      return sim::primeira();
   return g->n.count(p) ? g->n[p] : 0;
  }
bool   ChartTimePriceToXY(long, int, datetime t, double p, int &x, int &y)
  {
   int s = t > sim::barras.back().t ? -(int)((t - sim::barras.back().t) / PeriodSeconds(PERIOD_CURRENT)) : iBarShift(_Symbol, _Period, t, false);
   x = (int)floor(sim::x_barra(s));
   y = (int)floor(sim::y_preco(p));
   return true;
  }
bool   ChartSaveTemplate(long id, const string nome)
  {
   sim::Grafico *g = sim::achar(id);
   if(sim::falhas[std::string("ChartSaveTemplate ") + nome.texto])
      return false;
   if(g)
      sim::modelos[nome.texto] = *g;
   return g != NULL;
  }
string ChartGetString(long id, ENUM_CHART_PROPERTY_STRING p) { sim::Grafico *g = sim::achar(id); return string(g && p == CHART_EXPERT_NAME ? g->robo.c_str() : ""); }
bool   ChartNavigate(long id, ENUM_CHART_POSITION, int) { return sim::achar(id) != NULL; }
bool   ChartScreenShot(long id, string nome, int w, int h, ENUM_ALIGN_MODE)
  {
   sim::Grafico *g = sim::achar(id);
   if(strlen(nome.texto) > 63) { printf("NOME_LONGO %s\n", nome.texto); exit(4); }
   FILE *f = g && !sim::falhas["ChartScreenShot"] ? fopen(sim::caminho(nome).c_str(), "wb") : NULL;
   if(!f)
      return false;
   fprintf(f, "foto %s %s %d %d", g->simbolo.c_str(), sim::nome_periodo(g->periodo), w, h);
   fclose(f);
   return true;
  }
bool   FolderCreate(string nome, int) { std::string c = "mkdir -p '" + sim::caminho(nome) + "'"; return system(c.c_str()) == 0; }
bool   ChartIndicatorAdd(long id, int janela, int handle)
  {
   sim::Grafico *g = sim::achar(id);
   if(!g || handle == INVALID_HANDLE || janela < 0 || janela > (int)g->janelas.size())
      return false;
   if(janela == (int)g->janelas.size())
      g->janelas.push_back(std::vector<std::string>());
   g->janelas[janela].push_back(sim::indicadores[handle]);
   if(sim::indicadores[handle] == "OURO Leitura IA")      // o indicador de verdade comeca a desenhar logo depois
     {
      ObjectCreate(id, "XAUIA_PQ0", OBJ_RECTANGLE_LABEL, 0, 0, 0.0);
      ObjectCreate(id, "XAUIA_L1", OBJ_TREND, 0, 1, 1.0, 2, 2.0);
     }
   return true;
  }
bool   ChartIndicatorDelete(long id, int janela, const string nome)
  {
   sim::Grafico *g = sim::achar(id);
   if(!g || janela < 0 || janela >= (int)g->janelas.size())
      return false;
   std::vector<std::string> &v = g->janelas[janela];
   for(size_t i = 0; i < v.size(); i++)
      if(v[i] == nome.texto)
        {
         v.erase(v.begin() + i);
         if(v.empty() && janela > 0)
            g->janelas.erase(g->janelas.begin() + janela);
         return true;
        }
   return false;
  }
string ChartIndicatorName(long id, int janela, int i) { return string(sim::achar(id)->janelas[janela][i].c_str()); }
int    ChartIndicatorsTotal(long id, int janela) { sim::Grafico *g = sim::achar(id); return g && janela < (int)g->janelas.size() ? (int)g->janelas[janela].size() : 0; }

// ------------------------------------------------------------------ objetos
namespace sim
  {
   Obj *obj(long id, const string &nome)
     {
      Grafico *g = achar(id);
      if(g)
         for(size_t i = 0; i < g->objs.size(); i++)
            if(g->objs[i].nome == nome.texto)
               return &g->objs[i];
      return NULL;
     }
  }
bool ObjectCreate(long id, string nome, ENUM_OBJECT tipo, int, datetime t1, double p1, datetime t2, double p2)
  {
   sim::Grafico *g = sim::achar(id);
   if(!g || sim::obj(id, nome))
      return false;
   if(strlen(nome.texto) > 63) { printf("NOME_LONGO %s\n", nome.texto); exit(4); }
   sim::Obj o;
   o.nome = nome.texto; o.tipo = tipo;
   o.t[0] = t1; o.p[0] = p1; o.t[1] = t2; o.p[1] = p2;
   g->objs.push_back(o);
   return true;
  }
bool ObjectMove(long id, string nome, int ponto, datetime t, double p)
  {
   sim::Obj *o = sim::obj(id, nome);
   if(!o || ponto < 0 || ponto > 1)
      return false;
   o->t[ponto] = t; o->p[ponto] = p;
   return true;
  }
int    ObjectsDeleteAll(long id, const string prefixo, int, int)
  {
   sim::Grafico *g = sim::achar(id);
   std::vector<sim::Obj> ficam;
   for(size_t i = 0; g && i < g->objs.size(); i++)
      if(strncmp(g->objs[i].nome.c_str(), prefixo.texto, strlen(prefixo.texto)) != 0)
         ficam.push_back(g->objs[i]);
   int n = g ? (int)(g->objs.size() - ficam.size()) : 0;
   if(g)
      g->objs = ficam;
   return n;
  }
int    ObjectsDeleteAll(long id, int, int) { return ObjectsDeleteAll(id, string(""), -1, -1); }
bool   ObjectDelete(long id, string nome)
  {
   sim::Grafico *g = sim::achar(id);
   for(size_t i = 0; g && i < g->objs.size(); i++)
      if(g->objs[i].nome == nome.texto)
        {
         g->objs.erase(g->objs.begin() + i);
         return true;
        }
   return false;
  }
int    ObjectFind(long id, string nome) { return sim::obj(id, nome) ? 0 : -1; }
string ObjectName(long id, int i, int, int) { return string(sim::achar(id)->objs.at(i).nome.c_str()); }
int    ObjectsTotal(long id, int, int) { return (int)sim::achar(id)->objs.size(); }
bool   ObjectSetInteger(long id, string nome, ENUM_OBJECT_PROPERTY_INTEGER p, long v) { sim::Obj *o = sim::obj(id, nome); if(o) o->n[p] = v; return o != NULL; }
bool   ObjectSetString(long id, string nome, ENUM_OBJECT_PROPERTY_STRING p, string v)
  {
   sim::Obj *o = sim::obj(id, nome);
   if(!o)
      return false;
   if(p == OBJPROP_TEXT && StringLen(v) > 63) { printf("TEXTO_LONGO %s\n", v.texto); exit(4); }     // o MetaTrader 5 corta
   o->s[p] = v.texto;
   return true;
  }
bool   ObjectSetString(long id, string nome, ENUM_OBJECT_PROPERTY_STRING p, int, string v) { return ObjectSetString(id, nome, p, v); }

// ------------------------------------------------------------------ conversa com o teste (um comando por linha)
int main(int argc, char **argv)
  {
   using namespace sim;
   pasta = argc > 1 ? argv[1] : ".";
   std::string c = env("SIM_COMPILADOS", "GoldTFM\\OURO_Medias,GoldTFM\\OURO_Leitura_IA");
   for(size_t i = 0; i <= c.size();)
     {
      size_t f = c.find(',', i);
      if(f == std::string::npos)
         f = c.size();
      compilados.push_back(c.substr(i, f - i));
      i = f + 1;
     }
   Grafico g = novo(_Symbol.texto, _Period);
   g.id = 1;
   graficos.push_back(g);
   char linha[4096];
   while(fgets(linha, sizeof linha, stdin))
     {
      char cmd[32] = "", resto[4000] = "";
      sscanf(linha, "%31s %3999[^\n]", cmd, resto);
      std::string k = cmd;
      double a[8] = {0};
      int na = sscanf(resto, "%lf %lf %lf %lf %lf %lf %lf %lf", a, a + 1, a + 2, a + 3, a + 4, a + 5, a + 6, a + 7);
      if(k == "tela") { meu().n[CHART_WIDTH_IN_PIXELS] = (long)a[0]; meu().n[CHART_HEIGHT_IN_PIXELS] = (long)a[1]; if(na > 2) meu().n[CHART_SCALE] = (long)a[2]; }
      else if(k == "dpi") dpi = (int)a[0];
      else if(k == "margem") { meu().n[CHART_SHIFT] = a[0] > 0; meu().d[CHART_SHIFT_SIZE] = a[0]; }
      else if(k == "rola") rola = (int)a[0];
      else if(k == "folga") folga = a[0];
      else if(k == "escala") { manual_min = a[0]; manual_max = a[1]; }
      else if(k == "agora") { agora = (datetime)a[0]; fuso = (long)a[1]; }
      else if(k == "passa") { agora += (datetime)a[0]; relogio += (ulong)(a[0] * 1000000.0); }
      else if(k == "preco") { bid = a[0]; ask = a[1]; }
      else if(k == "conectado") conectado = (int)a[0];
      else if(k == "trava") trava_arquivo = a[0] != 0;
      else if(k == "barra") { Vela b = {(datetime)a[0], a[1], a[2], a[3], a[4]}; if(!barras.empty() && barras.back().t == b.t) barras.back() = b; else barras.push_back(b); }
      else if(k == "abre") { char s[64] = "", p[16] = "", r[64] = ""; sscanf(resto, "%63s %15s %63s", s, p, r); long id = ChartOpen(s, periodo(p)); achar(id)->robo = r; }
      else if(k == "desenho") { char n[128] = ""; long id = 0; sscanf(resto, "%lld %127[^\n]", &id, n); ObjectCreate(id, n, OBJ_TREND, 0, 1, 1.0, 2, 2.0); }
      else if(k == "indicador") { char n[128] = ""; long id = 0; int w = 0; sscanf(resto, "%lld %d %127[^\n]", &id, &w, n); Grafico *q = achar(id); if(w >= (int)q->janelas.size()) q->janelas.resize(w + 1); q->janelas[w].push_back(n); }
      else if(k == "modelo") { char n[128] = ""; sscanf(resto, "%127[^\n]", n); modelos[n] = novo("GOLD", PERIOD_H1); modelos[n].n[CHART_COLOR_BACKGROUND] = 0x123456; }
      else if(k == "global") { char n[128] = ""; double v = 0; sscanf(resto, "%127s %lf", n, &v); globais[n] = v; }
      else if(k == "globais") for(std::map<std::string, double>::iterator q = globais.begin(); q != globais.end(); ++q) printf("GLOBAL %s %g\n", q->first.c_str(), q->second);
      else if(k == "mostra") mostra();
      else if(k == "lista") lista();
      else if(k == "marco") printf("MARCO \n");
      else if(k == "falha") falhas[std::string(resto)] = 1;
      else if(k == "conserta") falhas.erase(std::string(resto));
      else if(k == "atraso") atraso = atoi(resto);
      else if(k == "esquece") globais.clear();
      else if(k == "robo") { char n[64] = ""; long id = 0; sscanf(resto, "%lld %63s", &id, n); achar(id)->robo = n; }
      else if(k == "opcao") { long id = 0, p = 0, v = 0; sscanf(resto, "%lld %lld %lld", &id, &p, &v); achar(id)->n[(int)p] = v; }
#ifdef SIM_SCRIPT
      else if(k == "roda") OnStart();
#else
      else if(k == "liga") { int r = OnInit(); if(r != INIT_SUCCEEDED) printf("FALHOU_INICIO %d\n", r); }
      else if(k == "desliga") OnDeinit(0);
      else if(k == "calcula")
        {
         dynarray<datetime> t; dynarray<double> o, h, l, f; dynarray<long> v, r; dynarray<int> s;
         int n = (int)barras.size();
         ArrayResize(t, n); ArrayResize(o, n); ArrayResize(h, n); ArrayResize(l, n); ArrayResize(f, n);
         for(int i = 0; i < n; i++) { t[i] = barras[i].t; o[i] = barras[i].o; h[i] = barras[i].h; l[i] = barras[i].l; f[i] = barras[i].c; }
         for(std::map<int, dynarray<double> *>::iterator q = buffers.begin(); q != buffers.end(); ++q) ArrayResize(*q->second, n);
         static int antes = 0;
         antes = OnCalculate(n, antes > n ? 0 : antes, t, o, h, l, f, v, r, s);
        }
      else if(k == "tempo") for(int i = 0; i < (na > 0 ? (int)a[0] : 1); i++) { agora += 1; relogio += 1000000; if(cronometro) OnTimer(); }
      else if(k == "mouse") { long x = (long)a[0]; double y = a[1]; relogio += 20000; OnChartEvent(CHARTEVENT_MOUSE_MOVE, x, y, string(na > 2 && a[2] != 0 ? "1" : "0")); }
      else if(k == "clique")                              // como no MetaTrader 5: aviso do objeto e aviso do grafico
        {
         long x = (long)a[0]; double y = a[1];
         relogio += 600000;
         OnChartEvent(CHARTEVENT_OBJECT_CLICK, x, y, string("algum"));
         relogio += 5000;
         OnChartEvent(CHARTEVENT_CLICK, x, y, string(""));
        }
      else if(k == "mudou") { long z = 0; double w = 0; OnChartEvent(CHARTEVENT_CHART_CHANGE, z, w, string("")); }
#endif
      else if(k != "") { printf("COMANDO_DESCONHECIDO %s\n", cmd); return 5; }
      fflush(stdout);
     }
   return 0;
  }
