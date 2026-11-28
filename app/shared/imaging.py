from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError


async def load_image(upload: UploadFile) -> Image.Image:
    """Load a multipart upload into a Pillow image."""
    raw = await upload.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")

    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except UnidentifiedImageError as exc:
        raise HTTPException(status_code=400, detail="File is not a valid image") from exc

    return image
