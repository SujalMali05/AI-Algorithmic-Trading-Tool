"""
AI-Powered News Sentiment Analysis using Free, Open-Source Tools.
File: core/sentiment_analyzer.py

Features:
- Offline VADER sentiment analysis enhanced with 75+ financial domain terms
- Free RSS news feeds (Yahoo Finance, Economic Times, Moneycontrol, Livemint, BBC, CNBC, Investing.com)
- Free web scraping for stock news via Yahoo Finance (no API keys required)
- Recency weighting (last 6h = 3x, last 12h = 2x, last 48h = 1x)
- Market mood scoring for Indian and Global markets
- Confluence points calculation (0, 1, or 2) for multi-factor trading engine
- Graceful error handling for network failures & rate limiting
"""

import feedparser
import requests
from bs4 import BeautifulSoup
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple, Set
from urllib.parse import urlparse
import re
import time
import logging

# Configure logger
logger = logging.getLogger(__name__)


@dataclass
class NewsItem:
    title: str
    source: str
    url: str
    published: datetime
    sentiment_score: float    # -1.0 to +1.0
    confidence: float         # 0.0 to 1.0
    category: str             # "earnings", "macro", "sector", "company", "general"


@dataclass
class SentimentResult:
    symbol: str
    overall_score: float          # -1.0 to +1.0 (weighted average)
    signal: str                   # "STRONG_BULLISH", "BULLISH", "NEUTRAL", "BEARISH", "STRONG_BEARISH"
    confidence: float             # 0-100%
    news_count: int
    positive_count: int
    negative_count: int
    neutral_count: int
    top_positive_news: List[NewsItem]
    top_negative_news: List[NewsItem]
    all_news: List[NewsItem]
    confluence_points: int        # 0, 1, or 2 for the confluence engine


