"""Falas em portugues, sinais sonoros e montagem do audio (sem rede e sem alto-falante; a voz neural e imitada).

    python tests/test_voz.py
"""
import io
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import wave

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)
import falas  # noqa: E402
import instalar_voz  # noqa: E402
import sons  # noqa: E402
import voz  # noqa: E402

TR = {"side": "bear_trap", "level_label": "PDL / Ásia mín", "kind": "sweep"}
CODIGOS = ["estrutura", "tempo_maior", "zona", "evidencia", "faixa", "noticias"]


def todas():
    """Uma frase de cada tipo, completa e curta, dos dois lados."""
    out = []
    for d, tr in ((1, TR), (-1, {"side": "bull_trap", "level_label": "EQH", "kind": "fakeout"})):
        for curta in (False, True):
            z = {"lo": 3990.0, "hi": 3994.0, "kind": "FVG"}
            out += [falas.formacao(tr, "15m", d, 4016.2, 4002.0, curta=curta), falas.oportunidade(tr, "15m", d, CODIGOS, 4016.2, 4002.0, curta=curta),
                    falas.reteste(tr, "5m", d, CODIGOS, 4010.0, 4012.0, 4002.0, curta=curta), falas.zona("1h", d, z, CODIGOS, True, curta=curta),
                    falas.zona("1h", d, z, CODIGOS, False, curta=curta),
                    falas.confirmacao(tr, "1h", d, CODIGOS, 8, 10, 4016.2, 4002.0, True, curta=curta),
                    falas.confirmacao(tr, "1h", d, CODIGOS, 8, 10, 4016.2, 4002.0, False, curta=curta),
                    falas.incompleta("15m", d, 4016.2, ["noticias", "tempo_maior"], curta=curta)]
        out += [falas.invalidado("15m", d, 4002.0, True), falas.expirado("5m", d), falas.alvo_atingido("1h", d, 4050.0),
                falas.estrutura("1h", d, 4020.0), falas.estrutura("15m", d, 4020.0, True), falas.volatilidade("5m", d, 4.3),
                falas.volatilidade_macro(d, 3.4, 0.6), falas.noticia("Inflação dos EUA (CPI) abaixo do esperado", d),
                falas.macro("dxy", "Dólar (índice DXY)", d > 0, -d), falas.macro("us10y", "Juro de 10 anos dos EUA", d > 0, -d)]
    out += [falas.evento(["Core CPI m/m", "Unemployment Claims"], 9), falas.evento(["Algo sem traducao"], 1), falas.TESTE]
    return out + [falas.conexao(f) for f in ("voltou", "sem_ticks", "sem_servidor", "desconectado")]


def test_numeros_por_extenso():
    casos = {0: "zero", 7: "sete", 14: "quatorze", 21: "vinte e um", 100: "cem", 101: "cento e um", 342: "trezentos e quarenta e dois", 1000: "mil",
             1001: "mil e um", 2100: "dois mil e cem", 4016: "quatro mil e dezesseis", 4200: "quatro mil e duzentos",
             4230: "quatro mil duzentos e trinta", 12345: "doze mil trezentos e quarenta e cinco"}
    for n, texto in casos.items():
        assert falas.extenso(n) == texto, (n, falas.extenso(n))
    assert falas.preco(4015.6) == "quatro mil e dezesseis" and falas.decimal(2.5) == "dois vírgula cinco" and falas.decimal(3.0) == "três"
    assert falas.minutos(1) == "um minuto" and falas.minutos(2) == "dois minutos" and falas.minutos(15) == "quinze minutos"


def test_frases_no_tom_e_no_tamanho_pedidos():
    """Comecam pela marca, sem siglas nem numeros em algarismo, sem promessa, e curtas."""
    proibido = re.compile(r"\d|%|\b(CHOCH|BOS|FVG|ATR|RSI|EMA|PDL|PDH|EQH|EQL|DXY|EUA|CPI|FOMC|OB)\b|lucro|garant|certeza|compre |venda agora|\s{2,}|\(|:\s*\.", re.I)
    for f in todas():
        assert f.startswith("Cancian. "), f
        assert not proibido.search(f), (proibido.search(f).group(0), f)
        assert f.endswith(".") and ".." not in f and " ." not in f and " ," not in f, f
        assert len(f.split()) <= 52, (len(f.split()), f)
    assert len(set(todas())) >= 50


