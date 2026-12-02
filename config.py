"""
config.py — Themes (leaf-level), groups (UI rollup), and RSS sources.
"""
import urllib.parse


# ---------------------------------------------------------------------------
# UI groups (purely cosmetic — articles are NOT tagged with group keys)
# ---------------------------------------------------------------------------
THEME_GROUPS = {
    "mag7": {"label_en": "Magnificent 7",   "label_zh": "美股七雄"},
    "tw_tech": {"label_en": "Taiwan Tech Leaders", "label_zh": "台股科技龍頭"},
    # "eln" removed — users now build their own ELN-like grouping via the
    # custom-category feature in the frontend sidebar.
}


# ---------------------------------------------------------------------------
# Taiwan-listed companies — per-company sentiment, keyed by TWSE stock code.
#
# The theme key IS the stock code, so articles get labels like "2330" and the
# Praesentire API can join news sentiment with monthly revenue on stock_id.
# Single source of truth: THEMES entries + per-company news queries below are
# generated from this table, and relabel_tw_companies.py reuses it.
#
# Keyword notes:
#   - Any single `high` keyword labels the article (W_HIGH 3.0 >= THRESHOLD 1.5).
#   - `med` keywords alone never label (1.0 < 1.5); they only add confidence.
#   - `q_en` is the English Google News query. It must stay ASCII: the API's
#     _classify_lang() decides EN vs ZH from CJK characters in the source name.
# ---------------------------------------------------------------------------
TW_COMPANIES = {
    "2330": {"zh": "台積電", "en": "TSMC", "q_en": "TSMC",
             "high": ["台積電", "TSMC", "Taiwan Semiconductor"],
             "med":  ["魏哲家", "C.C. Wei"]},
    "2454": {"zh": "聯發科", "en": "MediaTek", "q_en": "MediaTek",
             "high": ["聯發科", "MediaTek"],
             "med":  ["天璣", "Dimensity", "蔡力行"]},
    "2317": {"zh": "鴻海", "en": "Hon Hai (Foxconn)", "q_en": 'Foxconn OR "Hon Hai"',
             "high": ["鴻海", "Hon Hai", "Foxconn", "富士康"],
             "med":  ["劉揚偉", "Young Liu"]},
    "2308": {"zh": "台達電", "en": "Delta Electronics", "q_en": '"Delta Electronics"',
             "high": ["台達電", "Delta Electronics"],
             "med":  []},
    "2382": {"zh": "廣達", "en": "Quanta Computer", "q_en": '"Quanta Computer"',
             "high": ["廣達", "Quanta Computer"],
             "med":  ["林百里", "Barry Lam"]},
    "3231": {"zh": "緯創", "en": "Wistron", "q_en": "Wistron",
             "high": ["緯創", "Wistron"],
             "med":  [],
             # Wistron NeWeb (啟碁, 6285) is a separate listed company
             "neg":  [("Wistron NeWeb", 3.0)]},
    "4938": {"zh": "和碩", "en": "Pegatron", "q_en": "Pegatron",
             "high": ["和碩", "Pegatron"],
             "med":  ["童子賢"]},
    "2357": {"zh": "華碩", "en": "ASUS", "q_en": "ASUS",
             "high": ["華碩", "ASUS", "ASUSTeK"],
             "med":  ["施崇棠"]},
    "2353": {"zh": "宏碁", "en": "Acer", "q_en": "Acer",
             "high": ["宏碁", "Acer"],
             "med":  ["陳俊聖"]},
    "3711": {"zh": "日月光投控", "en": "ASE Technology", "q_en": '"ASE Technology"',
             "q_zh": "日月光",   # press says 日月光, rarely the full 日月光投控
             "high": ["日月光", "ASE Technology", "ASE Group"],
             "med":  []},
    "2379": {"zh": "瑞昱", "en": "Realtek", "q_en": "Realtek",
             "high": ["瑞昱", "Realtek"],
             "med":  []},
    "3008": {"zh": "大立光", "en": "Largan", "q_en": "Largan",
             "high": ["大立光", "Largan"],
             "med":  ["林恩平"]},
    "2324": {"zh": "仁寶", "en": "Compal", "q_en": "Compal",
             "high": ["仁寶", "Compal"],
             "med":  []},
    "2356": {"zh": "英業達", "en": "Inventec", "q_en": "Inventec",
             "high": ["英業達", "Inventec"],
             "med":  []},
    "2303": {"zh": "聯電", "en": "UMC", "q_en": '"United Microelectronics" OR UMC',
             "high": ["聯電", "United Microelectronics", "UMC"],
             "med":  [],
             # "關聯電商" etc. contain the substring 聯電
             "neg":  [("關聯電", 3.0)]},
}


