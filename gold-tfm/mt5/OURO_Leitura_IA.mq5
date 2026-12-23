//+------------------------------------------------------------------+
//|                                              OURO_Leitura_IA.mq5 |
//|  Gold TFM - a leitura da IA no grafico do MetaTrader 5.          |
//|                                                                  |
//|  Este arquivo e so a camada de DESENHO. Quem analisa e o painel  |
//|  Gold TFM; aqui o indicador le o que ele gravou em               |
//|  MQL5\Files\GoldTFM e mostra de forma limpa. Nao calcula sinal,  |
//|  NAO envia ordens e NAO altera nada da conta.                    |
//|                                                                  |
//|  Regra principal: nada cobre os candles. Linhas e faixas ficam   |
//|  atras deles; os textos ficam na margem direita ou, junto de um  |
//|  candle, so onde houver lugar livre (sem lugar, o texto some e a |
//|  explicacao continua ao passar o mouse).                         |
//|                                                                  |
//|  No alto, a direita: Limpo, Analise, Completo, Ocultar e o botao |
//|  que abre e fecha o painel lateral. Passe o mouse sobre uma      |
//|  marcacao para ver a explicacao; clique para abrir os detalhes.  |
//|  Trocar o modo ou esconder uma categoria muda so a tela: a IA    |
//|  continua analisando tudo.                                       |
//|                                                                  |
//|  Estados: possivel = linha tracejada, seta vazada e "?";         |
//|  confirmada = linha continua e seta cheia; invalidada = cinza    |
//|  com X; neutra = cinza pontilhada.                               |
//+------------------------------------------------------------------+
#property copyright "Gold TFM"
#property version   "4.00"
#property description "Leitura da IA do painel Gold TFM: marcacoes, explicacoes, painel lateral e avisos do assistente."
#property description "Le os arquivos gravados pelo painel. Somente visualizacao: nao negocia."
#property indicator_chart_window
#property indicator_buffers 3
#property indicator_plots   3

#property indicator_label1  "MM 200"
#property indicator_type1   DRAW_LINE
#property indicator_color1  C'91,107,130'
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2

#property indicator_label2  "MM 50"
#property indicator_type2   DRAW_LINE
#property indicator_color2  C'132,145,164'
#property indicator_style2  STYLE_SOLID
#property indicator_width2  1

#property indicator_label3  "MM 20"
#property indicator_type3   DRAW_LINE
#property indicator_color3  C'160,170,184'
#property indicator_style3  STYLE_DOT
#property indicator_width3  1

input int  InpLeitura = 2;      // Intervalo de leitura, em segundos
input int  InpParado  = 30;     // Segundos sem noticia do painel Gold TFM para avisar
input bool InpJanela  = true;   // Explicacao em janela propria (false = dica simples do MetaTrader)
input int  InpLargura = 250;    // Largura do painel lateral, em pixels

#define PFX      "XAUIA_"
#define PASTA    "GoldTFM\\"
#define FORMATO  "#GoldTFM;3"
#define FONTE    "Segoe UI"
#define FONTE_F  "Segoe UI Semibold"
#define N_CAT    9
#define N_COR    7
#define N_SEC    5
#define SEC_IA   4             // secao do assistente: a ultima posicao, para nao trocar o que ja estava guardado das outras
#define N_AVISO  6
#define N_INFO   8
#define CAT_SINAL 1
#define CAT_TRAP  2
#define CAT_MEDIA 7
#define COR_NEUTRA 5
#define MAX_TEXTO 62            // o MetaTrader 5 corta textos de objetos com mais de 63 letras
#define TOPO      20            // o alto do canto direito e do nome do robo do grafico
#define PE        20            // altura do risco de evento, no pe do grafico

// cores do quadro (o fundo dos graficos e branco)
#define COR_TINTA  C'22,25,29'
#define COR_ROTULO C'107,114,128'
#define COR_FUNDO  C'255,255,255'
#define COR_BORDA  C'216,220,226'
#define COR_BOTAO  C'238,240,243'
#define COR_ATIVO  C'70,83,106'
#define COR_OK     C'47,100,41'
#define COR_AVISO  C'111,89,0'
#define COR_FALHA  C'176,32,48'
#define COR_MARCA  C'10,20,35'   // cores da marca, medidas nos arquivos oficiais do logotipo
#define COR_OURO   C'224,181,82'
#define COR_CLARO  C'239,243,248'

// as mesmas tabelas de visual.py, na mesma ordem (as cores chegam no arquivo e substituem estas)
string g_cat_id[N_CAT]   = {"sr", "sinal", "trap", "liq", "estr", "zona", "evento", "media", "outros"};
string g_cat_nome[N_CAT] = {"S/R", "Sinal", "Trap", "Liq", "BOS", "OB/FVG", "Evento", "Media", "Div"};
string g_cat_longo[N_CAT];                       // nome completo e modo minimo: chegam no arquivo
int    g_cat_modo[N_CAT] = {1, 1, 1, 2, 2, 2, 2, 1, 3};
string g_cor_id[N_COR]   = {"compra", "venda", "liquidez", "suporte", "resistencia", "neutro", "tendencia"};
color  g_cor[N_COR]   = {C'21,158,170', C'207,132,48', C'137,86,163', C'52,126,47', C'133,54,40', C'123,131,143', C'91,107,130'};
color  g_letra[N_COR] = {C'11,107,115', C'154,82,0', C'109,68,148', C'47,100,41', C'134,51,27', C'90,98,109', C'70,83,106'};
color  g_clara[N_COR] = {C'225,242,244', C'249,239,228', C'240,233,243', C'229,238,228', C'239,229,227', C'238,239,240', C'234,236,239'};

struct Marca
  {
   string   id;
   int      cat;
   string   codigo;
   int      dir;               // 1 alta, -1 baixa, 0 sem direcao
   int      estado;            // 0 possivel, 1 confirmada, 2 invalidada, 3 neutra
   int      cor;
   int      nivel;             // modo em que aparece: 1 limpo, 2 analise, 3 completo
   int      prio;
   bool     antiga;
   string   grupo;             // id da marcacao que divide o mesmo lugar
   int      onde;              // etiqueta: 0 nenhuma, 1 margem direita, 2 junto do candle, 3 embaixo
   datetime et;
   double   ep;
   int      lado;              // 1 acima, -1 abaixo
   string   etiqueta;
   bool     seta;
   string   resumo;
   string   info[N_INFO];
   int      ini;               // tracos desta marcacao: de ini ate fim - 1
   int      fim;
   int      lider;             // quem mostra o codigo desta (-1 = ela mesma)
   int      carona;            // sem lugar para a etiqueta: o codigo foi para a etiqueta desta outra (-1 = nao)
   bool     semlugar;            // a seta cairia em cima de outra: nao e desenhada
   string   junto;             // codigos das marcacoes agrupadas nesta
   int      bx1;               // caixa da etiqueta na tela, em pixels (bx2 <= bx1: sem texto)
   int      by1;
   int      bx2;
   int      by2;
  };

struct Traco
  {
   string   tipo;              // level, zone, segment, arrow, margin, margin_zone, vertical, ema
   int      nivel;
   datetime t1;
   double   p1;
   datetime t2;
   double   p2;
   int      estilo;            // 0 cheia, 1 tracejada, 2 pontilhada
   int      extra;
   string   texto;
  };

struct Linha                   // uma linha do painel lateral
  {
   string sec;
   string rotulo;
   string valor;
   string tom;
   string marca;
  };

struct Aviso                   // um aviso do assistente
  {
   long   num;
   long   utc;
   string tipo;                // atencao, oportunidade, confirmacao, risco, info
   string titulo;
   string detalhe;
   string confirma;
   string invalida;
  };

struct Botao
  {
   int x1;
   int y1;
   int x2;
   int y2;
   int acao;
   int arg;
  };

struct Etiqueta                // texto a posicionar
  {
   int    marca;
   string nome;
   string texto;
   color  cor;
   int    prio;
   double nivel;               // preco que a etiqueta nomeia
   int    y;
   int    w;
   int    seta;                // 1 alta, -1 baixa, 0 sem seta
   bool   cheia;
   int    posto;               // altura em que ficou (-1 = sem lugar)
  };

Marca    g_m[];
int      g_mn = 0;
Traco    g_t[];
int      g_tn = 0;
Linha    g_l[];
int      g_ln = 0;
Botao    g_b[];
int      g_bn = 0;
Etiqueta g_e[];
int      g_en = 0;
string   g_sec_id[N_SEC];
string   g_sec_nome[N_SEC];
int      g_sn = 0;
bool     g_sec_fechada[N_SEC];
bool     g_desl[N_CAT];        // categorias desligadas

string   g_tf = "";            // periodo deste grafico no formato do painel ("5m", "1h"...)
ushort   g_sep = 0;
ushort   g_esp = 0;
double   g_k = 1.0;            // pixels reais por pixel de 96 dpi
int      g_modo = 1;           // 1 limpo, 2 analise, 3 completo
bool     g_oculto = false;
bool     g_aberto = true;      // painel lateral
bool     g_curto = false;      // grafico estreito: o painel fica recolhido
bool     g_volta = false;      // grafico rolado para o passado
bool     g_embaixo = false;    // ha candles no lugar do painel
int      g_painel = 0;         // largura do painel na tela agora (0 = recolhido)
int      g_barra_y = -1;       // altura da barra de botoes quando o painel esta recolhido (-1 = sem lugar)
long     g_grafico = -1;       // em que grafico o indicador esta
string   g_det = "";           // marcacao aberta nos detalhes
bool     g_cats = false;       // painel mostrando as categorias e a legenda
int      g_pfim = 0;           // ate onde vao as linhas do painel
string   g_sobre = "";         // marcacao debaixo do mouse

// estado.txt
bool     g_tem = false;        // ha arquivo do painel, completo e deste formato
long     g_utc = 0;
string   g_simbolo = "";
string   g_versao = "";
string   g_cod = "";
string   g_txt = "";
long     g_seq_novo = -1;      // numero anunciado
long     g_seq = -1;           // numero das marcacoes carregadas
bool     g_velho = true;       // painel parado: nada e mostrado como atual

// tela
int      g_W = 0;
int      g_H = 0;
int      g_passo = 8;
int      g_prim = 0;
int      g_x0 = 0;
int      g_ytop = 0;
int      g_ybot = 1;
double   g_pmax = 1.0;
double   g_pmin = 0.0;
datetime g_ult = 0;
int      g_per = 60;
int      g_yh[];               // maxima e minima de cada barra visivel, em pixels
int      g_yl[];
int      g_vis = 0;
int      g_dir = 0;            // limite direito para as etiquetas (onde comeca o painel)
string   g_assin = "";

// lugares ocupados por textos
int      g_ox1[];
int      g_oy1[];
int      g_ox2[];
int      g_oy2[];
int      g_on = 0;

// linhas horizontais desenhadas agora: os textos junto dos candles procuram lugar fora delas
int      g_hx1[];
int      g_hx2[];
int      g_hy[];
int      g_hn = 0;

string   g_fica[];             // objetos do desenho atual
int      g_fn = 0;
int      g_novos = 0;          // objetos criados neste desenho
int      g_pq = 0;             // objetos usados pelo painel (quadros e letras)
int      g_pl = 0;
string   g_vivo[3];            // letras de preco, bid/ask e spread (atualizadas a cada tick)

// avisos do assistente: o painel analisa, decide o que falar e quem fala; aqui eles aparecem e, na vez do MetaTrader, tocam
Aviso    g_a[];
int      g_an = 0;
bool     g_av_tem = false;     // o painel ja mandou os avisos
long     g_av_utc = 0;
string   g_av_cod = "";        // ativo, silenciado ou pausado
string   g_av_txt = "";
string   g_av_tom = "";
string   g_av_quem = "";       // quem fala agora
bool     g_av_mostra = true;   // avisos no MetaTrader ligados no painel
long     g_av_ultimo = 0;
long     g_av_aberto = -1;     // aviso com os detalhes abertos (-1 = o mais novo, 0 = nenhum)
long     g_av_visto = 0;       // aviso curto dispensado com um clique
int      g_nota = -1;          // aviso curto na tela (so com o painel recolhido)
int      g_nota_y = 0;
int      g_nota_w = 0;
int      g_nota_h = 0;
int      g_nota_larg = 0;
bool     g_mudo = false;       // som desligado so neste MetaTrader; vale para todos os graficos
uint     g_ordem = 0;          // ordem em que quadros e letras entram no desenho do painel
uint     g_ordem_feita = 0;    // a mesma ordem, quando os objetos que estao na tela foram criados

int      g_tique = 0;
int      g_visiveis = 0;
long     g_passagens = 0;
long     g_cliques = 0;
int      g_teste = -1;         // autoteste da explicacao: 1 passou, 0 falhou, -1 ainda nao rodou
int      g_erro = 0;
double   g_ms = 0.0;
ulong    g_clique_em = 0;
int      g_clique_x = -1;
int      g_clique_y = -1;
ulong    g_preco_em = 0;
int      g_hrsi = INVALID_HANDLE;
int      g_hatr = INVALID_HANDLE;

double   Buf200[];
double   Buf50[];
double   Buf20[];

//+------------------------------------------------------------------+
//| Utilidades                                                       |
//+------------------------------------------------------------------+
string TfCodigo(const ENUM_TIMEFRAMES tf)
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
      default:
         break;
     }
   return("");
  }

//+------------------------------------------------------------------+
int Px(const double v)
  {
   return((int)MathRound(v * g_k));
  }

//+------------------------------------------------------------------+
int Menor(const int a, const int b)
  {
   return(a < b ? a : b);
  }

//+------------------------------------------------------------------+
int Maior(const int a, const int b)
  {
   return(a > b ? a : b);
  }

//+------------------------------------------------------------------+
int Dist(const int a, const int b)
  {
   return(a > b ? a - b : b - a);
  }

//+------------------------------------------------------------------+
//| Preferencias deste grafico, guardadas pelo proprio MetaTrader 5  |
//| (variaveis globais do terminal): sobrevivem ao reinicio.         |
//+------------------------------------------------------------------+
double Guardado(const string nome, const double padrao)
  {
   string k = PFX + g_tf + "_" + nome;
   if(GlobalVariableCheck(k))
      return(GlobalVariableGet(k));
   return(padrao);
  }

//+------------------------------------------------------------------+
void Guarda(const string nome, const double valor)
  {
   GlobalVariableSet(PFX + g_tf + "_" + nome, valor);
   GlobalVariablesFlush();
  }

//+------------------------------------------------------------------+
//| 4031.8 -> 4.031,80                                               |
//+------------------------------------------------------------------+
string Preco(const double v)
  {
   string s = DoubleToString(v, 2);
   int n = StringLen(s);
   string inteiro = StringSubstr(s, 0, n - 3);
   string dec = StringSubstr(s, n - 2, 2);
   int k = StringLen(inteiro);
   if(k > 3)
      inteiro = StringSubstr(inteiro, 0, k - 3) + "." + StringSubstr(inteiro, k - 3, 3);
   return(inteiro + "," + dec);
  }

//+------------------------------------------------------------------+
//| Mistura uma cor com o branco do fundo (0 = branco, 1 = a cor).   |
//+------------------------------------------------------------------+
//| 45 -> "45 s"; 400 -> "6 min"; 9000 -> "2 h"                      |
//+------------------------------------------------------------------+
string Tempo(const long s)
  {
   if(s < 120)
      return(IntegerToString(s) + " s");
   if(s < 7200)
      return(IntegerToString(s / 60) + " min");
   return(IntegerToString(s / 3600) + " h");
  }

//+------------------------------------------------------------------+
color Clareia(const color c, const double f)
  {
   int v = (int)c;
   int r = (int)MathRound(255 - (255 - (v & 0xFF)) * f);
   int g = (int)MathRound(255 - (255 - ((v >> 8) & 0xFF)) * f);
   int b = (int)MathRound(255 - (255 - ((v >> 16) & 0xFF)) * f);
   return((color)(r | (g << 8) | (b << 16)));
  }

//+------------------------------------------------------------------+
int CatDe(const string id)
  {
   for(int i = 0; i < N_CAT; i++)
      if(g_cat_id[i] == id)
         return(i);
   return(N_CAT - 1);
  }

//+------------------------------------------------------------------+
int CorDe(const string id)
  {
   for(int i = 0; i < N_COR; i++)
      if(g_cor_id[i] == id)
         return(i);
   return(COR_NEUTRA);
  }

//+------------------------------------------------------------------+
int AchaMarca(const string id)
  {
   if(id == "")
      return(-1);
   for(int i = 0; i < g_mn; i++)
      if(g_m[i].id == id)
         return(i);
   return(-1);
  }

