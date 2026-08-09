import asyncio
import gc
import tracemalloc
from unittest.mock import patch
from app.jobs import refresh_all_collectors
from app.database import create_db_and_tables

async def mock_fn(*args, **kwargs):
    return [{"platform": "mock", "platform_id": "1", "name": "mock", "source_url": "mock"}]

def mock_sync_fn(*args, **kwargs):
    return [{"platform": "mock", "platform_id": "1", "name": "mock", "source_url": "mock"}]

async def longevity_check(iterations=30):
    create_db_and_tables()
    
    tracemalloc.start()
    baseline = None
    
    with patch('app.collectors.n8n_templates.collect_n8n_templates', mock_fn), \
         patch('app.collectors.youtube.collect_youtube_videos', mock_sync_fn), \
         patch('app.collectors.discourse.collect_discourse_workflows', mock_fn), \
         patch('app.collectors.github_collector.collect_github_repos', mock_sync_fn), \
         patch('app.collectors.trends.collect_trends_enrichment', lambda: {}):
         
        for i in range(iterations):
            await refresh_all_collectors()
            gc.collect()
            current, peak = tracemalloc.get_traced_memory()
            if baseline is None:
                baseline = current
            print(f"Iteration {i}: current={current/1024:.1f}KB baseline_delta={((current-baseline)/1024):.1f}KB")
            
    tracemalloc.stop()

if __name__ == "__main__":
    asyncio.run(longevity_check())
