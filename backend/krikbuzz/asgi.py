import os
import threading

from django.conf import settings
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "krikbuzz.settings")
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from matches.routing import websocket_urlpatterns  # noqa: E402

_SIMULATOR_STARTED = False
_SIMULATOR_LOCK = threading.Lock()


def _maybe_start_inprocess_simulator() -> None:
    global _SIMULATOR_STARTED
    if not getattr(settings, "RUN_SIMULATOR", False):
        return
    if os.getenv("RUN_SIMULATOR_PROCESS", "false").lower() in ("1", "true", "yes"):
        return
    with _SIMULATOR_LOCK:
        if _SIMULATOR_STARTED:
            return
        _SIMULATOR_STARTED = True
        from matches.simulator import run_simulator_loop

        thread = threading.Thread(
            target=run_simulator_loop,
            kwargs={
                "match_id": settings.SIMULATOR_MATCH_ID,
                "interval_seconds": settings.SIMULATOR_INTERVAL_SECONDS,
                "loop_delay_seconds": settings.SIMULATOR_LOOP_DELAY_SECONDS,
            },
            daemon=True,
            name="krikbuzz-demo-simulator",
        )
        thread.start()


_maybe_start_inprocess_simulator()

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": URLRouter(websocket_urlpatterns),
    }
)
