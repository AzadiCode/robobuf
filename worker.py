"""Worker مستقل: پردازش صف Updateها، ادامه اجراهای زمان‌بندی‌شده و Triggerهای زمان‌بندی."""
import asyncio
import logging

import config
import db
import jobs
import runtime

log = logging.getLogger("studio.worker")


async def process_due_once():
    processed = 0
    for job_id, kind, payload in jobs.dequeue(10):
        try:
            await runtime.process_job(kind, payload)
            jobs.finish(job_id, True)
        except Exception:
            log.exception("job %s (%s) failed", job_id, kind)
            jobs.finish(job_id, False)
        processed += 1
    processed += runtime.process_schedules()
    return processed


async def loop_forever(stop_event=None):
    while True:
        if stop_event is not None and stop_event.is_set():
            return
        count = 0
        try:
            count = await process_due_once()
        except Exception:
            log.exception("worker loop error")
        await asyncio.sleep(0.4 if count else 1.2)


def main():
    missing = config.missing_env()
    if missing:
        raise SystemExit("متغیرهای محیطی ضروری تنظیم نشده‌اند: " + ", ".join(missing))
    db.init()
    log.info("Worker started (redis=%s)", bool(config.REDIS_URL))
    try:
        asyncio.run(loop_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
