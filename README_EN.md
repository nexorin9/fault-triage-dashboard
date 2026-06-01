# Interface Fault On-Call Dashboard

Automatically classifies HIS/Medical Insurance/LIS/PACS interface logs into categories: "Local HIS Fault / Network Issue / Partner System Issue / Unknown - Pending Investigation", sorts by impact scope, and outputs structured tickets to the on-call dashboard, with weak LLM-assisted alert phrasing generation.

## Core Modules

- **Log Parsing Layer**: Supports JSON, plain text, HL7 v2.x, HTTP request/response and other formats
- **Rule Engine + Weak LLM Classification Layer**: Rule-based classification engine, calls LLM to assist decision-making when confidence is below threshold
- **Impact Assessment Engine**: Calculates affected operation count / patient count / timeout rate / severity
- **CLI Dashboard Rendering**: Real-time refreshed command-line dashboard using Rich library
- **FastAPI Web Interface**: Optional Web API supporting log ingestion, querying, and statistics

## Tech Stack

- Python 3.11+
- Rich (CLI Dashboard)
- FastAPI (Web API)
- Pydantic (Data Models)
- Supports OpenAI/Anthropic LLM API (optional)

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Generate local simulated data
python data/simulator.py --count 100 -o data/sample_logs/

# Ingest logs
python -m fault_triage_dashboard intake data/sample_logs/

# View dashboard
python -m fault_triage_dashboard status

# Generate report
python -m fault_triage_dashboard report -o report.md
```

## Directory Structure

```
fault-triage-dashboard/
├── src/
│   ├── parsers/          # Log parsers
│   ├── engine/           # Classification engine & impact assessment
│   ├── cli/              # CLI dashboard
│   └── api/              # FastAPI Web interface
├── data/
│   ├── sample_logs/       # Sample logs
│   └── web/              # Web dashboard frontend
├── tests/                # Unit tests
└── config.yaml           # Configuration file
```

## Configuration

Edit `config.yaml` to configure rule library path, LLM API key, threshold parameters, etc.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
