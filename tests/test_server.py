import asyncio
import inspect
import json
from functools import partial
from urllib.parse import parse_qs

import httpx
import pytest

import server


TOOL_NAMES = {
    "wikipedia_search", "wikipedia_article", "arxiv_search", "get_weather",
    "convert_currency", "get_exchange_rates", "hackernews_top", "hackernews_story",
    "get_country", "define_word", "check_grammar", "geocode", "reverse_geocode",
    "nasa_apod", "nasa_search", "search_books", "econdb_search", "get_earthquakes",
    "rss_to_json", "crypto_price", "crypto_top", "archive_search",
    "extract_url_metadata", "search_vulnerabilities", "treasury_data", "search_academic",
}


def call(name, /, **kwargs):
    return asyncio.run(getattr(server, name)(**kwargs))


@pytest.fixture(autouse=True)
def http(monkeypatch):
    client = httpx.AsyncClient

    def blocked(request):
        pytest.fail(f"Unmocked HTTP request: {request.method} {request.url}")

    def install(handler):
        requests = []

        def send(request):
            requests.append(request)
            return handler(request)

        monkeypatch.setattr(httpx, "AsyncClient", partial(client, transport=httpx.MockTransport(send)))
        return requests

    install(blocked)
    return install


@pytest.fixture
def mock_api(monkeypatch):
    def install(payload=None, *, text=None):
        async def respond(method, url, **kwargs):
            body = text if text is not None else json.dumps(payload)
            return httpx.Response(200, text=body, request=httpx.Request(method, url))

        monkeypatch.setattr(server, "_get", partial(respond, "GET"))
        monkeypatch.setattr(server, "_post", partial(respond, "POST"))

    return install


