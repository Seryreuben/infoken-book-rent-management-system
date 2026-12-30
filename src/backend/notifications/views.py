from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from accounts.permissions import IsActiveUser

from .serializers import NotificationSerializer
from .services import get_unread_count, list_notifications, mark_notification_read


class NotificationListView(APIView):
    permission_classes = [IsActiveUser]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        notifications = list_notifications(request.user)
        page = paginator.paginate_queryset(notifications, request, view=self)
        return paginator.get_paginated_response(NotificationSerializer(page, many=True).data)


class NotificationUnreadCountView(APIView):
    permission_classes = [IsActiveUser]

    def get(self, request):
        return Response({"count": get_unread_count(request.user)})


class NotificationMarkReadView(APIView):
    permission_classes = [IsActiveUser]

    def post(self, request, pk):
        mark_notification_read(pk, request.user)
        return Response(status=204)
