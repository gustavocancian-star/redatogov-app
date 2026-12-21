"""Monitor de noticias e de macro para o ouro (XAU/USD).

Roda sozinho a cada 5 minutos numa thread do servidor: nao depende do grafico nem
de a pagina estar aberta. So usa fontes publicas, com horario e link de cada item:
feeds oficiais do Federal Reserve, investingLive (ex-ForexLive), Investing.com,
Yahoo Finance e o Google Noticias, que informa o veiculo original de cada manchete.

A classificacao e feita por REGRAS (palavras da manchete), nao por inteligencia
artificial. E gratuita e transparente, mas le so o titulo: erra em manchetes ironicas
ou ambiguas e nao entende o texto completo. Por isso:
  - nada aqui gera sinal de compra ou venda sozinho;
  - previas, rumores e analises saem marcados como "nao confirmado";
  - noticia sem data valida, com data no futuro ou de veiculo desconhecido e descartada;
  - o horario mostrado e o da PUBLICACAO (nao o de quando o painel a viu), e materias
    repetidas por outros veiculos entram no mesmo grupo da primeira publicacao.
"""

import hashlib
import html
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

PERIOD = 300                 # segundos entre verificacoes
MAX_AGE = 36 * 3600          # janela de noticias recentes (so entra o que foi publicado nela)
HISTORY_AGE = 7 * 86400      # historico guardado em disco
FRESH = 20 * 60              # "nova": publicada ha ate 20 minutos
REACTION_MAX_AGE = 6 * 3600  # depois disso nao faz sentido atribuir o movimento a noticia
UA = {"User-Agent": "Mozilla/5.0 (gold-tfm)"}


def _gnews(query):
    return "https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en" % urllib.parse.quote(query)


# official: feed de orgao oficial (tratamento proprio). aggregator: o veiculo vem em <source>.
SOURCES = [
    {"id": "fed_press", "name": "Federal Reserve · comunicados", "official": "fed_press",
     "url": "https://www.federalreserve.gov/feeds/press_all.xml"},
    {"id": "fed_speeches", "name": "Federal Reserve · discursos", "official": "fed_speech",
     "url": "https://www.federalreserve.gov/feeds/speeches.xml"},
    {"id": "investinglive", "name": "investingLive", "url": "https://www.forexlive.com/feed/news"},
    {"id": "investing", "name": "Investing.com", "url": "https://www.investing.com/rss/news_11.rss"},
    {"id": "yahoo", "name": "Yahoo Finance",
     "url": "https://feeds.finance.yahoo.com/rss/2.0/headline?s=GC=F&region=US&lang=en-US"},
    {"id": "g_gold", "name": "Google Notícias · ouro", "aggregator": True,
     "url": _gnews('"gold price" OR "gold prices" OR XAUUSD OR "spot gold" when:1d')},
    {"id": "g_fed", "name": "Google Notícias · Fed", "aggregator": True,
     "url": _gnews('"Federal Reserve" OR FOMC OR "Fed chair" when:1d')},
    {"id": "g_data", "name": "Google Notícias · dados dos EUA", "aggregator": True,
     "url": _gnews('US CPI OR PCE OR "nonfarm payrolls" OR "jobless claims" OR "unemployment rate" when:1d')},
    {"id": "g_usd", "name": "Google Notícias · dólar e juros", "aggregator": True,
     "url": _gnews('"dollar index" OR DXY OR "Treasury yields" when:1d')},
    {"id": "g_risk", "name": "Google Notícias · risco e geopolítica", "aggregator": True,
     "url": _gnews('gold "safe haven" OR geopolitical OR sanctions OR tariffs OR war when:1d')},
    {"id": "g_flows", "name": "Google Notícias · bancos centrais e ETFs", "aggregator": True,
     "url": _gnews('gold "central bank" OR "central banks" OR "gold ETF" OR "World Gold Council" when:2d')},
]

# Veiculos aceitos. 1 = orgao oficial, 2 = imprensa e agencias, 3 = sites de analise e corretoras
# (entram so como opiniao, com relevancia baixa). Veiculo fora da lista e descartado.
TIER1 = ("federal reserve", "bureau of labor statistics", "bureau of economic analysis", "u.s. department of the treasury",
         "world gold council", "international monetary fund", "the white house", "european central bank")
TIER2 = ("reuters", "bloomberg", "the wall street journal", "wsj", "financial times", "ap news", "associated press",
         "cnbc", "marketwatch", "barron's", "yahoo finance", "yahoo", "investing.com", "fxstreet", "investinglive",
         "forexlive", "kitco", "kitco news", "mining.com", "nikkei asia", "bbc", "bbc news", "the new york times",
         "the guardian", "al jazeera", "the economist", "s&p global", "cnn", "cnn business", "fox business", "axios",
         "politico", "the washington post", "business insider", "forbes", "fortune", "morningstar", "nasdaq",
         "the economic times", "mint", "livemint", "business standard", "south china morning post",
         "the straits times", "euronews", "dw", "france 24", "sky news", "tradingview", "marketscreener",
         "the globe and mail", "financial post", "the australian financial review", "abc news", "nbc news",
         "cbs news", "npr", "usa today", "the telegraph", "the times", "investor's business daily", "thestreet",
         "seeking alpha", "the hindu businessline", "moneycontrol", "cnbc tv18", "business today", "arab news",
         "gulf news", "the national", "khaleej times", "investopedia", "quartz", "semafor", "newsweek",
         "barchart", "business recorder", "ndtv profit", "businessline", "the australian", "proactive",
         "the business times", "channel newsasia", "cna", "japan times", "the japan times")
TIER3 = ("fxempire", "fxleaders", "dailyforex", "dailyfx", "fx empire", "fx leaders", "action forex", "actionforex",
         "economies.com", "capital.com", "ig", "ig group", "oanda", "forex.com", "cmc markets", "xm", "exness",
         "litefinance", "fxpro", "tradingkey", "the motley fool", "bullionvault", "goldprice.org", "goldseek",
         "gold-eagle", "sprott", "sprott money", "discovery alert", "tastylive", "benzinga", "zacks",
         "investorplace", "fx news group", "finance magnates", "tickmill", "vantage", "pepperstone", "mitrade",
         "babypips", "marketpulse", "orbex", "titan fx", "equiti")


def source_tier(name):
    """1, 2 ou 3 para veiculos aceitos (inclui edicoes regionais, ex.: 'Investing.com India'); None para os demais."""
    n = re.sub(r"\s+", " ", (name or "").strip().lower())
    n = re.sub(r"^(?:https?://)?(?:www\.)?", "", n).rstrip("/")
    for tier, names in ((1, TIER1), (2, TIER2), (3, TIER3)):
        for known in names:
            if n == known or n == known + ".com" or n.startswith(known + " ") or n.startswith(known + ".com "):
                return tier
    return None


# ----------------------------------------------------------------- leitura dos feeds

def http_get(url, timeout=12):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read(3_000_001)


def parse_date(text):
    """Data de publicacao -> timestamp UTC, ou None. Sem fuso, assume UTC."""
    s = (text or "").strip()
    if not s:
        return None
    dt = None
    try:
        dt = parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        dt = None
    if dt is None:
        iso = s.replace("Z", "+00:00")
        if re.match(r"^\d{4}-\d{2}-\d{2} \d", iso):
            iso = iso.replace(" ", "T", 1)
        try:
            dt = datetime.fromisoformat(iso)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    try:
        return dt.timestamp()
    except (OverflowError, OSError, ValueError):
        return None


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _clean(text, limit=None):
    s = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(text or "")))
    s = " ".join(s.split())
    return s[:limit] if limit else s


def parse_feed(data):
    """RSS ou Atom -> [{title, link, published, source, summary}]. published pode ser None."""
    if len(data) > 3_000_000:
        raise ValueError("feed grande demais")
    if b"<!ENTITY" in data or b"<!entity" in data:
        raise ValueError("feed com entidades XML nao e aceito")
    root = ET.fromstring(data)
    out = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        f = {"title": "", "link": "", "date": "", "source": "", "summary": ""}
        for ch in el:
            name = _local(ch.tag)
            text = ch.text or ""
            if name == "title":
                f["title"] = _clean(text)
            elif name == "link":
                href = ch.attrib.get("href")
                if href and ch.attrib.get("rel", "alternate") == "alternate":
                    f["link"] = href.strip()
                elif text.strip() and not f["link"]:
                    f["link"] = text.strip()
            elif name in ("pubdate", "published", "date") or (name == "updated" and not f["date"]):
                f["date"] = text
            elif name == "source":
                f["source"] = _clean(text)
            elif name in ("description", "summary") and not f["summary"]:
                f["summary"] = _clean(text, 280)
        if not f["title"]:
            continue
        if not re.match(r"^https?://", f["link"]):
            f["link"] = ""
        out.append({"title": f["title"], "link": f["link"], "published": parse_date(f["date"]),
                    "source": f["source"], "summary": f["summary"]})
    return out


