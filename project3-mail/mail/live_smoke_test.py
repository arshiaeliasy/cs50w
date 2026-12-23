"""Live smoke test against the dev server on 127.0.0.1:8003.

Uses only the standard library so it works in this sandbox. Drives the real
HTTP endpoints exactly the way the JavaScript client does.
"""

import http.cookiejar
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8003"
USERNAME = "alice"
PASSWORD = "alicepw12345"

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

results = []


def call(method, path, data=None, headers=None, json_body=None, follow=True):
    """Return (status, body_text, headers). Never raises on HTTP errors."""
    url = BASE + path
    body = None
    hdrs = dict(headers or {})

    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    request = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    active = opener if follow else urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar), NoRedirect
    )
    try:
        with active.open(request) as response:
            return response.status, response.read().decode("utf-8"), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8"), dict(error.headers)


def record(label, status, expected, extra=""):
    ok = status in expected if isinstance(expected, (list, tuple, set)) else status == expected
    results.append(ok)
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {label:<52} -> {status} (expected {expected}) {extra}")


print("=" * 100)
print("1. ANONYMOUS ACCESS")
print("=" * 100)
status, _, headers = call("GET", "/emails/inbox", follow=False)
record("anon GET  /emails/inbox", status, 302, f"Location={headers.get('Location')}")
status, _, headers = call("GET", "/", follow=False)
record("anon GET  /", status, 302, f"Location={headers.get('Location')}")


def csrf_cookie():
    for cookie in jar:
        if cookie.name == "csrftoken":
            return cookie.value
    return None


# Give the client a CSRF cookie so this exercises the session guard rather
# than Django's CSRF guard. Either rejection (302 to login, or 403) proves the
# API does not act on an anonymous request.
call("GET", "/login/")
status, body, _ = call(
    "POST",
    "/emails",
    json_body={"recipients": "bob@example.com"},
    headers={"X-CSRFToken": csrf_cookie() or ""},
    follow=False,
)
record("anon POST /emails (not acted on)", status, (302, 403))

print()
print("=" * 100)
print("2. LOG IN")
print("=" * 100)
status, body, _ = call("GET", "/login/")
record("GET  /login/", status, 200)
token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', body).group(1)
status, body, _ = call(
    "POST",
    "/login/",
    data={"csrfmiddlewaretoken": token, "username": USERNAME, "password": PASSWORD},
    headers={"Referer": BASE + "/login/"},
)
record("POST /login/", status, 200)
if "Log in to your mailbox" in body:
    print("       !! still on the login page - authentication failed")
    print("       form errors:", re.findall(r'class="field-error">([^<]+)<', body))
    results.append(False)

print()
print("=" * 100)
print("3. THE SINGLE PAGE")
print("=" * 100)
status, body, _ = call("GET", "/")
checks = {
    "#emails-view": 'id="emails-view"' in body,
    "#email-view": 'id="email-view"' in body,
    "#compose-view": 'id="compose-view"' in body,
    "static mail/inbox.js": "mail/inbox.js" in body,
    "static mail/styles.css": "mail/styles.css" in body,
    "csrf meta tag": 'name="csrf-token"' in body,
}
record("GET  / (SPA shell)", status, 200, str(checks))
for name, present in checks.items():
    results.append(present)
    print(f"       {'ok ' if present else 'MISSING'} {name}")
csrf = re.search(r'name="csrf-token" content="([^"]+)"', body).group(1)

print()
print("=" * 100)
print("4. STATIC ASSETS")
print("=" * 100)
for asset in ("/static/mail/inbox.js", "/static/mail/styles.css"):
    status, body, _ = call("GET", asset)
    record(f"GET  {asset}", status, 200, f"bytes={len(body.encode())}")