JSON_CASES = [
    (
        "wikipedia_search", {"query": "Ada"},
        {"query": {"search": [{"title": "Ada Lovelace", "pageid": 12,
                                "snippet": '<span class="searchmatch">math</span>'}]}},
        ("Ada Lovelace", "pageid: 12", "**math**"),
    ),
    (
        "wikipedia_article", {"title": "Ada Lovelace"},
        {"query": {"pages": {"12": {"extract": "A complete article."}}}},
        ("A complete article.",),
    ),
    (
        "get_weather", {"latitude": 35.7, "longitude": 139.7},
        {"current": {"temperature_2m": 8, "relative_humidity_2m": 65,
                     "wind_speed_10m": 4},
         "daily": {"time": ["2026-12-15"], "temperature_2m_max": [12],
                   "temperature_2m_min": [3], "precipitation_sum": [0.5]}},
        ("8°C", "humidity 65%", "wind 4 km/h", "2026-12-15", "3°C", "12°C", "0.5mm"),
    ),
    (
        "convert_currency", {"amount": 10, "from_currency": "usd", "to_currency": "krw"},
        {"amount": 10, "base": "USD", "date": "2026-12-14", "rates": {"KRW": 14000}},
        ("10 USD", "14000 KRW", "2026-12-14"),
    ),
    (
        "get_exchange_rates", {"base": "eur"},
        {"base": "EUR", "date": "2026-12-14", "rates": {"USD": 1.1, "GBP": 0.85}},
        ("EUR", "2026-12-14", "GBP: 0.85", "USD: 1.1"),
    ),
    (
        "get_country", {"name": "Japan"},
        [{"name": {"common": "Japan", "official": "Japan"}, "capital": ["Tokyo"],
          "population": 123000000, "languages": {"jpn": "Japanese"},
          "currencies": {"JPY": {"name": "Japanese yen"}}, "region": "Asia",
          "subregion": "Eastern Asia", "borders": []}],
        ("Tokyo", "123,000,000", "Japanese", "Japanese yen (JPY)", "Asia", "Borders: None"),
    ),
    (
        "define_word", {"word": "test"},
        [{"word": "test", "phonetic": "/test/", "meanings": [{"partOfSpeech": "noun",
          "definitions": [{"definition": "A trial.", "example": "Run a test."}],
          "synonyms": ["experiment"]}]}],
        ("test", "/test/", "[noun] A trial.", "Run a test.", "experiment"),
    ),
    (
        "check_grammar", {"text": "He are here."},
        {"matches": [{"message": "Use is", "context": {
            "text": "He are here.", "offset": 3, "length": 3},
            "replacements": [{"value": "is"}], "rule": {"id": "AGREEMENT"}}]},
        ("Found 1 issue", "Use is", "AGREEMENT", "He >>>are<<< here.", "Suggestions: is"),
    ),
    (
        "geocode", {"query": "Tokyo"},
        [{"display_name": "Tokyo, Japan", "lat": "35.7", "lon": "139.7", "type": "city"}],
        ("Tokyo, Japan", "Lat: 35.7", "Lon: 139.7", "city"),
    ),
    (
        "reverse_geocode", {"latitude": 35.7, "longitude": 139.7},
        {"display_name": "Tokyo, Japan"}, ("Tokyo, Japan",),
    ),
    (
        "nasa_apod", {},
        {"title": "Moonrise", "date": "2026-12-15", "url": "https://example.test/moon.jpg",
         "explanation": "The Moon above Earth."},
        ("Moonrise", "2026-12-15", "https://example.test/moon.jpg", "The Moon above Earth."),
    ),
    (
        "nasa_search", {"query": "Moon"},
        {"collection": {"items": [{"data": [{"title": "Lunar landing",
            "description": "A historic photograph", "date_created": "1969-07-20T20:17:00Z"}],
            "links": [{"href": "https://example.test/apollo.jpg"}]}]}},
        ("Lunar landing", "1969-07-20", "A historic photograph", "https://example.test/apollo.jpg"),
    ),
    (
        "search_books", {"query": "Dune"},
        {"docs": [{"title": "Dune", "author_name": ["Frank Herbert"],
                   "first_publish_year": 1965, "key": "/works/OL1W", "subject": ["Science fiction"]}]},
        ("Dune by Frank Herbert", "1965", "https://openlibrary.org/works/OL1W", "Science fiction"),
    ),
    (
        "econdb_search", {"query": "GDP"},
        {"results": [{"ticker": "RGDPUS", "description": "Real GDP", "frequency": "Q",
                      "geography": {"name": "United States"}}]},
        ("RGDPUS", "Real GDP", "United States", "Freq: Q"),
    ),
    (
        "get_earthquakes", {},
        {"features": [{"properties": {"place": "Near Tokyo", "mag": 4.5,
            "time": 1735689600000, "url": "https://example.test/quake"}}]},
        ("M4.5", "Near Tokyo", "2025-01-01 00:00 UTC", "https://example.test/quake"),
    ),
    (
        "crypto_price", {"coin": "Bitcoin", "vs_currency": "USD"},
        {"bitcoin": {"usd": 60000, "usd_24h_change": 2.5,
                     "usd_market_cap": 1200000000000, "usd_24h_vol": 30000000000}},
        ("Bitcoin", "$60,000 USD", "+2.50%", "$1,200,000,000,000", "$30,000,000,000"),
    ),
    (
        "crypto_top", {},
        [{"name": "Bitcoin", "symbol": "btc", "current_price": 60000,
          "price_change_percentage_24h": -1.5, "market_cap": 1200000000000}],
        ("Bitcoin (BTC)", "$60,000.00", "-1.50%", "1,200,000,000,000"),
    ),
    (
        "archive_search", {"query": "Voyager"},
        {"response": {"docs": [{"title": "Voyager", "creator": "NASA", "mediatype": "movies",
                                 "year": 1977, "identifier": "voyager-film"}]}},
        ("Voyager", "1977", "movies", "NASA", "https://archive.org/details/voyager-film"),
    ),
    (
        "extract_url_metadata", {"url": "https://example.test"},
        {"data": {"title": "Example", "description": "A page", "author": "Ada",
                  "image": {"url": "https://example.test/image.png"}}},
        ("title: Example", "description: A page", "author: Ada", "https://example.test/image.png"),
    ),
    (
        "search_vulnerabilities", {"keyword": "library"},
        {"vulnerabilities": [{"cve": {"id": "CVE-2026-12345", "published": "2026-12-01T00:00:00",
            "descriptions": [{"lang": "fr", "value": "French description"},
                             {"lang": "en", "value": "Remote code execution"}],
            "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 9.8}}],
                        "cvssMetricV2": [{"cvssData": {"baseScore": 7.0}}]}}}]},
        ("CVE-2026-12345", "CVSS: 9.8", "2026-12-01", "Remote code execution"),
    ),
    (
        "treasury_data", {},
        {"data": [{"record_date": "2026-12-14", "tot_pub_debt_out_amt": "36000000000000"}]},
        ("debt_to_penny", "latest 1 records", "2026-12-14", "36000000000000"),
    ),
    (
        "search_academic", {"query": "neurons"},
        {"message": {"items": [{"title": ["Neural circuits"],
            "author": [{"given": "Ada", "family": "Lovelace"}], "DOI": "10.1234/example",
            "is-referenced-by-count": 42, "published-print": {"date-parts": [[2024, 1]]},
            "container-title": ["Example Journal"]}]}},
        ("Neural circuits", "Ada Lovelace", "Example Journal (2024)",
         "https://doi.org/10.1234/example", "Cited by: 42"),
    ),
]