# ---------------------------------------------------------------------------
# Theme definitions (leaf level)
# US single-stock themes use the ticker as the display label in both languages.
# ---------------------------------------------------------------------------
THEMES = {
    # === Magnificent 7 individual stocks ===========================
    "aapl": {
        "groups": ["mag7"], "label_en": "AAPL", "label_zh": "AAPL",
        "keywords_high": ["Apple", "AAPL", "蘋果"],
        "keywords_med":  ["iPhone", "iPad", "MacBook", "Tim Cook", "App Store"],
        "keywords_neg": [
            ("apple pie", 3.0), ("apple orchard", 3.0), ("apple farm", 3.0),
            ("Big Apple", 2.0),
        ],
    },
    "msft": {
        "groups": ["mag7"], "label_en": "MSFT", "label_zh": "MSFT",
        "keywords_high": ["Microsoft", "MSFT", "微軟"],
        "keywords_med":  ["Azure", "Satya Nadella", "Copilot", "Xbox"],
    },
    "googl": {
        "groups": ["mag7"], "label_en": "GOOGL", "label_zh": "GOOGL",
        "keywords_high": ["Alphabet", "GOOGL", "GOOG", "字母"],
        "keywords_med":  ["Google", "YouTube", "Sundar Pichai", "Android", "Pixel"],
    },
    "amzn": {
        "groups": ["mag7"], "label_en": "AMZN", "label_zh": "AMZN",
        "keywords_high": ["Amazon", "AMZN", "亞馬遜"],
        "keywords_med":  ["AWS", "Andy Jassy", "Bezos", "Prime Video"],
        "keywords_neg": [
            ("Amazon rainforest", 4.0), ("Amazon river", 4.0),
            ("Amazon basin", 3.0), ("Amazon jungle", 3.0),
        ],
    },
    "meta": {
        "groups": ["mag7"], "label_en": "META", "label_zh": "META",
        "keywords_high": ["Meta Platforms", "Facebook", "Instagram", "WhatsApp"],
        "keywords_med":  ["Zuckerberg", "Threads", "Reality Labs", "META"],
        "keywords_neg": [
            ("metadata", 2.5), ("metaphor", 3.0), ("meta-analysis", 3.0),
            ("meta tag", 2.5), ("meta description", 2.5),
        ],
    },
    "nvda": {
        "groups": ["mag7"], "label_en": "NVDA", "label_zh": "NVDA",
        "keywords_high": ["Nvidia", "NVDA", "輝達"],
        "keywords_med":  ["Jensen Huang", "GeForce", "CUDA", "H100", "Blackwell", "B200"],
    },
    "tsla": {
        "groups": ["mag7"], "label_en": "TSLA", "label_zh": "TSLA",
        "keywords_high": ["Tesla", "TSLA", "特斯拉"],
        "keywords_med":  ["Elon Musk", "Cybertruck", "Model 3", "Model Y", "Robotaxi", "FSD"],
    },

    # NOTE: HIMS / PLTR / MSTR / SNAP previously sat under an "eln" preset
    # group. They've been removed: users now create their own ELN-equivalent
    # via the custom-category feature, and add tickers via the sidebar
    # "+ 新增 ticker" input which dynamically registers them.

    # === Standalone themes (no group — render flat) ================
    "semi": {
        "groups": [], "label_en": "Semiconductors", "label_zh": "半導體產業",
        "keywords_high": [
            "TSMC", "ASML", "AMD", "Micron", "Applied Materials",
            "Lam Research", "KLA", "GlobalFoundries", "SK Hynix",
            "Intel Foundry", "Samsung Foundry",
            "台積電", "聯電", "美光", "海力士", "艾司摩爾", "三星電子",
        ],
        "keywords_med": [
            "semiconductor", "chip", "wafer", "foundry", "lithography",
            "EUV", "fab", "nanometer",
            "晶圓", "晶片", "半導體", "代工", "先進製程", "封測",
        ],
        "keywords_neg": [
            ("potato chip", 4.0), ("chocolate chip", 4.0), ("blue chip", 2.0),
        ],
        "keywords_co": [
            (["chip", "Taiwan"], 1.5),
            (["chip", "foundry"], 1.5),
            (["晶片", "台灣"], 1.5),
        ],
    },
    "taiwan_tech": {
        "groups": [], "label_en": "Taiwan Tech", "label_zh": "台灣科技股",
        "keywords_high": [
            "TSMC", "MediaTek", "Hon Hai", "Foxconn", "Delta Electronics",
            "Quanta", "Wistron", "Pegatron", "ASUS", "Acer",
            "Realtek", "Largan", "Compal", "Inventec", "ASE Technology",
            "台積電", "聯發科", "鴻海", "台達電", "廣達", "緯創", "和碩",
            "華碩", "宏碁", "日月光", "瑞昱", "大立光", "仁寶", "英業達",
        ],
        "keywords_med": ["Taiwan", "台灣", "Hsinchu", "新竹"],
    },
    "ai": {
        "groups": [], "label_en": "AI", "label_zh": "人工智慧",
        "keywords_high": [
            "OpenAI", "Anthropic", "ChatGPT", "GPT-4", "GPT-5", "Claude",
            "Gemini", "DeepMind", "Mistral", "Llama", "AGI", "xAI",
            "人工智慧", "生成式 AI", "大型語言模型",
        ],
        "keywords_med": [
            "artificial intelligence", "machine learning", "deep learning",
            "large language model", "LLM", "generative AI", "neural network",
            "AI chip", "AI model",
            "AI 晶片", "深度學習", "機器學習", "神經網路",
        ],
    },
    "fed": {
        "groups": [], "label_en": "Fed Rate", "label_zh": "聯準會利率",
        "keywords_high": [
            "Federal Reserve", "FOMC", "Jerome Powell", "Fed Chair",
            "federal funds rate", "dot plot", "Fed minutes",
            "聯準會", "鮑爾", "聯邦公開市場委員會", "聯邦資金利率",
        ],
        "keywords_med": [
            "rate cut", "rate hike", "interest rate", "monetary policy",
            "CPI", "PPI", "inflation",
            "降息", "升息", "利率", "通膨", "貨幣政策",
        ],
        "keywords_co": [
            # Generic words like "rate" alone are noisy; pair with Fed/Powell to confirm
            (["rate", "Fed"], 2.0),
            (["rate", "Powell"], 2.0),
            (["rate", "FOMC"], 2.0),
            (["利率", "聯準會"], 2.0),
            (["CPI", "inflation"], 1.0),
        ],
    },
}