print()
print("=" * 100)
print("5. MAILBOX LISTINGS")
print("=" * 100)
status, body, headers = call("GET", "/emails/inbox")
record("GET  /emails/inbox", status, 200, f"type={headers.get('Content-Type')}")
inbox = json.loads(body)
print(json.dumps(inbox, indent=2)[:900])
results.append(all(not e["archived"] for e in inbox))
print(f"       ok  no archived mail in inbox: {all(not e['archived'] for e in inbox)}")
results.append(all(e["recipients"] == ["alice@example.com"] for e in inbox))
print(f"       ok  only alice's mail:          {all(e['recipients'] == ['alice@example.com'] for e in inbox)}")

status, body, _ = call("GET", "/emails/sent")
record("GET  /emails/sent", status, 200)
sent = json.loads(body)
print(f"       sent subjects: {[e['subject'] for e in sent]}")
results.append(all(e["sender"] == "alice@example.com" for e in sent))
print(f"       ok  only mail alice sent:       {all(e['sender'] == 'alice@example.com' for e in sent)}")

status, body, _ = call("GET", "/emails/archive")
record("GET  /emails/archive", status, 200)
print(f"       archive: {body}")

status, body, _ = call("GET", "/emails/drafts")
record("GET  /emails/drafts (invalid)", status, 404, body.strip())
results.append(json.loads(body) == {"error": "Invalid mailbox."})

status, body, _ = call("GET", "/emails/999999")
record("GET  /emails/999999 (missing)", status, 404, body.strip())

print()
print("=" * 100)
print("6. SINGLE EMAIL + MARK READ")
print("=" * 100)
target = inbox[0]
status, body, _ = call("GET", f"/emails/{target['id']}")
record(f"GET  /emails/{target['id']}", status, 200)
email = json.loads(body)
print(json.dumps(email, indent=2))
results.append(
    set(email) == {"id", "sender", "recipients", "subject", "body", "timestamp", "read", "archived"}
)
print(f"       ok  all documented fields present")

# Mark read, exactly as the client does when opening an inbox email.
status, body, _ = call(
    "PUT", f"/emails/{target['id']}", json_body={"read": True}, headers={"X-CSRFToken": csrf}
)
record(f"PUT  /emails/{target['id']} {{read:true}}", status, 200)
results.append(json.loads(body)["read"] is True)
print(f"       read flag now: {json.loads(body)['read']}")

print()
print("=" * 100)
print("7. ARCHIVE / UNARCHIVE")
print("=" * 100)
status, body, _ = call(
    "PUT", f"/emails/{target['id']}", json_body={"archived": True}, headers={"X-CSRFToken": csrf}
)
record(f"PUT  /emails/{target['id']} {{archived:true}}", status, 200)
results.append(json.loads(body)["archived"] is True)

status, body, _ = call("GET", "/emails/inbox")
after_archive = json.loads(body)
gone = target["id"] not in [e["id"] for e in after_archive]
results.append(gone)
print(f"[{'PASS' if gone else 'FAIL'}] archived email no longer in inbox")

status, body, _ = call("GET", "/emails/archive")
in_archive = target["id"] in [e["id"] for e in json.loads(body)]
results.append(in_archive)
print(f"[{'PASS' if in_archive else 'FAIL'}] archived email appears in archive")

status, body, _ = call(
    "PUT", f"/emails/{target['id']}", json_body={"archived": False}, headers={"X-CSRFToken": csrf}
)
record(f"PUT  /emails/{target['id']} {{archived:false}}", status, 200)
status, body, _ = call("GET", "/emails/archive")
back = target["id"] not in [e["id"] for e in json.loads(body)]
results.append(back)
print(f"[{'PASS' if back else 'FAIL'}] unarchived email left the archive")

print()
print("=" * 100)
print("8. SEND MAIL (POST /emails)")
print("=" * 100)
status, body, _ = call(
    "POST",
    "/emails",
    json_body={"recipients": "bob@example.com", "subject": "Smoke test", "body": "Hello from the smoke test."},
    headers={"X-CSRFToken": csrf},
)
record("POST /emails (valid)", status, 201, body.strip())
results.append(json.loads(body) == {"message": "Email sent successfully."})

