# Authentication and permissions

Roles: member, agent, moderator, admin (+ Django superuser). **Reviewer** = active and (superuser or role moderator/admin).

| Route | Who |
|---|---|
| `/` , `/comptes/inscription/`, `/comptes/connexion/`, password reset | anyone (login and reset are throttled) |
| `/comptes/verifier-telephone/`, `/renvoyer-code/` | logged in, with a phone, not yet verified |
| `/vendeurs/devenir-vendeur/`, `/statut/` | logged in, phone verified |
| `/vendeurs/revue/`, `/revue/<id>/` | reviewers only; nobody can review their own file |
| `/vendeurs/document/<id>/` | file owner or reviewer; others get 404; access logged |
| `/vendeurs/profil/<username>/` | anyone, only for approved sellers |
| `/admin/` | staff users |

## Controls
- Passwords: Django validators. Phone codes: hashed, 10 min, 5 attempts per code, 5 sends per hour.
- Login throttle: 10 failures per IP+username per 15 min -> HTTP 429. Password reset: 5 requests per IP per hour.
- Files: extension, 5 MB, magic-byte check, random names, `Cache-Control: private, no-store`, `nosniff`.
- Production (`DJANGO_DEBUG=0`): app refuses to start without `DJANGO_SECRET_KEY`; secure cookies, SSL redirect, HSTS.
