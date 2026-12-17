//+------------------------------------------------------------------+
//|                                      OURO_Remover_Marcacoes.mq5  |
//|  Gold TFM: tira as marcacoes da IA de todos os graficos abertos  |
//+------------------------------------------------------------------+
//| Remove o indicador de marcacoes do Gold TFM (OURO_Marcacoes) de  |
//| todos os graficos abertos e apaga os desenhos que ele deixou.    |
//| Os seus proprios desenhos e os outros indicadores (medias, RSI,  |
//| ATR, volume) ficam como estao. As marcacoes continuam no painel  |
//| do Gold TFM, no navegador.                                       |
//+------------------------------------------------------------------+
#property copyright   "Gold TFM"
#property version     "1.00"
#property description "Tira as marcações do Gold TFM de todos os gráficos abertos (o indicador e os desenhos dele)."
#property description "Os seus próprios desenhos e os outros indicadores ficam como estão."
#property script_show_inputs

input bool ApagarDesenhos = true;   // Apagar também os desenhos deixados pelas marcações

//--- indicador das marcacoes do Gold TFM (pelo nome curto que aparece na lista de indicadores)
bool EhIndicadorDeMarcacoes(const string nome)
  {
   string s = nome;
   StringToLower(s);
   return StringFind(s, "marcac") >= 0 || StringFind(s, "marcaç") >= 0 || StringFind(s, "gold tfm") >= 0 ||
          StringFind(s, "gtfm") >= 0;
  }

//--- desenho criado pelas marcacoes (os do usuario tem nomes como "Horizontal Line 12345")
bool EhDesenhoDasMarcacoes(const string nome)
  {
   string s = nome;
   StringToLower(s);
   return StringFind(s, "gtfm") >= 0 || StringFind(s, "gold tfm") >= 0 || StringFind(s, "marcac") >= 0 ||
          StringFind(s, "ouro_") == 0;
  }

void OnStart()
  {
   int  graficos = 0;
   int  indicadores = 0;
   int  desenhos = 0;
   long id = ChartFirst();
   while(id >= 0)
     {
      graficos++;
      int janelas = (int)ChartGetInteger(id, CHART_WINDOWS_TOTAL);
      for(int w = janelas - 1; w >= 0; w--)
        {
         for(int i = ChartIndicatorsTotal(id, w) - 1; i >= 0; i--)
           {
            string nome = ChartIndicatorName(id, w, i);
            if(EhIndicadorDeMarcacoes(nome) && ChartIndicatorDelete(id, w, nome))
              {
               indicadores++;
               PrintFormat("Gold TFM: indicador '%s' removido do gráfico %s.", nome, ChartSymbol(id));
              }
           }
        }
      if(ApagarDesenhos)
        {
         for(int k = ObjectsTotal(id, -1, -1) - 1; k >= 0; k--)
           {
            string objeto = ObjectName(id, k, -1, -1);
            if(EhDesenhoDasMarcacoes(objeto) && ObjectDelete(id, objeto))
               desenhos++;
           }
        }
      ChartRedraw(id);
      id = ChartNext(id);
     }
   string msg = StringFormat("Gold TFM: gráficos verificados: %d; indicadores de marcações removidos: %d; desenhos apagados: %d.",
                             graficos, indicadores, desenhos);
   if(indicadores == 0)
      msg = msg + " Nenhum indicador de marcações foi encontrado: se ainda aparecer algo, aperte Ctrl+I no gráfico e remova o indicador pela lista.";
   Print(msg);
   Alert(msg);
  }
//+------------------------------------------------------------------+
