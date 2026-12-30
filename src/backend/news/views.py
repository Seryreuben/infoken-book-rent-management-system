from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from accounts.permissions import IsActiveUser, IsAdmin

from .serializers import (
    NewsPostCreateSerializer,
    NewsPostSerializer,
    NewsPostUpdateSerializer,
)
from .services import (
    create_news_post,
    delete_news_post,
    get_news_post,
    list_news_posts,
    update_news_post,
)


class NewsListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdmin()]
        return [IsActiveUser()]

    def get(self, request):
        paginator = api_settings.DEFAULT_PAGINATION_CLASS()
        posts = list_news_posts(request.user)
        page = paginator.paginate_queryset(posts, request, view=self)
        data = NewsPostSerializer(page, many=True).data
        return paginator.get_paginated_response(data)

    def post(self, request):
        serializer = NewsPostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = create_news_post(author=request.user, **serializer.validated_data)
        return Response(NewsPostSerializer(post).data, status=201)


class NewsDetailView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, pk):
        post = get_news_post(pk)
        serializer = NewsPostUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_news_post(post, serializer.validated_data)
        return Response(NewsPostSerializer(updated).data)

    def delete(self, request, pk):
        post = get_news_post(pk)
        delete_news_post(post)
        return Response(status=204)
