import { imagesEndpoints } from '../apiEndpoints';
import { apiClient } from '../axiosConfig';
import { APIResponse, PaginatedImagesResponse, PaginatedImagesParams } from '@/types/API';

/**
 * Fetch all images (legacy endpoint - loads entire dataset).
 * For large libraries (10k+ images), use fetchImagesPaginated instead.
 */
export const fetchAllImages = async (
  tagged?: boolean,
): Promise<APIResponse> => {
  const params = tagged !== undefined ? { tagged } : {};
  const response = await apiClient.get<APIResponse>(
    imagesEndpoints.getAllImages,
    { params },
  );
  return response.data;
};

/**
 * Fetch images with pagination. Optimized for large libraries.
 * 
 * @param params - Pagination and filter parameters
 * @returns Paginated response with images and pagination metadata
 * 
 * @example
 * // Fetch first page of 50 images
 * const result = await fetchImagesPaginated({ page: 1, page_size: 50 });
 * 
 * // Fetch favourites only
 * const favs = await fetchImagesPaginated({ favourite_only: true });
 */
export const fetchImagesPaginated = async (
  params: PaginatedImagesParams = {},
): Promise<PaginatedImagesResponse> => {
  const response = await apiClient.get<PaginatedImagesResponse>(
    imagesEndpoints.getImagesPaginated,
    { params },
  );
  return response.data;
};

/**
 * Get total count of images matching filters.
 * Fast operation - use for displaying counts without loading image data.
 */
export const fetchImageCount = async (
  tagged?: boolean,
  folder_id?: string,
): Promise<{ success: boolean; count: number }> => {
  const params: Record<string, any> = {};
  if (tagged !== undefined) params.tagged = tagged;
  if (folder_id !== undefined) params.folder_id = folder_id;
  
  const response = await apiClient.get(imagesEndpoints.getImageCount, { params });
  return response.data;
};

/**
 * Get a single image by ID. O(1) lookup.
 * Use this instead of fetching all images when you need one image's details.
 */
export const fetchImageById = async (
  imageId: string,
): Promise<APIResponse> => {
  const response = await apiClient.get<APIResponse>(
    imagesEndpoints.getImageById(imageId),
  );
  return response.data;
};
