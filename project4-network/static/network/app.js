/* =============================================================================
 * Network - client-side behaviour (CS50W Project 4)
 *
 * Everything here talks to the JSON API in `network/views_api.py` using
 * `fetch`, so no interaction ever reloads the page:
 *
 *   createPost()      POST   /api/posts
 *   loadPage()        GET    /api/posts?page=N   (and ?feed=following)
 *   saveEdit()        PATCH  /api/posts/<id>
 *   toggleLike()      PUT    /api/posts/<id>/like
 *   toggleFollow()    PUT    /api/users/<username>/follow
 *
 * Plain ES2017 (no build step, no libraries).
 * ========================================================================== */

(function () {
  "use strict";

  // ---------------------------------------------------------------------------
  // Configuration / state
  // ---------------------------------------------------------------------------

  var config = {
    listUrl: "/api/posts",
    createUrl: "/api/posts/create",
    postUrlTemplate: "/api/posts/:id",
    likeUrlTemplate: "/api/posts/:id/like",
    profileUrlTemplate: "/users/:username",
    dateFormat: "M j, Y, g:i a"
  };

  var feed = document.getElementById("feed");
  var state = {
    endpoint: feed ? feed.dataset.endpoint : config.postsUrl,
    page: feed ? parseInt(feed.dataset.page, 10) || 1 : 1,
    numPages: feed ? parseInt(feed.dataset.numPages, 10) || 1 : 1,
    canWrite: feed ? feed.dataset.canWrite === "1" : false,
    viewer: feed ? feed.dataset.viewer || "" : ""
  };

  var postsContainer = document.getElementById("posts-container");
  var postTemplate = document.getElementById("post-template");

  var previousButton = document.getElementById("pager-previous");
  var nextButton = document.getElementById("pager-next");
  var pagerStatus = document.getElementById("pager-status");

  // ---------------------------------------------------------------------------
  // Small helpers
  // ---------------------------------------------------------------------------

  function getCookie(name) {
    var target = name + "=";
    var parts = document.cookie ? document.cookie.split(";") : [];
    for (var i = 0; i < parts.length; i += 1) {
      var cookie = parts[i].trim();
      if (cookie.indexOf(target) === 0) {
        return decodeURIComponent(cookie.substring(target.length));
      }
    }
    return null;
  }

  /**
   * The CSRF token, from the `csrftoken` cookie when the browser exposes it,
   * otherwise from the hidden input Django renders in layout.html.
   */
  function getCsrfToken() {
    var cookieToken = getCookie("csrftoken");
    if (cookieToken) {
      return cookieToken;
    }
    var input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  function fillTemplate(template, values) {
    return template.replace(/:(\w+)/g, function (match, key) {
      return encodeURIComponent(values[key]);
    });
  }

  /** Error carrying the HTTP status and the parsed JSON body. */
  function ApiError(status, payload, message) {
    this.name = "ApiError";
    this.status = status;
    this.payload = payload || {};
    this.message = message || this.payload.error || "Request failed (" + status + ").";
  }
  ApiError.prototype = Object.create(Error.prototype);

  /**
   * fetch() wrapper that always sends the CSRF token and parses JSON back.
   * Rejects with an ApiError so callers can show a useful message.
   */
  function api(url, options) {
    var settings = options || {};
    var headers = {
      "X-CSRFToken": getCsrfToken(),
      "X-Requested-With": "XMLHttpRequest"
    };

    var init = {
      method: settings.method || "GET",
      headers: headers,
      credentials: "same-origin"
    };

    if (settings.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(settings.body);
    }

    return fetch(url, init).then(function (response) {
      var contentType = response.headers.get("content-type") || "";
      if (contentType.indexOf("application/json") === -1) {
        return response.text().then(function (text) {
          throw new ApiError(response.status, {}, text.slice(0, 200));
        });
      }
      return response.json().then(function (payload) {
        if (!response.ok) {
          throw new ApiError(response.status, payload);
        }
        return payload;
      });
    });
  }

  function pad(value) {
    return value < 10 ? "0" + value : String(value);
  }

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  /** Format an ISO timestamp the same way the server-rendered cards do. */
  function formatDate(isoString) {
    var date = new Date(isoString);
    if (isNaN(date.getTime())) {
      return isoString;
    }
    var hours = date.getHours();
    var suffix = hours < 12 ? "am" : "pm";
    var hour12 = hours % 12 === 0 ? 12 : hours % 12;
    return MONTHS[date.getMonth()] + " " + date.getDate() + ", " + date.getFullYear() +
      ", " + hour12 + ":" + pad(date.getMinutes()) + " " + suffix;
  }

  function setError(element, message) {
    if (element) {
      element.textContent = message || "";
    }
  }

  // ---------------------------------------------------------------------------
  // Post cards
  // ---------------------------------------------------------------------------

  /**
   * Build a `<article>` for one serialised post by cloning #post-template.
   * Only `textContent` is ever assigned, so post content can never inject HTML.
   */
  function buildPostElement(post) {
    var node = postTemplate.content.firstElementChild.cloneNode(true);
    node.dataset.postId = String(post.id);
    node.dataset.likes = String(post.like_count);

    var authorLink = node.querySelector('[data-field="author-link"]');
    authorLink.setAttribute(
      "href",
      fillTemplate(config.profileUrlTemplate, { username: post.author })
    );
    authorLink.querySelector('[data-field="author"]').textContent = "@" + post.author;

    var time = node.querySelector('[data-field="timestamp"]');
    time.setAttribute("datetime", post.timestamp);
    time.textContent = formatDate(post.timestamp);

    node.querySelector('[data-field="content"]').textContent = post.content;

    var likeButton = node.querySelector('[data-action="like"]');
    var likeStatic = node.querySelector('[data-field="like-static"]');
    var editButton = node.querySelector('[data-action="edit"]');
    var likeCount = node.querySelector('[data-field="like-count"]');

    if (state.canWrite) {
      likeButton.hidden = false;
      likeStatic.hidden = true;
      likeCount.textContent = String(post.like_count);
      setLiked(node, post.liked);
      editButton.hidden = !post.is_owner;
    } else {
      likeButton.hidden = true;
      likeStatic.hidden = false;
      likeStatic.textContent = "Likes: " + post.like_count;
      editButton.hidden = true;
    }

    var input = node.querySelector('[data-field="edit-input"]');
    input.value = post.content;
    input.id = "edit-input-" + post.id;

    return node;
  }

  function setLiked(node, liked) {
    var button = node.querySelector('[data-action="like"]');
    if (!button) {
      return;
    }
    node.dataset.liked = liked ? "1" : "0";
    button.classList.toggle("is-liked", !!liked);
    var label = button.querySelector('[data-field="like-label"]');
    if (label) {
      label.textContent = liked ? "Unlike" : "Like";
    }
  }

  function setLikeCount(node, count) {
    node.dataset.likes = String(count);
    var span = node.querySelector('[data-field="like-count"]');
    if (span) {
      span.textContent = String(count);
    }
    var static_ = node.querySelector('[data-field="like-static"]');
    if (static_ && !static_.hidden) {
      static_.textContent = "Likes: " + count;
    }
  }

  function removeEmptyNotice() {
    var empty = document.getElementById("feed-empty");
    if (empty) {
      empty.remove();
    }
  }

  function replaceFeed(payload) {
    postsContainer.replaceChildren();
    if (!payload.posts.length) {
      var empty = document.createElement("p");
      empty.className = "notice";
      empty.id = "feed-empty";
      empty.textContent = "There are no posts to show yet.";
      postsContainer.appendChild(empty);
    } else {
      var fragment = document.createDocumentFragment();
      payload.posts.forEach(function (post) {
        fragment.appendChild(buildPostElement(post));
      });
      postsContainer.appendChild(fragment);
    }

    state.page = payload.page;
    state.numPages = payload.num_pages;
    updatePager(payload);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function updatePager(payload) {
    var hasPrevious = payload.has_previous;
    var hasNext = payload.has_next;

    previousButton.disabled = !hasPrevious;
    nextButton.disabled = !hasNext;
    previousButton.dataset.pageTarget = hasPrevious ? String(payload.previous_page) : "";
    nextButton.dataset.pageTarget = hasNext ? String(payload.next_page) : "";

    pagerStatus.textContent = "Page " + payload.page + " of " + payload.num_pages;
  }

  // ---------------------------------------------------------------------------
  // Feature: create a post
  // ---------------------------------------------------------------------------

  function createPost(form) {
    var textarea = form.querySelector("#new-post-content");
    var submit = form.querySelector("#new-post-submit");
    var error = form.querySelector("#new-post-error");
    var content = textarea.value.trim();

    setError(error, "");

    if (!content) {
      setError(error, "Write something before posting.");
      textarea.focus();
      return;
    }
    if (content.length > 2000) {
      setError(error, "Posts are limited to 2000 characters.");
      return;
    }

    submit.disabled = true;
    submit.textContent = "Posting…";

    api(config.createUrl, { method: "POST", body: { content: content } })
      .then(function (post) {
        removeEmptyNotice();
        var node = buildPostElement(post);
        node.classList.add("is-new");
        postsContainer.insertBefore(node, postsContainer.firstChild);
        textarea.value = "";
        textarea.focus();
        var refresh = document.getElementById("feed-refresh");
        if (refresh) {
          refresh.hidden = false;
        }
      })
      .catch(function (err) {
        if (err.status === 401) {
          window.location.reload();
          return;
        }
        setError(error, err.message);
      })
      .then(function () {
        submit.disabled = false;
        submit.textContent = "Post";
      });
  }

  // ---------------------------------------------------------------------------
  // Feature: like / unlike
  // ---------------------------------------------------------------------------

  function toggleLike(node, button) {
    var postId = node.dataset.postId;
    button.disabled = true;

    api(fillTemplate(config.likeUrlTemplate, { id: postId }), { method: "PUT" })
      .then(function (payload) {
        setLiked(node, payload.liked);
        setLikeCount(node, payload.like_count);
      })
      .catch(function (err) {
        if (err.status === 401) {
          window.location.reload();
          return;
        }
        window.alert(err.message);
      })
      .then(function () {
        button.disabled = false;
      });
  }

  // ---------------------------------------------------------------------------
  // Feature: edit a post (inline)
  // ---------------------------------------------------------------------------

  function startEdit(node) {
    // Only one editor open at a time keeps the UI predictable.
    var open = postsContainer.querySelector(".post.is-editing");
    if (open && open !== node) {
      cancelEdit(open);
    }
    node.classList.add("is-editing");
    node.querySelector(".post__edit").hidden = false;
    node.querySelector('[data-action="edit"]').hidden = true;
    var input = node.querySelector('[data-field="edit-input"]');
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  }

  function endEdit(node) {
    node.classList.remove("is-editing");
    node.querySelector(".post__edit").hidden = true;
    var editButton = node.querySelector('[data-action="edit"]');
    if (editButton) {
      editButton.hidden = false;
    }
    setError(node.querySelector('[data-field="edit-error"]'), "");
  }

  function cancelEdit(node) {
    var original = node.querySelector('[data-field="content"]').textContent;
    node.querySelector('[data-field="edit-input"]').value = original;
    endEdit(node);
  }

  function saveEdit(node) {
    var input = node.querySelector('[data-field="edit-input"]');
    var error = node.querySelector('[data-field="edit-error"]');
    var saveButton = node.querySelector('[data-action="save"]');
    var content = input.value.trim();

    setError(error, "");

    if (!content) {
      setError(error, "Post content cannot be empty.");
      return;
    }
    if (content.length > 2000) {
      setError(error, "Posts are limited to 2000 characters.");
      return;
    }

    saveButton.disabled = true;
    saveButton.textContent = "Saving…";

    api(fillTemplate(config.postUrlTemplate, { id: node.dataset.postId }), {
      method: "PATCH",
      body: { content: content }
    })
      .then(function (post) {
        node.querySelector('[data-field="content"]').textContent = post.content;
        input.value = post.content;
        endEdit(node);
      })
      .catch(function (err) {
        if (err.status === 401) {
          window.location.reload();
          return;
        }
        setError(error, err.message);
      })
      .then(function () {
        saveButton.disabled = false;
        saveButton.textContent = "Save";
      });
  }

  // ---------------------------------------------------------------------------
  // Feature: pagination (no reload)
  // ---------------------------------------------------------------------------

  function loadPage(page) {
    var target = parseInt(page, 10);
    if (isNaN(target) || target < 1 || target === state.page) {
      return;
    }

    var url = state.endpoint + (state.endpoint.indexOf("?") === -1 ? "?" : "&") +
      "page=" + encodeURIComponent(target) + "&format=json";

    previousButton.disabled = true;
    nextButton.disabled = true;
    pagerStatus.textContent = "Loading page " + target + "…";

    api(url, { method: "GET" })
      .then(function (payload) {
        replaceFeed(payload);
      })
      .catch(function (err) {
        pagerStatus.textContent = "Could not load page " + target + ".";
        window.alert(err.message);
        updatePager({
          page: state.page,
          num_pages: state.numPages,
          has_previous: state.page > 1,
          has_next: state.page < state.numPages,
          previous_page: state.page - 1,
          next_page: state.page + 1
        });
      });
  }

  // ---------------------------------------------------------------------------
  // Feature: follow / unfollow
  // ---------------------------------------------------------------------------

  function toggleFollow(button) {
    var error = document.getElementById("follow-error");
    var following = button.dataset.following === "1";

    setError(error, "");
    button.disabled = true;

    api(button.dataset.endpoint, { method: "PUT" })
      .then(function (payload) {
        button.dataset.following = payload.following ? "1" : "0";
        button.textContent = payload.following ? "Unfollow" : "Follow";
        button.classList.toggle("btn--primary", !payload.following);
        button.classList.toggle("btn--ghost", payload.following);

        var followers = document.getElementById("profile-followers");
        if (followers) {
          followers.textContent = String(payload.follower_count);
        }
        var followingCount = document.getElementById("profile-following");
        if (followingCount && typeof payload.following_count === "number") {
          followingCount.textContent = String(payload.following_count);
        }
      })
      .catch(function (err) {
        if (err.status === 401) {
          window.location.reload();
          return;
        }
        setError(error, err.message);
      })
      .then(function () {
        button.disabled = false;
      });
  }

  // ---------------------------------------------------------------------------
  // Wiring
  // ---------------------------------------------------------------------------

  function onDocumentClick(event) {
    var actionButton = event.target.closest("[data-action]");
    if (actionButton) {
      var node = actionButton.closest(".post");
      if (!node) {
        return;
      }
      var action = actionButton.dataset.action;
      if (action === "like") {
        event.preventDefault();
        toggleLike(node, actionButton);
      } else if (action === "edit") {
        event.preventDefault();
        startEdit(node);
      } else if (action === "save") {
        event.preventDefault();
        saveEdit(node);
      } else if (action === "cancel") {
        event.preventDefault();
        cancelEdit(node);
      }
      return;
    }

    if (event.target.closest("#pager-previous")) {
      event.preventDefault();
      loadPage(previousButton.dataset.pageTarget);
      return;
    }
    if (event.target.closest("#pager-next")) {
      event.preventDefault();
      loadPage(nextButton.dataset.pageTarget);
      return;
    }
    if (event.target.closest("#follow-button")) {
      event.preventDefault();
      toggleFollow(document.getElementById("follow-button"));
      return;
    }
    if (event.target.closest("#feed-refresh")) {
      event.preventDefault();
      loadPage(1);
    }
  }

  function onKeydown(event) {
    var node = event.target.closest ? event.target.closest(".post.is-editing") : null;
    if (!node) {
      return;
    }
    if (event.key === "Escape") {
      cancelEdit(node);
    } else if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      saveEdit(node);
    }
  }

  function init() {
    var form = document.getElementById("new-post-form");
    if (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        createPost(form);
      });
    }

    document.addEventListener("click", onDocumentClick);
    document.addEventListener("keydown", onKeydown);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