# -------------------------------------------------------------------- classificacao

def _rx(p):
    return re.compile(p, re.I)


UP = _rx(r"\b(?:rise|rises|rising|rose|gain|gains|gained|climb|climbs|climbed|jump|jumps|jumped|surge|surges|surged|"
         r"rally|rallies|rallied|soar|soars|soared|rebound|rebounds|rebounded|recover|recovers|recovered|advance|"
         r"advances|advanced|strengthen|strengthens|strengthened|firm|firms|firmed|spike|spikes|spiked|higher|up|"
         r"increase|increases|increased|accelerate|accelerates|accelerated|accelerating|quicken|quickens|quickened|"
         r"heats? up|picks? up|beat|beats|tops?|topped|exceed|exceeds|exceeded|"
         r"record high|all[- ]time high|(?:more|hotter|stronger|higher|faster) than (?:expected|forecast|estimated)|"
         r"above (?:forecasts?|estimates?|expectations?|consensus))\b")
DOWN = _rx(r"\b(?:fall|falls|fell|falling|drop|drops|dropped|slip|slips|slipped|slide|slides|slid|decline|declines|"
           r"declined|tumble|tumbles|tumbled|plunge|plunges|plunged|sink|sinks|sank|slump|slumps|slumped|retreat|"
           r"retreats|retreated|ease|eases|eased|weaken|weakens|weakened|soften|softens|softened|lower|down|"
           r"decrease|decreases|decreased|cool|cools|cooled|slow|slows|slowed|dip|dips|dipped|lose|loses|lost|"
           r"miss|misses|missed|undershoot|undershoots|falls? short|"
           r"(?:less|cooler|weaker|lower|slower|fewer) than (?:expected|forecast|estimated)|"
           r"below (?:forecasts?|estimates?|expectations?|consensus))\b")
FLAT = _rx(r"\b(?:steady|steadies|steadied|flat|unchanged|hold|holds|held|holding|consolidate|consolidates|"
           r"consolidating|range-?bound|little changed|muted|pause|pauses|paused|treads? water|stabili[sz]es?|"
           r"stabili[sz]ed|sideways|subdued|in line with)\b")
ADJ_UP = _rx(r"\b(?:firmer|stronger|strong|higher|rising|surging|soaring|resurgent|robust|buoyant|hot|hotter|sticky|"
             r"stubborn|elevated|persistent|solid|resilient|tight|upbeat|accelerating)\s*(?:u\.?s\.?\s*)?(?:\w+\s)?$")
ADJ_DOWN = _rx(r"\b(?:weaker|weak|softer|soft|lower|falling|sliding|slumping|retreating|easing|cool|cooler|cooling|"
               r"tame|benign|sluggish|slowing|subdued|downbeat)\s*(?:u\.?s\.?\s*)?(?:\w+\s)?$")
CLAUSE = _rx(r"\s(?:as|after|amid|while|but|despite|ahead of|following|with|on|before|though|although|and|"
             r"because|since|when)\s|[,;:]|\s[-–—]\s")

GOLD = _rx(r"\b(?:gold|xau/?usd|xau|bullion|yellow metal|precious metals?)\b")
DOLLAR = _rx(r"\b(?:u\.?s\.? dollar|dollar index|dxy|greenback|dollar|usd)\b")
YIELDS = _rx(r"\b(?:treasury yields?|bond yields?|10[- ]year (?:treasury )?yields?|yields?|treasur(?:y|ies))\b")
INFL = _rx(r"\b(?:(?:core )?(?:cpi|pce|ppi)|inflation|consumer prices?|producer prices?|price pressures?)\b")
JOBS_POS = _rx(r"\b(?:non-?farm payrolls?|payrolls?|nfp|jobs report|job growth|jobs|hiring|employment|"
               r"job openings|jolts|labou?r market)\b")
JOBS_NEG = _rx(r"\b(?:unemployment(?: rate)?|jobless (?:claims|rate)|initial (?:jobless )?claims|continuing claims|"
               r"layoffs|job cuts)\b")
FED = _rx(r"\b(?:fed|fomc|federal reserve|federal open market committee)\b")
US = _rx(r"\b(?:u\.s\.|us|usa|america|american|fed|fomc|federal reserve|wall street|washington|treasury)\b")
FOREIGN = _rx(r"\b(?:german|germany|euro ?zone|euro area|europe|european|uk|u\.k\.|britain|british|japan|japanese|"
              r"china|chinese|australia|australian|canada|canadian|india|indian|france|french|italy|italian|spain|"
              r"spanish|swiss|switzerland|new zealand|korea|korean|brazil|brazilian|mexico|mexican|turkey|turkish|"
              r"russia|russian|tokyo|ecb|boj|boe|rba|rbnz|snb|boc|pboc|riksbank|norges)\b")
HAWK = _rx(r"(?:\b(?:rate|fed|interest[- ]rate)[- ]hikes?\b|\bhikes? (?:interest |benchmark |key )?rates?\b|"
           r"\braises? (?:interest |benchmark |key )?rates?\b|\brate increases?\b|"
           r"\b\d+ ?(?:bps?|basis[- ]points?) (?:rate )?(?:hike|increase)\b|"
           r"\b(?:another|bigger|more|further|jumbo|emergency) hikes?\b|"
           r"\bhike (?:bets|expectations|odds|fears|talk|risk)\b|\b(?:monetary|policy|fed) tightening\b|"
           r"\btighten(?:s|ing)? (?:monetary )?policy\b|\bquantitative tightening\b|\bhawkish\b|"
           r"\bhigher[- ]for[- ]longer\b|\brestrictive (?:policy|stance|rates|territory)\b)")
DOVE = _rx(r"(?:\b(?:rate|fed|interest[- ]rate)[- ]cuts?\b|\bcuts? (?:interest |benchmark |key )?rates?\b|"
           r"\blowers? (?:interest |benchmark |key )?rates?\b|\brate reductions?\b|"
           r"\b\d+ ?(?:bps?|basis[- ]points?) (?:rate )?(?:cut|reduction)\b|"
           r"\b(?:another|bigger|more|further|jumbo|emergency) cuts?\b|\bcut (?:bets|expectations|odds|hopes)\b|"
           r"\b(?:monetary|policy|fed) easing\b|\beasing (?:cycle|bias|path|policy)\b|\bdovish\b|"
           r"\b(?:fed|policy|dovish) pivot\b|\bquantitative easing\b|\bqe\b|\baccommodative\b)")
HOLD = _rx(r"\b(?:holds? (?:interest |benchmark |key )?rates?|keeps? (?:interest |benchmark |key )?rates?|"
           r"leaves? (?:interest |benchmark |key )?rates?|rates? unchanged|on hold|stands? pat)\b")
NEG_BEFORE = _rx(r"(?:\bno\b|\bnot\b|n't\b|\bunlikely\b|\bwithout\b|\bagainst\b|\brules? out\b|\bruled out\b|"
                 r"\brejects?\b|\bdismiss\w*|\bdoubts?\b|\bfar from\b|\btoo (?:early|soon)\b|\bpremature\b|"
                 r"\bdelay\w*|\bfewer\b|\bless likely\b|\bpush(?:es|ed)? back\b|\bscales? back\b|\bpares?\b|"
                 r"\bpared\b|\btrims?\b|\btrimmed\b|\bend of\b|\bends?\b|\bpauses?\b|\bpaused\b|\bhalts?\b|"
                 r"\bno rush\b|\bin no hurry\b)[^.;:,]{0,24}$")
NEG_AFTER = _rx(r"^[^.;:,]{0,22}\b(?:fade[sd]?|fading|dim(?:s|med)?|recede[sd]?|evaporate[sd]?|wane[sd]?|dashed|"
                r"shrink\w*|pared|trimmed|unwind\w*|collapse[sd]?|pushed back|delayed|off the table|"
                r"ruled out|unlikely)\b")
DECISION = _rx(r"(?:\bfomc statement\b|\brate decision\b|"
               r"\b(?:fed|fomc|federal reserve) (?:holds|keeps|leaves|raises|hikes|cuts|lowers|decides|delivers)\b|"
               r"\b(?:fed|fomc|federal reserve) (?:has |had )?(?:cut|raised|hiked|lowered|held|kept|left) "
               r"(?:interest |benchmark |policy |key )?rates?\b)")
GEO_STRONG = _rx(r"\b(?:war|wars|warfare|attack|attacks|attacked|airstrikes?|strikes? on|missiles?|invasion|invades?|"
                 r"invaded|bombing|bombings|bombed|bombs|shelling|offensive|retaliat\w+|hostilities|hormuz|blockade|coup|terror\w*|"
                 r"hostages?)\b")