def test_os_cinco_elementos_da_explicacao():
    """1) situacao 2) direcao 3) fundamento 4) o que falta 5) o que invalida."""
    f = falas.oportunidade(TR, "15m", 1, CODIGOS, 4016.2, 4002.0)
    for parte in ("Possível oportunidade compradora", "gráfico de quinze minutos", "Varredura da mínima do dia anterior",
                  "estrutura e tempo maior de alta", "Confirma com fechamento acima de quatro mil e dezesseis", "Invalida abaixo de quatro mil e dois"):
        assert parte in f, (parte, f)
    v = falas.oportunidade({"side": "bull_trap", "level_label": "EQH", "kind": "fakeout"}, "15m", -1, CODIGOS, 4000.0, 4016.0)
    assert "vendedora" in v and "Falso rompimento de uma região de topos iguais" in v and "abaixo de quatro mil" in v and "Invalida acima de" in v
    # so entra o que foi medido: sem codigos, nenhum fundamento e inventado
    vazio = falas.oportunidade(TR, "15m", 1, [], 4016.2, 4002.0)
    assert "com " not in vazio.split("Confirma")[0]
    assert falas.fundamentos([], 1) == [] and falas.pendencias([]) == []


def test_situacao_segue_a_leitura():
    base = {"summary": {"trend": {"dir": 1}}, "blockers": [], "scenarios": [{"id": "buy", "points": 3}, {"id": "sell", "points": 2}]}
    assert "Mercado sem confirmação operacional neste momento" in falas.situacao(base, "15m")
    alta = dict(base, scenarios=[{"id": "buy", "points": 9, "max": 10, "prevails": True}, {"id": "sell", "points": 1}])
    assert "O cenário comprador está confirmado, com nove de dez critérios" in falas.situacao(alta, "15m")
    andando = dict(base, scenarios=[{"id": "buy", "points": 2}, {"id": "sell", "points": 6, "max": 10, "state": "aguardando"}])
    assert "cenário vendedor está em observação" in falas.situacao(andando, "15m") and "ainda sem confirmação" in falas.situacao(andando, "15m")
    assert "Sem preços atuais" in falas.situacao(base, "15m", usavel=False) and "Sem preços atuais" in falas.situacao(None, "15m")
    assert "O mercado está fechado" in falas.situacao(dict(base, blockers=[{"kind": "fechado"}]), "15m")
    assert "evento de alto impacto" in falas.situacao(dict(alta, blockers=[{"kind": "evento"}]), "15m")


def test_agenda_traduzida():
    assert falas.nome_evento("Core CPI m/m") == "a inflação ao consumidor" and falas.nome_evento("Non-Farm Employment Change") == "a criação de empregos, o payroll"
    assert falas.nome_evento("ADP Non-Farm Employment Change") == "a criação de empregos no setor privado"
    assert falas.nome_evento("Leilão qualquer") is None
    f = falas.evento(["CPI m/m", "Core CPI m/m", "Federal Funds Rate"], 10)
    assert "Em dez minutos" in f and f.count("inflação ao consumidor") == 1 and "decisão de juros do Fed" in f


def test_sinais_distintos_e_discretos():
    nomes = ("atencao", "oportunidade", "confirmacao", "risco", "critico", "info")
    vistos = {}
    for n in nomes:
        am, taxa = sons.le_wav(os.path.join(sons.PASTA, n + ".wav"))
        assert taxa == 22050 and len(am) > 1000
        pico = max(abs(v) for v in am) / 32767.0
        assert 0.1 < pico < 0.7, (n, pico)                     # audivel, sem estourar
        assert abs(am[0]) < 400 and abs(am[-1]) < 400, n       # sem estalo no comeco nem no fim
        assert len(am) / taxa < 2.0, n
        vistos[n] = bytes(struct.pack("<%dh" % len(am), *[int(v) for v in am]))
    assert len(set(vistos.values())) == len(nomes)


