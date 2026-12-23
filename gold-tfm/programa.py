"""Janela do Gold TFM no computador: abertura com a marca, estado da IA, ultima comunicacao e os comandos do dia a dia.

    .venv\\Scripts\\pythonw.exe programa.py        (e o que o atalho da Area de Trabalho abre)

A analise, a voz e o servidor sao os do app.py: esta janela so mostra e comanda, e nunca espera por eles. Minimizada, tudo
continua. O painel completo abre no navegador. O run.bat abre o mesmo programa em uma janela preta, util para ver mensagens.
"""
import ctypes
import json
import os
import queue
import socket
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(ROOT, "programa.log")
ID_WINDOWS = "Cancian.GoldTFM"                # separa o icone da barra de tarefas do icone do Python
MARCA = os.path.join(ROOT, "static", "marca")

# as cores da marca sao as medidas nos arquivos oficiais (pasta marca); as tres ultimas so dizem o estado, sempre com palavras ao lado
AZUL, CAIXA, LINHA = "#0a1423", "#13203a", "#2b394e"
OURO, CLARO, TEXTO, ARDOSIA = "#e0b552", "#eff3f8", "#c4cfdc", "#97a6b9"
VERDE, AMARELO, VERMELHO = "#7fd18c", "#f0d489", "#ff9aa8"
TOM = {"ok": VERDE, "aviso": AMARELO, "falha": VERMELHO}
FAIXA = {"atencao": ARDOSIA, "oportunidade": OURO, "confirmacao": CLARO, "risco": VERMELHO}
PRIORIDADE = {"baixa": "Prioridade baixa", "media": "Prioridade média", "alta": "Prioridade alta", "critica": "Prioridade crítica"}
SILENCIOS = (("15 min", 15), ("1 h", 60), ("4 h", 240), ("Até eu voltar", None))


# ------------------------------------------------------------------ sem janela: registro, porta e endereco

