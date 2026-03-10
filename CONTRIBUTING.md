# Contributing to Strategy Investor

Thank you for your interest in contributing to Strategy Investor! This document provides guidelines and instructions for contributing.

## Development Setup

### Prerequisites

- Python 3.13+
- Node.js 22+
- PostgreSQL 16+
- Redis 7+

### Getting Started

```bash
# Clone the repository
git clone https://github.com/rgarcia1991/Robo-advisor.git
cd Robo-advisor

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # macOS/Linux

# Install backend dependencies
pip install -r requirements.txt
pip install pytest pytest-cov pytest-asyncio pytest-timeout httpx-ws hypothesis ruff

# Install frontend dependencies
cd frontend && npm ci && cd ..
```

### Environment Variables

Copy `.env.example` to `.env` and configure:

```bash
DATABASE_URL=postgresql://user:pass@localhost:5432/roboadvisor
REDIS_URL=redis://localhost:6379/0
JWT_SECRET_KEY=your-secret-key
ENVIRONMENT=development
```

## Development Workflow

### Branch Naming

- `feat/description` — New features
- `fix/description` — Bug fixes
- `docs/description` — Documentation changes
- `test/description` — Test additions or fixes
- `refactor/description` — Code refactoring
- `ci/description` — CI/CD changes

### Making Changes

1. Create a feature branch from `main`.
2. Make your changes with clear, atomic commits.
3. Follow the commit message conventions below.
4. Ensure all tests pass locally before pushing.
5. Open a pull request against `main`.

### Commit Messages

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <description>

feat(auth): add TOTP backup codes
fix(billing): prevent duplicate credit deductions
test(api): add portfolio route coverage tests
docs(api): update OpenAPI endpoint descriptions
ci: upgrade Python 3.11→3.13 in CI pipeline
```

## Code Standards

### Backend (Python)

- **Formatter**: `ruff format src/`
- **Linter**: `ruff check src/`
- **Type annotations**: Required on all public functions.
- **Docstrings**: Required on all public classes and functions.
- **Line length**: 100 characters.

### Frontend (TypeScript/React)

- **Linter**: `npm run lint`
- **Framework**: Next.js 15 with App Router.
- **Styling**: Tailwind CSS with design tokens.
- **State**: Zustand for global state.

### Testing

- **Run all tests**: `pytest tests/ --timeout=60`
- **Run with coverage**: `pytest tests/ --cov=src --cov-report=term-missing`
- **Frontend tests**: `cd frontend && npm test`
- **Target coverage**: ≥80% line, ≥70% branch.

## Pull Request Process

1. Ensure CI passes (lint, test, security scan, frontend build).
2. Update documentation if you changed public APIs.
3. Add tests for new functionality.
4. Request review from a maintainer.

## Reporting Issues

Use GitHub Issues with the appropriate label:

- `bug` — Something isn't working.
- `enhancement` — Feature request.
- `security` — Security vulnerability (use private disclosure).

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
