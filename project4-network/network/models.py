"""Database models for the Network app.

The app is built around three ideas:

* ``User``    - a person using the site. It subclasses ``AbstractUser`` so it
  keeps Django's built-in username / password / email handling.
* ``Post``    - a short text message written by a user. Likes are stored in a
  separate ``Like`` model so that a like can only ever be counted once.
* ``Follow``  - a directed edge between two users: ``follower`` follows
  ``following``.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """A registered user of the network.

    Adds nothing to ``AbstractUser`` except a few convenience helpers used by
    the templates and the views.
    """

    def following_count(self):
        """How many users this user follows."""
        return self.following.count()

    def follower_count(self):
        """How many users follow this user."""
        return self.followers.count()

    def follows(self, other):
        """Return ``True`` if ``self`` follows ``other``."""
        if other is None or not getattr(other, "is_authenticated", False):
            return False
        return Follow.objects.filter(follower=self, following=other).exists()

    def __str__(self):
        return self.username


class Post(models.Model):
    """A single text post."""

    author = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="posts",
    )
    content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    likes = models.ManyToManyField(
        User,
        through="Like",
        related_name="liked_posts",
        blank=True,
    )

    class Meta:
        ordering = ["-timestamp", "-id"]

    def like_count(self):
        """Number of likes this post has received."""
        return self.likes.count()

    def serialise(self, viewer=None):
        """Return a JSON-friendly dictionary describing this post."""
        liked = False
        if viewer is not None and viewer.is_authenticated:
            liked = self.likes.filter(pk=viewer.pk).exists()

        return {
            "id": self.id,
            "author": self.author.username,
            "author_id": self.author_id,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "like_count": self.like_count(),
            "liked": liked,
            "is_owner": bool(
                viewer is not None
                and viewer.is_authenticated
                and viewer.pk == self.author_id
            ),
        }

    def __str__(self):
        return f"{self.author.username}: {self.content[:40]}"


class Like(models.Model):
    """A record that ``user`` likes ``post``."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="likes_given",
    )
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="like_entries",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "post"],
                name="unique_like_per_user_and_post",
            )
        ]

    def __str__(self):
        return f"{self.user.username} likes post {self.post_id}"


class Follow(models.Model):
    """A directed follow relationship between two users."""

    follower = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="following",
    )
    following = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="followers",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["follower", "following"],
                name="unique_follow_edge",
            ),
            models.CheckConstraint(
                condition=~models.Q(follower=models.F("following")),
                name="prevent_self_follow",
            ),
        ]

    def __str__(self):
        return f"{self.follower.username} follows {self.following.username}"
