from django.conf import settings
from django.core.management.base import BaseCommand

from matches.simulator import run_simulator_loop


class Command(BaseCommand):
    help = "Runs the continuous demo ball simulator loop emitting deliveries via Channels."

    def add_arguments(self, parser):
        parser.add_argument("--match-id", default=settings.SIMULATOR_MATCH_ID)
        parser.add_argument("--interval", type=float, default=settings.SIMULATOR_INTERVAL_SECONDS)
        parser.add_argument("--loop-delay", type=float, default=settings.SIMULATOR_LOOP_DELAY_SECONDS)

    def handle(self, *args, **options):
        run_simulator_loop(
            match_id=options["match_id"],
            interval_seconds=options["interval"],
            loop_delay_seconds=options["loop_delay"],
        )