//+------------------------------------------------------------------+
//| Medida real do texto na fonte usada, em pixels.                  |
//+------------------------------------------------------------------+
int LarguraTexto(const string texto, const int tam, const bool forte)
  {
   if(texto == "")
      return(0);
   uint w = 0;
   uint h = 0;
   if(forte)
      TextSetFont(FONTE_F, -10 * tam, 0, 0);
   else
      TextSetFont(FONTE, -10 * tam, 0, 0);
   if(TextGetSize(texto, w, h) && w > 0)
      return((int)w);
   return((int)MathCeil(StringLen(texto) * tam * g_k * 0.75));
  }

//+------------------------------------------------------------------+
int AlturaTexto(const int tam)
  {
   uint w = 0;
   uint h = 0;
   TextSetFont(FONTE, -10 * tam, 0, 0);
   if(TextGetSize("Ag", w, h) && h > 0)
      return((int)h);
   return((int)MathCeil(tam * g_k * 1.8));
  }

//+------------------------------------------------------------------+
//| Quebra um texto em linhas de ate "largura" pixels. Passou de     |
//| "maximo" linhas: termina com "...". -> numero de linhas          |
//+------------------------------------------------------------------+
int Quebra(const string texto, const int largura, const int tam, const bool forte, const int maximo, string &sai[])
  {
   ArrayResize(sai, 0);
   string p[];
   int n = StringSplit(texto, g_esp, p);
   string linha = "";
   int k = 0;
   for(int i = 0; i < n; i++)
     {
      if(p[i] == "")
         continue;
      string tenta = p[i];
      if(linha != "")
         tenta = linha + " " + p[i];
      if(linha == "" || (StringLen(tenta) <= MAX_TEXTO && LarguraTexto(tenta, tam, forte) <= largura))
        {
         linha = tenta;
         continue;
        }
      if(k == maximo - 1)
        {
         linha = linha + "...";
         break;
        }
      ArrayResize(sai, k + 1, 16);
      sai[k] = linha;
      k++;
      linha = p[i];
     }
   if(linha != "")
     {
      if(StringLen(linha) > MAX_TEXTO)
         linha = StringSubstr(linha, 0, MAX_TEXTO);
      ArrayResize(sai, k + 1, 16);
      sai[k] = linha;
      k++;
     }
   return(k);
  }

//+------------------------------------------------------------------+
//| Arquivos                                                         |
//+------------------------------------------------------------------+
//| Le um arquivo do painel. So vale completo (termina com #END) e   |
//| no formato que este indicador conhece. -> numero de linhas       |
//+------------------------------------------------------------------+
int LeArquivo(const string nome, string &linhas[])
  {
   ArrayResize(linhas, 0);
   ResetLastError();
   int h = FileOpen(PASTA + nome, FILE_READ | FILE_TXT | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE, '\t', CP_UTF8);
   if(h == INVALID_HANDLE)
      return(0);
   int n = 0;
   while(!FileIsEnding(h))
     {
      string s = FileReadString(h);
      int len = StringLen(s);
      while(len > 0 && (StringGetCharacter(s, len - 1) == 13 || StringGetCharacter(s, len - 1) == 10))
         len--;                                  // tira a quebra de linha que sobrar no fim
      if(len < 2)
         continue;
      if(len < StringLen(s))
         s = StringSubstr(s, 0, len);
      ArrayResize(linhas, n + 1, 512);
      linhas[n] = s;
      n++;
     }
   FileClose(h);
   if(n < 3 || StringFind(linhas[0], FORMATO) != 0 || StringFind(linhas[n - 1], "#END") != 0)
      return(0);
   return(n);
  }

//+------------------------------------------------------------------+
void LeEstado()
  {
   string ln[];
   string f[];
   int n = LeArquivo("estado.txt", ln);
   if(n == 0)
     {
      g_tem = false;
      return;
     }
   g_tem = true;
   g_ln = 0;
   g_sn = 0;
   for(int i = 1; i < n - 1; i++)
     {
      int c = StringSplit(ln[i], g_sep, f);
      if(c >= 9 && f[0] == "META")
        {
         g_utc = StringToInteger(f[1]);
         g_simbolo = f[3];
         g_versao = f[6];
         g_cod = f[7];
         g_txt = f[8];
        }
      else
         if(c >= 5 && f[0] == "C")
           {
            int k = CorDe(f[1]);
            g_cor[k] = StringToColor(f[2]);
            g_letra[k] = StringToColor(f[3]);
            g_clara[k] = StringToColor(f[4]);
           }
         else
            if(c >= 4 && f[0] == "CAT")
              {
               g_cat_longo[CatDe(f[1])] = f[2];
               g_cat_modo[CatDe(f[1])] = (int)StringToInteger(f[3]);
              }
         else
            if(c >= 3 && f[0] == "SEQ")
              {
               if(f[1] == g_tf)
                  g_seq_novo = StringToInteger(f[2]);
              }
            else
               if(c >= 3 && f[0] == "SEC")
                 {
                  if(g_sn < N_SEC - 1)
                    {
                     g_sec_id[g_sn] = f[1];
                     g_sec_nome[g_sn] = f[2];
                     g_sn++;
                    }
                 }
               else
                  if(c >= 5 && f[0] == "L" && (f[1] == g_tf || f[1] == "*"))
                    {
                     ArrayResize(g_l, g_ln + 1, 64);
                     g_l[g_ln].sec = f[2];
                     g_l[g_ln].rotulo = f[3];
                     g_l[g_ln].valor = f[4];
                     g_l[g_ln].tom = "";
                     g_l[g_ln].marca = "";
                     if(c > 5)
                        g_l[g_ln].tom = f[5];
                     if(c > 6)
                        g_l[g_ln].marca = f[6];
                     g_ln++;
                    }
     }
  }

//+------------------------------------------------------------------+
//| Variaveis globais do terminal que valem para todos os graficos.  |
//+------------------------------------------------------------------+
double Global(const string nome)
  {
   if(GlobalVariableCheck(PFX + nome))
      return(GlobalVariableGet(PFX + nome));
   return(0.0);
  }

//+------------------------------------------------------------------+
//| Um aviso esta tocando agora neste MetaTrader?                    |
//+------------------------------------------------------------------+
bool Tocando()
  {
   return((double)TimeGMT() <= Global("som_fim"));
  }

//+------------------------------------------------------------------+
bool AvisosVelhos()
  {
   long idade = (long)TimeGMT() - g_av_utc;
   return(!g_av_tem || idade > InpParado || idade < -300);
  }

//+------------------------------------------------------------------+
int EstadoDe(const string s)
  {
   if(s == "confirmed")
      return(1);
   if(s == "invalidated")
      return(2);
   if(s == "neutral")
      return(3);
   return(0);                                    // na duvida, e so possibilidade: nunca confirma sozinho
  }

//+------------------------------------------------------------------+
bool LeMarcas()
  {
   string ln[];
   string f[];
   int n = LeArquivo("marcas_" + g_tf + ".txt", ln);
   if(n == 0)
      return(false);
   int c = StringSplit(ln[0], g_sep, f);
   if(c < 4 || f[2] != g_tf)
      return(false);
   long seq = StringToInteger(f[3]);
   if(seq == g_seq)
      return(false);
   int mn = 0;
   int tn = 0;
   for(int i = 1; i < n - 1; i++)
     {
      c = StringSplit(ln[i], g_sep, f);
      if(c >= 18 && f[0] == "M")
        {
         ArrayResize(g_m, mn + 1, 64);
         g_m[mn].id = f[1];
         g_m[mn].cat = CatDe(f[2]);
         g_m[mn].codigo = f[3];
         g_m[mn].dir = 0;
         if(f[4] == "up")
            g_m[mn].dir = 1;
         if(f[4] == "down")
            g_m[mn].dir = -1;
         g_m[mn].estado = EstadoDe(f[5]);
         g_m[mn].cor = CorDe(f[6]);
         g_m[mn].nivel = (int)StringToInteger(f[7]);
         g_m[mn].prio = (int)StringToInteger(f[8]);
         g_m[mn].antiga = (f[9] == "1");
         g_m[mn].grupo = f[10];
         g_m[mn].onde = 0;
         if(f[11] == "margin")
            g_m[mn].onde = 1;
         if(f[11] == "point")
            g_m[mn].onde = 2;
         if(f[11] == "bottom")
            g_m[mn].onde = 3;
         g_m[mn].et = (datetime)StringToInteger(f[12]);
         g_m[mn].ep = StringToDouble(f[13]);
         g_m[mn].lado = 1;
         if(f[14] == "below")
            g_m[mn].lado = -1;
         g_m[mn].etiqueta = f[15];
         g_m[mn].seta = (f[16] == "1");
         g_m[mn].resumo = f[17];
         for(int k = 0; k < N_INFO; k++)
            g_m[mn].info[k] = "";
         g_m[mn].ini = tn;
         g_m[mn].fim = tn;
         g_m[mn].lider = -1;
         g_m[mn].junto = "";
         g_m[mn].bx1 = 0;
         g_m[mn].by1 = 0;
         g_m[mn].bx2 = 0;
         g_m[mn].by2 = 0;
         mn++;
        }
      else
         if(c >= 10 && f[0] == "T" && mn > 0)
           {
            ArrayResize(g_t, tn + 1, 128);
            g_t[tn].tipo = f[2];
            g_t[tn].nivel = (int)StringToInteger(f[3]);
            g_t[tn].t1 = (datetime)StringToInteger(f[4]);
            g_t[tn].p1 = StringToDouble(f[5]);
            g_t[tn].t2 = (datetime)StringToInteger(f[6]);
            g_t[tn].p2 = StringToDouble(f[7]);
            g_t[tn].estilo = (int)StringToInteger(f[8]);
            g_t[tn].extra = (int)StringToInteger(f[9]);
            g_t[tn].texto = "";
            if(c > 10)
               g_t[tn].texto = f[10];
            tn++;
            g_m[mn - 1].fim = tn;
           }
         else
            if(c >= 4 && f[0] == "I" && mn > 0)
              {
               int k = (int)StringToInteger(f[2]);
               if(k >= 0 && k < N_INFO)
                  g_m[mn - 1].info[k] = f[3];
              }
     }
   g_mn = mn;
   g_tn = tn;
   g_seq = seq;
   g_teste = -1;                                 // marcacoes novas: testa a explicacao de novo
   if(AchaMarca(g_det) < 0)
      g_det = "";
   return(true);
  }

//+------------------------------------------------------------------+
//| Conversao entre preco/horario e pixels                           |
//+------------------------------------------------------------------+
int Yp(const double p)
  {
   return(g_ytop + (int)MathRound((g_pmax - p) / (g_pmax - g_pmin) * (g_ybot - g_ytop)));
  }

//+------------------------------------------------------------------+
//| Mede a tela e as barras visiveis. -> pronto para desenhar?       |
//+------------------------------------------------------------------+
bool Escala()
  {
   g_W = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS, 0);
   g_H = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS, 0);
   g_passo = 1 << (int)ChartGetInteger(0, CHART_SCALE, 0);
   g_prim = (int)ChartGetInteger(0, CHART_FIRST_VISIBLE_BAR, 0);
   g_pmax = ChartGetDouble(0, CHART_PRICE_MAX, 0);
   g_pmin = ChartGetDouble(0, CHART_PRICE_MIN, 0);
   g_ult = iTime(_Symbol, _Period, 0);
   g_per = PeriodSeconds(_Period);
   if(g_W <= 0 || g_H <= 0 || g_ult <= 0 || g_per <= 0 || g_pmax <= g_pmin)
      return(false);
   // calibra com a primeira barra visivel e os precos do alto e de baixo do grafico
   g_x0 = 0;
   g_ytop = 0;
   g_ybot = g_H;
   datetime t = iTime(_Symbol, _Period, g_prim);
   int x = 0;
   int y = 0;
   if(t > 0 && ChartTimePriceToXY(0, 0, t, g_pmax, x, y))
     {
      g_x0 = x;
      g_ytop = y;
     }
   if(t > 0 && ChartTimePriceToXY(0, 0, t, g_pmin, x, y))
      g_ybot = y;
   if(g_ybot <= g_ytop)
     {
      g_ytop = 0;
      g_ybot = g_H;
     }
   // barras visiveis em pixels, da mais antiga para a mais nova
   g_vis = g_prim + 1;
   int cabem = g_W / g_passo + 2;
   if(g_vis > cabem)
      g_vis = cabem;
   ArrayResize(g_yh, g_vis);
   ArrayResize(g_yl, g_vis);
   for(int i = 0; i < g_vis; i++)
     {
      g_yh[i] = Yp(iHigh(_Symbol, _Period, g_prim - i));
      g_yl[i] = Yp(iLow(_Symbol, _Period, g_prim - i));
     }
   // o painel so fica aberto na margem livre: rolando para o passado ha candles ali, e ele recolhe sozinho
   int fim = g_x0 + g_prim * g_passo + g_passo / 2;
   g_volta = (fim > g_W * (1.0 - ChartGetDouble(0, CHART_SHIFT_SIZE, 0) / 100.0) + 3 * g_passo);
   g_embaixo = (fim > g_W - Px(InpLargura));
   return(true);
  }

//+------------------------------------------------------------------+
int Xt(const datetime t)
  {
   int s = 0;
   if(t > g_ult)
      s = -(int)((long)(t - g_ult) / g_per);
   else
     {
      s = iBarShift(_Symbol, _Period, t, false);
      if(s < 0)
         s = g_prim + 5000;
     }
   return(g_x0 + (g_prim - s) * g_passo);
  }

//+------------------------------------------------------------------+
double Py(const int y)
  {
   return(g_pmax - (double)(y - g_ytop) / (g_ybot - g_ytop) * (g_pmax - g_pmin));
  }

//+------------------------------------------------------------------+
//| Horario de uma posicao horizontal (barra mais proxima).          |
//+------------------------------------------------------------------+
datetime Tx(const int x)
  {
   int s = g_prim - (int)MathRound((double)(x - g_x0) / g_passo);
   if(s < 0)
      return(g_ult + (datetime)(-s) * g_per);
   datetime t = iTime(_Symbol, _Period, s);
   if(t <= 0)
      return(g_ult);
   return(t);
  }

//+------------------------------------------------------------------+
//| Lugar ocupado por textos                                         |
//+------------------------------------------------------------------+
void Ocupa(const int x1, const int y1, const int x2, const int y2)
  {
   ArrayResize(g_ox1, g_on + 1, 64);
   ArrayResize(g_oy1, g_on + 1, 64);
   ArrayResize(g_ox2, g_on + 1, 64);
   ArrayResize(g_oy2, g_on + 1, 64);
   g_ox1[g_on] = x1;
   g_oy1[g_on] = y1;
   g_ox2[g_on] = x2;
   g_oy2[g_on] = y2;
   g_on++;
  }

//+------------------------------------------------------------------+
bool Livre(const int n, const int x1, const int y1, const int x2, const int y2)
  {
   for(int k = 0; k < n; k++)
      if(x1 < g_ox2[k] && x2 > g_ox1[k] && y1 < g_oy2[k] && y2 > g_oy1[k])
         return(false);
   return(true);
  }

//+------------------------------------------------------------------+
bool SemTexto(const int x1, const int y1, const int x2, const int y2)
  {
   return(Livre(g_on, x1, y1, x2, y2));
  }

//+------------------------------------------------------------------+
//| Nenhum candle (nem pavio) encosta nesta caixa?                   |
//+------------------------------------------------------------------+
bool SemCandle(const int x1, const int y1, const int x2, const int y2)
  {
   int a = (x1 - g_x0) / g_passo - 1;
   int b = (x2 - g_x0) / g_passo + 1;
   if(a < 0)
      a = 0;
   if(b > g_vis - 1)
      b = g_vis - 1;
   for(int i = a; i <= b; i++)
      if(g_yh[i] - 2 < y2 && g_yl[i] + 2 > y1)
         return(false);
   return(true);
  }

//+------------------------------------------------------------------+
//| Nenhuma linha (nivel, borda de faixa, media) corta esta caixa?   |
//+------------------------------------------------------------------+
//| Altura da seta: perto da maxima (ou minima) marcada, mas livre   |
//| dos candles vizinhos, que ficam debaixo dela no grafico afastado |
//+------------------------------------------------------------------+
int PontaDaSeta(const int x, const int y, const bool acima)
  {
   int fim = y;
   int a = Maior(0, (x - Px(6) - g_x0) / g_passo);
   int b = Menor(g_vis - 1, (x + Px(6) - g_x0) / g_passo + 1);
   for(int i = a; i <= b; i++)
     {
      if(acima && g_yh[i] < fim && g_yh[i] > y - Px(40))
         fim = g_yh[i];
      if(!acima && g_yl[i] > fim && g_yl[i] < y + Px(40))
         fim = g_yl[i];
     }
   return(acima ? fim - Px(3) : fim + Px(3));
  }