status, body, _ = call(
    "POST", "/emails", json_body={"recipients": "", "subject": "x", "body": "y"},
    headers={"X-CSRFToken": csrf},
)
record("POST /emails (no recipients)", status, 400, body.strip())
results.append(json.loads(body) == {"error": "At least one recipient required."})

status, body, _ = call(
    "POST", "/emails", json_body={"recipients": "ghost@example.com", "subject": "x", "body": "y"},
    headers={"X-CSRFToken": csrf},
)
record("POST /emails (unknown user)", status, 400, body.strip())
results.append(
    json.loads(body) == {"error": "User with email ghost@example.com does not exist."}
)

status, body, _ = call("GET", "/emails/sent")
new_sent = [e["subject"] for e in json.loads(body)]
results.append("Smoke test" in new_sent)
print(f"[{'PASS' if 'Smoke test' in new_sent else 'FAIL'}] sent mailbox now contains it: {new_sent}")

print()
print("=" * 100)
print("9. PERMISSIONS - ANOTHER USER'S EMAIL")
print("=" * 100)


def client_for(username, password):
    """Return an opener logged in as `username`."""
    own_jar = http.cookiejar.CookieJar()
    own = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(own_jar))
    page = own.open(BASE + "/login/").read().decode()
    form_token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1)
    own.open(
        urllib.request.Request(
            BASE + "/login/",
            data=urllib.parse.urlencode(
                {"csrfmiddlewaretoken": form_token, "username": username, "password": password}
            ).encode(),
            headers={"Referer": BASE + "/login/"},
        )
    )
    home = own.open(BASE + "/").read().decode()
    own_csrf = re.search(r'name="csrf-token" content="([^"]+)"', home).group(1)
    return own, own_csrf


def bob_call(method, path, json_body=None, csrf=None):
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(json_body).encode() if json_body is not None else None,
        headers={"Content-Type": "application/json", "X-CSRFToken": csrf or ""},
        method=method,
    )
    try:
        response = bob.open(request)
        return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


bob, bob_csrf = client_for("bob", "bobpw12345")

# An email alice sent that bob has nothing to do with: bob must not see it.
call(
    "POST",
    "/emails",
    json_body={
        "recipients": "carol@example.com",
        "subject": "Alice private",
        "body": "Bob must never see this.",
    },
    headers={"X-CSRFToken": csrf},
)
# Recover the id of that new email from alice's sent mailbox.
alice_private = next(
    e for e in json.loads(call("GET", "/emails/sent")[1]) if e["subject"] == "Alice private"
)

status, text = bob_call("GET", f"/emails/{alice_private['id']}")
record(f"bob GET  /emails/{alice_private['id']} (alice's private)", status, 404, text.strip())
results.append(json.loads(text) == {"error": "Email not found."})

status, text = bob_call("PUT", f"/emails/{alice_private['id']}", {"read": True}, bob_csrf)
record(f"bob PUT  /emails/{alice_private['id']} (alice's private)", status, 404, text.strip())
results.append(json.loads(text) == {"error": "Email not found."})

# It must also not leak into bob's mailboxes or override the sender's view.
status, text = bob_call("GET", "/emails/inbox")
leaked = alice_private["id"] in [e["id"] for e in json.loads(text)]
results.append(not leaked)
print(f"[{'PASS' if not leaked else 'FAIL'}] it never appears in bob's inbox")

status, text, _ = call("GET", f"/emails/{alice_private['id']}")
still_unread = json.loads(text)["read"] is False
results.append(still_unread)
print(f"[{'PASS' if still_unread else 'FAIL'}] bob's PUT did not change alice's email")

# Sanity check: a recipient *may* access mail addressed to them.
bob_visible = next(e for e in json.loads(call("GET", "/emails/sent")[1]) if e["subject"] == "Smoke test")
status, text = bob_call("GET", f"/emails/{bob_visible['id']}")
record(f"bob GET  /emails/{bob_visible['id']} (addressed to bob)", status, 200)

print()
print("=" * 100)
print(f"RESULT: {sum(results)}/{len(results)} checks passed")
print("=" * 100)
sys.exit(0 if all(results) else 1)