GEO_WEAK = _rx(r"\b(?:troops|military|escalat\w+|tensions?|conflict|sanctions?|nuclear|drones?|geopolitic\w+)\b")
GEO_NOT = _rx(r"\b(?:trade war|price war|war of words|nuclear (?:power|energy|plant|reactor)|"
              r"(?:labor|labour|workers?|union|port|miners?) strikes?|bidding war|tariff war|currency war)\b")
GEO_DEESC = _rx(r"\b(?:cease-?fire|truce|peace (?:talks?|deal|agreement|plan|hopes?|accord|process|summit)|"
                r"de-?escalat\w+|withdrawal|armistice|diplomatic (?:breakthrough|solution)|"
                r"agree[sd]? to (?:end|halt|pause))\b")
GEO_DENT = _rx(r"\b(?:dent|dents|dented|dash|dashes|dashed|fade|fades|faded|fading|collapse|collapses|collapsed|"
               r"stall|stalls|stalled|falter|falters|faltered|fail|fails|failed|doubts?|threaten|threatens|"
               r"threatened|jeopardi[sz]es?|break down|breaks down|broke down|hits? snag)\b")
GEO_SEVERE = _rx(r"\b(?:declares? war|invasion|invades?|invaded|nuclear (?:strike|attack|test|weapons?)|"
                 r"missile (?:strike|attack|barrage)|attacks? on|strikes? on|launch(?:es|ed)? (?:an? )?"
                 r"(?:attack|strikes?|missiles?|offensive)|closes? (?:the )?strait|assassinat\w+|martial law|coup)\b")
OIL = _rx(r"\b(?:oil|crude|brent|wti|gas|lng|opec|gasoline|diesel)\b")
TRADE_ESC = _rx(r"\b(?:tariffs?|trade war|tariff war|trade tensions?|export (?:controls?|curbs?|bans?)|"
                r"import (?:duties|taxes)|retaliatory|trade restrictions?)\b")
TRADE_DEESC = _rx(r"\b(?:trade (?:deal|truce|agreement|pact|accord)|tariff (?:pause|relief|rollback|exemptions?|"
                  r"cuts?|truce)|(?:cuts?|lowers?|suspends?|removes?|eases?|delays?|pauses?) tariffs?)\b")
CBG = _rx(r"\b(?:central[- ]banks?|pboc|people's bank of china|reserve bank of india|rbi|national bank of poland|"
          r"nbp|official sector|gold reserves?|reserve managers?)\b")
BUY = _rx(r"\b(?:buy|buys|buying|bought|purchase|purchases|purchased|purchasing|add|adds|added|adding|"
          r"accumulat\w+|stockpil\w+|hoard\w*|demand)\b")
SELL = _rx(r"\b(?:sell|sells|selling|sold|sales?|cut|cuts|cutting|reduce|reduces|reduced|trim|trims|trimmed|"
           r"pause|pauses|paused|halt|halts|halted|stop|stops|stopped|slow|slows|slowed|slowing|offload\w*|dump\w*)\b")
LESS_BUYING = _rx(r"\b(?:slow\w*|cut\w*|reduc\w+|trim\w*|paus\w+|halt\w*|stop\w*|end(?:s|ed)?|less|fewer|lower|"
                  r"weaker|fall\w*|drop\w*|declin\w+)\s+(?:\w+\s){0,2}(?:purchas\w+|buying|demand|accumulation)\b")
ETF = _rx(r"\b(?:etfs?|etps?|spdr|gld|iau|exchange[- ]traded (?:funds?|products?))\b")
ETF_IN = _rx(r"\b(?:inflows?|add|adds|added|buy\w*|bought|rise|rises|rose|increase[sd]?|climb\w*|jump\w*|surge\w*|"
             r"attract\w*|pour\w*|record holdings)\b")
ETF_OUT = _rx(r"\b(?:outflows?|withdraw\w+|redemptions?|sell\w*|sold|fall|falls|fell|drop\w*|declin\w+|shed|sheds|"
              r"bleed\w*|exit\w*|dump\w*|liquidat\w+)\b")
DEMAND = _rx(r"\b(?:world gold council|wgc|gold demand|physical (?:gold )?demand|jewel(?:le)?ry demand|"
             r"bar and coin|gold imports?|gold premiums?|demand for gold|retail demand|investment demand)\b")
RISK_OFF = _rx(r"(?:\bsafe[- ]haven (?:demand|flows?|bid|buying|appeal|rush)\b|\bflight to (?:safety|quality)\b|"
               r"\brisk aversion\b|\brisk[- ]off\b|\b(?:stock|stocks|equity|equities|market|markets|tech|global|bond) "
               r"(?:sell-?off|rout|plunge[sd]?|tumble[sd]?|sink|sinks|slump[sd]?|crash\w*|meltdown|turmoil|panic)\b|"
               r"\bwall street (?:plunges?|tumbles?|sinks?|slumps?|slides?|falls?|drops?)\b|"
               r"\brecession (?:fears?|risks?|worries)\b|\bbanking crisis\b|\bbank (?:failures?|collapse|run)\b|"
               r"\bdebt[- ]ceiling\b|\bgovernment shutdown\b|\bcredit (?:downgrade|rating cut)\b|"
               r"\bdefault (?:fears?|risk)\b|\bvix (?:jumps?|spikes?|surges?)\b|"
               r"\bfinancial (?:crisis|stress|instability)\b|"
               r"\b(?:economic|political|policy|geopolitical|election|fiscal) uncertaint\w+)")
RISK_ON = _rx(r"(?:\brisk[- ]on\b|\brisk appetite (?:returns|improves|grows)\b|"
              r"\b(?:stocks|equities|wall street) (?:rally|rallies|surge[sd]?|soars?|hits? record)\b|"
              r"\b(?:safe[- ])?haven demand (?:fades|wanes|eases|cools)\b)")
NOISE = _rx(r"(?:\bg/t\b|\bdrill(?:s|ing|ed)?\b|\bintersect\w*|\bassays?\b|\bNPV\b|\bfeasibility\b|\bearnings call\b|"
            r"\bq[1-4]\b.{0,24}(?:results|earnings|report|highlights)|\bquarterly results\b|"
            r"\b(?:gold|mining|copper-gold|silver) (?:project|mine|mines|miner|miners|corp\.?|inc\.?|ltd\.?|plc|"
            r"resources?|exploration|explorer|deposit|royalt\w+)\b|\b(?:tsx|tsxv|asx|nyse|otcqb|otcqx|lse|cse)\s*[:.]|"
            r"\bprivate placement\b|\bacquisition of\b|\bto acquire\b|\bstake in\b|\bolympic\w*|\bgold medals?\b|"
            r"\bgolden\b|\bgold coast\b|\bgold card\b|\bgold standard\b|\bbitcoin\b|\bcrypto\w*|\bstablecoins?\b|"
            r"\btokeni[sz]ed\b|\bethereum\b|\baltcoins?\b|\bdogecoin\b|\bsolana\b|\bxrp\b|"
            r"\bgold (?:rate|price)s?,? (?:today|in (?:india|pakistan|dubai|uae|saudi|kuwait|qatar|bangladesh|nepal|"
            r"sri lanka|egypt|philippines|malaysia|vietnam|nigeria|kenya|chennai|mumbai|delhi|kolkata|hyderabad|"
            r"bangalore|bengaluru|kerala|ahmedabad|pune))\b|\bgold and silver rates today\b|"
            r"\b(?:24|22|20|18)\s?k(?:arat|t)?\b|\bper (?:tola|gram|10 ?grams?|sovereign)\b|\bjewell?ery prices\b|"
            r"\brates on \w+ \d+|\bspot gold price in dollar\b|\bproduction (?:guidance|results)\b|"
            r"\ball-in sustaining\b|\bmining (?:company|firm|stocks?)\b|\bgold stocks?\b|\bmcx\b|\blakh\b|"
            r"\brs\.? ?\d|₹|\btk\.? ?\d|\bbhori\b|\bbhari\b|/10 ?g\b|\bper (?:ounce|oz) in (?!dollars)|"
            r"\b(?:corp|ltd|inc|plc)\.? stock\b|\bstock \([a-z.]{1,6}\)|\((?:nyse|nasdaq|tsx|asx|lse|otc)[:\s]|"
            r"\b(?:barrick|newmont|kinross|anglogold|gold fields|equinox gold|alamos|northern star|agnico|"
            r"harmony gold|sibanye|franco-nevada|wheaton|b2gold|endeavour mining|evolution mining|zijin)\b)")
# analise de outro ativo (par de moedas, prata, platina...) nao e noticia para o ouro
OTHER_ASSET = _rx(r"^.{0,25}(?:\b(?!xau)[a-z]{3}/(?!usd\b.{0,3}gold)[a-z]{3}\b|\bsilver price\b|\bplatinum\b|"
                  r"\bpalladium\b|\bcopper\b|\bxag\b)")