//+------------------------------------------------------------------+
//| Em movimento ingreme o candle vizinho pode passar da ponta da    |
//| seta: ai ela nao e desenhada (a marcacao continua no painel).    |
//+------------------------------------------------------------------+
bool SetaLivre(const int x, const int y1, const int y2)
  {
   for(int i = 0; i < g_vis; i++)
      if(Dist(g_x0 + i * g_passo, x) < Px(6) + g_passo / 2 && g_yh[i] < y2 && g_yl[i] > y1)
         return(false);
   return(true);
  }

//+------------------------------------------------------------------+
bool SemLinha(const int x1, const int y1, const int x2, const int y2)
  {
   for(int k = 0; k < g_hn; k++)
      if(g_hy[k] >= y1 && g_hy[k] <= y2 && x1 < g_hx2[k] && x2 > g_hx1[k])
         return(false);
   int tot = ArraySize(Buf200);
   int a = (x1 - g_x0) / g_passo - 1;
   int b = (x2 - g_x0) / g_passo + 1;
   for(int i = (a < 0 ? 0 : a); i <= b && i < g_vis; i++)
     {
      int n = tot - 1 - (g_prim - i);
      if(n < 0 || n >= tot || g_desl[CAT_MEDIA])
         continue;
      for(int k = 0; k < g_modo && k < 3; k++)
        {
         int y = Yp(k == 0 ? Buf200[n] : (k == 1 ? Buf50[n] : Buf20[n]));
         if(y >= y1 && y <= y2)
            return(false);
        }
     }
   return(true);
  }

//+------------------------------------------------------------------+
//| Objetos do desenho                                               |
//+------------------------------------------------------------------+
void Fica(const string nome)
  {
   ArrayResize(g_fica, g_fn + 1, 256);
   g_fica[g_fn] = nome;
   g_fn++;
  }

//+------------------------------------------------------------------+
//| Propriedades de todo objeto deste indicador. dica = texto que o  |
//| MetaTrader mostra ao parar o mouse; uma quebra de linha desliga. |
//+------------------------------------------------------------------+
void Comum(const string nome, const bool atras, const string dica)
  {
   ObjectSetInteger(0, nome, OBJPROP_BACK, atras);
   ObjectSetInteger(0, nome, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, nome, OBJPROP_HIDDEN, true);
   ObjectSetString(0, nome, OBJPROP_TOOLTIP, dica);
   Fica(nome);
  }

//+------------------------------------------------------------------+
void TracaLinha(const string nome, const datetime t1, const double p1, const datetime t2, const double p2,
                const color c, const int estilo, const string dica)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_TREND, 0, t1, p1, t2, p2);
      ObjectSetInteger(0, nome, OBJPROP_RAY_RIGHT, false);
      ObjectSetInteger(0, nome, OBJPROP_RAY_LEFT, false);
      ObjectSetInteger(0, nome, OBJPROP_WIDTH, 1);
      g_novos++;
     }
   else
     {
      ObjectMove(0, nome, 0, t1, p1);
      ObjectMove(0, nome, 1, t2, p2);
     }
   int e = STYLE_SOLID;
   if(estilo == 1)
      e = STYLE_DASH;
   if(estilo == 2)
      e = STYLE_DOT;
   ObjectSetInteger(0, nome, OBJPROP_STYLE, e);
   ObjectSetInteger(0, nome, OBJPROP_COLOR, c);
   Comum(nome, true, dica);
   if(p1 == p2)
     {
      ArrayResize(g_hx1, g_hn + 1, 64);
      ArrayResize(g_hx2, g_hn + 1, 64);
      ArrayResize(g_hy, g_hn + 1, 64);
      g_hx1[g_hn] = Xt(t1);
      g_hx2[g_hn] = Xt(t2);
      g_hy[g_hn] = Yp(p1);
      g_hn++;
     }
  }

//+------------------------------------------------------------------+
//| Faixa atras dos candles. O retangulo do MetaTrader 5 nao tem     |
//| transparencia: a cor ja vem clara, misturada com o fundo branco. |
//+------------------------------------------------------------------+
void TracaFaixa(const string nome, const datetime t1, const double p1, const datetime t2, const double p2,
                const color c, const bool cheia, const string dica)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_RECTANGLE, 0, t1, p1, t2, p2);
      ObjectSetInteger(0, nome, OBJPROP_WIDTH, 1);
      g_novos++;
     }
   else
     {
      ObjectMove(0, nome, 0, t1, p1);
      ObjectMove(0, nome, 1, t2, p2);
     }
   ObjectSetInteger(0, nome, OBJPROP_FILL, cheia);
   if(cheia)
      ObjectSetInteger(0, nome, OBJPROP_STYLE, STYLE_SOLID);
   else
      ObjectSetInteger(0, nome, OBJPROP_STYLE, STYLE_DOT);
   ObjectSetInteger(0, nome, OBJPROP_COLOR, c);
   Comum(nome, true, dica);
  }

//+------------------------------------------------------------------+
//| Seta pequena, do lado de fora do candle (acima da maxima ou      |
//| abaixo da minima). Vazada = possivel; cheia = confirmada.        |
//+------------------------------------------------------------------+
void TracaSeta(const string nome, const datetime t, const double p, const int codigo, const bool acima,
               const color c, const string dica)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_ARROW, 0, t, p);
      ObjectSetInteger(0, nome, OBJPROP_WIDTH, 1);
      g_novos++;
     }
   else
      ObjectMove(0, nome, 0, t, p);
   ObjectSetInteger(0, nome, OBJPROP_ARROWCODE, codigo);
   if(acima)
      ObjectSetInteger(0, nome, OBJPROP_ANCHOR, ANCHOR_BOTTOM);
   else
      ObjectSetInteger(0, nome, OBJPROP_ANCHOR, ANCHOR_TOP);
   ObjectSetInteger(0, nome, OBJPROP_COLOR, c);
   Comum(nome, false, dica);
  }

//+------------------------------------------------------------------+
void TracaTexto(const string nome, const datetime t, const double p, const string texto, const color c,
                const int ancora, const string dica)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_TEXT, 0, t, p);
      ObjectSetString(0, nome, OBJPROP_FONT, FONTE);
      ObjectSetInteger(0, nome, OBJPROP_FONTSIZE, 8);
      g_novos++;
     }
   else
      ObjectMove(0, nome, 0, t, p);
   ObjectSetInteger(0, nome, OBJPROP_ANCHOR, ancora);
   ObjectSetInteger(0, nome, OBJPROP_COLOR, c);
   ObjectSetString(0, nome, OBJPROP_TEXT, texto);
   Comum(nome, false, dica);
  }

//+------------------------------------------------------------------+
//| Apaga do grafico as marcacoes que nao fazem mais parte do        |
//| desenho (so as deste indicador; os seus desenhos ficam).         |
//+------------------------------------------------------------------+
void Varre()
  {
   for(int i = ObjectsTotal(0, -1, -1) - 1; i >= 0; i--)
     {
      string nm = ObjectName(0, i, -1, -1);
      if(StringFind(nm, PFX + "M_") != 0)
         continue;
      bool fica = false;
      for(int k = 0; k < g_fn && !fica; k++)
         fica = (g_fica[k] == nm);
      if(!fica)
         ObjectDelete(0, nm);
     }
  }

//+------------------------------------------------------------------+
//| O que aparece agora                                              |
//+------------------------------------------------------------------+
bool Visivel(const int i)
  {
   if(g_oculto || !g_tem || g_simbolo != _Symbol)
      return(false);
   if(g_m[i].nivel > g_modo || g_desl[g_m[i].cat])
      return(false);
   // painel parado: sinal e armadilha antigos nao podem parecer atuais
   if(g_velho && (g_m[i].cat == CAT_SINAL || g_m[i].cat == CAT_TRAP))
      return(false);
   return(true);
  }

//+------------------------------------------------------------------+
//| Marcacoes no mesmo lugar dividem uma etiqueta: a de menor        |
//| prioridade empresta o codigo dela para a lider, se a lider       |
//| estiver visivel. Lider desligada: cada uma aparece sozinha.      |
//+------------------------------------------------------------------+
void Agrupa()
  {
   for(int i = 0; i < g_mn; i++)
     {
      g_m[i].lider = -1;
      g_m[i].carona = -1;
      g_m[i].junto = "";
     }
   for(int i = 0; i < g_mn; i++)
     {
      if(g_m[i].grupo == "" || !Visivel(i))
         continue;
      int k = AchaMarca(g_m[i].grupo);
      if(k < 0 || k == i || !Visivel(k))
         continue;
      g_m[i].lider = k;
      if(StringFind(g_m[k].junto, g_m[i].codigo) < 0)
         g_m[k].junto = g_m[k].junto + " " + ShortToString(0x00B7) + " " + g_m[i].codigo;
     }
  }

//+------------------------------------------------------------------+
color CorLinha(const int i)
  {
   color c = g_cor[g_m[i].cor];
   if(g_velho || g_m[i].estado >= 2)
      c = g_cor[COR_NEUTRA];
   if(g_m[i].antiga || g_velho)
      return(Clareia(c, 0.55));                  // analise antiga: apagada
   return(c);
  }

//+------------------------------------------------------------------+
color CorTexto(const int i)
  {
   if(g_velho || g_m[i].estado >= 2)
      return(g_letra[COR_NEUTRA]);
   return(g_letra[g_m[i].cor]);
  }

//+------------------------------------------------------------------+
//| Letra do simbolo (fonte Wingdings): 233/234 setas cheias,        |
//| 241/242 vazadas, 251 X, 159 ponto.                               |
//+------------------------------------------------------------------+
int Simbolo(const int dir, const int estado)
  {
   if(estado == 2)
      return(251);
   if(estado == 3 || dir == 0)
      return(159);
   if(estado == 1)
      return(dir > 0 ? 233 : 234);
   return(dir > 0 ? 241 : 242);
  }

//+------------------------------------------------------------------+
string EstadoNome(const int e)
  {
   if(e == 1)
      return("Confirmada");
   if(e == 2)
      return("Invalidada");
   if(e == 3)
      return("Neutra");
   return("Poss" + ShortToString(0x00ED) + "vel");
  }

//+------------------------------------------------------------------+
//| Dica simples (so quando a janela propria esta desligada).        |
//+------------------------------------------------------------------+
string Dica(const int i)
  {
   if(InpJanela)
      return("\n");
   return(g_m[i].info[0] + " (" + EstadoNome(g_m[i].estado) + ")\n" + g_m[i].info[2] + "\nConfirma: " + g_m[i].info[5] +
          "\nInvalida: " + g_m[i].info[6]);
  }

//+------------------------------------------------------------------+
//| Barras da margem direita usadas pelos tracos dos sinais.         |
//+------------------------------------------------------------------+
int BarrasMargem()
  {
   int n = (int)MathCeil(Px(16) / (double)g_passo);
   return(Maior(1, n));
  }

//+------------------------------------------------------------------+
//| Barras entre o ultimo candle e o comeco das etiquetas.           |
//+------------------------------------------------------------------+
int BarrasEtiqueta()
  {
   return(BarrasMargem() + (g_passo >= 16 ? 1 : 2));
  }

//+------------------------------------------------------------------+
void PedeEtiqueta(const int i, const string nome, const string texto, const int prio, const double p,
                  const int seta, const bool cheia)
  {
   ArrayResize(g_e, g_en + 1, 64);
   g_e[g_en].marca = i;
   g_e[g_en].nome = nome;
   g_e[g_en].texto = texto;
   g_e[g_en].cor = CorTexto(i);
   g_e[g_en].prio = prio;
   g_e[g_en].nivel = p;
   g_e[g_en].y = Yp(p);
   g_e[g_en].w = LarguraTexto(texto, 8, false);
   g_e[g_en].seta = seta;
   g_e[g_en].cheia = cheia;
   g_e[g_en].posto = -1;
   g_en++;
  }

//+------------------------------------------------------------------+
//| Desenha os tracos de uma marcacao visivel.                       |
//+------------------------------------------------------------------+
void Tracos(const int i)
  {
   color c = CorLinha(i);
   string dica = Dica(i);
   datetime fim = g_ult + g_per;
   int mb = BarrasMargem();
   bool sozinha = (g_m[i].lider < 0);
   for(int k = g_m[i].ini; k < g_m[i].fim; k++)
     {
      if(g_t[k].nivel > g_modo)
         continue;
      string nome = PFX + "M_" + g_m[i].id + "_" + IntegerToString(k - g_m[i].ini);
      string tipo = g_t[k].tipo;
      if(tipo == "level")
        {
         if(sozinha)
            TracaLinha(nome, g_t[k].t1, g_t[k].p1, fim, g_t[k].p1, c, g_t[k].estilo, dica);
        }
      else
         if(tipo == "zone")
           {
            if(!sozinha)
               continue;
            datetime ate = fim;
            if(g_t[k].t2 > 0)
               ate = g_t[k].t2;
            if(g_t[k].extra == 0)
               TracaFaixa(nome, g_t[k].t1, g_t[k].p1, ate, g_t[k].p2, g_velho || g_m[i].estado >= 2 ? g_clara[COR_NEUTRA] : g_clara[g_m[i].cor], true, dica);
            else
               TracaFaixa(nome, g_t[k].t1, g_t[k].p1, ate, g_t[k].p2, Clareia(c, 0.6), false, dica);
            double borda = StringToDouble(g_t[k].texto);
            if(borda > 0.0)                      // o estado aparece na borda: cheia ou tracejada
               TracaLinha(nome + "b", g_t[k].t1, borda, ate, borda, c, g_t[k].estilo, dica);
           }
         else
            if(tipo == "segment")
               TracaLinha(nome, g_t[k].t1, g_t[k].p1, g_t[k].t2, g_t[k].p2, c, g_t[k].estilo, dica);
            else
               if(tipo == "arrow")
                 {
                  bool acima = (g_t[k].extra > 0);
                  int xs = Xt(g_t[k].t1);
                  if(xs < g_x0 - Px(6) || xs > g_dir)
                     continue;
                  int y = PontaDaSeta(xs, Yp(g_t[k].p1), acima);
                  if(!SemTexto(xs - Px(6), acima ? y - Px(13) : y, xs + Px(6), acima ? y : y + Px(13)) ||
                     !SetaLivre(xs, acima ? y - Px(13) : y, acima ? y : y + Px(13)))
                    {
                     g_m[i].semlugar = true;     // ja ha uma seta mais importante aqui: esta fica so no painel
                     continue;
                    }
                  TracaSeta(nome, g_t[k].t1, Py(y), Simbolo(g_m[i].dir, g_m[i].estado), acima, c, dica);
                  Ocupa(xs - Px(6), acima ? y - Px(13) : y, xs + Px(6), acima ? y : y + Px(13));
                 }
               else
                  if(tipo == "margin")
                    {
                     TracaLinha(nome, g_ult + g_per, g_t[k].p1, g_ult + (1 + mb) * g_per, g_t[k].p1, c, g_t[k].estilo, dica);
                     if(g_t[k].texto != "")
                        PedeEtiqueta(i, nome + "t", g_t[k].texto + " " + Preco(g_t[k].p1), g_m[i].prio - 12, g_t[k].p1, 0, false);
                    }
                  else
                     if(tipo == "margin_zone")
                       {
                        TracaFaixa(nome, g_ult + g_per, g_t[k].p1, g_ult + (1 + mb) * g_per, g_t[k].p2, g_clara[g_m[i].cor], true, dica);
                        TracaLinha(nome + "a", g_ult + g_per, g_t[k].p1, g_ult + (1 + mb) * g_per, g_t[k].p1, c, g_t[k].estilo, dica);
                        TracaLinha(nome + "b", g_ult + g_per, g_t[k].p2, g_ult + (1 + mb) * g_per, g_t[k].p2, c, g_t[k].estilo, dica);
                       }
                     else
                        if(tipo == "vertical")   // so um risco curto no pe: nao corta candles nem textos
                           TracaLinha(nome, g_t[k].t1, Py(g_ybot - Px(PE)), g_t[k].t1, Py(g_ybot), c, 0, dica);
     }
  }

