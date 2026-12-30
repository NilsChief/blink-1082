from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..models.tables import Image, Message
from .deps import Session, find
from .schemas import ImageIn, ImageOut

router = APIRouter(prefix="/images", tags=["images"])


@router.get("")
async def list_images(session: Session) -> list[ImageOut]:
    images = await session.scalars(select(Image).order_by(Image.name))
    return [ImageOut.model_validate(image) for image in images]


@router.post("", status_code=201)
async def add_image(data: ImageIn, session: Session) -> ImageOut:
    image = Image(**data.model_dump())
    session.add(image)
    await session.commit()
    return ImageOut.model_validate(image)


@router.put("/{image_id}")
async def change_image(image_id: int, data: ImageIn, session: Session) -> ImageOut:
    image = await find(session, Image, image_id, "picture")
    for key, value in data.model_dump().items():
        setattr(image, key, value)
    await session.commit()
    return ImageOut.model_validate(image)


@router.delete("/{image_id}", status_code=204)
async def delete_image(image_id: int, session: Session) -> None:
    image = await find(session, Image, image_id, "picture")
    users = [
        message.name
        for message in await session.scalars(select(Message))
        if any(part.get("image_id") == image_id for part in message.content)
    ]
    if users:
        raise HTTPException(409, f"This picture is used in: {', '.join(users)}.")
    await session.delete(image)
    await session.commit()