def test_junta_sinal_e_fala_em_um_arquivo_so():
    sinal, fala = [10000] * 22050, [20000, -20000] * 11025
    am = voz.junta(sinal, fala, 100)
    assert len(am) == int(0.95 * 22050) + int(0.25 * 22050) + 22050
    assert max(abs(v) for v in am) <= 32767 and max(abs(v) for v in am[-22050:]) == int(0.85 * 32767)
    meio, mudo = voz.junta(sinal, fala, 50), voz.junta(sinal, fala, 0)
    assert 0.2 < max(meio) / max(am) < 0.5 and max(mudo) == 0                             # volume
    assert voz.junta(None, fala, 100) and len(voz.junta(sinal, None, 100)) == 22050
    w = wave.open(io.BytesIO(sons.em_wav(am)))
    assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 22050)       # formato que o MetaTrader 5 toca


IMITA = r'''
import json, sys, wave, os, time
modo = sys.argv[1]
sys.stdout.write(json.dumps({"id": 0, "ok": True}) + "\n"); sys.stdout.flush()
for linha in sys.stdin:
    p = json.loads(linha)
    if modo == "morre": sys.exit(1)
    if modo == "trava": time.sleep(60)
    if modo == "recusa":
        print(json.dumps({"id": p["id"], "ok": False, "erro": "texto recusado"})); sys.stdout.flush(); continue
    with wave.open(p["saida"], "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\x00\x10" * 22050)
    print("linha solta da biblioteca")
    print(json.dumps({"id": p["id"], "ok": True, "segundos": 1.0, "texto": p["texto"]})); sys.stdout.flush()
'''


class Casa:
    """Pasta do programa com as vozes 'instaladas' (arquivos vazios) e o processo de voz imitado."""

    def __init__(self, modo="fala", vozes=("faber", "cadu"), limite=25.0):
        self.raiz = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.raiz, ".voz", "modelos"))
        for v in vozes:
            for fim in ("", ".json"):
                open(os.path.join(self.raiz, ".voz", "modelos", voz.VOZES[v]["arquivo"] + fim), "w").close()
        script = os.path.join(self.raiz, "imita.py")
        with open(script, "w") as f:
            f.write(IMITA)
        self.neural = voz.Neural(self.raiz, comando=[sys.executable, script, modo], limite=limite)
        self.erros = []
        self.voz = voz.Voz(self.raiz, neural=self.neural, windows=voz.VozWindows(self.raiz), erro=lambda onde, e: self.erros.append(str(e)))

    def fecha(self):
        self.neural.encerra()
        shutil.rmtree(self.raiz, ignore_errors=True)


def test_voz_neural_gera_uma_vez_e_reaproveita():
    c = Casa()
    r = c.voz.monta("oportunidade", "Cancian. Ação e coração.", "faber", 1.0, 70)
    assert r["motor"] == "faber" and r["falou"] and r["segundos"] > 1.5 and c.erros == []
    n, pasta = c.neural.numero, os.path.join(c.raiz, "audio")
    assert c.voz.monta("risco", "Cancian. Ação e coração.", "faber", 1.0, 30)["falou"] and c.neural.numero == n          # do cache
    assert c.voz.monta("risco", "Cancian. Ação e coração.", "faber", 1.2, 30)["falou"] and c.neural.numero == n + 1      # outra velocidade
    for i in range(voz.GUARDA + 8):
        c.voz.narra("frase %d" % i)
    assert len([x for x in os.listdir(pasta) if x.startswith("fala_")]) <= voz.GUARDA + 1                                # a pasta nao cresce sem fim
    c.neural.uso = time.monotonic() - 3600
    c.neural.descansa()
    assert c.neural.proc is None                                                                                         # parado: libera a memoria
    assert c.voz.monta(None, "de novo", "faber")["falou"]
    c.fecha()


def test_voz_neural_com_defeito_nao_para_o_programa():
    for modo in ("morre", "recusa", "trava"):
        c = Casa(modo, limite=0.6)
        t0 = time.time()
        r = c.voz.monta("risco", "Cancian. Teste.", "faber", 1.0, 100)
        assert not r["falou"] and r["motor"] is None and r["segundos"] > 0.5, modo            # sai so o sinal
        assert c.voz.ultimo_erro and c.erros and time.time() - t0 < 20, modo
        c.fecha()
    c = Casa(vozes=())
    assert c.voz.motor("faber") is None and not c.voz.monta("info", "x")["falou"] and c.erros == []       # sem voz instalada nao e erro
    c.fecha()
    c = Casa(vozes=("cadu",))
    assert c.voz.motor("faber") == "cadu" and c.voz.motor("windows") == "cadu"                 # a escolhida falta: usa a que existe
    assert [(v["id"], v["pronta"]) for v in c.voz.lista()] == [("faber", False), ("cadu", True), ("windows", False)]
    c.fecha()