//+------------------------------------------------------------------+
//| Etiqueta sem lugar: o codigo dela entra na etiqueta vizinha mais |
//| proxima ("R 3.666,39 . OB"). Nada e escrito por cima de nada.    |
//+------------------------------------------------------------------+
void Carona(const int a, const int x, const int lugar, const int h)
  {
   string cod = g_e[a].texto;
   int esp = StringFind(cod, " ");
   if(esp > 0)
      cod = StringSubstr(cod, 0, esp);
   string junto = " " + ShortToString(0x00B7) + " " + cod;
   int perto = -1;
   int menor = 1000000;
   for(int b = 0; b < g_en; b++)
     {
      if(b == a || g_e[b].posto < 0 || g_e[b].marca == g_e[a].marca)
         continue;
      int d = Dist(g_e[b].posto, g_e[a].y);
      if(d > 2 * h)
         continue;
      if(g_e[b].cor != g_e[a].cor)
         d += h;                                 // de preferencia uma etiqueta da mesma cor
      string novo = g_e[b].texto + junto;
      bool ja = (StringFind(g_e[b].texto, junto) >= 0 || StringFind(g_e[b].texto, cod + " ") == 0);
      int x1 = x + (g_e[b].seta != 0 ? lugar : 0) + g_e[b].w;
      int x2 = x + (g_e[b].seta != 0 ? lugar : 0) + LarguraTexto(novo, 8, false);
      if(!ja && (x2 > g_dir - Px(2) || StringLen(novo) > MAX_TEXTO ||
                 !SemTexto(x1 + 1, g_e[b].posto - h / 2, x2, g_e[b].posto + (h + 1) / 2)))
         continue;                               // nao cabe nesta
      if(d < menor)
        {
         menor = d;
         perto = b;
        }
     }
   if(perto < 0)
      return;
   int i = g_e[perto].marca;
   g_m[g_e[a].marca].carona = i;
   if(StringFind(g_e[perto].texto, junto) >= 0 || StringFind(g_e[perto].texto, cod + " ") == 0)
      return;                                    // o codigo ja esta escrito ali
   g_e[perto].texto = g_e[perto].texto + junto;
   g_e[perto].w = LarguraTexto(g_e[perto].texto, 8, false);
   Ocupa(x, g_e[perto].posto - h / 2, x + (g_e[perto].seta != 0 ? lugar : 0) + g_e[perto].w, g_e[perto].posto + (h + 1) / 2);
  }

//+------------------------------------------------------------------+
//| Na margem, a ordem das etiquetas e a dos precos: as alturas ja   |
//| escolhidas sao repartidas de cima para baixo. Repartir em ordem  |
//| nunca aumenta o maior deslocamento, entao toda etiqueta continua |
//| perto do nivel dela. Se um texto largo nao couber na altura que  |
//| lhe toca, a menos importante das trocadas deixa a margem e entra |
//| na etiqueta vizinha. n = lugares ocupados antes das etiquetas.   |
//+------------------------------------------------------------------+
void OrdenaMargem(const int n, const int x, const int lugar, const int h)
  {
   int quem[];
   int altura[];
   for(int volta = 0; volta <= g_en; volta++)
     {
      int k = 0;
      for(int a = 0; a < g_en; a++)
        {
         if(g_e[a].posto < 0)
            continue;
         ArrayResize(quem, k + 1, 32);
         ArrayResize(altura, k + 1, 32);
         int b = k - 1;                          // quem: do preco mais alto para o mais baixo
         while(b >= 0 && (g_e[quem[b]].nivel < g_e[a].nivel || (g_e[quem[b]].nivel == g_e[a].nivel && g_e[quem[b]].posto > g_e[a].posto)))
           {
            quem[b + 1] = quem[b];
            b--;
           }
         quem[b + 1] = a;
         b = k - 1;                              // altura: as alturas escolhidas, de cima para baixo
         while(b >= 0 && altura[b] > g_e[a].posto)
           {
            altura[b + 1] = altura[b];
            b--;
           }
         altura[b + 1] = g_e[a].posto;
         k++;
        }
      bool cabem = true;
      int cede = -1;
      for(int c = 0; c < k; c++)
        {
         int e = quem[c];
         if(!Livre(n, x, altura[c] - h / 2, x + (g_e[e].seta != 0 ? lugar : 0) + g_e[e].w, altura[c] + (h + 1) / 2))
            cabem = false;                       // um texto largo nao pode ir para cima dos botoes
         if(altura[c] != g_e[e].posto && (cede < 0 || g_e[e].prio < g_e[cede].prio))
            cede = e;
        }
      if(cabem)
        {
         for(int c = 0; c < k; c++)
            g_e[quem[c]].posto = altura[c];
         return;
        }
      if(cede < 0)
         return;
      g_e[cede].posto = -1;
      g_on = n;
      for(int c = 0; c < k; c++)
        {
         int e = quem[c];
         if(e != cede)
            Ocupa(x, g_e[e].posto - h / 2, x + (g_e[e].seta != 0 ? lugar : 0) + g_e[e].w, g_e[e].posto + (h + 1) / 2);
        }
      Carona(cede, x, lugar, h);
      int saiu = g_e[cede].marca;                // quem estava de carona nela vai junto para a vizinha
      for(int i = 0; i < g_mn; i++)
         if(g_m[i].carona == saiu && i != saiu && g_m[saiu].carona != i)
            g_m[i].carona = g_m[saiu].carona;
     }
  }

//+------------------------------------------------------------------+
//| Etiquetas da margem direita, na altura do proprio nivel. As mais |
//| importantes escolhem primeiro; com o lugar ocupado, a etiqueta   |
//| sobe ou desce um pouco (no maximo 1,6 linha). Sem lugar perto, o |
//| codigo se junta a etiqueta vizinha.                              |
//+------------------------------------------------------------------+
void Margem()
  {
   int h = AlturaTexto(8);
   int x = Xt(g_ult + BarrasEtiqueta() * g_per);
   for(int a = 1; a < g_en; a++)                 // ordena por prioridade (sao poucas)
     {
      Etiqueta e = g_e[a];
      int b = a - 1;
      while(b >= 0 && g_e[b].prio < e.prio)
        {
         g_e[b + 1] = g_e[b];
         b--;
        }
      g_e[b + 1] = e;
     }
   if(ChartGetInteger(0, CHART_SHOW_BID_LINE, 0) != 0)       // as linhas de preco do MetaTrader nao riscam os textos
     {
      int yb = Yp(SymbolInfoDouble(_Symbol, SYMBOL_BID));
      Ocupa(x, yb - 1, g_W, yb + 2);
     }
   if(ChartGetInteger(0, CHART_SHOW_ASK_LINE, 0) != 0)
     {
      int ya = Yp(SymbolInfoDouble(_Symbol, SYMBOL_ASK));
      Ocupa(x, ya - 1, g_W, ya + 2);
     }
   int limite = (int)MathRound(1.6 * h);
   // objetos de preco so param em cima de uma barra: a seta fica numa barra e o texto na primeira com folga depois dela
   int xs = Xt(Tx(x + Px(7)));
   int lugar = xs - x + Px(9);
   lugar = ((lugar + g_passo - 1) / g_passo) * g_passo;
   int antes = g_on;
   for(int a = 0; a < g_en; a++)
     {
      int y = g_e[a].y;
      int seta = 0;
      if(g_e[a].seta != 0)
         seta = lugar;                           // lugar da seta antes do texto
      if(y < 0 || y > g_H || x + seta + g_e[a].w > g_dir - Px(2))
         continue;                               // fora da tela ou sem margem
      int melhor = -1;
      int dist = limite + 1;
      for(int d = 0; d <= limite; d++)
        {
         for(int s = -1; s <= 1; s += 2)
           {
            int cy = y + s * d;
            if(d < dist && cy - h / 2 >= 0 && cy + h / 2 <= g_H &&
               SemTexto(x, cy - h / 2, x + seta + g_e[a].w, cy + (h + 1) / 2))
              {
               melhor = cy;
               dist = d;
              }
           }
         if(melhor >= 0)
            break;
        }
      g_e[a].posto = -1;
      if(melhor < 0)
        {
         Carona(a, x, lugar, h);
         continue;
        }
      g_e[a].posto = melhor;
      Ocupa(x, melhor - h / 2, x + seta + g_e[a].w, melhor + (h + 1) / 2);
     }
   OrdenaMargem(antes, x, lugar, h);
   g_on = antes;
   for(int a = 0; a < g_en; a++)                 // agora sim desenha, cada etiqueta na altura final
     {
      int melhor = g_e[a].posto;
      if(melhor < 0)
         continue;
      int i = g_e[a].marca;
      int seta = (g_e[a].seta != 0 ? lugar : 0);
      Ocupa(x, melhor - h / 2, x + seta + g_e[a].w, melhor + (h + 1) / 2);
      if(seta > 0)
        {
         bool cheia = g_e[a].cheia;
         int cod = Simbolo(g_e[a].seta, cheia ? 1 : 0);
         if(g_m[i].estado >= 2 || g_velho)
            cod = 159;
         TracaSeta(g_e[a].nome + "s", Tx(xs), Py(melhor + Px(5)), cod, true, CorLinha(i), Dica(i));
        }
      TracaTexto(g_e[a].nome, Tx(x + seta), Py(melhor), g_e[a].texto, g_e[a].cor, ANCHOR_LEFT, Dica(i));
      if(g_m[i].bx2 <= g_m[i].bx1)
        {
         g_m[i].bx1 = x;
         g_m[i].by1 = melhor - h / 2;
         g_m[i].bx2 = x + seta + g_e[a].w;
         g_m[i].by2 = melhor + (h + 1) / 2;
        }
     }
  }

//+------------------------------------------------------------------+
//| Texto junto de um candle: cabe nesta caixa? E escreve nela.      |
//| lado: 0 em cima ou embaixo; -1 a esquerda e 1 a direita da seta  |
//| (ai o candle marcado, que fica entre os dois, nao conta).        |
//+------------------------------------------------------------------+
bool CabeJunto(const int x1, const int y1, const int w, const int h, const bool linhas, const int lado)
  {
   if(x1 < 2 || x1 + w > g_dir - 2 || y1 < 0 || y1 + h > g_H)
      return(false);
   int a = (lado > 0 ? x1 + g_passo : x1);
   int b = (lado < 0 ? x1 + w - g_passo : x1 + w);
   if(!SemTexto(x1, y1, x1 + w, y1 + h) || !SemCandle(a, y1, b, y1 + h))
      return(false);
   return(!linhas || SemLinha(x1, y1, x1 + w, y1 + h));
  }

//+------------------------------------------------------------------+
void PoeJunto(const int i, const string texto, const datetime t, const int ancora, const int x1, const int y1, const int w, const int h)
  {
   TracaTexto(PFX + "M_" + g_m[i].id + "_e", t, Py(y1), texto, CorTexto(i), ancora, Dica(i));
   Ocupa(x1, y1, x1 + w, y1 + h);
   g_m[i].bx1 = x1;
   g_m[i].by1 = y1;
   g_m[i].bx2 = x1 + w;
   g_m[i].by2 = y1 + h;
  }

//+------------------------------------------------------------------+
//| Etiqueta curta junto de um candle (BOS, CHOCH, TRAP): procura um |
//| lugar sem candle e sem outro texto, afastando-se do preco. Sem   |
//| espaco (topo na borda da tela), vai para o lado da seta.         |
//+------------------------------------------------------------------+
void JuntoDoCandle(const int i)
  {
   int xt = Xt(g_m[i].et);
   if(xt < g_x0 || xt > g_dir || g_m[i].antiga)
      return;
   string texto = g_m[i].etiqueta + g_m[i].junto;
   if(g_m[i].seta && g_m[i].dir != 0)
      texto = texto + " " + ShortToString(g_m[i].dir > 0 ? 0x25B2 : 0x25BC);
   int w = LarguraTexto(texto, 8, false);
   int h = AlturaTexto(8);
   bool temseta = false;
   for(int k = g_m[i].ini; k < g_m[i].fim; k++)
      temseta = temseta || g_t[k].tipo == "arrow";
   int folga = temseta ? Px(17) : Px(2);
   int y0 = Yp(g_m[i].ep);
   for(int volta = 0; volta < 2; volta++)
   for(int passo = 0; passo <= (volta == 0 ? 7 : 14); passo++)
     {
      int y1 = 0;
      if(g_m[i].lado > 0)
         y1 = y0 - folga - h - passo * Px(4);
      else
         y1 = y0 + folga + passo * Px(4);
      if(y1 < 0 || y1 + h > g_H)
         break;
      for(int v = 0; v < 3; v++)
        {
         int x1 = xt - w / 2;
         if(v == 1)
            x1 = xt - w;
         if(v == 2)
            x1 = xt;
         datetime t = Tx(x1);                    // o texto comeca na barra mais proxima de x1
         x1 = Xt(t);
         if(!CabeJunto(x1, y1, w, h, volta == 0, 0))
            continue;
         PoeJunto(i, texto, t, ANCHOR_LEFT_UPPER, x1, y1, w, h);
         return;
        }
     }
   if(!temseta)
      return;
   int ys = PontaDaSeta(xt, y0, g_m[i].lado > 0) + (g_m[i].lado > 0 ? -Px(6) : Px(6)) - h / 2;
   ys = Maior(0, Menor(ys, g_H - h));
   int pulo = ((Px(8) + g_passo - 1) / g_passo) * g_passo;       // ate a primeira barra fora da seta
   for(int volta = 0; volta < 2; volta++)
     {
      if(CabeJunto(xt - pulo - w, ys, w, h, volta == 0, -1))
        {
         PoeJunto(i, texto, Tx(xt - pulo), ANCHOR_RIGHT_UPPER, xt - pulo - w, ys, w, h);
         return;
        }
      if(CabeJunto(xt + pulo, ys, w, h, volta == 0, 1))
        {
         PoeJunto(i, texto, Tx(xt + pulo), ANCHOR_LEFT_UPPER, xt + pulo, ys, w, h);
         return;
        }
     }
  }

//+------------------------------------------------------------------+
//| Etiqueta embaixo do grafico (eventos e noticias).                |
//+------------------------------------------------------------------+
void Embaixo(const int i)
  {
   int xt = Xt(g_m[i].et);
   int w = LarguraTexto(g_m[i].etiqueta, 7, false);
   int h = AlturaTexto(7);
   int y1 = g_ybot - h - Px(2);
   if(xt < 0 || xt > g_dir)
      return;
   for(int v = 0; v < 2; v++)
     {
      int x1 = (v == 0 ? xt + Px(3) : xt - Px(3) - w);
      if(x1 < 0 || x1 + w > g_dir || !SemTexto(x1, y1, x1 + w, y1 + h) || !SemCandle(x1, y1, x1 + w, y1 + h))
         continue;
      string nome = PFX + "M_" + g_m[i].id + "_e";
      if(v == 0)
         TracaTexto(nome, g_m[i].et, Py(y1), " " + g_m[i].etiqueta, CorTexto(i), ANCHOR_LEFT_UPPER, Dica(i));
      else
         TracaTexto(nome, g_m[i].et, Py(y1), g_m[i].etiqueta + " ", CorTexto(i), ANCHOR_RIGHT_UPPER, Dica(i));
      ObjectSetInteger(0, nome, OBJPROP_FONTSIZE, 7);
      Ocupa(Menor(x1, xt), y1, Maior(x1 + w, xt + 1), y1 + h);
      g_m[i].bx1 = x1;
      g_m[i].by1 = y1;
      g_m[i].bx2 = x1 + w;
      g_m[i].by2 = y1 + h;
      return;
     }
   Ocupa(xt - 1, g_ybot - Px(PE), xt + 1, g_ybot);
  }

//+------------------------------------------------------------------+
//| Medias: aparecem conforme o modo (200 no Limpo, 50 na Analise,   |
//| 20 no Completo), em ardosia, atras da atencao dos candles.       |
//+------------------------------------------------------------------+
bool MediaLigada(const int k)
  {
   return(!g_oculto && !g_desl[CAT_MEDIA] && g_modo >= k + 1);
  }

//+------------------------------------------------------------------+
void Medias()
  {
   for(int k = 0; k < 3; k++)
     {
      if(MediaLigada(k))
         PlotIndexSetInteger(k, PLOT_DRAW_TYPE, DRAW_LINE);
      else
         PlotIndexSetInteger(k, PLOT_DRAW_TYPE, DRAW_NONE);
     }
  }

//+------------------------------------------------------------------+
//| Painel lateral                                                   |
//+------------------------------------------------------------------+
void Quadro(const string nome, const int x, const int y, const int w, const int h, const color fundo, const color borda)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_RECTANGLE_LABEL, 0, 0, 0.0);
      ObjectSetInteger(0, nome, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nome, OBJPROP_BORDER_TYPE, BORDER_FLAT);
      ObjectSetInteger(0, nome, OBJPROP_BACK, false);
      ObjectSetInteger(0, nome, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nome, OBJPROP_HIDDEN, true);
      ObjectSetString(0, nome, OBJPROP_TOOLTIP, "\n");
     }
   ObjectSetInteger(0, nome, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nome, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, nome, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, nome, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, nome, OBJPROP_BGCOLOR, fundo);
   ObjectSetInteger(0, nome, OBJPROP_COLOR, borda);
  }

