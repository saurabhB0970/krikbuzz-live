import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from matches.engine import ensure_demo_match
from matches.models import Ball, UserProfile
from matches.simulator import simulate_step


class Command(BaseCommand):
    help = "Idempotently seeds Krikbuzz Live admin & fan accounts plus the always-live 'demo' match."

    def handle(self, *args, **options):
        admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@krikbuzz.live").strip().lower()
        admin_password = os.getenv("SEED_ADMIN_PASSWORD", "Admin@Krikbuzz2026!")
        admin_name = os.getenv("SEED_ADMIN_NAME", "Krikbuzz Admin")

        fan_email = os.getenv("SEED_FAN_EMAIL", "fan@krikbuzz.live").strip().lower()
        fan_password = os.getenv("SEED_FAN_PASSWORD", "Fan@Krikbuzz2026!")
        fan_name = os.getenv("SEED_FAN_NAME", "Arjun Fan")

        admin_user, created_a = User.objects.get_or_create(
            username=admin_email,
            defaults={"email": admin_email, "is_staff": True, "is_superuser": True},
        )
        if created_a or not admin_user.check_password(admin_password):
            admin_user.email = admin_email
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.set_password(admin_password)
            admin_user.save()
        UserProfile.objects.update_or_create(
            user=admin_user,
            defaults={"name": admin_name, "role": UserProfile.ROLE_ADMIN},
        )

        fan_user, created_f = User.objects.get_or_create(
            username=fan_email,
            defaults={"email": fan_email},
        )
        if created_f or not fan_user.check_password(fan_password):
            fan_user.email = fan_email
            fan_user.set_password(fan_password)
            fan_user.save()
        UserProfile.objects.update_or_create(
            user=fan_user,
            defaults={"name": fan_name, "role": UserProfile.ROLE_FAN},
        )

        match = ensure_demo_match()

        # Seed a lively opening few balls so fresh deploys immediately show a scoreboard
        if not Ball.objects.filter(match=match).exists():
            opening_script = ["4", "1", "0", "6"]
            for outcome in opening_script:
                simulate_step(match_id=match.id, outcome=outcome, sync_ai=True)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Krikbuzz Live successfully! "
                f"Admin: {admin_email} | Fan: {fan_email} | Match: {match.id} (last_seq={match.last_seq})"
            )
        )
