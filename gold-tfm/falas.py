"""O que o CANCIAN Voice Assistant diz: frases curtas, em portugues, montadas so com o que foi medido.

Nenhum texto daqui e gerado por modelo de linguagem: cada frase e um molde preenchido com fatos da leitura (nivel
varrido, fechamento, criterios atendidos, preco de confirmacao e de invalidacao). O que nao foi medido nao e dito.

Texto falado e texto escrito sao coisas diferentes. Na voz: nada de siglas em ingles, preco arredondado para o dolar
e por extenso, no maximo tres fundamentos. O valor exato e a lista completa ficam na tela e no historico.
"""
import re

NOME = "Cancian"                  # como a marca e falada

# ------------------------------------------------------------------ numeros e nomes

UNID = ("zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito "
        "dezenove").split()
DEZ = "- - vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
CENT = "- cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos".split()


def extenso(n):
    """Numero inteiro por extenso (0 a 999.999)."""
    n = int(n)
    if n < 0:
        return "menos " + extenso(-n)
    if n < 20:
        return UNID[n]
    if n < 100:
        return DEZ[n // 10] + (" e " + UNID[n % 10] if n % 10 else "")
    if n == 100:
        return "cem"
    if n < 1000:
        return CENT[n // 100] + (" e " + extenso(n % 100) if n % 100 else "")
    mil, resto = divmod(n, 1000)
    texto = "mil" if mil == 1 else extenso(mil) + " mil"
    if not resto:
        return texto
    # "quatro mil e dezesseis", "quatro mil e duzentos", mas "quatro mil duzentos e trinta"
    return texto + (" e " if resto < 100 or resto % 100 == 0 else " ") + extenso(resto)


def preco(x):
    """Preco arredondado para o dolar, por extenso. O valor exato fica na tela."""
    return extenso(round(float(x)))


def decimal(x):
    """2.5 -> 'dois vírgula cinco'; 3.0 -> 'três' (uma casa)."""
    x = round(float(x), 1)
    inteiro, frac = int(abs(x)), int(round(abs(x) * 10)) % 10
    return ("menos " if x < 0 else "") + extenso(inteiro) + (" vírgula " + extenso(frac) if frac else "")


def minutos(n):
    n = max(1, int(n))
    return "um minuto" if n == 1 else "%s minutos" % ("dois" if n == 2 else extenso(n))


def lista(itens):
    itens = [x for x in itens if x]
    if len(itens) < 2:
        return "".join(itens)
    return "%s e %s" % (", ".join(itens[:-1]), itens[-1])


PERIODO = {"1m": "de um minuto", "5m": "de cinco minutos", "15m": "de quinze minutos", "1h": "de uma hora",
           "4h": "de quatro horas", "1d": "diário"}

# o nivel que foi varrido, com a preposicao: "abaixo da mínima do dia anterior"
NIVEL = {"PDH": "da máxima do dia anterior", "PDL": "da mínima do dia anterior", "PWH": "da máxima da semana passada",
         "PWL": "da mínima da semana passada", "Ásia máx": "da máxima da sessão asiática", "Ásia mín": "da mínima da sessão asiática",
         "EQH": "de uma região de topos iguais", "EQL": "de uma região de fundos iguais", "Topo": "de um topo relevante",
         "Fundo": "de um fundo relevante"}

# criterios do motor (scenario.score) ditos em voz alta, do mais para o menos importante
CRITERIO = ("tempo_maior", "zona", "evidencia", "rejeicao", "noticias", "faixa", "media", "espaco")


def periodo(tf):
    return "gráfico %s" % PERIODO.get(tf, tf)


def nivel(rotulo, lado):
    """'PDL / Ásia mín' -> 'da mínima do dia anterior'."""
    primeiro = str(rotulo or "").split(" / ")[0]
    return NIVEL.get(primeiro) or ("de um topo relevante" if lado == "above" else "de um fundo relevante")


def fundamentos(codigos, d, limite=3):
    """['estrutura', 'tempo_maior', 'zona'] -> 'a estrutura e o tempo maior de alta e uma região de demanda'."""
    codigos, out = list(codigos or []), []
    rumo = "alta" if d > 0 else "baixa"
    if "estrutura" in codigos and "tempo_maior" in codigos:
        out.append("estrutura e tempo maior de %s" % rumo)
    elif "estrutura" in codigos:
        out.append("estrutura de %s" % rumo)
    for c in CRITERIO:
        if c not in codigos or (c == "tempo_maior" and "estrutura" in codigos):
            continue
        out.append({"tempo_maior": "tempo maior de %s" % rumo,
                    "zona": "região de %s" % ("demanda" if d > 0 else "oferta"),
                    "evidencia": "rejeição forte na varredura",
                    "rejeicao": "pavio de rejeição",
                    "noticias": "notícias a favor",
                    "faixa": "preço em região de %s" % ("desconto" if d > 0 else "prêmio"),
                    "media": "preço %s da média de cinquenta períodos" % ("acima" if d > 0 else "abaixo"),
                    "espaco": "espaço até o próximo alvo"}[c])
    return out[:limite]


def pendencias(codigos, limite=2):
    """O que ainda falta para o conjunto de criterios fechar."""
    nome = {"estrutura": "a estrutura a favor", "tempo_maior": "o tempo maior a favor", "zona": "uma zona de interesse junto da entrada",
            "evidencia": "uma rejeição mais forte", "rejeicao": "um pavio de rejeição", "noticias": "as notícias a favor",
            "faixa": "um preço melhor na faixa", "media": "o preço do lado certo da média", "espaco": "espaço até o próximo alvo",
            "armadilha": "a confirmação do preço"}
    ordem = ("estrutura", "tempo_maior", "espaco", "zona", "evidencia", "noticias", "faixa", "rejeicao", "media")
    return [nome[c] for c in ordem if c in (codigos or [])][:limite]


# ------------------------------------------------------------------ frases

def _lado(d, comprador, vendedor):
    return comprador if d > 0 else vendedor


def _cap(s):
    return s[:1].upper() + s[1:]


def frase(*partes):
    """Junta as partes com a marca na frente e sem espacos dobrados."""
    return re.sub(r"\s+", " ", " ".join([NOME + "."] + [p.strip() for p in partes if p])).strip()


def varredura(tr):
    """O que o preco fez no nivel: 'varredura abaixo da mínima do dia anterior'."""
    acima = tr["side"] == "bull_trap"
    onde = nivel(tr.get("level_label"), "above" if acima else "below")
    return ("falso rompimento %s" if tr.get("kind") == "fakeout" else "varredura %s") % onde


def _abre(tf, d, texto):
    return "%s no ouro, %s." % (texto % _lado(d, "compradora", "vendedora") if "%s" in texto else texto, periodo(tf))


def _confirma(d, x):
    return "Confirma com fechamento %s de %s." % (_lado(d, "acima", "abaixo"), preco(x))


def _invalida(d, x):
    return "Invalida %s de %s." % (_lado(d, "abaixo", "acima"), preco(x))


def _com(tr, codigos, d, limite=2):
    """'Varredura da mínima do dia anterior, com estrutura de alta e região de demanda.'"""
    a_favor = lista([x for x in fundamentos(codigos, d, limite)])
    return "%s%s." % (_cap(varredura(tr)), ", com %s" % a_favor if a_favor else "")


def formacao(tr, tf, d, confirma, invalida, curta=False):
    return frase(_abre(tf, d, "Atenção"), "" if curta else _cap(varredura(tr)) + ".",
                 "Uma estrutura %s começa a se formar, sem confirmação." % _lado(d, "compradora", "vendedora"),
                 _confirma(d, confirma), _invalida(d, invalida))


def oportunidade(tr, tf, d, codigos, confirma, invalida, curta=False):
    return frase(_abre(tf, d, "Possível oportunidade %s"), "" if curta else _com(tr, codigos, d), _confirma(d, confirma), _invalida(d, invalida))


def reteste(tr, tf, d, codigos, lo, hi, invalida, curta=False):
    """A armadilha confirmou, mas o preco ja se afastou: falta voltar a regiao de entrada."""
    return frase(_abre(tf, d, "Possível oportunidade %s"), "" if curta else "%s confirmou." % _cap(varredura(tr)),
                 "O preço já se afastou: aguarde o reteste entre %s e %s." % (preco(lo), preco(hi)), _invalida(d, invalida))


def zona(tf, d, z, codigos, oportuna, curta=False):
    tipo, limite = _lado(d, "demanda", "oferta"), z["lo"] if d > 0 else z["hi"]
    a_favor = lista([x for x in fundamentos(codigos, d, 4) if not x.startswith("região de")][:1])
    return frase(_abre(tf, d, "Possível oportunidade %s" if oportuna else "Atenção"),
                 "O preço chegou a uma região de %s%s." % (tipo, ", com %s" % a_favor if a_favor and not curta else ""),
                 "Aguarde a reação e o fechamento de volta %s." % _lado(d, "acima", "abaixo"), _invalida(d, limite) if oportuna else "")


def confirmacao(tr, tf, d, codigos, pontos, maximo, confirma, invalida, ja_avisado=False, curta=False):
    lado = _lado(d, "comprador", "vendedor")
    return frase("%s do ouro, %s." % (("Atualização do cenário %s" if ja_avisado else "Confirmação técnica do cenário %s") % lado, periodo(tf)),
                 "%s %s de %s%s." % ("A estrutura confirmou" if ja_avisado else "O preço fechou", _lado(d, "acima", "abaixo"), preco(confirma),
                                     "" if curta else ", com %s de %s critérios a favor" % (extenso(pontos), extenso(maximo))),
                 "Observe a região de entrada no gráfico.", _invalida(d, invalida))


def incompleta(tf, d, confirma, faltam, ja_avisado=False, curta=False):
    """O preco confirmou a estrutura, mas o conjunto de criterios nao fechou: nao e confirmacao operacional."""
    falta = lista(pendencias(faltam))
    return frase("Cenário %s do ouro, %s." % (_lado(d, "comprador", "vendedor"), periodo(tf)),
                 "O preço fechou %s de %s, mas faltam critérios%s." % (_lado(d, "acima", "abaixo"), preco(confirma),
                                                                       ": %s" % falta if falta and not curta else ""),
                 "Sem confirmação operacional neste momento.")


def invalidado(tf, d, invalida, confirmado=False, periodos=None):
    """periodos: quando o mesmo fechamento derruba o cenario em mais de um periodo, sai uma mensagem so."""
    onde = "gráficos %s" % lista([PERIODO.get(t, t) for t in periodos]) if periodos and len(periodos) > 1 else periodo(tf)
    return frase("Atenção. O cenário %s do ouro, %s, foi invalidado%s." % (
        _lado(d, "comprador", "vendedor"), onde,
        ", com fechamento %s de %s" % (_lado(d, "abaixo", "acima"), preco(invalida)) if invalida is not None else ""),
        "Desconsidere a análise anterior e aguarde uma nova configuração.")


def tambem(texto, periodos):
    """Acrescenta os outros periodos em que a mesma coisa aconteceu no mesmo fechamento."""
    return "%s Isso também aparece no gráfico %s." % (texto, lista([PERIODO.get(t, t) for t in periodos]))


def expirado(tf, d):
    return frase("O cenário %s do ouro, %s, perdeu a validade sem confirmar." % (_lado(d, "comprador", "vendedor"), periodo(tf)),
                 "Aguarde uma nova configuração.")


def alvo_atingido(tf, d, alvo):
    return frase("O cenário %s do ouro, %s, chegou à região de liquidez em %s." % (
        _lado(d, "comprador", "vendedor"), periodo(tf), preco(alvo)), "Cenário encerrado.")


def estrutura(tf, d, preco_nivel, contra=False):
    return frase("Mudança de estrutura no ouro, %s." % periodo(tf),
                 "O preço fechou %s de %s e a estrutura passou para %s." % (
                     _lado(d, "acima", "abaixo"), preco(preco_nivel), _lado(d, "alta", "baixa")),
                 "Isso contraria o cenário %s em andamento." % _lado(-d, "comprador", "vendedor") if contra else
                 "Aguarde o reteste.")


def volatilidade(tf, d, vezes):
    return frase("Atenção. Volatilidade acima do normal no ouro.",
                 "A última barra do %s andou %s vezes a média, para %s." % (periodo(tf), decimal(vezes), _lado(d, "cima", "baixo")),
                 "Aguarde o preço assentar.")


def volatilidade_macro(d, vezes, pct):
    return frase("Atenção. Volatilidade acima do normal no ouro.",
                 "O preço %s em trinta minutos, %s vezes o normal dos últimos dias." % ("subiu" if d > 0 else "caiu", decimal(vezes)),
                 "Aguarde o preço assentar.")


EVENTOS = (
    (r"\bcore cpi|\bcpi\b", "a inflação ao consumidor"), (r"\bpce\b", "a inflação do consumo pessoal"),
    (r"\bppi\b", "a inflação ao produtor"), (r"\badp\b", "a criação de empregos no setor privado"),
    (r"non-?farm|payroll", "a criação de empregos, o payroll"), (r"unemployment rate", "a taxa de desemprego"),
    (r"hourly earnings", "os salários por hora"), (r"unemployment claims|jobless claims", "os pedidos de auxílio-desemprego"),
    (r"jolts", "as vagas de emprego abertas"), (r"federal funds rate|rate decision", "a decisão de juros do Fed"),
    (r"fomc statement", "o comunicado do Fed sobre os juros"), (r"press conference", "a entrevista coletiva do Fed"),
    (r"economic projections", "as projeções econômicas do Fed"), (r"minutes", "a ata da reunião do Fed"),
    (r"fed chair", "um discurso da presidência do Fed"), (r"fomc member|fed .*speaks", "um discurso de membro do Fed"),
    (r"president .*speaks", "um discurso da presidência dos Estados Unidos"), (r"treasury", "uma fala do Tesouro americano"),
    (r"\bgdp\b", "o PIB dos Estados Unidos"), (r"retail sales", "as vendas no varejo"),
    (r"ism services|services pmi", "a atividade do setor de serviços"), (r"ism manufacturing|manufacturing pmi", "a atividade da indústria"),
    (r"consumer confidence|consumer sentiment", "a confiança do consumidor"), (r"inflation expectations", "as expectativas de inflação"),
    (r"durable goods", "os pedidos de bens duráveis"), (r"employment cost", "o custo do trabalho"),
    (r"home sales|housing|building permits", "os dados do mercado imobiliário"), (r"crude oil", "os estoques de petróleo"),
)


def nome_evento(titulo):
    """Titulo da agenda, em ingles -> nome em portugues para a voz (None quando nao ha traducao segura)."""
    baixo = str(titulo or "").lower()
    return next((nome for pat, nome in EVENTOS if re.search(pat, baixo)), None)


def evento(titulos, em_minutos):
    nomes, vistos = [], set()
    for t in titulos:
        n = nome_evento(t)
        if n and n not in vistos:
            vistos.add(n)
            nomes.append(n)
    return frase("Atenção. Em %s, evento de alto impacto nos Estados Unidos%s." % (
        minutos(em_minutos), ": %s" % lista(nomes[:2]) if nomes else ""), "A volatilidade do ouro pode aumentar.")


TROCAS = ((r"\bdos EUA\b", "dos Estados Unidos"), (r"\bnos EUA\b", "nos Estados Unidos"), (r"\bEUA\b", "Estados Unidos"),
          (r"\bFOMC\b", "comitê do Fed"), (r"\bETFs?\b", "fundos de ouro"), (r"\bXAU/USD\b", "ouro"), (r"\bRSI\b", "índice de força"),
          (r"\s*\([^)]*\)", ""), (r":", ","), (r"\s*[–—/]\s*", ", "))


def falavel(texto):
    """Rotulo escrito -> texto que soa bem (sem siglas, parenteses e dois-pontos)."""
    out = str(texto or "")
    for pat, novo in TROCAS:
        out = re.sub(pat, novo, out)
    return re.sub(r"\s+", " ", out).strip(" .,")


def noticia(rotulo, sinal):
    efeito = {1: "favorável ao ouro", -1: "desfavorável ao ouro"}.get(sinal, "ainda sem direção clara")
    return frase("Notícia de alto impacto para o ouro.", "%s." % _cap(falavel(rotulo)), "Efeito provável: %s." % efeito,
                 "Aguarde a reação do preço.")


MACRO = {"dxy": "do dólar", "us10y": "dos juros americanos de dez anos", "us2y": "dos juros americanos de dois anos",
         "real10y": "dos juros reais americanos"}


def macro(ident, nome, subiu, efeito):
    alvo = MACRO.get(str(ident).lower()) or "de %s" % falavel(nome)
    return frase("Movimento brusco %s: %s em trinta minutos." % (alvo, "alta" if subiu else "queda"),
                 "O efeito tende a ser %s." % {1: "favorável ao ouro", -1: "desfavorável ao ouro"}.get(efeito, "neutro para o ouro"),
                 "Veja se o preço confirma.")


def conexao(fase):
    if fase == "voltou":
        return frase("A conexão com o MetaTrader cinco voltou. As análises em tempo real foram retomadas.")
    if fase == "sem_ticks":
        return frase("Atenção. O MetaTrader cinco parou de receber preços. As análises em tempo real estão suspensas.")
    if fase == "sem_servidor":
        return frase("Atenção. O MetaTrader cinco perdeu a conexão com a corretora. As análises em tempo real estão suspensas.")
    return frase("Atenção. A conexão com o MetaTrader cinco caiu. As análises em tempo real estão suspensas.")


def situacao(sc, tf, usavel=True, motivo=None):
    """Resposta ao botao "Ouvir a situacao agora": o cenario que a leitura mostra neste momento."""
    if not usavel or not sc:
        return frase("Sem preços atuais da corretora neste momento.", "A análise em tempo real está suspensa.")
    resumo = sc["summary"]
    d = resumo["trend"]["dir"]
    abre = "Situação do ouro, %s." % periodo(tf)
    rumo = "Estrutura de %s." % _lado(d, "alta", "baixa") if d else "A estrutura está sem direção definida."
    bloqueios = {b["kind"] for b in sc.get("blockers") or []}
    if "fechado" in bloqueios:
        return frase(abre, rumo, "O mercado está fechado.")
    if "evento" in bloqueios or "noticia" in bloqueios:
        return frase(abre, rumo, "Há um evento de alto impacto em andamento. Aguarde o preço assentar.")
    for s in sc["scenarios"][:2]:
        if s.get("prevails"):
            return frase(abre, rumo, "O cenário %s está confirmado, com %s de %s critérios a favor." % (
                _lado(1 if s["id"] == "buy" else -1, "comprador", "vendedor"), extenso(s["points"]), extenso(s["max"])),
                "Observe no gráfico a região de entrada e a invalidação.")
    andando = [s for s in sc["scenarios"][:2] if s.get("state") in ("aguardando", "reteste", "ativo") and s.get("points", 0) >= 5]
    if andando:
        s = max(andando, key=lambda x: x["points"])
        return frase(abre, rumo, "Um cenário %s está em observação, com %s de %s critérios, ainda sem confirmação operacional." % (
            _lado(1 if s["id"] == "buy" else -1, "comprador", "vendedor"), extenso(s["points"]), extenso(s["max"])))
    return frase(abre, rumo, "Mercado sem confirmação operacional neste momento. Aguarde uma estrutura mais definida.")


TESTE = frase("Teste de voz. Os alertas do Gold Tê Éfe Ême serão falados assim.")
