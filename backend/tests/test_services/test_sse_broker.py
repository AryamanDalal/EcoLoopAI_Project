import asyncio
from uuid import uuid4

import pytest

from app.services.sse_broker import SSEBroker


class TestSSEBroker:
    @pytest.mark.asyncio
    async def test_publish_delivers_event_to_active_subscriber(self):
        broker = SSEBroker()
        user_id = uuid4()
        subscription = broker.subscribe(user_id)

        next_event = asyncio.create_task(subscription.__anext__())
        await asyncio.sleep(0)

        assert broker.active_connections == 1

        event = {
            "type": "training_update",
            "job_id": str(uuid4()),
            "status": "processing",
            "model_name": "humpback-flux",
        }
        await broker.publish(user_id, event)

        assert await asyncio.wait_for(next_event, timeout=1) == event

        await subscription.aclose()
        await asyncio.sleep(0)

        assert broker.active_connections == 0
