"""Testes do monitor de noticias e de macro (sem rede; usa amostras reais dos feeds).

    python tests/test_news.py
"""
import math
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import news  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
NOW = datetime(2026, 11, 11, 10, 50, tzinfo=timezone.utc).timestamp()   # quando as amostras foram coletadas


def fixture(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


SOURCES = [
    {"id": "fed_press", "name": "Federal Reserve · comunicados", "official": "fed_press", "url": "fed_press.xml"},
    {"id": "fed_speeches", "name": "Federal Reserve · discursos", "official": "fed_speech", "url": "fed_speeches.xml"},
    {"id": "investinglive", "name": "investingLive", "url": "investinglive.xml"},
    {"id": "investing", "name": "Investing.com", "url": "investing.xml"},
    {"id": "yahoo", "name": "Yahoo Finance", "url": "yahoo.xml"},
    {"id": "g_gold", "name": "Google Notícias · ouro", "aggregator": True, "url": "gnews.xml"},
    {"id": "fora", "name": "Fonte fora do ar", "url": "erro"},
]


def fake_fetch(url):
    if url == "erro":
        raise OSError("sem rede")
    return fixture(url)


def monitor(now=NOW, sources=None, fetch=fake_fetch):
    return news.NewsMonitor(sources=sources or SOURCES, fetch=fetch, clock=Clock(now), retry_wait=0)


def rss(items):
    """items: [(titulo, data, veiculo)] -> feed no formato do Google Noticias."""
    body = "".join("<item><title>%s - %s</title><link>https://exemplo.test/%d</link><pubDate>%s</pubDate>"
                   "<source url='https://x.test'>%s</source></item>" % (t, s, i, d, s)
                   for i, (t, d, s) in enumerate(items))
    return ("<?xml version='1.0'?><rss><channel>%s</channel></rss>" % body).encode()


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")


def test_datas_em_todos_os_formatos():
    ref = datetime(2026, 11, 11, 7, 31, 34, tzinfo=timezone.utc).timestamp()
    assert news.parse_date("Wed, 11 Nov 2026 07:31:34 GMT") == ref
    assert news.parse_date("Wed, 11 Nov 2026 07:31:34 +0000") == ref
    assert news.parse_date("Wed, 11 Nov 2026 02:31:34 -0500") == ref
    assert news.parse_date("2026-11-11 07:31:34") == ref                 # Investing.com: sem fuso = UTC
    assert news.parse_date("2026-11-11T07:31:34Z") == ref
    assert news.parse_date("2026-11-11T08:31:34+01:00") == ref
    for bad in ("", None, "ontem", "32/13/2026"):
        assert news.parse_date(bad) is None


def test_le_os_feeds_reais():
    for name, n in (("fed_press.xml", 9), ("fed_speeches.xml", 6), ("investinglive.xml", 12), ("investing.xml", 10),
                    ("yahoo.xml", 8), ("gnews.xml", 22)):
        items = news.parse_feed(fixture(name))
        assert len(items) == n, (name, len(items))
        for it in items:
            assert it["title"] and it["published"] and it["link"].startswith("http"), (name, it)
            assert "<" not in it["title"]
    g = news.parse_feed(fixture("gnews.xml"))
    assert g[0]["source"] == "Reuters" and g[0]["title"].endswith(" - Reuters")
    atom = (b"<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>Fed cuts rates</title>"
            b"<link rel='alternate' href='https://x.test/a'/><updated>2026-11-11T10:00:00Z</updated></entry></feed>")
    a = news.parse_feed(atom)
    assert a[0]["link"] == "https://x.test/a" and a[0]["published"] == NOW - 50 * 60
    try:
        news.parse_feed(b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><rss><channel/></rss>")
        raise AssertionError("deveria recusar entidades")
    except ValueError:
        pass


def test_falha_passageira_de_rede_e_tentada_de_novo():
    calls = []

    def flaky(url):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("queda momentanea")
        return fixture("investing.xml")

    m = news.NewsMonitor(sources=[{"id": "investing", "name": "Investing.com", "url": "x"}], fetch=flaky,
                         clock=Clock(NOW), retry_wait=0)
    m.cycle()
    st = m.snapshot()["sources"][0]
    assert len(calls) == 2 and st["ok"] is True and st["items"] == 10


def test_veiculos_aceitos():
    assert news.source_tier("Federal Reserve") == 1
    for name in ("Reuters", "Bloomberg.com", "Kitco", "Investing.com India", "Yahoo Finance Singapore",
                 "www.marketscreener.com", "Barchart.com", "CNBC"):
        assert news.source_tier(name) == 2, name
    assert news.source_tier("FXEmpire") == 3 and news.source_tier("FXLeaders") == 3
    for name in ("Vocal", "Crux Investor", "VnExpress International", "", None, "BigGo Finance"):
        assert news.source_tier(name) is None, name


def check(title, impact, level, stance, category=None, **kw):
    c = news.classify(title, **kw)
    assert c is not None, "descartada: %s" % title
    got = ({1: "positivo", -1: "negativo", 0: "incerto"}[c["sign"]], news.LEVELS[c["level"]], c["stance"])
    assert got == (impact, level, stance), (title, got)
    if category:
        assert (c["category"], c["variant"]) == category, (title, c["category"], c["variant"])
    assert c["why"] and c["effect"] and c["label"]
    return c


def test_manchetes_reais():
    check("US October core CPI +0.3% vs +0.2% expected", "negativo", "alto", "dado", ("inflation", "hot"))
    check("Gold prices down 2% on the day as US CPI rises more than expected", "negativo", "médio", "fato",
          ("inflation", "hot"))
    check("Gold price falls nearly 3% as CPI tops forecasts, lifting dollar and yields", "negativo", "médio", "fato")
    check("Gold gains after steep drop, but hawkish central bank signals weigh", "negativo", "médio", "fato",
          ("fed", "hawk"))
    check("Gold Prices Recover Above $4,040 as Investors Assess Federal Reserve Rate Hike Expectations",
          "negativo", "médio", "expectativa", ("fed", "hawk"))
    check("Gold steadies near $4,035 after sharp selloff as December Fed hike bets firm", "negativo", "médio",
          "expectativa")
    c = check("Gold steadies after selloff as central-bank demand offsets Fed rate hike concerns", "incerto", "médio",
              "expectativa")
    assert "Fatores opostos" in c["why"] and {d["category"] for d in c["drivers"]} == {"fed", "cb_gold"}
    check("China buys gold for two straight years as central bank demand remains a key pillar of support",
          "positivo", "médio", "fato", ("cb_gold", "buy"))
    check("Gold and Silver Price Forecast: Higher Yields Put Rebound at Risk", "negativo", "baixo", "analise",
          ("yields", "up"), tier=3)
    check("Gold (XAUUSD) & Silver Price Forecast: Hot CPI Lifts Jumbo Hike Odds, Can Gold Hold $4,051?",
          "negativo", "baixo", "analise", tier=3)        # a pergunta nao anula o que foi afirmado antes dela
    check("Gold dips after Fed's Waller drops the 50 bps hike bomb and US CPI comes above expectations",
          "negativo", "médio", "fato")                   # "bomb" aqui nao e guerra
    check("Gold drops 1% on hawkish Fed comments ahead of US inflation data", "negativo", "médio", "fato")
    check("US CPI preview: Wall Street sees cooler inflation but the Fed may not blink", "incerto", "médio", "previa")
    check("Heads up: US bond market closed for Veterans Day as stocks face a hot CPI hangover", "incerto", "médio",
          "previa")
    check("investingLive European news wrap: Fed's Waller floats case for 50 bps hike in December", "negativo",
          "baixo", "analise", ("fed", "hawk"))
    check("Stock Market Today, Nov. 10: Wall Street's Rally Hits a Roadblock as Hot Inflation Raises the Stakes "
          "for the Fed", "negativo", "médio", "fato", ("inflation", "hot"))
    check("Oil prices stabilize as Hormuz attacks dent Middle East peace hopes", "positivo", "baixo", "expectativa",
          ("geo", "esc"))
    check("US, Russia and Ukraine start second day of Abu Dhabi peace talks", "negativo", "baixo", "fato",
          ("geo", "deesc"))
    check("U.S. Treasury sells $42 billion of 10 year notes at a high yield of 5.02%", "incerto", "baixo", "fato",
          ("yields", "event"))
    check("Dollar Rallies and Gold Slumps on US Price Pressures and Hawkish Fedspeak", "negativo", "médio", "fato")


def test_o_que_nao_e_noticia_para_o_ouro_e_descartado():
    for title in (
        "What are the main events for today?",
        "Germany October inflation slows, but winter energy risks keep ECB rate hike bets alive",
        "Australian consumer sentiment sinks to four-year low as rates and living costs bite",
        "Gold price in India: Rates on November 11",
        "Gold Rate Today: 24K Gold Falls Rs 2,620 to Rs 1.42 Lakh",
        "Gold and silver rates today (November 11, 2026): Check 24k, 22k, 20k and 18k gold jewellery prices",
        "Gold Miners Remain Resilient Despite Tighter Margins In Q2 2026",
        "Tudor Gold Expands Footprint of Treaty Creek's Perfectstorm Zone with Drill Results Intersecting "
        "High-Grade Gold, 9.00 g/t Gold",
        "What Discovery Silver (DSV) Said on Its Q3 Earnings Call",
        "Gold Fields Ltd Stock (GFI) Moved Down by 7.54% on Nov 10: A Full Analysis",
        "Gold Price Forecast: Failed Breakdown Fuels Bullish Reversal",
        "Myanmar lobbies US to invest in its rare earths sector, dominated by China",
        "Oil up 1% after Iran says no nuclear material will leave the country",
        "Bitcoin overtakes gold as investors chase risk",
        "Supermarket price hikes anger shoppers",
        "Singapore Opens a 500-Ton Gold Vault for Central Banks. Are They Still Buying?",
        "Singapore Central Bank Rolls Out Gold-Vaulting Services to Boost Trading Hub",
        "Will the Fed cut rates in December?",
        "USD/JPY Forecast: US CPI, BoJ and Key Levels",
        "Silver Price Forecast: XAG/USD surges to near $53 despite rising US bond Yields",
        "Ethereum extends losses as Fed's Waller puts a larger rate hike on the table and US CPI remains hot",
        "Analysis | Fed chair needs friends in Congress as inflation fight drags on",
        "",
    ):
        assert news.classify(title) is None, title
    for title in ("Federal Reserve Board announces approval of application by The Bank of Nova Scotia",
                  "Federal Reserve Board issues enforcement action with Ontario Bancorporation, Inc."):
        assert news.classify(title, official="fed_press") is None
    assert news.classify("Bowman, Supervisory Modernization After Silicon Valley Bank", official="fed_speech") is None


def test_fontes_oficiais_do_fed():
    c = check("Federal Reserve issues FOMC statement", "incerto", "alto", "oficial", official="fed_press")
    assert "Decisão de juros" in c["label"]
    check("Minutes of the Federal Open Market Committee, September 15-16, 2026", "incerto", "alto", "oficial",
          official="fed_press")
    check("Minutes of the Board's discount rate meetings on August 17, September 9, and September 16, 2026",
          "incerto", "baixo", "oficial", official="fed_press")
    check("Bowman, The U.S. Economy and Considerations for Monetary Policy", "incerto", "médio", "oficial",
          official="fed_speech")


def test_juros_negacoes_e_decisoes():
    check("Fed cuts rates by 25 bps, signals more easing ahead", "positivo", "alto", "fato", ("fed", "dove"))
    check("Fed raises interest rates by 50 basis points", "negativo", "alto", "fato", ("fed", "hawk"))
    check("Fed holds rates steady", "incerto", "alto", "fato", ("fed", "event"))
    check("Fed rate-cut hopes fade after strong data", "negativo", "médio", "expectativa", ("fed", "hawk"))
    check("Fed unlikely to cut rates this year, Waller says", "negativo", "médio", "declaracao", ("fed", "hawk"))
    check("Fed's Bowman says no rush to cut rates", "negativo", "médio", "declaracao", ("fed", "hawk"))
    check("Traders pare bets on Fed rate hikes as jobs data disappoints", "positivo", "médio", "expectativa")
    check("Fed's Waller says rate cut is appropriate in December", "positivo", "médio", "declaracao", ("fed", "dove"))


def test_dados_com_numero_contra_o_esperado():
    check("US October CPI +2.9% y/y vs +3.0% expected", "positivo", "alto", "dado", ("inflation", "cool"))
    check("US October CPI +0.3% m/m vs +0.3% expected", "incerto", "alto", "dado", ("inflation", "inline"))
    check("US October non-farm payrolls +50K vs +180K expected", "positivo", "alto", "dado", ("jobs", "weak"))
    check("US October non-farm payrolls +250K vs +180K expected", "negativo", "alto", "dado", ("jobs", "strong"))
    check("US initial jobless claims 219K vs 225K estimate", "negativo", "alto", "dado", ("jobs", "strong"))
    check("US unemployment rate 4.6% vs 4.4% expected", "positivo", "alto", "dado", ("jobs", "weak"))
    check("US unemployment rate rises to 4.6%", "positivo", "médio", "fato", ("jobs", "weak"))
    assert news._num_surprise("CPI +0.3% vs +0.2% prior") is None          # comparacao com o mes anterior nao conta


def test_rumor_previa_e_pergunta_nao_viram_fato():
    c = check("Fed reportedly considering emergency rate cut, sources say", "positivo", "médio", "nao_confirmado")
    assert any("não confirmada" in n for n in c["notes"])
    c = check("Gold steady ahead of Fed decision", "incerto", "baixo", "previa")
    assert c["label"] == "Federal Reserve e juros dos EUA"
    check("Gold could hit $5,000 if Fed cuts rates, analysts say", "positivo", "baixo", "analise")
    for stance, (label, confirmed) in news.STANCES.items():
        assert confirmed == (stance in ("oficial", "dado", "fato", "declaracao", "relato")), stance


def test_dolar_juros_geopolitica_fluxos_e_risco():
    check("Dollar slides to three-month low", "positivo", "médio", "fato", ("dollar", "down"))
    check("Gold slips on firmer dollar", "negativo", "médio", "fato", ("dollar", "up"))
    check("Treasury yields jump to 5% after strong auction demand fades", "negativo", "médio", "fato", ("yields", "up"))
    check("Gold jumps as Middle East tensions escalate", "positivo", "médio", "fato", ("geo", "esc"))
    check("Israel launches strikes on Iran military sites", "positivo", "médio", "fato", ("geo", "esc"))
    check("Ceasefire deal reached in Gaza", "negativo", "baixo", "fato", ("geo", "deesc"))
    check("US announces new tariffs on EU goods", "positivo", "baixo", "fato", ("trade", "esc"))
    check("PBoC adds gold to reserves for 13th straight month", "positivo", "médio", "fato", ("cb_gold", "buy"))
    check("Central banks slow gold purchases in third quarter", "negativo", "médio", "fato", ("cb_gold", "sell"))
    check("Gold ETFs see record inflows in October", "positivo", "baixo", "fato", ("etf", "in"))
    check("SPDR Gold Trust sees outflows for fifth straight day", "negativo", "baixo", "fato", ("etf", "out"))
    check("Gold demand rises 5% in third quarter: World Gold Council", "positivo", "baixo", "fato", ("demand", "up"))
    check("Wall Street tumbles as bank failure fears spread", "positivo", "médio", "expectativa", ("risk", "off"))
    c = check("Gold prices decline", "incerto", "baixo", "relato", ("recap", "down"))
    assert c["recap"] == "down"


def test_ciclo_completo_com_as_amostras():
    m = monitor()
    m.cycle()
    snap = m.snapshot()
    assert snap["ready"] and snap["cycles"] == 1 and snap["last_run"] == int(NOW)
    assert snap["next_run"] == int(NOW) + news.PERIOD
    st = {s["id"]: s for s in snap["sources"]}
    assert st["fora"]["ok"] is False and st["fora"]["error"] == "OSError"      # uma fonte fora do ar nao para as outras
    assert all(st[k]["ok"] for k in st if k != "fora") and snap["sources_ok"] == 6
    items = snap["items"]
    assert len(items) >= 15
    assert [i["published"] for i in items] == sorted((i["published"] for i in items), reverse=True)
    for it in items:
        assert it["title"] and it["link"].startswith("http") and it["source"], it
        assert 0 <= NOW - it["published"] <= news.MAX_AGE
        assert it["relevance"] in ("alto", "médio", "baixo") and it["impact"] in ("positivo", "negativo", "incerto")
        assert it["why"] and it["effect"] and it["stance_label"]
        assert it["fresh"] == (NOW - it["published"] <= news.FRESH)
    titles = [i["title"] for i in items]
    assert not any("TriStar" in t or "Rates on November" in t or "He Sold" in t for t in titles)
    assert not any(i["source"] in ("Vocal", "Crux Investor", "VnExpress International") for i in items)
    assert not any("FOMC statement" in t for t in titles)          # de 28/out: fora da janela de 36 horas
    cpi = next(i for i in items if i["title"].startswith("US October core CPI"))
    assert (cpi["impact"], cpi["relevance"], cpi["source"], cpi["confirmed"]) == ("negativo", "alto", "investingLive", True)
    # a mesma materia veio do feed do Yahoo e do Google Noticias: aparece uma vez so
    assert len([t for t in titles if t.startswith("Gold Prices Recover Above $4,040")]) == 1
    assert snap["dropped"]["veiculo"] >= 3 and snap["dropped"]["antiga"] >= 5 and snap["dropped"]["irrelevante"] >= 10
    assert snap["balance"]["dir"] == 0          # 21 h depois do CPI as manchetes recentes ja nao dao direcao
    # uma hora depois do CPI acima do esperado o saldo era claramente desfavoravel ao ouro
    cpi_time = datetime(2026, 11, 10, 14, 30, tzinfo=timezone.utc).timestamp()
    then = monitor(now=cpi_time)
    then.cycle()
    snap = then.snapshot()
    assert all(i["published"] <= cpi_time + 600 for i in snap["items"]) and snap["dropped"]["futuro"] >= 10
    bal = snap["balance"]
    assert bal["dir"] == -1 and bal["label"] == "desfavorável ao ouro" and bal["negative"] >= 1
    assert bal["themes"][0]["label"] == "Inflação dos EUA acima do esperado" and bal["themes"][0]["sign"] == -1


def test_noticia_velha_nao_e_apresentada_como_nova():
    old, recent = NOW - 9 * 3600, NOW - 6 * 60
    feed = rss([
        ("Fed raises interest rates by 50 basis points", stamp(old), "Reuters"),
        ("Dollar slides to three-month low", stamp(recent), "Reuters"),
        ("Gold jumps as Middle East tensions escalate", "", "Reuters"),                       # sem data
        ("Gold slips on firmer dollar", stamp(NOW + 3 * 3600), "Reuters"),                    # data no futuro
        ("PBoC adds gold to reserves for 13th straight month", stamp(NOW - 40 * 3600), "Reuters"),  # fora da janela
    ])
    src = [{"id": "g", "name": "Google", "aggregator": True, "url": "x"}]
    clock = Clock(NOW)
    m = news.NewsMonitor(sources=src, fetch=lambda url: feed, clock=clock)
    assert m.cycle() == 2
    snap = m.snapshot()
    by = {i["title"]: i for i in snap["items"]}
    assert set(by) == {"Fed raises interest rates by 50 basis points", "Dollar slides to three-month low"}
    assert by["Dollar slides to three-month low"]["fresh"] is True
    hike = by["Fed raises interest rates by 50 basis points"]
    assert hike["fresh"] is False and hike["age_min"] == 9 * 60 and hike["published"] == int(old)
    assert snap["dropped"] == {"sem_data": 1, "antiga": 1, "futuro": 1, "veiculo": 0, "irrelevante": 0}
    # 5 minutos depois: nada de novo; e outro veiculo republicando a materia antiga entra no grupo dela
    clock.t += 300
    feed = rss([
        ("Fed raises interest rates by 50 basis points", stamp(old), "Reuters"),
        ("Dollar slides to three-month low", stamp(recent), "Reuters"),
        ("Fed raises interest rates by 50 basis points", stamp(clock.t - 60), "CNBC"),
    ])
    m.cycle()
    snap = m.snapshot()
    assert len(snap["items"]) == 2 and snap["cycles"] == 2
    hike = next(i for i in snap["items"] if i["title"].startswith("Fed raises"))
    assert hike["published"] == int(old) and hike["fresh"] is False and hike["sources"] == ["Reuters", "CNBC"]


def test_historico_de_noticias_em_disco():
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "historico_noticias.json")
    src = [{"id": "g", "name": "Google", "aggregator": True, "url": "x"}]
    feed = rss([("Fed raises interest rates by 50 basis points", stamp(NOW - 3600), "Reuters"),
                ("Dollar slides to three-month low", stamp(NOW - 600), "Reuters")])
    clock = Clock(NOW)
    m = news.NewsMonitor(sources=src, fetch=lambda url: feed, clock=clock)
    m.attach(path)
    assert m.cycle() == 2 and os.path.exists(path)
    # programa reaberto 3 dias depois, com o feed vazio: as duas ficam no historico, fora da lista recente
    later = Clock(NOW + 3 * 86400)
    m2 = news.NewsMonitor(sources=src, fetch=lambda url: rss([]), clock=later)
    m2.attach(path)
    assert m2.snapshot()["items"] == [] and m2.snapshot()["window_h"] == 36
    hist = m2.snapshot(history=True)
    assert [i["title"] for i in hist["items"]] == ["Dollar slides to three-month low",
                                                   "Fed raises interest rates by 50 basis points"]
    assert hist["history"] and hist["window_h"] == 168 and all(not i["fresh"] for i in hist["items"])
    assert m2.cycle() == 0 and len(m2.snapshot(history=True)["items"]) == 2      # o que ja era conhecido nao volta como novo
    # passados mais de 7 dias, sai do historico
    old = news.NewsMonitor(sources=src, fetch=lambda url: rss([]), clock=Clock(NOW + 8 * 86400))
    old.attach(path)
    assert old.snapshot(history=True)["items"] == []
    with open(path, "w", encoding="utf-8") as f:
        f.write("lixo")
    bad = news.NewsMonitor(sources=src, fetch=lambda url: feed, clock=Clock(NOW))
    bad.attach(path)                                             # arquivo danificado nao impede o monitor
    assert bad.cycle() == 2


def test_tres_veiculos_confiaveis_aumentam_a_relevancia():
    t = stamp(NOW - 600)
    src = [{"id": "g", "name": "Google", "aggregator": True, "url": "x"}]
    one = news.NewsMonitor(sources=src, clock=Clock(NOW),
                           fetch=lambda url: rss([("Israel launches strikes on Iran military sites", t, "Reuters")]))
    one.cycle()
    assert one.snapshot()["items"][0]["relevance"] == "médio"
    feed = rss([("Israel launches strikes on Iran military sites", t, "Reuters"),
                ("Israel launches strikes on Iran military sites, officials say", stamp(NOW - 500), "Bloomberg"),
                ("Israel launches strikes on Iran military sites", stamp(NOW - 400), "CNBC"),
                ("Israel launches strikes on Iran military sites", stamp(NOW - 300), "Blog Desconhecido")])
    three = news.NewsMonitor(sources=src, fetch=lambda url: feed, clock=Clock(NOW))
    three.cycle()
    items = three.snapshot()["items"]
    assert len(items) == 1 and items[0]["n_sources"] == 3 and items[0]["relevance"] == "alto"
    assert items[0]["published"] == int(NOW - 600) and items[0]["sources"][0] == "Reuters"
    assert news.similar(news.tokens("Gold falls as dollar rises"), news.tokens("Gold falls as dollar rises - update")) >= 0.7
    assert news.similar(news.tokens("Gold falls as dollar rises"), news.tokens("Fed cuts rates by 25 bps")) < 0.2


def gold_series(t_end, n=400, price=4000.0, jump_at=None, jump=0.0, noise=1.0):
    """Barras de 5 min com ruido pequeno e, opcionalmente, um salto depois de jump_at."""
    pts, p = [], price
    t0 = int(t_end) - int(t_end) % 300 - (n - 1) * 300
    for i in range(n):
        t = t0 + i * 300
        p += noise * (1 if i % 2 else -1)
        if jump_at is not None and t >= jump_at and t - 300 < jump_at:
            p += jump
        pts.append((t, p))
    return pts


def test_reacao_do_preco_a_noticia():
    pub = NOW - 30 * 60
    flat = gold_series(NOW)
    r = news.reaction(pub, -1, flat, NOW)
    assert r["state"] == "sem_reacao" and abs(r["z"]) < 1 and r["minutes"] == 30
    down = gold_series(NOW, jump_at=pub + 300, jump=-25.0)
    r = news.reaction(pub, -1, down, NOW)
    assert r["state"] == "a_favor" and r["move"] < -20 and r["z"] < -3
    assert news.reaction(pub, 1, down, NOW)["state"] == "contra"
    assert news.reaction(pub, 0, down, NOW)["state"] == "moveu"
    assert news.reaction(NOW - 7 * 3600, -1, down, NOW)["state"] == "antiga"
    assert news.reaction(pub, -1, [], NOW)["state"] == "sem_dados"
    stale = [p for p in flat if p[0] + 300 <= pub]             # o feed de preco ainda nao passou da publicacao
    assert news.reaction(pub, -1, stale, NOW)["state"] == "sem_dados"
    # noticia de alto impacto, confirmada e recente, com o preco parado: "ainda nao refletida no preco"
    src = [{"id": "x", "name": "investingLive", "url": "x"}]
    feed = rss([("US October core CPI +0.3% vs +0.2% expected", stamp(pub), "x")]).replace(b" - x<", b"<")
    m = news.NewsMonitor(sources=src, fetch=lambda url: feed, clock=Clock(NOW))
    m.cycle()
    it = m.snapshot(gold_series=flat)["items"][0]
    assert it["relevance"] == "alto" and it["not_priced"] is True and it["reaction"]["state"] == "sem_reacao"
    it = m.snapshot(gold_series=down)["items"][0]
    assert it["not_priced"] is False and it["reaction"]["state"] == "a_favor"
    assert m.snapshot()["items"][0]["reaction"]["state"] == "sem_dados"


def test_saldo_das_noticias_ignora_o_que_nao_e_confirmado():
    def item(impact, relevance, stance, age_h, category="fed"):
        return {"id": "%s%s%s%s" % (impact, relevance, stance, age_h), "impact": impact, "relevance": relevance,
                "stance": stance, "published": NOW - age_h * 3600, "category": category, "label": category}
    b = news.balance([item("negativo", "alto", "dado", 1, "inflation"), item("positivo", "baixo", "analise", 0.5)], NOW)
    assert b["dir"] == -1 and b["negative"] == 1 and b["positive"] == 1 and b["themes"][0]["label"] == "inflation"
    b = news.balance([item("positivo", "alto", "previa", 0.2), item("positivo", "alto", "relato", 0.2),
                      item("incerto", "alto", "dado", 0.2), item("positivo", "alto", "fato", 9)], NOW)
    assert b["dir"] == 0 and b["score"] == 0 and b["label"] == "sem direção clara"
    b = news.balance([item("positivo", "médio", "nao_confirmado", 0.1, c) for c in ("fed", "geo", "risk")], NOW)
    assert b["dir"] == 0                                         # tres rumores nao bastam para dar direcao
    # dez veiculos repetindo a mesma historia contam como um tema so
    echo = news.balance([item("negativo", "médio", "fato", 0.1 + i / 100.0) for i in range(10)], NOW)
    assert echo["dir"] == 0 and echo["negative"] == 1 and echo["themes"][0]["count"] == 10
    b = news.balance([item("positivo", "médio", "fato", 0.5, "geo"), item("positivo", "médio", "declaracao", 1)], NOW)
    assert b["dir"] == 1 and b["positive"] == 2


def yahoo_payload(pts, price=None, t=None):
    meta = {} if price is None else {"regularMarketPrice": price, "regularMarketTime": t}
    return {"chart": {"result": [{"timestamp": [p[0] for p in pts], "meta": meta,
                                   "indicators": {"quote": [{"close": [p[1] for p in pts]}]}}]}}


def test_macro_mudanca_brusca_do_dolar_e_dos_juros():
    base = int(NOW) - int(NOW) % 300
    calm = [(base - (500 - i) * 300, 100.0 + 0.01 * math.sin(i / 3.0)) for i in range(500)]
    pts = news.parse_yahoo_series(yahoo_payload(calm, 100.02, base + 120))
    assert pts[-1] == (base, 100.02) and len(pts) == 501
    assert news.parse_yahoo_series(yahoo_payload(calm[:3] + [(base, None)]))[-1] == calm[2]
    st = news.change_stats(calm, "pct")
    assert st and abs(st["z"]) < 2
    jump = calm[:-3] + [(t, c + 0.4) for t, c in calm[-3:]]          # +0,4% nos ultimos 15 minutos
    st = news.change_stats(jump, "pct")
    assert st["change"] > 0.35 and st["z"] > 5
    data = {"DX-Y.NYB": yahoo_payload(jump), "%5ETNX": yahoo_payload([(t, 4.5 + (c - 100.0)) for t, c in calm]),
            "GC%3DF": None}

    def fetch(url):
        for key, payload in data.items():
            if key in url:
                if payload is None:
                    raise OSError("fora do ar")
                return payload
        raise AssertionError(url)

    mm = news.MacroMonitor(fetch_json=fetch, clock=Clock(base + 400))
    assert mm.snapshot()["ready"] is False
    mm.cycle()
    rows = {r["id"]: r for r in mm.snapshot()["items"]}
    assert rows["dxy"]["abrupt"] is True and rows["dxy"]["gold_effect"] == -1 and rows["dxy"]["chg30"] > 0.35
    assert rows["us10y"]["abrupt"] is False and rows["us10y"]["gold_effect"] == 0 and rows["us10y"]["stale"] is False
    assert rows["gold"]["error"] == "OSError" and rows["gold"]["last"] is None and mm.series("gold") == []
    late = news.MacroMonitor(fetch_json=fetch, clock=Clock(base + 3 * 3600))    # dado parado ha 3 horas
    late.cycle()
    row = late.snapshot()["items"][0]
    assert row["stale"] is True and row["abrupt"] is False and row["gold_effect"] == 0


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
