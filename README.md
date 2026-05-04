# Social Listening Agent (Twitter/X Edition)

A modular, local-first social listening agent that collects Twitter/X data using Playwright, performs LLM-based sentiment analysis, and displays insights via a real-time dashboard.

## 🚀 Features

- **Twitter/X Data Collection** - Playwright-based scraping (no API key needed!)
- **Keyword Monitoring** - Search queries and specific accounts
- **LLM Sentiment Analysis** - Uses local Ollama models for sentiment classification
- **REST API** - FastAPI-based API for data access
- **Interactive Dashboard** - Streamlit dashboard with charts and filters
- **Automated Scheduling** - APScheduler for continuous data collection

## 📋 Prerequisites

1. **Python 3.10+**

2. **Playwright Browser**
   ```bash
   # After installing requirements:
   python main.py install-browser
   # Or manually:
   playwright install chromium
   ```

3. **Ollama** (for local LLM)
   ```bash
   # Install Ollama from https://ollama.ai
   # Then pull a model:
   ollama pull qwen2.5:7b
   ```

## 🛠️ Installation

1. **Navigate to the project directory:**
   ```bash
   cd "socal media moniter"
   ```

2. **Create a virtual environment:**
   ```bash
   python -m venv venv
   
   # Windows:
   venv\Scripts\activate
   
   # Linux/Mac:
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Install Playwright browser:**
   ```bash
   python main.py install-browser
   ```

5. **Configure search queries and accounts:**

   Edit `config/settings.yaml`:
   ```yaml
   twitter:
     search_queries:
       - "blockchain"
       - "artificial intelligence"
       - "your topic here"
     
     accounts:
       - elonmusk
       - OpenAI
       - your_account_here
   ```

6. **Configure keywords:**

   Edit `config/keywords.yaml` with keywords to filter and track.

## 🚀 Usage

### Initialize Database
```bash
python main.py init
```

### Run Collection Once
```bash
python main.py collect
```

### Run Sentiment Analysis Once
```bash
python main.py analyze
```

### Start Scheduler (Continuous Mode)
```bash
python main.py
# or
python main.py scheduler
```

### Start API Server
```bash
python main.py api
# API available at http://127.0.0.1:8000
# Docs at http://127.0.0.1:8000/docs
```

### Start Dashboard
```bash
python main.py dashboard
# Dashboard available at http://localhost:8501
```

### Run Full System (Scheduler + API)
```bash
python main.py full
```

## 📊 API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /posts` | Get tweets with filters |
| `GET /sentiment/summary` | Sentiment distribution |
| `GET /trends` | Sentiment over time |
| `GET /keywords` | Keyword statistics |
| `GET /alerts` | Recent negative mentions |
| `GET /subreddits` | Source breakdown (queries/accounts) |
| `GET /summary` | AI-generated summary |

## 📁 Project Structure

```
social-listening-agent/
├── api/
│   └── server.py              # FastAPI endpoints
├── collectors/
│   └── twitter_collector.py   # Playwright-based Twitter/X scraper
├── config/
│   ├── keywords.yaml          # Keywords to monitor
│   └── settings.yaml          # Application settings
├── dashboard/
│   └── app.py                 # Streamlit dashboard
├── processors/
│   ├── keyword_filter.py      # Keyword matching
│   ├── sentiment_analyzer.py  # LLM sentiment analysis
│   └── summarizer.py          # Trend summarization
├── scheduler/
│   └── jobs.py                # APScheduler jobs
├── storage/
│   ├── db.py                  # Database connection
│   └── models.py              # SQLAlchemy models
├── utils/
│   └── text_cleaner.py        # Text normalization
├── main.py                    # CLI entry point
└── requirements.txt           # Python dependencies
```

## ⚙️ Configuration

### settings.yaml

```yaml
# Twitter/X Configuration
twitter:
  search_queries:
    - "blockchain"
    - "cryptocurrency"
  accounts:
    - elonmusk
    - OpenAI
  tweets_per_query: 25
  scroll_count: 3

# LLM (Ollama)
llm:
  endpoint: "http://localhost:11434/api/generate"
  model: "qwen2.5:7b"
  timeout: 120

# Browser (Playwright)
browser:
  headless: true
  slow_mo: 100
  timeout: 30000

# Scheduler
scheduler:
  collection_interval_minutes: 10
  analysis_interval_minutes: 15
```

## ⚠️ Important Notes

- **No API Key Needed** - Uses browser automation instead of Twitter API
- **Rate Limiting** - The scraper includes delays to avoid detection
- **Headless Mode** - Runs in background by default; set `headless: false` in config to see the browser
- **Login Not Required** - Only collects publicly visible tweets

## 🔒 Legal & Ethical

- Only collects **public** Twitter/X content
- Respects rate limits with built-in delays
- No user profiling or private data collection
- For research and monitoring purposes only
- Please respect Twitter's Terms of Service

## 📈 Future Enhancements

- [ ] Reddit integration
- [ ] LinkedIn integration
- [ ] Email/webhook alerts
- [ ] Topic clustering
- [ ] Trend prediction
- [ ] Multi-platform dashboard

## 📝 License

MIT License - Use responsibly.
