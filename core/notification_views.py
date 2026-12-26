from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def notifications_page(request):
    queryset = request.user.notifications.all()
    items = list(queryset[:50])
    queryset.filter(is_read=False).update(is_read=True)
    return render(request, "core/notifications.html", {"items": items})