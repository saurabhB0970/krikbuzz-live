import hashlib
import secrets

from django.contrib.auth.models import User
from django.db import models


class UserProfile(models.Model):
    ROLE_FAN = "fan"
    ROLE_ADMIN = "admin"
    ROLE_CHOICES = [
        (ROLE_FAN, "Fan"),
        (ROLE_ADMIN, "Admin"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_FAN)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.name} ({self.role})"


class AuthToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="auth_tokens")
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def issue_for(cls, user: User) -> str:
        raw_token = secrets.token_urlsafe(40)
        cls.objects.create(user=user, token_hash=cls.hash_token(raw_token))
        return raw_token

    @classmethod
    def resolve_user(cls, raw_token: str) -> User | None:
        if not raw_token:
            return None
        token = (
            cls.objects.select_related("user", "user__profile")
            .filter(token_hash=cls.hash_token(raw_token))
            .first()
        )
        return token.user if token else None


class Match(models.Model):
    STATUS_LIVE = "live"
    STATUS_INNINGS_BREAK = "innings_break"
    STATUS_COMPLETED = "completed"
    STATUS_CHOICES = [
        (STATUS_LIVE, "Live"),
        (STATUS_INNINGS_BREAK, "Innings Break"),
        (STATUS_COMPLETED, "Completed"),
    ]

    id = models.SlugField(primary_key=True, max_length=64)
    title = models.CharField(max_length=160)
    format_label = models.CharField(max_length=40, default="T5 Exhibition")
    venue = models.CharField(max_length=160, default="M. Chinnaswamy Stadium, Bengaluru")
    team_a = models.CharField(max_length=80)
    team_a_short = models.CharField(max_length=8)
    team_b = models.CharField(max_length=80)
    team_b_short = models.CharField(max_length=8)
    total_overs = models.PositiveSmallIntegerField(default=5)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_LIVE)
    current_innings = models.PositiveSmallIntegerField(default=1)
    batting_team = models.CharField(max_length=80)
    bowling_team = models.CharField(max_length=80)
    target = models.PositiveIntegerField(null=True, blank=True)
    last_seq = models.PositiveIntegerField(default=0)
    loop_count = models.PositiveIntegerField(default=0)
    auto_simulate = models.BooleanField(default=True)
    result_text = models.CharField(max_length=200, blank=True, default="")
    striker = models.ForeignKey(
        "Player",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    non_striker = models.ForeignKey(
        "Player",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    current_bowler = models.ForeignKey(
        "Player",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.id}: {self.team_a_short} vs {self.team_b_short}"


class Player(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="players")
    team = models.CharField(max_length=80)
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=40, default="batter")
    order_index = models.PositiveSmallIntegerField(default=0)
    is_bowler = models.BooleanField(default=False)

    class Meta:
        ordering = ["team", "order_index"]
        constraints = [
            models.UniqueConstraint(fields=["match", "team", "name"], name="uniq_match_team_player"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.team})"


class Ball(models.Model):
    EXTRA_NONE = ""
    EXTRA_WIDE = "wide"
    EXTRA_NOBALL = "noball"
    EXTRA_CHOICES = [
        (EXTRA_NONE, "None"),
        (EXTRA_WIDE, "Wide"),
        (EXTRA_NOBALL, "No-Ball"),
    ]

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="balls")
    seq = models.PositiveIntegerField(db_index=True)
    innings = models.PositiveSmallIntegerField(default=1)
    over_number = models.PositiveSmallIntegerField(help_text="1-indexed over number")
    legal_ball_in_over = models.PositiveSmallIntegerField(
        default=0,
        help_text="Count of legal balls completed in this over after this delivery (0-6)",
    )
    over_display = models.CharField(max_length=10, default="0.1")
    is_legal = models.BooleanField(default=True)
    extra_type = models.CharField(max_length=16, choices=EXTRA_CHOICES, blank=True, default="")
    bat_runs = models.PositiveSmallIntegerField(default=0)
    extra_runs = models.PositiveSmallIntegerField(default=0)
    total_runs = models.PositiveSmallIntegerField(default=0)
    is_wicket = models.BooleanField(default=False)
    wicket_type = models.CharField(max_length=32, blank=True, default="")
    dismissed_batter = models.ForeignKey(
        Player,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dismissals",
    )
    striker = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="balls_faced")
    non_striker = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="balls_non_striker")
    bowler = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="balls_bowled")
    display_outcome = models.CharField(max_length=12, default="0")
    commentary = models.TextField(blank=True, default="")
    commentary_source = models.CharField(max_length=16, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["seq"]
        constraints = [
            models.UniqueConstraint(fields=["match", "seq"], name="uniq_match_seq"),
        ]
        indexes = [
            models.Index(fields=["match", "innings", "over_number"]),
        ]

    def __str__(self) -> str:
        return f"[{self.match_id}] #{self.seq} {self.over_display} ({self.display_outcome})"


class Prediction(models.Model):
    BUCKET_LOW = "0-5"
    BUCKET_MID = "6-10"
    BUCKET_HIGH = "11+"
    BUCKET_CHOICES = [
        (BUCKET_LOW, "0-5"),
        (BUCKET_MID, "6-10"),
        (BUCKET_HIGH, "11+"),
    ]

    OUTCOME_PENDING = "pending"
    OUTCOME_EXACT = "exact"
    OUTCOME_NEAR = "near"
    OUTCOME_MISS = "miss"

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="predictions")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="predictions")
    innings = models.PositiveSmallIntegerField()
    over = models.PositiveSmallIntegerField(help_text="1-indexed target over")
    bucket = models.CharField(max_length=8, choices=BUCKET_CHOICES)
    actual_runs = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_bucket = models.CharField(max_length=8, blank=True, default="")
    points = models.PositiveSmallIntegerField(null=True, blank=True)
    outcome = models.CharField(max_length=16, default=OUTCOME_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["match", "user", "innings", "over"],
                name="uniq_fan_over_prediction",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} {self.match_id} I{self.innings} O{self.over}: {self.bucket}"


class ChatMessage(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="chat_messages")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="chat_messages")
    text = models.TextField(max_length=400)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"[{self.match_id}] {self.user.email}: {self.text[:30]}"


class InningsSummary(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="innings_summaries")
    innings = models.PositiveSmallIntegerField()
    loop_number = models.PositiveIntegerField(default=0)
    batting_team = models.CharField(max_length=80)
    runs = models.PositiveIntegerField(default=0)
    wickets = models.PositiveSmallIntegerField(default=0)
    overs_display = models.CharField(max_length=10, default="0.0")
    summary_text = models.TextField()
    highlights = models.JSONField(default=list)
    source = models.CharField(max_length=16, default="fallback")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
