#!/usr/bin/env python3
"""
Run both Streamlit app and Webhook server.

Usage:
    python scripts/run_services.py

Or run individually:
    streamlit run app/streamlit_app.py
    python -m src.api.webhook_server
"""

import os
import signal
import subprocess
import sys
import time
from threading import Thread

# Colors for output
GREEN = "\033[92m"
BLUE = "\033[94m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"

processes = []


def run_streamlit():
    """Run the Streamlit app."""
    print(f"{GREEN}🚀 Starting Streamlit app on port 8501...{RESET}")
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py", "--server.port", "8501"],
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    processes.append(proc)

    # Stream output
    for line in iter(proc.stdout.readline, b""):
        print(f"{GREEN}[Streamlit]{RESET} {line.decode().strip()}")


def run_webhook_server():
    """Run the FastAPI webhook server."""
    print(f"{BLUE}🔗 Starting webhook server on port 8000...{RESET}")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "src.api.webhook_server:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
        ],
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    processes.append(proc)

    # Stream output
    for line in iter(proc.stdout.readline, b""):
        print(f"{BLUE}[Webhook]{RESET} {line.decode().strip()}")


def signal_handler(signum, frame):
    """Handle shutdown signal."""
    print(f"\n{YELLOW}Shutting down services...{RESET}")
    for proc in processes:
        proc.terminate()
    sys.exit(0)


def main():
    """Main entry point."""
    # Setup signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("=" * 60)
    print(f"{GREEN}🏦 Robo-Advisor Services{RESET}")
    print("=" * 60)
    print()
    print("Starting services:")
    print(f"  • Streamlit App:    {GREEN}http://localhost:8501{RESET}")
    print(f"  • Webhook Server:   {BLUE}http://localhost:8000{RESET}")
    print()
    print("Stripe Webhook Endpoint:")
    print(f"  {BLUE}http://localhost:8000/webhook/stripe{RESET}")
    print()
    print(f"{YELLOW}For local testing with Stripe CLI:{RESET}")
    print("  stripe listen --forward-to localhost:8000/webhook/stripe")
    print()
    print("=" * 60)
    print(f"{YELLOW}Press Ctrl+C to stop all services{RESET}")
    print("=" * 60)
    print()

    # Start services in threads
    streamlit_thread = Thread(target=run_streamlit, daemon=True)
    webhook_thread = Thread(target=run_webhook_server, daemon=True)

    streamlit_thread.start()
    time.sleep(1)  # Slight delay between starts
    webhook_thread.start()

    # Keep main thread alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        signal_handler(None, None)


if __name__ == "__main__":
    main()
