# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp[cli]>=1.0.0,<2.0.0", "httpx>=0.27.0"]
# ///
"""
API Bridge MCP Server
Wraps public APIs as MCP tools for compatible clients.
"""

import xml.etree.ElementTree as ET
from urllib.parse import quote

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("api-bridge")

CLIENT_TIMEOUT = 30.0
USER_AGENT = "api-bridge-mcp/0.1"


async def _get(url: str, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    async with httpx.AsyncClient(timeout=CLIENT_TIMEOUT, follow_redirects=True) as client:
        response = await client.get(url, params=params, headers=hdrs)
        response.raise_for_status()
        return response


async def _post(url: str, data: dict | None = None, headers: dict | None = None) -> httpx.Response:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    async with httpx.AsyncClient(timeout=CLIENT_TIMEOUT, follow_redirects=True) as client:
        response = await client.post(url, data=data, headers=hdrs)
        response.raise_for_status()
        return response


# ─────────────────────────────────────────────────────────────────────────────
# 1. Wikipedia / MediaWiki
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def wikipedia_search(query: str, limit: int = 5) -> str:
    """Search Wikipedia for articles. Returns titles, snippets, and page IDs."""
    resp = await _get("https://en.wikipedia.org/w/api.php", params={
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": min(limit, 20), "format": "json",
    })
    data = resp.json()
    results = data.get("query", {}).get("search", [])
    if not results:
        return f"No Wikipedia results for '{query}'"
    lines = []
    for r in results:
        snippet = r.get("snippet", "").replace('<span class="searchmatch">', "**").replace("</span>", "**")
        lines.append(f"• {r['title']} (pageid: {r['pageid']})\n  {snippet}")
    return "\n\n".join(lines)


@mcp.tool()
async def wikipedia_article(title: str) -> str:
    """Get the plain-text extract of a Wikipedia article by title."""
    resp = await _get("https://en.wikipedia.org/w/api.php", params={
        "action": "query", "titles": title, "prop": "extracts",
        "explaintext": "true", "format": "json",
    })
    pages = resp.json().get("query", {}).get("pages", {})
    for page in pages.values():
        extract = page.get("extract", "")
        if extract:
            if len(extract) > 8000:
                return extract[:8000] + "\n\n[...truncated]"
            return extract
    return f"No article found for '{title}'"


# ─────────────────────────────────────────────────────────────────────────────
# 2. arXiv
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def arxiv_search(query: str, max_results: int = 5) -> str:
    """Search arXiv for research papers. Returns titles, authors, abstracts, and links."""
    resp = await _get("https://export.arxiv.org/api/query", params={
        "search_query": f"all:{query}", "start": 0,
        "max_results": min(max_results, 20),
    })
    root = ET.fromstring(resp.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)
    if not entries:
        return f"No arXiv results for '{query}'"
    lines = []
    for e in entries:
        title = e.findtext("atom:title", "", ns).strip().replace("\n", " ")
        summary = e.findtext("atom:summary", "", ns).strip()[:500]
        authors = [a.findtext("atom:name", "", ns) for a in e.findall("atom:author", ns)]
        link = ""
        for l in e.findall("atom:link", ns):
            if l.get("type") == "text/html":
                link = l.get("href", "")
                break
        if not link:
            link = e.findtext("atom:id", "", ns)
        lines.append(f"• {title}\n  Authors: {', '.join(authors[:5])}\n  Link: {link}\n  {summary}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 3. Open-Meteo (Weather)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def get_weather(latitude: float, longitude: float) -> str:
    """Get current weather and 7-day forecast for coordinates. Use Nominatim geocode tool to convert city names to coordinates first."""
    resp = await _get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": latitude, "longitude": longitude,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code",
        "timezone": "auto",
    })
    data = resp.json()
    current = data.get("current", {})
    daily = data.get("daily", {})
    lines = [f"Current: {current.get('temperature_2m')}°C, humidity {current.get('relative_humidity_2m')}%, wind {current.get('wind_speed_10m')} km/h"]
    if daily.get("time"):
        lines.append("\n7-day forecast:")
        for i, day in enumerate(daily["time"]):
            hi = daily["temperature_2m_max"][i]
            lo = daily["temperature_2m_min"][i]
            precip = daily["precipitation_sum"][i]
            lines.append(f"  {day}: {lo}°C – {hi}°C, precip {precip}mm")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Frankfurter (Currency Exchange)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def convert_currency(amount: float, from_currency: str, to_currency: str) -> str:
    """Convert between currencies using ECB rates. Codes: USD, EUR, GBP, JPY, KRW, etc."""
    resp = await _get("https://api.frankfurter.app/latest", params={
        "amount": amount, "from": from_currency.upper(), "to": to_currency.upper(),
    })
    data = resp.json()
    rates = data.get("rates", {})
    if not rates:
        return f"Could not convert {from_currency} to {to_currency}"
    result = rates.get(to_currency.upper(), "N/A")
    return f"{amount} {from_currency.upper()} = {result} {to_currency.upper()} (date: {data.get('date')})"