# Per-company Taiwan themes, generated from TW_COMPANIES (keys = stock codes).
for _code, _c in TW_COMPANIES.items():
    THEMES[_code] = {
        "groups":        ["tw_tech"],
        "label_en":      f"{_c['en']} {_code}",
        "label_zh":      f"{_c['zh']} {_code}",
        "keywords_high": _c["high"],
        "keywords_med":  _c.get("med", []),
        "keywords_neg":  _c.get("neg", []),
    }


# ---------------------------------------------------------------------------
# RSS source builders
# ---------------------------------------------------------------------------
def google_news_rss(query: str, lang: str = "en") -> str:
    q = urllib.parse.quote(query)
    if lang == "en":
        return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    return f"https://news.google.com/rss/search?q={q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"


def yahoo_finance_ticker_rss(ticker: str) -> str:
    return f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"


def tw_watchlist_source(code: str, name: str) -> dict:
    """Google News (zh) feed for a Taiwan stock a user added to the watchlist.

    The stock code is required in the query: Taiwan news writes "台泥(1101)",
    and the code keeps short, generic names (統一, 南亞) from matching
    unrelated stories. Articles get the explicit label `code` (no keyword
    config needed). The name contains CJK ("台股 ..."), so the API counts
    this source as Chinese. Used by the API (inline fetch on register) and
    by ingest.build_dynamic_sources() on every cron run.
    """
    return {
        "name":  f"GoogleZH:台股 {name}({code})",
        "url":   google_news_rss(f'"{name}" {code} when:2d', "zh"),
        "label": code,
    }


# ---------------------------------------------------------------------------
# RSS source list
# ---------------------------------------------------------------------------
RSS_SOURCES = []

# Yahoo Finance per-ticker feeds — Mag7 only.
# Other tickers (HIMS / PLTR / MSTR / SNAP / etc.) are added dynamically
# through the watchlist registry — see ingest.build_dynamic_sources().
for ticker in ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA"]:
    RSS_SOURCES.append({"name": f"Yahoo:{ticker}", "url": yahoo_finance_ticker_rss(ticker)})

# Google News searches in English
EN_QUERIES = [
    "Magnificent 7 stocks",
    "semiconductor industry",
    "TSMC OR ASML OR Nvidia",
    "artificial intelligence",
    "Federal Reserve interest rate",
    "FOMC decision",
    "site:reuters.com semiconductor",
    "site:reuters.com Federal Reserve",
    "site:reuters.com artificial intelligence",
    # (Former ELN-underlying searches removed — those tickers are user-managed now)
]
for q in EN_QUERIES:
    RSS_SOURCES.append({"name": f"GoogleEN:{q[:40]}", "url": google_news_rss(q, "en")})

# Google News searches in Traditional Chinese (Taiwan)
ZH_QUERIES = [
    "台積電",
    "聯發科 OR 鴻海 OR 廣達",
    "半導體 產業",
    "人工智慧 AI",
    "聯準會 利率",
    "輝達 Nvidia",
]
for q in ZH_QUERIES:
    RSS_SOURCES.append({"name": f"GoogleZH:{q[:40]}", "url": google_news_rss(q, "zh")})

# Per-company Google News queries for the Taiwan tech leaders.
# `when:2d` keeps each feed to recent items, so adding these sources doesn't
# dump months of backlog into one ingest run (every new URL = a Claude call).
# Source names matter: the API's _classify_lang() calls a source Chinese only
# if its NAME contains CJK characters, so ZH names embed the company's Chinese
# name and EN names stay ASCII.
for _code, _c in TW_COMPANIES.items():
    RSS_SOURCES.append({
        "name": f"GoogleZH:{_c['zh']}({_code})",
        "url":  google_news_rss(f"{_c.get('q_zh', _c['zh'])} when:2d", "zh"),
    })
    RSS_SOURCES.append({
        "name": f"GoogleEN:{_c['en']} ({_code})",
        "url":  google_news_rss(f"{_c['q_en']} when:2d", "en"),
    })
