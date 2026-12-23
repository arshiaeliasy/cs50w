"""JSON API for the Network app.

Every endpoint here is used by ``static/network/app.js`` through ``fetch`` so
that the page never has to reload.  All mutating endpoints are:

* CSRF protected (``CsrfViewMiddleware`` is enabled project-wide), and
* guarded with :func:`api_login_required`, so an anonymous caller receives
  **401 Unauthorized** (and a signed-in caller acting on somebody else's post
  receives **403 Forbidden**) instead of a redirect to the login page.

Supported methods per route are listed in the README.
"""

import json
from functools import wraps

from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from .models import Follow, Like, Post, User
from .views import page_payload, paginate_posts

MAX_CONTENT_LENGTH = 2000


def api_login_required(view):
    """Require a signed-in user, answering **401** instead of redirecting.

    Django's ``login_required`` redirects to the login page; that is the right
    behaviour for HTML pages but wrong for an API that a ``fetch`` call is
    talking to, so this returns a JSON 401 instead.

    It runs *before* ``require_http_methods`` (see the decorator order on each
    view), so an anonymous request is always answered with 401 rather than with
    a 405/403 caused by something further down the chain. ``CsrfViewMiddleware``
    still rejects a mutating request that carries no CSRF token, which is why
    the tests that assert 401 bypass the CSRF middleware explicitly - that is
    what an unauthenticated browser would hit first.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return json_error("You must be signed in to do that.", 401)
        return view(request, *args, **kwargs)

    return wrapper


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def json_error(message, status, **extra):
    """Build a small JSON error response."""
    payload = {"error": message}
    payload.update(extra)
    return JsonResponse(payload, status=status)


def parse_request_body(request):
    """Return the request payload as a dict, accepting JSON or form data."""
    content_type = (request.content_type or "").lower()

    if "application/json" in content_type:
        if not request.body:
            return {}
        try:
            data = json.loads(request.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None  # signals "malformed JSON"
        return data if isinstance(data, dict) else None

    if request.POST:
        return request.POST.dict()
    return {}


def get_post_or_404(post_id):
    """Fetch a post shared between the API and the HTML views."""
    try:
        return Post.objects.select_related("author").get(pk=post_id)
    except Post.DoesNotExist:
        raise Http404("Post not found.")


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


@require_http_methods(["GET"])
def posts_feed(request):
    """``GET /api/posts`` - one page of posts as JSON, newest first.

    Public, like the "All Posts" page it backs. Query parameters:

    * ``page`` - 1-based page number (ten posts per page),
    * ``feed=following`` - restrict to the people the signed-in user follows
      (401 if the caller is anonymous).
    """
    queryset = Post.objects.select_related("author").all()

    if request.GET.get("feed") == "following":
        if not request.user.is_authenticated:
            return json_error("Log in to see your following feed.", 401)
        followed_ids = Follow.objects.filter(follower=request.user).values_list(
            "following_id", flat=True
        )
        queryset = queryset.filter(author_id__in=list(followed_ids))

    _page, payload = paginate_posts(request, queryset)
    return JsonResponse(payload)


@api_login_required
@require_http_methods(["POST"])
def post_create(request):
    """``POST /api/posts`` - create a post from ``{"content": "..."}``."""
    data = parse_request_body(request)
    if data is None:
        return json_error("Malformed JSON body.", 400)

    content = (data.get("content") or "").strip()
    if not content:
        return json_error("Post content cannot be empty.", 400)
    if len(content) > MAX_CONTENT_LENGTH:
        return json_error(
            f"Post content cannot exceed {MAX_CONTENT_LENGTH} characters.", 400
        )

    post = Post.objects.create(author=request.user, content=content)
    return JsonResponse(post.serialise(request.user), status=201)


@api_login_required
@require_http_methods(["PATCH", "PUT", "POST"])
def post_detail(request, post_id):
    """``PATCH /api/posts/<id>`` edits a post. Owner only."""
    post = get_post_or_404(post_id)

    if post.author_id != request.user.pk:
        return json_error("You may only edit your own posts.", 403)

    data = parse_request_body(request)
    if data is None:
        return json_error("Malformed JSON body.", 400)

    if "content" not in data:
        return json_error("No content supplied.", 400)

    content = (data.get("content") or "").strip()
    if not content:
        return json_error("Post content cannot be empty.", 400)
    if len(content) > MAX_CONTENT_LENGTH:
        return json_error(
            f"Post content cannot exceed {MAX_CONTENT_LENGTH} characters.", 400
        )

    post.content = content
    post.save(update_fields=["content"])
    return JsonResponse(post.serialise(request.user))


@api_login_required
@require_http_methods(["GET"])
def post_likes(request, post_id):
    """``GET /api/posts/<id>/likes`` returns the current like count."""
    post = get_post_or_404(post_id)
    return JsonResponse(
        {
            "id": post.id,
            "like_count": post.like_count(),
            "liked": post.likes.filter(pk=request.user.pk).exists(),
        }
    )


@api_login_required
@require_http_methods(["POST", "PUT", "PATCH", "DELETE"])
def post_like_toggle(request, post_id):
    """``PUT /api/posts/<id>/like`` toggles like/unlike for the current user."""
    post = get_post_or_404(post_id)

    with transaction.atomic():
        existing = Like.objects.filter(user=request.user, post=post).first()
        if existing is not None:
            existing.delete()
            liked = False
        else:
            try:
                Like.objects.create(user=request.user, post=post)
            except IntegrityError:  # pragma: no cover - race safety net
                pass
            liked = True

    return JsonResponse(
        {
            "id": post.id,
            "liked": liked,
            "like_count": post.like_count(),
        }
    )


# ---------------------------------------------------------------------------
# Users / follows
# ---------------------------------------------------------------------------


@require_http_methods(["GET"])
def user_profile(request, username):
    """``GET /api/users/<username>`` returns follower/following counts.

    Public, matching the profile page itself.
    """
    user = get_object_or_404(User, username=username)
    return JsonResponse(
        {
            "username": user.username,
            "follower_count": user.follower_count(),
            "following_count": user.following_count(),
            "post_count": user.posts.count(),
            "is_following": (
                request.user.is_authenticated
                and request.user.pk != user.pk
                and Follow.objects.filter(follower=request.user, following=user).exists()
            ),
            "is_self": request.user.pk == user.pk,
        }
    )


@api_login_required
@require_http_methods(["POST", "PUT", "PATCH", "DELETE"])
def follow_toggle(request, username):
    """``PUT /api/users/<username>/follow`` toggles follow/unfollow."""
    target = get_object_or_404(User, username=username)

    if target.pk == request.user.pk:
        return json_error("You cannot follow yourself.", 400)

    with transaction.atomic():
        existing = Follow.objects.filter(
            follower=request.user, following=target
        ).first()
        if existing is not None:
            existing.delete()
            following = False
        else:
            Follow.objects.create(follower=request.user, following=target)
            following = True

    return JsonResponse(
        {
            "username": target.username,
            "following": following,
            "follower_count": target.follower_count(),
            "following_count": request.user.following_count(),
        }
    )
