"""
Scheduler for automated data collection and analysis.
"""

import os
import threading
from datetime import datetime
import yaml
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# Lock to prevent overlapping runs
_collection_lock = threading.Lock()
_analysis_lock = threading.Lock()


def collection_job():
    """Job to collect data from Twitter/X."""
    if not _collection_lock.acquire(blocking=False):
        print("Collection job already running, skipping...")
        return
    
    try:
        from collectors.twitter_collector import run_collection
        run_collection()
    finally:
        _collection_lock.release()


def analysis_job():
    """Job to run sentiment analysis."""
    if not _analysis_lock.acquire(blocking=False):
        print("Analysis job already running, skipping...")
        return
    
    try:
        from processors.sentiment_analyzer import run_analysis
        run_analysis()
    finally:
        _analysis_lock.release()


def job_listener(event):
    """Listen for job events."""
    if event.exception:
        print(f"Job {event.job_id} failed: {event.exception}")
    else:
        print(f"Job {event.job_id} completed successfully")


class JobScheduler:
    """
    Manages scheduled jobs for data collection and analysis.
    """
    
    def __init__(self, config_path: str = None):
        """Initialize the scheduler with configuration."""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "config", "settings.yaml"
            )
        
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        
        scheduler_config = self.config.get("scheduler", {})
        self.collection_interval = scheduler_config.get("collection_interval_minutes", 10)
        self.analysis_interval = scheduler_config.get("analysis_interval_minutes", 15)
        
        self.scheduler = BackgroundScheduler()
        self.scheduler.add_listener(job_listener, EVENT_JOB_ERROR | EVENT_JOB_EXECUTED)
        
        self._setup_jobs()
    
    def _setup_jobs(self):
        """Set up scheduled jobs."""
        # Twitter collection job
        self.scheduler.add_job(
            collection_job,
            trigger=IntervalTrigger(minutes=self.collection_interval),
            id="twitter_collection",
            name="Twitter/X Data Collection",
            replace_existing=True
        )
        
        # Sentiment analysis job
        self.scheduler.add_job(
            analysis_job,
            trigger=IntervalTrigger(minutes=self.analysis_interval),
            id="sentiment_analysis",
            name="Sentiment Analysis",
            replace_existing=True
        )
    
    def start(self):
        """Start the scheduler."""
        print(f"\n{'='*50}")
        print("Starting scheduler...")
        print(f"Collection interval: every {self.collection_interval} minutes")
        print(f"Analysis interval: every {self.analysis_interval} minutes")
        print(f"{'='*50}\n")
        
        self.scheduler.start()
    
    def stop(self):
        """Stop the scheduler."""
        print("Stopping scheduler...")
        self.scheduler.shutdown()
    
    def run_now(self, job_type: str = "all"):
        """Run jobs immediately."""
        if job_type in ["all", "collect"]:
            print("Running collection job now...")
            collection_job()
        
        if job_type in ["all", "analyze"]:
            print("Running analysis job now...")
            analysis_job()
    
    def get_status(self) -> dict:
        """Get scheduler status."""
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run": str(job.next_run_time) if job.next_run_time else None
            })
        
        return {
            "running": self.scheduler.running,
            "jobs": jobs
        }


def create_scheduler() -> JobScheduler:
    """Create and return a scheduler instance."""
    return JobScheduler()


if __name__ == "__main__":
    scheduler = create_scheduler()
    scheduler.start()
    
    # Keep running
    try:
        import time
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        scheduler.stop()
