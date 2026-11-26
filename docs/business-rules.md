# Business rules

Source of truth: the owner's instruction file. A recommendation is not an approved requirement.

## CONFIRMED by the owner (not all built yet)
- Identity verification is mandatory before a buyer's first order; browsing and preparing a cart are allowed before.
- No general 24-hour stock reservation, no countdown. Adding to cart reserves nothing; stock is checked at order confirmation.
- Order, payment and delivery statuses are separate.
- COD confirmation: max 3 attempts, normally 30 min apart, no calls after 21:00, orders after 21:00 handled from 09:00; every attempt recorded.
- Listings may be submitted before seller verification but are not purchasable until validated.
- AI assists human review, never decides fraud alone. Users must be 18+.

## IMPLEMENTED but UNCONFIRMED (placeholders, need owner decision)
- `can_order` currently = active and phone verified (differs from the confirmed identity rule).
- SMS code step at registration (decision pending).
- `User.city` default 'Gafsa' and home-page text mention Gafsa (launch region not chosen).
- `ID_DOC_RETENTION_DAYS = 30` (retention period not confirmed).
- Password reset by e-mail only; e-mail is optional and not unique (recovery method pending).

## OPEN
Commission (about 5% discussed, NOT confirmed), payout schedule, refund rules, payment methods and providers, delivery partner, launch region, seller types.
Never hard-code these.
