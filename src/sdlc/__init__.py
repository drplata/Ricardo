"""
SDLC Agentic System

Autonomous software development lifecycle control plane for Strategy Investor.

Architecture:
- SDLCOrchestrator: Claude Opus 4.6, 1M-token context, no budget constraint
- 11 Specialist Agents: Claude Sonnet 4.6, capped at 110K input tokens (55% of 200K)
- SDLCBlackboard: SDLC-namespaced wrapper over src/core/blackboard.py
- Memory Store: PostgreSQL FTS + tag overlap + relevance decay
- Trigger Sources: GitHub webhooks, Sentry alerts, CLI, Celery beat

Entry points:
    from src.sdlc.orchestrator import SDLCOrchestrator
    from src.sdlc.triggers.cli_handler import run_cli_task
"""