//+------------------------------------------------------------------+
void Letra(const string nome, const int x, const int y, const string texto, const color c, const int tam, const bool forte)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_LABEL, 0, 0, 0.0);
      ObjectSetInteger(0, nome, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nome, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
      ObjectSetInteger(0, nome, OBJPROP_BACK, false);
      ObjectSetInteger(0, nome, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nome, OBJPROP_HIDDEN, true);
      ObjectSetString(0, nome, OBJPROP_TOOLTIP, "\n");
     }
   ObjectSetInteger(0, nome, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nome, OBJPROP_YDISTANCE, y);
   if(forte)
      ObjectSetString(0, nome, OBJPROP_FONT, FONTE_F);
   else
      ObjectSetString(0, nome, OBJPROP_FONT, FONTE);
   ObjectSetInteger(0, nome, OBJPROP_FONTSIZE, tam);
   ObjectSetInteger(0, nome, OBJPROP_COLOR, c);
   ObjectSetString(0, nome, OBJPROP_TEXT, StringSubstr(texto, 0, MAX_TEXTO));
  }

//+------------------------------------------------------------------+
//| Imagem da marca. O Gold TFM leva o arquivo para MQL5\Images.     |
//+------------------------------------------------------------------+
void Imagem(const string nome, const int x, const int y, const string arquivo)
  {
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_BITMAP_LABEL, 0, 0, 0.0);
      ObjectSetInteger(0, nome, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nome, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
      ObjectSetInteger(0, nome, OBJPROP_BACK, false);
      ObjectSetInteger(0, nome, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nome, OBJPROP_HIDDEN, true);
      ObjectSetString(0, nome, OBJPROP_TOOLTIP, "\n");
      ObjectSetString(0, nome, OBJPROP_BMPFILE, 0, arquivo);
     }
   ObjectSetInteger(0, nome, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, nome, OBJPROP_YDISTANCE, y);
  }

//+------------------------------------------------------------------+
string PQuadro(const int x, const int y, const int w, const int h, const color fundo, const color borda)
  {
   string nome = PFX + "PQ" + IntegerToString(g_pq);
   g_pq++;
   g_ordem = g_ordem * 31 + (uint)(g_pl + 1);
   Quadro(nome, x, y, w, h, fundo, borda);
   return(nome);
  }

//+------------------------------------------------------------------+
string PLetra(const int x, const int y, const string texto, const color c, const int tam, const bool forte)
  {
   string nome = PFX + "PL" + IntegerToString(g_pl);
   g_pl++;
   Letra(nome, x, y, texto, c, tam, forte);
   return(nome);
  }

//+------------------------------------------------------------------+
void NovoBotao(const int x1, const int y1, const int x2, const int y2, const int acao, const int arg)
  {
   ArrayResize(g_b, g_bn + 1, 64);
   g_b[g_bn].x1 = x1;
   g_b[g_bn].y1 = y1;
   g_b[g_bn].x2 = x2;
   g_b[g_bn].y2 = y2;
   g_b[g_bn].acao = acao;
   g_b[g_bn].arg = arg;
   g_bn++;
  }

//+------------------------------------------------------------------+
//| Um botao plano. -> posicao do proximo                            |
//+------------------------------------------------------------------+
int BotaoPlano(const int x, const int y, const string texto, const bool ligado, const int acao, const int arg, const int folga)
  {
   int w = LarguraTexto(texto, 8, false) + 2 * folga;
   int h = AlturaTexto(8) + Px(4);
   if(ligado)
     {
      PQuadro(x, y, w, h, COR_ATIVO, COR_ATIVO);
      PLetra(x + folga, y + Px(1), texto, COR_FUNDO, 8, false);
     }
   else
     {
      PQuadro(x, y, w, h, COR_BOTAO, COR_BORDA);
      PLetra(x + folga, y + Px(1), texto, COR_TINTA, 8, false);
     }
   NovoBotao(x, y, x + w, y + h, acao, arg);
   return(x + w + Px(3));
  }

//+------------------------------------------------------------------+
color CorTom(const string tom)
  {
   if(tom == "ok")
      return(COR_OK);
   if(tom == "aviso")
      return(COR_AVISO);
   if(tom == "falha")
      return(COR_FALHA);
   if(tom == "neutro")
      return(g_letra[COR_NEUTRA]);
   if(tom == "compra" || tom == "venda")
      return(g_letra[CorDe(tom)]);
   return(COR_TINTA);
  }

//+------------------------------------------------------------------+
//| Uma linha "rotulo  valor" do painel, com quebra. -> proximo y    |
//+------------------------------------------------------------------+
int LinhaPainel(const int x, const int y, const int w, const string rotulo, const string valor, const color c,
                const string marca, const int vivo)
  {
   int h = AlturaTexto(8);
   int col = Px(78);
   bool abre = (marca != "" && AchaMarca(marca) >= 0);       // linha ligada a uma marcacao do grafico
   string v[];
   int n = Quebra(valor, abre ? w - col - Px(8) : w - col, 8, false, 2, v);
   if(y + Maior(1, n) * h > g_pfim)
      return(-1);                                // acabou o espaco
   PLetra(x, y, rotulo, COR_ROTULO, 8, false);
   for(int i = 0; i < n; i++)
     {
      string nome = PLetra(x + col, y + i * h, v[i], c, 8, false);
      if(vivo >= 0 && i == 0)
         g_vivo[vivo] = nome;
     }
   int fim = y + Maior(1, n) * h + Px(1);
   if(abre)
     {
      PLetra(x + w - Px(2), y, ShortToString(0x203A), COR_ROTULO, 8, true);        // clique: abre os detalhes
      NovoBotao(x, y, x + w + Px(10), fim, 5, AchaMarca(marca));
     }
   return(fim);
  }

//+------------------------------------------------------------------+
string TextoPreco(const int qual)
  {
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(bid <= 0.0)
      return("sem dados");
   if(qual == 0)
      return(Preco(bid));
   if(qual == 1)
      return(Preco(bid) + " / " + Preco(ask));
   return(Preco(ask - bid));
  }

//+------------------------------------------------------------------+
//| Preco, Bid/Ask e spread do proprio terminal, a cada tick.        |
//+------------------------------------------------------------------+
void Precos()
  {
   if(g_painel == 0 || g_det != "")
      return;
   for(int k = 0; k < 3; k++)
      if(g_vivo[k] != "" && ObjectFind(0, g_vivo[k]) >= 0)
         ObjectSetString(0, g_vivo[k], OBJPROP_TEXT, TextoPreco(k));
  }

//+------------------------------------------------------------------+
//| Situacao em uma linha: vem do painel e das verificacoes daqui.   |
//| Nunca verde so porque o programa esta aberto.                    |
//+------------------------------------------------------------------+
void Situacao(string &texto, color &c)
  {
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
     {
      texto = "MetaTrader 5 sem conex" + ShortToString(0x00E3) + "o";
      c = COR_FALHA;
      return;
     }
   if(g_tf == "")
     {
      texto = "Sem leitura neste per" + ShortToString(0x00ED) + "odo: use M1, M5, M15, H1 ou H4";
      c = COR_AVISO;
      return;
     }
   if(!g_tem)
     {
      texto = "Abra o painel Gold TFM";
      c = COR_AVISO;
      return;
     }
   if(g_simbolo != _Symbol)
     {
      texto = "O painel analisa " + g_simbolo;
      c = COR_AVISO;
      return;
     }
   if(g_velho)
     {
      texto = "Painel Gold TFM parado h" + ShortToString(0x00E1) + " " + Tempo((long)TimeGMT() - g_utc);
      c = COR_FALHA;
      return;
     }
   texto = g_txt;
   c = CorTom(g_cod);
  }

//+------------------------------------------------------------------+
//| Barra de botoes: os tres modos, ocultar tudo e o painel. Com     |
//| tudo oculto sobra um botao so. -> fim da barra                   |
//+------------------------------------------------------------------+
int Barra(const int esq, const int y, const bool estreita)
  {
   int x = esq;
   int f = Px(estreita ? 5 : 6);
   if(g_oculto)
     {
      x = BotaoPlano(x, y, "Mostrar IA", false, 2, 0, f);
      if(Tocando())                              // tudo oculto, mas falando agora: da para calar com um clique
         x = BotaoPlano(x, y, "Silenciar", false, 9, 0, f);
      return(x);
     }
   x = BotaoPlano(x, y, estreita ? "L" : "Limpo", g_modo == 1, 1, 1, f);
   x = BotaoPlano(x, y, estreita ? "A" : "An" + ShortToString(0x00E1) + "lise", g_modo == 2, 1, 2, f);
   x = BotaoPlano(x, y, estreita ? "C" : "Completo", g_modo == 3, 1, 3, f);
   x = BotaoPlano(x, y, estreita ? "O" : "Ocultar", false, 2, 0, f);
   if(g_painel == 0 && g_av_tem)
      x = BotaoPlano(x, y, g_mudo ? "Mudo" : "Som", g_mudo, 9, 0, f);
   if(!g_curto && !g_volta)
      x = BotaoPlano(x, y, g_painel > 0 ? ">>" : "<<", false, 3, 0, Px(4));
   return(x);
  }

//+------------------------------------------------------------------+
int LarguraBarra(const bool estreita)
  {
   int f = Px(estreita ? 5 : 6);
   if(g_oculto)
      return(LarguraTexto("Mostrar IA", 8, false) + 2 * f + (Tocando() ? LarguraTexto("Silenciar", 8, false) + 2 * f + Px(3) : 0));
   int w = 0;
   if(estreita)
      w = LarguraTexto("L", 8, false) + LarguraTexto("A", 8, false) + LarguraTexto("C", 8, false) + LarguraTexto("O", 8, false);
   else
      w = LarguraTexto("Limpo", 8, false) + LarguraTexto("An" + ShortToString(0x00E1) + "lise", 8, false) +
          LarguraTexto("Completo", 8, false) + LarguraTexto("Ocultar", 8, false);
   w += 8 * f + 3 * Px(3);
   if(g_painel == 0 && g_av_tem)
      w += LarguraTexto(g_mudo ? "Mudo" : "Som", 8, false) + 2 * f + Px(3);
   if(!g_curto && !g_volta)
      w += LarguraTexto(">>", 8, false) + 2 * Px(4) + Px(3);
   return(w);
  }

//+------------------------------------------------------------------+
//| Largura do painel lateral agora (0 = recolhido). Ele fica aberto |
//| so na margem livre; em grafico estreito ou rolado para o passado |
//| recolhe sozinho. Os detalhes pedidos com um clique abrem sempre. |
//+------------------------------------------------------------------+
int LarguraPainel()
  {
   if(g_det != "")
      return(Menor(Px(InpLargura), g_W * 6 / 10));
   if(g_oculto || !g_aberto || g_curto || g_volta || g_embaixo)
      return(0);
   return(Px(InpLargura));
  }

//+------------------------------------------------------------------+
//| Altura da barra com o painel recolhido: em cima, ou embaixo, se  |
//| houver candles em cima. Sem lugar livre, ela nao aparece.        |
//+------------------------------------------------------------------+
int LugarBarra()
  {
   int w = LarguraBarra(g_curto) + Px(8);
   int h = AlturaTexto(8) + Px(4);
   if(SemCandle(g_W - w, Px(TOPO), g_W, Px(TOPO) + h))
      return(Px(TOPO));
   if(SemCandle(g_W - w, g_H - h - Px(6), g_W, g_H))
      return(g_H - h - Px(6));
   return(-1);
  }

//+------------------------------------------------------------------+
void Sobras(const string pool, const int usados)
  {
   for(int k = usados; ObjectFind(0, PFX + pool + IntegerToString(k)) >= 0; k++)
      ObjectDelete(0, PFX + pool + IntegerToString(k));
  }

//+------------------------------------------------------------------+
//| Titulos dos campos da explicacao (na ordem de visual.INFO_KEYS). |
//+------------------------------------------------------------------+
string Campo(const int k)
  {
   switch(k)
     {
      case 1:
         return("Significado");
      case 2:
         return("Por que a IA marcou");
      case 3:
         return("Crit" + ShortToString(0x00E9) + "rios");
      case 4:
         return("Interpreta" + ShortToString(0x00E7) + ShortToString(0x00E3) + "o");
      case 5:
         return("Confirma se");
      case 6:
         return("Invalida se");
      case 7:
         return("Confian" + ShortToString(0x00E7) + "a");
      default:
         break;
     }
   return("");
  }

//+------------------------------------------------------------------+
//| Detalhes de uma marcacao dentro do painel lateral.               |
//+------------------------------------------------------------------+
void Detalhes(const int i, const int x, int y, const int w)
  {
   int h = AlturaTexto(8);
   int b = BotaoPlano(x, y, "< Voltar", false, 4, 0, Px(6));
   PLetra(b + Px(4), y + Px(1), EstadoNome(g_m[i].estado), CorTexto(i), 8, true);
   y += h + Px(10);
   string v[];
   int n = Quebra(g_m[i].info[0], w, 9, true, 2, v);
   for(int k = 0; k < n; k++)
     {
      PLetra(x, y, v[k], CorTexto(i), 9, true);
      y += AlturaTexto(9);
     }
   y += Px(4);
   for(int c = 1; c < N_INFO; c++)
     {
      if(g_m[i].info[c] == "")
         continue;
      if(y + 2 * h > g_H - Px(4))
         return;
      PLetra(x, y, Campo(c), COR_ROTULO, 8, true);
      y += h;
      int cabem = (g_H - Px(4) - y) / h;
      n = Quebra(g_m[i].info[c], w, 8, false, Maior(1, Menor(7, cabem)), v);
      for(int k = 0; k < n; k++)
        {
         PLetra(x, y, v[k], COR_TINTA, 8, false);
         y += h;
        }
      y += Px(4);
     }
   for(int k = 0; k < g_mn && y + h < g_H; k++)
      if(g_m[k].lider == i)
        {
         PLetra(x, y, "Junto: " + g_m[k].resumo, CorTexto(k), 8, false);
         y += h;
        }
  }

//+------------------------------------------------------------------+
//| Categorias (liga e desliga: so a tela muda) e como ler os        |
//| estados, no lugar das secoes do painel.                          |
//+------------------------------------------------------------------+
void Categorias(const int x, int y, const int w)
  {
   int h = AlturaTexto(8);
   int b = BotaoPlano(x, y, "< Voltar", false, 8, 0, Px(6));
   PLetra(b + Px(4), y + Px(1), "Categorias", COR_TINTA, 8, true);
   y += h + Px(11);
   for(int k = 0; k < N_CAT && y + h < g_H; k++)
     {
      bool liga = !g_desl[k];                    // quadrado cheio = ligada; vazio = desligada
      PQuadro(x, y + Px(3), Px(9), Px(9), liga ? COR_ATIVO : COR_FUNDO, COR_ATIVO);
      PLetra(x + Px(15), y, g_cat_longo[k], liga ? COR_TINTA : COR_ROTULO, 8, false);
      if(g_cat_modo[k] > 1)
        {
         string m = (g_cat_modo[k] == 2 ? "modo An" + ShortToString(0x00E1) + "lise" : "modo Completo");
         PLetra(x + w - LarguraTexto(m, 7, false), y + Px(1), m, COR_ROTULO, 7, false);
        }
      NovoBotao(x - Px(4), y - Px(1), x + w + Px(4), y + h + Px(3), 7, k);
      y += h + Px(6);
     }
   string v[];
   int n = Quebra("Desligar esconde s" + ShortToString(0x00F3) + " o desenho: a IA continua analisando.", w, 8, false, 3, v);
   for(int k = 0; k < n && y + h < g_H; k++)
     {
      PLetra(x, y, v[k], COR_ROTULO, 8, false);
      y += h;
     }
   y += Px(10);
   string leg[6];
   leg[0] = "Como ler";
   leg[1] = "Linha tracejada, seta vazada e ?: poss" + ShortToString(0x00ED) + "vel";
   leg[2] = "Linha cont" + ShortToString(0x00ED) + "nua e seta cheia: confirmada";
   leg[3] = "X cinza: invalidada";
   leg[4] = "Ponto cinza: neutra, sem confirma" + ShortToString(0x00E7) + ShortToString(0x00E3) + "o";
   leg[5] = "Clique em uma marca" + ShortToString(0x00E7) + ShortToString(0x00E3) + "o: detalhes aqui";
   for(int k = 0; k < 6 && y + h < g_H; k++)
     {
      PLetra(x, y, leg[k], k == 0 ? COR_ROTULO : COR_TINTA, 8, k == 0);
      y += h + Px(2);
     }
  }

