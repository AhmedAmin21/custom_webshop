# Copyright (c) 2026, ahmedamin and contributors
# For license information, please see license.txt

"""HTTP client for sending WhatsApp text messages through Evolution API.

Kept separate from `notifications.py` so that adjusting to the exact
contract of a deployed Evolution API instance - the endpoint path, the
payload shape, the auth header - is a one-file change, isolated from the
OTP delivery/fail-closed logic that wraps it.

Contract assumed here - this is Evolution API's commonly documented
send-text shape, but forks and versions have varied it (some wrap the text
under `textMessage.text`, or expect the number without its leading `+`),
so this MUST be verified against the actual deployed instance (its own
Swagger/API docs) before depending on this in production:

    POST {base_url}/message/sendText/{instance}
    Headers: apikey: <api key>
    Body:    {"number": "<digits, no leading +>", "text": "<message>"}

If the deployed instance differs, `_build_request` is the only place that
needs to change.
"""


class WhatsAppSendError(Exception):
	"""Raised when Evolution API could not be reached or refused the send."""


def _format_destination(recipient):
	"""Format a destination for Evolution API's `number` field.

	- WhatsApp Group JIDs (`...@g.us`) are passed verbatim.
	- Individual E.164 phone numbers have their leading `+` stripped.
	"""
	val = str(recipient or "").strip()
	if val.endswith("@g.us"):
		return val
	return val.lstrip("+")


def _build_request(base_url, instance, api_key, phone_e164, message):
	"""Build the URL, headers and payload for a send-text call.

	Args:
		base_url: Evolution API server base URL, with or without a
			trailing slash.
		instance: the Evolution API instance name.
		api_key: the instance's API key.
		phone_e164: destination E.164 phone number (leading +) or WhatsApp
			Group JID ending in ``@g.us``.
		message: the message body.

	Returns:
		A (url, headers, payload) tuple.
	"""
	from urllib.parse import quote

	# Instance names can contain spaces or other characters that are not
	# valid unescaped in a URL path segment (e.g. "ahmed amin1") - left as
	# plain f-string interpolation, a space here produces a malformed
	# request that Evolution API can't route, and the send never lands
	# with no error raised on this side to say so.
	url = f"{base_url.rstrip('/')}/message/sendText/{quote(str(instance), safe='')}"
	headers = {"apikey": api_key, "Content-Type": "application/json"}
	payload = {"number": _format_destination(phone_e164), "text": message}
	return url, headers, payload


def send_text(base_url, instance, api_key, phone_e164, message, timeout):
	"""Send a WhatsApp text message through Evolution API.

	Supports both individual E.164 phone numbers and WhatsApp Group JIDs
	ending in ``@g.us``.

	Raises:
		WhatsAppSendError: on any network failure, timeout, or a
			non-2xx/error response.
	"""
	import requests

	url, headers, payload = _build_request(base_url, instance, api_key, phone_e164, message)

	try:
		response = requests.post(url, json=payload, headers=headers, timeout=timeout)
		response.raise_for_status()
	except requests.RequestException as exc:
		raise WhatsAppSendError(str(exc)) from exc


def fetch_groups(base_url, instance, api_key, timeout=15):
	"""Fetch WhatsApp groups for an Evolution API instance.

	Returns a sorted list of ``{"jid": "...@g.us", "subject": "..."}`` dicts.
	"""
	from urllib.parse import quote

	import requests

	url = f"{base_url.rstrip('/')}/group/fetchAllGroups/{quote(str(instance), safe='')}"
	headers = {"apikey": api_key, "Content-Type": "application/json"}

	try:
		response = requests.get(
			url,
			params={"getParticipants": "false"},
			headers=headers,
			timeout=timeout,
		)
		response.raise_for_status()
		raw = response.json()
	except (requests.RequestException, ValueError) as exc:
		raise WhatsAppSendError(str(exc)) from exc

	if isinstance(raw, dict):
		raw = raw.get("groups") or raw.get("data") or []
	if not isinstance(raw, list):
		return []

	groups = []
	seen = set()
	for row in raw:
		if not isinstance(row, dict):
			continue
		jid = str(row.get("id") or row.get("jid") or "").strip()
		if not jid.endswith("@g.us") or jid in seen:
			continue
		seen.add(jid)
		subject = str(row.get("subject") or row.get("name") or jid).strip()
		groups.append({"jid": jid, "subject": subject})

	groups.sort(key=lambda g: g["subject"].casefold())
	return groups


def resolve_instance_for_phone(base_url, api_key, sender_phone, default_instance, timeout=10):
	"""Match a sender WhatsApp phone to an Evolution API instance name.

	Calls ``GET {base_url}/instance/fetchInstances`` and compares digits against
	each instance's ``ownerJid`` / ``number``. Falls back cleanly to
	``default_instance`` if no match is found or if the lookup fails.
	"""
	import re

	import requests

	target_digits = re.sub(r"\D", "", str(sender_phone or ""))
	if not target_digits:
		return default_instance

	url = f"{base_url.rstrip('/')}/instance/fetchInstances"
	headers = {"apikey": api_key, "Content-Type": "application/json"}

	try:
		response = requests.get(url, headers=headers, timeout=timeout)
		response.raise_for_status()
		items = response.json()
	except Exception:
		return default_instance

	if not isinstance(items, list):
		return default_instance

	for item in items:
		if not isinstance(item, dict):
			continue
		inst = item.get("instance") if isinstance(item.get("instance"), dict) else item
		name = str(inst.get("instanceName") or inst.get("name") or "").strip()
		if not name:
			continue
		owner_candidates = [
			inst.get("ownerJid"),
			inst.get("owner"),
			inst.get("number"),
			item.get("ownerJid"),
			item.get("number"),
		]
		for cand in owner_candidates:
			cand_digits = re.sub(r"\D", "", str(cand or "").split("@")[0])
			if cand_digits and (cand_digits == target_digits or cand_digits.endswith(target_digits[-10:])):
				return name

	return default_instance
