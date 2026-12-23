"""Tests for the Network app.

These exercise the JSON API directly (the endpoints the JavaScript calls) plus
the rendered pages and the permission rules that protect them.

Run with::

    python manage.py test
"""

import json
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Follow, Like, Post, User

PASSWORD = "sup3rsecret!"

# For an unauthenticated browser the CSRF middleware runs before the view, so a
# mutating API request without a token is rejected with 403. The tests below
# care about the *authorisation* answer (401), so they bypass CSRF middleware.
CSRF_MIDDLEWARE = "django.middleware.csrf.CsrfViewMiddleware.process_view"
bypass_csrf = patch(CSRF_MIDDLEWARE, lambda self, request, callback, callback_args, callback_kwargs: None)


class BaseNetworkTest(TestCase):
    """Shared helpers."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice", password=PASSWORD)
        cls.bob = User.objects.create_user("bob", password=PASSWORD)
        cls.carol = User.objects.create_user("carol", password=PASSWORD)

    def login(self, user):
        """Log ``user`` in through the real login view (switching identity if needed)."""
        self.client.logout()
        return self.client.post(
            reverse("network:login"),
            {"username": user.username, "password": PASSWORD},
        )

    def api(self, method, url, payload=None):
        return getattr(self.client, method)(
            url,
            data=json.dumps(payload or {}),
            content_type="application/json",
        )

    def make_post(self, author, content, minutes_ago=0):
        post = Post.objects.create(author=author, content=content)
        if minutes_ago:
            Post.objects.filter(pk=post.pk).update(
                timestamp=timezone.now() - timedelta(minutes=minutes_ago)
            )
            post.refresh_from_db()
        return post


# ---------------------------------------------------------------------------
# API: creating posts
# ---------------------------------------------------------------------------


class CreatePostApiTests(BaseNetworkTest):
    def test_signed_in_user_can_create_a_post_via_api(self):
        self.login(self.alice)
        response = self.api(
            "post", reverse("network:api_post_create"), {"content": "Hello, network!"}
        )

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["content"], "Hello, network!")
        self.assertEqual(payload["author"], "alice")
        self.assertEqual(payload["like_count"], 0)
        self.assertFalse(payload["liked"])
        self.assertTrue(payload["is_owner"])
        self.assertIn("timestamp", payload)

        post = Post.objects.get()
        self.assertEqual(post.author, self.alice)
        self.assertEqual(post.content, "Hello, network!")

    @bypass_csrf
    def test_anonymous_user_cannot_create_a_post(self):
        response = self.api("post", reverse("network:api_post_create"), {"content": "sneaky"})
        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.json())
        self.assertEqual(Post.objects.count(), 0)

    def test_empty_content_is_rejected(self):
        self.login(self.alice)
        response = self.api("post", reverse("network:api_post_create"), {"content": "   "})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Post.objects.count(), 0)

    def test_malformed_json_is_rejected(self):
        self.login(self.alice)
        response = self.client.post(
            reverse("network:api_post_create"),
            data="{not json",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_created_post_appears_first_in_the_feed(self):
        older = self.make_post(self.bob, "an older post", minutes_ago=60)
        self.login(self.alice)
        self.api("post", reverse("network:api_post_create"), {"content": "the newest post"})

        response = self.client.get(reverse("network:index"))
        self.assertEqual(response.status_code, 200)
        posts = list(response.context["posts"])
        self.assertEqual([p.content for p in posts], ["the newest post", "an older post"])
        self.assertNotEqual(posts[0].pk, older.pk)


# ---------------------------------------------------------------------------
# API: editing posts
# ---------------------------------------------------------------------------


class EditPostApiTests(BaseNetworkTest):
    def test_owner_can_edit_own_post(self):
        post = self.make_post(self.alice, "first draft")
        self.login(self.alice)

        response = self.api(
            "patch",
            reverse("network:api_post_detail", args=[post.pk]),
            {"content": "final draft"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["content"], "final draft")
        post.refresh_from_db()
        self.assertEqual(post.content, "final draft")

    def test_put_also_edits_own_post(self):
        post = self.make_post(self.alice, "one")
        self.login(self.alice)
        response = self.api(
            "put", reverse("network:api_post_detail", args=[post.pk]), {"content": "two"}
        )
        self.assertEqual(response.status_code, 200)
        post.refresh_from_db()
        self.assertEqual(post.content, "two")

    def test_other_user_cannot_edit_someone_elses_post(self):
        post = self.make_post(self.alice, "alice only")
        self.login(self.bob)

        response = self.api(
            "patch",
            reverse("network:api_post_detail", args=[post.pk]),
            {"content": "hijacked"},
        )

        self.assertEqual(response.status_code, 403)
        post.refresh_from_db()
        self.assertEqual(post.content, "alice only")

    @bypass_csrf
    def test_anonymous_user_cannot_edit_a_post(self):
        post = self.make_post(self.alice, "alice only")
        response = self.api(
            "patch",
            reverse("network:api_post_detail", args=[post.pk]),
            {"content": "hijacked"},
        )
        self.assertEqual(response.status_code, 401)
        post.refresh_from_db()
        self.assertEqual(post.content, "alice only")

    def test_empty_content_on_edit_is_rejected(self):
        post = self.make_post(self.alice, "keep me")
        self.login(self.alice)
        response = self.api(
            "patch", reverse("network:api_post_detail", args=[post.pk]), {"content": ""}
        )
        self.assertEqual(response.status_code, 400)
        post.refresh_from_db()
        self.assertEqual(post.content, "keep me")

    def test_editing_a_missing_post_returns_404(self):
        self.login(self.alice)
        response = self.api(
            "patch", reverse("network:api_post_detail", args=[9999]), {"content": "x"}
        )
        self.assertEqual(response.status_code, 404)


# ---------------------------------------------------------------------------
# API: likes
# ---------------------------------------------------------------------------


class LikeApiTests(BaseNetworkTest):
    def test_like_then_unlike_toggles_the_count(self):
        post = self.make_post(self.alice, "like me")
        self.login(self.bob)
        url = reverse("network:api_post_like", args=[post.pk])

        first = self.api("put", url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), {"id": post.pk, "liked": True, "like_count": 1})
        self.assertEqual(Like.objects.count(), 1)

        second = self.api("put", url)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json(), {"id": post.pk, "liked": False, "like_count": 0})
        self.assertEqual(Like.objects.count(), 0)

    def test_like_count_in_the_feed_reflects_likes(self):
        post = self.make_post(self.alice, "popular")
        Like.objects.create(user=self.bob, post=post)
        Like.objects.create(user=self.carol, post=post)

        response = self.client.get(reverse("network:api_posts"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["posts"][0]["like_count"], 2)

    def test_liked_flag_is_per_viewer(self):
        post = self.make_post(self.alice, "mine to like")
        Like.objects.create(user=self.bob, post=post)

        self.login(self.bob)
        payload = self.client.get(reverse("network:api_posts")).json()
        self.assertTrue(payload["posts"][0]["liked"])

        self.login(self.carol)
        payload = self.client.get(reverse("network:api_posts")).json()
        self.assertFalse(payload["posts"][0]["liked"])

    def test_author_can_like_their_own_post_only_once(self):
        post = self.make_post(self.alice, "self like")
        self.login(self.alice)
        url = reverse("network:api_post_like", args=[post.pk])

        self.api("put", url)
        self.assertEqual(post.like_count(), 1)

        self.api("put", url)  # toggles it back off
        self.assertEqual(post.like_count(), 0)

    @bypass_csrf
    def test_anonymous_user_cannot_like(self):
        post = self.make_post(self.alice, "no anonymous likes")
        response = self.api("put", reverse("network:api_post_like", args=[post.pk]))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(Like.objects.count(), 0)

    def test_like_count_endpoint(self):
        post = self.make_post(self.alice, "counts")
        Like.objects.create(user=self.carol, post=post)
        self.login(self.alice)
        response = self.client.get(reverse("network:api_post_likes", args=[post.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["like_count"], 1)


# ---------------------------------------------------------------------------
# API: follow / unfollow
# ---------------------------------------------------------------------------


class FollowApiTests(BaseNetworkTest):
    def test_follow_then_unfollow(self):
        self.login(self.alice)
        url = reverse("network:api_follow", args=[self.bob.username])

        follow = self.api("put", url)
        self.assertEqual(follow.status_code, 200)
        self.assertEqual(
            follow.json(),
            {
                "username": "bob",
                "following": True,
                "follower_count": 1,
                "following_count": 1,
            },
        )
        self.assertTrue(Follow.objects.filter(follower=self.alice, following=self.bob).exists())

        unfollow = self.api("put", url)
        self.assertEqual(unfollow.status_code, 200)
        self.assertFalse(unfollow.json()["following"])
        self.assertFalse(Follow.objects.exists())

    def test_user_cannot_follow_themselves(self):
        self.login(self.alice)
        response = self.api("put", reverse("network:api_follow", args=[self.alice.username]))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Follow.objects.exists())

    @bypass_csrf
    def test_anonymous_user_cannot_follow(self):
        response = self.api("put", reverse("network:api_follow", args=[self.bob.username]))
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Follow.objects.exists())

    def test_following_an_unknown_user_returns_404(self):
        self.login(self.alice)
        response = self.api("put", reverse("network:api_follow", args=["nobody"]))
        self.assertEqual(response.status_code, 404)

    def test_user_profile_endpoint(self):
        Follow.objects.create(follower=self.bob, following=self.alice)
        Follow.objects.create(follower=self.carol, following=self.alice)
        Follow.objects.create(follower=self.alice, following=self.carol)
        self.make_post(self.alice, "one")
        self.make_post(self.alice, "two")

        self.login(self.bob)
        response = self.client.get(reverse("network:api_user", args=["alice"]))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["username"], "alice")
        self.assertEqual(payload["follower_count"], 2)
        self.assertEqual(payload["following_count"], 1)
        self.assertEqual(payload["post_count"], 2)
        self.assertTrue(payload["is_following"])
        self.assertFalse(payload["is_self"])


# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------


class PaginationTests(BaseNetworkTest):
    def setUp(self):
        # 25 posts, newest first -> posts 25..1
        for index in range(25):
            self.make_post(self.alice, f"post {index + 1}", minutes_ago=100 - index)

    def test_api_returns_ten_posts_per_page(self):
        first = self.client.get(reverse("network:api_posts")).json()
        self.assertEqual(first["page_size"], 10)
        self.assertEqual(len(first["posts"]), 10)
        self.assertEqual(first["num_pages"], 3)
        self.assertEqual(first["count"], 25)
        self.assertEqual(first["page"], 1)
        self.assertTrue(first["has_next"])
        self.assertFalse(first["has_previous"])
        self.assertEqual(first["posts"][0]["content"], "post 25")
        self.assertEqual(first["posts"][9]["content"], "post 16")

    def test_second_page_contains_older_posts(self):
        second = self.client.get(reverse("network:api_posts"), {"page": 2}).json()
        self.assertEqual(second["page"], 2)
        self.assertEqual(len(second["posts"]), 10)
        self.assertEqual(second["posts"][0]["content"], "post 15")
        self.assertTrue(second["has_previous"])
        self.assertTrue(second["has_next"])

    def test_last_page_is_partial(self):
        last = self.client.get(reverse("network:api_posts"), {"page": 3}).json()
        self.assertEqual(len(last["posts"]), 5)
        self.assertFalse(last["has_next"])
        self.assertTrue(last["has_previous"])
        self.assertEqual(last["posts"][-1]["content"], "post 1")

    def test_out_of_range_page_falls_back_to_a_valid_page(self):
        response = self.client.get(reverse("network:api_posts"), {"page": 99})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["page"], 3)

    def test_non_numeric_page_is_handled(self):
        response = self.client.get(reverse("network:api_posts"), {"page": "banana"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["page"], 1)

    def test_index_page_renders_only_ten_posts(self):
        response = self.client.get(reverse("network:index"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["posts"]), 10)
        self.assertEqual(response.context["paginator"].num_pages, 3)
        self.assertTrue(response.context["page"].has_next())

    def test_index_page_json_format_matches_the_api(self):
        response = self.client.get(reverse("network:index"), {"page": 2, "format": "json"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json()["posts"][0]["content"], "post 15")


# ---------------------------------------------------------------------------
# Pages: profile, following, authentication
# ---------------------------------------------------------------------------


class ProfilePageTests(BaseNetworkTest):
    def setUp(self):
        self.alice_post = self.make_post(self.alice, "alice's post")
        self.bob_post = self.make_post(self.bob, "bob's post")
        Follow.objects.create(follower=self.bob, following=self.alice)
        Follow.objects.create(follower=self.carol, following=self.alice)
        Follow.objects.create(follower=self.alice, following=self.carol)

    def test_profile_shows_counts_and_posts(self):
        response = self.client.get(reverse("network:profile", args=["alice"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["follower_count"], 2)
        self.assertEqual(response.context["following_count"], 1)
        self.assertEqual(
            [p.content for p in response.context["posts"]], ["alice's post"]
        )
        self.assertNotIn("bob's post", response.content.decode())

    def test_profile_posts_are_newest_first(self):
        self.make_post(self.alice, "newer alice post")
        response = self.client.get(reverse("network:profile", args=["alice"]))
        self.assertEqual(
            [p.content for p in response.context["posts"]],
            ["newer alice post", "alice's post"],
        )

    def test_signed_in_user_sees_a_follow_button_for_others(self):
        self.login(self.bob)
        response = self.client.get(reverse("network:profile", args=["carol"]))
        self.assertContains(response, 'id="follow-button"')
        self.assertContains(response, "Follow")
        self.assertFalse(response.context["is_self"])

    def test_follow_button_says_unfollow_when_already_following(self):
        self.login(self.bob)
        response = self.client.get(reverse("network:profile", args=["alice"]))
        self.assertContains(response, "Unfollow")
        self.assertTrue(response.context["is_following"])

    def test_user_does_not_see_a_follow_button_on_their_own_profile(self):
        self.login(self.alice)
        response = self.client.get(reverse("network:profile", args=["alice"]))
        self.assertNotContains(response, 'id="follow-button"')
        self.assertTrue(response.context["is_self"])

    def test_anonymous_visitor_sees_no_follow_button(self):
        response = self.client.get(reverse("network:profile", args=["alice"]))
        self.assertNotContains(response, 'id="follow-button"')

    def test_unknown_profile_returns_404(self):
        response = self.client.get(reverse("network:profile", args=["ghost"]))
        self.assertEqual(response.status_code, 404)


class FollowingFeedTests(BaseNetworkTest):
    def setUp(self):
        self.alice_post = self.make_post(self.alice, "alice says hi")
        self.bob_post = self.make_post(self.bob, "bob says hi")
        self.carol_post = self.make_post(self.carol, "carol says hi")
        Follow.objects.create(follower=self.bob, following=self.alice)
        Follow.objects.create(follower=self.bob, following=self.carol)

    def test_following_feed_contains_only_followed_users_posts(self):
        self.login(self.bob)
        response = self.client.get(reverse("network:following"))

        self.assertEqual(response.status_code, 200)
        contents = [p.content for p in response.context["posts"]]
        self.assertIn("carol says hi", contents)
        self.assertIn("alice says hi", contents)
        self.assertNotIn("bob says hi", contents)

    def test_following_feed_is_newest_first(self):
        newest = self.make_post(self.carol, "carol's newest")
        self.login(self.bob)
        response = self.client.get(reverse("network:following"))
        self.assertEqual(response.context["posts"][0].pk, newest.pk)

    def test_following_feed_is_paginated(self):
        for index in range(20):
            self.make_post(self.alice, f"flood {index}", minutes_ago=index + 1)
        self.login(self.bob)

        response = self.client.get(reverse("network:following"))
        self.assertEqual(len(response.context["posts"]), 10)
        self.assertTrue(response.context["page"].has_next())

        page_two = self.client.get(
            reverse("network:following"), {"page": 2, "format": "json"}
        ).json()
        self.assertEqual(page_two["page"], 2)
        self.assertEqual(len(page_two["posts"]), 10)

    def test_following_feed_json_uses_json_format_flag(self):
        self.login(self.bob)
        payload = self.client.get(
            reverse("network:following"), {"format": "json"}
        ).json()
        self.assertEqual(payload["page"], 1)
        self.assertIn("num_pages", payload)

    def test_empty_following_feed_for_a_user_who_follows_nobody(self):
        self.login(self.alice)
        response = self.client.get(reverse("network:following"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["posts"]), 0)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("network:following"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("network:login"), response["Location"])


class AuthenticationTests(BaseNetworkTest):
    def test_register_creates_and_logs_in_a_user(self):
        response = self.client.post(
            reverse("network:register"),
            {
                "username": "dave",
                "email": "dave@example.com",
                "password": "anotherSecret9!",
                "confirmation": "anotherSecret9!",
            },
        )
        self.assertRedirects(response, reverse("network:index"))
        self.assertTrue(User.objects.filter(username="dave").exists())
        self.assertEqual(
            int(self.client.session["_auth_user_id"]),
            User.objects.get(username="dave").pk,
        )

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(
            reverse("network:register"),
            {
                "username": "dave",
                "password": "anotherSecret9!",
                "confirmation": "different",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Passwords must match.")
        self.assertFalse(User.objects.filter(username="dave").exists())

    def test_register_rejects_duplicate_username(self):
        response = self.client.post(
            reverse("network:register"),
            {
                "username": "alice",
                "password": "anotherSecret9!",
                "confirmation": "anotherSecret9!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Username already taken.")

    def test_login_with_valid_credentials(self):
        response = self.login(self.alice)
        self.assertRedirects(response, reverse("network:index"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.alice.pk)

    def test_login_with_invalid_credentials(self):
        response = self.client.post(
            reverse("network:login"), {"username": "alice", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username and/or password.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout(self):
        self.login(self.alice)
        response = self.client.get(reverse("network:logout"))
        self.assertRedirects(response, reverse("network:index"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_index_shows_the_composer_only_to_signed_in_users(self):
        anonymous = self.client.get(reverse("network:index"))
        self.assertNotContains(anonymous, 'id="new-post-form"')

        self.login(self.alice)
        signed_in = self.client.get(reverse("network:index"))
        self.assertContains(signed_in, 'id="new-post-form"')
        self.assertContains(signed_in, "Signed in as")


# ---------------------------------------------------------------------------
# CSRF protection
# ---------------------------------------------------------------------------


class CsrfTests(BaseNetworkTest):
    """The mutation endpoints must reject requests without a CSRF token."""

    def setUp(self):
        # A client that actually enforces CSRF (the default test client does not).
        self.csrf_client = Client(enforce_csrf_checks=True)
        self.post = self.make_post(self.alice, "protected content")

    def test_pages_render_a_csrf_token_and_set_the_cookie(self):
        """The JavaScript reads this cookie, so every page must set it."""
        response = self.client.get(reverse("network:index"))
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertIn("csrftoken", response.cookies)

        self.login(self.alice)
        for name in ("network:index", "network:following"):
            page = self.client.get(reverse(name))
            self.assertIn(
                "csrftoken",
                page.cookies,
                msg=f"{name} did not set the csrftoken cookie",
            )

    def test_profile_page_sets_the_csrf_cookie(self):
        response = self.client.get(reverse("network:profile", args=[self.alice.username]))
        self.assertIn("csrftoken", response.cookies)

    def test_create_post_without_csrf_token_is_forbidden(self):
        self.csrf_client.force_login(self.alice)
        response = self.csrf_client.post(
            reverse("network:api_post_create"),
            data=json.dumps({"content": "no token"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Post.objects.count(), 1)

    def test_create_post_with_csrf_token_succeeds(self):
        self.csrf_client.force_login(self.alice)
        # Prime the CSRF cookie, then send the matching token in the header.
        self.csrf_client.get(reverse("network:index"))
        token = self.csrf_client.cookies["csrftoken"].value

        response = self.csrf_client.post(
            reverse("network:api_post_create"),
            data=json.dumps({"content": "with token"}),
            content_type="application/json",
            headers={"x-csrftoken": token},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Post.objects.count(), 2)

    def test_anonymous_request_without_a_csrf_token_is_forbidden_first(self):
        """With the real middleware stack CSRF wins, because it runs before the view."""
        response = self.csrf_client.post(
            reverse("network:api_post_create"),
            data=json.dumps({"content": "no token"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Post.objects.count(), 1)

    def test_anonymous_request_with_a_valid_csrf_token_gets_401(self):
        """A signed-out browser with a token is told to sign in, not redirected."""
        self.csrf_client.get(reverse("network:index"))
        token = self.csrf_client.cookies["csrftoken"].value

        response = self.csrf_client.post(
            reverse("network:api_post_create"),
            data=json.dumps({"content": "anonymous"}),
            content_type="application/json",
            headers={"x-csrftoken": token},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], "You must be signed in to do that.")
        self.assertEqual(Post.objects.count(), 1)

    def test_edit_without_csrf_token_is_forbidden(self):
        self.csrf_client.force_login(self.alice)
        response = self.csrf_client.patch(
            reverse("network:api_post_detail", args=[self.post.pk]),
            data=json.dumps({"content": "hacked"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.post.refresh_from_db()
        self.assertEqual(self.post.content, "protected content")

    def test_like_without_csrf_token_is_forbidden(self):
        self.csrf_client.force_login(self.alice)
        response = self.csrf_client.put(
            reverse("network:api_post_like", args=[self.post.pk]),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Like.objects.count(), 0)

    def test_follow_without_csrf_token_is_forbidden(self):
        self.csrf_client.force_login(self.alice)
        response = self.csrf_client.put(
            reverse("network:api_follow", args=[self.bob.username]),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Follow.objects.count(), 0)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class ModelTests(BaseNetworkTest):
    def test_post_is_ordered_newest_first_by_default(self):
        old = self.make_post(self.alice, "old", minutes_ago=10)
        new = self.make_post(self.alice, "new")
        self.assertEqual([p.pk for p in Post.objects.all()], [new.pk, old.pk])

    def test_like_count_and_counts_helpers(self):
        post = self.make_post(self.alice, "count me")
        Like.objects.create(user=self.alice, post=post)
        Like.objects.create(user=self.bob, post=post)
        self.assertEqual(post.like_count(), 2)

        Follow.objects.create(follower=self.bob, following=self.alice)
        Follow.objects.create(follower=self.carol, following=self.alice)
        Follow.objects.create(follower=self.alice, following=self.carol)
        self.assertEqual(self.alice.follower_count(), 2)
        self.assertEqual(self.alice.following_count(), 1)
        self.assertTrue(self.alice.follows(self.carol))
        self.assertFalse(self.alice.follows(self.bob))

    def test_a_user_cannot_like_the_same_post_twice(self):
        from django.db import IntegrityError, transaction

        post = self.make_post(self.alice, "unique likes")
        Like.objects.create(user=self.bob, post=post)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Like.objects.create(user=self.bob, post=post)

    def test_serialise_includes_viewer_specific_fields(self):
        post = self.make_post(self.alice, "serialise me")
        data = post.serialise(self.alice)
        self.assertTrue(data["is_owner"])
        self.assertFalse(data["liked"])
        self.assertEqual(data["author"], "alice")

        data = post.serialise(self.bob)
        self.assertFalse(data["is_owner"])