//+------------------------------------------------------------------+
//| Faixa da marca no alto do painel. O nome escrito fica embaixo da |
//| imagem oficial: sem o arquivo da imagem, e ele que aparece.      |
//+------------------------------------------------------------------+
void FaixaMarca(const int x, const int y, const int w, const int alt)
  {
   PQuadro(x, y, w, alt, COR_MARCA, COR_MARCA);
   PLetra(x + Px(10), y + (alt - AlturaTexto(9)) / 2, "GOLD TFM", COR_CLARO, 9, true);
   PLetra(x + w - LarguraTexto("CANCIAN", 8, true) - Px(10), y + (alt - AlturaTexto(8)) / 2, "CANCIAN", COR_OURO, 8, true);
   int k = 100;                                  // o MetaTrader nao redimensiona imagens: ha uma para cada escala de tela
   if(g_k >= 1.9)
      k = 200;
   else
      if(g_k >= 1.4)
         k = 150;
      else
         if(g_k >= 1.2)
            k = 125;
   Imagem(PFX + "PB0", x + 1, y + Maior(0, alt - (int)MathRound(26.0 * k / 100.0)) / 2,
          "\\Images\\GoldTFM\\marca_" + IntegerToString(k) + ".bmp");
  }

//+------------------------------------------------------------------+
//| Hora de um aviso no relogio do computador; de outro dia, a data. |
//+------------------------------------------------------------------+
string Hora(const long utc)
  {
   long fuso = (long)TimeLocal() - (long)TimeGMT();
   string dia = TimeToString((datetime)(utc + fuso), TIME_DATE);
   if(dia != TimeToString(TimeLocal(), TIME_DATE))
      return(StringSubstr(dia, 8, 2) + "/" + StringSubstr(dia, 5, 2));
   return(TimeToString((datetime)(utc + fuso), TIME_MINUTES));
  }

//+------------------------------------------------------------------+
//| Estado do assistente em uma linha. Verde so com analise recente. |
//+------------------------------------------------------------------+
void SituacaoAssistente(string &texto, color &c)
  {
   if(AvisosVelhos())
     {
      texto = "Sem contato com o assistente";
      c = COR_FALHA;
      return;
     }
   if(g_mudo && g_av_cod == "ativo")
     {
      texto = "Som desligado neste MetaTrader. A an" + ShortToString(0x00E1) + "lise continua.";
      c = COR_AVISO;
      return;
     }
   texto = g_av_txt;
   c = CorTom(g_av_tom);
  }

//+------------------------------------------------------------------+
//| Um texto com quebra, se couber. -> proximo y (-1 = nao coube)    |
//+------------------------------------------------------------------+
int Paragrafo(const int x, const int y, const int w, const string texto, const color c, const bool forte, const int maximo)
  {
   if(texto == "")
      return(y);
   int h = AlturaTexto(8);
   string v[];
   int n = Quebra(texto, w, 8, forte, maximo, v);
   if(y + n * h > g_pfim)
      return(-1);
   for(int k = 0; k < n; k++)
      PLetra(x, y + k * h, v[k], c, 8, forte);
   return(y + n * h);
  }

//+------------------------------------------------------------------+
//| Secao do assistente: estado, quem fala e os ultimos avisos. O    |
//| botao cala so este MetaTrader; a analise e as outras saidas      |
//| continuam. -> proximo y                                          |
//+------------------------------------------------------------------+
int Assistente(const int x, const int inicio, const int w)
  {
   int h = AlturaTexto(8);
   int y = inicio;
   int xi = x + Px(10);
   int wi = w - Px(20);
   bool velho = AvisosVelhos();
   PQuadro(x + 1, y, w - 1, h + Px(4), COR_BOTAO, COR_BOTAO);
   PLetra(xi, y + Px(2), "Assistente CANCIAN", velho ? COR_ROTULO : COR_TINTA, 8, true);
   PLetra(x + w - Px(18), y + Px(2), g_sec_fechada[SEC_IA] ? "+" : ShortToString(0x2013), COR_ROTULO, 8, true);
   NovoBotao(x, y, g_W, y + h + Px(4), 6, SEC_IA);
   string bt = (g_mudo ? "Ativar som" : "Silenciar");
   BotaoPlano(x + w - Px(24) - LarguraTexto(bt, 8, false) - Px(12), y, bt, g_mudo, 9, 0, Px(6));
   y += h + Px(7);
   if(g_sec_fechada[SEC_IA])
      return(y);
   string sit = "";
   color c = COR_TINTA;
   SituacaoAssistente(sit, c);
   int p = Paragrafo(xi + Px(14), y, wi - Px(14), sit, c, false, 2);
   if(p < 0)
      return(y);
   PLetra(xi, y, ShortToString(0x25CF), c, 8, false);      // bolinha + palavras: nunca so a cor
   y = p;
   if(!velho && g_av_quem != "")
     {
      p = LinhaPainel(xi, y, wi, "Quem fala", g_av_quem, COR_TINTA, "", -1);
      if(p > 0)
         y = p;
     }
   if(!g_av_mostra)
      return(y + Px(5));
   y += Px(3);
   int col = Px(36);
   int postos = 0;
   for(int k = g_an - 1; k >= 0 && postos < 3; k--)        // do mais novo para o mais antigo
     {
      bool aberto = (g_a[k].num == g_av_aberto || (g_av_aberto < 0 && postos == 0));
      color ct = COR_TINTA;
      if(velho)
         ct = COR_ROTULO;
      else
         if(g_a[k].tipo == "risco")
            ct = COR_FALHA;
      p = Paragrafo(xi + col, y, wi - col, g_a[k].titulo, ct, aberto, aberto ? 3 : 2);   // a direcao nunca fica cortada
      if(p < 0)
         break;
      int topo = y;
      PLetra(xi, y, Hora(g_a[k].utc), COR_ROTULO, 8, false);
      y = p;
      if(aberto)
        {
         string t[3];
         t[0] = g_a[k].detalhe;
         t[1] = "";
         t[2] = "";
         if(g_a[k].confirma != "")
            t[1] = (g_a[k].tipo == "confirmacao" ? "Confirmou: " : "Confirma: ") + g_a[k].confirma;
         if(g_a[k].invalida != "")
            t[2] = "Invalida: " + g_a[k].invalida;
         for(int q = 0; q < 3; q++)
           {
            p = Paragrafo(xi + col, y, wi - col, t[q], velho ? COR_ROTULO : COR_TINTA, false, 4);
            if(p > 0)
               y = p;
           }
        }
      NovoBotao(x, topo, g_W, y, 10, k);
      y += Px(3);
      postos++;
     }
   if(g_an == 0 && !velho)
     {
      p = Paragrafo(xi, y, wi, "Nenhum aviso relevante at" + ShortToString(0x00E9) + " agora.", COR_ROTULO, false, 2);
      if(p > 0)
         y = p;
     }
   return(y + Px(5));
  }

//+------------------------------------------------------------------+
//| Com o painel recolhido, um aviso novo aparece na margem livre,   |
//| por dois minutos ou ate um clique. -> posicao na lista ou -1     |
//+------------------------------------------------------------------+
int NotaVale()
  {
   if(g_painel > 0 || g_oculto || !g_av_mostra || g_an == 0 || AvisosVelhos())
      return(-1);
   long idade = (long)TimeGMT() - g_a[g_an - 1].utc;
   if(g_a[g_an - 1].num <= g_av_visto || idade > 120 || idade < -60)
      return(-1);
   return(g_an - 1);
  }

//+------------------------------------------------------------------+
//| Lugar do aviso curto: so em espaco livre, junto da barra. Se     |
//| houver candle ali, ele nao aparece (o aviso continua no painel). |
//+------------------------------------------------------------------+
void MedeNota()
  {
   g_nota = -1;
   int k = NotaVale();
   if(k < 0)
      return;
   string v[];
   int h = AlturaTexto(8);
   string sit = "";
   color c = COR_TINTA;
   Situacao(sit, c);
   int linha = (c == COR_OK ? 0 : h + Px(7));    // a linha de situacao, quando ha algo a avisar, fica entre a barra e o aviso
   for(int larg = 280; larg >= 130; larg -= 50)  // margem estreita: mais linhas, menos largura
     {
      g_nota_larg = Px(larg);
      int n = Quebra(Hora(g_a[k].utc) + "  " + g_a[k].titulo, g_nota_larg, 8, true, 4, v);
      g_nota_w = 0;
      for(int q = 0; q < n; q++)
         g_nota_w = Maior(g_nota_w, LarguraTexto(v[q], 8, true));
      g_nota_w += Px(16);
      g_nota_h = n * h + Px(6);
      int y = Px(TOPO) + (g_barra_y == Px(TOPO) ? h + Px(8) : Px(4)) + linha;
      if(g_barra_y > Px(TOPO))
         y = g_barra_y - linha - g_nota_h - Px(4);
      if(y >= 0 && y + g_nota_h <= g_H && SemCandle(g_W - g_nota_w - Px(6), y, g_W, y + g_nota_h))
        {
         g_nota = k;
         g_nota_y = y;
         return;
        }
     }
  }

//+------------------------------------------------------------------+
void Nota()
  {
   if(g_nota < 0 || g_nota >= g_an)
      return;
   string v[];
   int h = AlturaTexto(8);
   int x = g_W - g_nota_w - Px(6);
   int n = Quebra(Hora(g_a[g_nota].utc) + "  " + g_a[g_nota].titulo, g_nota_larg, 8, true, 4, v);
   PQuadro(x, g_nota_y, g_nota_w, g_nota_h, COR_FUNDO, COR_BORDA);
   PQuadro(x, g_nota_y, Px(3), g_nota_h, COR_OURO, COR_OURO);
   for(int q = 0; q < n; q++)
      PLetra(x + Px(9), g_nota_y + Px(3) + q * h, v[q], g_a[g_nota].tipo == "risco" ? COR_FALHA : COR_TINTA, 8, true);
   NovoBotao(x, g_nota_y, g_W, g_nota_y + g_nota_h, 11, g_nota);
  }

//+------------------------------------------------------------------+
void DesenhaPainel()
  {
   g_ordem = 17;
   g_pq = 0;
   g_pl = 0;
   g_bn = 0;
   for(int k = 0; k < 3; k++)
      g_vivo[k] = "";
   string sit = "";
   color csit = COR_TINTA;
   Situacao(sit, csit);
   if(g_painel == 0)
     {
      int hb = AlturaTexto(8) + Px(4);
      if(g_barra_y >= 0)
         Barra(g_W - LarguraBarra(g_curto) - Px(6), g_barra_y, g_curto);
      // recolhido: a situacao so aparece quando ha algo a avisar
      if(csit != COR_OK && !g_oculto)
        {
         int ws = LarguraTexto(sit, 8, true);
         int ys = Px(TOPO) + hb + Px(3);
         if(g_barra_y > Px(TOPO))
            ys = g_barra_y - hb;
         PLetra(g_W - ws - Px(8), ys, sit, csit, 8, true);
        }
      Nota();
      Sobras("PQ", g_pq);
      Sobras("PL", g_pl);
      return;
     }
   int L = g_painel;
   int x = g_W - L;
   int topo = Px(TOPO);
   PQuadro(x, topo - Px(2), L, g_H - topo + Px(2), COR_FUNDO, COR_BORDA);
   FaixaMarca(x, topo - Px(2), L, Px(26));
   topo += Px(25);
   Barra(x + Px(8), topo + Px(3), LarguraBarra(false) > L - Px(12));
   int h = AlturaTexto(8);
   int xi = x + Px(10);
   int wi = L - Px(20);
   int y = topo + h + Px(13);
   PLetra(xi, y, ShortToString(0x25CF), csit, 8, false);       // bolinha + palavras: nunca so a cor
   string v[];
   int n = Quebra(sit, wi - Px(14), 8, true, 2, v);
   for(int k = 0; k < n; k++)
      PLetra(xi + Px(14), y + k * h, v[k], csit, 8, true);
   y += Maior(1, n) * h + Px(6);
   int det = AchaMarca(g_det);
   if(det >= 0)
     {
      Detalhes(det, xi, y, wi);
      Sobras("PQ", g_pq);
      Sobras("PL", g_pl);
      return;
     }
   if(g_cats)
     {
      Categorias(xi, y, wi);
      Sobras("PQ", g_pq);
      Sobras("PL", g_pl);
      return;
     }
   int rodape = h + Px(6);
   g_pfim = g_H - rodape - Px(2);
   bool cheio = false;
   if(g_av_tem && g_simbolo == _Symbol && y + 2 * h <= g_pfim)
      y = Assistente(x, y, L);
   for(int s = 0; s < g_sn && !cheio; s++)
     {
      if(y + 2 * h > g_pfim)
         break;
      PQuadro(x + 1, y, L - 1, h + Px(4), COR_BOTAO, COR_BOTAO);
      bool antiga = (g_velho && g_sec_id[s] != "mercado");
      PLetra(xi, y + Px(2), g_sec_nome[s] + (antiga ? " (antiga)" : ""), antiga ? COR_ROTULO : COR_TINTA, 8, true);
      PLetra(x + L - Px(18), y + Px(2), g_sec_fechada[s] ? "+" : ShortToString(0x2013), COR_ROTULO, 8, true);
      NovoBotao(x, y, g_W, y + h + Px(4), 6, s);
      y += h + Px(7);
      if(g_sec_fechada[s])
         continue;
      if(g_sec_id[s] == "mercado")
        {
         string nomes[3] = {"", "Bid / Ask", "Spread"};
         nomes[0] = "Pre" + ShortToString(0x00E7) + "o";
         for(int k = 0; k < 3 && !cheio; k++)
           {
            int py = LinhaPainel(xi, y, wi, nomes[k], TextoPreco(k), COR_TINTA, "", k);
            cheio = (py < 0);
            if(!cheio)
               y = py;
           }
        }
      if(g_velho && g_sec_id[s] == "status")     // o arquivo parado nao fala pelo robo: vale o que se ve daqui
        {
         string ha = "h" + ShortToString(0x00E1) + " ";
         int py = LinhaPainel(xi, y, wi, "Painel", "sem resposta " + ha + Tempo((long)TimeGMT() - g_utc), COR_FALHA, "", -1);
         if(py > 0)
            py = LinhaPainel(xi, py, wi, "MetaTrader 5", TerminalInfoInteger(TERMINAL_CONNECTED) ? "conectado" : "sem conex" +
                             ShortToString(0x00E3) + "o", COR_TINTA, "", -1);
         cheio = (py < 0);
         if(!cheio)
            y = py + Px(5);
         continue;
        }
      for(int k = 0; k < g_ln && !cheio; k++)
        {
         if(g_l[k].sec != g_sec_id[s])
            continue;
         int py = LinhaPainel(xi, y, wi, g_l[k].rotulo, g_l[k].valor, g_velho ? COR_ROTULO : CorTom(g_l[k].tom), g_l[k].marca, -1);
         cheio = (py < 0);
         if(!cheio)
            y = py;
        }
      y += Px(5);
     }
   // rodape fixo: categorias e legenda ficam sempre a um clique
   int fora = 0;
   for(int k = 0; k < N_CAT; k++)
      fora += (g_desl[k] ? 1 : 0);
   PQuadro(x + 1, g_H - rodape, L - 1, rodape, COR_BOTAO, COR_BOTAO);
   PLetra(xi, g_H - rodape + Px(3), "Categorias e legenda" + (fora > 0 ? " (" + IntegerToString(fora) + " desligada" +
          (fora > 1 ? "s" : "") + ")" : ""), COR_TINTA, 8, true);
   PLetra(x + L - Px(18), g_H - rodape + Px(3), ShortToString(0x203A), COR_ROTULO, 8, true);
   NovoBotao(x, g_H - rodape, g_W, g_H, 8, 0);
   Sobras("PQ", g_pq);
   Sobras("PL", g_pl);
  }

//+------------------------------------------------------------------+
//| O painel, com uma garantia: no MetaTrader quem e criado depois   |
//| fica por cima. Se a ordem entre quadros e letras mudou (secao    |
//| recolhida, aviso novo), tudo e refeito, e nenhuma letra some.    |
//+------------------------------------------------------------------+
void Painel()
  {
   bool havia = (ObjectFind(0, PFX + "PL0") >= 0);
   DesenhaPainel();
   if(havia && g_ordem != g_ordem_feita)
     {
      ObjectsDeleteAll(0, PFX + "P");
      DesenhaPainel();
     }
   g_ordem_feita = g_ordem;
  }

//+------------------------------------------------------------------+
//| Margem livre a direita do ultimo candle: cabe a etiqueta e, se   |
//| aberto, o painel lateral. Grafico estreito: painel recolhido.    |
//| Uma margem maior, escolhida por voce, e respeitada; "exata"      |
//| volta para a medida certa (ao abrir ou recolher o painel).       |
//+------------------------------------------------------------------+
void AjustaMargem(const bool exata)
  {
   int W = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS, 0);
   if(W <= 0)
      return;
   g_passo = 1 << (int)ChartGetInteger(0, CHART_SCALE, 0);
   int etq = BarrasEtiqueta() * g_passo + Px(120);
   int L = Px(InpLargura);
   bool antes = g_curto;
   g_curto = ((L + etq) > W * 0.42);
   double pct = 100.0 * etq / W;
   if(g_aberto && !g_curto && !g_oculto)
      pct = 100.0 * (L + etq) / W;
   if(pct < 10.0)
      pct = 10.0;
   if(pct > 48.0)
      pct = 48.0;
   ChartSetInteger(0, CHART_SHIFT, true);
   double atual = ChartGetDouble(0, CHART_SHIFT_SIZE, 0);
   if(atual < pct - 0.5 || ((exata || antes != g_curto) && atual > pct + 0.5))
      ChartSetDouble(0, CHART_SHIFT_SIZE, pct);
  }

