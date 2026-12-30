from rest_framework import serializers

from .models import NewsPost


class NewsPostSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsPost
        fields = ["id", "title", "body", "is_published", "published_at"]


class NewsPostCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()
    is_published = serializers.BooleanField(required=False, default=False)


class NewsPostUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    body = serializers.CharField(required=False)
    is_published = serializers.BooleanField(required=False)
