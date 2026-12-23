"""Server-rendered views for the Network app.

The mutating endpoints (create / edit / like / follow) live in ``views_api``;
this module renders the pages that use them.
"""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import Follow, Post, User

POSTS_PER_PAGE = getattr(settings, "POSTS_PER_PAGE", 10)


def paginate_posts(request, queryset):
    """Paginate ``queryset`` (10 per page) for the current request.

    Returns ``(page_object, payload)``.  ``payload`` is the JSON-ready page
    description shared by the HTML views and the JavaScript pagination calls.
    """
    paginator = Paginator(queryset, POSTS_PER_PAGE)
    try:
        requested = int(request.GET.get("page", 1))
    except (TypeError, ValueError):
        requested = 1
    requested = max(requested, 1)
    page = paginator.get_page(requested)
    return page, page_payload(page, request.user)


def page_payload(page, viewer):
    """Serialise a Django ``Page`` of posts into a JSON-friendly dict."""
    return {
        "page": page.number,
        "num_pages": page.paginator.num_pages,
        "page_size": POSTS_PER_PAGE,
        "count": page.paginator.count,
        "has_next": page.has_next(),
        "has_previous": page.has_previous(),
        "next_page": page.next_page_number() if page.has_next() else None,
        "previous_page": page.previous_page_number() if page.has_previous() else None,
        "posts": [post.serialise(viewer) for post in page.object_list],
    }


def viewer_sets(user):
    """Pre-compute the sets of post ids the viewer liked / may edit."""
    if not user.is_authenticated:
        return set(), set()
    liked = set(
        user.likes_given.values_list("post_id", flat=True)
    )
    editable = set(user.posts.values_list("id", flat=True))
    return liked, editable


def posts_page(request, queryset, *, template="network/index.html", extra=None):
    """Render a paginated list of posts, or return JSON when asked.

    ``?format=json`` (used by the JavaScript pagination) returns the page as
    JSON instead of HTML.
    """
    page, payload = paginate_posts(request, queryset)

    if request.GET.get("format") == "json":
        return JsonResponse(payload)

    liked_ids, editable_ids = viewer_sets(request.user)
    context = {
        "page": page,
        "posts": page.object_list,
        "liked_ids": liked_ids,
        "editable_ids": editable_ids,
        "paginator": page.paginator,
    }
    if extra:
        context.update(extra)
    return render(request, template, context)


@require_http_methods(["GET"])
def index(request):
    """All posts, newest first, ten per page."""
    queryset = Post.objects.select_related("author").all()
    return posts_page(
        request,
        queryset,
        template="network/index.html",
        extra={
            "active": "all",
            "page_title": "All Posts",
            "feed_endpoint": reverse("network:index"),
        },
    )


@login_required
@require_http_methods(["GET"])
def following(request):
    """Posts written by the people the signed-in user follows."""
    followed_ids = list(
        Follow.objects.filter(follower=request.user).values_list(
            "following_id", flat=True
        )
    )
    queryset = Post.objects.select_related("author").filter(author_id__in=followed_ids)
    return posts_page(
        request,
        queryset,
        template="network/following.html",
        extra={
            "active": "following",
            "page_title": "Following",
            "feed_endpoint": reverse("network:following"),
            "following_count": len(list(followed_ids)),
        },
    )


@require_http_methods(["GET"])
def profile(request, username):
    """A user's profile: counts, posts, and a Follow/Unfollow button."""
    user = get_object_or_404(User, username=username)
    queryset = Post.objects.select_related("author").filter(author=user)

    is_following = False
    if request.user.is_authenticated and request.user.pk != user.pk:
        is_following = Follow.objects.filter(
            follower=request.user, following=user
        ).exists()

    return posts_page(
        request,
        queryset,
        template="network/profile.html",
        extra={
            "active": "profile",
            "profile_user": user,
            "page_title": f"@{user.username}",
            "feed_endpoint": reverse("network:profile", args=[user.username]),
            "follower_count": user.follower_count(),
            "following_count": user.following_count(),
            "is_following": is_following,
            "is_self": request.user.is_authenticated and request.user.pk == user.pk,
            "post_count": queryset.count(),
        },
    )


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


@require_http_methods(["GET", "POST"])
def login_view(request):
    """Log a user in."""
    if request.user.is_authenticated:
        return redirect("network:index")

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect("network:index")
        return render(
            request,
            "network/login.html",
            {"message": "Invalid username and/or password.", "active": "login"},
            status=200,
        )

    return render(
        request,
        "network/login.html",
        {"next": request.GET.get("next", ""), "active": "login"},
    )


@require_http_methods(["GET", "POST"])
def logout_view(request):
    """Log the current user out."""
    logout(request)
    return redirect("network:index")


@require_http_methods(["GET", "POST"])
def register(request):
    """Create a new account."""
    if request.user.is_authenticated:
        return redirect("network:index")

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        email = (request.POST.get("email") or "").strip()
        password = request.POST.get("password") or ""
        confirmation = request.POST.get("confirmation") or ""

        if not username:
            messages.error(request, "A username is required.")
            return render(request, "network/register.html", {"active": "register"})

        if password != confirmation:
            return render(
                request,
                "network/register.html",
                {"message": "Passwords must match.", "active": "register"},
            )

        try:
            user = User.objects.create_user(username=username, email=email, password=password)
        except IntegrityError:
            return render(
                request,
                "network/register.html",
                {"message": "Username already taken.", "active": "register"},
            )

        login(request, user)
        return redirect("network:index")

    return render(request, "network/register.html", {"active": "register"})


def page_not_found(request, exception):
    """Custom 404 handler (kept simple and in English)."""
    return render(request, "network/404.html", status=404)
