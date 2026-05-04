"""
Social Listening Agent - Main Entry Point (Twitter/X Edition)

Usage:
    python main.py                  # Start scheduler (continuous mode)
    python main.py collect          # Run collection once
    python main.py analyze          # Run analysis once
    python main.py advisor          # Get AI advisory analysis
    python main.py api              # Start API server
    python main.py dashboard        # Start dashboard
    python main.py init             # Initialize database
    python main.py install-browser  # Install Playwright browser
"""

import os
import sys
import argparse

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)


def init_database():
    """Initialize the database."""
    from storage.db import init_db
    init_db()
    print("Database initialized successfully!")


def install_browser():
    """Install Playwright Chromium browser."""
    import subprocess
    print("Installing Playwright Chromium browser...")
    result = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"])
    if result.returncode == 0:
        print("Browser installed successfully!")
    else:
        print("Failed to install browser. Try running: playwright install chromium")


def run_collection():
    """Run Twitter/X data collection."""
    from storage.db import init_db
    from collectors.twitter_collector import run_collection as collect
    
    init_db()
    print("Starting Twitter/X collection...")
    result = collect()
    print(f"\nCollection complete!")
    print(f"  Tweets: {result['tweets_collected']}")
    if result['errors']:
        print(f"  Errors: {len(result['errors'])}")


def run_analysis():
    """Run sentiment analysis."""
    from storage.db import init_db
    from processors.sentiment_analyzer import run_analysis as analyze
    
    init_db()
    print("Starting sentiment analysis...")
    result = analyze()
    print(f"\nAnalysis complete!")
    print(f"  Total analyzed: {result['total']}")
    print(f"  Positive: {result['positive']}")
    print(f"  Negative: {result['negative']}")
    print(f"  Neutral: {result['neutral']}")
    print(f"  Errors: {result['errors']}")


def run_scheduler():
    """Run the scheduler in continuous mode."""
    from storage.db import init_db
    from scheduler.jobs import create_scheduler
    import time
    
    init_db()
    
    scheduler = create_scheduler()
    scheduler.start()
    
    # Run initial collection and analysis
    print("\nRunning initial collection...")
    scheduler.run_now("collect")
    
    print("\nRunning initial analysis...")
    scheduler.run_now("analyze")
    
    print("\n" + "="*50)
    print("Scheduler is running. Press Ctrl+C to stop.")
    print("="*50 + "\n")
    
    try:
        while True:
            status = scheduler.get_status()
            for job in status['jobs']:
                print(f"  {job['name']}: Next run at {job['next_run']}")
            time.sleep(60)
    except KeyboardInterrupt:
        print("\nStopping scheduler...")
        scheduler.stop()
        print("Scheduler stopped.")


def run_api():
    """Start the API server."""
    from storage.db import init_db
    from api.server import run_server
    
    init_db()
    print("Starting API server...")
    run_server()


def run_dashboard():
    """Start the Streamlit dashboard."""
    import subprocess
    
    dashboard_path = os.path.join(project_root, "dashboard", "app.py")
    
    print("Starting Streamlit dashboard...")
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        dashboard_path,
        "--server.port", "8501",
        "--server.headless", "true"
    ])


def run_advisor():
    """Run the Advisory Agent for comprehensive analysis."""
    from storage.db import init_db
    from processors.advisor import AdvisoryAgent
    
    init_db()
    
    print("\n" + "="*60)
    print("  🧠 ADVISORY AGENT - Multi-Role Analysis System")
    print("="*60)
    print("\nRoles: Analyst | Accountant | Lawyer | Strategic Advisor")
    print("\nYou can ask questions or type 'report' for full analysis.")
    print("Type 'exit' to quit.\n")
    
    agent = AdvisoryAgent()
    
    while True:
        try:
            user_input = input("\n🔍 Your question (or 'report'/'exit'): ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() == 'exit':
                print("\nAdvisory Agent signing off. 👋")
                break
            
            if user_input.lower() == 'report':
                print("\nGenerating comprehensive advisory report...\n")
                result = agent.analyze_topic("social sentiment overview", days=7)
                print("\n" + "="*60)
                print(result['advisory_report'])
                print("="*60)
            else:
                print("\nConsulting advisory roles...\n")
                response = agent.quick_advice(user_input)
                print("\n" + "-"*60)
                print(response)
                print("-"*60)
                
        except KeyboardInterrupt:
            print("\n\nAdvisory Agent signing off. 👋")
            break


def run_full():
    """Run scheduler and API in parallel."""
    import threading
    from storage.db import init_db
    from scheduler.jobs import create_scheduler
    from api.server import app
    import uvicorn
    
    init_db()
    
    # Start scheduler in background thread
    scheduler = create_scheduler()
    scheduler.start()
    
    # Run initial tasks
    scheduler.run_now("collect")
    scheduler.run_now("analyze")
    
    print("\n" + "="*50)
    print("Social Listening Agent is running!")
    print("  API: http://127.0.0.1:8000")
    print("  Dashboard: Run 'python main.py dashboard' in another terminal")
    print("="*50 + "\n")
    
    # Start API server (this blocks)
    try:
        uvicorn.run(app, host="127.0.0.1", port=8000)
    finally:
        scheduler.stop()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Social Listening Agent - Twitter/X sentiment analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  (no args)        Start scheduler (continuous mode)
  collect          Run Twitter/X collection once
  analyze          Run sentiment analysis once
  advisor          Interactive advisory agent (ask questions!)
  api              Start API server only
  dashboard        Start Streamlit dashboard
  full             Run scheduler + API together
  init             Initialize database only
  install-browser  Install Playwright browser
        """
    )
    
    parser.add_argument(
        "command",
        nargs="?",
        default="scheduler",
        choices=["collect", "analyze", "advisor", "api", "dashboard", "full", "scheduler", "init", "install-browser", "login"],
        help="Command to run"
    )
    
    args = parser.parse_args()
    
    print("\n" + "="*50)
    print("  Social Listening Agent v1.0 (Twitter/X)")
    print("="*50 + "\n")
    
    if args.command == "init":
        init_database()
    elif args.command == "install-browser":
        install_browser()
    elif args.command == "login":
        from collectors.twitter_collector import run_login
        run_login()
    elif args.command == "collect":
        run_collection()
    elif args.command == "analyze":
        run_analysis()
    elif args.command == "advisor":
        run_advisor()
    elif args.command == "api":
        run_api()
    elif args.command == "dashboard":
        run_dashboard()
    elif args.command == "full":
        run_full()
    else:  # scheduler (default)
        run_scheduler()


if __name__ == "__main__":
    main()