def test_voz_do_windows():
    raiz = tempfile.mkdtemp()
    w = voz.VozWindows(raiz, powershell="powershell-falso")
    pedidos = []

    class R:
        def __init__(self, codigo, saida=b""):
            self.returncode, self.stdout = codigo, saida

    def roda(*args, limite=25):
        pedidos.append(args)
        if args[0] == "-Listar":
            return R(0, "Microsoft Maria Desktop\r\n".encode())
        with open(args[1], encoding="utf-8") as f:
            assert "coração" in f.read()
        shutil.copy(os.path.join(sons.PASTA, "info.wav"), args[3])
        return R(0)
    w._roda = roda
    v = voz.Voz(raiz, windows=w)
    assert v.motor("faber") is None and w.confere() == ["Microsoft Maria Desktop"] and v.motor("faber") == "windows"
    r = v.monta("atencao", "Cancian. Do coração.", "faber", 1.2, 70)
    assert r["motor"] == "windows" and pedidos[-1][-1] == "2" and v.lista()[-1]["nome"] == "Voz do Windows (Microsoft Maria Desktop)"
    w._roda = lambda *a, limite=25: R(1, b"falhou")
    assert not v.monta("atencao", "Outra frase do coração.")["falou"] and v.motor("faber") is None       # nao insiste na voz que falhou
    shutil.rmtree(raiz)
    with open(os.path.join(RAIZ, "voz_windows.ps1"), "rb") as f:
        cru = f.read()
    assert cru.startswith(b"\xef\xbb\xbf") and b"\r\n" in cru and b"\n" not in cru.replace(b"\r\n", b"")  # o PowerShell do Windows le os acentos


def test_alto_falante():
    class Api:
        SND_FILENAME, SND_ASYNC, SND_NODEFAULT = 0x20000, 1, 2

        def __init__(self):
            self.chamadas = []

        def PlaySound(self, som, flags):  # noqa: N802
            if som is not None:
                assert os.path.isfile(som)
            self.chamadas.append((som, flags))
    pasta, api = tempfile.mkdtemp(), Api()
    a = voz.AltoFalante(pasta, winsound=api)
    assert a.disponivel() and a.toca(b"RIFF1") and a.toca(b"RIFF2")
    tocados = [c[0] for c in api.chamadas if c[0]]
    assert len(set(tocados)) == 2 and all(c[1] == 0x20003 for c in api.chamadas if c[0])      # assincrono, sem o som padrao do Windows
    a.para()
    assert api.chamadas[-1] == (None, 0)

    def recusa(som, flags):
        raise RuntimeError("sem placa de som")
    api.PlaySound = recusa
    assert not a.toca(b"RIFF3") and "placa de som" in a.erro
    a.para()
    assert not voz.AltoFalante(pasta).disponivel() or os.name == "nt"
    shutil.rmtree(pasta)


def test_download_da_voz_e_conferido():
    raiz = tempfile.mkdtemp()
    baixados = []

    def ruim(url, destino):
        baixados.append(url)
        with open(destino, "wb") as f:
            f.write(b"pagina de erro")
    try:
        instalar_voz.modelo("faber", raiz, ruim)
        raise AssertionError("aceitou um arquivo errado")
    except RuntimeError as e:
        assert "diferente do esperado" in str(e)
    assert not os.path.exists(os.path.join(raiz, ".voz", "modelos", voz.VOZES["faber"]["arquivo"]))
    assert all(u.startswith("https://huggingface.co/rhasspy/piper-voices/") for u in baixados)
    shutil.rmtree(raiz)


def test_a_fala_nunca_sai_do_computador():
    """Os modulos de voz nao abrem conexao: so o instalador baixa a biblioteca e o arquivo da voz."""
    for nome in ("voz.py", "voz_local.py", "falas.py", "sons.py", "assistente.py", "nucleo.py"):
        with open(os.path.join(RAIZ, nome), encoding="utf-8") as f:
            s = f.read()
        assert not re.search(r"urllib|requests|socket|http\.client|https?://", s), nome
    with open(os.path.join(RAIZ, "requisitos_voz.txt"), encoding="utf-8") as f:
        assert "piper-tts==" in f.read()
    json.dumps(voz.VOZES)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print("%d testes passaram" % len(tests))
