import io
from datetime import UTC, datetime, timedelta
from typing import Any

import backend.api.index as api_index
import pytest
from backend.application.evenimente.service import EvenimentService
from backend.domain.eveniment import Eveniment
from backend.domain.user import User
from backend.infrastructure.evenimente_repository import EvenimentRepository
from backend.infrastructure.image_storage import (
    MAX_IMAGE_BYTES,
    EventImageStorage,
    ImageUploadError,
    extract_event_image_path,
    validate_event_image,
)
from werkzeug.security import generate_password_hash

VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
)


def _future_iso() -> str:
    return (datetime.now(UTC) + timedelta(days=10)).isoformat()


def test_validare_formate_si_marime_imagine() -> None:
    assert validate_event_image("poster.jpg", "image/jpeg", VALID_JPEG) == (".jpg", "image/jpeg")
    assert validate_event_image("poster.JPEG", "image/jpeg", VALID_JPEG) == (".jpg", "image/jpeg")
    assert validate_event_image("poster.png", "image/png", VALID_PNG) == (".png", "image/png")

    # Exactly 2 MB is accepted
    exact_limit = VALID_PNG + b"\x00" * (MAX_IMAGE_BYTES - len(VALID_PNG))
    assert validate_event_image("max.png", "image/png", exact_limit) == (".png", "image/png")

    # Over 2 MB is rejected with 413
    too_big = VALID_PNG + b"\x00" * (MAX_IMAGE_BYTES - len(VALID_PNG) + 1)
    with pytest.raises(ImageUploadError) as exc_big:
        validate_event_image("big.png", "image/png", too_big)
    assert exc_big.value.status_code == 413
    assert exc_big.value.code == "file_too_large"

    # Disallowed formats (WebP, GIF, fake JPEG, mismatched ext, empty) -> 422
    for name, mime, data in [
        ("poster.webp", "image/webp", b"RIFF\x00\x00\x00\x00WEBP"),
        ("anim.gif", "image/gif", b"GIF89a"),
        ("fake.jpg", "image/jpeg", b"not actually a jpeg"),
        ("wrong.jpg", "image/jpeg", VALID_PNG),
        ("wrong.png", "image/png", VALID_JPEG),
        ("empty.png", "image/png", b""),
    ]:
        with pytest.raises(ImageUploadError) as exc_bad:
            validate_event_image(name, mime, data)
        assert exc_bad.value.status_code == 422


def test_stergere_fisier_vechi_la_inlocuire_in_eveniment() -> None:
    storage = EventImageStorage(supabase_client=None)
    old_url = storage.upload("old.jpg", "image/jpeg", VALID_JPEG, owner_id=10)
    new_url = storage.upload("new.png", "image/png", VALID_PNG, owner_id=10)
    old_path = extract_event_image_path(old_url)
    new_path = extract_event_image_path(new_url)
    assert old_path in storage._local_files
    assert new_path in storage._local_files

    repo = EvenimentRepository(supabase_client=None)
    repo.save(
        Eveniment(
            id=None,
            titlu="Seara Studenteasca",
            descriere="Descriere suficient de lunga pentru un eveniment real.",
            categorie="IT",
            data_ora=_future_iso(),
            loc="FSEGA, Cluj-Napoca",
            numar_locuri=50,
            organizatie_id=10,
            creator_id=10,
            status="activ",
            poza=old_url,
        )
    )

    service = EvenimentService(repo, image_deleter=storage.delete_by_url)

    # Validation error must NOT delete the existing photo
    failed = service.update_eveniment(
        event_id=1,
        data={"numar_locuri": 0, "imageUrl": new_url},
        user_id=10,
        user_role="organizator",
    )
    assert failed["code"] == 400
    assert old_path in storage._local_files

    # Valid update replaces the photo and deletes the old file
    ok = service.update_eveniment(
        event_id=1,
        data={"imageUrl": new_url},
        user_id=10,
        user_role="organizator",
    )
    assert ok["code"] == 200
    assert ok["eveniment"]["poza"] == new_url
    assert old_path not in storage._local_files
    assert new_path in storage._local_files

    # Default or external URLs are never treated as bucket files
    assert storage.delete_by_url("/mock/events/hero.webp") is False
    assert storage.delete_by_url("https://example.com/other.jpg") is False