@mcp.tool()
async def get_exchange_rates(base: str = "USD") -> str:
    """Get latest exchange rates for a base currency."""
    resp = await _get(f"https://api.frankfurter.app/latest", params={"from": base.upper()})
    data = resp.json()
    rates = data.get("rates", {})
    lines = [f"Exchange rates for {base.upper()} ({data.get('date')}):"]
    for code, rate in sorted(rates.items()):
        lines.append(f"  {code}: {rate}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Hacker News
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def hackernews_top(count: int = 10) -> str:
    """Get top Hacker News stories with titles, scores, URLs, and comment counts."""
    resp = await _get("https://hacker-news.firebaseio.com/v0/topstories.json")
    ids = resp.json()[:min(count, 30)]
    lines = []
    async with httpx.AsyncClient(timeout=CLIENT_TIMEOUT) as client:
        for story_id in ids:
            r = await client.get(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json")
            r.raise_for_status()
            item = r.json()
            if not item:
                continue
            title = item.get("title", "untitled")
            url = item.get("url", f"https://news.ycombinator.com/item?id={story_id}")
            score = item.get("score", 0)
            comments = item.get("descendants", 0)
            lines.append(f"• [{score}pts, {comments}c] {title}\n  {url}")
    return "\n\n".join(lines) if lines else "No stories found"


@mcp.tool()
async def hackernews_story(story_id: int) -> str:
    """Get a specific HN story with top comments. Use hackernews_top to find story IDs."""
    resp = await _get(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json")
    item = resp.json()
    if not item:
        return f"Story {story_id} not found"
    lines = [
        f"Title: {item.get('title', 'N/A')}",
        f"URL: {item.get('url', 'N/A')}",
        f"Score: {item.get('score', 0)} | Comments: {item.get('descendants', 0)}",
        f"By: {item.get('by', 'N/A')}",
    ]
    if item.get("text"):
        lines.append(f"\nText: {item['text'][:2000]}")
    kids = item.get("kids", [])[:5]
    if kids:
        lines.append("\nTop comments:")
        async with httpx.AsyncClient(timeout=CLIENT_TIMEOUT) as client:
            for kid_id in kids:
                r = await client.get(f"https://hacker-news.firebaseio.com/v0/item/{kid_id}.json")
                r.raise_for_status()
                c = r.json()
                if c and c.get("text"):
                    text = c["text"][:500].replace("<p>", "\n").replace("&#x27;", "'")
                    lines.append(f"  [{c.get('by', '?')}]: {text}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 6. REST Countries
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def get_country(name: str) -> str:
    """Get detailed info about a country: capital, population, languages, currencies, region, borders."""
    try:
        resp = await _get(f"https://restcountries.com/v3.1/name/{quote(name)}", params={"fields": "name,capital,population,languages,currencies,region,subregion,borders,flags,timezones"})
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return f"Country '{name}' not found"
        raise
    countries = resp.json()
    if not countries:
        return f"Country '{name}' not found"
    lines = []
    for c in countries[:3]:
        common = c.get("name", {}).get("common", "?")
        official = c.get("name", {}).get("official", "?")
        capital = ", ".join(c.get("capital", ["N/A"]))
        pop = c.get("population", 0)
        langs = ", ".join(c.get("languages", {}).values())
        currs = ", ".join(f"{v.get('name', '?')} ({k})" for k, v in c.get("currencies", {}).items())
        region = f"{c.get('region', '?')} / {c.get('subregion', '?')}"
        borders = ", ".join(c.get("borders", [])) or "None"
        lines.append(f"• {common} ({official})\n  Capital: {capital}\n  Population: {pop:,}\n  Languages: {langs}\n  Currencies: {currs}\n  Region: {region}\n  Borders: {borders}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 7. Free Dictionary
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def define_word(word: str) -> str:
    """Look up a word: definitions, phonetics, parts of speech, examples, synonyms."""
    try:
        resp = await _get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote(word)}")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return f"No definition found for '{word}'"
        raise
    entries = resp.json()
    if not entries:
        return f"No definition found for '{word}'"
    lines = []
    for entry in entries[:2]:
        phonetic = entry.get("phonetic", "")
        lines.append(f"**{entry.get('word', word)}** {phonetic}")
        for meaning in entry.get("meanings", []):
            pos = meaning.get("partOfSpeech", "?")
            for defn in meaning.get("definitions", [])[:3]:
                d = defn.get("definition", "")
                ex = defn.get("example", "")
                lines.append(f"  [{pos}] {d}")
                if ex:
                    lines.append(f"    Example: \"{ex}\"")
            syns = meaning.get("synonyms", [])[:5]
            if syns:
                lines.append(f"    Synonyms: {', '.join(syns)}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 8. LanguageTool (Grammar)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def check_grammar(text: str, language: str = "en-US") -> str:
    """Check grammar and style of text. Languages: en-US, en-GB, de-DE, fr, es, etc."""
    resp = await _post("https://api.languagetool.org/v2/check", data={
        "text": text, "language": language,
    })
    data = resp.json()
    matches = data.get("matches", [])
    if not matches:
        return "No grammar or style issues found."
    lines = [f"Found {len(matches)} issue(s):"]
    for m in matches[:15]:
        msg = m.get("message", "")
        context = m.get("context", {}).get("text", "")
        offset = m.get("context", {}).get("offset", 0)
        length = m.get("context", {}).get("length", 0)
        replacements = [r["value"] for r in m.get("replacements", [])[:3]]
        rule = m.get("rule", {}).get("id", "")
        lines.append(f"\n• {msg} [{rule}]")
        if context:
            marked = context[:offset] + ">>>" + context[offset:offset + length] + "<<<" + context[offset + length:]
            lines.append(f"  Context: {marked}")
        if replacements:
            lines.append(f"  Suggestions: {', '.join(replacements)}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 9. Nominatim (Geocoding)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def geocode(query: str) -> str:
    """Convert a place name or address to coordinates. Returns lat, lon, display name."""
    resp = await _get("https://nominatim.openstreetmap.org/search", params={
        "q": query, "format": "json", "limit": 5,
    })
    results = resp.json()
    if not results:
        return f"No location found for '{query}'"
    lines = []
    for r in results:
        lines.append(f"• {r.get('display_name', '?')}\n  Lat: {r['lat']}, Lon: {r['lon']} (type: {r.get('type', '?')})")
    return "\n".join(lines)


@mcp.tool()
async def reverse_geocode(latitude: float, longitude: float) -> str:
    """Convert coordinates to a place name / address."""
    resp = await _get("https://nominatim.openstreetmap.org/reverse", params={
        "lat": latitude, "lon": longitude, "format": "json",
    })
    data = resp.json()
    return data.get("display_name", f"No result for {latitude}, {longitude}")


# ─────────────────────────────────────────────────────────────────────────────
# 10. NASA
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def nasa_apod() -> str:
    """Get NASA's Astronomy Picture of the Day with explanation."""
    resp = await _get("https://api.nasa.gov/planetary/apod", params={"api_key": "DEMO_KEY"})
    data = resp.json()
    return f"Title: {data.get('title', 'N/A')}\nDate: {data.get('date', 'N/A')}\nURL: {data.get('url', 'N/A')}\n\n{data.get('explanation', 'N/A')}"


@mcp.tool()
async def nasa_search(query: str, max_results: int = 5) -> str:
    """Search NASA's image and video library."""
    resp = await _get("https://images-api.nasa.gov/search", params={
        "q": query, "page_size": min(max_results, 20),
    })
    items = resp.json().get("collection", {}).get("items", [])
    if not items:
        return f"No NASA results for '{query}'"
    lines = []
    for item in items:
        d = (item.get("data") or [{}])[0]
        title = d.get("title", "?")
        desc = d.get("description", "")[:300]
        date = d.get("date_created", "?")[:10]
        links = item.get("links", [{}])
        img = links[0].get("href", "") if links else ""
        lines.append(f"• {title} ({date})\n  {desc}\n  Image: {img}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 11. Open Library
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def search_books(query: str, limit: int = 5) -> str:
    """Search Open Library for books by title, author, or subject."""
    resp = await _get("https://openlibrary.org/search.json", params={
        "q": query, "limit": min(limit, 20),
    })
    docs = resp.json().get("docs", [])
    if not docs:
        return f"No books found for '{query}'"
    lines = []
    for d in docs:
        title = d.get("title", "?")
        authors = ", ".join(d.get("author_name", ["Unknown"]))
        year = d.get("first_publish_year", "?")
        key = d.get("key", "")
        subjects = ", ".join(d.get("subject", [])[:5])
        lines.append(f"• {title} by {authors} ({year})\n  https://openlibrary.org{key}\n  Subjects: {subjects}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 12. Econdb (Macroeconomic Data)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def econdb_search(query: str) -> str:
    """Search Econdb for macroeconomic datasets (GDP, inflation, unemployment, etc.)."""
    try:
        resp = await _get("https://www.econdb.com/api/series/", params={
            "search": query, "format": "json", "page_size": 10,
        })
    except httpx.HTTPStatusError as exc:
        return f"Econdb request failed: {exc.response.status_code}"
    data = resp.json()
    results = data.get("results", [])
    if not results:
        return f"No economic datasets for '{query}'"
    lines = []
    for r in results:
        ticker = r.get("ticker", "?")
        desc = r.get("description", "?")
        freq = r.get("frequency", "?")
        geo = r.get("geography", {}).get("name", "?") if isinstance(r.get("geography"), dict) else "?"
        lines.append(f"• [{ticker}] {desc}\n  Geo: {geo} | Freq: {freq}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 13. USGS Earthquakes
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def get_earthquakes(min_magnitude: float = 4.0, limit: int = 10) -> str:
    """Get recent earthquakes worldwide. Default: magnitude 4.0+ from the last 30 days."""
    resp = await _get("https://earthquake.usgs.gov/fdsnws/event/1/query", params={
        "format": "geojson", "minmagnitude": min_magnitude,
        "limit": min(limit, 50), "orderby": "time",
    })
    features = [] if resp.status_code == 204 else resp.json().get("features", [])
    if not features:
        return f"No earthquakes found with magnitude >= {min_magnitude}"
    lines = []
    for f in features:
        props = f.get("properties", {})
        place = props.get("place", "?")
        mag = props.get("mag", "?")
        time_ms = props.get("time", 0)
        from datetime import datetime, timezone
        time_str = datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if time_ms else "?"
        url = props.get("url", "")
        lines.append(f"• M{mag} — {place} ({time_str})\n  {url}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 14. RSS to JSON
# ─────────────────────────────────────────────────────────────────────────────

def _parse_feed_xml(content: bytes) -> tuple[dict, list[dict]]:
    root = ET.fromstring(content)
    if root.tag == "rss" and (channel := root.find("channel")) is not None:
        feed = {"title": channel.findtext("title", "?"), "description": channel.findtext("description", "")}
        fields = ("title", "link", "pubDate", "description")
        return feed, [{key: item.findtext(key, "") for key in fields} for item in channel.findall("item")]

    atom = "{http://www.w3.org/2005/Atom}"
    if root.tag != atom + "feed":
        raise ValueError("unsupported feed format")
    feed = {"title": root.findtext(atom + "title", "?"), "description": root.findtext(atom + "subtitle", "")}
    items = []
    for entry in root.findall(atom + "entry"):
        links = (link.get("href", "") for link in entry.findall(atom + "link")
                 if link.get("rel", "alternate") == "alternate")
        items.append({
            "title": entry.findtext(atom + "title", "?"),
            "link": next(links, ""),
            "pubDate": entry.findtext(atom + "published") or entry.findtext(atom + "updated", ""),
            "description": entry.findtext(atom + "summary") or entry.findtext(atom + "content", ""),
        })
    return feed, items


@mcp.tool()
async def rss_to_json(feed_url: str, limit: int = 10) -> str:
    """Convert an RSS/Atom feed URL to structured text. The free service returns up to 10 items."""
    resp = await _get("https://api.rss2json.com/v1/api.json", params={"rss_url": feed_url, "format": "xml"})
    try:
        if resp.content.lstrip().startswith(b"{"):
            data = resp.json()
            if data.get("status") != "ok":
                return f"Failed to parse feed: {data.get('message', 'unknown error')}"
            feed, items = data.get("feed", {}), data.get("items", [])
        else:
            feed, items = _parse_feed_xml(resp.content)
    except (ET.ParseError, ValueError) as exc:
        return f"Failed to parse feed: {exc}"
    lines = [f"Feed: {feed.get('title', '?')} — {feed.get('description', '')[:200]}"]
    for item in items[:max(0, min(limit, 50))]:
        title = item.get("title", "?")
        link = item.get("link", "")
        pub = item.get("pubDate") or ""
        if pub[:4].isdigit():
            pub = pub[:10]
        desc = item.get("description", "")[:200]
        lines.append(f"\n• {title} ({pub})\n  {link}\n  {desc}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 15. CoinGecko (Crypto)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def crypto_price(coin: str = "bitcoin", vs_currency: str = "usd") -> str:
    """Get current price, market cap, and 24h change for a cryptocurrency."""
    resp = await _get("https://api.coingecko.com/api/v3/simple/price", params={
        "ids": coin.lower(), "vs_currencies": vs_currency.lower(),
        "include_market_cap": "true", "include_24hr_change": "true",
        "include_24hr_vol": "true",
    })
    data = resp.json()
    if coin.lower() not in data:
        return f"Coin '{coin}' not found. Use CoinGecko IDs like: bitcoin, ethereum, solana, dogecoin"
    info = data[coin.lower()]
    vs = vs_currency.lower()
    price = info.get(vs, "?")
    change = info.get(f"{vs}_24h_change", "?")
    mcap = info.get(f"{vs}_market_cap", "?")
    vol = info.get(f"{vs}_24h_vol", "?")
    price_str = f"{price:,}" if isinstance(price, (int, float)) else "?"
    change_str = f"{change:+.2f}%" if isinstance(change, (int, float)) else "?"
    mcap_str = f"${mcap:,.0f}" if isinstance(mcap, (int, float)) else "?"
    vol_str = f"${vol:,.0f}" if isinstance(vol, (int, float)) else "?"
    return f"{coin.title()}: ${price_str} {vs_currency.upper()}\n24h change: {change_str}\nMarket cap: {mcap_str}\n24h volume: {vol_str}"


@mcp.tool()
async def crypto_top(limit: int = 10, vs_currency: str = "usd") -> str:
    """Get top cryptocurrencies by market cap."""
    resp = await _get("https://api.coingecko.com/api/v3/coins/markets", params={
        "vs_currency": vs_currency.lower(), "order": "market_cap_desc",
        "per_page": min(limit, 50), "page": 1,
    })
    coins = resp.json()
    if not coins or isinstance(coins, dict):
        return "CoinGecko rate limit hit or error. Try again in a minute."
    lines = []
    for i, c in enumerate(coins, 1):
        name = c.get("name", "?")
        symbol = c.get("symbol", "?").upper()
        price = c.get("current_price", 0)
        change = c.get("price_change_percentage_24h", 0)
        mcap = c.get("market_cap", 0)
        price_str = f"{price:,.2f}" if isinstance(price, (int, float)) else "?"
        change_str = f"{change:+.2f}%" if isinstance(change, (int, float)) else "?"
        mcap_str = f"{mcap:,.0f}" if isinstance(mcap, (int, float)) else "?"
        lines.append(f"{i}. {name} ({symbol}): ${price_str} [{change_str}] mcap: ${mcap_str}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 16. Archive.org (Internet Archive)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def archive_search(query: str, limit: int = 5) -> str:
    """Search the Internet Archive for books, audio, video, software, and web pages."""
    resp = await _get("https://archive.org/advancedsearch.php", params={
        "q": query, "fl[]": "identifier,title,description,mediatype,year,creator",
        "rows": min(limit, 20), "output": "json",
    })
    docs = resp.json().get("response", {}).get("docs", [])
    if not docs:
        return f"No Archive.org results for '{query}'"
    lines = []
    for d in docs:
        title = d.get("title", "?")
        creator = d.get("creator", "?")
        mtype = d.get("mediatype", "?")
        year = d.get("year", "?")
        identifier = d.get("identifier", "")
        url = f"https://archive.org/details/{identifier}" if identifier else ""
        lines.append(f"• {title} ({year}) [{mtype}]\n  Creator: {creator}\n  {url}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 17. Microlink.io (URL Data Extraction)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def extract_url_metadata(url: str) -> str:
    """Extract structured metadata from any URL: title, description, author, images, language, etc."""
    resp = await _get("https://api.microlink.io", params={"url": url})
    data = resp.json().get("data", {})
    if not data:
        return f"Could not extract data from '{url}'"
    lines = []
    for key in ["title", "description", "author", "date", "lang", "publisher", "image", "logo"]:
        val = data.get(key)
        if val:
            if isinstance(val, dict):
                val = val.get("url", str(val))
            lines.append(f"{key}: {val}")
    return "\n".join(lines) if lines else "No metadata extracted"


# ─────────────────────────────────────────────────────────────────────────────
# 18. NVD (National Vulnerability Database)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def search_vulnerabilities(keyword: str, limit: int = 5) -> str:
    """Search the US National Vulnerability Database for CVEs by keyword."""
    try:
        resp = await _get("https://services.nvd.nist.gov/rest/json/cves/2.0", params={
            "keywordSearch": keyword, "resultsPerPage": min(limit, 20),
        })
    except httpx.HTTPStatusError as exc:
        return f"NVD API error: {exc.response.status_code}. Note: NVD rate-limits to 5 requests per 30 seconds."
    vulns = resp.json().get("vulnerabilities", [])
    if not vulns:
        return f"No CVEs found for '{keyword}'"
    lines = []
    for v in vulns:
        cve = v.get("cve", {})
        cve_id = cve.get("id", "?")
        descs = cve.get("descriptions", [])
        desc = next((d["value"] for d in descs if d.get("lang") == "en"), "No description")[:300]
        published = cve.get("published", "?")[:10]
        metrics = cve.get("metrics", {})
        score = "?"
        for key in ["cvssMetricV31", "cvssMetricV30", "cvssMetricV2"]:
            if key in metrics and metrics[key]:
                score = metrics[key][0].get("cvssData", {}).get("baseScore", "?")
                break
        lines.append(f"• {cve_id} (CVSS: {score}) [{published}]\n  {desc}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 19. Fed Treasury (US Fiscal Data)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def treasury_data(dataset: str = "debt_to_penny", limit: int = 10) -> str:
    """Get US Treasury fiscal data. Datasets: debt_to_penny, rates_of_exchange, gold_reserve, treasury_reporting_rates."""
    endpoint_map = {
        "debt_to_penny": "v2/accounting/od/debt_to_penny",
        "rates_of_exchange": "v1/accounting/od/rates_of_exchange",
        "gold_reserve": "v2/accounting/od/gold_reserve",
        "treasury_reporting_rates": "v1/accounting/od/rates_of_exchange",
    }
    path = endpoint_map.get(dataset, dataset)
    try:
        resp = await _get(f"https://api.fiscaldata.treasury.gov/services/api/fiscal_service/{path}", params={
            "page[size]": min(limit, 50), "sort": "-record_date",
        })
    except httpx.HTTPStatusError as exc:
        return f"Treasury API error: {exc.response.status_code}. Available datasets: {', '.join(endpoint_map.keys())}"
    data = resp.json().get("data", [])
    if not data:
        return f"No data for dataset '{dataset}'"
    lines = [f"Dataset: {dataset} (latest {len(data)} records)"]
    for record in data:
        parts = [f"{k}: {v}" for k, v in list(record.items())[:6]]
        lines.append(f"  {' | '.join(parts)}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# 20. Crossref (Academic Metadata)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def search_academic(query: str, limit: int = 5) -> str:
    """Search Crossref for academic papers, books, and articles. Returns titles, authors, DOIs, citations."""
    resp = await _get("https://api.crossref.org/works", params={
        "query": query, "rows": min(limit, 20),
    })
    items = resp.json().get("message", {}).get("items", [])
    if not items:
        return f"No academic results for '{query}'"
    lines = []
    for item in items:
        title = " ".join(item.get("title", ["No title"]))
        authors = ", ".join(
            f"{a.get('given', '')} {a.get('family', '')}" for a in item.get("author", [])[:4]
        )
        doi = item.get("DOI", "?")
        ref_count = item.get("is-referenced-by-count", 0)
        pub_date = item.get("published-print", item.get("published-online", {}))
        parts = pub_date.get("date-parts") if pub_date else None
        year = parts[0][0] if parts and parts[0] else "?"
        container = " ".join(item.get("container-title", []))
        lines.append(f"• {title}\n  Authors: {authors}\n  Journal: {container} ({year})\n  DOI: https://doi.org/{doi}\n  Cited by: {ref_count}")
    return "\n\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# Server entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(transport="stdio")