def test_registered_tools_have_descriptions_and_docstrings():
    tools = asyncio.run(server.mcp.list_tools())
    assert {tool.name for tool in tools} == TOOL_NAMES
    assert len(tools) == 26
    for tool in tools:
        assert tool.description and tool.description.strip()
        assert inspect.getdoc(getattr(server, tool.name))


@pytest.mark.parametrize("name,arguments,payload,expected", JSON_CASES, ids=[c[0] for c in JSON_CASES])
def test_json_wrappers_format_results(http, name, arguments, payload, expected):
    requests = http(lambda request: httpx.Response(200, json=payload, request=request))
    result = call(name, **arguments)
    for value in expected:
        assert value in result
    assert len(requests) == 1
    assert requests[0].method == ("POST" if name == "check_grammar" else "GET")


def test_arxiv_parses_namespaced_atom_and_falls_back_to_id(mock_api):
    mock_api(text='''<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>First\npaper</title><summary>Useful findings</summary>
        <author><name>Ada</name></author><author><name>Alan</name></author>
        <id>https://arxiv.org/abs/1</id>
        <link type="application/pdf" href="https://arxiv.org/pdf/1"/>
        <link type="text/html" href="https://arxiv.org/abs/1v2"/>
      </entry>
      <entry><title>Second paper</title><summary>More findings</summary>
        <author><name>Grace</name></author><id>https://arxiv.org/abs/2</id>
      </entry></feed>''')
    result = call("arxiv_search", query="computing")
    for value in ("First paper", "Ada, Alan", "Useful findings", "https://arxiv.org/abs/1v2",
                  "Second paper", "Grace", "https://arxiv.org/abs/2"):
        assert value in result
    assert "https://arxiv.org/pdf/1" not in result


def test_hackernews_top_fetches_items_and_obeys_count(http):
    payloads = {
        "/v0/topstories.json": [101, 102, 103, 104],
        "/v0/item/101.json": {"title": "First story", "url": "https://example.test/story",
                              "score": 100, "descendants": 12},
        "/v0/item/102.json": {"title": "Ask HN", "score": 50},
        "/v0/item/103.json": None,
    }
    requests = http(lambda request: httpx.Response(200, text=json.dumps(payloads[request.url.path]), request=request))
    result = call("hackernews_top", count=3)
    for value in ("First story", "100pts", "12c", "https://example.test/story",
                  "Ask HN", "https://news.ycombinator.com/item?id=102"):
        assert value in result
    assert [request.url.path for request in requests] == list(payloads)