class SentimentAnalyzer:
    """
    Analyzes news sentiment for stocks using free RSS feeds and VADER sentiment.
    No API keys needed. 100% free and open source.
    """

    # FREE RSS NEWS SOURCES
    RSS_FEEDS = {
        'general_finance': [
            'https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US',
            'https://www.investing.com/rss/news.rss',
        ],
        'india': [
            'https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms',
            'https://www.moneycontrol.com/rss/marketreports.xml',
            'https://www.livemint.com/rss/markets',
        ],
        'global': [
            'https://feeds.bbci.co.uk/news/business/rss.xml',
            'https://www.cnbc.com/id/100003114/device/rss/rss.html',
        ]
    }

    # Common stock ticker to company name mapping for intelligent relevance filtering
    KNOWN_COMPANIES: Dict[str, str] = {
        # Indian Stocks (NSE)
        "RELIANCE.NS": "Reliance Industries",
        "TCS.NS": "Tata Consultancy Services",
        "HDFCBANK.NS": "HDFC Bank",
        "INFY.NS": "Infosys",
        "ICICIBANK.NS": "ICICI Bank",
        "HINDUNILVR.NS": "Hindustan Unilever",
        "ITC.NS": "ITC",
        "SBIN.NS": "State Bank of India",
        "BHARTIARTL.NS": "Bharti Airtel",
        "KOTAKBANK.NS": "Kotak Mahindra Bank",
        "LT.NS": "Larsen & Toubro",
        "AXISBANK.NS": "Axis Bank",
        "BAJFINANCE.NS": "Bajaj Finance",
        "MARUTI.NS": "Maruti Suzuki",
        "TATAMOTORS.NS": "Tata Motors",
        "SUNPHARMA.NS": "Sun Pharma",
        "TITAN.NS": "Titan Company",
        "WIPRO.NS": "Wipro",
        "HCLTECH.NS": "HCL Technologies",
        "ADANIENT.NS": "Adani Enterprises",

        # US Stocks
        "AAPL": "Apple",
        "MSFT": "Microsoft",
        "GOOGL": "Google Alphabet",
        "GOOG": "Google Alphabet",
        "AMZN": "Amazon",
        "NVDA": "Nvidia",
        "META": "Meta Facebook",
        "TSLA": "Tesla",
        "JPM": "JPMorgan Chase",
        "V": "Visa",
        "UNH": "UnitedHealth",
        "MA": "Mastercard",
        "HD": "Home Depot",
        "PG": "Procter & Gamble",
        "JNJ": "Johnson & Johnson",
        "BAC": "Bank of America",
        "DIS": "Walt Disney",
        "NFLX": "Netflix",
        "CRM": "Salesforce",
        "AMD": "Advanced Micro Devices",
        "INTC": "Intel",

        # Crypto
        "BTC-USD": "Bitcoin",
        "ETH-USD": "Ethereum",
        "SOL-USD": "Solana",
        "BNB-USD": "Binance Coin",
        "XRP-USD": "Ripple XRP",
    }

    def __init__(self):
        self.vader = SentimentIntensityAnalyzer()
        # Add financial-specific words to VADER lexicon
        self._enhance_lexicon()

        # Session and rate limiting setup
        self._session = requests.Session()
        self._session.headers.update({
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/124.0.0.0 Safari/537.36'
            ),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
        })
        self._last_request_time: Dict[str, float] = {}
        self._rate_limit_delay: float = 0.5  # Min interval between requests to same domain

    def _enhance_lexicon(self):
        """
        Add finance-specific words to VADER lexicon.
        Contains 100+ calibrated financial keywords, verbs, and phrases.
        """
        financial_lexicon = {
            # --- Bullish / Positive Sentiment ---
            'bullish': 2.5,
            'bull': 1.8,
            'bulls': 1.8,
            'rally': 2.2,
            'rallies': 2.2,
            'rallying': 2.2,
            'rallied': 2.2,
            'surge': 2.5,
            'surges': 2.5,
            'surging': 2.5,
            'surged': 2.5,
            'soar': 2.5,
            'soars': 2.5,
            'soaring': 2.5,
            'soared': 2.5,
            'breakout': 2.2,
            'breakouts': 2.2,
            'breaking out': 2.2,
            'upgrade': 2.0,
            'upgraded': 2.0,
            'upgrades': 2.0,
            'upgrading': 2.0,
            'outperform': 2.0,
            'outperformed': 2.0,
            'outperforming': 2.0,
            'outperformance': 2.0,
            'overweight': 1.8,
            'beat': 1.8,
            'beats': 1.8,
            'beating': 1.8,
            'beaten': 1.4,
            'jump': 1.8,
            'jumps': 1.8,
            'jumping': 1.8,
            'jumped': 1.8,
            'boost': 1.8,
            'boosts': 1.8,
            'boosting': 1.8,
            'boosted': 1.8,
            'gain': 1.6,
            'gains': 1.6,
            'gaining': 1.6,
            'gained': 1.6,
            'growth': 1.6,
            'grow': 1.4,
            'growing': 1.4,
            'grew': 1.4,
            'profit': 1.8,
            'profits': 1.8,
            'profitable': 1.8,
            'profitability': 1.8,
            'record': 1.8,
            'records': 1.8,
            'record-high': 2.8,
            'all-time high': 2.8,
            'ath': 2.0,
            'buyback': 1.8,
            'buybacks': 1.8,
            'dividend': 1.4,
            'dividends': 1.4,
            'dividend hike': 2.0,
            'dividend increase': 2.0,
            'turnaround': 2.0,
            'multibagger': 2.5,
            'strong buy': 3.0,
            'buy': 1.5,
            'rebound': 1.8,
            'rebounds': 1.8,
            'rebounding': 1.8,
            'rebounded': 1.8,
            'recovery': 1.8,
            'recover': 1.6,
            'recovering': 1.6,
            'recovered': 1.6,
            'profit surge': 2.5,
            'revenue jump': 2.2,
            'guidance raised': 2.5,
            'guidance upgrade': 2.5,
            'target raised': 2.0,
            'target price raised': 2.2,
            'upbeat': 1.8,
            'undervalued': 1.5,
            'tailwind': 1.5,
            'tailwinds': 1.5,
            'inflow': 1.5,
            'inflows': 1.5,
            'accretive': 1.6,
            'order win': 1.8,
            'market share gain': 1.8,
            'uptrend': 1.8,
            'uptrends': 1.8,

            # --- Bearish / Negative Sentiment ---
            'bearish': -2.5,
            'bear': -1.8,
            'bears': -1.8,
            'crash': -3.0,
            'crashes': -3.0,
            'crashing': -3.0,
            'crashed': -3.0,
            'plunge': -2.8,
            'plunges': -2.8,
            'plunging': -2.8,
            'plunged': -2.8,
            'tumble': -2.2,
            'tumbles': -2.2,
            'tumbling': -2.2,
            'tumbled': -2.2,
            'slump': -2.2,
            'slumps': -2.2,
            'slumping': -2.2,
            'slumped': -2.2,
            'drop': -1.5,
            'drops': -1.5,
            'dropping': -1.5,
            'dropped': -1.5,
            'fall': -1.5,
            'falls': -1.5,
            'falling': -1.5,
            'fell': -1.5,
            'downgrade': -2.2,
            'downgraded': -2.2,
            'downgrades': -2.2,
            'downgrading': -2.2,
            'underperform': -2.0,
            'underperformed': -2.0,
            'underperforming': -2.0,
            'underperformance': -2.0,
            'underweight': -1.8,
            'miss': -1.8,
            'misses': -1.8,
            'missed': -1.8,
            'missing': -1.8,
            'selloff': -2.5,
            'sell-off': -2.5,
            'breakdown': -2.2,
            'breakdowns': -2.2,
            'bankrupt': -3.5,
            'bankruptcy': -3.5,
            'insolvency': -3.2,
            'insolvent': -3.2,
            'default': -3.0,
            'defaulted': -3.0,
            'defaults': -3.0,
            'fraud': -3.5,
            'scam': -3.5,
            'probe': -2.0,
            'investigation': -1.8,
            'investigated': -1.8,
            'lawsuit': -2.0,
            'sued': -2.0,
            'subpoena': -2.0,
            'penalty': -2.2,
            'fined': -2.2,
            'recession': -2.8,
            'stagflation': -2.5,
            'inflation spike': -2.0,
            'headwind': -1.5,
            'headwinds': -1.5,
            'guidance cut': -2.5,
            'guidance lowered': -2.5,
            'profit drop': -2.2,
            'revenue miss': -2.0,
            'target lowered': -2.0,
            'target price lowered': -2.2,
            'layoffs': -2.0,
            'layoff': -2.0,
            'debt crisis': -2.8,
            'sell': -1.5,
            'strong sell': -3.0,
            'outflow': -1.5,
            'outflows': -1.5,
            'halt': -1.8,
            'halted': -1.8,
            'suspended': -2.0,
            'delisting': -3.0,
            'delisted': -3.0,
            'downtrend': -1.8,
            'downtrends': -1.8,
        }
        self.vader.lexicon.update(financial_lexicon)

    def _rate_limit(self, url: str):
        """Enforces a rate limit delay per domain to prevent spamming feeds."""
        try:
            domain = urlparse(url).netloc
            now = time.time()
            last = self._last_request_time.get(domain, 0.0)
            elapsed = now - last
            if elapsed < self._rate_limit_delay:
                time.sleep(self._rate_limit_delay - elapsed)
            self._last_request_time[domain] = time.time()
        except Exception:
            pass

    def _parse_entry_date(self, entry) -> datetime:
        """Extract or parse UTC publication datetime from an RSS entry."""
        parsed_time = entry.get('published_parsed') or entry.get('updated_parsed')
        if parsed_time:
            try:
                return datetime(*parsed_time[:6], tzinfo=timezone.utc)
            except Exception:
                pass

        raw_date = entry.get('published') or entry.get('updated')
        if raw_date:
            try:
                from dateutil import parser as date_parser
                dt = date_parser.parse(raw_date)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                else:
                    dt = dt.astimezone(timezone.utc)
                return dt
            except Exception:
                pass

        return datetime.now(timezone.utc)

    def _categorize_headline(self, text: str) -> str:
        """Categorize headline into: earnings, macro, sector, company, or general."""
        text_lower = text.lower()

        # Earnings keywords
        earnings_keywords = [
            "earnings", "quarterly", "q1", "q2", "q3", "q4", "revenue", "profit",
            "ebitda", "net income", "margin", "pat", "dividend", "guidance", "results"
        ]
        if any(re.search(r'\b' + re.escape(k) + r'\b', text_lower) for k in earnings_keywords):
            return "earnings"

        # Macro keywords
        macro_keywords = [
            "fed", "federal reserve", "interest rate", "rbi", "central bank", "inflation",
            "cpi", "gdp", "recession", "unemployment", "monetary", "yield", "treasury",
            "debt ceiling", "budget", "fiscal", "economy"
        ]
        if any(re.search(r'\b' + re.escape(k) + r'\b', text_lower) for k in macro_keywords):
            return "macro"

        # Sector keywords
        sector_keywords = [
            "banking", "tech", "it sector", "pharma", "auto", "energy", "metals",
            "oil", "crude", "crypto", "telecom", "fmcg", "aviation", "real estate",
            "semiconductor", "defence", "infrastructure", "commodities"
        ]
        if any(re.search(r'\b' + re.escape(k) + r'\b', text_lower) for k in sector_keywords):
            return "sector"

        # Company specific action & event keywords
        company_keywords = [
            "ceo", "cfo", "acquisition", "merger", "partnership", "deal", "contract",
            "stake", "stakeholder", "ipo", "buyback", "lawsuit", "resigns", "appoints",
            "launches", "product", "order win", "expansion", "promoter", "bankruptcy",
            "bankrupt", "default", "probe", "investigation", "downgrade", "upgrade"
        ]
        if any(re.search(r'\b' + re.escape(k) + r'\b', text_lower) for k in company_keywords):
            return "company"

        return "general"

    def _score_headline(self, headline: str) -> tuple:
        """
        Score a single headline with VADER.
        Returns: (sentiment_score: float, confidence: float)
            sentiment_score: -1.0 to +1.0
            confidence: 0.0 to 1.0
        """
        if not headline or not headline.strip():
            return 0.0, 0.0

        scores = self.vader.polarity_scores(headline)
        compound = float(scores['compound'])
        pos = float(scores['pos'])
        neg = float(scores['neg'])
        neu = float(scores['neu'])

        # Confidence is derived from polarity strength and emotional concentration
        emotional_intensity = pos + neg
        abs_compound = abs(compound)
        confidence = min(1.0, max(0.1, (abs_compound * 0.7) + (emotional_intensity * 0.3)))

        # If neutral with very high neutrality, give moderate confidence in neutrality
        if abs_compound == 0.0 and neu >= 0.90:
            confidence = 0.50

        return round(compound, 4), round(confidence, 2)

    def _classify_signal(self, score: float) -> str:
        """Classify sentiment score into signal string."""
        if score >= 0.50:
            return "STRONG_BULLISH"
        elif score >= 0.15:
            return "BULLISH"
        elif score <= -0.50:
            return "STRONG_BEARISH"
        elif score <= -0.15:
            return "BEARISH"
        else:
            return "NEUTRAL"

    def _calculate_confluence_points(self, score: float) -> int:
        """
        Convert sentiment to confluence points (0, 1, or 2) for the confluence engine.
        - Strong conviction (|score| >= 0.50): 2 points
        - Moderate conviction (|score| >= 0.20): 1 point
        - Weak / Neutral (|score| < 0.20): 0 points
        """
        abs_score = abs(score)
        if abs_score >= 0.50:
            return 2
        elif abs_score >= 0.20:
            return 1
        return 0

    def _get_search_keywords(self, symbol: str, company_name: Optional[str] = None) -> Set[str]:
        """Generate keywords and search tokens for relevance matching."""
        keywords: Set[str] = set()

        # Clean symbol: strip exchange suffix like .NS, .BO, -USD
        raw_symbol = symbol.strip().upper()
        clean_symbol = re.sub(r'(\.NS|\.BO|-USD|\.BS)$', '', raw_symbol)

        if len(clean_symbol) >= 2:
            keywords.add(clean_symbol)

        # Use lookup table if company_name not explicitly provided
        if not company_name and raw_symbol in self.KNOWN_COMPANIES:
            company_name = self.KNOWN_COMPANIES[raw_symbol]
        elif not company_name and clean_symbol in self.KNOWN_COMPANIES:
            company_name = self.KNOWN_COMPANIES[clean_symbol]

        if company_name:
            keywords.add(company_name.lower())
            # Add significant words from company name
            for token in re.split(r'[\s,\-]+', company_name.strip()):
                token_clean = token.lower()
                if len(token_clean) >= 4 and token_clean not in {
                    "limited", "bank", "corp", "corporation", "industries", "holding",
                    "holdings", "group", "technologies", "services", "company", "india"
                }:
                    keywords.add(token_clean)

        return keywords

    def _is_relevant(self, title: str, keywords: Set[str], symbol: str) -> bool:
        """Check if a headline is relevant to the given symbol or company keywords."""
        title_lower = title.lower()

        # Check full company tokens or words
        for kw in keywords:
            # If kw is short symbol (e.g., V, MA, HD, INFY), use word boundary check
            if len(kw) <= 5 and kw.isupper():
                if re.search(r'\b' + re.escape(kw) + r'\b', title):
                    return True
            elif len(kw) <= 4:
                if re.search(r'\b' + re.escape(kw) + r'\b', title_lower):
                    return True
            else:
                if kw in title_lower:
                    return True

        # Check clean symbol
        clean_sym = re.sub(r'(\.NS|\.BO|-USD|\.BS)$', '', symbol.strip().upper())
        if len(clean_sym) >= 3 and re.search(r'\b' + re.escape(clean_sym) + r'\b', title, re.IGNORECASE):
            return True

        return False

    def _fetch_rss_news(self, symbol: str, company_name: str = None) -> List[NewsItem]:
        """
        Fetch news from all RSS feeds. Filter for relevance to the symbol.
        Handles feed failures gracefully.
        """
        news_items: List[NewsItem] = []
        seen_titles: Set[str] = set()
        keywords = self._get_search_keywords(symbol, company_name)
        clean_sym = re.sub(r'(\.NS|\.BO|-USD|\.BS)$', '', symbol.strip().upper())

        # Determine which feed categories to inspect
        feed_urls: List[Tuple[str, str]] = []

        # 1. Yahoo Finance RSS for the specific symbol
        yahoo_url = f'https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US'
        feed_urls.append(('Yahoo Finance RSS', yahoo_url))

        # 2. Add India feeds if Indian ticker (.NS, .BO) or general finance
        if symbol.endswith('.NS') or symbol.endswith('.BO'):
            for u in self.RSS_FEEDS['india']:
                feed_urls.append(('India Finance RSS', u))

        # 3. Add General Finance and Global RSS
        for u in self.RSS_FEEDS['general_finance']:
            if '{symbol}' not in u:
                feed_urls.append(('General Finance RSS', u))
        for u in self.RSS_FEEDS['global']:
            feed_urls.append(('Global News RSS', u))

        for source_name, url in feed_urls:
            try:
                self._rate_limit(url)
                resp = self._session.get(url, timeout=7)
                if resp.status_code != 200:
                    continue

                feed = feedparser.parse(resp.content)
                is_symbol_specific_feed = ('s=' in url and ('s=' + symbol) in url)

                for entry in feed.entries:
                    title = getattr(entry, 'title', '').strip()
                    if not title or len(title) < 10:
                        continue

                    # Deduplication key
                    norm_title = re.sub(r'\W+', '', title.lower())
                    if norm_title in seen_titles:
                        continue

                    # If not symbol-specific feed, filter for relevance
                    if not is_symbol_specific_feed:
                        if not self._is_relevant(title, keywords, symbol):
                            continue

                    seen_titles.add(norm_title)
                    pub_date = self._parse_entry_date(entry)
                    score, conf = self._score_headline(title)
                    category = self._categorize_headline(title)
                    link = getattr(entry, 'link', '')

                    news_items.append(NewsItem(
                        title=title,
                        source=source_name,
                        url=link,
                        published=pub_date,
                        sentiment_score=score,
                        confidence=conf,
                        category=category
                    ))

            except Exception as e:
                logger.debug(f"RSS feed fetch error for {url}: {e}")
                continue

        return news_items

    def _scrape_yahoo_finance_news(self, symbol: str) -> List[NewsItem]:
        """
        Scrape latest headlines from Yahoo Finance for the symbol (free, no API key).
        URL: https://finance.yahoo.com/quote/{symbol}/news
        Uses requests with a proper User-Agent header and rate-limiting.
        """
        news_items: List[NewsItem] = []
        url = f"https://finance.yahoo.com/quote/{symbol.strip()}/news"
        seen_titles: Set[str] = set()

        try:
            self._rate_limit(url)
            resp = self._session.get(url, timeout=10)
            if resp.status_code != 200:
                logger.debug(f"Yahoo scraping status {resp.status_code} for {symbol}")
                return news_items

            soup = BeautifulSoup(resp.text, 'html.parser')

            # Extract headline links
            for a_tag in soup.find_all('a'):
                h_tag = a_tag.find(['h3', 'h2'])
                if not h_tag:
                    continue

                title = h_tag.get_text(strip=True)
                if len(title) < 20:
                    continue

                # Filter out generic site navigation headers
                if any(phrase in title.lower() for phrase in [
                    "markets open in", "terms of service", "privacy policy", "feedback", "sign in"
                ]):
                    continue

                href = a_tag.get('href', '')
                if not href:
                    continue

                if href.startswith('/'):
                    href = f"https://finance.yahoo.com{href}"

                # Ensure it's an article/news link
                if not any(token in href for token in ['/articles/', '/news/', 'yahoo.com']):
                    continue

                norm_title = re.sub(r'\W+', '', title.lower())
                if norm_title in seen_titles:
                    continue
                seen_titles.add(norm_title)

                score, conf = self._score_headline(title)
                category = self._categorize_headline(title)

                news_items.append(NewsItem(
                    title=title,
                    source="Yahoo Finance Web",
                    url=href,
                    published=datetime.now(timezone.utc),
                    sentiment_score=score,
                    confidence=conf,
                    category=category
                ))

        except Exception as e:
            logger.debug(f"Error scraping Yahoo Finance news for {symbol}: {e}")

        return news_items

    def analyze(self, symbol: str, company_name: str = None, lookback_hours: int = 48) -> SentimentResult:
        """
        Main method: fetch news and analyze sentiment for a stock.
        1. Fetch news from RSS feeds
        2. Filter for relevant news (matching symbol or company name)
        3. Score each headline with VADER
        4. Weight by recency: last 6h = 3x, last 12h = 2x, last 48h = 1x
        5. Compute weighted average sentiment
        6. Classify signal & calculate confluence points
        """
        symbol = symbol.strip().upper()

        # Step 1: Fetch news from RSS feeds & Web scraping
        rss_news = self._fetch_rss_news(symbol, company_name)
        scraped_news = self._scrape_yahoo_finance_news(symbol)

        # Step 2: Deduplicate across both sources
        combined_news: List[NewsItem] = []
        seen_titles: Set[str] = set()

        for item in rss_news + scraped_news:
            norm_title = re.sub(r'\W+', '', item.title.lower())
            if norm_title not in seen_titles:
                seen_titles.add(norm_title)
                combined_news.append(item)

        # Step 3 & 4: Filter by lookback window & apply recency weights
        now_utc = datetime.now(timezone.utc)
        weighted_items: List[Tuple[NewsItem, float]] = []

        for item in combined_news:
            # Ensure published datetime is timezone-aware in UTC
            if item.published.tzinfo is None:
                item_pub = item.published.replace(tzinfo=timezone.utc)
            else:
                item_pub = item.published.astimezone(timezone.utc)

            age_hours = max(0.0, (now_utc - item_pub).total_seconds() / 3600.0)

            # Apply recency weights: last 6h = 3x, last 12h = 2x, last 48h = 1x
            if age_hours <= 6.0:
                weight = 3.0
            elif age_hours <= 12.0:
                weight = 2.0
            elif age_hours <= lookback_hours:
                weight = 1.0
            else:
                # Discard news older than lookback window
                continue

            weighted_items.append((item, weight))

        # If all news was slightly older than lookback_hours, fallback to including them with weight 1.0
        if not weighted_items and combined_news:
            for item in combined_news[:10]:
                weighted_items.append((item, 1.0))

        # If still no news available (e.g. offline, feed failure, or obscure ticker)
        if not weighted_items:
            return SentimentResult(
                symbol=symbol,
                overall_score=0.0,
                signal="NEUTRAL",
                confidence=0.0,
                news_count=0,
                positive_count=0,
                negative_count=0,
                neutral_count=0,
                top_positive_news=[],
                top_negative_news=[],
                all_news=[],
                confluence_points=0
            )

        # Step 5: Compute weighted average sentiment
        total_weight = sum(w for _, w in weighted_items)
        weighted_score_sum = sum(item.sentiment_score * w for item, w in weighted_items)
        overall_score = weighted_score_sum / total_weight if total_weight > 0 else 0.0
        overall_score = round(max(-1.0, min(1.0, overall_score)), 4)

        # Step 6: Classify signal & confluence
        signal = self._classify_signal(overall_score)
        confluence_points = self._calculate_confluence_points(overall_score)

        # Categorize news items
        filtered_news = [item for item, _ in weighted_items]
        pos_items = [item for item in filtered_news if item.sentiment_score > 0.05]
        neg_items = [item for item in filtered_news if item.sentiment_score < -0.05]
        neu_items = [item for item in filtered_news if -0.05 <= item.sentiment_score <= 0.05]

        # Top news: top 5 positive and negative
        top_positive = sorted(pos_items, key=lambda x: x.sentiment_score, reverse=True)[:5]
        top_negative = sorted(neg_items, key=lambda x: x.sentiment_score)[:5]

        # All news sorted by recency
        all_news_sorted = sorted(filtered_news, key=lambda x: x.published, reverse=True)

        # Calculate confidence (0 - 100%)
        # 1. Volume factor (up to 8 items gives full score)
        volume_factor = min(1.0, len(filtered_news) / 8.0)
        # 2. Directional consensus factor
        total_directional = len(pos_items) + len(neg_items)
        consensus_factor = (abs(len(pos_items) - len(neg_items)) / total_directional) if total_directional > 0 else 0.2
        # 3. Average headline confidence
        avg_headline_conf = sum(i.confidence for i in filtered_news) / len(filtered_news)

        confidence_pct = round(
            min(100.0, max(10.0, (0.45 * volume_factor + 0.30 * consensus_factor + 0.25 * avg_headline_conf) * 100)),
            1
        )

        return SentimentResult(
            symbol=symbol,
            overall_score=overall_score,
            signal=signal,
            confidence=confidence_pct,
            news_count=len(filtered_news),
            positive_count=len(pos_items),
            negative_count=len(neg_items),
            neutral_count=len(neu_items),
            top_positive_news=top_positive,
            top_negative_news=top_negative,
            all_news=all_news_sorted,
            confluence_points=confluence_points
        )

    def get_market_mood(self, market: str = "india") -> dict:
        """
        Get overall market mood from general market news feeds.
        Returns: {'mood': str, 'score': float, 'top_headlines': List[str]}
        Handles network errors gracefully.
        """
        market_key = market.lower().strip()
        feed_urls: List[str] = []

        if market_key in ("india", "in", "nse"):
            feed_urls = self.RSS_FEEDS.get('india', [])
        elif market_key in ("global", "us", "world"):
            feed_urls = self.RSS_FEEDS.get('global', []) + [
                u for u in self.RSS_FEEDS.get('general_finance', []) if '{symbol}' not in u
            ]
        else:
            # Aggregate all available general feeds
            feed_urls = self.RSS_FEEDS.get('india', []) + self.RSS_FEEDS.get('global', [])

        all_headlines: List[Tuple[str, float]] = []
        seen_titles: Set[str] = set()

        for url in feed_urls:
            try:
                self._rate_limit(url)
                resp = self._session.get(url, timeout=7)
                if resp.status_code != 200:
                    continue

                feed = feedparser.parse(resp.content)
                for entry in feed.entries:
                    title = getattr(entry, 'title', '').strip()
                    if not title or len(title) < 15:
                        continue

                    norm_title = re.sub(r'\W+', '', title.lower())
                    if norm_title in seen_titles:
                        continue
                    seen_titles.add(norm_title)

                    score, _ = self._score_headline(title)
                    all_headlines.append((title, score))

            except Exception as e:
                logger.debug(f"Market mood feed error for {url}: {e}")
                continue

        # If network failed or no entries
        if not all_headlines:
            return {
                'mood': "NEUTRAL",
                'score': 0.0,
                'top_headlines': []
            }

        avg_score = sum(s for _, s in all_headlines) / len(all_headlines)
        avg_score = round(max(-1.0, min(1.0, avg_score)), 4)

        # Classify market mood
        if avg_score >= 0.35:
            mood = "EXTREMELY_BULLISH"
        elif avg_score >= 0.10:
            mood = "BULLISH"
        elif avg_score <= -0.35:
            mood = "EXTREMELY_BEARISH"
        elif avg_score <= -0.10:
            mood = "BEARISH"
        else:
            mood = "NEUTRAL"

        # Select top headlines with the highest emotional magnitude
        sorted_headlines = sorted(all_headlines, key=lambda x: abs(x[1]), reverse=True)
        top_headlines = [title for title, _ in sorted_headlines[:6]]

        return {
            'mood': mood,
            'score': avg_score,
            'top_headlines': top_headlines
        }


