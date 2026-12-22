// Corpo do "string" e do vetor dinamico do MQL5, declarados em mql5_shim.h. Usado pelos dois simuladores:
// mt5_simulado.h (robos) e mt5_grafico.h (graficos). O texto fica em UTF-8.
#pragma once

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