def test_hackernews_story_fetches_only_five_comments(http):
    payloads = {
        "/v0/item/1.json": {"title": "Discussion", "url": "https://example.test/discussion",
                            "score": 8, "descendants": 6, "by": "author", "text": "Story text",
                            "kids": [2, 3, 4, 5, 6, 7]},
        "/v0/item/2.json": {"by": "Ada", "text": "It&#x27;s useful<p>More text"},
        "/v0/item/3.json": None,
        "/v0/item/4.json": {"deleted": True},
        "/v0/item/5.json": {"by": "Alan", "text": "Another comment"},
        "/v0/item/6.json": {"by": "Grace", "text": "Final included comment"},
    }
    requests = http(lambda request: httpx.Response(200, text=json.dumps(payloads[request.url.path]), request=request))
    result = call("hackernews_story", story_id=1)
    for value in ("Discussion", "Score: 8", "Comments: 6", "By: author", "Story text",
                  "[Ada]: It's useful\nMore text", "Another comment", "Final included comment"):
        assert value in result
    assert len(requests) == 6


FEEDS = [
    '''<rss version="2.0"><channel><title>Example feed</title><description>News</description>
      <item><title>First item</title><link>https://example.test/first</link>
        <description>First summary</description><pubDate>2026-12-15</pubDate></item>
      <item><title>Second item</title><link>https://example.test/second</link></item>
    </channel></rss>''',
    '''<feed xmlns="http://www.w3.org/2005/Atom"><title>Example feed</title><subtitle>News</subtitle>
      <entry><title>First item</title><link rel="self" href="https://example.test/entry.xml"/>
        <link rel="alternate" href="https://example.test/first"/><summary>First summary</summary>
        <updated>2026-12-15T00:00:00Z</updated></entry>
      <entry><title>Second item</title><link href="https://example.test/second"/></entry>
    </feed>''',
]


@pytest.mark.parametrize("feed", FEEDS, ids=["rss", "atom"])
def test_rss_accepts_xml_feeds_and_limits_output(mock_api, feed):
    mock_api(text=feed)
    result = call("rss_to_json", feed_url="https://example.test/feed", limit=1)
    for value in ("Example feed", "First item", "https://example.test/first", "First summary", "2026-12-15"):
        assert value in result
    assert "Second item" not in result


def test_rss_requests_keyless_xml_and_preserves_rfc_dates(http):
    xml = """<rss><channel><title>Stories</title><item><title>News</title>
        <pubDate>Wed, 02 Oct 2002 13:00:00 GMT</pubDate></item></channel></rss>"""
    requests = http(lambda request: httpx.Response(200, text=xml))
    url = "https://example.test/feed"
    assert "02 Oct 2002" in call("rss_to_json", feed_url=url)
    assert requests[0].url.host == "api.rss2json.com"
    assert dict(requests[0].url.params) == {"rss_url": url, "format": "xml"}


def test_rss_accepts_rss2json_response(mock_api):
    mock_api({"status": "ok", "feed": {"title": "JSON feed", "description": "News"},
              "items": [{"title": "JSON item", "link": "https://example.test/json",
                         "pubDate": "2026-12-15", "description": "JSON summary"}]})
    result = call("rss_to_json", feed_url="https://example.test/feed")
    for value in ("JSON feed", "JSON item", "https://example.test/json", "JSON summary"):
        assert value in result


@pytest.mark.parametrize("body", ["<rss><broken>", "not a feed", '{"status":"error","message":"Bad feed"}'])
def test_rss_reports_unparseable_feeds(mock_api, body):
    mock_api(text=body)
    assert "Failed to parse feed" in call("rss_to_json", feed_url="https://example.test/feed")