//+------------------------------------------------------------------+
//| Desenho completo: marcacoes, etiquetas e painel.                 |
//+------------------------------------------------------------------+
void Desenha()
  {
   ulong t0 = GetMicrosecondCount();
   if(!Escala())
     {
      Painel();
      ChartRedraw(0);
      return;
     }
   g_painel = LarguraPainel();
   g_dir = g_W - g_painel;
   g_novos = 0;
   g_fn = 0;
   g_on = 0;
   g_hn = 0;
   g_en = 0;
   g_visiveis = 0;
   g_barra_y = -1;
   if(g_painel == 0)                             // os botoes ocupam um canto da margem
     {
      g_barra_y = LugarBarra();
      if(g_barra_y >= 0)
         Ocupa(g_W - LarguraBarra(g_curto) - Px(10), g_barra_y - Px(2), g_W, g_barra_y + AlturaTexto(8) + Px(6));
     }
   MedeNota();
   if(g_nota >= 0)
      Ocupa(g_W - g_nota_w - Px(8), g_nota_y - Px(2), g_W, g_nota_y + g_nota_h + Px(2));
   Agrupa();
   for(int i = 0; i < g_mn; i++)
     {
      g_m[i].bx1 = 0;
      g_m[i].bx2 = 0;
      g_m[i].semlugar = false;
      if(!Visivel(i))
         continue;
      g_visiveis++;
      Tracos(i);
      if(g_m[i].onde == 1 && g_m[i].lider < 0)
         PedeEtiqueta(i, PFX + "M_" + g_m[i].id + "_e", g_m[i].etiqueta + g_m[i].junto, g_m[i].prio, g_m[i].ep,
                      g_m[i].seta ? g_m[i].dir : 0, g_m[i].estado == 1);
     }
   for(int i = 0; i < g_mn; i++)
      if(g_m[i].onde == 3 && Visivel(i))
         Embaixo(i);
   Margem();
   if(ChartGetInteger(0, CHART_SHOW_TICKER, 0) != 0)      // o nome do ativo, que o MetaTrader escreve no canto, fica livre
      Ocupa(0, 0, LarguraTexto(_Symbol + ", M15:  " + SymbolInfoString(_Symbol, SYMBOL_DESCRIPTION), 9, false), AlturaTexto(9) + Px(2));
   for(int i = 0; i < g_mn; i++)                 // ja vem da mais importante para a menos importante
      if(g_m[i].onde == 2 && !g_m[i].semlugar && Visivel(i))
         JuntoDoCandle(i);
   Varre();
   Medias();
   if(g_novos > 0)
     {
      // objeto novo entra por cima: recria o painel para ele continuar na frente das marcacoes
      ObjectsDeleteAll(0, PFX + "P");
      ObjectsDeleteAll(0, PFX + "J");
      g_sobre = "";
     }
   Painel();
   ChartRedraw(0);
   g_ms = (double)(GetMicrosecondCount() - t0) / 1000.0;
  }

//+------------------------------------------------------------------+
//| Explicacao ao passar o mouse                                     |
//+------------------------------------------------------------------+
//| Distancia de um ponto a uma reta entre dois pontos, em pixels.   |
//+------------------------------------------------------------------+
double AteReta(const int x, const int y, const int x1, const int y1, const int x2, const int y2)
  {
   double dx = x2 - x1;
   double dy = y2 - y1;
   double q = dx * dx + dy * dy;
   double u = 0.0;
   if(q > 0.0)
      u = ((x - x1) * dx + (y - y1) * dy) / q;
   if(u < 0.0)
      u = 0.0;
   if(u > 1.0)
      u = 1.0;
   double ex = x1 + u * dx - x;
   double ey = y1 + u * dy - y;
   return(MathSqrt(ex * ex + ey * ey));
  }

//+------------------------------------------------------------------+
//| Marcacao debaixo do ponto (x, y). Textos e setas valem mais que  |
//| linhas, e linhas mais que faixas. -> indice ou -1                |
//+------------------------------------------------------------------+
int Acha(const int x, const int y)
  {
   int melhor = -1;
   double nota = 1000000.0;
   double alcance = Px(6);
   if(x > g_dir)
      return(-1);
   for(int i = 0; i < g_mn; i++)
     {
      if(!Visivel(i) || g_m[i].lider >= 0)
         continue;
      double n = 1000000.0;
      if(g_m[i].bx2 > g_m[i].bx1 && x >= g_m[i].bx1 - 3 && x <= g_m[i].bx2 + 3 && y >= g_m[i].by1 - 2 && y <= g_m[i].by2 + 2)
         n = 0.0;
      for(int k = g_m[i].ini; k < g_m[i].fim && n > 0.0; k++)
        {
         if(g_t[k].nivel > g_modo)
            continue;
         string tipo = g_t[k].tipo;
         double d = 1000000.0;
         if(tipo == "level")
            d = 100.0 + AteReta(x, y, Xt(g_t[k].t1), Yp(g_t[k].p1), Xt(g_ult) + g_passo, Yp(g_t[k].p1));
         if(tipo == "segment")
            d = 100.0 + AteReta(x, y, Xt(g_t[k].t1), Yp(g_t[k].p1), Xt(g_t[k].t2), Yp(g_t[k].p2));
         if(tipo == "margin")
            d = 100.0 + AteReta(x, y, Xt(g_ult) + g_passo, Yp(g_t[k].p1), Xt(g_ult) + (1 + BarrasMargem()) * g_passo, Yp(g_t[k].p1));
         if(tipo == "vertical")
            d = 100.0 + AteReta(x, y, Xt(g_t[k].t1), g_ybot - Px(PE), Xt(g_t[k].t1), g_ybot);
         if(d < 100.0 + alcance)
           {
            if(d < n)
               n = d;
            continue;
           }
         if(tipo == "arrow")
           {
            int ax = Xt(g_t[k].t1);
            int ay = PontaDaSeta(ax, Yp(g_t[k].p1), g_t[k].extra > 0) + (g_t[k].extra > 0 ? -Px(6) : Px(6));
            if(Dist(x, ax) <= Px(10) && Dist(y, ay) <= Px(10))
               n = 1.0;
           }
         if(tipo == "zone" || tipo == "margin_zone")
           {
            int xa = Xt(g_t[k].t1);
            int xb = Xt(g_ult) + g_passo;
            if(tipo == "margin_zone")
              {
               xa = Xt(g_ult) + g_passo;
               xb = xa + BarrasMargem() * g_passo;
              }
            else
               if(g_t[k].t2 > 0)
                  xb = Xt(g_t[k].t2);
            int ya = Yp(MathMax(g_t[k].p1, g_t[k].p2));
            int yb = Yp(MathMin(g_t[k].p1, g_t[k].p2));
            if(x >= xa && x <= xb && y >= ya - 2 && y <= yb + 2)
              {
               double z = 300.0 + (yb - ya) * 0.1;            // faixa mais estreita vale mais
               if(z < n)
                  n = z;
              }
           }
         if(tipo == "ema")
           {
            int s = iBarShift(_Symbol, _Period, Tx(x), false);
            double e = 0.0;
            int tot = ArraySize(Buf200);
            if(s >= 0 && s < tot && x <= Xt(g_ult))
              {
               if(g_t[k].extra == 200)
                  e = Buf200[tot - 1 - s];
               if(g_t[k].extra == 50)
                  e = Buf50[tot - 1 - s];
               if(g_t[k].extra == 20)
                  e = Buf20[tot - 1 - s];
               if(e > 0.0 && Dist(y, Yp(e)) <= Px(4))
                  n = 250.0;
              }
           }
        }
      if(n < nota)
        {
         nota = n;
         melhor = i;
        }
     }
   if(nota >= 1000000.0)
      return(-1);
   return(melhor);
  }

