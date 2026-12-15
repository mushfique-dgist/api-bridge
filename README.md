<div align="center">

<img src="docs/media/icon.svg" width="76" alt="api-bridge icon">

# api-bridge

**20 free public APIs as MCP tools. No API keys.**

One Python file gives Claude, or any MCP client, 26 tools for Wikipedia, arXiv,
weather, currency, news, maps, books, earthquakes, crypto, CVEs, and more.

[![CI](https://img.shields.io/github/actions/workflow/status/mushfique-dgist/api-bridge/ci.yml?branch=main&style=for-the-badge&label=CI)](https://github.com/mushfique-dgist/api-bridge/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-059669?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-stdio-059669?style=for-the-badge)](https://modelcontextprotocol.io)
[![Tests](https://img.shields.io/badge/Tests-147%20mocked-059669?style=for-the-badge&logo=pytest&logoColor=white)](tests/test_server.py)
[![License](https://img.shields.io/badge/License-MIT-30363d?style=for-the-badge)](LICENSE)

[Quick start](#quick-start) · [Connect a client](#connect-a-client) · [Tools](#tools) · [Limits](#limits)

</div>

## What it is

`server.py` is a single-file [FastMCP](https://github.com/modelcontextprotocol/python-sdk) server. Each tool calls one public endpoint over HTTPS with `httpx` and returns plain text the model can read. There is nothing to sign up for and no keys to manage.

## Quick start

**With [uv](https://docs.astral.sh/uv/)** (recommended). The script carries its own dependencies as [PEP 723](https://peps.python.org/pep-0723/) inline metadata, so uv sets everything up on first run:

```sh
git clone https://github.com/mushfique-dgist/api-bridge
cd api-bridge
uv run server.py
```

**With pip:**

```sh
pip install -e .
python server.py
```

The server speaks MCP over stdio, so on its own it waits silently for a client. Connect one below.

## Connect a client

**Claude Code**, one command:

```sh
claude mcp add api-bridge -- uv run --directory /path/to/api-bridge server.py
```

**Claude Desktop, or any stdio MCP client.** Add this to the client's `mcpServers` config (for Claude Desktop, `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "api-bridge": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/api-bridge", "server.py"]
    }
  }
}
```

Replace `/path/to/api-bridge` with the folder you cloned. On Windows, use a path like `C:/Users/you/api-bridge`.

## Tools

26 tools over 20 services.

### Research & Knowledge

| Tool | What it does | Source |
|---|---|---|
| `wikipedia_search` | Search Wikipedia articles | Wikipedia |
| `wikipedia_article` | Plain-text extract of an article by title | Wikipedia |
| `arxiv_search` | Search preprints by keyword | arXiv |
| `search_academic` | Search published papers, with DOIs | Crossref |
| `search_books` | Search books by title, author, or subject | Open Library |
| `define_word` | English definitions, phonetics, examples | Free Dictionary |
| `check_grammar` | Grammar and spelling check for a text | LanguageTool |
| `archive_search` | Search books, audio, video, and software in the Internet Archive | Internet Archive |

### Weather & Geography

| Tool | What it does | Source |
|---|---|---|
| `get_weather` | Current weather and 7-day forecast for coordinates | Open-Meteo |
| `geocode` | Place name to coordinates | OpenStreetMap Nominatim |
| `reverse_geocode` | Coordinates to address | OpenStreetMap Nominatim |
| `get_country` | Capital, population, currency, languages | REST Countries |
| `get_earthquakes` | Earthquakes above a magnitude, last 30 days | USGS |

### News & Media

| Tool | What it does | Source |
|---|---|---|
| `hackernews_top` | Current top stories | Hacker News |
| `hackernews_story` | One story with its top comments | Hacker News |
| `rss_to_json` | Read an RSS or Atom feed as structured text | RSS/Atom feeds |
| `nasa_apod` | Astronomy Picture of the Day with explanation | NASA APOD |
| `nasa_search` | Search NASA's image and video library | NASA Image Library |

### Economics & Crypto

| Tool | What it does | Source |
|---|---|---|
| `convert_currency` | Convert an amount between currencies (ECB rates) | FX rates (Frankfurter) |
| `get_exchange_rates` | All rates for a base currency | FX rates (Frankfurter) |
| `econdb_search` | Search macroeconomic datasets (GDP, inflation, ...) | EconDB |
| `treasury_data` | Debt to the penny, exchange rates, gold reserve | US Treasury Fiscal Data |
| `crypto_price` | Price of one coin in a currency | CoinGecko |
| `crypto_top` | Top coins by market cap | CoinGecko |

### Security & Web Utilities

| Tool | What it does | Source |
|---|---|---|
| `search_vulnerabilities` | Search CVEs by keyword | NIST NVD |
| `extract_url_metadata` | Title, description, author, images of any URL | Microlink |

## Verification

```sh
pip install -e ".[dev]"
pytest
```

147 tests, all with mocked HTTP: no test touches the network, so results do not depend on upstream uptime. They cover every tool's output formatting, request parameters, result limits, empty results, malformed feeds, and 429/503 upstream errors. [CI](.github/workflows/ci.yml) runs the suite on Python 3.12 and 3.13 for every push and pull request.

## Limits

- **Upstream rate limits apply.** These are shared public services. Nominatim allows about one request per second, CoinGecko, NVD, and LanguageTool throttle anonymous clients, and NASA APOD runs on the shared `DEMO_KEY`. Heavy use will hit `429` errors.
- **Results depend on the services being up.** If an upstream API changes or goes down, its tool fails until it recovers or the code is updated. Tests are mocked and will not catch that.
- **Two tools go through a third party.** `rss_to_json` uses rss2json.com and `extract_url_metadata` uses microlink.io, so the URLs you pass are sent to those services.
- **No auth, no cache.** The server has no authentication layer and no persistent response caching. Every call is a fresh request. Run it only as a local stdio server for your own client.

## License

[MIT](LICENSE)