EMPTY_CASES = [
    ("wikipedia_search", {"query": "missing"}, {}, "No Wikipedia results"),
    ("wikipedia_article", {"title": "missing"}, {}, "No article found"),
    ("convert_currency", {"amount": 1, "from_currency": "USD", "to_currency": "XXX"}, {}, "Could not convert"),
    ("hackernews_top", {}, [], "No stories found"),
    ("hackernews_story", {"story_id": 1}, None, "Story 1 not found"),
    ("get_country", {"name": "Atlantis"}, [], "Country 'Atlantis' not found"),
    ("define_word", {"word": "xyzzy"}, [], "No definition found for 'xyzzy'"),
    ("check_grammar", {"text": "Correct."}, {}, "No grammar or style issues"),
    ("geocode", {"query": "missing"}, [], "No location found"),
    ("reverse_geocode", {"latitude": 0, "longitude": 0}, {}, "No result for 0, 0"),
    ("nasa_search", {"query": "missing"}, {}, "No NASA results"),
    ("search_books", {"query": "missing"}, {}, "No books found"),
    ("econdb_search", {"query": "missing"}, {}, "No economic datasets"),
    ("get_earthquakes", {}, {}, "No earthquakes found"),
    ("crypto_price", {"coin": "missing"}, {}, "Coin 'missing' not found"),
    ("crypto_top", {}, [], "CoinGecko rate limit hit or error"),
    ("crypto_top", {}, {"error": "rate limit"}, "CoinGecko rate limit hit or error"),
    ("archive_search", {"query": "missing"}, {}, "No Archive.org results"),
    ("extract_url_metadata", {"url": "https://example.test"}, {}, "Could not extract data"),
    ("extract_url_metadata", {"url": "https://example.test"}, {"data": {"unused": 1}}, "No metadata extracted"),
    ("search_vulnerabilities", {"keyword": "missing"}, {}, "No CVEs found"),
    ("treasury_data", {}, {}, "No data for dataset"),
    ("search_academic", {"query": "missing"}, {}, "No academic results"),
]


@pytest.mark.parametrize("name,arguments,payload,expected", EMPTY_CASES, ids=[c[0] for c in EMPTY_CASES])
def test_empty_results_are_readable(mock_api, name, arguments, payload, expected):
    mock_api(payload)
    assert expected in call(name, **arguments)


def test_arxiv_empty_feed(mock_api):
    mock_api(text='<feed xmlns="http://www.w3.org/2005/Atom"/>')
    assert "No arXiv results" in call("arxiv_search", query="missing")


def test_usgs_no_content_is_an_empty_result(http):
    http(lambda request: httpx.Response(204))
    assert "No earthquakes found" in call("get_earthquakes")


def test_crossref_empty_date_parts_preserve_the_paper(mock_api):
    mock_api({"message": {"items": [{"title": ["Undated"], "published-print": {"date-parts": []}}]}})
    assert "Undated" in call("search_academic", query="undated")


def test_wikipedia_article_truncates_long_extracts(mock_api):
    mock_api({"query": {"pages": {"1": {"extract": "a" * 8001}}}})
    result = call("wikipedia_article", title="Long article")
    assert result.startswith("a" * 8000)
    assert "a" * 8001 not in result
    assert "truncated" in result


def test_nasa_search_accepts_empty_item_data_and_links(mock_api):
    mock_api({"collection": {"items": [{"data": [], "links": []}]}})
    result = call("nasa_search", query="Moon")
    assert isinstance(result, str) and result


@pytest.mark.parametrize("name,payload", [
    ("crypto_price", {"bitcoin": {"usd": None, "usd_market_cap": None,
                                  "usd_24h_change": None, "usd_24h_vol": None}}),
    ("crypto_top", [{"name": "Bitcoin", "symbol": "btc", "current_price": None,
                     "price_change_percentage_24h": None, "market_cap": None}]),
])
def test_crypto_accepts_unavailable_numeric_fields(mock_api, name, payload):
    mock_api(payload)
    result = call(name)
    assert "Bitcoin" in result
    assert "?" in result or "N/A" in result