PREVIEW_HARD = _rx(r"(?:\bpreview\b|\bwhat to (?:expect|watch|know)\b|\bweek ahead\b|\bheads up\b|"
                   r"\bdistribution of forecasts\b|\bdue (?:today|tomorrow|this week|later)\b|\bcountdown\b)")
PREVIEW = _rx(r"(?:\bpreview\b|\bwhat to (?:expect|watch|know)\b|\bweek ahead\b|\bahead of\b|\bawaits?\b|\bawaiting\b|"
              r"\bbrace[sd]? for\b|\bbracing for\b|\beyes? on\b|\bin focus\b|\blooms?\b|"
              r"\bdue (?:today|tomorrow|this week|later)\b|\bheads up\b|\bdistribution of forecasts\b|"
              r"\btakes? cent(?:re|er) stage\b|\bin the spotlight\b|\bcountdown\b|"
              r"\bbefore (?:the )?(?:fed|cpi|nfp|payrolls|fomc|data|inflation|jobs)\b)")
RUMOR = _rx(r"(?:\bsources? (?:say|says|said)\b|\bsources:|\breportedly\b|\breports? (?:say|says|suggest|suggests|"
            r"claim|claims)\b|\brumou?rs?\b|\bunconfirmed\b|\bsaid to\b|\bpeople familiar\b|"
            r"\baccording to (?:sources|reports?|a report)\b|\bspeculation\b|\balleged(?:ly)?\b|\bclaims? that\b|"
            r"\bconsider(?:s|ing)\b|\bmull(?:s|ing)\b|\bweigh(?:s|ing) (?:a |an )?(?:plan|move|option|cut|hike)\b|"
            r"\bleak(?:s|ed)?\b)")
ANALYSIS = _rx(r"(?:(?<!tops )(?<!beats )(?<!above )(?<!below )(?<!misses )(?<!exceeds )\bforecasts?\b|\boutlook\b|\bprediction\b|\bpredicts?\b|\bprice target\b|\btechnical\b|"
               r"\banalysis\b|\banalysts?\b|\bstrategists?\b|\bhere's (?:why|what)\b|^why\b|^how\b|"
               r"\bshould (?:you|investors)\b|\bis it time\b|\bopinion\b|\bcommentary\b|\bexplained\b|\bexplainer\b|"
               r"\?|\bbullish\b|\bbearish\b|\belliott\b|\bfibonacci\b|\bkey levels\b|\bwrap\b)")
EXPECT = _rx(r"(?:\bexpected to\b|\bexpects?\b|(?<!above )(?<!below )(?<!beats )(?<!tops )(?<!misses )(?<!exceeds )"
             r"\bexpectations?\b|\bbets?\b|\bwagers?\b|\bodds\b|\bpric(?:e|es|ed|ing) in\b|\blikely\b|\bpoised\b|"
             r"\bset to\b|\bhopes?\b|\bfears?\b|\bconcerns?\b|\bworr(?:y|ies)\b|\bprospects?\b|\bcould\b|\bmight\b|"
             r"\bmay\b(?! \d)|\bin play\b|\bon the table\b)")
STATEMENT = _rx(r"(?:\bsays?\b|\bsaid\b|\bwarns?\b|\burges?\b|\bcalls? for\b|\bbacks?\b|\bsignals?\b|\bhints?\b|"
                r"\bfloats?\b|\bsees\b|\bfavors?\b|\bopen to\b|\bcase for\b)")
NUM_VS = _rx(r"([+-]?\d+(?:[.,]\d+)?)\s?(%|k|m|bps?)?(?:\s?[a-z]/[a-z])?\s+(?:vs\.?|versus)\s+"
             r"([+-]?\d+(?:[.,]\d+)?)\s?(%|k|m|bps?)?(?:\s?[a-z]/[a-z])?\s+(?:expected|exp\.?|estimates?|est\.?|"
             r"forecast|consensus)\b")
FED_TOPIC = _rx(r"\b(?:monetary policy|econom\w+|inflation|labou?r market|outlook|interest rates?|balance sheet|"
                r"financial stability|dual mandate|price stability|employment)\b")

# (categoria, variante) -> (sinal para o ouro, rotulo, justificativa economica, consequencia possivel)
EXPLAIN = {
    ("fed", "hawk"): (-1, "Juros dos EUA: tom mais duro",
                      "Juros mais altos (ou altos por mais tempo) elevam o rendimento dos títulos americanos e "
                      "fortalecem o dólar. O ouro não paga juros e fica menos atraente.",
                      "Pressão de baixa no XAU/USD enquanto o mercado aumentar a aposta em juros altos."),
    ("fed", "dove"): (1, "Juros dos EUA: tom mais brando",
                      "Juros mais baixos derrubam o rendimento dos títulos e tendem a enfraquecer o dólar. "
                      "Fica mais barato manter ouro.",
                      "Apoio de alta para o XAU/USD se a aposta em cortes de juros crescer."),
    ("fed", "mixed"): (0, "Juros dos EUA: sinais mistos",
                       "A manchete traz sinais nos dois sentidos (mais duro e mais brando).",
                       "Direção indefinida; espere a reação do preço."),
    ("fed", "event"): (0, "Federal Reserve",
                       "Menciona o Federal Reserve sem indicar a direção dos juros.",
                       "Pode aumentar a volatilidade em torno do evento."),
    ("inflation", "hot"): (-1, "Inflação dos EUA acima do esperado",
                           "Inflação forte faz o mercado esperar juros mais altos; no curto prazo isso sobe os "
                           "rendimentos e o dólar.",
                           "Pressão de baixa no curto prazo. A proteção contra a inflação só costuma ajudar o "
                           "ouro quando o juro real cai."),
    ("inflation", "cool"): (1, "Inflação dos EUA mais fraca",
                            "Inflação fraca abre espaço para juros menores, o que derruba rendimentos e dólar.",
                            "Apoio de alta para o XAU/USD."),
    ("inflation", "inline"): (0, "Inflação dos EUA em linha com o esperado",
                              "O dado veio igual ao esperado: sem surpresa, as apostas de juros tendem a não mudar.",
                              "Reação costuma ser curta; a direção depende dos detalhes do relatório."),
    ("inflation", "event"): (0, "Inflação dos EUA",
                             "Fala de inflação sem dizer se veio acima ou abaixo do esperado.",
                             "Sem direção clara pela manchete."),
    ("jobs", "strong"): (-1, "Emprego nos EUA forte",
                         "Mercado de trabalho forte permite ao Fed manter ou subir os juros; rendimentos e dólar "
                         "tendem a subir.",
                         "Pressão de baixa no XAU/USD."),
    ("jobs", "weak"): (1, "Emprego nos EUA fraco",
                       "Emprego fraco aumenta a chance de juros menores e a procura por proteção.",
                       "Apoio de alta para o XAU/USD."),
    ("jobs", "inline"): (0, "Emprego nos EUA em linha com o esperado",
                         "O dado veio igual ao esperado: sem surpresa para as apostas de juros.",
                         "Reação costuma ser curta."),
    ("jobs", "event"): (0, "Emprego nos EUA",
                        "Fala do mercado de trabalho sem dizer se veio forte ou fraco.",
                        "Sem direção clara pela manchete."),
    ("dollar", "up"): (-1, "Dólar em alta",
                       "O ouro é cotado em dólar: dólar mais forte encarece o metal para quem usa outras moedas "
                       "e costuma pesar no preço.",
                       "Pressão de baixa enquanto o dólar subir."),
    ("dollar", "down"): (1, "Dólar em queda",
                         "Dólar mais fraco barateia o ouro para compradores de fora dos EUA.",
                         "Apoio de alta enquanto o dólar ceder."),
    ("yields", "up"): (-1, "Juros dos títulos dos EUA em alta",
                       "Rendimento maior nos títulos aumenta o custo de oportunidade de segurar ouro.",
                       "Pressão de baixa enquanto os rendimentos subirem."),
    ("yields", "down"): (1, "Juros dos títulos dos EUA em queda",
                         "Rendimento menor nos títulos reduz o custo de oportunidade de segurar ouro.",
                         "Apoio de alta enquanto os rendimentos caírem."),
    ("yields", "event"): (0, "Títulos do Tesouro dos EUA",
                          "Fala dos títulos americanos sem indicar a direção dos rendimentos.",
                          "Sem direção clara pela manchete."),
    ("geo", "esc"): (1, "Tensão geopolítica",
                     "Conflitos e sanções aumentam a procura por ativos de proteção, como o ouro.",
                     "Apoio de alta; costuma perder força rápido se a tensão não escalar."),
    ("geo", "deesc"): (-1, "Alívio geopolítico",
                       "Trégua ou negociação reduz a procura por proteção.",
                       "Pode tirar parte do prêmio de risco do ouro."),
    ("geo", "mixed"): (0, "Geopolítica: sinais mistos",
                       "A manchete traz tensão e alívio ao mesmo tempo.",
                       "Direção indefinida."),
    ("trade", "esc"): (1, "Tarifas e disputa comercial",
                       "Tarifas elevam a incerteza sobre crescimento e inflação e aumentam a procura por proteção.",
                       "Apoio de alta; o efeito pode ser limitado se o dólar subir junto."),
    ("trade", "deesc"): (-1, "Alívio comercial",
                         "Acordo ou trégua comercial reduz a incerteza e a procura por proteção.",
                         "Pode pesar no ouro no curto prazo."),
    ("cb_gold", "buy"): (1, "Bancos centrais comprando ouro",
                         "Compras de bancos centrais são uma demanda grande e pouco sensível ao preço.",
                         "Sustentação de médio prazo; raramente move o preço no mesmo dia."),
    ("cb_gold", "sell"): (-1, "Bancos centrais reduzindo compras de ouro",
                          "Menos compras (ou vendas) de bancos centrais tiram um apoio importante da demanda.",
                          "Peso de médio prazo sobre o preço."),
    ("etf", "in"): (1, "Entrada de dinheiro em ETFs de ouro",
                    "Entradas em ETFs mostram investidores aumentando a posição em ouro.",
                    "Apoio de alta de curto a médio prazo."),
    ("etf", "out"): (-1, "Saída de dinheiro de ETFs de ouro",
                     "Saídas de ETFs mostram investidores reduzindo a posição em ouro.",
                     "Pressão de baixa de curto a médio prazo."),
    ("demand", "up"): (1, "Demanda global por ouro em alta",
                       "Mais compras físicas e de investimento sustentam o preço.",
                       "Apoio de médio prazo; pouco efeito no intraday."),
    ("demand", "down"): (-1, "Demanda global por ouro em queda",
                         "Menos compras físicas e de investimento tiram sustentação do preço.",
                         "Peso de médio prazo; pouco efeito no intraday."),
    ("demand", "event"): (0, "Demanda global por ouro",
                          "Fala da demanda por ouro sem indicar direção.",
                          "Sem direção clara pela manchete."),
    ("risk", "off"): (1, "Aversão a risco",
                      "Quedas fortes nas bolsas e medo de crise levam investidores a ativos de proteção.",
                      "Apoio de alta; em pânicos de liquidez o ouro pode cair junto no primeiro momento."),
    ("risk", "on"): (-1, "Apetite por risco",
                     "Com o mercado otimista, cai a procura por proteção.",
                     "Leve pressão de baixa."),
    ("recap", "up"): (0, "Relato: ouro em alta",
                      "A manchete descreve um movimento do ouro que já aconteceu; não é um fato novo.",
                      "Já está no preço."),
    ("recap", "down"): (0, "Relato: ouro em queda",
                        "A manchete descreve um movimento do ouro que já aconteceu; não é um fato novo.",
                        "Já está no preço."),
    ("recap", "flat"): (0, "Relato: ouro estável",
                        "A manchete descreve o comportamento do preço; não é um fato novo.",
                        "Já está no preço."),
}
CAT_LABEL = {"fed": "Federal Reserve e juros dos EUA", "inflation": "Inflação dos EUA", "jobs": "Emprego nos EUA",
             "dollar": "Dólar", "yields": "Juros dos títulos dos EUA", "geo": "Geopolítica",
             "trade": "Comércio e tarifas", "cb_gold": "Bancos centrais e ouro", "etf": "ETFs de ouro",
             "demand": "Demanda por ouro", "risk": "Humor do mercado", "recap": "Movimento do preço"}
