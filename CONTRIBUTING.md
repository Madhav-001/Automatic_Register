# Contributing to Event Check-In System

Thank you for your interest in contributing! Here's how to get started.

## Development Setup

```bash
git clone https://github.com/YOUR_USERNAME/event-checkin.git
cd event-checkin
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

## Running Tests

```bash
pytest
pytest -v -s   # verbose with stdout
```

All tests must pass before submitting a pull request.

## Code Style

- Python: follow PEP 8; use type hints where practical
- Keep functions small and focused
- No unnecessary dependencies
- Prefer standard library over third-party where practical
- SQLite queries must use parameterised statements (never string concatenation)

## Pull Requests

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Write tests for new functionality
4. Ensure all tests pass: `pytest`
5. Submit a pull request with a clear description

## Reporting Issues

- Use GitHub Issues
- Include your OS, Python version, and a minimal reproduction case
- For security issues, see [SECURITY.md](SECURITY.md)

## Project Principles

- Keep it simple and Raspberry Pi friendly
- Offline-first: check-in must never depend on internet
- No unnecessary runtime dependencies
- Fast: normal check-in lookups should remain < 10 ms
