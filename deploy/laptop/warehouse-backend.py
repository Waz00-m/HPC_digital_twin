import asyncio
import os
from pathlib import Path
import sys

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
if __name__ == '__main__':
    port = int(os.environ.get('SMARTBIN_BACKEND_PORT', '4334'))
    config = uvicorn.Config('backend.app:app', host='127.0.0.1', port=port, loop='none', access_log=False)
    asyncio.run(uvicorn.Server(config).serve(), loop_factory=asyncio.SelectorEventLoop)