PRIORITY = ("fed", "inflation", "jobs", "geo", "trade", "cb_gold", "etf", "dollar", "yields", "risk", "demand", "recap")
BASE_LEVEL = {"fed": 2, "inflation": 2, "jobs": 2, "geo": 2, "trade": 1, "cb_gold": 2, "etf": 1, "dollar": 2,
              "yields": 2, "risk": 2, "demand": 1, "recap": 1}
LEVELS = {1: "baixo", 2: "médio", 3: "alto"}
STANCES = {
    "oficial": ("Comunicado oficial", True), "dado": ("Dado divulgado", True), "fato": ("Fato noticiado", True),
    "declaracao": ("Declaração de autoridade", True), "expectativa": ("Expectativa do mercado", False),
    "previa": ("Prévia de evento", False), "nao_confirmado": ("Não confirmado", False),
    "analise": ("Análise ou opinião", False), "relato": ("Relato de preço", True),
}
REL_W = {"alto": 3.0, "médio": 1.5, "baixo": 0.5}
STANCE_W = {"oficial": 1.0, "dado": 1.0, "fato": 1.0, "declaracao": 0.8, "expectativa": 0.4, "previa": 0.0,
            "nao_confirmado": 0.25, "analise": 0.2, "relato": 0.0}


def _dir_near(text, m, extra=22):
    """Direcao ('up' | 'down' | 'flat' | None) dita sobre o assunto casado em m."""
    tail = text[m.end(): m.end() + 60]
    cut = CLAUSE.search(tail)
    seg = tail[:cut.start()] if cut else tail
    best = None
    for name, rx in (("up", UP), ("down", DOWN), ("flat", FLAT)):
        mm = rx.search(seg)
        if mm and (best is None or mm.start() < best[1]):
            best = (name, mm.start())
    if best:
        return best[0]
    head = text[max(0, m.start() - extra): m.start()]
    last = None
    for c in CLAUSE.finditer(head):
        last = c
    if last:
        head = head[last.end():]
    if ADJ_UP.search(head):
        return "up"
    if ADJ_DOWN.search(head):
        return "down"
    return None


def _dir_any(text, rx):
    """Primeira direcao encontrada entre todas as ocorrencias do assunto; (achou o assunto?, direcao)."""
    found = False
    for m in rx.finditer(text):
        found = True
        d = _dir_near(text, m)
        if d:
            return True, d
    return found, None


def _near(text, m, rx, after=45, before=28):
    return bool(rx.search(text[m.end(): m.end() + after]) or rx.search(text[max(0, m.start() - before): m.start()]))


def _num_surprise(text):
    """'+0.3% vs +0.2% expected' -> 1 (acima), -1 (abaixo), 0 (igual); None se nao houver."""
    m = NUM_VS.search(text)
    if not m:
        return None
    try:
        a, b = float(m.group(1).replace(",", ".")), float(m.group(3).replace(",", "."))
    except ValueError:
        return None
    ua, ub = (m.group(2) or "").lower(), (m.group(4) or "").lower()
    if ua and ub and ua.rstrip("s") != ub.rstrip("s"):
        return None
    return 1 if a > b else (-1 if a < b else 0)


def _policy(text):
    """-> (n. de sinais duros, n. de sinais brandos), ja tratando negacoes ('rate-cut hopes fade')."""
    hawk = dove = 0
    for rx, is_hawk in ((HAWK, True), (DOVE, False)):
        for m in rx.finditer(text):
            flip = bool(NEG_BEFORE.search(text[max(0, m.start() - 40): m.start()]) or
                        NEG_AFTER.search(text[m.end(): m.end() + 40]))
            if is_hawk != flip:
                hawk += 1
            else:
                dove += 1
    return hawk, dove


