import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

# Tunisian mobile/landline numbers: 8 digits, optional +216 / 00216 prefix.
phone_validator = RegexValidator(
    r'^(?:\+216|00216)?\d{8}$',
    'Entrez un numéro tunisien à 8 chiffres (ex. 22123456).',
)


def normalize_phone(raw: str) -> str:
    """Return the canonical form +216XXXXXXXX, or '' if the input is empty."""
    digits = ''.join(ch for ch in (raw or '') if ch.isdigit() or ch == '+')
    if digits.startswith('00216'):
        digits = digits[5:]
    elif digits.startswith('+216'):
        digits = digits[4:]
    return f'+216{digits}' if digits else ''


class CarthexUserManager(UserManager):
    def create_user(self, username, email=None, password=None, **extra):
        if extra.get('phone'):
            extra['phone'] = normalize_phone(extra['phone'])
        return super().create_user(username, email, password, **extra)

    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault('role', User.Role.ADMIN)
        if extra.get('phone'):
            extra['phone'] = normalize_phone(extra['phone'])
        return super().create_superuser(username, email, password, **extra)


class User(AbstractUser):
    """One account can buy and sell; `role` only marks staff-like roles."""

    class Role(models.TextChoices):
        MEMBER = 'member', 'Membre (acheteur / vendeur)'
        AGENT = 'agent', 'Agent de confirmation COD'
        MODERATOR = 'moderator', 'Modérateur'
        ADMIN = 'admin', 'Administrateur'

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.MEMBER)
    phone = models.CharField(
        max_length=14, unique=True, null=True, blank=True, validators=[phone_validator]
    )
    phone_verified = models.BooleanField(default=False)
    city = models.CharField(max_length=60, blank=True, default='Gafsa')

    objects = CarthexUserManager()

    @property
    def can_order(self) -> bool:
        # RM01: a verified phone is required to order.
        return self.is_active and self.phone_verified

    @property
    def is_reviewer(self) -> bool:
        # Who may review seller documents and moderate.
        return self.is_active and (self.is_superuser or self.role in {self.Role.MODERATOR, self.Role.ADMIN})

    @property
    def is_staff_member(self) -> bool:
        return self.role in {self.Role.AGENT, self.Role.MODERATOR, self.Role.ADMIN}


class PhoneVerification(models.Model):
    """A 6-digit SMS code. Only a hash is stored, never the code itself."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='phone_codes'
    )
    phone = models.CharField(max_length=14)
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    @classmethod
    def issue(cls, user):
        """Create a new code and return (record, plain_code)."""
        code = f'{secrets.randbelow(10**6):06d}'
        record = cls.objects.create(
            user=user,
            phone=user.phone,
            code_hash=make_password(code),
            expires_at=timezone.now() + timedelta(minutes=settings.PHONE_CODE_TTL_MINUTES),
        )
        return record, code

    @classmethod
    def sends_in_last_hour(cls, user) -> int:
        return cls.objects.filter(
            user=user, created_at__gte=timezone.now() - timedelta(hours=1)
        ).count()

    def verify(self, code: str) -> bool:
        """True if the code is right. Counts attempts and burns the code when used."""
        if self.used or self.attempts >= settings.PHONE_CODE_MAX_ATTEMPTS:
            return False
        if timezone.now() > self.expires_at:
            return False
        self.attempts += 1
        ok = check_password(code, self.code_hash)
        if ok:
            self.used = True
        self.save(update_fields=['attempts', 'used'])
        return ok