def abre_registro(caminho=LOG, limite=1000000):
    """Sem janela preta, o que o programa escreve vai para um arquivo. Passou de 1 MB, o anterior fica em programa.1.log."""
    try:
        if os.path.getsize(caminho) > limite:
            os.replace(caminho, caminho.replace(".log", ".1.log"))
    except OSError:
        pass
    try:
        f = open(caminho, "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return None
    sys.stdout = sys.stderr = f
    print("\n===== Gold TFM aberto em %s" % time.strftime("%d/%m/%Y %H:%M:%S"))
    return f


def versao():
    try:
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def endereco():
    host, porta = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8765"))
    return host, porta, "http://%s:%d" % ("127.0.0.1" if host in ("0.0.0.0", "") else host, porta)


def porta_livre(host, porta):
    """A porta do painel esta livre? Pergunta rapida, antes de carregar o programa inteiro."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, *((socket.SO_EXCLUSIVEADDRUSE, 1) if hasattr(socket, "SO_EXCLUSIVEADDRUSE") else (socket.SO_REUSEADDR, 1)))
        s.bind((host, porta))
        return True
    except OSError:
        return False
    finally:
        s.close()


def pede(url, corpo=None, tempo=4):
    """Fala com o Gold TFM que ja esta aberto neste computador. -> dict ou None"""
    dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=dados, headers={"X-Requested-With": "goldtfm"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=tempo) as r:
            x = json.loads(r.read().decode("utf-8"))
        return x if isinstance(x, dict) else None
    except (OSError, ValueError):
        return None


def ja_aberto(url, abrir=webbrowser.open):
    """A porta esta ocupada: por quem? -> None (era outra copia desta versao, que ja foi mostrada) ou o texto do problema."""
    st = pede(url + "/api/status")
    if not st or "model" not in st:
        return ("A porta %s deste computador está ocupada por outro programa. Feche o programa que a usa e abra o Gold TFM de novo."
                % url.rsplit(":", 1)[-1])
    if st.get("version") != versao():
        return ("A versão %s do Gold TFM ainda está aberta. Feche a janela dela e abra o atalho de novo para usar a versão %s."
                % (st.get("version") or "anterior", versao()))
    if os.name == "nt":
        try:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)      # deixa a janela que ja existe vir para a frente
        except (AttributeError, OSError):
            pass
    r = pede(url + "/api/programa/mostrar", {})
    if not (r and r.get("janela")):
        abrir(url)                                                 # aberto pelo run.bat, sem janela propria: mostra o painel
    return None


class Motor:
    """Carrega e liga o app.py em segundo plano e, uma vez por segundo, tira um retrato do que a janela mostra."""

    def __init__(self, abrir_painel=True):
        self.app, self.srv, self.url = None, None, endereco()[2]
        self.abrir_painel = abrir_painel
        self.fase, self.erro, self.sair = "Preparando a análise…", None, False
        self.retrato, self.avisos = None, queue.Queue()
        self.mostrar = threading.Event()

    def comeca(self):
        threading.Thread(target=self._liga, name="programa", daemon=True).start()

    def _liga(self):
        try:
            host, porta, url = endereco()
            if not porta_livre(host, porta):
                self.erro = ja_aberto(url)
                self.sair = self.erro is None
                return
            sys.path.insert(0, ROOT)
            os.chdir(ROOT)
            import app
            try:
                self.srv = app.Servidor((host, porta), app.Handler)
            except OSError:                                        # outra copia abriu enquanto esta carregava
                self.erro = ja_aberto(url)
                self.sair = self.erro is None
                return
            self.fase = "Ligando a análise e a voz…"
            app.JANELA[:] = [self._mostra]
            app.ASSISTENTE.avisos.append(self.avisos.put)
            app.liga()
            threading.Thread(target=self.srv.serve_forever, name="servidor", daemon=True).start()
            print("Gold TFM %s em %s" % (app.VERSION, url))
            self.app = app
            if self.abrir_painel:
                webbrowser.open(url)
            self._acompanha()
        except BaseException as e:  # noqa: BLE001 - sem janela preta, um erro calado deixaria o usuario sem resposta
            traceback.print_exc()
            self.erro = "O programa não conseguiu abrir: %s: %s" % (e.__class__.__name__, str(e)[:200])

    def _mostra(self):
        self.mostrar.set()
        return True

    def _acompanha(self):
        while True:
            try:
                self.retrato = {"saude": self.app.LEITURA.summary(time.time()), "ia": self.app.ASSISTENTE.estado(), "hora": time.time()}
            except Exception as e:  # noqa: BLE001 - a janela diz que perdeu o contato, em vez de repetir um estado velho
                self.app.note_error("janela do programa", e)
            time.sleep(1)

    def manda(self, funcao, *args):
        """Executa um comando do assistente fora da janela (preparar a voz pode levar alguns segundos)."""
        def roda():
            try:
                funcao(*args)
            except Exception as e:  # noqa: BLE001
                self.app.note_error("comando da janela", e)
        threading.Thread(target=roda, daemon=True).start()


# ------------------------------------------------------------------ textos

def hora(t):
    q = time.localtime(t)
    return time.strftime("%H:%M" if q[:3] == time.localtime()[:3] else "%d/%m %H:%M", q)


def situacao(ia):
    """-> (palavra do estado, tom)"""
    if ia["estado"] == "silenciado":
        return ("Silenciado até " + hora(ia["silencio_ate"]) if ia["silencio_ate"] > 0 else "Silenciado"), "aviso"
    if ia["estado"] == "pausado":
        return "Pausado", "aviso"
    return ("Ativo", "ok") if any(s["disponivel"] and (s["sons"] or s["voz"]) for s in ia["saidas"]) else ("Sem saída de som", "falha")


def quem_fala(ia):
    if ia["estado"] != "ativo":
        return "Ninguém agora: %s" % ("Modo Silencioso" if ia["estado"] == "silenciado" else "comunicações pausadas")
    nome = next((s["nome"] for s in ia["saidas"] if s["id"] == ia["fala_por"]), None)
    if nome:
        return nome
    return "Só sinais sonoros" if any(s["disponivel"] and s["sons"] for s in ia["saidas"]) else "Ninguém: sem saída de som"


def comunicacao(ia):
    """-> (titulo, texto) da mensagem que esta sendo dita ou da ultima."""
    u = ia["ultima"]
    if ia["falando"]:
        return "Falando agora: " + ia["falando"]["titulo"], (u or {}).get("texto") or ""
    if not u:
        return "Nenhuma comunicação desde que o programa abriu", ""
    return "%s  %s" % (hora(u["hora"]), u["titulo"]), u["texto"] or "Só o sinal sonoro."


def evento(ia):
    e = ia["ultimo_evento"]
    if not e:
        return "Nenhum evento relevante até agora", ""
    return "%s  %s" % (hora(e["time"]), e["title"]), PRIORIDADE.get(e["prioridade"], "")


def cabe(mede, texto, largura, linhas):
    """Quebra o texto na largura e, se passar do numero de linhas, termina com reticencias."""
    fora, atual, palavras = [], "", texto.split()
    for i, p in enumerate(palavras):
        junto = (atual + " " + p).strip()
        if atual and mede(junto) > largura:
            if len(fora) == linhas - 1:
                while atual and mede(atual + "…") > largura:
                    atual = atual.rsplit(" ", 1)[0] if " " in atual else atual[:-1]
                return "\n".join(fora + [atual.rstrip(" .,;:") + "…"])
            fora.append(atual)
            atual = p
        else:
            atual = junto
    return "\n".join(fora + ([atual] if atual else []))


# ------------------------------------------------------------------ janela

class Janela:
    LARGURA = 440

    def __init__(self, tk, tkfont, motor):
        self.tk, self.motor = tk, motor
        r = self.r = tk.Tk(className="GoldTFM")
        r.withdraw()
        r.title("Gold TFM")
        r.configure(bg=AZUL)
        tela = area_util(r)                                        # em tela baixa com letras grandes, reduz ate a janela caber inteira
        self.k = max(1.0, min(r.winfo_fpixels("1i") / 96.0, (tela[3] - tela[1]) / 700.0))
        familia = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
        self.f = {nome: tkfont.Font(root=r, family=familia, size=-self.px(t), weight="bold" if forte else "normal")
                  for nome, t, forte in (("n", 13, False), ("nb", 13, True), ("p", 12, False), ("pb", 12, True), ("t", 14, True))}
        escala = next((e for e in (100, 125, 150) if self.k * 100 <= e + 5), 200)
        self.logo = tk.PhotoImage(master=r, file=os.path.join(MARCA, "janela_%d.png" % escala))
        self.simbolo = tk.PhotoImage(master=r, file=os.path.join(MARCA, "cartao_%d.png" % escala))
        self._icone()
        r.resizable(False, False)
        r.protocol("WM_DELETE_WINDOW", self.pergunta_fechar)
        self.visto, self.passo, self.cartao, self.tela, self.ultimo_erro = None, 0, None, None, None
        self.abertura()
        self._centraliza()
        r.deiconify()
        self.anda()

    def px(self, v):
        return int(round(v * self.k))

    def _icone(self):
        ico = os.path.join(ROOT, "static", "GoldTFM.ico")
        try:
            if os.name == "nt":
                self.r.iconbitmap(default=ico)
                return
        except self.tk.TclError:
            pass
        self._ic = self.tk.PhotoImage(master=self.r, file=os.path.join(ROOT, "static", "icon-192.png"))
        self.r.iconphoto(True, self._ic)

    def _centraliza(self):
        r = self.r
        r.update_idletasks()
        w, h = r.winfo_reqwidth(), r.winfo_reqheight()
        r.geometry("+%d+%d" % (max(0, (r.winfo_screenwidth() - w) // 2), max(0, (r.winfo_screenheight() - h) // 3)))

    def _nova(self):
        """Troca o conteudo da janela inteira, sempre com a mesma largura."""
        if self.tela is not None:
            self.tela.destroy()
        self.tela = self.tk.Frame(self.r, bg=AZUL)
        self.tela.pack(fill="both", expand=True)
        self.tk.Frame(self.tela, bg=AZUL, width=self.px(self.LARGURA), height=1).pack()
        return self.tela

    def texto(self, pai, texto="", fonte="n", cor=TEXTO, fundo=AZUL, **kw):
        return self.tk.Label(pai, text=texto, font=self.f[fonte], fg=cor, bg=fundo, bd=0, padx=0, pady=0, justify="left", anchor="w", **kw)

    def botao(self, pai, texto, acao, cheio=False, fundo=AZUL):
        cores = dict(bg=OURO, fg=AZUL, activebackground="#ebc873", activeforeground=AZUL) if cheio else \
            dict(bg=CAIXA, fg=CLARO, activebackground=LINHA, activeforeground=CLARO)
        return self.tk.Button(pai, text=texto, command=acao, font=self.f["pb" if cheio else "p"], relief="flat", bd=0, cursor="hand2",
                              padx=self.px(11), pady=self.px(6), highlightthickness=self.px(1), highlightbackground=OURO if cheio else LINHA,
                              highlightcolor=CLARO, takefocus=1, **cores)

    # -------------------------------------------------------------- telas

    def abertura(self):
        t = self._nova()
        self.modo = "abertura"
        self.tk.Label(t, image=self.logo, bg=AZUL, bd=0).pack(pady=(self.px(48), self.px(20)))
        self.fio = self.tk.Canvas(t, width=self.px(240), height=self.px(2), bg=LINHA, bd=0, highlightthickness=0)
        self.fio.pack()
        self.trilho = self.fio.create_rectangle(0, 0, 0, self.px(3), fill=OURO, width=0)
        self.lb_fase = self.texto(t, self.motor.fase, "p", ARDOSIA)
        self.lb_fase.pack(pady=(self.px(16), self.px(40)))
        self.texto(t, "CANCIAN Intelligence Core", "p", ARDOSIA).pack(pady=(0, self.px(18)))

    def falha(self, mensagem):
        t = self._nova()
        self.modo = "falha"
        m = self.px(24)
        self.tk.Label(t, image=self.logo, bg=AZUL, bd=0).pack(pady=(self.px(24), self.px(14)))
        largura = self.px(self.LARGURA) - 2 * m
        self.texto(t, "O Gold TFM não abriu", "t", CLARO).pack(anchor="w", padx=m)
        self.texto(t, mensagem, wraplength=largura).pack(anchor="w", padx=m, pady=(self.px(8), 0))
        self.texto(t, "Os detalhes estão em " + LOG, "p", ARDOSIA, wraplength=largura).pack(anchor="w", padx=m, pady=(self.px(8), self.px(16)))
        b = self.tk.Frame(t, bg=AZUL)
        b.pack(anchor="w", padx=m, pady=(0, self.px(24)))
        self.botao(b, "Fechar", self.r.destroy, True).pack(side="left")

    def painel(self):
        tk, m = self.tk, self.px(20)
        t = self._nova()
        self.modo = "painel"
        largura = self.largura = self.px(self.LARGURA) - 2 * m
        tk.Label(t, image=self.logo, bg=AZUL, bd=0).pack(pady=(self.px(10), self.px(4)))
        tk.Frame(t, bg=OURO, height=self.px(2)).pack(fill="x")
        linha = tk.Frame(t, bg=AZUL)
        linha.pack(fill="x", padx=m, pady=(self.px(12), self.px(8)))
        self.pt_saude = self.texto(linha, "●", "p", ARDOSIA)
        self.pt_saude.pack(side="left", padx=(0, self.px(7)))
        self.lb_saude = self.texto(linha, "Verificando…", "nb", ARDOSIA)
        self.lb_saude.pack(side="left")

        c = tk.Frame(t, bg=CAIXA, highlightthickness=self.px(1), highlightbackground=LINHA, highlightcolor=LINHA)
        c.pack(fill="x", padx=m)
        d = self.px(14)
        self.dentro = largura - 2 * d
        alto = tk.Frame(c, bg=CAIXA)
        alto.pack(fill="x", padx=d, pady=(self.px(12), self.px(6)))
        self.texto(alto, "CANCIAN", "nb", OURO, CAIXA).pack(side="left")
        self.texto(alto, " Voice Assistant", "nb", CLARO, CAIXA).pack(side="left")
        self.lb_estado = self.texto(alto, "", "pb", ARDOSIA, CAIXA)
        self.lb_estado.pack(side="right")
        ia = tk.Frame(c, bg=CAIXA)
        ia.pack(fill="x", padx=d, pady=(0, self.px(8)))
        self.ondas = tk.Canvas(ia, width=self.px(22), height=self.px(14), bg=CAIXA, bd=0, highlightthickness=0)
        self.ondas.pack(side="left", padx=(0, self.px(8)))
        self.barras = [self.ondas.create_rectangle(0, 0, 0, 0, fill=ARDOSIA, width=0) for _ in range(4)]
        self.lb_ia = self.texto(ia, "", "p", TEXTO, CAIXA)
        self.lb_ia.pack(side="left")
        self.campos = {}
        for chave, nome, linhas in (("com", "Última comunicação", 5), ("ev", "Último evento", 3), ("quem", "Quem fala", 1)):
            tk.Frame(c, bg=LINHA, height=1).pack(fill="x", padx=d)
            q = tk.Frame(c, bg=CAIXA)
            q.pack(fill="x", padx=d, pady=self.px(8))
            self.texto(q, nome, "p", ARDOSIA, CAIXA).pack(anchor="w")
            a = self.texto(q, "", "pb" if linhas > 1 else "p", CLARO, CAIXA)
            a.pack(anchor="w", pady=(self.px(2), 0))
            b = None
            if linhas > 1:
                b = self.texto(q, "", "p", TEXTO, CAIXA)
                b.pack(anchor="w", pady=(self.px(2), 0))
            self.campos[chave] = (a, b)

        self.botoes = tk.Frame(t, bg=AZUL)
        self.botoes.pack(fill="x", padx=m, pady=(self.px(14), 0))
        self.botao(self.botoes, "Abrir painel", self.abre, True).pack(side="left")
        self.bt_testar = self.botao(self.botoes, "Testar som e voz", self.testa)
        self.bt_testar.pack(side="right")
        self.bt_voz = self.botao(self.botoes, "Voz ligada", self.alterna_voz)
        self.bt_voz.pack(side="right", padx=(0, self.px(8)))
        s = self.silencio = tk.Frame(t, bg=AZUL)
        s.pack(fill="x", padx=m, pady=(self.px(12), 0))
        self.lb_sil = self.texto(s, "Modo Silencioso", "p", ARDOSIA)
        self.lb_sil.pack(side="left", padx=(0, self.px(8)))
        self.bt_sil = [self.botao(s, nome, lambda q=minutos: self.silencia(q)) for nome, minutos in SILENCIOS]
        self.bt_reativar = self.botao(s, "Reativar os sons e a voz", lambda: self.silencia(0), True)
        self.silencioso = None
        self.pe = self.texto(t, "São análises, não garantias. O programa não envia ordens.\nPode minimizar: a análise, os avisos e a voz continuam.\n"
                                "Versão %s" % versao(), "p", ARDOSIA, wraplength=largura)
        self.pe.pack(anchor="w", padx=m, pady=(self.px(14), self.px(16)))
        self.confirma = None

    def pergunta_fechar(self):
        """Fechar a janela encerra a analise: pergunta antes, sem travar o desligamento do Windows."""
        if self.modo != "painel":
            return self.encerra()
        if self.confirma is not None:
            return None
        t, m = self.tk, self.px(20)
        c = self.confirma = t.Frame(self.tela, bg=CAIXA, highlightthickness=self.px(1), highlightbackground=OURO, highlightcolor=OURO)
        c.pack(fill="x", padx=m, pady=self.px(14))
        d = self.px(14)
        self.texto(c, "Encerrar o Gold TFM?", "nb", CLARO, CAIXA).pack(anchor="w", padx=d, pady=(self.px(12), self.px(4)))
        self.texto(c, "A análise, os avisos e a voz param. Para continuar recebendo os avisos, só minimize.", "p", TEXTO, CAIXA,
                   wraplength=self.dentro).pack(anchor="w", padx=d)
        b = t.Frame(c, bg=CAIXA)
        b.pack(fill="x", padx=d, pady=(self.px(10), self.px(12)))
        mini = self.botao(b, "Minimizar", self.minimiza, True)
        mini.pack(side="left")
        self.botao(b, "Encerrar", self.encerra).pack(side="left", padx=self.px(8))
        self.botao(b, "Voltar", self.desiste).pack(side="left")
        mini.focus_set()
        self.pe.pack_forget()
        self.r.update_idletasks()
        sobra = self.r.winfo_rooty() + self.r.winfo_reqheight() - area_util(self.r)[3]
        if sobra > 0:                                              # a pergunta nunca fica embaixo da barra de tarefas
            self.r.geometry("+%d+%d" % (self.r.winfo_x(), max(0, self.r.winfo_y() - sobra)))
        return None

    def desiste(self):
        if self.confirma is not None:
            self.confirma.destroy()
            self.confirma = None
            self.pe.pack(anchor="w", padx=self.px(20), pady=(self.px(14), self.px(16)))

    def minimiza(self):
        self.desiste()
        self.r.iconify()

    def encerra(self):
        self.r.destroy()

    # -------------------------------------------------------------- comandos

    def abre(self):
        webbrowser.open(self.motor.url)

    def testa(self):
        self.motor.manda(self.motor.app.ASSISTENTE.testa, "oportunidade", True)

    def alterna_voz(self):
        ligada = bool(self.visto and self.visto["ia"]["config"]["voz"])
        self.motor.manda(self.motor.app.ASSISTENTE.configura, {"voz": not ligada})

    def silencia(self, minutos):
        self.motor.manda(self.motor.app.ASSISTENTE.silencia, minutos)

    # -------------------------------------------------------------- rotina

    def anda(self):
        """Quatro vezes por segundo. Um erro ao desenhar vai para o registro e a janela continua andando."""
        if self.motor.sair:
            return self.r.destroy()
        try:
            self.quadro()
        except Exception as e:  # noqa: BLE001
            if str(e) != self.ultimo_erro:
                self.ultimo_erro = str(e)
                traceback.print_exc()
        self.r.after(250, self.anda)
        return None

    def quadro(self):
        """Troca de tela, animacoes, avisos e o retrato mais recente."""
        self.passo += 1
        mo = self.motor
        if self.modo == "abertura":
            largo, trecho = self.px(240), self.px(90)
            x = (self.passo * self.px(26)) % (largo + trecho) - trecho
            self.fio.coords(self.trilho, max(0, x), 0, min(largo, x + trecho), self.px(3))
            self.lb_fase.configure(text=mo.fase)
            if mo.erro:
                self.falha(mo.erro)
            elif mo.retrato:
                self.painel()
        if self.modo == "painel":
            self.mostra_retrato(mo.retrato)
        if mo.mostrar.is_set():
            mo.mostrar.clear()
            self.para_frente()
        self.mostra_avisos()

    def para_frente(self):
        self.r.deiconify()
        self.r.lift()
        self.r.focus_force()

    def _troca(self, rotulo, texto, cor=None):
        """So mexe no que mudou: a janela nao pisca."""
        if rotulo.cget("text") != texto:
            rotulo.configure(text=texto)
        if cor and str(rotulo.cget("fg")) != cor:
            rotulo.configure(fg=cor)

    def mostra_retrato(self, x):
        ia, velho = x["ia"], time.time() - x["hora"] > 10
        analisa = ia["analise"]["estado"] == "analisando" and not velho
        for i, b in enumerate(self.barras):                        # as barras so se mexem com a analise medida ha pouco
            alto = self.px((4, 9, 13, 7)[(i + self.passo) % 4] if analisa else 3)
            base, larg = self.px(14), self.px(3)
            self.ondas.coords(b, i * self.px(6), base - alto, i * self.px(6) + larg, base)
            self.ondas.itemconfigure(b, fill=OURO if analisa else ARDOSIA)
        if x is self.visto and not velho:
            return
        self.visto = x
        s = x["saude"]
        cor = VERMELHO if velho else TOM.get(s["code"], ARDOSIA)
        self._troca(self.pt_saude, "●", cor)
        self._troca(self.lb_saude, cabe(self.f["nb"].measure, "O programa não respondeu nos últimos segundos" if velho else s["text"], self.largura - self.px(20), 2),
                    cor)
        palavra, tom = situacao(ia)
        self._troca(self.lb_estado, "● " + palavra, TOM[tom])
        self._troca(self.lb_ia, cabe(self.f["p"].measure, ia["analise"]["texto"], self.dentro - self.px(30), 2))
        for chave, (titulo, resto), linhas in (("com", comunicacao(ia), 4), ("ev", evento(ia), 1)):
            a, b = self.campos[chave]
            self._troca(a, cabe(self.f["pb"].measure, titulo, self.dentro, 2))
            self._troca(b, cabe(self.f["p"].measure, resto, self.dentro, linhas))
            if resto and not b.winfo_manager():
                b.pack(anchor="w", pady=(self.px(2), 0))
            elif not resto and b.winfo_manager():
                b.pack_forget()
        self._troca(self.campos["quem"][0], quem_fala(ia))
        self._troca(self.bt_voz, "Voz ligada" if ia["config"]["voz"] else "Voz desligada", CLARO if ia["config"]["voz"] else OURO)
        mudo = ia["estado"] == "silenciado"
        if mudo != self.silencioso:
            self.silencioso = mudo
            for b in self.bt_sil + [self.bt_reativar]:
                b.pack_forget()
            for b in [self.bt_reativar] if mudo else self.bt_sil:
                b.pack(side="left", padx=(0, self.px(6)))

    # -------------------------------------------------------------- aviso no canto da tela

    def mostra_avisos(self):
        novo = None
        while True:                                                # se chegarem varios juntos, vale o mais recente
            try:
                novo = self.motor.avisos.get_nowait()
            except queue.Empty:
                break
        if novo:
            if self.cartao:
                self.cartao.fecha()
            self.cartao = Cartao(self, novo)
        elif self.cartao and self.cartao.venceu():
            self.cartao.fecha()
            self.cartao = None


def area_util(raiz):
    """Parte da tela que a barra de tarefas deixa livre: (x, y, x2, y2)."""
    if os.name == "nt":
        try:
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):       # SPI_GETWORKAREA
                return r.left, r.top, r.right, r.bottom
        except (AttributeError, OSError, ImportError):
            pass
    return 0, 0, raiz.winfo_screenwidth(), raiz.winfo_screenheight() - 48


class Cartao:
    """Aviso pequeno no canto de baixo da tela: nao toma o teclado, some sozinho e se desliga nos Ajustes do painel.

    Os cliques so valem depois de um instante, para um clique que ja estava a caminho de outro programa nao abrir nada."""

    def __init__(self, janela, row):
        import mt5bridge
        import nucleo
        tk, px, f = janela.tk, janela.px, janela.f
        self.janela, self.nasceu, self.dentro = janela, time.time(), False
        self.dura = 20 if row["prioridade"] == "critica" else 12
        w = self.w = tk.Toplevel(janela.r, bg=LINHA)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        largura = px(330)
        tk.Frame(w, bg=FAIXA.get(row["tipo"], ARDOSIA), width=px(4)).pack(side="left", fill="y", pady=1, padx=(1, 0))
        c = tk.Frame(w, bg=AZUL)
        c.pack(side="left", fill="both", expand=True, pady=1, padx=(0, 1))
        alto = tk.Frame(c, bg=AZUL)
        alto.pack(fill="x", padx=px(12), pady=(px(9), px(5)))
        tk.Label(alto, image=janela.simbolo, bg=AZUL, bd=0).pack(side="left", padx=(0, px(9)))
        nomes = tk.Frame(alto, bg=AZUL)
        nomes.pack(side="left")
        janela.texto(nomes, "CANCIAN", "pb", OURO).pack(anchor="w")
        janela.texto(nomes, "%s · %s · %s" % (nucleo.TIPOS.get(row["tipo"], "Aviso"), PRIORIDADE.get(row["prioridade"], "").lower(), hora(row["time"])),
                     "p", ARDOSIA).pack(anchor="w")
        x = janela.texto(alto, "×", "t", ARDOSIA, cursor="hand2", width=2)
        x.configure(anchor="center")
        x.pack(side="right", anchor="n")
        janela.texto(c, cabe(f["nb"].measure, row["title"], largura, 2), "nb", CLARO).pack(anchor="w", padx=px(12))
        linhas = [p + mt5bridge.continua(row[k]["texto"], 200) for k, p in (("confirma", "Confirma: "), ("invalida", "Invalida: "))
                  if (row.get(k) or {}).get("texto")]
        for q in linhas or [mt5bridge.detalhe(row)]:               # o que decide a leitura: a condicao que confirma e a que invalida
            janela.texto(c, cabe(f["p"].measure, q, largura, 2 if linhas else 3), "p", TEXTO).pack(anchor="w", padx=px(12), pady=(px(3), 0))
        ver = janela.texto(c, "Ver no painel", "pb", OURO, cursor="hand2")
        ver.pack(anchor="w", padx=px(12), pady=(px(6), px(10)))
        x.bind("<Button-1>", lambda _e: self.clique(self.fecha))
        ver.bind("<Button-1>", lambda _e: self.clique(self.abre))
        w.bind("<Enter>", lambda _e: setattr(self, "dentro", True))
        w.bind("<Leave>", lambda _e: setattr(self, "dentro", False))
        w.update_idletasks()
        x1, _y1, x2, y2 = area_util(janela.r)
        w.geometry("+%d+%d" % (max(x1, x2 - w.winfo_reqwidth() - px(16)), y2 - w.winfo_reqheight() - px(16)))
        w.deiconify()

    def clique(self, acao):
        if time.time() - self.nasceu > 0.7:
            acao()

    def abre(self):
        self.fecha()
        self.janela.abre()

    def venceu(self):
        return not self.dentro and time.time() - self.nasceu > self.dura

    def fecha(self):
        if self.w is not None:
            self.w.destroy()
            self.w = None


# ------------------------------------------------------------------ inicio

def prepara_windows():
    """Identidade e nitidez da janela no Windows. Precisa vir antes de qualquer janela."""
    if os.name != "nt":
        return
    for chama in (lambda: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_WINDOWS),
                  lambda: ctypes.windll.shcore.SetProcessDpiAwareness(1)):
        try:
            chama()
        except (AttributeError, OSError):
            pass


def abre_console():
    """Sem como desenhar a janela (um Python sem o Tk, por exemplo), abre o run.bat: a janela preta mostra as mensagens e pode ser
    fechada. Sem isso o programa ficaria ligado sem nada na tela. -> abriu?"""
    bat = os.path.join(ROOT, "run.bat")
    if os.name != "nt" or not os.path.isfile(bat):
        return False
    try:
        os.startfile(bat)
        return True
    except OSError:
        traceback.print_exc()
        return False


def sem_janela(motor):
    """Nem a janela nem o run.bat abriram: o programa continua, pelo painel, ate ser encerrado no Gerenciador de Tarefas."""
    while not motor.sair and not motor.erro:
        time.sleep(1)
    if motor.erro and os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, motor.erro, "Gold TFM", 0x10)


def main():
    if sys.stdout is None or os.environ.get("GOLD_TFM_LOG") == "1":
        abre_registro()
    prepara_windows()
    try:
        import tkinter as tk
        import tkinter.font as tkfont
    except ImportError:                                            # Python sem o Tk: o mesmo programa, sem a janela
        traceback.print_exc()
        if abre_console():
            return None
        import app
        return app.main()
    motor = Motor(os.environ.get("OPEN_BROWSER", "1") != "0")
    motor.comeca()
    try:
        Janela(tk, tkfont, motor).r.mainloop()
    except Exception:  # noqa: BLE001 - sem conseguir desenhar a janela, a analise segue pelo run.bat ou so pelo painel
        traceback.print_exc()
        if abre_console():
            os._exit(0)                                            # solta a porta para o programa do run.bat
        sem_janela(motor)
    print("Encerrado em %s" % time.strftime("%H:%M:%S"))
    if motor.app is None:                                          # fechada durante a abertura
        os._exit(0)
    return motor.app.encerra()


if __name__ == "__main__":
    main()
