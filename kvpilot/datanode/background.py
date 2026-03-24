import asyncio
from kvpilot.datanode.store import Store


class BackgroundTasks:
    def __init__(self, store: Store):
        self.store = store
        self.running = False
        self.tasks = []

    async def start(self):
        self.running = True
        self.tasks = [
            asyncio.create_task(self._ttl_sweeper()),
            asyncio.create_task(self._manifest_flusher()),
            asyncio.create_task(self._heat_cleanup()),
        ]

    async def stop(self):
        self.running = False
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    async def _ttl_sweeper(self):
        while self.running:
            try:
                await asyncio.sleep(5)
                self.store.sweep_expired()
            except asyncio.CancelledError:
                break
            except Exception:
                pass

    async def _manifest_flusher(self):
        while self.running:
            try:
                await asyncio.sleep(10)
                self.store.manifest.save()
            except asyncio.CancelledError:
                break
            except Exception:
                pass

    async def _heat_cleanup(self):
        while self.running:
            try:
                await asyncio.sleep(60)
                self.store.heat_tracker.cleanup_old()
            except asyncio.CancelledError:
                break
            except Exception:
                pass
