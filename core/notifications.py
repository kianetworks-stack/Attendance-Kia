from .models import Notification


def notify(user, message, link=""):
    if user is not None:
        Notification.objects.create(user=user, message=message[:300], link=link)