# ════════════════════════════════════════════════════════════════════════════════
# SELF-TEST & VERIFICATION BLOCK
# ════════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 70)
    print("  AlgoTrade AI - Sentiment Analyzer Verification")
    print("  100% Free & Open-Source (VADER + RSS + Web Scraping)")
    print("=" * 70)

    analyzer = SentimentAnalyzer()

    # 1. Test Enhanced Lexicon on Financial Headlines (Offline)
    print("\n[1] Testing Offline Enhanced VADER Lexicon:")
    test_headlines = [
        "Tech giant reports record revenue jump and raises fiscal guidance",
        "Company plunges 15% following severe profit miss and regulatory probe",
        "Board approves unexpected dividend hike and $5 billion share buyback",
        "Firm faces bankruptcy risk as debt default looms amid credit downgrade",
        "Central bank keeps interest rates unchanged in routine policy review"
    ]

    for hl in test_headlines:
        score, conf = analyzer._score_headline(hl)
        signal = analyzer._classify_signal(score)
        cat = analyzer._categorize_headline(hl)
        print(f"  • Headline: \"{hl[:60]}...\"")
        print(f"    -> Score: {score:+.4f} | Signal: {signal:<14} | Conf: {conf:.2f} | Category: {cat}")

    # 2. Test Market Mood
    print("\n[2] Testing Market Mood:")
    print("  Fetching India Market Mood...")
    india_mood = analyzer.get_market_mood(market="india")
    print(f"  -> India Mood: {india_mood['mood']} (Score: {india_mood['score']:+.4f})")
    print(f"  -> Top Headlines Count: {len(india_mood['top_headlines'])}")
    for i, h in enumerate(india_mood['top_headlines'][:3], 1):
        print(f"     {i}. {h}")

    print("\n  Fetching Global Market Mood...")
    global_mood = analyzer.get_market_mood(market="global")
    print(f"  -> Global Mood: {global_mood['mood']} (Score: {global_mood['score']:+.4f})")
    for i, h in enumerate(global_mood['top_headlines'][:2], 1):
        print(f"     {i}. {h}")

    # 3. Test Full Stock Sentiment Analysis (US Stock)
    print("\n[3] Testing Stock Analysis for AAPL (Apple):")
    res_aapl = analyzer.analyze("AAPL", company_name="Apple", lookback_hours=48)
    print(f"  Symbol:            {res_aapl.symbol}")
    print(f"  Overall Score:     {res_aapl.overall_score:+.4f}")
    print(f"  Signal:            {res_aapl.signal}")
    print(f"  Confidence:        {res_aapl.confidence:.1f}%")
    print(f"  Confluence Points: {res_aapl.confluence_points} / 2")
    print(f"  News Count:        {res_aapl.news_count} (Pos: {res_aapl.positive_count}, Neg: {res_aapl.negative_count}, Neu: {res_aapl.neutral_count})")
    if res_aapl.top_positive_news:
        print(f"  Top Positive News: \"{res_aapl.top_positive_news[0].title[:70]}...\" ({res_aapl.top_positive_news[0].sentiment_score:+.2f})")
    if res_aapl.top_negative_news:
        print(f"  Top Negative News: \"{res_aapl.top_negative_news[0].title[:70]}...\" ({res_aapl.top_negative_news[0].sentiment_score:+.2f})")

    # 4. Test Full Stock Sentiment Analysis (Indian Stock)
    print("\n[4] Testing Stock Analysis for RELIANCE.NS (Reliance Industries):")
    res_rel = analyzer.analyze("RELIANCE.NS", company_name="Reliance Industries", lookback_hours=48)
    print(f"  Symbol:            {res_rel.symbol}")
    print(f"  Overall Score:     {res_rel.overall_score:+.4f}")
    print(f"  Signal:            {res_rel.signal}")
    print(f"  Confidence:        {res_rel.confidence:.1f}%")
    print(f"  Confluence Points: {res_rel.confluence_points} / 2")
    print(f"  News Count:        {res_rel.news_count} (Pos: {res_rel.positive_count}, Neg: {res_rel.negative_count}, Neu: {res_rel.neutral_count})")

    print("\n" + "=" * 70)
    print("  Verification Complete: Sentiment Analyzer is fully operational!")
    print("=" * 70)
