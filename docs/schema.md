# Database schema (6 tables)

**accounts_user** (AbstractUser + ): `role` (member/agent/moderator/admin), `phone` (unique, nullable, stored +216XXXXXXXX), `phone_verified` (bool), `city` (default 'Gafsa', placeholder, see business-rules).
**accounts_phoneverification**: `user` FK, `phone`, `code_hash` (hashed, never plain), `created_at`, `expires_at`, `attempts`, `used`.
**sellers_sellerprofile**: `user` 1-1, `display_name`, `bio`, `status` (pending/approved/rejected/correction), `docs_expire_at`, `created_at`, `updated_at`.
**sellers_sellerdocument**: `profile` FK, `kind` (ID front/back), `file` (private storage), `uploaded_at`.
**sellers_verificationevent** (append-only): `profile` FK, `kind`, `actor` FK (PROTECT), `reason`, `created_at`.
**sellers_documentaccesslog**: `document` FK, `user` FK (PROTECT), `created_at`.

Plus Django's own tables (auth, sessions, admin, contenttypes, messages).
Migrations: `accounts/migrations`, `sellers/migrations`. CI fails if a model change has no migration.