def _drivers(t):
    gold = bool(GOLD.search(t))
    foreign = bool(FOREIGN.search(t)) and not US.search(t)
    out = []
    # --- juros / Fed
    hawk, dove = _policy(t)
    fed = bool(FED.search(t))
    if (hawk or dove or fed) and not (foreign and not gold):
        if hawk and dove:
            out.append(("fed", "mixed"))
        elif hawk:
            out.append(("fed", "hawk"))
        elif dove:
            out.append(("fed", "dove"))
        elif fed:
            out.append(("fed", "event"))
    # --- dados dos EUA
    num = {"up": 1, "down": -1, "flat": 0}
    surprise = _num_surprise(t)
    has_infl, d = _dir_any(t, INFL)
    if has_infl and not foreign:
        d = surprise if surprise is not None else num.get(d)
        out.append(("inflation", "event" if d is None else ("hot" if d > 0 else ("cool" if d < 0 else "inline"))))
    if not foreign and not NOISE_JOBS.search(t):
        has_neg, dneg = _dir_any(t, JOBS_NEG)
        has_pos, dpos = _dir_any(t, JOBS_POS)
        if has_neg or has_pos:
            d, inv = (dneg, -1) if has_neg else (dpos, 1)
            d = surprise if surprise is not None and not has_infl else num.get(d)
            out.append(("jobs", "event" if d is None else ("inline" if d == 0 else ("strong" if d * inv > 0 else "weak"))))
    # --- dolar e rendimentos
    has, d = _dir_any(t, DOLLAR)
    if d in ("up", "down"):
        out.append(("dollar", d))
    has, d = _dir_any(t, YIELDS)
    if has and not foreign:
        out.append(("yields", d if d in ("up", "down") else "event"))
    # --- geopolitica e comercio
    core = GEO_NOT.sub(" ", t)
    esc = GEO_STRONG.search(core) or (gold and GEO_WEAK.search(core))   # sem citar o ouro, so fato grave
    de = GEO_DEESC.search(core)
    if de and (GEO_DENT.search(core) or (esc and re.search(r"\bdespite\b", core, re.I))):
        out.append(("geo", "esc"))
    elif esc and de:
        out.append(("geo", "mixed"))
    elif esc:
        out.append(("geo", "esc"))
    elif de:
        out.append(("geo", "deesc"))
    if TRADE_DEESC.search(t):
        out.append(("trade", "deesc"))
    elif TRADE_ESC.search(t):
        out.append(("trade", "esc"))
    # --- fluxo e demanda (so quando a manchete fala de ouro)
    if gold:
        m = CBG.search(t)
        if m and not (hawk or dove):
            if LESS_BUYING.search(t):
                out.append(("cb_gold", "sell"))
            elif _near(t, m, BUY):
                out.append(("cb_gold", "buy"))
            elif _near(t, m, SELL):
                out.append(("cb_gold", "sell"))
        elif m and re.search(r"central[- ]banks? (?:demand|buying|purchases)", t, re.I):
            out.append(("cb_gold", "buy"))
        m = ETF.search(t)
        if m:
            if _near(t, m, ETF_IN):
                out.append(("etf", "in"))
            elif _near(t, m, ETF_OUT):
                out.append(("etf", "out"))
        m = DEMAND.search(t)
        if m:
            d = _dir_near(t, m)
            out.append(("demand", d if d in ("up", "down") else "event"))
    # --- humor do mercado
    if RISK_OFF.search(t):
        out.append(("risk", "off"))
    elif RISK_ON.search(t):
        out.append(("risk", "on"))
    return out, gold


NOISE_JOBS = _rx(r"\b(?:jobs? (?:cuts? at|at risk at)|steve jobs|mining jobs)\b")


def _official(kind, title):
    if kind == "fed_speech":
        if not FED_TOPIC.search(title):
            return None
        return {"category": "fed", "variant": "event", "label": "Discurso de membro do Fed", "sign": 0,
                "stance": "oficial", "level": 2, "recap": None,
                "why": "Discurso oficial de membro do Federal Reserve. O tom (mais duro ou mais brando com a "
                       "inflação) não aparece no título: só lendo o texto.",
                "effect": "Pode mexer nas apostas de juros e, por tabela, no dólar e no ouro.", "notes": []}
    low = title.lower()
    table = (
        (r"fomc statement|federal open market committee statement", 3, "Decisão de juros do Fed (comunicado oficial)"),
        (r"minutes of the federal open market committee", 3, "Ata do FOMC"),
        (r"economic projections", 3, "Projeções econômicas do Fed"),
        (r"beige book", 2, "Livro Bege do Fed"),
        (r"monetary policy report|implementation note|balance sheet|federal funds|interest on reserve", 2,
         "Comunicado de política monetária do Fed"),
        (r"discount rate", 1, "Ata das reuniões sobre a taxa de redesconto"),
    )
    for pat, level, label in table:
        if re.search(pat, low):
            return {"category": "fed", "variant": "event", "label": label, "sign": 0, "stance": "oficial",
                    "level": level, "recap": None,
                    "why": "Documento oficial do Federal Reserve. O efeito depende do conteúdo (mais duro ou mais "
                           "brando com os juros), que o título não revela.",
                    "effect": "Costuma aumentar a volatilidade do ouro na divulgação; veja o texto oficial no link.",
                    "notes": []}
    return None


def classify(title, official=None, tier=2):
    """Classifica uma manchete. -> dict, ou None se nao interessa ao ouro."""
    t = " ".join((title or "").split())
    if not t:
        return None
    if official:
        return _official(official, t)
    if NOISE.search(t) or (OTHER_ASSET.search(t) and not re.match(r"^.{0,12}\b(?:gold|xau)", t, re.I)):
        return None
    drivers, gold = _drivers(t)
    question = "?" in t
    if question:
        # o que esta dentro da pergunta nao e afirmado: so valem os fatores do resto da manchete
        stated = " ".join(part for part in re.split(r"(?<=[.:;,])\s+|\s[-–—]\s", t) if "?" not in part)
        drivers = _drivers(stated)[0] if stated.strip() else []
    recap = None
    m = GOLD.search(t)
    if m and m.start() <= 30:
        recap = _dir_near(t, m)
    if not gold:
        # sem citar o ouro, so interessa o que mexe diretamente com juros, dolar, risco e geopolitica
        drivers = [d for d in drivers if d[0] in ("fed", "inflation", "jobs", "dollar", "yields", "geo", "trade",
                                                  "risk")]
        if drivers and all(d == ("fed", "event") for d in drivers):
            if not (DECISION.search(t) or HOLD.search(t) or STATEMENT.search(t)):
                drivers = []
    strong = [d for d in drivers if d[1] != "event"]
    if strong:
        drivers = strong
    if not drivers and recap is None:
        return None
    if not drivers:
        drivers = [("recap", recap)]
    drivers.sort(key=lambda d: PRIORITY.index(d[0]))
    primary = drivers[0]
    signs = {EXPLAIN[d][0] for d in drivers} - {0}
    sign = signs.pop() if len(signs) == 1 else 0
    mixed = len({EXPLAIN[d][0] for d in drivers} - {0}) > 1

    numeric = _num_surprise(t) is not None and primary[0] in ("inflation", "jobs")
    waiting = bool(PREVIEW.search(t))
    if numeric:
        stance = "dado"
    elif PREVIEW_HARD.search(t) or (waiting and sign == 0):
        stance = "previa"
    elif RUMOR.search(t):
        stance = "nao_confirmado"
    elif ANALYSIS.search(t) or tier == 3:
        stance = "analise"
    elif primary[0] == "fed" and DECISION.search(t):
        stance = "fato"               # decisao de juros anunciada
    elif FED.search(t) and STATEMENT.search(t):
        stance = "declaracao"
    elif EXPECT.search(t):
        stance = "expectativa"
    elif primary[0] == "recap":
        stance = "relato"
    else:
        stance = "fato"
    if stance == "previa":
        sign, mixed = 0, False
    if stance == "analise" and sign == 0:
        return None                   # opiniao sem fato e sem direcao: nao ajuda a decidir

    level = BASE_LEVEL[primary[0]]
    if stance == "dado":
        level = 3
    elif primary[0] == "fed" and stance == "fato" and DECISION.search(t):
        level = 3
    if primary[0] in ("geo", "trade") and not gold:
        level = 1                 # sem citar o ouro: contexto, salvo fato grave ou varios veiculos
    if primary[0] == "geo" and stance == "fato" and GEO_SEVERE.search(t) and not OIL.search(t):
        level += 1
    if primary[1] == "event" and not (primary[0] == "fed" and DECISION.search(t)):
        level = 1                 # cita o assunto sem dizer para que lado
    if stance == "analise" or tier == 3:
        level = 1
    elif stance in ("expectativa", "previa", "nao_confirmado"):
        level = min(level, 2)
    if recap is not None and primary[0] != "recap":
        level = min(level, 2)     # a manchete relata o preco; o fato original tem manchete propria

    label = EXPLAIN[primary][1]
    if stance == "previa":
        label = CAT_LABEL[primary[0]]
        why = "Prévia de um evento que ainda não aconteceu."
        effect = "A direção só fica clara com o resultado; costuma haver mais volatilidade na divulgação."
    elif mixed:
        why = "Fatores opostos na mesma manchete. " + " ".join(
            "%s: %s" % (EXPLAIN[d][1], EXPLAIN[d][2]) for d in drivers[:2])
        effect = "Direção indefinida: os fatores se compensam. Espere a reação do preço."
    else:
        why, effect = EXPLAIN[primary][2], EXPLAIN[primary][3]
    notes = []
    if stance == "nao_confirmado":
        notes.append("Informação não confirmada (fontes anônimas, rumor ou intenção): trate com cautela.")
    elif stance == "analise":
        notes.append("Análise ou opinião, não é fato novo.")
    elif stance == "expectativa":
        notes.append("Fala de expectativas do mercado, não de um fato consumado.")
    if waiting and stance != "previa":
        notes.append("A manchete cita um evento que ainda vai acontecer.")
    if question and stance != "previa":
        notes.append("Parte da manchete é uma pergunta, não uma afirmação.")
    if recap is not None and primary[0] != "recap":
        notes.append("A manchete relata um movimento do preço que já aconteceu.")
    return {"category": primary[0], "variant": primary[1], "label": label, "sign": sign,
            "stance": stance, "level": level, "recap": recap, "why": why, "effect": effect, "notes": notes,
            "drivers": [{"category": d[0], "variant": d[1], "label": EXPLAIN[d][1], "sign": EXPLAIN[d][0]}
                        for d in drivers]}