REQUEST_CASES = [
    ("wikipedia_search", {"query": "Ada"}, {}, {"srsearch": "Ada", "list": "search"}),
    ("wikipedia_article", {"title": "Ada"}, {}, {"titles": "Ada", "explaintext": "true"}),
    ("get_weather", {"latitude": 35.7, "longitude": -139.7}, {},
     {"latitude": "35.7", "longitude": "-139.7", "timezone": "auto"}),
    ("convert_currency", {"amount": 10, "from_currency": "usd", "to_currency": "krw"},
     {"rates": {"KRW": 14000}}, {"amount": "10", "from": "USD", "to": "KRW"}),
    ("get_exchange_rates", {"base": "eur"}, {}, {"from": "EUR"}),
    ("get_country", {"name": "Japan"}, [], {"fields": "name,capital,population,languages,currencies,region,subregion,borders,flags,timezones"}),
    ("geocode", {"query": "New York & nearby"}, [], {"q": "New York & nearby", "format": "json"}),
    ("reverse_geocode", {"latitude": 35.7, "longitude": 139.7}, {}, {"lat": "35.7", "lon": "139.7"}),
    ("nasa_apod", {}, {}, {"api_key": "DEMO_KEY"}),
    ("nasa_search", {"query": "Moon"}, {}, {"q": "Moon"}),
    ("search_books", {"query": "Dune"}, {}, {"q": "Dune"}),
    ("econdb_search", {"query": "GDP"}, {}, {"search": "GDP"}),
    ("get_earthquakes", {"min_magnitude": 5.5}, {}, {"minmagnitude": "5.5", "format": "geojson"}),
    ("crypto_price", {"coin": "Bitcoin", "vs_currency": "USD"}, {}, {"ids": "bitcoin", "vs_currencies": "usd"}),
    ("crypto_top", {"vs_currency": "EUR"}, [], {"vs_currency": "eur", "order": "market_cap_desc"}),
    ("archive_search", {"query": "Voyager"}, {}, {"q": "Voyager"}),
    ("extract_url_metadata", {"url": "https://example.test"}, {}, {"url": "https://example.test"}),
    ("search_vulnerabilities", {"keyword": "library"}, {}, {"keywordSearch": "library"}),
    ("treasury_data", {"dataset": "treasury_reporting_rates"}, {}, {"sort": "-record_date"}),
    ("search_academic", {"query": "neurons"}, {}, {"query": "neurons"}),
]


@pytest.mark.parametrize("name,arguments,payload,params", REQUEST_CASES, ids=[c[0] for c in REQUEST_CASES])
def test_request_parameters(http, name, arguments, payload, params):
    requests = http(lambda request: httpx.Response(200, json=payload, request=request))
    call(name, **arguments)
    request = requests[0]
    for key, value in params.items():
        assert request.url.params[key] == value
    assert request.headers["user-agent"].startswith("api-bridge-mcp/")
    if name == "wikipedia_article":
        assert "exintro" not in request.url.params
    if name == "get_weather":
        assert request.url.copy_with(query=None) == "https://api.open-meteo.com/v1/forecast"
    if name == "treasury_data":
        assert request.url.path.endswith("/v1/accounting/od/rates_of_exchange")


def test_grammar_posts_form_encoded_text(http):
    requests = http(lambda request: httpx.Response(200, json={"matches": []}, request=request))
    call("check_grammar", text="Café & tea = good", language="en-GB")
    request = requests[0]
    assert request.method == "POST"
    assert request.url == "https://api.languagetool.org/v2/check"
    assert request.headers["content-type"].startswith("application/x-www-form-urlencoded")
    assert parse_qs(request.content.decode()) == {"text": ["Café & tea = good"], "language": ["en-GB"]}


