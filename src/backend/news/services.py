from django.utils import timezone

from common.errors import ApiError

from .models import NewsPost


def list_news_posts(user):
    queryset = NewsPost.objects.all()
    if user.role == "STUDENT":
        return queryset.filter(is_published=True)
    return queryset


def get_news_post(post_id):
    post = NewsPost.objects.filter(pk=post_id).first()
    if post is None:
        raise ApiError("NOT_FOUND", "News post not found.", 404)
    return post


def create_news_post(author, title, body, is_published=False):
    published_at = timezone.now() if is_published else None
    return NewsPost.objects.create(
        author=author,
        title=title,
        body=body,
        is_published=is_published,
        published_at=published_at,
    )


def update_news_post(post, data):
    if "title" in data:
        post.title = data["title"]
    if "body" in data:
        post.body = data["body"]
    if "is_published" in data:
        new_published = data["is_published"]
        if new_published and not post.is_published:
            post.published_at = timezone.now()
        elif not new_published:
            post.published_at = None
        post.is_published = new_published
    post.save()
    return post


def delete_news_post(post):
    post.delete()
