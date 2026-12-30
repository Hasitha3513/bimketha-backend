from base64 import b64decode
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from uuid import UUID

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require

from .models import Asset
from .repository import lock
from .schemas import AssetRef, AssetUpload

PREFIX = "/media/upload-"


def reference(asset: Asset) -> str:
    return f"{PREFIX}{asset.id.hex}.webp"


def validate(db: Session, outlet: str, path: str) -> None:
    if not path.startswith(PREFIX):
        return
    try:
        row = db.get(Asset, UUID(path[len(PREFIX) : -5]))
    except ValueError:
        raise HTTPException(422) from None
    if not row or row.outlet != outlet or reference(row) != path:
        raise HTTPException(422)


def store(db: Session, actor: UUID, outlet: str, data: AssetUpload) -> AssetRef:
    require(db, actor, outlet, "manager", "editor", area="catalog")
    try:
        source = b64decode(data.image, validate=True)
        with Image.open(BytesIO(source), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 8000000 or getattr(
                image, "is_animated", False
            ):
                raise HTTPException(422)
            clean = ImageOps.exif_transpose(image).convert("RGBA")
            clean.thumbnail((1920, 1920))
            clean.info.clear()
            output = BytesIO()
            clean.save(output, format="WEBP", quality=88)
    except OSError, ValueError, SyntaxError, Image.DecompressionBombError:
        raise HTTPException(422) from None
    content = output.getvalue()
    digest = sha256(content).hexdigest()
    lock(db, outlet, "@asset:" + digest)
    asset = db.scalar(select(Asset).filter_by(outlet=outlet, digest=digest))
    if not asset:
        asset = Asset(
            outlet=outlet, digest=digest, content=content, created=datetime.now(UTC)
        )
        db.add(asset)
        db.flush()
        record(db, actor, "catalog.upload", asset.id, outlet, data.reason)
    return AssetRef(path=reference(asset))