LIMIT_CASES = [
    ("wikipedia_search", {"query": "x", "limit": 100}, {}, "srlimit", "20"),
    ("arxiv_search", {"query": "x", "max_results": 100}, None, "max_results", "20"),
    ("nasa_search", {"query": "x", "max_results": 100}, {}, "page_size", "20"),
    ("search_books", {"query": "x", "limit": 100}, {}, "limit", "20"),
    ("get_earthquakes", {"limit": 100}, {}, "limit", "50"),
    ("crypto_top", {"limit": 100}, [], "per_page", "50"),
    ("archive_search", {"query": "x", "limit": 100}, {}, "rows", "20"),
    ("search_vulnerabilities", {"keyword": "x", "limit": 100}, {}, "resultsPerPage", "20"),
    ("treasury_data", {"limit": 100}, {}, "page[size]", "50"),
    ("search_academic", {"query": "x", "limit": 100}, {}, "rows", "20"),
]


@pytest.mark.parametrize("name,arguments,payload,param,limit", LIMIT_CASES, ids=[c[0] for c in LIMIT_CASES])
def test_provider_result_limits(http, name, arguments, payload, param, limit):
    def respond(request):
        if name == "arxiv_search":
            return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"/>', request=request)
        return httpx.Response(200, json=payload, request=request)

    requests = http(respond)
    call(name, **arguments)
    assert requests[0].url.params[param] == limit
    if name == "arxiv_search":
        assert requests[0].url.copy_with(query=None) == "https://export.arxiv.org/api/query"
        assert requests[0].url.params["search_query"] == "all:x"


TOOL_ARGUMENTS = {name: arguments for name, arguments, _, _ in JSON_CASES} | {
    "arxiv_search": {"query": "x"}, "hackernews_top": {},
    "hackernews_story": {"story_id": 1}, "rss_to_json": {"feed_url": "https://example.test/feed"},
}
HANDLED_ERRORS = {"econdb_search", "search_vulnerabilities", "treasury_data"}


@pytest.mark.parametrize("name", sorted(TOOL_NAMES - HANDLED_ERRORS))
@pytest.mark.parametrize("status", [429, 503])
def test_http_errors_raise_before_parsing(http, name, status):
    requests = http(lambda request: httpx.Response(status, text="not JSON or XML", request=request))
    with pytest.raises(httpx.HTTPStatusError) as error:
        call(name, **TOOL_ARGUMENTS[name])
    assert error.value.response.status_code == status
    assert error.value.request.url == requests[0].url


@pytest.mark.parametrize("name,arguments,status,expected", [
    ("get_country", {"name": "missing"}, 404, "Country 'missing' not found"),
    ("define_word", {"word": "missing"}, 404, "No definition found for 'missing'"),
    ("econdb_search", {"query": "x"}, 503, "Econdb request failed: 503"),
    ("search_vulnerabilities", {"keyword": "x"}, 429, "NVD API error: 429"),
    ("treasury_data", {}, 500, "Treasury API error: 500"),
])
def test_documented_http_errors_remain_readable(http, name, arguments, status, expected):
    http(lambda request: httpx.Response(status, text="not JSON", request=request))
    assert expected in call(name, **arguments)


@pytest.mark.parametrize("name", ["hackernews_top", "hackernews_story"])
def test_hackernews_checks_nested_http_status(http, name):
    def respond(request):
        if request.url.path.endswith("topstories.json"):
            return httpx.Response(200, json=[2], request=request)
        if request.url.path.endswith("item/1.json"):
            return httpx.Response(200, json={"title": "Story", "kids": [2]}, request=request)
        return httpx.Response(503, text="not JSON", request=request)

    http(respond)
    with pytest.raises(httpx.HTTPStatusError) as error:
        call(name, **TOOL_ARGUMENTS[name])
    assert error.value.response.status_code == 503
    assert error.value.request.url.path.endswith("/item/2.json")
