"""Run the v1.1 database reset with a local Windows session."""
import asyncio
from types import SimpleNamespace

from local_session import LocalSession, metadata
from v11_common import start_variant_task


if __name__ == '__main__':
    asyncio.run(start_variant_task(SimpleNamespace(metadata=metadata()), LocalSession()))
