from fastapi import APIRouter, HTTPException, Query, status
from typing import List, Optional
from app.database.images import (
    db_get_all_images,
    db_get_images_paginated,
    db_get_image_by_id,
    db_get_image_count,
    db_toggle_image_favourite_status,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
)
from app.schemas.images import ErrorResponse
from app.utils.images import image_util_parse_metadata
from pydantic import BaseModel, Field
from app.logging.setup_logging import get_logger

# Initialize logger
logger = get_logger(__name__)
router = APIRouter()


# Response Models
class MetadataModel(BaseModel):
    name: str
    date_created: Optional[str]
    width: int
    height: int
    file_location: str
    file_size: int
    item_type: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location: Optional[str] = None


class ImageData(BaseModel):
    id: str
    path: str
    folder_id: str
    thumbnailPath: str
    metadata: MetadataModel
    isTagged: bool
    isFavourite: bool
    tags: Optional[List[str]] = None


class GetAllImagesResponse(BaseModel):
    success: bool
    message: str
    data: List[ImageData]


class PaginationMeta(BaseModel):
    """Pagination metadata for paginated responses."""
    page: int
    page_size: int
    total_count: int
    total_pages: int
    has_next: bool
    has_prev: bool


class GetImagesPaginatedResponse(BaseModel):
    """Response model for paginated image queries."""
    success: bool
    message: str
    data: List[ImageData]
    pagination: PaginationMeta


@router.get(
    "/",
    response_model=GetAllImagesResponse,
    responses={500: {"model": ErrorResponse}},
)
def get_all_images(
    tagged: Optional[bool] = Query(None, description="Filter images by tagged status")
):
    """Get all images from the database."""
    try:
        # Get all images with tags from database (single query with optional filter)
        images = db_get_all_images(tagged=tagged)

        # Convert to response format
        image_data = [
            ImageData(
                id=image["id"],
                path=image["path"],
                folder_id=image["folder_id"],
                thumbnailPath=image["thumbnailPath"],
                metadata=image_util_parse_metadata(image["metadata"]),
                isTagged=image["isTagged"],
                isFavourite=image.get("isFavourite", False),
                tags=image["tags"],
            )
            for image in images
        ]

        return GetAllImagesResponse(
            success=True,
            message=f"Successfully retrieved {len(image_data)} images",
            data=image_data,
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                success=False,
                error="Internal server error",
                message=f"Unable to retrieve images: {str(e)}",
            ).model_dump(),
        )


@router.get(
    "/paginated",
    response_model=GetImagesPaginatedResponse,
    responses={500: {"model": ErrorResponse}},
)
def get_images_paginated(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(
        DEFAULT_PAGE_SIZE, 
        ge=1, 
        le=MAX_PAGE_SIZE, 
        description=f"Items per page (max {MAX_PAGE_SIZE})"
    ),
    tagged: Optional[bool] = Query(None, description="Filter by tagged status"),
    folder_id: Optional[str] = Query(None, description="Filter by folder ID"),
    favourite_only: bool = Query(False, description="Return only favourites"),
):
    """
    Get images with pagination. Optimized for large libraries (10k+ images).
    
    Use this endpoint instead of GET / when dealing with large datasets.
    The response includes pagination metadata for implementing infinite scroll
    or traditional pagination in the frontend.
    """
    try:
        result = db_get_images_paginated(
            page=page,
            page_size=page_size,
            tagged=tagged,
            folder_id=folder_id,
            favourite_only=favourite_only,
        )
        
        # Convert to response format
        image_data = [
            ImageData(
                id=image["id"],
                path=image["path"],
                folder_id=image["folder_id"] or "",
                thumbnailPath=image["thumbnailPath"],
                metadata=image_util_parse_metadata(image["metadata"]),
                isTagged=image["isTagged"],
                isFavourite=image.get("isFavourite", False),
                tags=image["tags"],
            )
            for image in result.items
        ]
        
        return GetImagesPaginatedResponse(
            success=True,
            message=f"Retrieved {len(image_data)} of {result.total_count} images",
            data=image_data,
            pagination=PaginationMeta(
                page=result.page,
                page_size=result.page_size,
                total_count=result.total_count,
                total_pages=result.total_pages,
                has_next=result.has_next,
                has_prev=result.has_prev,
            ),
        )
        
    except Exception as e:
        logger.error(f"Error in paginated images endpoint: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                success=False,
                error="Internal server error",
                message=f"Unable to retrieve images: {str(e)}",
            ).model_dump(),
        )


@router.get(
    "/count",
    responses={500: {"model": ErrorResponse}},
)
def get_image_count(
    tagged: Optional[bool] = Query(None, description="Filter by tagged status"),
    folder_id: Optional[str] = Query(None, description="Filter by folder ID"),
):
    """
    Get count of images matching filters. Fast operation using indexes.
    Useful for displaying total counts without loading all image data.
    """
    try:
        count = db_get_image_count(tagged=tagged, folder_id=folder_id)
        return {
            "success": True,
            "count": count,
        }
    except Exception as e:
        logger.error(f"Error getting image count: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                success=False,
                error="Internal server error",
                message=f"Unable to get image count: {str(e)}",
            ).model_dump(),
        )


@router.get(
    "/{image_id}",
    responses={404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
def get_image_by_id(image_id: str):
    """
    Get a single image by ID. O(1) lookup using primary key.
    Use this for single image details instead of filtering all images.
    """
    try:
        image = db_get_image_by_id(image_id)
        
        if image is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ErrorResponse(
                    success=False,
                    error="Not found",
                    message=f"Image with ID {image_id} not found",
                ).model_dump(),
            )
        
        return {
            "success": True,
            "data": ImageData(
                id=image["id"],
                path=image["path"],
                folder_id=image["folder_id"] or "",
                thumbnailPath=image["thumbnailPath"],
                metadata=image_util_parse_metadata(image["metadata"]),
                isTagged=image["isTagged"],
                isFavourite=image.get("isFavourite", False),
                tags=image["tags"],
            ),
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting image {image_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                success=False,
                error="Internal server error",
                message=f"Unable to retrieve image: {str(e)}",
            ).model_dump(),
        )


# adding add to favourite and remove from favourite routes


class ToggleFavouriteRequest(BaseModel):
    image_id: str


@router.post("/toggle-favourite")
def toggle_favourite(req: ToggleFavouriteRequest):
    """Toggle favourite status for an image."""
    image_id = req.image_id
    try:
        success = db_toggle_image_favourite_status(image_id)
        if not success:
            raise HTTPException(
                status_code=404, detail="Image not found or failed to toggle"
            )
        
        # FIXED: Use O(1) lookup instead of scanning all images
        image = db_get_image_by_id(image_id)
        if image is None:
            raise HTTPException(
                status_code=404, detail="Image not found after toggle"
            )
        
        return {
            "success": True,
            "image_id": image_id,
            "isFavourite": image.get("isFavourite", False),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"error in /toggle-favourite route: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {e}")


class ImageInfoResponse(BaseModel):
    id: str
    path: str
    folder_id: str
    thumbnailPath: str
    metadata: MetadataModel
    isTagged: bool
    isFavourite: bool
    tags: Optional[List[str]] = None