//+------------------------------------------------------------------+
void FechaJanela()
  {
   if(g_sobre == "")
      return;
   g_sobre = "";
   ObjectsDeleteAll(0, PFX + "J");
   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
//| Quantos candles esta caixa cobre (os ultimos valem mais).        |
//+------------------------------------------------------------------+
int Cobre(const int x1, const int y1, const int x2, const int y2)
  {
   int a = Maior(0, (x1 - g_x0) / g_passo);
   int b = Menor(g_vis - 1, (x2 - g_x0) / g_passo);
   int n = 0;
   for(int i = a; i <= b; i++)
      if(g_yh[i] < y2 && g_yl[i] > y1)
         n += (g_prim - i < 12 ? 4 : 1);
   return(n);
  }

//+------------------------------------------------------------------+
//| Janela pequena com a explicacao da marcacao, perto do mouse.     |
//| Some assim que o mouse sai: nunca fica por cima do grafico.      |
//+------------------------------------------------------------------+
void AbreJanela(const int i, const int mx, const int my)
  {
   ObjectsDeleteAll(0, PFX + "J");
   int h = AlturaTexto(8);
   int col = Px(82);
   int w = Menor(Px(360), g_W - Px(16));
   int wt = w - col - Px(16);
   string linha[];
   string rot[];
   string v[];
   int n = 0;
   int alt = 0;
   for(int maximo = 4; maximo >= 1; maximo--)    // grafico baixo: textos mais curtos, para a janela caber
     {
      n = 0;
      for(int c = 1; c < N_INFO; c++)
        {
         if(g_m[i].info[c] == "")
            continue;
         int q = Quebra(g_m[i].info[c], wt, 8, false, maximo, v);
         ArrayResize(linha, n + q, 32);
         ArrayResize(rot, n + q, 32);
         for(int k = 0; k < q; k++)
           {
            linha[n] = v[k];
            rot[n] = "";
            if(k == 0)
               rot[n] = (c == 2 ? "Motivo" : Campo(c));
            n++;
           }
        }
      for(int k = 0; k < g_mn; k++)
         if(g_m[k].lider == i || g_m[k].carona == i)
           {
            ArrayResize(linha, n + 1, 32);
            ArrayResize(rot, n + 1, 32);
            linha[n] = g_m[k].resumo;
            rot[n] = "Junto";
            n++;
           }
      alt = AlturaTexto(9) + h + n * h + Px(20);
      if(alt <= g_H - Px(8))
         break;
     }
   // dos lugares em volta do mouse, o que cobre menos candles
   int x = 0;
   int y = 0;
   int menos = 1000000;
   int xs[3];
   int ys[4];
   xs[0] = mx + Px(18);
   xs[1] = mx - Px(18) - w;
   xs[2] = mx - w / 2;
   ys[0] = my + Px(18);
   ys[1] = my - Px(18) - alt;
   ys[2] = my - alt / 2;
   ys[3] = my - alt / 4;
   for(int p = 0; p < 3; p++)
      for(int q = 0; q < 4; q++)
        {
         int cx = Maior(Px(4), Menor(xs[p], g_W - w - Px(4)));
         int cy = Maior(Px(4), Menor(ys[q], g_H - alt - Px(4)));
         if(mx >= cx - Px(6) && mx <= cx + w + Px(6) && my >= cy - Px(6) && my <= cy + alt + Px(6) && !(p == 2 && q == 3))
            continue;                            // nunca debaixo do mouse (so em ultimo caso)
         int custo = 10 * Cobre(cx, cy, cx + w, cy + alt) + p + q + (cx + w > g_dir ? 5 : 0);
         if(p == 2 && q == 3)
            custo += 900000;
         if(custo < menos)
           {
            menos = custo;
            x = cx;
            y = cy;
           }
        }
   Quadro(PFX + "JQ0", x, y, w, alt, COR_FUNDO, COR_BORDA);
   Quadro(PFX + "JQ1", x, y, Px(3), alt, CorLinha(i), CorLinha(i));
   int ty = y + Px(5);
   Letra(PFX + "JL0", x + Px(10), ty, g_m[i].info[0], COR_TINTA, 9, true);
   ty += AlturaTexto(9);
   Letra(PFX + "JL1", x + Px(10), ty, EstadoNome(g_m[i].estado) + (g_velho ? " (dados parados)" : ""), CorTexto(i), 8, true);
   ty += h + Px(3);
   for(int k = 0; k < n; k++)
     {
      if(rot[k] != "")
         Letra(PFX + "JR" + IntegerToString(k), x + Px(10), ty, rot[k], COR_ROTULO, 8, false);
      Letra(PFX + "JV" + IntegerToString(k), x + Px(10) + col, ty, linha[k], COR_TINTA, 8, false);
      ty += h;
     }
   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
void Passa(const int x, const int y)
  {
   if(!InpJanela)
      return;
   int i = Acha(x, y);
   if(i < 0)
     {
      FechaJanela();
      return;
     }
   if(g_m[i].id == g_sobre)
      return;                                    // continua na mesma marcacao: a janela nao fica pulando
   g_sobre = g_m[i].id;
   g_passagens++;
   AbreJanela(i, x, y);
  }

//+------------------------------------------------------------------+
double UltimoFechado(const int handle)
  {
   if(handle == INVALID_HANDLE)
      return(0.0);
   double v[];
   if(CopyBuffer(handle, 0, 1, 1, v) != 1)
      return(0.0);
   return(v[0]);
  }

//+------------------------------------------------------------------+
//| Este grafico esta no padrao visual? (fundo claro, candles azuis  |
//| na alta e pretos na baixa, pavio e borda da mesma cor)           |
//+------------------------------------------------------------------+
int NoPadrao()
  {
   if(ChartGetInteger(0, CHART_MODE) != CHART_CANDLES)
      return(0);
   if((color)ChartGetInteger(0, CHART_COLOR_BACKGROUND) != C'255,255,255')
      return(0);
   if((color)ChartGetInteger(0, CHART_COLOR_CANDLE_BULL) != C'0,90,230' || (color)ChartGetInteger(0, CHART_COLOR_CHART_UP) != C'0,90,230')
      return(0);
   if((color)ChartGetInteger(0, CHART_COLOR_CANDLE_BEAR) != C'0,0,0' || (color)ChartGetInteger(0, CHART_COLOR_CHART_DOWN) != C'0,0,0')
      return(0);
   return(1);
  }

//+------------------------------------------------------------------+
//| Conta ao painel o que este grafico leu, desenhou e mediu: e com  |
//| isso que o Gold TFM confere a comunicacao e os indicadores.      |
//+------------------------------------------------------------------+
void GravaRetorno()
  {
   if(g_tf == "")
      return;                                    // sem o Gold TFM aberto tambem responde: o grafico esta vivo, com 0 marcacoes
   if(g_tem && g_simbolo != _Symbol)
      return;                                    // grafico de outro ativo nao responde no lugar do grafico do ouro
   MqlTick tk;
   if(!SymbolInfoTick(_Symbol, tk))
      return;
   int tot = ArraySize(Buf200);
   double e20 = 0.0;
   double e50 = 0.0;
   double e200 = 0.0;
   if(tot > 1)
     {
      e20 = Buf20[tot - 2];
      e50 = Buf50[tot - 2];
      e200 = Buf200[tot - 2];
     }
   string s = "R;" + g_tf + ";" + IntegerToString((long)TimeGMT()) + ";" + IntegerToString(g_tem ? g_seq : 0) + ";" + IntegerToString(g_tem ? g_mn : 0) +
              ";" + IntegerToString(g_visiveis) + ";" + IntegerToString(g_oculto ? 0 : g_modo) + ";" +
              IntegerToString(g_painel > 0 ? 1 : 0) + ";" + IntegerToString(g_passagens) + ";" + IntegerToString(g_cliques) +
              ";" + IntegerToString(g_teste) + ";" + IntegerToString(g_erro) + ";" + DoubleToString(g_ms, 1) + ";" +
              DoubleToString(tk.bid, _Digits) + ";" + DoubleToString(tk.ask, _Digits) + ";" + IntegerToString(tk.time_msc) + ";" +
              IntegerToString((long)iTime(_Symbol, _Period, 1)) + ";" + DoubleToString(e20, 3) + ";" + DoubleToString(e50, 3) + ";" +
              DoubleToString(e200, 3) + ";" + DoubleToString(UltimoFechado(g_hrsi), 3) + ";" +
              DoubleToString(UltimoFechado(g_hatr), 4) + ";" + IntegerToString(TerminalInfoInteger(TERMINAL_BUILD)) + ";" +
              IntegerToString(NoPadrao()) + ";" + _Symbol;
   double som = Global("som_ok");                // ultimo aviso que este MetaTrader tocou (negativo = nao conseguiu)
   s = s + ";" + IntegerToString((long)MathAbs(som)) + ";" + IntegerToString(som > 0.0 ? 1 : 0) + ";" + IntegerToString(g_mudo ? 1 : 0);
   ResetLastError();
   int h = FileOpen(PASTA + "retorno_" + g_tf + ".txt", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE, '\t', CP_UTF8);
   if(h == INVALID_HANDLE)
     {
      g_erro = GetLastError();
      return;
     }
   FileWriteString(h, FORMATO + "\r\n" + s + "\r\n#END;1\r\n");
   FileClose(h);
  }

//+------------------------------------------------------------------+
//| Som e voz: um arquivo WAV pronto, gravado pelo Gold TFM. Cada    |
//| numero toca uma vez so, em um grafico so: quem consegue trocar a |
//| variavel global do terminal e quem toca. Numero antigo ou        |
//| vencido nao toca. Nada aqui espera nem trava o MetaTrader.       |
//+------------------------------------------------------------------+
void Cala()
  {
   if(!Tocando())
      return;
   PlaySound(NULL);
   GlobalVariableSet(PFX + "som_fim", 0.0);
  }

//+------------------------------------------------------------------+
void Corta(const long vez)
  {
   string chave = PFX + "corte";
   GlobalVariableTemp(chave);                    // cria com zero so se nao existir
   double antes = GlobalVariableGet(chave);
   if((long)antes != vez && GlobalVariableSetOnCondition(chave, (double)vez, antes))
      Cala();
  }

//+------------------------------------------------------------------+
void Toca(const long num, const long ate, const string arquivo, const int segundos)
  {
   long agora = (long)TimeGMT();
   if(g_mudo || num <= 0 || agora > ate || ate - agora > 60)
      return;
   string chave = PFX + "som";
   GlobalVariableTemp(chave);                    // cria com zero so se nao existir: nunca desfaz a escolha de outro grafico
   double antes = GlobalVariableGet(chave);
   if((double)num <= antes && antes - (double)num < 3600.0)
      return;                                    // ja tocou (o limite cobre um relogio que foi atrasado)
   if(!GlobalVariableSetOnCondition(chave, (double)num, antes))
      return;                                    // outro grafico pegou este aviso
   string caminho = "\\Files\\" + arquivo;
   ResetLastError();
   bool ok = PlaySound(caminho);
   if(!ok)
     {
      g_erro = GetLastError();
      StringReplace(caminho, "\\", "/");
      ok = PlaySound(caminho);
     }
   GlobalVariableSet(PFX + "som_ok", ok ? (double)num : -(double)num);
   GlobalVariableSet(PFX + "som_fim", ok ? (double)(agora + segundos + 1) : 0.0);
   GravaRetorno();                               // responde na hora: sem resposta, o painel escolhe outra saida
  }

//+------------------------------------------------------------------+
void LeAvisos()
  {
   if(g_tf == "" || !g_tem || g_simbolo != _Symbol)
      return;                                    // so o grafico que mostra a analise mostra e toca os avisos
   string ln[];
   string f[];
   int n = LeArquivo("avisos.txt", ln);
   if(n == 0)
      return;                                    // sendo trocado neste instante: vale a ultima leitura, e a idade dela conta
   int k = 0;
   ArrayResize(g_a, N_AVISO);
   for(int i = 1; i < n - 1; i++)
     {
      int c = StringSplit(ln[i], g_sep, f);
      if(c >= 8 && f[0] == "A")
        {
         g_av_tem = true;
         g_av_utc = StringToInteger(f[1]);
         g_av_cod = f[3];
         g_av_txt = f[4];
         g_av_mostra = (f[5] != "0");
         g_av_tom = f[6];
         g_av_quem = f[7];
        }
      else
         if(c >= 2 && f[0] == "P")
            Corta(StringToInteger(f[1]));
         else
            if(c >= 5 && f[0] == "T")
               Toca(StringToInteger(f[1]), StringToInteger(f[2]), f[3], (int)StringToInteger(f[4]));
            else
               if(c >= 13 && f[0] == "E" && k < N_AVISO)
                 {
                  g_a[k].num = StringToInteger(f[1]);
                  g_a[k].utc = StringToInteger(f[2]);
                  g_a[k].tipo = f[4];
                  g_a[k].titulo = f[8];
                  g_a[k].detalhe = f[9];
                  g_a[k].confirma = f[11];
                  g_a[k].invalida = f[12];
                  k++;
                 }
     }
   g_an = k;
   long novo = (k > 0 ? g_a[k - 1].num : 0);
   if(novo != g_av_ultimo)
     {
      g_av_ultimo = novo;
      g_av_aberto = -1;                          // chegou aviso: ele abre, e os anteriores ficam em uma linha
     }
  }

//+------------------------------------------------------------------+
void Clique(const int x, const int y)
  {
   // o MetaTrader manda dois avisos para o mesmo clique (no objeto e no grafico): vale um so
   ulong agora = GetTickCount64();
   if(agora - g_clique_em < 250 && Dist(x, g_clique_x) <= 2 && Dist(y, g_clique_y) <= 2)
      return;
   g_clique_em = agora;
   g_clique_x = x;
   g_clique_y = y;
   for(int k = g_bn - 1; k >= 0; k--)
     {
      if(x < g_b[k].x1 || x > g_b[k].x2 || y < g_b[k].y1 || y > g_b[k].y2)
         continue;
      int arg = g_b[k].arg;
      switch(g_b[k].acao)
        {
         case 1:                                 // modo
            g_modo = arg;
            Guarda("modo", g_modo);
            break;
         case 2:                                 // ocultar tudo de uma vez, e mostrar de novo
            g_oculto = !g_oculto;
            g_det = "";
            Guarda("oculto", g_oculto ? 1 : 0);
            AjustaMargem(true);
            break;
         case 3:                                 // abrir e recolher o painel
            g_aberto = !g_aberto;
            g_det = "";
            Guarda("painel", g_aberto ? 1 : 0);
            AjustaMargem(true);
            break;
         case 4:                                 // voltar dos detalhes
            g_det = "";
            break;
         case 5:                                 // linha do painel ligada a uma marcacao
            if(arg >= 0 && arg < g_mn)
               g_det = g_m[arg].id;
            break;
         case 6:                                 // recolher uma secao
            if(arg >= 0 && arg < N_SEC)
              {
               g_sec_fechada[arg] = !g_sec_fechada[arg];
               Guarda("sec" + IntegerToString(arg), g_sec_fechada[arg] ? 1 : 0);
              }
            break;
         case 7:                                 // ligar e desligar uma categoria
            if(arg >= 0 && arg < N_CAT)
              {
               g_desl[arg] = !g_desl[arg];
               Guarda("cat_" + g_cat_id[arg], g_desl[arg] ? 1 : 0);
              }
            break;
         case 8:                                 // categorias e legenda
            g_cats = !g_cats;
            break;
         case 9:                                 // som deste MetaTrader (todos os graficos)
            g_mudo = !g_mudo;
            GlobalVariableSet(PFX + "mudo", g_mudo ? 1.0 : 0.0);
            GlobalVariablesFlush();
            if(g_mudo)
               Cala();
            GravaRetorno();                      // o painel sabe na hora e passa a falar por outra saida
            break;
         case 10:                                // abrir e fechar os detalhes de um aviso
            if(arg >= 0 && arg < g_an)
              {
               if(g_a[arg].num == g_av_aberto || (g_av_aberto < 0 && arg == g_an - 1))
                  g_av_aberto = 0;
               else
                  g_av_aberto = g_a[arg].num;
              }
            break;
         case 11:                                // aviso curto: visto
            if(arg >= 0 && arg < g_an)
               g_av_visto = g_a[arg].num;
            break;
         default:
            break;
        }
      g_cliques++;
      FechaJanela();
      Desenha();
      return;
     }
   int i = Acha(x, y);
   if(i < 0)
      return;
   g_cliques++;
   g_cats = false;
   g_det = g_m[i].id;                            // abre os detalhes no painel lateral
   FechaJanela();
   Desenha();
  }

//+------------------------------------------------------------------+
//| Autoteste: procura uma marcacao visivel pela posicao dela na     |
//| tela, como o mouse faria. Mede se a explicacao abriria mesmo.    |
//+------------------------------------------------------------------+
void Autoteste()
  {
   for(int i = 0; i < g_mn; i++)
     {
      if(!Visivel(i) || g_m[i].lider >= 0 || g_m[i].bx2 <= g_m[i].bx1)
         continue;
      int k = Acha((g_m[i].bx1 + g_m[i].bx2) / 2, (g_m[i].by1 + g_m[i].by2) / 2);
      bool texto = true;
      for(int c = 0; c < N_INFO; c++)
         texto = texto && g_m[i].info[c] != "";
      g_teste = (k == i && texto && InpJanela && ChartGetInteger(0, CHART_EVENT_MOUSE_MOVE, 0) != 0) ? 1 : 0;
      return;
     }
  }

//+------------------------------------------------------------------+
//| Posicao do preco em degraus de 5 pixels.                         |
//+------------------------------------------------------------------+
int FaixaPreco()
  {
   if(g_ybot <= g_ytop || g_pmax <= g_pmin)
      return(0);
   return(Yp(SymbolInfoDouble(_Symbol, SYMBOL_BID)) / 5);
  }

//+------------------------------------------------------------------+
//| Muda quando a tela, o modo ou os dados mudam: so ai redesenha.   |
//+------------------------------------------------------------------+
string Assinatura()
  {
   string s = IntegerToString(ChartGetInteger(0, CHART_WIDTH_IN_PIXELS, 0)) + "|" + IntegerToString(ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS, 0)) +
              "|" + IntegerToString(ChartGetInteger(0, CHART_SCALE, 0)) + "|" + IntegerToString(ChartGetInteger(0, CHART_FIRST_VISIBLE_BAR, 0)) +
              "|" + DoubleToString(ChartGetDouble(0, CHART_PRICE_MAX, 0), 3) + "|" + DoubleToString(ChartGetDouble(0, CHART_PRICE_MIN, 0), 3) +
              "|" + IntegerToString(FaixaPreco()) + "|" + IntegerToString((long)iTime(_Symbol, _Period, 0)) + "|" + IntegerToString(g_seq) + "|" + IntegerToString(g_modo) +
              "|" + (g_velho ? "v" : "n") + (g_oculto ? "o" : "n") + (g_tem ? "t" : "n") + (g_aberto ? "a" : "n") + (g_curto ? "c" : "n") +
              "|" + IntegerToString(g_av_ultimo) + (g_mudo ? "m" : "n") + (AvisosVelhos() ? "v" : "n") + (NotaVale() >= 0 ? "r" : "n") +
              (g_oculto && Tocando() ? "f" : "n");
   return(s);
  }

//+------------------------------------------------------------------+
void Atualiza(const bool ler)
  {
   if(ler)
     {
      LeEstado();
      if(g_tem && g_seq_novo != g_seq)
         LeMarcas();
     }
   long idade = (long)TimeGMT() - g_utc;
   g_velho = (!g_tem || idade > InpParado || idade < -300);
   string a = Assinatura();
   if(a != g_assin)
     {
      g_assin = a;
      Desenha();
     }
   else
      if(ler)
        {
         Painel();
         ChartRedraw(0);
        }
  }

//+------------------------------------------------------------------+
//| O que o grafico precisa ter para a leitura funcionar. Conferido  |
//| de tempos em tempos: um modelo aplicado pode desligar o mouse.   |
//+------------------------------------------------------------------+
void Prepara()
  {
   if(ChartGetInteger(0, CHART_EVENT_MOUSE_MOVE, 0) == 0)
      ChartSetInteger(0, CHART_EVENT_MOUSE_MOVE, true);
   if(ChartGetInteger(0, CHART_FOREGROUND, 0) != 0)
      ChartSetInteger(0, CHART_FOREGROUND, false);    // preco por cima de tudo esconderia os textos
   if(g_grafico != ChartID())
     {
      g_grafico = ChartID();
      g_assin = "";
      AjustaMargem(true);
     }
  }

//+------------------------------------------------------------------+
//| Eventos (ficam no fim: usam as funcoes acima)                    |
//+------------------------------------------------------------------+
int OnInit()
  {
   SetIndexBuffer(0, Buf200, INDICATOR_DATA);
   SetIndexBuffer(1, Buf50, INDICATOR_DATA);
   SetIndexBuffer(2, Buf20, INDICATOR_DATA);
   ArraySetAsSeries(Buf200, false);
   ArraySetAsSeries(Buf50, false);
   ArraySetAsSeries(Buf20, false);
   PlotIndexSetInteger(0, PLOT_DRAW_BEGIN, 200);
   PlotIndexSetInteger(1, PLOT_DRAW_BEGIN, 50);
   PlotIndexSetInteger(2, PLOT_DRAW_BEGIN, 20);
   IndicatorSetString(INDICATOR_SHORTNAME, "OURO Leitura IA");
   ObjectsDeleteAll(0, PFX);                     // desenhos guardados com o grafico numa sessao anterior
   IndicatorSetInteger(INDICATOR_DIGITS, _Digits);
   g_tf = TfCodigo(_Period);
   for(int k = 0; k < N_CAT; k++)
      g_cat_longo[k] = g_cat_nome[k];
   g_sep = StringGetCharacter(";", 0);
   g_esp = StringGetCharacter(" ", 0);
   int dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
   if(dpi <= 0)
      dpi = 96;
   g_k = dpi / 96.0;
   g_modo = (int)Guardado("modo", 1);            // sem escolha anterior: modo Limpo
   if(g_modo < 1 || g_modo > 3)
      g_modo = 1;
   g_oculto = (Guardado("oculto", 0) != 0);
   g_aberto = (Guardado("painel", 1) != 0);
   for(int k = 0; k < N_CAT; k++)
      g_desl[k] = (Guardado("cat_" + g_cat_id[k], 0) != 0);
   for(int k = 0; k < N_SEC; k++)
     {
      g_sec_fechada[k] = (Guardado("sec" + IntegerToString(k), 0) != 0);
      g_sec_id[k] = "";
      g_sec_nome[k] = "";
     }
   g_sec_id[0] = "mercado";                      // sem o arquivo do painel ainda ha preco e spread para mostrar
   g_sec_nome[0] = "Mercado";
   g_sn = 1;
   g_mudo = (Global("mudo") != 0.0);
   g_hrsi = iRSI(_Symbol, _Period, 14, PRICE_CLOSE);
   g_hatr = iATR(_Symbol, _Period, 14);
   Prepara();
   EventSetTimer(1);
   Atualiza(true);
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, PFX);
   if(g_hrsi != INVALID_HANDLE)
      IndicatorRelease(g_hrsi);
   if(g_hatr != INVALID_HANDLE)
      IndicatorRelease(g_hatr);
   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
void OnTimer()
  {
   g_tique++;
   int passo = Maior(1, InpLeitura);
   if(g_tique % passo == 0)
      Prepara();
   g_mudo = (Global("mudo") != 0.0);             // desligado em um grafico, desligado em todos
   LeAvisos();
   Atualiza(g_tique % passo == 0);
   if(g_teste < 0 && g_visiveis > 0)
      Autoteste();
   if(g_tique % 5 == 0)
      GravaRetorno();
  }

//+------------------------------------------------------------------+
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_MOUSE_MOVE)
     {
      if((StringToInteger(sparam) & 1) != 0)     // arrastando o grafico
         FechaJanela();
      else
         Passa((int)lparam, (int)dparam);
      return;
     }
   if(id == CHARTEVENT_CLICK || id == CHARTEVENT_OBJECT_CLICK)
     {
      Clique((int)lparam, (int)dparam);
      return;
     }
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      AjustaMargem(false);
      Atualiza(false);
     }
  }

//+------------------------------------------------------------------+
//| Media exponencial iniciada no primeiro preco (igual a do MT5).   |
//+------------------------------------------------------------------+
void Media(const int total, const int antes, const double &preco[], const int periodo, double &saida[])
  {
   double k = 2.0 / (periodo + 1.0);
   int ini = antes - 1;
   if(ini < 1)
     {
      saida[0] = preco[0];
      ini = 1;
     }
   for(int i = ini; i < total; i++)
      saida[i] = preco[i] * k + saida[i - 1] * (1.0 - k);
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
   Media(rates_total, prev_calculated, close, 200, Buf200);
   Media(rates_total, prev_calculated, close, 50, Buf50);
   Media(rates_total, prev_calculated, close, 20, Buf20);
   ulong agora = GetTickCount64();
   if(agora - g_preco_em >= 250)                 // preco do painel: no maximo 4 vezes por segundo
     {
      g_preco_em = agora;
      Precos();
     }
   return(rates_total);
  }
//+------------------------------------------------------------------+
