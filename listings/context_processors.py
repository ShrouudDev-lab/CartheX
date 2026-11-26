def nav(request):
    """Small counters for the header. Cheap: two indexed counts, only for signed-in members."""
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    from orders.models import Order
    open_states = [Order.Status.PENDING, Order.Status.CONFIRMED, Order.Status.SHIPPED]
    ctx = {}
    if user.has_dashboard:
        from sellers.models import SellerProfile
        if user.is_reviewer:
            ctx['dash_pending_sellers'] = SellerProfile.objects.filter(status='pending').count()
        if user.can_handle_orders:
            ctx['dash_pending_orders'] = Order.objects.filter(status=Order.Status.PENDING).count()
    return {
        **ctx,
        'nav_open_orders': Order.objects.filter(buyer=user, status__in=open_states).count(),
        'nav_new_sales': Order.objects.filter(seller=user, status=Order.Status.PENDING).count(),
    }