# ---------------------------------------------------------------- agrupar duplicatas

STOP = frozenset("the a an of to in on for and or as at by with from after amid over into is are was be its it "
                 "this that says say said new news update live today".split())


def tokens(title):
    words = re.sub(r"[^a-z0-9%.]+", " ", title.lower()).split()
    return frozenset(w.strip(".") for w in words if len(w.strip(".")) > 2 and w not in STOP)


def similar(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def cluster(items, threshold=0.7, window=24 * 3600):
    """Junta manchetes da mesma noticia. A primeira publicacao representa o grupo."""
    groups = []
    for it in sorted(items, key=lambda x: (x["published"], x["id"])):
        tk = it["_tokens"]
        home = None
        for g in reversed(groups):        # os grupos estao em ordem de tempo: so os recentes interessam
            if it["published"] - g["first"]["published"] > window:
                break
            if similar(tk, g["first"]["_tokens"]) >= threshold:
                home = g                  # continua: fica com o grupo mais antigo dentro da janela
        if home is None:
            groups.append({"first": it, "members": [it]})
        else:
            home["members"].append(it)
    return groups


# -------------------------------------------------------- reacao do preco e balanco

def sigma5(series, last=600):
    """Desvio-padrao das variacoes de 5 minutos do ouro (barras consecutivas)."""
    pts = series[-last:]
    diffs = [b[1] - a[1] for a, b in zip(pts, pts[1:]) if 0 < b[0] - a[0] <= 330]
    if len(diffs) < 30:
        return None
    mean = sum(diffs) / len(diffs)
    return math.sqrt(sum((d - mean) ** 2 for d in diffs) / (len(diffs) - 1))


def reaction(published, sign, series, now, step=300):
    """O preco ja reagiu? series = [(inicio da barra de 5 min, fechamento)] do ouro, crescente.

    Mede o movimento desde o ultimo fechamento ANTES da publicacao, em multiplos do que
    seria normal para o tempo decorrido (passeio aleatorio). Nao prova causa.
    """
    if not series or now - published > REACTION_MAX_AGE:
        return {"state": "antiga" if series else "sem_dados"}
    sd = sigma5(series)
    before = [p for p in series if p[0] + step <= published]
    after = [p for p in series if p[0] + step > published]
    if sd is None or sd <= 0 or not before or not after:
        return {"state": "sem_dados"}
    p0, last = before[-1][1], after[-1]
    elapsed = max(step, min(now, last[0] + step) - published)
    move = last[1] - p0
    z = move / (sd * math.sqrt(elapsed / float(step)))
    out = {"move": round(move, 2), "z": round(z, 2), "minutes": int(elapsed // 60), "price_before": round(p0, 2)}
    if abs(z) < 1.0:
        out["state"] = "sem_reacao"
    elif sign == 0:
        out["state"] = "moveu"
    else:
        out["state"] = "a_favor" if z * sign > 0 else "contra"
    return out


def balance(items, now, window=6 * 3600):
    """Saldo das noticias das ultimas horas. So serve de contexto, nunca de gatilho.

    Cada tema (ex.: "juros: tom mais duro") conta uma vez so, pelo item de maior peso:
    dez veiculos repetindo a mesma historia nao valem mais do que um.
    """
    themes = {}
    for it in items:
        age = now - it["published"]
        if age > window or age < -600 or it["impact"] == "incerto":
            continue
        w = REL_W[it["relevance"]] * STANCE_W[it["stance"]] * max(0.25, 1.0 - age / float(window))
        if w <= 0:
            continue
        s = 1 if it["impact"] == "positivo" else -1
        key = (it.get("category"), s)
        if key not in themes or w > themes[key]["weight"]:
            themes[key] = {"label": it.get("label") or "", "sign": s, "weight": round(w, 2), "id": it["id"],
                           "count": themes.get(key, {}).get("count", 0)}
        themes[key]["count"] += 1
    rows = sorted(themes.values(), key=lambda x: -x["weight"])
    score = sum(r["sign"] * r["weight"] for r in rows)
    d = 1 if score >= 2.0 else (-1 if score <= -2.0 else 0)
    label = {1: "favorável ao ouro", -1: "desfavorável ao ouro", 0: "sem direção clara"}[d]
    return {"score": round(score, 2), "positive": sum(1 for r in rows if r["sign"] > 0),
            "negative": sum(1 for r in rows if r["sign"] < 0), "label": label, "dir": d,
            "window_h": window // 3600, "themes": rows[:6]}


# ------------------------------------------------------------------------- monitor

class NewsMonitor:
    def __init__(self, sources=None, fetch=None, clock=time.time, period=PERIOD, retry_wait=1.5):
        self.sources = list(sources if sources is not None else SOURCES)
        self.fetch, self.clock, self.period, self.retry_wait = fetch or http_get, clock, period, retry_wait
        self.lock = threading.Lock()
        self.raw = {}                # id -> manchete classificada (uma por veiculo)
        self.groups = []             # noticias agrupadas, da mais nova para a mais antiga
        self.status = {s["id"]: {"id": s["id"], "name": s["name"], "ok": None, "items": 0, "kept": 0,
                                 "error": None, "last_ok": None} for s in self.sources}
        self.last_run = self.started = None
        self.cycles = 0
        self.dropped = {"sem_data": 0, "antiga": 0, "futuro": 0, "veiculo": 0, "irrelevante": 0}
        self.busy = threading.Lock()
        self.path = None

    # -- historico em disco (as noticias dos ultimos dias sobrevivem ao reinicio do programa)
    def attach(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            now = self.clock()
            loaded = {}
            for it in data.get("items", []):
                if not isinstance(it, dict) or not {"id", "title", "published", "source", "stance", "level"} <= set(it):
                    continue
                if now - it["published"] > HISTORY_AGE or it["published"] > now + 600:
                    continue
                it["_tokens"] = tokens(it["title"])
                it.setdefault("first_seen", it["published"])
                loaded[it["id"]] = it
            with self.lock:
                for key, it in loaded.items():
                    self.raw.setdefault(key, it)
                self.groups = self._group(now)
        except (OSError, ValueError, TypeError, KeyError):
            pass                          # sem historico (ou arquivo danificado): comeca do zero

    def _save(self):
        if not self.path:
            return
        try:
            items = [{k: v for k, v in it.items() if not k.startswith("_")} for it in self.raw.values()]
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"saved": int(self.clock()), "items": items}, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass

    # -- coleta
    def _pull(self, src):
        err = None
        for attempt in (0, 1):                # falha passageira de rede: tenta mais uma vez
            try:
                return src, parse_feed(self.fetch(src["url"])), None
            except Exception as e:  # noqa: BLE001 - uma fonte fora do ar nao pode parar as outras
                err = e.__class__.__name__
                if attempt == 0 and self.retry_wait:
                    time.sleep(self.retry_wait)
        return src, [], err

    def cycle(self):
        """Uma verificacao completa. Devolve o numero de noticias novas neste ciclo."""
        if not self.busy.acquire(blocking=False):
            return 0
        try:
            now = self.clock()
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(self._pull, self.sources))
            dropped = dict.fromkeys(self.dropped, 0)
            fresh_ids = []
            with self.lock:
                for src, entries, err in results:
                    st = self.status[src["id"]]
                    st["ok"], st["error"], st["items"], st["kept"] = err is None, err, len(entries), 0
                    if err is None:
                        st["last_ok"] = now
                    for e in entries:
                        item = self._accept(src, e, now, dropped)
                        if item is None:
                            continue
                        st["kept"] += 1
                        if item["id"] not in self.raw:
                            item["first_seen"] = now
                            self.raw[item["id"]] = item
                            fresh_ids.append(item["id"])
                for key in [k for k, v in self.raw.items() if now - v["published"] > HISTORY_AGE]:
                    del self.raw[key]
                self.groups = self._group(now)
                self.dropped = dropped
                self.last_run = now
                self.started = self.started or now
                self.cycles += 1
                known = {m for g in self.groups for m in g["_members"]}
                self._save()
            return len([i for i in fresh_ids if i in known])
        finally:
            self.busy.release()

    def _accept(self, src, e, now, dropped):
        pub = e["published"]
        if pub is None:
            dropped["sem_data"] += 1
            return None
        if pub > now + 600:
            dropped["futuro"] += 1
            return None
        if now - pub > MAX_AGE:
            dropped["antiga"] += 1
            return None
        title, outlet = e["title"], src["name"]
        official = src.get("official")
        if src.get("aggregator"):
            outlet = e["source"] or ""
            if outlet and title.endswith(" - " + outlet):
                title = title[: -len(outlet) - 3].rstrip()
            tier = source_tier(outlet)
        elif official:
            outlet, tier = "Federal Reserve", 1
        else:
            tier = source_tier(outlet) or 2
        if tier is None:
            dropped["veiculo"] += 1
            return None
        info = classify(title, official=official, tier=tier)
        if info is None:
            dropped["irrelevante"] += 1
            return None
        key = hashlib.sha1(("%s|%s" % (outlet.lower(), title.lower())).encode("utf-8")).hexdigest()[:16]
        info.update({"id": key, "title": title, "link": e["link"], "source": outlet, "tier": tier,
                     "published": int(pub), "feed": src["id"], "_tokens": tokens(title)})
        return info

    def _group(self, now):
        out = []
        for g in cluster(list(self.raw.values())):
            members = sorted(g["members"], key=lambda x: (x["tier"], x["published"]))
            lead = g["first"]
            best = max(members, key=lambda x: (x["level"], -x["tier"]))
            outlets = []
            for mbr in sorted(g["members"], key=lambda x: x["published"]):
                if mbr["source"] not in outlets:
                    outlets.append(mbr["source"])
            reliable = len({mbr["source"] for mbr in g["members"] if mbr["tier"] <= 2})
            level = best["level"]
            confirmed = STANCES[best["stance"]][1]
            if confirmed and best["stance"] != "relato" and best["category"] != "recap" and reliable >= 3:
                level = min(3, level + 1)        # tres ou mais veiculos confiaveis deram a mesma noticia
            item = {k: v for k, v in best.items() if not k.startswith("_")}
            item.update({
                "id": lead["id"], "published": lead["published"], "first_seen": min(m["first_seen"] for m in g["members"]),
                "relevance": LEVELS[level],
                "impact": "positivo" if best["sign"] > 0 else ("negativo" if best["sign"] < 0 else "incerto"),
                "stance_label": STANCES[best["stance"]][0], "confirmed": confirmed,
                "sources": outlets[:6], "n_sources": len(outlets),
                "_members": [m["id"] for m in g["members"]],
            })
            if lead is not best:
                item["first_source"] = lead["source"]
            out.append(item)
        out.sort(key=lambda x: -x["published"])
        return out

    # -- leitura
    def snapshot(self, gold_series=None, limit=80, history=False):
        """history=False: so as ultimas 36 horas; True: tudo o que esta guardado (ate 7 dias)."""
        now = self.clock()
        with self.lock:
            groups = [dict(g) for g in self.groups if history or now - g["published"] <= MAX_AGE]
            status = [dict(s) for s in self.status.values()]
            last_run, cycles, dropped = self.last_run, self.cycles, dict(self.dropped)
        items = []
        for g in groups:
            g.pop("_members", None)
            age = now - g["published"]
            g["age_min"] = int(max(0, age) // 60)
            g["fresh"] = age <= FRESH
            g["reaction"] = reaction(g["published"], g["sign"], gold_series or [], now)
            high = g["relevance"] == "alto" and g["confirmed"] and g["stance"] != "relato"
            g["not_priced"] = bool(high and age <= 45 * 60 and g["reaction"]["state"] == "sem_reacao")
            items.append(g)
        ok = [s for s in status if s["ok"]]
        return {
            "ready": last_run is not None, "now": int(now), "period_s": self.period,
            "last_run": None if last_run is None else int(last_run),
            "next_run": None if last_run is None else int(last_run + self.period),
            "cycles": cycles, "sources": status, "sources_ok": len(ok), "sources_total": len(status),
            "dropped": dropped, "balance": balance(items, now), "items": items[:limit],
            "count": len(items), "history": bool(history), "window_h": (HISTORY_AGE if history else MAX_AGE) // 3600,
        }


# --------------------------------------------------------------------------- macro

YAHOO_5M = "https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=5m&range=5d&includePrePost=false"
MACRO = (
    {"id": "dxy", "symbol": "DX-Y.NYB", "name": "Dólar (índice DXY)", "kind": "pct", "min": 0.15, "sign": -1,
     "digits": 2},
    {"id": "us10y", "symbol": "^TNX", "name": "Juro de 10 anos dos EUA", "kind": "bp", "min": 3.0, "sign": -1,
     "digits": 3},
    {"id": "gold", "symbol": "GC=F", "name": "Ouro (futuro GC)", "kind": "pct", "min": 0.25, "sign": 0, "digits": 2},
)


def parse_yahoo_series(payload):
    """JSON do grafico do Yahoo -> [(t, fechamento)] crescente, com o ultimo negocio no fim."""
    res = payload["chart"]["result"][0]
    closes = res["indicators"]["quote"][0].get("close") or []
    pts = [(int(t), float(c)) for t, c in zip(res.get("timestamp") or [], closes) if c is not None]
    meta = res.get("meta") or {}
    px, mt = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    if isinstance(px, (int, float)) and isinstance(mt, (int, float)) and pts and mt > pts[-1][0]:
        start = int(mt) - int(mt) % 300
        if start > pts[-1][0]:
            pts.append((start, float(px)))
        else:
            pts[-1] = (pts[-1][0], float(px))
    return pts


def change_stats(pts, kind, minutes=30):
    """Variacao dos ultimos `minutes` e o quanto ela foge do normal dos ultimos dias."""
    if len(pts) < 3:
        return None
    span = minutes * 60
    index = {t: c for t, c in pts}

    def delta(t, c):
        ref = index.get(t - span)
        if ref is None or ref == 0:
            return None
        return (c / ref - 1.0) * 100.0 if kind == "pct" else (c - ref) * 100.0

    t_last, c_last = pts[-1]
    aligned = t_last - t_last % 300
    cur = delta(aligned, c_last)
    hist = [d for d in (delta(t, c) for t, c in pts[:-1]) if d is not None]
    if cur is None or len(hist) < 50:
        return None
    mean = sum(hist) / len(hist)
    sd = math.sqrt(sum((d - mean) ** 2 for d in hist) / (len(hist) - 1))
    return {"change": cur, "sigma": sd, "z": (cur / sd) if sd > 0 else 0.0}


class MacroMonitor:
    """Dolar (DXY), juro de 10 anos e ouro em barras de 5 minutos do Yahoo Finance."""

    def __init__(self, fetch_json=None, clock=time.time):
        self.fetch_json = fetch_json or (lambda url: json.loads(http_get(url, timeout=15)))
        self.clock = clock
        self.lock = threading.Lock()
        self.data = {}          # id -> {"pts": [...], "error": ...}
        self.last_run = None

    def cycle(self):
        out = {}
        for m in MACRO:
            url = YAHOO_5M % urllib.parse.quote(m["symbol"], safe="")
            try:
                out[m["id"]] = {"pts": parse_yahoo_series(self.fetch_json(url)), "error": None}
            except Exception as e:  # noqa: BLE001
                old = self.data.get(m["id"], {})
                out[m["id"]] = {"pts": old.get("pts", []), "error": e.__class__.__name__}
        with self.lock:
            self.data, self.last_run = out, self.clock()

    def series(self, key):
        with self.lock:
            return list(self.data.get(key, {}).get("pts", []))

    def snapshot(self):
        now = self.clock()
        with self.lock:
            data, last_run = dict(self.data), self.last_run
        items = []
        for m in MACRO:
            d = data.get(m["id"]) or {"pts": [], "error": None}
            pts = d["pts"]
            row = {"id": m["id"], "name": m["name"], "symbol": m["symbol"], "kind": m["kind"], "error": d["error"],
                   "last": None, "time": None, "stale": True, "abrupt": False, "gold_effect": 0}
            if pts:
                t_last, c_last = pts[-1]
                row.update({"last": round(c_last, m["digits"]), "time": t_last, "stale": now - t_last > 1500})
                for minutes in (30, 60):
                    st = change_stats(pts, m["kind"], minutes)
                    if st:
                        row["chg%d" % minutes] = round(st["change"], 3 if m["kind"] == "pct" else 1)
                        row["z%d" % minutes] = round(st["z"], 2)
                z, chg = row.get("z30"), row.get("chg30")
                if z is not None and not row["stale"]:
                    row["abrupt"] = abs(z) >= 3.0 and abs(chg) >= m["min"]
                    if abs(z) >= 2.0 and abs(chg) >= m["min"] * 0.6:
                        row["gold_effect"] = m["sign"] * (1 if chg > 0 else -1)
            items.append(row)
        return {"ready": last_run is not None, "last_run": None if last_run is None else int(last_run),
                "items": items}