def test_ruta_upload_si_editare_poza(monkeypatch: Any) -> None:
    app = api_index.app
    app.config["TESTING"] = True

    def make_user(uid: int, email: str, role: str) -> User:
        return User(
            id=uid,
            email=email,
            password_hash=generate_password_hash("Parola123!"),
            first_name="Test",
            last_name=role.title(),
            role=role,
            status="activ",
        )

    users = [
        make_user(10, "org14@ubbcluj.ro", "organizator"),
        make_user(20, "other14@ubbcluj.ro", "organizator"),
        make_user(30, "stud14@ubbcluj.ro", "participant"),
    ]
    users_by_id = {u.id: u for u in users}
    users_by_email = {u.email: u for u in users}

    class FakeUserRepo:
        def __init__(self, _db: Any = None) -> None:
            pass

        def get_by_id(self, uid: int) -> User | None:
            return users_by_id.get(int(uid))

        def get_by_email(self, email: str) -> User | None:
            return users_by_email.get(email)

    storage = EventImageStorage(supabase_client=None)
    repo = EvenimentRepository(supabase_client=None)
    monkeypatch.setattr("backend.api.index.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.auth.UserRepository", FakeUserRepo)
    monkeypatch.setattr("backend.server.routes.organizer._image_storage", lambda: storage)
    monkeypatch.setattr("backend.server.routes.organizer_edit._image_storage", lambda: storage)
    monkeypatch.setattr("backend.server.routes.organizer._repo", lambda: repo)
    monkeypatch.setattr("backend.server.routes.organizer_edit._repo", lambda: repo)
    monkeypatch.setattr(
        "backend.server.routes.evenimente.EvenimentRepository", lambda _db=None: repo
    )
    monkeypatch.setattr(api_index, "supabase_client", None, raising=False)
    monkeypatch.setattr(api_index, "supabase", None, raising=False)

    client = app.test_client()

    # Unauthenticated -> 401
    r_unauth = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(VALID_JPEG), "a.jpg")},
        content_type="multipart/form-data",
    )
    assert r_unauth.status_code == 401

    # Participant -> 403
    client.post("/api/auth/login", json={"email": "stud14@ubbcluj.ro", "password": "Parola123!"})
    r_part = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(VALID_JPEG), "a.jpg")},
        content_type="multipart/form-data",
    )
    assert r_part.status_code == 403

    # Organizer uploads invalid format -> 422
    client.post("/api/auth/login", json={"email": "org14@ubbcluj.ro", "password": "Parola123!"})
    r_webp = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(b"RIFF\x00\x00\x00\x00WEBP"), "a.webp")},
        content_type="multipart/form-data",
    )
    assert r_webp.status_code == 422

    # Organizer uploads > 2 MB -> 413
    r_big = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(VALID_PNG + b"\x00" * MAX_IMAGE_BYTES), "big.png")},
        content_type="multipart/form-data",
    )
    assert r_big.status_code == 413

    # Organizer uploads valid JPG -> 201
    r_up1 = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(VALID_JPEG), "cover.jpg")},
        content_type="multipart/form-data",
    )
    assert r_up1.status_code == 201
    url1 = r_up1.get_json()["url"]
    path1 = extract_event_image_path(url1)
    assert path1 in storage._local_files

    # Create event with uploaded photo
    r_create = client.post(
        "/api/evenimente",
        json={
            "titlu": "Eveniment Cu Poza",
            "descriere": "Descriere suficient de lunga pentru testul de poza.",
            "categorie": "IT",
            "data_ora": _future_iso(),
            "loc": "FSEGA, Cluj-Napoca",
            "numar_locuri": 50,
            "poza": url1,
        },
    )
    assert r_create.status_code == 201
    event_id = r_create.get_json()["id"]
    assert r_create.get_json()["poza"] == url1

    # Upload a second photo (PNG) and replace it on edit -> old file deleted!
    r_up2 = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(VALID_PNG), "cover2.png")},
        content_type="multipart/form-data",
    )
    assert r_up2.status_code == 201
    url2 = r_up2.get_json()["url"]
    path2 = extract_event_image_path(url2)

    r_patch = client.patch(f"/api/organizer/events/{event_id}", json={"imageUrl": url2})
    assert r_patch.status_code == 200
    assert r_patch.get_json()["imageUrl"] == url2
    assert path1 not in storage._local_files
    assert path2 in storage._local_files

    # Another organizer cannot delete user 10's file via previousUrl
    client.post("/api/auth/login", json={"email": "other14@ubbcluj.ro", "password": "Parola123!"})
    r_other = client.post(
        "/api/organizer/uploads",
        data={"file": (io.BytesIO(VALID_JPEG), "other.jpg"), "previousUrl": url2},
        content_type="multipart/form-data",
    )
    assert r_other.status_code == 201
    assert path2 in storage._local_files

    # Event without photo gets default image in organizer list
    client.post("/api/auth/login", json={"email": "org14@ubbcluj.ro", "password": "Parola123!"})
    r_no_img = client.post(
        "/api/evenimente",
        json={
            "titlu": "Eveniment Fara Poza",
            "descriere": "Descriere suficient de lunga pentru eveniment fara poza.",
            "categorie": "IT",
            "data_ora": _future_iso(),
            "loc": "FSEGA, Cluj-Napoca",
            "numar_locuri": 50,
        },
    )
    assert r_no_img.status_code == 201
    assert r_no_img.get_json()["poza"] is None
    events_list = client.get("/api/organizer/events").get_json()
    no_img_ev = next(e for e in events_list if e["title"] == "Eveniment Fara Poza")
    assert no_img_ev["imageUrl"] == "/mock/events/hero.webp"
