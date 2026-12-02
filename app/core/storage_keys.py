"""Storage key layout shared by resume file backends."""

import hashlib


def user_storage_root(owner_id: str) -> str:
    """Hash the owner id so object keys do not expose account identifiers."""
    return "users/" + hashlib.sha256((owner_id or "local").encode("utf-8")).hexdigest()


def resume_bundle(owner_id: str, resume_id: str) -> str:
    """One directory per resume: PDF, text, images and reviews live together."""
    return f"{user_storage_root(owner_id)}/resumes/{resume_id}"
