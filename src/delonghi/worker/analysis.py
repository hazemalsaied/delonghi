"""`worker-analysis`: the Cloud Run Job running sequence A (ARCH-41, SEQ-01).

Triggered by `ingestion.requested` (ARCH-40). One task per document in a batch
(ARCH-42): `DELONGHI_BATCH_ID` is expanded and each task takes its own share.
"""

from __future__ import annotations

import logging
import sys

from delonghi.worker.context import job_ids, run_each, task_share, worker_context

_LOGGER = logging.getLogger("delonghi.worker.analysis")


def main() -> int:
    with worker_context() as ctx:
        share = task_share(job_ids(ctx))
        if not share:
            _LOGGER.warning("no job to analyse (DELONGHI_JOB_IDS/DELONGHI_BATCH_ID empty)")
            return 0
        failures = run_each(share, "analysis", ctx.runner.run_analysis)
    return 1 if failures else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main())
